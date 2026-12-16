"""Legacy databases can contain signed generations predating historical marks."""

import sqlite3
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.derived_receipt_verification import verify_generation_receipt_scope
from atlas.derived_legacy_review import review_legacy_scope
from atlas.derived_receipts import HistoricalRecoveryPending
from atlas.derived_recovery_execution import recover_derived_states, restore_derived_recovery
from atlas.importer import SnapshotImporter
from atlas.player_dynamics import PlayerDynamicsService
from atlas.player_finance import PlayerFinanceService
from atlas.repair_database import RepairDatabase
from tests import test_operational_recovery as fixtures


class LegacyDerivedReviewTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.database = Database(fixture.root / 'legacy.sqlite3')
        self.fixture = fixture
        importer = SnapshotImporter(self.database, None)

        def load(day):
            return importer.import_validated(fixture.package('legacy', day), root=None,
                                             move_after=False).database_snapshot_id

        self.first, self.affected, self.later = [load(day) for day in (1, 3, 4)]
        PlayerDynamicsService(self.database).ensure_snapshot(self.later)
        with patch('atlas.importer.record_resequenced_generations'), \
                patch('atlas.importer.invalidate_player_dynamics'):
            self.inserted = load(2)
        with self.database.transaction() as conn:
            conn.execute('DROP TABLE derived_historical_pending')
            conn.execute('DROP TABLE IF EXISTS derived_legacy_review')
            conn.execute("DELETE FROM app_meta WHERE key='derived_legacy_review_revision'")

    def test_empty_marks_cannot_make_preexisting_generation_ready(self):
        with self.database.connect() as conn:
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM sqlite_schema WHERE name='derived_historical_pending'").fetchone())
            proof = verify_generation_receipt_scope(conn, [self.affected, self.later], settings={})
        self.assertTrue(all(cut['world']['status'] == 'stale' for cut in proof['cuts']))
        with Database(self.database.path).connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM derived_historical_pending').fetchone()[0], 0)
            for cut in (self.affected, self.later):
                status, estimate = PlayerDynamicsService(self.database).stored_player(conn, cut, 7)
                self.assertEqual(status['state'], 'recovery_pending')
                self.assertIsNone(estimate)

    def reopen(self):
        self.database = Database(self.database.path)
        self.service = PlayerDynamicsService(self.database)

    def review(self):
        with self.database.connect() as conn:
            return review_legacy_scope(conn, 1, self.later, settings={})

    def state(self, conn, cut):
        return self.service.stored_player(conn, cut, 7)[0]

    def test_controls_receipts_and_existing_consumers_without_regeneration(self):
        self.reopen()
        report = self.review()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.first)['state'], 'ready')
            self.assertEqual(self.state(conn, self.affected)['worldEvidence'], 'stale')
            self.assertEqual(self.state(conn, self.later)['worldEvidence'], 'stale')
            recorded = conn.execute('SELECT COUNT(*) FROM derived_generation_receipts').fetchone()[0]
            old = conn.execute('SELECT * FROM snapshots WHERE id=?', (self.affected,)).fetchone()
            finance = PlayerFinanceService(self.database, None, None, self.service)
            with patch.object(self.service, 'ensure_snapshot', side_effect=AssertionError('implicit generation')):
                self.assertEqual(finance.comparison_many(conn, old, [7]), {})
                with self.assertRaises(HistoricalRecoveryPending):
                    self.service.scouting_board(self.affected)
        self.assertEqual(report['status'], 'stale')
        with self.database.transaction() as conn:
            conn.execute("UPDATE derived_generation_receipts SET input_version='old' WHERE snapshot_id=? AND kind='world'",
                         (self.affected,))
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=? AND kind='dynamics'",
                         (self.later,))
        self.review()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.affected)['worldEvidence'], 'incompatible')
            self.assertEqual(self.state(conn, self.later)['evidence'], 'missing')
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM derived_generation_receipts').fetchone()[0], recorded-1)

    def test_revision_revoke_is_atomic_and_uncommitted_review_is_recoverable(self):
        self.reopen()
        with patch('atlas.derived_legacy_review.publish_legacy_review', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.review()
        self.reopen()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.first)['evidence'], 'not_audited')
        self.review()
        with self.database.connect() as reader:
            reader.execute('BEGIN')
            self.assertEqual(self.state(reader, self.first)['state'], 'ready')
            with self.database.transaction() as writer:
                writer.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at)"
                               " VALUES (1,100,'Alias alterado','now','now')")
            self.assertEqual(self.state(reader, self.first)['state'], 'ready')
        self.reopen()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.first)['evidence'], 'not_audited')
        self.review()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.first)['worldEvidence'], 'stale')

    def test_recovery_and_undo_restore_original_evidence_and_pending(self):
        self.reopen()
        self.review()
        adapter = RepairDatabase(self.database.path)
        archive = self.database.path.with_suffix('.undo.sqlite3')
        with sqlite3.connect(self.database.path) as conn:
            before = conn.execute('SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind').fetchall()
        plan = recover_derived_states(adapter, 1, self.later, settings={})['plan']
        result = recover_derived_states(adapter, 1, self.later, settings={}, archive_path=archive,
                                        expected_plan_sha256=plan['planSha256'], apply=True)
        self.assertEqual(result['receiptStatus'], 'verified')
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.affected)['state'], 'ready')
        restore_derived_recovery(adapter, archive, 1, self.later, settings={}, apply=True)
        self.review()
        with self.database.connect() as conn:
            after = [tuple(row) for row in conn.execute(
                'SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind')]
            self.assertEqual(before, after)
            self.assertEqual(self.state(conn, self.affected)['worldEvidence'], 'stale')

    def test_world_verification_does_not_make_unverified_dependencies_ready(self):
        self.reopen()
        with self.database.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=? AND kind='world'",
                         (self.first,))
            # The first cut still has its signed dynamics output and identical inputs.
        self.review()
        with self.database.connect() as conn:
            self.assertEqual(self.state(conn, self.first)['evidence'], 'dependencies_unverified')
            self.assertEqual(self.state(conn, self.first)['worldEvidence'], 'missing')
