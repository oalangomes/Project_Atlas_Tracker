"""Invalidate derived dynamics without changing imported facts or model formulas."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable

from .media_utils import season_start_from_date
from .match_stats import linked_match_export
from .derived_receipts import exclude_historical_pending, invalidate_generation_receipts


def previous_dynamic_snapshot(conn: sqlite3.Connection, snapshot: sqlite3.Row) -> sqlite3.Row | None:
    """Use the trajectory's canonical season and strict import predecessor rule."""
    season = season_start_from_date(str(snapshot["career_date"] or ""))
    candidates = conn.execute(
        "SELECT id,career_date FROM snapshots WHERE career_id=? AND import_sequence<? ORDER BY import_sequence DESC",
        (snapshot["career_id"], snapshot["import_sequence"]),
    )
    return next((row for row in candidates if season_start_from_date(str(row["career_date"] or "")) == season), None)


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


def dependent_dynamic_cuts(conn: sqlite3.Connection, snapshot_ids: Iterable[int]) -> list[int]:
    """Find the temporal dependency suffix without changing stored values.

    MatchStats eligibility uses season_index; smoothing follows predecessors in
    the same canonical football season. Either dependency can carry a change to
    later cuts, so preserving only the changed snapshot would leave stale values.
    """
    ids = sorted({int(value) for value in snapshot_ids if value is not None})
    if not ids:
        return []
    cuts = conn.execute(
        "SELECT id,career_id,season_index,career_date,import_sequence FROM snapshots "
        "WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(ids),),
    ).fetchall()
    if not cuts:
        return []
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
    return affected


def invalidate_player_dynamics(conn: sqlite3.Connection, snapshot_ids: Iterable[int]) -> int:
    """Invalidate cached values and their receipts in the source-change transaction."""
    affected = exclude_historical_pending(conn, dependent_dynamic_cuts(conn, snapshot_ids))
    invalidate_generation_receipts(conn, affected, kind='dynamics')
    cursor = conn.execute(
        "DELETE FROM main.player_dynamic_states WHERE snapshot_id IN (SELECT value FROM json_each(?))",
        (json.dumps(affected),),
    )
    return cursor.rowcount


def club_world_cuts(conn: sqlite3.Connection, career_id: int, team_id: int) -> list[int]:
    """Read the scope of an alias dependency without generating or changing data."""
    return [int(row[0]) for row in conn.execute(
        'SELECT s.id FROM snapshots s WHERE s.career_id=? AND EXISTS ('
        'SELECT 1 FROM atlas_league_simulations w WHERE w.snapshot_id=s.id AND w.team_ea_id=?) '
        'ORDER BY s.import_sequence,s.id',
        (career_id, team_id),
    )]


def invalidate_club_world(conn: sqlite3.Connection, career_id: int, team_id: int) -> None:
    """A club alias changed; invalidate only cuts that cached that world input."""
    cuts = exclude_historical_pending(conn, club_world_cuts(conn, career_id, team_id))
    if not cuts:
        return
    conn.execute(
        'DELETE FROM atlas_world_simulation_runs WHERE snapshot_id IN (SELECT value FROM json_each(?))',
        (json.dumps(cuts),),
    )
    invalidate_generation_receipts(conn, cuts, kind='world')
    invalidate_player_dynamics(conn, cuts)
