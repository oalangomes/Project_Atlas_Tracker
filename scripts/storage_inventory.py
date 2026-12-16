"""Read-only Atlas storage inventory. No backup, checkpoint, retention or VACUUM."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import shutil
import sqlite3
import time

FORMAT = "atlas-storage-inventory-v1"
OBSERVATION_TABLES = ("player_dynamic_states", "player_states", "atlas_simulated_player_stats",
                      "roster_states", "season_stat_states")


def _file_sizes(database: Path) -> dict:
    def size(path):
        try:
            return path.stat().st_size
        except FileNotFoundError:
            return None
    return {"mainBytes": size(database), "walBytes": size(Path(str(database) + "-wal")),
            "shmBytes": size(Path(str(database) + "-shm"))}


def _objects(conn: sqlite3.Connection, top: int) -> dict:
    started = time.perf_counter()
    try:
        rows = conn.execute("SELECT name,COUNT(*) pages,SUM(pgsize) bytes,SUM(unused) unusedBytes "
                            "FROM dbstat GROUP BY name ORDER BY bytes DESC,name").fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table: dbstat" not in str(exc):
            raise
        return {"state": "unavailable", "reason": "SQLite runtime has no dbstat virtual table",
                "seconds": time.perf_counter() - started, "objects": []}
    types = dict(conn.execute("SELECT name,type FROM sqlite_master WHERE type IN ('table','index')"))
    return {"state": "available", "scope": "whole_database_including_indexes_not_allocated_by_career",
            "seconds": time.perf_counter() - started, "objectCount": len(rows),
            "occupiedPageBytes": sum(row[2] for row in rows),
            "unusedWithinOccupiedPagesBytes": sum(row[3] for row in rows),
            "limit": top, "truncated": len(rows) > top,
            "objects": [{"name": row[0], "type": types.get(row[0], "internal"),
                         "pages": row[1], "bytes": row[2], "unusedWithinPagesBytes": row[3]}
                        for row in rows[:top]]}


def _backup(manifest_path: Path, database: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if manifest.get("version") != "atlas-performance-copy-v1":
        raise ValueError("Unsupported backup manifest")
    source, target = (Path(manifest.get(key) or "").resolve() for key in ("source", "database"))
    if database not in (source, target) or source == target:
        raise ValueError("Backup manifest does not identify this database and a distinct copy")
    seconds = manifest.get("copySeconds")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Backup manifest has no valid measured duration")
    size = manifest.get("sourceSizeBytes")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise ValueError("Backup manifest has no valid source size")
    return {"state": "recorded_manifest", "createdAt": manifest.get("createdAt"),
            "source": str(source), "copy": str(target), "copySeconds": seconds,
            "sourceMainBytesAtPreparation": size, "snapshotCount": manifest.get("snapshotCount"),
            "method": manifest.get("method"),
            "copyFilesObservedNow": _file_sizes(target),
            "limitation": "Historical preparation evidence, not a new backup, restore test or peak disk usage"}


def _growth(previous: dict, current: dict) -> dict:
    if previous.get("schemaVersion") != FORMAT or previous.get("database") != current["database"]:
        raise ValueError("Previous inventory must use the same format and resolved database path")
    def snapshots(report):
        return {str(c["careerId"]): c["snapshotCount"] for c in report["careers"]}
    old, new = snapshots(previous), snapshots(current)
    return {"since": previous["observedAt"], "scope": "same_database_path_not_a_growth_forecast",
            "logicalBytesDelta": current["pages"]["logicalBytes"] - previous["pages"]["logicalBytes"],
            "mainFileBytesDelta": current["filesBefore"]["mainBytes"] - previous["filesBefore"]["mainBytes"],
            "careerSnapshotDeltas": {key: new[key] - old[key] for key in new.keys() & old.keys()},
            "addedCareerIds": sorted(new.keys() - old.keys()), "removedCareerIds": sorted(old.keys() - new.keys())}


def _observations(conn: sqlite3.Connection) -> dict:
    started = time.perf_counter()
    tables = {}
    scopes = list(conn.execute("SELECT career_id,season_index,COUNT(*) FROM snapshots GROUP BY 1,2 ORDER BY 1,2"))
    present = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in OBSERVATION_TABLES:
        if table not in present:
            tables[table] = {"state": "unavailable", "seasons": []}
            continue
        counts = {(career, season): (cuts, rows, minimum, maximum)
                  for career, season, cuts, rows, minimum, maximum in conn.execute(f"""
            SELECT s.career_id,s.season_index,COUNT(*),SUM(o.n),MIN(o.n),MAX(o.n)
            FROM (SELECT snapshot_id,COUNT(*) n FROM {table} GROUP BY snapshot_id) o
            JOIN snapshots s ON s.id=o.snapshot_id GROUP BY s.career_id,s.season_index""")}
        seasons = []
        for career, season, total in scopes:
            cuts, rows, minimum, maximum = counts.get((career, season), (0, 0, 0, 0))
            seasons.append({"careerId": career, "seasonIndex": season, "snapshots": total,
                            "snapshotsWithRows": cuts, "rows": rows,
                            "minRowsPerSnapshot": minimum if total == cuts else 0, "maxRowsPerSnapshot": maximum})
        tables[table] = {"state": "available", "seasons": seasons}
    return {"seconds": time.perf_counter() - started, "tables": tables}


def _player_state_repetition(conn: sqlite3.Connection) -> dict:
    started = time.perf_counter()
    cuts = list(conn.execute("SELECT career_id,id FROM snapshots ORDER BY career_id,import_sequence,id"))
    totals = {career: [0, 0, 0, 0] for career, _ in cuts}
    players = conn.execute("SELECT DISTINCT ea_player_id FROM player_states ORDER BY ea_player_id")
    while batch := players.fetchmany(256):
        # Process the full history of each ID range together. Tuple membership
        # verifies complete equality even if two states share a hash.
        versions = set()
        for career, snapshot in cuts:
            stats = totals[career]
            for row in conn.execute("""SELECT entity_id,ea_player_id,display_name,team_ea_id,team_name,overall,
                    potential,primary_position,nationality_id,contract_valid_until,height,weight,preferred_foot_id,
                    CAST(raw_json AS BLOB)
                FROM player_states WHERE snapshot_id=? AND ea_player_id BETWEEN ? AND ?""",
                (snapshot, batch[0][0], batch[-1][0]),
            ):
                state = (career, *row)
                size = len(row[-1])
                stats[0] += 1
                stats[2] += size
                if state not in versions:
                    versions.add(state)
                    stats[1] += 1
                    stats[3] += size
    return {"seconds": time.perf_counter() - started,
            "scope": "exact_scalar_and_payload_equality_per_career_and_temporal_entity",
            "careers": [{"careerId": career, "observations": total, "uniqueStates": unique,
                         "rawPayloadBytes": raw, "uniqueRawPayloadBytes": unique_raw}
                        for career, (total, unique, raw, unique_raw) in totals.items()]}


def inventory(database: Path, *, dbstat: bool = False, top: int = 10,
              backup_manifest: Path | None = None, previous_report: Path | None = None,
              observations: bool = False, player_state_repetition: bool = False) -> dict:
    if not 1 <= top <= 100:
        raise ValueError("Top object limit must be between 1 and 100")
    database = database.resolve(strict=True)
    if not database.is_file():
        raise ValueError("Database must be an existing file")
    started = time.perf_counter()
    result = {"schemaVersion": FORMAT, "observedAt": datetime.now(timezone.utc).isoformat(),
              "database": str(database), "sqliteVersion": sqlite3.sqlite_version,
              "mode": "mode=ro; query_only=ON; explicit read transaction",
              "filesBefore": _file_sizes(database)}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=30)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        page_count = conn.execute("PRAGMA page_count").fetchone()[0]
        free_pages = conn.execute("PRAGMA freelist_count").fetchone()[0]
        result["pages"] = {"pageSize": page_size, "pageCount": page_count,
                           "logicalBytes": page_size * page_count, "freelistPages": free_pages,
                           "freelistBytes": free_pages * page_size,
                           "journalMode": conn.execute("PRAGMA journal_mode").fetchone()[0]}
        result["careers"] = [{"careerId": row[0], "name": row[1], "snapshotCount": row[2],
                              "firstCareerDate": row[3], "lastCareerDate": row[4],
                              "lastImportSequence": row[5], "seasonCount": row[6]}
                             for row in conn.execute(
            "SELECT c.id,c.display_name,COUNT(s.id),MIN(s.career_date),MAX(s.career_date),"
            "MAX(s.import_sequence),COUNT(DISTINCT s.season_index) FROM careers c "
            "LEFT JOIN snapshots s ON s.career_id=c.id GROUP BY c.id,c.display_name ORDER BY c.id")]
        result["dbstat"] = _objects(conn, top) if dbstat else {"state": "not_requested", "objects": []}
        if observations:
            result["observations"] = _observations(conn)
        if player_state_repetition:
            result["playerStateRepetition"] = _player_state_repetition(conn)
    result["filesAfter"] = _file_sizes(database)
    disk = shutil.disk_usage(database.parent)
    result["volume"] = {"totalBytes": disk.total, "usedBytes": disk.used, "freeBytes": disk.free,
                        "scope": "filesystem_observed_after_collection_not_reserved_space"}
    result["backup"] = _backup(backup_manifest, database) if backup_manifest else {"state": "not_supplied"}
    if previous_report:
        result["changeSincePrevious"] = _growth(json.loads(previous_report.read_text(encoding="utf-8-sig")), result)
    result["collectionSeconds"] = time.perf_counter() - started
    result["limits"] = ("Page/career/dbstat values share one SQLite read transaction. File and free-space values "
                        "are separate filesystem observations and may change during concurrent imports. "
                        "Freelist bytes differ from unused bytes inside occupied pages; neither predicts VACUUM savings. "
                        "Database object sizes are shared across careers, not apportioned by snapshot count.")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--dbstat", action="store_true", help="Opt in to a full page scan if the SQLite runtime supports dbstat")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--backup-manifest", type=Path)
    parser.add_argument("--previous-report", type=Path)
    parser.add_argument("--observations", action="store_true", help="Count candidate rows by career and season")
    parser.add_argument("--player-state-repetition", action="store_true",
                        help="Compare every stored player state; use an isolated database copy")
    args = parser.parse_args()
    try:
        result = inventory(args.database, dbstat=args.dbstat, top=args.top,
                           backup_manifest=args.backup_manifest, previous_report=args.previous_report,
                           observations=args.observations, player_state_repetition=args.player_state_repetition)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
