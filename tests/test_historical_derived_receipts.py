"""Historical imports with completed generations in both storage formats."""

from contextlib import closing, redirect_stdout
import io
import json
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.career_reset import CareerResetService
from atlas.derived_receipt_verification import verify_generation_receipt_scope
from atlas.derived_recovery import plan_derived_recovery
from atlas.derived_recovery_archive import open_archive
from atlas.derived_recovery_execution import recover_derived_states, restore_derived_recovery
from atlas.importer import SnapshotImporter
from atlas.player_dynamics import PlayerDynamicsService
from atlas.repair_database import RepairDatabase
from atlas.world_simulation import WorldSimulationService
from scripts.atlas_cycle6_hybrid import HybridDatabase, HybridImporter, install_database
from scripts.atlas_cycle8_reconciliation import copy_database, materialize
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_cycle9_cutover import worker
from tests import test_operational_recovery as fixtures


class HistoricalDerivedReceiptTests(unittest.TestCase):
    def test_hybrid_restart_resumes_incarnations_without_replaying_the_prefix(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        hybrid = install_database(fixture.root / "hybrid-restart.sqlite3")
        original = HybridImporter(hybrid, None)
        result = original.import_validated(fixture.package("restart", 1), root=None, move_after=False)
        self.assertEqual(result.status, "imported")
        reopened = HybridImporter(HybridDatabase(hybrid.path), None)
        with patch("scripts.atlas_cycle6_hybrid._source_cut", side_effect=AssertionError("prefix replayed")):
            result = reopened.import_validated(fixture.package("restart", 2), root=None, move_after=False)
        self.assertEqual(result.status, "imported")
        with reopened.database.connect() as conn:
            cuts = conn.execute("SELECT COUNT(DISTINCT snapshot_id) FROM player_states").fetchone()[0]
            self.assertEqual(cuts, 2)

    def test_resequence_preserves_original_evidence_and_requires_recovery(self):
        fixture = fixtures.OperationalRecoveryTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        packages = [fixture.package('history', day) for day in (1, 3, 4, 2)]
        packages[2].manifest['ordering'].update(seasonIndex=2, careerDateSort=20260804)
        packages[2].manifest['career'].update(careerDate='2026-08-04', careerDateSort=20260804)
        for factory, importer_type, reopen in ((Database, SnapshotImporter, Database),
                                               (install_database, HybridImporter, HybridDatabase)):
            with self.subTest(format=importer_type.__name__):
                database = factory(fixture.root / (importer_type.__name__ + '.sqlite3'))
                importer = importer_type(database, None)

                def load(package):
                    result = importer.import_validated(package, root=None, move_after=False)
                    self.assertEqual(result.status, 'imported')
                    return result.database_snapshot_id

                first, previous, next_season = [load(package) for package in packages[:3]]
                service = PlayerDynamicsService(database)
                for cut in (first, previous, next_season):
                    service.ensure_snapshot(cut)

                def receipts():
                    with closing(database.connect()) as conn:
                        return [tuple(row) for row in conn.execute(
                            'SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind')]

                original = receipts()
                with patch.object(SnapshotImporter, '_rebuild_entity_lifetimes', side_effect=RuntimeError('rollback')):
                    with self.assertRaisesRegex(RuntimeError, 'rollback'):
                        load(packages[3])
                self.assertEqual(len(receipts()), len(original))
                self.assertTrue(receipts() == original, 'rollback changed original receipt rows')
                inserted = load(packages[3])
                self.assertEqual(len(receipts()), len(original))
                self.assertTrue(receipts() == original, 'historical import changed original receipt rows')

                database = reopen(database.path)
                with closing(database.connect()) as conn:
                    conn.execute('PRAGMA query_only=ON')
                    cut_ids = [row[0] for row in conn.execute('SELECT id FROM snapshots ORDER BY import_sequence')]
                    self.assertEqual(cut_ids, [first, inserted, previous, next_season])
                    inspection = verify_generation_receipt_scope(conn, cut_ids, settings={})
                evidence = {cut['snapshotId']: cut for cut in inspection['cuts']}
                self.assertEqual(evidence[first]['status'], 'verified')
                self.assertEqual(evidence[inserted]['world']['status'], 'missing')
                for cut in (previous, next_season):
                    self.assertEqual(evidence[cut]['world']['status'], 'stale')
                    self.assertEqual(evidence[cut]['world']['changedInputsComponents'], ['snapshot'])
                    self.assertEqual(evidence[cut]['recoveryStatus'], 'pending')
                    with self.assertRaisesRegex(RuntimeError, 'recovery is pending'):
                        WorldSimulationService(database).ensure_snapshot(cut)
                    with self.assertRaisesRegex(RuntimeError, 'recovery is pending'):
                        PlayerDynamicsService(database).ensure_snapshot(cut, recalculate_ids={7})
                self.assertTrue(receipts() == original, 'verification or reads changed receipt rows')

                if importer_type is HybridImporter:
                    with self.assertRaisesRegex(ValueError, 'Reconcile the hybrid generation to A'):
                        recover_derived_states(RepairDatabase(database.path), 1, previous, settings={})
                    with self.assertRaisesRegex(ValueError, 'Reconcile the hybrid generation to A'):
                        CareerResetService(database).reset_to_snapshot(1, previous)
                    lab = fixture.root / 'authority'
                    lab.mkdir()
                    initial_path = lab / 'initial.sqlite3'
                    copy_database(database.path, initial_path)
                    materialize(initial_path)
                    authority = Authority(lab)
                    initial = authority.initialize(initial_path)
                    hybrid = lab / 'hybrid.sqlite3'
                    copy_database(database.path, hybrid)
                    active = authority.switch(initial, lambda _: hybrid)
                    with patch('scripts.atlas_cycle9_cutover.materialize',
                               side_effect=lambda path: materialize(path, fail=True)):
                        with self.assertRaises(RuntimeError):
                            worker(authority, 'reconcile', [])
                    self.assertEqual(authority.current(), active)
                    output = io.StringIO()
                    with redirect_stdout(output), patch('atlas.settings.global_settings_path',
                                                        return_value=lab / 'test-settings.json'):
                        worker(authority, 'reconcile', [])
                    published = json.loads(output.getvalue())
                    self.assertEqual(published['validation']['historical_recovery_pending'], [previous, next_season])
                    self.assertEqual(published['validation']['receipts'], 2)
                    final = authority.current()
                    self.assertEqual(final.epoch, 3)
                    self.assertNotEqual(final.path.name, 'reconciled.sqlite3')
                    database = authority.database(final)
                    self.assertTrue(receipts() == original, 'reconciliation changed pending proof rows')
                    guard = database.write_guard
                else:
                    guard = database.write_guard

                repair = RepairDatabase(database.path)
                with repair.connect() as conn:
                    plan = plan_derived_recovery(conn, 1, previous, settings={})
                self.assertEqual(plan['generation'], {'world': [inserted, previous], 'dynamics': [inserted, previous]})
                self.assertEqual([row['snapshot_id'] for row in plan['historicalPending']], [previous])
                archive = database.path.with_suffix('.undo.sqlite3')
                with guard():
                    result = recover_derived_states(repair, 1, previous, settings={}, apply=True,
                                                    archive_path=archive, expected_plan_sha256=plan['planSha256'])
                self.assertEqual(result['receiptStatus'], 'verified')
                with open_archive(archive) as (conn, _):
                    old = [tuple(row) for row in conn.execute(
                        'SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind')]
                    self.assertTrue(old == [row for row in original if row[0] == previous])
                with repair.connect() as conn:
                    post = verify_generation_receipt_scope(conn, cut_ids, settings={})
                self.assertEqual([cut['status'] for cut in post['cuts']], ['verified', 'verified', 'verified', 'stale'])
                with guard():
                    restore_derived_recovery(repair, archive, 1, previous, settings={}, apply=True)
                self.assertTrue(receipts() == original, 'undo failed to restore original receipt rows')
                with self.assertRaisesRegex(RuntimeError, 'recovery is pending'):
                    PlayerDynamicsService(database).ensure_snapshot(previous)
