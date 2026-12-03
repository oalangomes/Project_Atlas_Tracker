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


def inventory(database: Path, *, dbstat: bool = False, top: int = 10,
              backup_manifest: Path | None = None, previous_report: Path | None = None) -> dict:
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
    args = parser.parse_args()
    try:
        result = inventory(args.database, dbstat=args.dbstat, top=args.top,
                           backup_manifest=args.backup_manifest, previous_report=args.previous_report)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
