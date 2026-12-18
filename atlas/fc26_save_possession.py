"""Read persisted FC26 possession and passing with their original provenance."""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Mapping

from .fc26_save_observations import (
    PASS_METRICS as PASS_METRICS, PASS_RATE_METRICS as PASS_RATE_METRICS,
    PLAYER_PASS_KEYS as PLAYER_PASS_KEYS,
    decode_save_possession as decode_save_possession,
)

SOURCE = "fc26_save_mxif"


def snapshot_save_possession(conn: sqlite3.Connection, snapshot: Mapping[str, Any],
                             fixture_id: int | None = None) -> dict[int, dict[str, Any]]:
    try:
        rows = conn.execute(
            """SELECT p.*,f.home_team_ea_id,f.away_team_ea_id
               FROM fc26_save_possession p JOIN snapshots s ON s.id=p.snapshot_id
               JOIN fixtures f ON f.id=p.fixture_id
               WHERE s.career_id=? AND s.season_index=? AND s.import_sequence<=?
                 AND (? IS NULL OR p.fixture_id=?)""",
            (snapshot["career_id"], snapshot["season_index"], snapshot["import_sequence"], fixture_id, fixture_id),
        )
    except sqlite3.OperationalError as exc:
        if str(exc) == "no such table: fc26_save_possession":
            return {}
        raise
    return {row["fixture_id"]: {"kind": SOURCE, "sourceSnapshotId": row["snapshot_id"],
                               "mxifSha256": row["mxif_sha256"], "homePct": row["home_pct"],
                               "awayPct": row["away_pct"], "homeTeamEaId": row["home_team_ea_id"],
                               "awayTeamEaId": row["away_team_ea_id"]} for row in rows}


def season_save_possession(conn: sqlite3.Connection, snapshot: Mapping[str, Any],
                           season_indices: list[int]) -> dict[int, dict[str, Any]]:
    """Read selected seasons with the same import cutoff as the fixture selection."""
    result = {}
    for season_index in season_indices:
        scope = {"career_id": snapshot["career_id"], "season_index": season_index,
                 "import_sequence": snapshot["import_sequence"]}
        result.update(snapshot_save_possession(conn, scope))
    return result


def snapshot_save_passes(conn: sqlite3.Connection, snapshot: Mapping[str, Any],
                         fixture_id: int | None = None) -> dict[int, dict[str, Any]]:
    try:
        rows = conn.execute(
            """SELECT p.fixture_id,p.snapshot_id,p.mxif_sha256,t.reader_revision,t.stats_json,
                      f.home_team_ea_id,f.away_team_ea_id
               FROM fc26_save_passes t JOIN fc26_save_possession p ON p.fixture_id=t.fixture_id
               JOIN snapshots s ON s.id=p.snapshot_id JOIN fixtures f ON f.id=p.fixture_id
               WHERE s.career_id=? AND s.season_index=? AND s.import_sequence<=?
                 AND (? IS NULL OR p.fixture_id=?)""",
            (snapshot["career_id"], snapshot["season_index"], snapshot["import_sequence"], fixture_id, fixture_id),
        )
    except sqlite3.OperationalError as exc:
        if str(exc) == "no such table: fc26_save_passes":
            return {}
        raise
    result = {}
    for row in rows:
        stats = json.loads(row["stats_json"])
        for side in ("home", "away"):
            fields = stats[side]
            for key, _, completed_key, attempted_key in PASS_RATE_METRICS:
                attempted, completed = fields.get(attempted_key), fields.get(completed_key)
                if attempted and completed is not None and 0 <= completed <= attempted:
                    fields[key] = round(completed / attempted * 100, 1)
        result[row["fixture_id"]] = {**stats, "kind": SOURCE, "sourceSnapshotId": row["snapshot_id"],
                                     "mxifSha256": row["mxif_sha256"], "readerRevision": row["reader_revision"],
                                     "homeTeamEaId": row["home_team_ea_id"], "awayTeamEaId": row["away_team_ea_id"]}
    return result


def fixture_save_player_passes(conn: sqlite3.Connection, snapshot: Mapping[str, Any],
                               fixture_id: int) -> dict[int, dict[str, Any]]:
    try:
        row = conn.execute(
            """SELECT p.snapshot_id,p.mxif_sha256,t.reader_revision,t.stats_json
               FROM fc26_save_player_passes t JOIN fc26_save_possession p ON p.fixture_id=t.fixture_id
               JOIN snapshots s ON s.id=p.snapshot_id
               WHERE p.fixture_id=? AND s.career_id=? AND s.season_index=? AND s.import_sequence<=?""",
            (fixture_id, snapshot["career_id"], snapshot["season_index"], snapshot["import_sequence"]),
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if str(exc) == "no such table: fc26_save_player_passes":
            return {}
        raise
    if row is None:
        return {}
    source = {"kind": SOURCE, "sourceSnapshotId": row["snapshot_id"],
              "mxifSha256": row["mxif_sha256"], "readerRevision": row["reader_revision"]}
    return {int(player_id): {**stats, "source": source}
            for player_id, stats in json.loads(row["stats_json"]).items()}
