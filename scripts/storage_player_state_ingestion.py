"""Exercise native FC26 imports and materialize their exact player rows in A/B/D."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Event, Thread
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.career_reset import CareerResetService
from atlas.club_names import ClubNameService
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.media_identity import MediaIdentityMixin
from atlas.server_http import ApiHandler, AtlasHttpServer
from atlas.settings import SettingsService
from scripts.storage_player_states_prototype import run as materialize


def record_import(importer, folder):
    start = time.monotonic()
    outcome = importer.import_folder(folder)
    return {**outcome.__dict__, "wall_s": time.monotonic() - start}


def read_during_import(importer, package):
    stepped, resume = Event(), Event()
    original = importer._import_optional_files

    def hold_write(*args, **kwargs):
        stepped.set()
        original(*args, **kwargs)
        if not resume.wait(30):
            raise TimeoutError("Reader did not release the lab writer")

    media = MediaIdentityMixin()
    media.database = importer.database
    state = SimpleNamespace(database=importer.database, media=media, settings=SettingsService(importer.database),
                            club_names=ClubNameService(importer.database))
    count = "SELECT count(*) FROM snapshots"
    with AtlasHttpServer(("127.0.0.1", 0), state) as server:
        server.RequestHandlerClass = ApiHandler
        url = f"http://127.0.0.1:{server.server_port}/api/snapshots/1/squad?view=roster"
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()

        def sample():
            start = time.monotonic()
            with urlopen(url, timeout=30) as response:
                body = response.read()
            return {"wall_ms": (time.monotonic() - start) * 1000, "sha256": hashlib.sha256(body).hexdigest()}

        try:
            baseline = sample()
            with patch.object(importer, "_import_optional_files", side_effect=hold_write):
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(record_import, importer, package)
                    try:
                        assert stepped.wait(30), "Writer did not reach the publication boundary"
                        with importer.database.connect() as reader:
                            reader.execute("BEGIN")
                            assert reader.execute(count).fetchone()[0] == 1
                            overlap = sample()
                            assert overlap["sha256"] == baseline["sha256"]
                            resume.set()
                            outcome = future.result(timeout=40)
                            assert outcome["status"] == "imported"
                            assert reader.execute(count).fetchone()[0] == 1
                    finally:
                        resume.set()
        finally:
            server.shutdown()
            thread.join()
    with importer.database.connect() as reader:
        assert reader.execute(count).fetchone()[0] == 2
    return {**outcome, "roster_before_import": baseline, "roster_during_import": overlap}


def copy_metrics(path, destination):
    start = time.monotonic()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source, \
         closing(sqlite3.connect(destination)) as backup:
        source.backup(backup)
        copied = time.monotonic()
        with closing(sqlite3.connect(destination.with_name("restored.sqlite3"))) as restored:
            backup.backup(restored)
            reopened = time.monotonic()
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert restored.execute("PRAGMA foreign_key_check").fetchone() is None
            assert restored.execute("SELECT count(*) FROM player_states").fetchone() == source.execute("SELECT count(*) FROM player_states").fetchone()
    return {"backup_s": copied - start, "restore_s": reopened - copied, "integrity_s": time.monotonic() - reopened,
            "backup_bytes": destination.stat().st_size}


def run(lab, packages, order="ABDDAB"):
    os.environ["USERPROFILE"] = str(lab / "profile")
    os.environ["LOCALAPPDATA"] = str(lab / "local")
    validator = SnapshotValidator(SnapshotContract(ROOT / "schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json"))
    database = Database(lab / "intake.sqlite3")
    importer = SnapshotImporter(database, validator)
    early, middle, latest = packages
    imports = [record_import(importer, middle), read_during_import(importer, latest),
               record_import(importer, latest), record_import(importer, early)]
    assert [row["status"] for row in imports] == ["imported", "imported", "duplicate", "imported"]
    with database.connect() as conn:
        timeline = [tuple(row) for row in conn.execute("SELECT id,career_id,career_date,import_sequence FROM snapshots ORDER BY import_sequence")]
        assert [row[0] for row in timeline] == [3, 1, 2]
        assert len({row[1] for row in timeline}) == 1
        assert conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
    measured = []
    for index, variant in enumerate(order):
        directory = lab / f"{index}-{variant}"
        started = time.monotonic()
        report = materialize(database.path, directory, variant)
        sidecar = directory / "players.sqlite3"
        report["sidecar_total_wall_s"] = time.monotonic() - started
        report["backup"] = copy_metrics(sidecar, directory / "backup.sqlite3")
        with sidecar.open("rb") as stream:
            report["file_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        measured.append(report)
        print(f"{index} {variant}", flush=True)
    reset = CareerResetService(database).reset_to_snapshot(timeline[1][1], timeline[1][0])
    assert reset["removedSnapshots"] == 1 and reset["rawFilesMoved"] == reset["rawFilesDeleted"] == 0
    reopened = Database(database.path)
    with reopened.connect() as conn:
        assert conn.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 2
    reimported = record_import(SnapshotImporter(reopened, validator), latest)
    assert reimported["status"] == "imported" and reimported["snapshot_id"] == imports[1]["snapshot_id"]
    with reopened.connect() as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchone() is None
        assert conn.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 3
    return {"imports": imports, "timeline": timeline, "held_reader_survived_commit": True, "variants": measured,
            "reset_retained_cuts": reset["retainedSnapshots"], "reopened_and_reimported": reimported}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", type=Path, nargs=3, help="earliest, middle and latest in temporal order")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-sidecars", action="store_true")
    parser.add_argument("--order", default="ABDDAB")
    args = parser.parse_args()
    if set(args.order) - set("ABD"):
        parser.error("sidecar order may contain only A, B and D")
    with tempfile.TemporaryDirectory(prefix="atlas-arm02-import-") as tmp:
        report = run(Path(tmp), [folder.resolve(strict=True) for folder in args.packages], "" if args.skip_sidecars else args.order)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
