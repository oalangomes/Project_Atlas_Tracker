"""Exercise native SQLite admission and publication across process boundaries."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.importer import SnapshotImporter
from scripts.atlas_cycle5_publication import Publication
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority, StaleGeneration
from scripts.atlas_recovery_rehearsal import digest
from scripts.atlas_storage_v2 import check_integrity, reconcile
from scripts.atlas_storage_v2_delta import catch_up, sync_frozen_a
from tests import test_fixture_identity_ingestion as fixtures


WORKER = """
from pathlib import Path
import os
import sqlite3
import sys
from scripts.atlas_cycle9_authority import Authority

root, action = sys.argv[1:]
authority = Authority(Path(root))
current = authority.current()
if action in ('admitted', 'candidate_validated', 'before_commit', 'after_commit'):
    def checkpoint(stage):
        if stage == action:
            os._exit(72)
    authority.switch(current, lambda _: Path(root) / 'h.sqlite3', checkpoint=checkpoint)
elif action == 'write':
    (Path(root) / 'attempt').touch()
    with authority.database(current).transaction() as conn:
        conn.execute("INSERT INTO app_meta VALUES('child_committed','yes')")
elif action == 'kill_writer':
    with authority.database(current).transaction() as conn:
        conn.execute("INSERT INTO app_meta VALUES('child_committed','no')")
        os._exit(73)
"""


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="atlas-authority-")))
        self.authority = Authority(self.root)
        a = self.root / "a.sqlite3"
        Database(a)
        self.initial = self.authority.initialize(a)
        self.hybrid = self.root / "h.sqlite3"
        install_database(self.hybrid)

    def command(self, action):
        return [sys.executable, "-B", "-c", WORKER, str(self.root), action]

    def test_integrity_check_accepts_hybrid_connection_rows(self):
        generation = self.authority.switch(self.initial, lambda _: self.hybrid)
        with self.authority.database(generation).connect() as conn:
            self.assertIsInstance(conn.execute("PRAGMA integrity_check").fetchone(), sqlite3.Row)
            check_integrity(conn)

    def test_workspace_binding_is_scoped_and_archived_generations_do_not_block_reconciliation(self):
        profile = self.root / "profile"
        profile.mkdir()
        dedicated = self.root / "operational"
        dedicated.mkdir()
        authority = Authority(dedicated)
        source = dedicated / "initial.sqlite3"
        Database(source)
        a = authority.initialize(source, workspace_id="ws_existing")
        (profile / "storage-authority.json").write_text(json.dumps(
            {"workspaceId": "ws_existing", "directory": str(dedicated)}), encoding="utf-8")
        bound = Authority.for_workspace(profile, "ws_existing")
        self.assertEqual(bound.current(), a)
        with self.assertRaisesRegex(ValueError, "does not belong"):
            Authority.for_workspace(profile, "ws_different")
        hybrid = install_database(dedicated / "compact.sqlite3")
        h = bound.switch(a, lambda _: hybrid.path)
        source.rename(profile / "retained-initial.sqlite3")
        restored = dedicated / "restored.sqlite3"
        Database(restored)
        self.assertEqual(bound.switch(h, lambda _: restored).path, restored)

    def test_reconciliation_preserves_a_commission_commit_without_import_activity(self):
        generation = self.authority.switch(self.initial, lambda _: self.hybrid)
        db = self.authority.database(generation)
        with db.write_guard(), db.connect() as conn:
            conn.execute("""CREATE TABLE technical_commission_report_cache(
                model TEXT, snapshot_id INTEGER, scope_key TEXT, source_hash TEXT)""")
            conn.execute("INSERT INTO technical_commission_report_cache VALUES('cycle8-control',1,'fixture:7','control')")
            self.assertEqual(conn.execute("SELECT epoch FROM hybrid_writes").fetchone()[0], 0)
        (self.root / "qualification.json").write_text(json.dumps(
            {"baseline": {"bytes": self.initial.path.stat().st_size}}), encoding="utf-8")
        (self.root / "consumers.json").write_text(json.dumps({
            "controlledCommissionReportPublished": {"snapshot_id": 1, "scope_key": "fixture:7", "source_hash": "control"},
        }), encoding="utf-8")
        reconcile(self.root, {})
        result = json.loads((self.root / "reversal.json").read_text(encoding="utf-8"))
        self.assertTrue(result["commissionControlPreserved"])
        self.assertEqual(self.authority.current().format, "A")

    def test_reconciliation_resumes_the_same_materialized_file(self):
        generation = self.authority.switch(self.initial, lambda _: self.hybrid)
        with self.authority.database(generation).transaction() as conn:
            conn.execute("INSERT INTO app_meta VALUES('hybrid_commit','preserved')")
        (self.root / "qualification.json").write_text(json.dumps(
            {"baseline": {"bytes": self.initial.path.stat().st_size}}), encoding="utf-8")
        restored = self.root / "reconciled.sqlite3"
        copy_database(generation.path, restored)
        with self.assertRaisesRegex(ValueError, "no committed A materialization"):
            reconcile(self.root, {}, resume=True)
        self.assertEqual(self.authority.current(), generation)
        stop_after_commit = """
import os
from pathlib import Path
import sqlite3
import sys
from scripts.atlas_cycle8_reconciliation import materialize

path = Path(sys.argv[1])
reader = sqlite3.connect(path)
reader.execute('BEGIN')
reader.execute('SELECT epoch FROM hybrid_writes').fetchone()
materialize(path)
os._exit(74)
"""
        interrupted = subprocess.run([sys.executable, "-B", "-c", stop_after_commit, str(restored)], timeout=15)
        self.assertEqual(interrupted.returncode, 74)
        self.assertGreater(restored.with_name(restored.name + "-wal").stat().st_size, 0)
        verify_receipts = Publication._verify_receipts

        def check_receipt_rows(conn, *args, **kwargs):
            self.assertEqual(conn.execute("SELECT 1 AS expected").fetchone()["expected"], 1)
            return verify_receipts(conn, *args, **kwargs)

        with patch("scripts.atlas_storage_v2.copy_database", side_effect=AssertionError("copy")), \
             patch("scripts.atlas_storage_v2.materialize", side_effect=AssertionError("materialize")), \
             patch.object(Publication, "_verify_receipts", side_effect=check_receipt_rows):
            reconcile(self.root, {}, resume=True)
            current = self.authority.current()
            self.assertEqual((current.format, current.path), ("A", restored))
            reconcile(self.root, {}, resume=True)
            self.assertEqual(self.authority.current(), current)
        result = json.loads((self.root / "reversal.json").read_text(encoding="utf-8"))
        self.assertEqual(result["epoch"], current.epoch)
        with self.authority.database(current).connect() as conn:
            self.assertEqual(conn.execute("SELECT value FROM app_meta WHERE key='hybrid_commit'").fetchone()[0],
                             "preserved")

    def test_catch_up_preserves_stored_writes_in_addition_to_the_snapshot(self):
        fixture = fixtures.FixtureIdentityIngestionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        captures = self.root / "captures"
        baseline = self.root / "intake.sqlite3"
        hybrid_path = self.root / "direct.sqlite3"
        plain = Database(baseline)
        hybrid = install_database(hybrid_path)
        initial = fixture.packet()
        with patch("atlas.importer.utc_now", return_value="2026-01-03T13:00:00Z"):
            SnapshotImporter(plain, fixture.validator).import_folder(initial)
            HybridImporter(hybrid, fixture.validator).import_folder(initial)
        (self.root / "qualification.json").write_text(json.dumps({
            "baseline": {"lastSnapshot": 1, "snapshots": 1, "bytes": baseline.stat().st_size},
            "stages": {"hybrid_qualified": {"normalizedPagesSha256": digest(hybrid_path, logical=True)}},
        }), encoding="utf-8")
        backup = self.root / "backup.sqlite3"
        copy_database(baseline, backup)
        source = Database(backup)
        second = fixture.packet()
        SnapshotImporter(source, fixture.validator).import_folder(second)
        shutil.copytree(second, captures / "imported" / "1" / second.name)
        with source.transaction() as conn:
            conn.execute("INSERT INTO app_meta VALUES('late_write','preserved')")
            conn.execute("""INSERT INTO hub_match_results
                SELECT snapshot_id,fixture_id,'later-capture',2,1,NULL,NULL,'win'
                FROM fixture_observations WHERE snapshot_id=2 LIMIT 1""")
            conn.execute("INSERT INTO hub_season_stat_batches VALUES('later-capture','official','[]')")
        (self.root / "copy-proof.json").write_text(json.dumps({
            "Path": str(backup), "Bytes": backup.stat().st_size, "Snapshots": 2, "Cut": 2,
            "Receipts": 0, "SHA256": digest(backup),
        }), encoding="utf-8")
        stop_before_commit = """
import os
import sqlite3
import sys

connection = sqlite3.connect(sys.argv[1])
connection.execute('PRAGMA cache_size=12')
connection.execute('BEGIN IMMEDIATE')
connection.execute("INSERT INTO app_meta VALUES('interrupted',zeroblob(2097152))")
os._exit(75)
"""
        interrupted = subprocess.run([sys.executable, "-B", "-c", stop_before_commit, str(hybrid_path)], timeout=15)
        self.assertEqual(interrupted.returncode, 75)
        self.assertGreater(hybrid_path.with_name(hybrid_path.name + "-wal").stat().st_size, 0)
        # The tiny fixture is for exact data preservation, not compression sizing.
        with patch("scripts.atlas_storage_v2.allocated",
                   side_effect=lambda path: 1 if path == hybrid_path else path.stat().st_size):
            catch_up(self.root, backup, captures)
            catch_up(self.root, backup, captures)
        with hybrid.read_only(), closing(hybrid.connect()) as conn:
            self.assertEqual(conn.execute("SELECT value FROM app_meta WHERE key='late_write'").fetchone()[0],
                             "preserved")
            self.assertIsNone(conn.execute("SELECT 1 FROM app_meta WHERE key='interrupted'").fetchone())
            self.assertEqual(conn.execute("SELECT count(*) FROM player_states").fetchone()[0], 2)
            self.assertEqual(tuple(conn.execute("""SELECT home_score,away_score,rows_json
                FROM hub_match_results JOIN hub_season_stat_batches USING(capture_id)""").fetchone()), (2, 1, "[]"))
        newer = self.root / "next-cut" / "backup.sqlite3"
        newer.parent.mkdir()
        copy_database(backup, newer)
        third = fixture.packet()
        SnapshotImporter(Database(newer), fixture.validator).import_folder(third)
        shutil.copytree(third, captures / "imported" / "1" / third.name)
        (newer.parent / "copy-proof.json").write_text(json.dumps({
            "Path": str(newer), "Bytes": newer.stat().st_size, "Snapshots": 3, "Cut": 3,
            "Receipts": 0, "SHA256": digest(newer),
        }), encoding="utf-8")
        with patch("scripts.atlas_storage_v2.allocated",
                   side_effect=lambda path: 1 if path == hybrid_path else path.stat().st_size):
            catch_up(self.root, newer, captures)
        self.assertEqual(json.loads((self.root / "catch-up.json").read_text(encoding="utf-8"))["cut"], 3)
        active = self.root / "ws_f5151a33099c" / "atlas_tracker.sqlite3"
        active.parent.mkdir()
        copy_database(newer, active)
        fourth = fixture.packet()
        SnapshotImporter(Database(active), fixture.validator).import_folder(fourth)
        shutil.copytree(fourth, captures / "imported" / "1" / fourth.name)
        active_sha = digest(active)
        backup_sha = digest(newer)
        with patch("atlas.instance_lock.app_data_dir", return_value=self.root / "lock-profile"), \
             patch("scripts.atlas_storage_v2.operational_preflight") as preflight, \
             patch("scripts.atlas_storage_v2.allocated",
                   side_effect=lambda path: 1 if path == hybrid_path else path.stat().st_size):
            with self.assertRaisesRegex(ValueError, "at cut 4; expected 5"):
                sync_frozen_a(self.root, active, captures, 5, phase=lambda _: None)
            sync_frozen_a(self.root, active, captures, 4, phase=lambda _: None)
            sync_frozen_a(self.root, active, captures, 4, phase=lambda _: None)
            self.assertEqual(preflight.call_count, 2)
        proof = json.loads((self.root / "catch-up.json").read_text(encoding="utf-8"))
        self.assertEqual((proof["cut"], proof["independentBackupCut"]), (4, 3))
        self.assertEqual((proof["sourceSha256"], proof["backupSha256"]), (active_sha, backup_sha))
        self.assertEqual((digest(active), digest(newer)), (active_sha, backup_sha))
        final_backup = self.root / "verified-fourth" / "backup.sqlite3"
        final_backup.parent.mkdir()
        copy_database(active, final_backup)
        (final_backup.parent / "integrity-proof.json").write_text(json.dumps({
            "Path": str(final_backup), "Cut": 4, "Snapshots": 4,
            "SHA256": digest(final_backup), "SourceSHA256": active_sha,
            "IntegrityCheck": "ok", "ForeignKeyViolations": 0,
        }), encoding="utf-8")
        fifth = fixture.packet()
        SnapshotImporter(Database(active), fixture.validator).import_folder(fifth)
        shutil.copytree(fifth, captures / "imported" / "1" / fifth.name)
        with patch("atlas.instance_lock.app_data_dir", return_value=self.root / "lock-profile"), \
             patch("scripts.atlas_storage_v2.operational_preflight"), \
             patch("scripts.atlas_storage_v2.allocated",
                   side_effect=lambda path: 1 if path == hybrid_path else path.stat().st_size):
            sync_frozen_a(self.root, active, captures, 5, phase=lambda _: None, verified_baseline=final_backup)
        proof = json.loads((self.root / "catch-up.json").read_text(encoding="utf-8"))
        self.assertEqual((proof["cut"], proof["independentBackupCut"]), (5, 4))

    def test_forced_exit_without_commit_preserves_the_last_authority(self):
        for stage in ("admitted", "candidate_validated", "before_commit"):
            with self.subTest(stage=stage):
                self.assertEqual(subprocess.run(self.command(stage), timeout=15).returncode, 72)
                self.assertEqual(self.authority.current(), self.initial)
                with self.authority.database().transaction() as conn:
                    conn.execute("INSERT OR REPLACE INTO app_meta VALUES('recovered','yes')")
                    conn.execute("DELETE FROM app_meta WHERE key='recovered'")

    def test_forced_exit_after_commit_publishes_the_candidate_on_restart(self):
        db = self.authority.database()
        with closing(db.connect()) as reader:
            reader.execute("BEGIN")
            before = reader.execute("SELECT count(*) FROM snapshots").fetchone()[0]
            self.assertEqual(subprocess.run(self.command("after_commit"), timeout=15).returncode, 72)
            self.assertEqual(reader.execute("SELECT count(*) FROM snapshots").fetchone()[0], before)
            with self.assertRaises(sqlite3.OperationalError):
                reader.execute("INSERT INTO app_meta VALUES('out_of_lease','yes')")
        restarted = Authority(self.root)
        self.assertEqual((restarted.current().epoch, restarted.current().path), (2, self.hybrid.resolve()))
        with self.assertRaises(StaleGeneration), db.transaction():
            self.fail("The old writer must be refused.")
        with restarted.database().transaction() as conn:
            conn.execute("INSERT INTO app_meta VALUES('new_generation','yes')")

    def test_independent_writer_waits_for_admission(self):
        db = self.authority.database()
        with db.transaction() as conn:
            child = subprocess.Popen(self.command("write"))
            self.addCleanup(self.stop, child)
            until = time.monotonic() + 10
            while not (self.root / "attempt").exists() and child.poll() is None and time.monotonic() < until:
                time.sleep(0.02)
            self.assertTrue((self.root / "attempt").exists())
            with self.assertRaises(subprocess.TimeoutExpired):
                child.wait(timeout=0.25)
            self.assertIsNone(conn.execute("SELECT value FROM app_meta WHERE key='child_committed'").fetchone())
        self.assertEqual(child.wait(timeout=15), 0)
        with closing(db.connect()) as conn:
            self.assertEqual(conn.execute("SELECT value FROM app_meta WHERE key='child_committed'").fetchone()[0], "yes")

    def test_forced_writer_exit_rolls_back_and_releases_admission(self):
        self.assertEqual(subprocess.run(self.command("kill_writer"), timeout=15).returncode, 73)
        with self.authority.database().transaction() as conn:
            self.assertIsNone(conn.execute("SELECT value FROM app_meta WHERE key='child_committed'").fetchone())
            conn.execute("INSERT INTO app_meta VALUES('child_committed','recovered')")

    def test_connections_opened_under_admission_are_closed_before_release(self):
        db = self.authority.database()
        with db.write_guard():
            opened = db.connect()
            opened.execute("INSERT INTO app_meta VALUES('closed_before_release','yes')")
            opened.commit()
        with self.assertRaises(sqlite3.ProgrammingError):
            opened.execute("SELECT 1")
        with closing(db.connect()) as reader:
            self.assertEqual(reader.execute("SELECT value FROM app_meta WHERE key='closed_before_release'").fetchone()[0],
                             "yes")

    def test_switch_refuses_changed_source_and_retired_file(self):
        def change_origin(_):
            with closing(sqlite3.connect(self.initial.path)) as conn, conn:
                conn.execute("INSERT INTO app_meta VALUES('outside_registry','yes')")
            return self.hybrid

        with self.assertRaisesRegex(StaleGeneration, "source changed"):
            self.authority.switch(self.initial, change_origin)
        self.assertEqual(self.authority.current(), self.initial)
        with self.assertRaisesRegex(RuntimeError, "Value or SQLite type differs"):
            self.authority.switch(self.initial, lambda _: self.hybrid)
        self.assertEqual(self.authority.current(), self.initial)
        with self.authority.database().transaction() as conn:
            conn.execute("DELETE FROM app_meta WHERE key='outside_registry'")
        new = self.authority.switch(self.initial, lambda _: self.hybrid)
        with self.assertRaisesRegex(ValueError, "cannot be reused"):
            self.authority.switch(new, lambda _: self.initial.path)

    @staticmethod
    def stop(child):
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
