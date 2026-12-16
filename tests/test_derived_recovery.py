"""Recovery previews expose real invalidation scope without modifying legacy data."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.derived_inputs import derived_input_fingerprints
from atlas.derived_receipt_verification import verify_generation_receipt_scope
from atlas.derived_recovery import plan_derived_recovery, derived_recovery_markdown
from atlas.derived_state import invalidate_player_dynamics
from tests import test_visibility_derivatives as fixtures

ROOT = Path(__file__).resolve().parents[1]


class DerivedRecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.VisibilityDerivativeTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture, self.db = fixture, fixture.b.database
        self.settings = json.loads(fixture.preference.read_text())

    def plan(self, sid=2, **kwargs):
        with self.db.connect() as conn:
            return plan_derived_recovery(conn, 1, sid, settings=kwargs.get('settings', self.settings))

    def dump(self):
        with self.db.connect() as conn:
            return list(conn.iterdump())

    @staticmethod
    def insert(conn, table, values):
        conn.execute(f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join('?' for _ in values)})",
                     tuple(values.values()))

    def add_outside_cuts(self):
        with self.db.transaction() as conn:
            original = dict(conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone())
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                         "VALUES(2,'other','other','Other','now','now')")
            for sid, career, season, day in ((3, 1, 1, '2026-03-01'), (4, 1, 2, '2026-08-01'),
                                             (5, 2, 1, '2026-03-01'), (6, 1, 1, '2027-08-01')):
                self.insert(conn, 'snapshots', original | {
                    'id': sid, 'career_id': career, 'season_index': season, 'career_date': day,
                    'career_date_sort': int(day.replace('-', '')), 'import_sequence': sid,
                    'external_snapshot_id': str(sid), 'content_hash': str(sid)})
                for row in conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id=2').fetchall():
                    values = dict(row)
                    values.pop('id')
                    self.insert(conn, 'player_dynamic_states', values | {'snapshot_id': sid, 'career_id': career})
            proof = dict(conn.execute("SELECT * FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='dynamics'").fetchone())
            self.insert(conn, 'derived_generation_receipts', proof | {'snapshot_id': 3})

    def test_verified_chain_needs_no_recovery_or_backup_and_preserves_data(self):
        before = self.dump()
        with patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.settings.SettingsService._read_global_payload', side_effect=AssertionError('explicit settings only')):
            report = self.plan()
        self.assertEqual(report['execution'], 'preview_only')
        self.assertEqual(report['status'], 'no_recovery_needed')
        self.assertEqual(report['generation'], {'world': [], 'dynamics': []})
        self.assertEqual(report['generationReceipts']['checkedNodes'], 4)
        self.assertEqual(report['prerequisites'][0]['observedPlayers'], 8)
        self.assertEqual(report['prerequisites'][0]['observedTeams'], 4)
        self.assertEqual(report['cutsWithoutObservedPlayers'], [])
        self.assertFalse(any(report['storedRowsToBackUp'].values()))
        self.assertEqual(report['outsidePrerequisites'], [])
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.plan()['planSha256'], report['planSha256'])

    def test_legacy_without_table_exposes_later_caches_but_not_other_careers(self):
        self.add_outside_cuts()
        with self.db.transaction() as conn:
            conn.execute('DROP TABLE derived_generation_receipts')
        before = self.dump()
        with patch('atlas.derived_inputs.derived_input_fingerprints', side_effect=AssertionError('no proofs to hash')):
            report = self.plan()
        self.assertFalse(report['receiptStorageAvailable'])
        self.assertEqual(report['generation'], {'world': [1, 2], 'dynamics': [1, 2]})
        self.assertEqual(report['replacementScope'], {'world': [1, 2], 'dynamics': [1, 2, 3, 6]})
        self.assertEqual([row['snapshotId'] for row in report['outsidePrerequisites']], [3, 6])
        self.assertEqual(report['outsideStoredCuts'], 2)
        self.assertEqual(report['storedRowsToBackUp']['player_dynamic_states'], 32)
        self.assertEqual(report['storedReceiptsToBackUp'], {'world': 0, 'dynamics': 0})
        self.assertEqual(self.dump(), before)
        self.assertIn('2 com dinâmica ou comprovantes armazenados', derived_recovery_markdown(report))

    def test_missing_dynamic_proof_preserves_verified_world_and_predecessor(self):
        self.add_outside_cuts()
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='dynamics'")
        report = self.plan()
        self.assertEqual(report['generation'], {'world': [], 'dynamics': [2]})
        self.assertEqual(report['replacementScope']['dynamics'], [2, 3, 6])
        self.assertEqual(report['storedRowsToBackUp']['player_dynamic_states'], 24)
        self.assertEqual(report['storedReceiptsToBackUp'], {'world': 0, 'dynamics': 1})
        self.assertFalse(report['prerequisites'][0]['dynamicReasons'])
        self.assertEqual(report['prerequisites'][1]['dynamicReasons'], ['dynamic_evidence_missing'])

    def test_missing_ancestor_world_requires_dynamic_suffix_and_hashes_each_cut_once(self):
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=1 AND kind='world'")
        with patch('atlas.derived_inputs.derived_input_fingerprints', wraps=derived_input_fingerprints) as calculate:
            report = self.plan()
        self.assertEqual(sorted(call.args[1] for call in calculate.call_args_list), [1, 2])
        self.assertEqual(report['generation'], {'world': [1], 'dynamics': [1, 2]})
        self.assertIn('predecessor_recovery', report['prerequisites'][1]['dynamicReasons'])
        self.assertEqual(report['storedRowsToBackUp']['atlas_world_simulation_runs'], 1)

    def test_preview_matches_existing_invalidator_including_other_season_index_dependency(self):
        self.add_outside_cuts()
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='dynamics'")
        report = self.plan()
        with self.db.transaction() as conn:
            before = {row[0] for row in conn.execute('SELECT DISTINCT snapshot_id FROM player_dynamic_states')}
            invalidate_player_dynamics(conn, report['generation']['dynamics'])
            after = {row[0] for row in conn.execute('SELECT DISTINCT snapshot_id FROM player_dynamic_states')}
        self.assertEqual(sorted(before - after), report['replacementScope']['dynamics'])
        self.assertEqual(after, {1, 4, 5})

    def test_canonical_predecessors_are_not_truncated_by_season_index(self):
        with self.db.transaction() as conn:
            conn.execute('UPDATE snapshots SET season_index=9 WHERE id=2')
        report = self.plan()
        self.assertEqual([cut['snapshotId'] for cut in report['prerequisites']], [1, 2])
        self.assertIn(2, report['generation']['dynamics'])

    def test_empty_new_season_is_explicit_without_guessing_previous_season(self):
        self.add_outside_cuts()
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=4')
        report = self.plan(4)
        self.assertEqual([cut['snapshotId'] for cut in report['prerequisites']], [4])
        self.assertEqual(report['generation'], {'world': [4], 'dynamics': [4]})
        self.assertFalse(any(report['storedRowsToBackUp'].values()))
        self.assertEqual(report['status'], 'recovery_required')
        self.assertEqual(report['cutsWithoutObservedPlayers'], [4])

    def test_settings_mismatch_is_reviewed_without_reading_live_configuration(self):
        settings = self.settings | {'hideWomensFootball': False}
        report = self.plan(settings=settings)
        self.assertEqual(report['generation'], {'world': [1, 2], 'dynamics': [1, 2]})
        self.assertNotEqual(report['settingsPayloadSha256'], self.plan()['settingsPayloadSha256'])

    def test_scope_validation_and_read_transaction_restore_callers_factory(self):
        with self.db.connect() as conn:
            conn.row_factory = None
            conn.execute('BEGIN')
            report = plan_derived_recovery(conn, 1, 2, settings=self.settings)
            self.assertEqual(report['status'], 'no_recovery_needed')
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            for career, sid in ((2, 2), (1, 999), (0, 2), (1, True)):
                with self.assertRaises(ValueError):
                    plan_derived_recovery(conn, career, sid, settings=self.settings)
                self.assertTrue(conn.in_transaction)
                self.assertIsNone(conn.row_factory)
            with self.assertRaises(ValueError):
                plan_derived_recovery(conn, 1, 2, settings=None)

    def test_receipt_scope_validates_careers_and_reuses_shared_graph(self):
        self.add_outside_cuts()
        with self.db.connect() as conn:
            for ids in ([], [True], [0], [999], [1, 5]):
                with self.assertRaises(ValueError):
                    verify_generation_receipt_scope(conn, ids, settings=self.settings)
            with patch('atlas.derived_inputs.derived_input_fingerprints', wraps=derived_input_fingerprints) as calculate:
                result = verify_generation_receipt_scope(conn, [1, 2, 1], settings=self.settings)
        self.assertEqual([cut['snapshotId'] for cut in result['cuts']], [1, 2])
        self.assertEqual(result['checkedNodes'], 4)
        self.assertEqual(sorted(call.args[1] for call in calculate.call_args_list), [1, 2])

    def test_cli_requires_explicit_scope_protects_inputs_and_never_offers_apply(self):
        folder = self.db.path.parent
        output, markdown = folder / 'recovery.json', folder / 'recovery.md'
        command = [sys.executable, str(ROOT / 'scripts/audit_derived_states.py'), '--database', str(self.db.path),
                   '--recovery-plan', '--output', str(output)]
        options = ['--career-id', '1', '--snapshot-id', '2', '--settings', str(self.fixture.preference)]
        for invalid in ([], options + ['--verify-receipts'], options + ['--apply'],
                        options + ['--output', str(self.db.path)], options + ['--output', str(self.fixture.preference)],
                        options + ['--markdown', str(output)]):
            completed = subprocess.run(command + invalid, capture_output=True)
            self.assertNotEqual(completed.returncode, 0)
            self.assertFalse(output.exists())
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        completed = subprocess.run(command + options + ['--markdown', str(markdown)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(report['status'], 'no_recovery_needed')
        self.assertEqual(json.loads(completed.stdout)['generation'], {'world': [], 'dynamics': []})
        self.assertIn('Somente leitura', markdown.read_text(encoding='utf-8'))
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
