"""Structural cache audits must distinguish version coverage from full freshness."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.derived_state_audit import audit_derived_states, derived_state_markdown, DYNAMIC_MODEL, WORLD_MODEL
from atlas.player_dynamics import PlayerDynamicsService
from atlas.indicator_catalog import SOURCES
from tests import test_operational_recovery as fixtures
from tests import test_reused_estimate_repair as identity_fixtures

ROOT = Path(__file__).resolve().parents[1]


class DerivedStateAuditTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        PlayerDynamicsService(self.db).ensure_snapshot(fixture.a2.database_snapshot_id)

    def audit(self, career=1, snapshot=None, **kwargs):
        with self.db.connect() as conn:
            return audit_derived_states(conn, career, snapshot, **kwargs)

    def test_aligned_versions_and_ids_remain_unverified_without_input_signature(self):
        before, packages = self.fixture.facts(), self.fixture.packages()
        with patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.settings.SettingsService._read_global_payload', side_effect=AssertionError('no migration')):
            report = self.audit()
        self.assertEqual(report['status'], 'unverified')
        self.assertEqual(report['counts']['snapshots'], 2)
        self.assertEqual(report['counts']['dynamicAlignedCuts'], 2)
        self.assertEqual(report['counts']['worldAlignedCuts'], 2)
        self.assertEqual(report['inputFingerprint'], 'not_available')
        self.assertTrue(set(report['catalogSources']) <= SOURCES.keys())
        self.assertEqual(report['worldContext']['status'], 'not_provided')
        self.assertIn('não comprovam', derived_state_markdown(report))
        self.assertEqual(self.fixture.facts(), before)
        self.assertEqual(self.fixture.packages(), packages)

    def test_old_and_absent_dynamic_states_are_pending_without_repair(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE player_dynamic_states SET model_version='atlas-dynamic-performance-v12' WHERE snapshot_id=1")
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
        before = self.fixture.facts()
        report = self.audit()
        self.assertEqual([item['dynamics']['status'] for item in report['cuts']], ['outdated', 'absent'])
        self.assertEqual(report['counts']['missingCurrentPlayers'], 2)
        self.assertEqual(report['status'], 'pending')
        self.assertEqual(self.fixture.facts(), before)

    def test_equal_counts_with_wrong_player_or_career_do_not_pass(self):
        with self.db.transaction() as conn:
            conn.execute('UPDATE player_dynamic_states SET player_ea_id=999 WHERE snapshot_id=1')
            conn.execute('UPDATE player_dynamic_states SET career_id=2 WHERE snapshot_id=2')
        report = self.audit()
        self.assertEqual(report['status'], 'review')
        first, second = [item['dynamics'] for item in report['cuts']]
        self.assertEqual(first['rowsByVersion'], {DYNAMIC_MODEL: 1})
        self.assertEqual(first['missingPlayerExamples'], [7])
        self.assertEqual(first['unexpectedPlayerExamples'], [999])
        self.assertEqual(second['wrongCareerRows'], 1)
        self.assertEqual(report['counts']['reviewCuts'], 2)

    def test_world_marker_counts_must_match_actual_rows(self):
        with self.db.transaction() as conn:
            conn.execute('UPDATE atlas_world_simulation_runs SET league_row_count=1,player_row_count=2 WHERE snapshot_id=1')
        report = self.audit(snapshot=1)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['cuts'][0]['world']['issues'], ['league_row_count_mismatch', 'player_row_count_mismatch'])

    def test_rows_without_marker_are_unmarked_not_fresh_or_corrupt(self):
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM atlas_world_simulation_runs WHERE snapshot_id=1')
            conn.execute("INSERT INTO atlas_league_simulations VALUES(1,13,'League',10,'Club',1,0,0,0,0,0,0,0,'simulated',1,?,'{}','now','now')",
                         (WORLD_MODEL,))
        report = self.audit(snapshot=1)
        self.assertEqual(report['status'], 'pending')
        self.assertEqual(report['cuts'][0]['world']['status'], 'unmarked')
        self.assertEqual(report['counts']['worldLeagueRows'], 1)

    def test_old_world_version_is_outdated_and_mixed_marker_rows_need_review(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE atlas_world_simulation_runs SET model_version='atlas-world-simulation-v5' WHERE snapshot_id=1")
        self.assertEqual(self.audit(snapshot=1)['cuts'][0]['world']['status'], 'outdated')
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO atlas_league_simulations VALUES(1,13,'League',10,'Club',1,0,0,0,0,0,0,0,'simulated',1,?,'{}','now','now')",
                         (WORLD_MODEL,))
            conn.execute('UPDATE atlas_world_simulation_runs SET league_row_count=1 WHERE snapshot_id=1')
        self.assertIn('world_row_marker_model_mismatch', self.audit(snapshot=1)['cuts'][0]['world']['issues'])

    def test_visibility_uses_explicit_payload_with_shared_rules_without_migration(self):
        tracked = {'hideWomensFootball': True, 'worldVisibilityCacheVersion': 1}
        with patch('atlas.settings.global_settings_path', side_effect=AssertionError('no ambient config')):
            report = self.audit(snapshot=1, settings=tracked)
        self.assertEqual(report['worldContext']['status'], 'tracked')
        self.assertFalse(report['cuts'][0]['world']['contextMatches'])
        with self.db.transaction() as conn:
            conn.execute('UPDATE atlas_world_simulation_runs SET model_version=? WHERE snapshot_id=1',
                         (WORLD_MODEL + '|visibility-v1:1',))
        self.assertEqual(self.audit(snapshot=1, settings=tracked)['cuts'][0]['world']['status'], 'aligned')
        legacy = self.audit(snapshot=2, settings={'hideWomensFootball': False})
        self.assertEqual(legacy['worldContext']['status'], 'legacy_untracked')
        self.assertEqual(legacy['status'], 'unverified')

    def test_identity_gate_reuses_real_recycled_id_evidence_without_regeneration(self):
        fixture = identity_fixtures.ReusedEstimateRepairTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        before = self.fixture.facts(fixture.db.path)
        with fixture.db.connect() as conn:
            report = audit_derived_states(conn, 1, 4)
        dynamic = report['cuts'][0]['dynamics']
        self.assertEqual(dynamic['status'], 'identity_pending')
        self.assertEqual(dynamic['identityPlayerExamples'], [460011])
        self.assertEqual(self.fixture.facts(fixture.db.path), before)

    def test_unreadable_reused_identity_is_explicitly_unverified(self):
        fixture = identity_fixtures.ReusedEstimateRepairTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with fixture.db.transaction() as conn:
            conn.execute("UPDATE player_dynamic_states SET breakdown_json='[]' WHERE snapshot_id=4 AND player_ea_id=460011")
        with fixture.db.connect() as conn:
            report = audit_derived_states(conn, 1, 4)
        dynamic = report['cuts'][0]['dynamics']
        self.assertEqual(dynamic['status'], 'identity_unverified')
        self.assertEqual(dynamic['identityUnverifiedReason'], 'unreadable_identity_evidence')

    def test_missing_canonical_sequence_is_not_replaced_by_snapshot_id(self):
        with self.db.connect() as conn:
            # The current schema rejects NULL. Project an unordered legacy read
            # without weakening constraints or changing stored snapshots.
            conn.execute('CREATE TEMP VIEW snapshots AS SELECT id,career_id,career_date,'
                         'NULL import_sequence FROM main.snapshots')
            dynamic = audit_derived_states(conn, 1, 1)['cuts'][0]['dynamics']
        self.assertEqual(dynamic['status'], 'identity_unverified')
        self.assertEqual(dynamic['identityUnverifiedReason'], 'missing_import_sequence')

    def test_factory_outer_transaction_scope_and_empty_database_are_preserved(self):
        with self.db.connect() as conn:
            conn.row_factory = None
            conn.execute('BEGIN')
            self.assertEqual(audit_derived_states(conn, 1, 1)['counts']['snapshots'], 1)
            self.assertIsNone(conn.row_factory)
            self.assertTrue(conn.in_transaction)
            with self.assertRaises(ValueError):
                audit_derived_states(conn, 2, 1)
            self.assertIsNone(conn.row_factory)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
        empty = Database(self.fixture.root / 'empty.sqlite3')
        with empty.connect() as conn:
            self.assertEqual(audit_derived_states(conn)['status'], 'empty')

    def test_cli_utf8_settings_and_output_guards_preserve_inputs(self):
        output, markdown, settings = [self.fixture.root / name for name in ('audit.json', 'audit.md', 'settings.json')]
        settings.write_text('{"hideWomensFootball":false,"language":"pt-BR"}', encoding='utf-8')
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        settings_before = settings.read_bytes()
        command = [sys.executable, str(ROOT / 'scripts/audit_derived_states.py'), '--database', str(self.db.path),
                   '--career-id', '1', '--settings', str(settings)]
        completed = subprocess.run(command + ['--output', str(output), '--markdown', str(markdown)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(report['status'], 'unverified')
        self.assertEqual(report['worldContext']['settingsSha256'], hashlib.sha256(settings_before).hexdigest())
        self.assertIn('não comprovam', markdown.read_text(encoding='utf-8'))
        for target, extra in ((self.db.path, []), (Path(str(self.db.path) + '-journal'), []),
                              (settings, []), (output, ['--markdown', str(output)])):
            with self.subTest(target=target):
                failed = subprocess.run(command + ['--output', str(target), *extra], capture_output=True)
                self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(settings.read_bytes(), settings_before)
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
