"""Exercise native SQLite admission and publication across process boundaries."""

from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from atlas.db import Database
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle9_authority import Authority, StaleGeneration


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
