"""Exercise full SQLite recovery against a closed copy and fresh lab folders."""
from __future__ import annotations

import argparse
from contextlib import closing, suppress
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.career_reset import CareerResetService
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator


CONTRACT = Path(__file__).resolve().parents[1] / "schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json"


def readonly(path):
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True))


def digest(path, *, logical=False):
    with path.open("rb") as stream:
        if not logical:
            return hashlib.file_digest(stream, "sha256").hexdigest()
        header = bytearray(stream.read(100))
        # Only SQLite's change counters and schema-cache invalidation cookie
        # may differ. The rest of the header and every database page must match.
        for offset in (24, 40, 92):
            header[offset:offset + 4] = bytes(4)
        checksum = hashlib.sha256(header)
        for block in iter(lambda: stream.read(8 * 1024**2), b""):
            checksum.update(block)
        return checksum.hexdigest()


def copy_closed(source, target):
    with readonly(source) as origin, closing(sqlite3.connect(target)) as dest:
        origin.backup(dest)


def receipt_inventory(conn):
    from atlas.derived_receipts import receipt_storage_available

    if not receipt_storage_available(conn):
        return None
    checksum = hashlib.sha256()
    counts = {}
    for row in conn.execute("SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind"):
        checksum.update(json.dumps(tuple(row), ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        checksum.update(b"\n")
        counts[row[1]] = counts.get(row[1], 0) + 1
    return {"rows": sum(counts.values()), "by_kind": counts, "ordered_rows_sha256": checksum.hexdigest()}


def validate(path):
    with readonly(path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA foreign_key_check").fetchone() is None
        present = {row[0] for row in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        counts = {label: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] if table in present else None
                  for label, table in (("reports", "technical_commission_report_cache"),
                                       ("derived_receipts", "derived_generation_receipts"))}
        return {
            "snapshots": conn.execute("SELECT count(*) FROM snapshots").fetchone()[0],
            "integrity_check": "ok", "foreign_key_violations": 0, **counts,
            "derived_receipt_inventory": receipt_inventory(conn),
            "schema_sha256": hashlib.sha256(repr(conn.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
            ).fetchall()).encode()).hexdigest(),
        }


def run(args):
    source, backup_dir, lab = (path.resolve() for path in (args.source, args.backup_dir, args.lab))
    assert source.is_file() and not backup_dir.exists() and not lab.exists()
    assert not any(p.exists() and p.stat().st_size for p in [Path(f"{source}-wal"), Path(f"{source}-journal")])
    with readonly(source) as conn:
        careers = conn.execute("SELECT DISTINCT career_id FROM snapshots").fetchall()
    if args.career_id is None and len(careers) != 1:
        raise ValueError("Select --career-id for a database with multiple careers")
    career = args.career_id if args.career_id is not None else careers[0][0]
    source_stat = source.stat()
    backup_dir.mkdir()
    lab.mkdir()
    os.environ["LOCALAPPDATA"] = str(lab / "profile-data")
    os.environ["USERPROFILE"] = str(lab / "profile")
    os.environ["SQLITE_TMPDIR"] = str(lab)
    start = time.monotonic()
    result = {"source": str(source), "source_bytes": source_stat.st_size, "stages": {}, "peak": {}}
    peak = result["peak"]
    stop = threading.Event()

    def monitor():
        from scripts.storage_player_states_prototype import _peak_rss_bytes
        while not stop.is_set():
            for directory in (lab, backup_dir):
                files = {}
                for file in directory.rglob("*"):
                    with suppress(FileNotFoundError):
                        if file.is_file():
                            files[file.relative_to(directory).as_posix()] = file.stat().st_size
                entries = sum(files.values())
                key = str(directory)
                if entries > peak.get(key, 0):
                    peak[key] = entries
                    peak.setdefault("components_at_peak", {})[key] = files
            peak["process_rss_bytes"] = _peak_rss_bytes()
            stop.wait(0.25)

    def record(stage, **values):
        result["stages"][stage] = {"elapsed_s": round(time.monotonic() - start, 2), **values}
        pending = args.report.with_suffix(".partial")
        pending.write_text(json.dumps(result, indent=2), encoding="utf-8")
        pending.replace(args.report)
        print(stage, flush=True)

    observer = threading.Thread(target=monitor, daemon=True)
    observer.start()
    try:
        working = lab / "atlas_tracker.sqlite3"
        backup = backup_dir / "atlas-consistent.sqlite3"
        partial = backup.with_suffix(".partial")
        record("start", free_lab=shutil.disk_usage(lab).free, free_backup=shutil.disk_usage(backup_dir).free)
        copy_closed(source, partial)
        partial.replace(backup)
        record("backup", file=str(backup), bytes=backup.stat().st_size)
        copy_closed(backup, working)
        record("restore", file=str(working))
        raw_source, raw_backup, raw_working = (digest(path) for path in (source, backup, working))
        if len({raw_source, raw_backup, raw_working}) != 1:
            assert digest(source, logical=True) == digest(backup, logical=True) == digest(working, logical=True)
        manifest = {"source": str(source), "source_sha256": raw_source, "backup": str(backup),
                    "backup_sha256": raw_backup, "restored_sha256": raw_working,
                    "identical_files": len({raw_source, raw_backup, raw_working}) == 1,
                    "database_pages_equal": True,
                    "backup_size_bytes": backup.stat().st_size}
        (backup_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        record("equality", **manifest)
        checks = validate(working)
        with readonly(source) as conn:
            assert checks["derived_receipt_inventory"] == receipt_inventory(conn)
        record("validated", **checks)
        with readonly(working) as conn:
            latest, prior = conn.execute("""SELECT id,career_id,source_path,content_hash FROM snapshots WHERE career_id=?
                                        ORDER BY import_sequence DESC,id DESC LIMIT 2""", (career,)).fetchall()
            previous = prior[0]
        package = args.package or Path(latest[2])
        private_package, validator = None, SnapshotValidator(SnapshotContract(CONTRACT))
        if package.is_dir():
            assert validator.validate(package).content_hash == latest[3]
            private_package = lab / "import-package"
            shutil.copytree(package, private_package)
            assert validator.validate(private_package).content_hash == latest[3]
        service = CareerResetService(Database(working))
        with service.database.connect() as conn:
            assert conn.execute("SELECT id FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC,id DESC LIMIT 1", (career,)).fetchone()[0] == latest[0]
        record("opened", latest=latest[0], target=previous)
        reset = service.reset_to_snapshot(latest[1], previous)
        record("reset", removed=reset["removedSnapshots"], raw_moved=reset["rawFilesMoved"], raw_deleted=reset["rawFilesDeleted"])
        with Database(working).connect() as conn:
            assert conn.execute("SELECT id FROM snapshots WHERE career_id=? ORDER BY import_sequence DESC LIMIT 1", (latest[1],)).fetchone()[0] == previous
            assert conn.execute("PRAGMA foreign_key_check").fetchone() is None
        if private_package is not None:
            imported = SnapshotImporter(Database(working), validator).import_folder(private_package)
            assert imported.status == "imported" and imported.career_id == career
            record("reimport", result=imported.__dict__)
        else:
            record("reimport_blocked", reason="Recorded package path unavailable")
        assert digest(backup) == manifest["backup_sha256"]
        CareerResetService._copy_database(backup, working)
        if digest(working) != raw_backup:
            assert digest(working, logical=True) == digest(backup, logical=True)
        assert validate(working) == checks
        record("rollback", **checks)

        mutate = service._mutate_copy

        def fail_after_mutation(*values, **shared):
            mutate(*values, **shared)
            raise InterruptedError("simulated before publish")

        before_fault = digest(working, logical=True)
        with patch.object(service, "_mutate_copy", side_effect=fail_after_mutation):
            try:
                service.reset_to_snapshot(latest[1], previous)
            except InterruptedError as exc:
                assert str(exc) == "simulated before publish"
            else:
                raise AssertionError("Fault injection did not reach publication boundary")
        assert digest(working, logical=True) == before_fault
        assert not list(lab.glob("atlas_reset_*"))
        record("fault_rollback", source_metadata_preserved=(source.stat().st_size, source.stat().st_mtime_ns) == (source_stat.st_size, source_stat.st_mtime_ns))
    except Exception as exc:
        record("failed", error_type=type(exc).__name__)
        raise
    finally:
        stop.set()
        observer.join()
        record("finished")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "backup-dir", "lab", "report"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--package", type=Path, help="Private or relocated original package for the last cut")
    parser.add_argument("--career-id", type=int)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
