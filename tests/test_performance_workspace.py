from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from scripts.performance_workspace import copy_database, trace_derived_services, validate_copy, WORKSPACE_ID


class PerformanceWorkspaceTests(unittest.TestCase):
    def test_optional_trace_preserves_nested_service_calls_and_return_values(self):
        class Service:
            def ensure_snapshot(self, snapshot, *, recalculate_ids=None):
                if snapshot > 1:
                    self.ensure_snapshot(snapshot-1, recalculate_ids=recalculate_ids)
                return (snapshot, recalculate_ids)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = SimpleNamespace(player_dynamics=Service())
            state.player_dynamics.world = Service()
            trace_derived_services(state, root)
            self.assertFalse((root/'derived-events.jsonl').exists())
            self.assertEqual(state.player_dynamics.ensure_snapshot(3,recalculate_ids={7}), (3,{7}))
            self.assertEqual(state.player_dynamics.world.ensure_snapshot(1), (1,None))
            events = [json.loads(line) for line in (root/'derived-events.jsonl').read_text().splitlines()]
            self.assertEqual([row['snapshotId'] for row in events[:3]], [3,2,1])
            self.assertEqual(len(events), 8)
            starts = {row['callId']:row for row in events if row['event']=='started'}
            for event in (row for row in events if row['event']=='finished'):
                self.assertEqual(event['outcome'],'ready')
                self.assertGreaterEqual(event['elapsedMs'],0)
                self.assertEqual(event['snapshotId'],starts[event['callId']]['snapshotId'])
            self.assertNotIn('recalculate_ids', (root/'derived-events.jsonl').read_text())

    def test_optional_trace_records_failure_type_without_error_details_and_reraises(self):
        for exception in (ValueError, KeyboardInterrupt):
            with self.subTest(exception=exception.__name__), tempfile.TemporaryDirectory() as temp:
                def fail(snapshot):
                    raise exception('private_failure_details')
                root = Path(temp)
                state = SimpleNamespace(player_dynamics=SimpleNamespace(
                    ensure_snapshot=fail,world=SimpleNamespace(ensure_snapshot=fail)))
                trace_derived_services(state,root)
                with self.assertRaisesRegex(exception,'private_failure_details'):
                    state.player_dynamics.ensure_snapshot(1)
                contents = (root/'derived-events.jsonl').read_text()
                self.assertNotIn('private_failure_details',contents)
                self.assertEqual(json.loads(contents.splitlines()[-1])['outcome'],exception.__name__)

    def source(self, root):
        path = root / "source.sqlite3"
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE snapshots(id INTEGER PRIMARY KEY,career_id INTEGER,career_date TEXT,
                                   season_index INTEGER,import_sequence INTEGER);
            CREATE TABLE app_settings(key TEXT PRIMARY KEY,value TEXT);
            INSERT INTO snapshots VALUES(1,1,'2026-06-28',1,1);
            INSERT INTO app_settings VALUES('llm_config','fixture_credential_do_not_copy');
            INSERT INTO app_settings VALUES('unrelated','preserve');
        """)
        conn.execute("INSERT INTO snapshots VALUES(2,1,'2026-06-29',1,2)")
        conn.commit()
        return path, conn

    def test_backup_includes_committed_wal_and_uses_one_source_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, writer = self.source(root)
            try:
                self.assertTrue(Path(str(source) + "-wal").exists())
                changed = []

                def during_copy(status, remaining, total):
                    if not changed:
                        writer.execute("INSERT INTO snapshots VALUES(3,1,'2026-06-30',1,3)")
                        writer.commit()
                        changed.append(True)

                directory = root / "measurement"
                manifest = copy_database(source, directory,
                                         {"language": "es-ES", "hideWomensFootball": True,
                                          "unexpected": "not_exported"}, during_copy)
                self.assertEqual(manifest["snapshotCount"], 2)
                with closing(sqlite3.connect(manifest["database"])) as copied:
                    self.assertEqual(copied.execute("SELECT count(*) FROM snapshots").fetchone()[0], 2)
                    self.assertIsNone(copied.execute("SELECT value FROM app_settings WHERE key='llm_config'").fetchone())
                    self.assertEqual(copied.execute("SELECT value FROM app_settings WHERE key='unrelated'").fetchone()[0], "preserve")
                    self.assertEqual(copied.execute("PRAGMA quick_check").fetchone()[0], "ok")
                self.assertEqual(writer.execute("SELECT count(*) FROM snapshots").fetchone()[0], 3)
                self.assertEqual(writer.execute("SELECT value FROM app_settings WHERE key='llm_config'").fetchone()[0],
                                 "fixture_credential_do_not_copy")
                base = directory / "local" / "ProjectAtlasTracker"
                settings = json.loads((base / "global_settings.json").read_text())
                self.assertEqual(settings, {"language": "es-ES", "hideWomensFootball": True})
                registry = json.loads((base / "workspaces.json").read_text())
                self.assertEqual(registry["activeWorkspaceId"], WORKSPACE_ID)
                self.assertTrue(Path(registry["workspaces"][0]["snapshotRoot"]).is_relative_to(directory))
                self.assertEqual(validate_copy(directory)["database"], manifest["database"])
            finally:
                writer.close()

    def test_existing_directory_and_source_parent_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, writer = self.source(root)
            try:
                existing = root / "existing"
                existing.mkdir()
                marker = existing / "keep.txt"
                marker.write_text("preserve")
                with self.assertRaisesRegex(ValueError, "must be new"):
                    copy_database(source, existing)
                with self.assertRaisesRegex(ValueError, "outside"):
                    copy_database(source, root)
                self.assertEqual(marker.read_text(), "preserve")
            finally:
                writer.close()

    def test_disk_guard_does_not_create_an_incomplete_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, writer = self.source(root)
            try:
                target = root / "measurement"
                with patch("scripts.performance_workspace.shutil.disk_usage") as usage:
                    usage.return_value.free = 0
                    with self.assertRaisesRegex(ValueError, "free space"):
                        copy_database(source, target)
                self.assertFalse(target.exists())
            finally:
                writer.close()

    def test_manifest_cannot_redirect_server_to_source_database(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, writer = self.source(root)
            original_env = os.environ.get("LOCALAPPDATA")
            try:
                target = root / "measurement"
                manifest = copy_database(source, target)
                manifest["database"] = str(source)
                (target / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "Invalid isolation"):
                    validate_copy(target)
                self.assertEqual(os.environ.get("LOCALAPPDATA"), original_env)
            finally:
                writer.close()

    def test_real_server_uses_only_the_copy_and_refuses_import_mutations(self):
        from atlas.db import Database
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.sqlite3"
            with patch.dict(os.environ, {"LOCALAPPDATA": str(root / "original-local")}):
                Database(source)
            target = root / "measurement"
            manifest = copy_database(source, target)
            command = [sys.executable, str(Path(__file__).resolve().parents[1] / "scripts" / "performance_workspace.py"),
                       "serve", "--directory", str(target)]
            with (root / "server.log").open("w", encoding="utf-8") as log:
                process = subprocess.Popen(command, stdout=log, stderr=log,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                url = None
                try:
                    deadline = time.monotonic() + 30
                    runtime_path = target / "runtime.json"
                    while time.monotonic() < deadline:
                        if runtime_path.is_file():
                            try:
                                url = json.loads(runtime_path.read_text())["url"]
                                break
                            except json.JSONDecodeError:
                                pass
                        if process.poll() is not None:
                            self.fail("Measurement server exited: " + (root / "server.log").read_text())
                        time.sleep(0.1)
                    self.assertIsNotNone(url, "Measurement server did not become ready")
                    with urllib.request.urlopen(url + "api/status", timeout=10) as response:
                        status = json.load(response)
                    self.assertEqual(status["databasePath"], manifest["database"])
                    self.assertEqual(status["workspace"]["id"], WORKSPACE_ID)
                    self.assertFalse(status["watcherActive"])
                    from atlas.player_dynamics import MODEL_ID
                    self.assertEqual(status['playerDynamics']['model'],MODEL_ID)
                    self.assertFalse(status["benchmarkIsolation"]["automaticImport"])
                    request = urllib.request.Request(url + "api/status", headers={"X-Atlas-Profile": "1"})
                    with urllib.request.urlopen(request, timeout=10) as response:
                        self.assertEqual(response.status, 200)
                    deadline = time.monotonic() + 3
                    while not list((target / "profiles").glob("*.json")) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    summaries = list((target / "profiles").glob("*.json"))
                    self.assertEqual(len(summaries), 1)
                    profile = json.loads(summaries[0].read_text())
                    self.assertEqual(profile["path"], "/api/status")
                    self.assertGreater(profile["sqliteCalls"], 0)
                    for method in ("POST", "PUT", "PATCH", "DELETE"):
                        request = urllib.request.Request(url + "api/scan", data=b"{}", method=method)
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            urllib.request.urlopen(request, timeout=5)
                        self.assertEqual(error.exception.code, 405)
                    with urllib.request.urlopen(urllib.request.Request(
                            url + "api/shutdown", data=b"{}", method="POST"), timeout=5) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(process.wait(timeout=10), 0)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
