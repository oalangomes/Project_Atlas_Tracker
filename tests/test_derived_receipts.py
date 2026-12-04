"""Only complete, committed generations may receive input/output receipts."""
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from atlas.club_names import ClubNameService
from atlas.derived_inputs import world_input_fingerprint, derived_input_fingerprints
from atlas.derived_receipts import persist_generation_receipt
from atlas.derived_state import invalidate_player_dynamics
from tests import test_visibility_derivatives as fixtures
from tests import test_dynamics_invalidation as match_fixtures
from tests import test_reused_estimate_repair as repair_fixtures
from scripts.recalculate_reused_estimates import RepairDatabase, repair
from atlas.player_dynamics import PlayerDynamicsService


class GenerationReceiptTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.VisibilityDerivativeTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture, self.service, self.db = fixture, fixture.b, fixture.b.database

    def receipts(self, database=None):
        with (database or self.db).connect() as conn:
            return {(row['snapshot_id'], row['kind']): dict(row) for row in conn.execute('SELECT * FROM derived_generation_receipts')}

    def dump(self):
        with self.db.connect() as conn:
            return list(conn.iterdump())

    def test_new_generation_records_actual_inputs_outputs_and_dependency_receipts(self):
        rows = self.receipts()
        self.assertEqual(set(rows), {(sid, kind) for sid in (1, 2) for kind in ('world', 'dynamics')})
        second = json.loads(rows[2, 'dynamics']['payload_json'])
        first = json.loads(rows[1, 'dynamics']['payload_json'])
        self.assertEqual(second['lineage']['predecessor']['receiptSha256'], rows[1, 'dynamics']['receipt_sha256'])
        self.assertEqual(second['lineage']['world']['receiptSha256'], rows[2, 'world']['receipt_sha256'])
        self.assertIsNone(first['lineage']['predecessor'])
        self.assertEqual(second['outputs']['components']['states']['rows'], 8)
        self.assertNotIn('Player 1001', json.dumps(second))

    def test_ready_cache_neither_rehashes_nor_rewrites_receipts(self):
        before = self.dump()
        with patch('atlas.derived_inputs.derived_input_fingerprints', side_effect=AssertionError('no hot-path hashing')), \
                patch('atlas.derived_inputs.world_input_fingerprint', side_effect=AssertionError('no hot-path hashing')):
            self.service.ensure_snapshot(2)
        self.assertEqual(self.dump(), before)

    def test_ready_legacy_cache_is_not_backfilled(self):
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM derived_generation_receipts')
        before = self.dump()
        self.service.ensure_snapshot(2)
        self.assertEqual(self.receipts(), {})
        self.assertEqual(self.dump(), before)

    def test_actual_regeneration_replaces_inconsistent_receipt_metadata_even_when_the_digest_is_unchanged(self):
        for column, value in (('payload_json', '[]'), ('model_version', 'unrelated-model')):
            with self.subTest(column=column):
                original = self.receipts()[2, 'dynamics']
                with self.db.transaction() as conn:
                    conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
                    conn.execute(f"UPDATE derived_generation_receipts SET {column}=? WHERE snapshot_id=2 AND kind='dynamics'", (value,))
                self.service.ensure_snapshot(2)
                current = self.receipts()[2, 'dynamics']
                self.assertEqual(current['receipt_sha256'], original['receipt_sha256'])
                self.assertEqual(current['payload_json'], original['payload_json'])
                self.assertEqual(current['model_version'], original['model_version'])

    def test_world_receipt_failure_rolls_back_world_and_dynamic_invalidation(self):
        self.fixture.a.world.settings.save({'hideWomensFootball': False})
        before = self.dump()
        with patch('atlas.derived_receipts.persist_generation_receipt', side_effect=RuntimeError('receipt failure')):
            with self.assertRaisesRegex(RuntimeError, 'receipt failure'):
                self.service.world.ensure_snapshot(2)
        self.assertEqual(self.dump(), before)

    def test_dynamic_receipt_failure_rolls_back_the_target_generation(self):
        with self.db.transaction() as conn:
            invalidate_player_dynamics(conn, [2])
        before = self.dump()
        with patch('atlas.derived_receipts.persist_generation_receipt', side_effect=RuntimeError('receipt failure')):
            with self.assertRaisesRegex(RuntimeError, 'receipt failure'):
                self.service.ensure_snapshot(2)
        self.assertEqual(self.dump(), before)
        self.assertNotIn((2, 'dynamics'), self.receipts())

    def test_partial_repair_drops_dependent_receipts_without_regenerating_other_players(self):
        before = self.fixture.tables(self.service)
        self.service.ensure_snapshot(1, recalculate_ids={1001})
        self.assertEqual(set(self.receipts()), {(1, 'world'), (2, 'world')})
        after = self.fixture.tables(self.service)
        # Existing columns: id/career/snapshot/player. The requested row alone may change.
        def preserved(rows):
            return [row for row in rows if not (row[2] == 1 and row[3] == 1001)]
        self.assertEqual(preserved(before['player_dynamic_states']), preserved(after['player_dynamic_states']))
        for table in before.keys() - {'player_dynamic_states'}:
            self.assertEqual(before[table], after[table])

    def test_invalidation_and_alias_change_remove_only_their_receipt_scopes(self):
        other = self.receipts(self.fixture.a.database)
        with self.db.transaction() as conn:
            invalidate_player_dynamics(conn, [2])
        self.assertEqual(set(self.receipts()), {(1, 'world'), (2, 'world'), (1, 'dynamics')})
        ClubNameService(self.db).save(1, {'eaTeamId': 100, 'displayName': 'Renamed'})
        self.assertEqual(self.receipts(), {})
        self.assertEqual(self.receipts(self.fixture.a.database), other)

    def test_receipt_requires_the_writer_transaction_and_matching_scope(self):
        with self.db.connect() as conn:
            inputs = world_input_fingerprint(conn, 2, cache_context=self.service.world.cache_context())
            with self.assertRaisesRegex(RuntimeError, 'write transaction'):
                persist_generation_receipt(conn, 2, 'world', inputs)
        before = self.dump()
        with self.db.transaction() as conn:
            with self.assertRaisesRegex(ValueError, 'scope/version'):
                persist_generation_receipt(conn, 1, 'world', inputs)
        self.assertEqual(self.dump(), before)

    def test_old_schema_adapter_stays_unrecorded_without_migrating_or_backfilling(self):
        with self.db.transaction() as conn:
            conn.execute('DROP TABLE derived_generation_receipts')
        self.service.ensure_snapshot(1, recalculate_ids={1001})
        with self.db.connect() as conn:
            self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name='derived_generation_receipts'").fetchone())

    def test_incomplete_output_cannot_receive_a_complete_generation_receipt(self):
        before = self.dump()
        with self.assertRaisesRegex(ValueError, 'Incomplete derived generation'):
            with self.db.transaction() as conn:
                inputs = derived_input_fingerprints(conn, 2, cache_context=self.service.world.cache_context())
                conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2 AND player_ea_id=1001')
                persist_generation_receipt(conn, 2, 'dynamics', inputs)
        self.assertEqual(self.dump(), before)


class MatchStatsReceiptTests(unittest.TestCase):
    def test_actual_relink_discards_changed_and_later_receipts_but_preserves_other_season(self):
        fixture = match_fixtures.DynamicsInvalidationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with fixture.db.connect() as conn:
            before = {row[0] for row in conn.execute("SELECT snapshot_id FROM derived_generation_receipts WHERE kind='dynamics'")}
        self.assertTrue({1, 2, 3, 4} <= before)
        fixture.fixture.detail(2, 2, 20, 9, linkage='pending')
        fixture.activate(2, 2)
        with fixture.db.connect() as conn:
            after = {row[0] for row in conn.execute("SELECT snapshot_id FROM derived_generation_receipts WHERE kind='dynamics'")}
        self.assertEqual(after, before - {2, 3})


class RepairReceiptGuardTests(unittest.TestCase):
    def setUp(self):
        fixture = repair_fixtures.ReusedEstimateRepairTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture, self.db = fixture, fixture.db
        with self.db.transaction() as conn:
            # Deliberately incompatible legacy metadata: preserve it in recovery,
            # never pretend these hand-seeded test rows certify a generation.
            for sid in range(1, 5):
                for kind in ('world', 'dynamics'):
                    conn.execute('INSERT INTO derived_generation_receipts VALUES(?,?,1,?,?,?,?,?,?,?)',
                                 (sid, kind, 'legacy', 'legacy', 'legacy', 'a' * 64, '{}', 'now', 'now'))

    def receipts(self):
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM derived_generation_receipts ORDER BY snapshot_id,kind')]

    def test_repair_backups_only_dependent_receipts_and_preserves_world_and_earlier_cuts(self):
        before = self.receipts()
        result = repair(RepairDatabase(self.db.path), 1, self.fixture.output, apply=True)
        recovery = json.loads(Path(result['backup']).read_text(encoding='utf-8'))
        removed = [row for row in before if row['kind'] == 'dynamics' and row['snapshot_id'] in (3, 4)]
        self.assertEqual(recovery['generationReceipts'], removed)
        self.assertEqual(recovery['receiptSnapshotIds'], [3, 4])
        self.assertEqual(result['receiptRowsInvalidated'], 2)
        self.assertEqual(self.receipts(), [row for row in before if row not in removed])

    def test_repair_guard_denies_world_earlier_receipt_and_receipt_updates(self):
        before, states = self.receipts(), self.fixture.states()
        for sql in ("DELETE FROM derived_generation_receipts WHERE kind='world'",
                    "DELETE FROM derived_generation_receipts WHERE snapshot_id=1 AND kind='dynamics'",
                    "UPDATE derived_generation_receipts SET payload_json='[]' WHERE snapshot_id=3 AND kind='dynamics'"):
            with self.subTest(sql=sql):
                def unrelated(service, sid, **kwargs):
                    with service.database.transaction() as conn:
                        conn.execute(sql)
                with patch.object(PlayerDynamicsService, 'ensure_snapshot', unrelated):
                    with self.assertRaises(sqlite3.DatabaseError):
                        repair(RepairDatabase(self.db.path), 1, self.fixture.output, apply=True)
                self.assertEqual(self.receipts(), before)
                self.assertEqual(self.fixture.states(), states)

    def test_receipt_change_after_recovery_backup_aborts_without_overwriting_the_other_writer(self):
        write = Path.write_text
        changed = []
        states = self.fixture.states()

        def concurrent(path, *args, **kwargs):
            result = write(path, *args, **kwargs)
            if not changed and path.name.endswith('-before.json'):
                changed.append(True)
                with self.db.transaction() as conn:
                    conn.execute("UPDATE derived_generation_receipts SET updated_at='other writer' WHERE snapshot_id=3 AND kind='dynamics'")
            return result

        with patch.object(Path, 'write_text', concurrent):
            with self.assertRaisesRegex(RuntimeError, 'receipts changed concurrently'):
                repair(RepairDatabase(self.db.path), 1, self.fixture.output, apply=True)
        self.assertEqual(self.fixture.states(), states)
        self.assertEqual(next(row['updated_at'] for row in self.receipts() if row['snapshot_id'] == 3 and row['kind'] == 'dynamics'), 'other writer')


if __name__ == '__main__':
    unittest.main()
