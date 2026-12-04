"""Invalidate derived dynamics without changing imported facts or model formulas."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable

from .media_utils import season_start_from_date
from .match_stats import linked_match_export


def fixture_evidence_at_cuts(conn: sqlite3.Connection, career_ids: Iterable[int],
                             fixture_ids: Iterable[int]) -> dict[int, tuple]:
    """Use the consumer's eligibility rule, including historical supersession.

    Comparing before/after selection avoids invalidating an older cut where the
    preceding export is still eligible because its successor belongs to the future.
    Source cut and team mapping also matter for recycled identities/reconstruction.
    """
    careers = sorted({int(value) for value in career_ids if value is not None})
    fixtures = sorted({int(value) for value in fixture_ids if value is not None})
    result = {}
    for cut in conn.execute(
        "SELECT id,career_id,season_index,import_sequence FROM snapshots "
        "WHERE career_id IN (SELECT value FROM json_each(?))", (json.dumps(careers),),
    ).fetchall():
        selected = []
        for fixture_id in fixtures:
            export = linked_match_export(conn, fixture_id, career_id=cut["career_id"],
                                         season_index=cut["season_index"], as_of_import_sequence=cut["import_sequence"])
            if export is not None:
                selected.append(tuple(export[key] for key in
                                      ("id", "career_id", "fixture_id", "snapshot_id", "team0_ea_id", "team1_ea_id")))
        result[int(cut["id"])] = tuple(selected)
    return result


def invalidate_player_dynamics(conn: sqlite3.Connection, snapshot_ids: Iterable[int]) -> int:
    """Drop affected cached states in the caller's source-change transaction.

    MatchStats eligibility uses season_index; smoothing follows predecessors in
    the same canonical football season. Either dependency can carry a change to
    later cuts, so preserving only the changed snapshot would leave stale values.
    """
    ids = sorted({int(value) for value in snapshot_ids if value is not None})
    if not ids:
        return 0
    cuts = conn.execute(
        "SELECT id,career_id,season_index,career_date,import_sequence FROM snapshots "
        "WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(ids),),
    ).fetchall()
    if not cuts:
        return 0
    career_ids = sorted({int(row["career_id"]) for row in cuts})
    candidates = conn.execute(
        "SELECT id,career_id,season_index,career_date,import_sequence FROM snapshots "
        "WHERE career_id IN (SELECT value FROM json_each(?))", (json.dumps(career_ids),),
    ).fetchall()
    scopes = [(row, season_start_from_date(str(row["career_date"] or ""))) for row in cuts]
    affected = []
    for row in candidates:
        season = season_start_from_date(str(row["career_date"] or ""))
        if any(row["career_id"] == cut["career_id"]
               and row["import_sequence"] >= cut["import_sequence"]
               and (row["season_index"] == cut["season_index"] or season == cut_season)
               for cut, cut_season in scopes):
            affected.append(int(row["id"]))
    cursor = conn.execute(
        "DELETE FROM player_dynamic_states WHERE snapshot_id IN (SELECT value FROM json_each(?))",
        (json.dumps(affected),),
    )
    return cursor.rowcount
