from contextlib import closing
from pathlib import Path
import sqlite3
import unittest

from scripts.storage_player_state_incremental import Projection
from scripts.storage_player_state_migration import published_sidecar, rollback, stage
from scripts.atlas_recovery_rehearsal import digest
from tests import test_operational_recovery as samples


class Cycle4StorageTests(unittest.TestCase):
    def setUp(self):
        self.fixture = samples.OperationalRecoveryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_projection_keeps_transfer_renewal_academy_and_reused_ea_id_distinct(self):
        fixture = self.fixture
        source = fixture.db.path
        sidecar = Projection(fixture.root / "player-sidecar.sqlite3")
        collider = lambda _row: b"collision"
        sidecar.apply(source, fingerprint_of=collider)
        youth = fixture.package("a", 3)
        (youth.path / "youth_players.csv").write_text("player_id,display_name,overall\n8,Youth,61\n", encoding="utf-8")
        first_seen = fixture.load(youth).database_snapshot_id
        sidecar.apply(source, fingerprint_of=collider)
        promoted = fixture.package("a", 4)
        (promoted.path / "players.csv").write_text(
            "player_id,display_name,team_id,overall,contract_valid_until\n"
            "7,Player a,20,62,2028\n8,Youth,10,62,2029\n", encoding="utf-8")
        (promoted.path / "contracts.csv").write_text("player_id,team_id,wage\n7,20,500\n", encoding="utf-8")
        senior = fixture.load(promoted).database_snapshot_id
        with self.assertRaisesRegex(RuntimeError, "Injected interruption"):
            sidecar.apply(source, fail_after=1, fingerprint_of=collider)
        sidecar.apply(source, hold_reader=True, fingerprint_of=collider)
        replacement = fixture.package("a", 5)
        (replacement.path / "players.csv").write_text("player_id,display_name,team_id,overall\n7,New Person,20,62\n",
                                                      encoding="utf-8")
        recycled = fixture.load(replacement).database_snapshot_id
        sidecar.apply(source, fingerprint_of=collider)
        self.assertEqual(sidecar.verify(source), 7)
        with closing(sqlite3.connect(sidecar.path)) as conn:
            rows = conn.execute("""SELECT o.ea_player_id,o.incarnation,o.team_ea_id,v.contract_valid_until
                FROM observations o JOIN versions v ON v.id=o.version_id
                WHERE o.snapshot_id=? ORDER BY o.ea_player_id""", (senior,)).fetchall()
            self.assertEqual(rows, [(7, fixture.a1.database_snapshot_id, 20, "2028"), (8, first_seen, 10, "2029")])
            self.assertEqual(conn.execute("SELECT incarnation FROM observations WHERE snapshot_id=?", (recycled,)).fetchone(),
                             (recycled,))
        with fixture.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT wage FROM contract_states WHERE snapshot_id=? AND player_ea_id=7",
                                          (senior,)).fetchone()[0], 500)

    def test_publish_resume_reversal_and_source_drift(self):
        fixture = self.fixture
        source = Path(fixture.db.create_backup("migration"))
        work = fixture.root / "migration"
        before, files = digest(source), fixture.packages()
        for step in ("before", "during", "validation", "after"):
            with self.subTest(step=step):
                with self.assertRaisesRegex(RuntimeError, "Injected"):
                    stage(source, work, fail_at=step)
                found = published_sidecar(work, source)
                self.assertEqual(found is not None, step == "after")
                if step == "before":
                    (work / "stage").mkdir()
                    (work / "stage" / "uncommitted").write_bytes(b"crash before SQLite metadata")
        target = stage(source, work)
        self.assertEqual(len(list(work.glob("incomplete-*/uncommitted"))), 1)
        self.assertEqual(published_sidecar(work, source), target)
        with closing(sqlite3.connect(target)) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM player_states").fetchone(), (3,))
        rollback(work)
        self.assertIsNone(published_sidecar(work, source))
        self.assertTrue(target.exists())
        self.assertEqual(digest(source), before)
        self.assertEqual(fixture.packages(), files)
        with closing(sqlite3.connect(source)) as conn, conn:
            conn.execute("CREATE TABLE drift(x)")
        with self.assertRaisesRegex(ValueError, "Manifest or source changed"):
            stage(source, work)
