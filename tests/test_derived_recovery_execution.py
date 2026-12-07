"""Actual recovery and undo must be transactional, scoped and resistant to drift."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.derived_recovery_execution import RepairDatabase, recover_derived_states, restore_derived_recovery
from atlas.derived_recovery_archive import TABLES, open_archive, update_archive
from atlas.derived_receipt_verification import verify_generation_receipts
from atlas.player_dynamics import PlayerDynamicsService
from tests import test_derived_recovery as fixtures

ROOT = Path(__file__).resolve().parents[1]


class RecoveryExecutionTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DerivedRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db, self.settings = fixture, fixture.db, fixture.settings
        self.adapter = RepairDatabase(self.db.path)
        self.archive = self.db.path.parent / 'undo.sqlite3'

    def tables(self):
        with self.db.connect() as conn:
            names = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name<>'sqlite_sequence'")]
            result = {}
            for name in names:
                schema = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
                keys = [row['name'] for row in sorted(schema, key=lambda row: row['pk']) if row['pk']]
                order = ','.join('"' + key + '"' for key in keys) or 'rowid'
                result[name] = [tuple(row) for row in conn.execute(f'SELECT * FROM "{name}" ORDER BY {order}')]
            return result

    def legacy(self, missing_table=False):
        with self.db.transaction() as conn:
            conn.execute('UPDATE player_dynamic_states SET model_version=\'atlas-dynamic-performance-v12\'')
            conn.execute('DROP TABLE derived_generation_receipts' if missing_table else 'DELETE FROM derived_generation_receipts')

    def preview(self):
        return recover_derived_states(self.adapter, 1, 2, settings=self.settings)['plan']

    def recover(self, plan=None):
        return recover_derived_states(self.adapter, 1, 2, settings=self.settings, archive_path=self.archive,
                                      expected_plan_sha256=(plan or self.preview())['planSha256'], apply=True)

    def restore(self, apply=True):
        return restore_derived_recovery(self.adapter, self.archive, 1, 2, settings=self.settings, apply=apply)

    def test_actual_legacy_recovery_verifies_graph_and_restore_returns_exact_rows(self):
        self.fixture.add_outside_cuts()
        self.legacy()
        before = self.tables()
        result = self.recover()
        self.assertTrue(result['applied'])
        self.assertEqual(result['receiptStatus'], 'verified')
        self.assertEqual(result['checkedNodes'], 4)
        self.assertEqual(result['outsideStoredCutsInvalidated'], 2)
        after = self.tables()
        for table in before.keys() - set(TABLES):
            self.assertEqual(after[table], before[table], table)
        with self.db.connect() as conn:
            self.assertEqual(verify_generation_receipts(conn, 2, settings=self.settings)['status'], 'verified')
            self.assertEqual({row[0] for row in conn.execute('SELECT DISTINCT snapshot_id FROM player_dynamic_states')}, {1, 2, 4, 5})
        self.assertEqual(self.restore(apply=False)['status'], 'restore_ready')
        self.assertEqual(self.tables(), after)
        self.assertTrue(self.restore()['restored'])
        self.assertEqual(self.tables(), before)
        self.assertIsNone(self.adapter.active)

    def test_legacy_plan_guard_can_undo_but_its_review_hash_cannot_authorize_new_recovery(self):
        from atlas.derived_inputs import _value
        self.legacy()
        before = self.tables()
        current = self.preview()
        self.assertEqual(current['inputVersion'],'atlas-derived-inputs-v4')
        historical = {key:value for key,value in current.items() if key not in ('inputVersion','squadRankPolicy','leagueNamePolicy','observedLeaguePolicy','planSha256')}
        historical['planSha256'] = _value(historical)['sha256']
        with self.assertRaisesRegex(ValueError,'plan changed'):
            self.recover(historical)
        self.assertFalse(self.archive.exists())
        # Simulate the old plan shape when capturing its guard. Both recovery
        # and restore still execute the actual guarded writer and archive paths.
        with patch('atlas.derived_recovery_execution.plan_derived_recovery',return_value=historical):
            self.assertTrue(self.recover(historical)['applied'])
        self.assertEqual(self.restore(apply=False)['status'],'restore_ready')
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at) VALUES(1,100,'Changed','now','now')")
        with self.assertRaisesRegex(ValueError,'sources or dependencies changed'):
            self.restore(apply=False)
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM team_name_overrides WHERE career_id=1 AND ea_team_id=100')
        self.assertTrue(self.restore()['restored'])
        self.assertEqual(self.tables(),before)

    def test_missing_receipt_schema_is_additive_and_retained_empty_after_undo(self):
        self.legacy(missing_table=True)
        before = self.tables()
        self.recover()
        self.assertTrue(self.restore()['receiptTableRetained'])
        after = self.tables()
        self.assertEqual(after.pop('derived_generation_receipts'), [])
        self.assertEqual(before, after)

    def test_v2_archive_guard_remains_reversible_without_authorizing_a_v3_plan(self):
        from atlas.derived_inputs import _value
        self.legacy()
        before=self.tables()
        historical={key:value for key,value in self.preview().items() if key not in ('leagueNamePolicy','observedLeaguePolicy','planSha256')}
        historical['inputVersion']='atlas-derived-inputs-v2'
        historical['planSha256']=_value(historical)['sha256']
        with self.assertRaisesRegex(ValueError,'plan changed'):
            self.recover(historical)
        with patch('atlas.derived_recovery_execution.plan_derived_recovery',return_value=historical):
            self.assertTrue(self.recover(historical)['applied'])
        self.assertEqual(self.restore(apply=False)['status'],'restore_ready')
        self.assertTrue(self.restore()['restored'])
        self.assertEqual(self.tables(),before)

    def test_v3_archive_guard_remains_reversible_without_authorizing_a_v4_plan(self):
        from atlas.derived_inputs import _value
        self.legacy()
        before=self.tables()
        historical={key:value for key,value in self.preview().items() if key not in ('observedLeaguePolicy','planSha256')}
        historical['inputVersion']='atlas-derived-inputs-v3'
        historical['planSha256']=_value(historical)['sha256']
        with self.assertRaisesRegex(ValueError,'plan changed'):
            self.recover(historical)
        with patch('atlas.derived_recovery_execution.plan_derived_recovery',return_value=historical):
            self.assertTrue(self.recover(historical)['applied'])
        self.assertEqual(self.restore(apply=False)['status'],'restore_ready')
        self.assertTrue(self.restore()['restored'])
        self.assertEqual(self.tables(),before)

    def test_ready_cache_noop_has_no_archive_or_generation(self):
        before = self.tables()
        with patch.object(PlayerDynamicsService, 'ensure_snapshot', side_effect=AssertionError('no generation')):
            result = self.recover()
        self.assertEqual(result['status'], 'no_recovery_needed')
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.tables(), before)

    def test_stale_plan_capacity_and_existing_archive_fail_before_writes(self):
        self.legacy()
        plan = self.preview()
        before = self.tables()
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            self.recover(plan | {'planSha256': '0' * 64})
        self.assertFalse(self.archive.exists())
        with patch('atlas.derived_recovery_execution.shutil.disk_usage') as space:
            space.return_value.free = 0
            with self.assertRaisesRegex(RuntimeError, 'disk capacity'):
                self.recover(plan)
        self.assertFalse(self.archive.exists())
        self.archive.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'existing file'):
            self.recover(plan)
        self.assertEqual(self.archive.read_bytes(), b'keep')
        self.assertEqual(self.tables(), before)

    def test_journal_archive_paths_are_refused_even_when_they_do_not_exist(self):
        self.legacy()
        plan = self.preview()
        for suffix in ('-wal', '-shm', '-journal'):
            with self.assertRaisesRegex(ValueError, 'journal paths'):
                recover_derived_states(self.adapter, 1, 2, settings=self.settings,
                                       archive_path=Path(str(self.db.path) + suffix),
                                       expected_plan_sha256=plan['planSha256'], apply=True)

    def test_generation_failure_rolls_back_all_cuts_and_leaves_verified_before_archive(self):
        self.legacy()
        before = self.tables()
        generate = PlayerDynamicsService.ensure_snapshot
        def fail(service, sid, **kwargs):
            if sid == 2:
                raise RuntimeError('second cut failed')
            return generate(service, sid, **kwargs)
        with patch.object(PlayerDynamicsService, 'ensure_snapshot', new=fail):
            with self.assertRaisesRegex(RuntimeError, 'second cut failed'):
                self.recover()
        self.assertEqual(self.tables(), before)
        with open_archive(self.archive) as (_, manifest):
            self.assertEqual(manifest['status'], 'prepared')
        with self.assertRaisesRegex(ValueError, 'committed postconditions'):
            self.restore()

    def test_failed_backup_and_postcondition_recording_both_roll_back_source(self):
        self.legacy(missing_table=True)
        before = self.tables()
        for target in ('create_archive', 'update_archive'):
            with self.subTest(target=target), patch('atlas.derived_recovery_execution.' + target, side_effect=OSError('disk failed')):
                with self.assertRaisesRegex(OSError, 'disk failed'):
                    self.recover()
                self.assertEqual(self.tables(), before)

    def test_wrong_career_source_output_drift_and_repeated_restore_are_refused(self):
        self.legacy()
        self.recover()
        with self.assertRaisesRegex(ValueError, 'original database'):
            restore_derived_recovery(self.adapter, self.archive, 2, 2, settings=self.settings, apply=True)
        with self.db.transaction() as conn:
            conn.execute('UPDATE player_dynamic_states SET form_score=form_score+1 WHERE snapshot_id=2')
        changed = self.tables()
        with self.assertRaisesRegex(ValueError, 'derivatives changed'):
            self.restore()
        self.assertEqual(self.tables(), changed)

    def test_source_edit_at_invalidated_descendant_prevents_restore(self):
        self.fixture.add_outside_cuts()
        # Copy a real observation to the otherwise sparse descendant fixture.
        with self.db.transaction() as conn:
            player = dict(conn.execute('SELECT * FROM player_states WHERE snapshot_id=2 LIMIT 1').fetchone())
            player['snapshot_id'] = 3
            self.fixture.insert(conn, 'player_states', player)
        self.legacy()
        self.recover()
        with self.db.transaction() as conn:
            player = dict(conn.execute('SELECT * FROM player_states WHERE snapshot_id=2 ORDER BY entity_id LIMIT 1 OFFSET 1').fetchone())
            self.fixture.insert(conn, 'player_states', player | {'snapshot_id': 3})
        changed = self.tables()
        with self.assertRaisesRegex(ValueError, 'sources or dependencies changed'):
            self.restore()
        self.assertEqual(self.tables(), changed)

    def test_unrelated_career_work_is_preserved_during_restore(self):
        self.fixture.add_outside_cuts()
        self.legacy()
        before = self.tables()
        self.recover()
        with self.db.transaction() as conn:
            conn.execute("UPDATE careers SET display_name='New other name' WHERE id=2")
            conn.execute('UPDATE player_dynamic_states SET form_score=99 WHERE snapshot_id=5')
        other = self.tables()
        self.restore()
        after = self.tables()
        self.assertEqual(after['careers'], other['careers'])
        expected = [row for row in before['player_dynamic_states'] if row[2] != 5]
        expected += [row for row in other['player_dynamic_states'] if row[2] == 5]
        self.assertEqual(sorted(after['player_dynamic_states']), sorted(expected))

    def test_authorizer_rejects_source_writes_and_triggers_reject_unplanned_derivatives(self):
        self.fixture.add_outside_cuts()
        self.legacy()
        before = self.tables()
        generate = PlayerDynamicsService.ensure_snapshot
        for sql in ("UPDATE careers SET display_name='forbidden' WHERE id=1",
                    'UPDATE player_dynamic_states SET form_score=1 WHERE snapshot_id=5'):
            with self.subTest(sql=sql):
                def wrong_write(service, sid, **kwargs):
                    service.database.active.execute(sql)
                    return generate(service, sid, **kwargs)
                with patch.object(PlayerDynamicsService, 'ensure_snapshot', new=wrong_write):
                    with self.assertRaises(sqlite3.Error):
                        self.recover()
                self.assertEqual(self.tables(), before)
                self.archive.unlink()

    def test_empty_world_scope_denies_insert_and_inner_commit_cannot_publish_partial_recovery(self):
        self.fixture.add_outside_cuts()
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='dynamics'")
        self.assertEqual(self.preview()['generation']['world'], [])
        before = self.tables()
        for sql in ("INSERT INTO atlas_world_simulation_runs VALUES(4,'bad',0,0,'now','now')",
                    'COMMIT', 'PRAGMA user_version=999', 'CREATE TABLE forbidden(value)'):
            with self.subTest(sql=sql):
                def unexpected(service, sid, **kwargs):
                    service.database.active.execute(sql)
                with patch.object(PlayerDynamicsService, 'ensure_snapshot', new=unexpected):
                    with self.assertRaises(sqlite3.Error):
                        self.recover()
                self.assertEqual(self.tables(), before)
                self.archive.unlink()

    def test_corrupt_archive_is_rejected_before_restoring_any_rows(self):
        self.legacy()
        self.recover()
        before = self.tables()
        with closing(sqlite3.connect(self.archive)) as conn:
            conn.execute('UPDATE player_dynamic_states SET form_score=form_score+1')
            conn.commit()
        with self.assertRaisesRegex(ValueError, 'archive rows failed'):
            self.restore()
        self.assertEqual(self.tables(), before)

    def test_durable_postconditions_support_undo_when_final_archive_marker_failed(self):
        self.legacy()
        before = self.tables()
        calls = []
        def fail_final_marker(path, manifest):
            calls.append(manifest['status'])
            if manifest['status'] == 'committed':
                raise OSError('marker failed after source commit')
            return update_archive(path, manifest)
        with patch('atlas.derived_recovery_execution.update_archive', side_effect=fail_final_marker):
            result = self.recover()
        self.assertEqual(calls, ['ready_to_commit', 'committed'])
        self.assertTrue(result['applied'])
        self.assertEqual(result['archiveStatus'], 'ready_to_commit')
        self.restore()
        self.assertEqual(self.tables(), before)

    def test_restore_failure_rolls_back_previously_inserted_tables(self):
        self.legacy()
        self.recover()
        before = self.tables()
        with self.db.connect() as conn:
            # A real conflicting trigger is safer than bypassing the transaction.
            conn.execute("CREATE TRIGGER reject_undo BEFORE INSERT ON player_dynamic_states "
                         "WHEN NEW.model_version='atlas-dynamic-performance-v12' "
                         "BEGIN SELECT RAISE(ABORT,'undo failure'); END")
            conn.commit()
        with self.assertRaisesRegex(sqlite3.Error, 'undo failure'):
            self.restore()
        self.assertEqual(self.tables(), before)

    def test_cli_preview_apply_and_guarded_restore(self):
        self.legacy()
        command = [sys.executable, str(ROOT / 'scripts/recover_derived_states.py'), '--database', str(self.db.path),
                   '--career-id', '1', '--snapshot-id', '2', '--settings', str(self.fixture.fixture.preference)]
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        completed = subprocess.run(command, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        plan = json.loads(completed.stdout)['plan']
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)
        for invalid in (['--apply'], ['--restore'], ['--apply', '--archive', str(self.archive)]):
            self.assertNotEqual(subprocess.run(command + invalid, capture_output=True).returncode, 0)
            self.assertFalse(self.archive.exists())
        completed = subprocess.run(command + ['--apply', '--archive', str(self.archive), '--expected-plan-sha256', plan['planSha256']], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)['receiptStatus'], 'verified')
        restore = command + ['--restore', '--archive', str(self.archive)]
        completed = subprocess.run(restore, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertFalse(json.loads(completed.stdout)['restored'])
        completed = subprocess.run(restore + ['--apply'], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(json.loads(completed.stdout)['restored'])
        self.assertNotEqual(subprocess.run(restore + ['--apply'], capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
