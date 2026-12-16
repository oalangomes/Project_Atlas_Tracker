"""Experimental adapters must preserve real readers and fail before data repair."""
import hashlib
from pathlib import Path
import unittest

from atlas.json_storage_codec import JsonStorageCodecError, pack_json_text
from atlas.player_dynamics import PlayerDynamicsService
from scripts.storage_codec_flows import ROOT, adapted_source, load_adapted_module, run_flows
from scripts.storage_temporal_inventory import full_physical_dynamic
from tests import test_reused_estimate_repair, test_squad_finance


class StorageCodecFlowTests(unittest.TestCase):
    def fixture(self, case, **fixture_options):
        fixture = case()
        fixture.setUp(**fixture_options)
        self.addCleanup(fixture.doCleanups)
        return fixture

    def test_adapter_refuses_drift_and_does_not_replace_product_module(self):
        source = (ROOT / 'atlas/player_dynamics.py').read_text(encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Reader changed'):
            adapted_source(source.replace('parse_raw(row["breakdown_json"])', 'other_parser()'))
        adapted = load_adapted_module()
        self.assertEqual(adapted.MODEL_ID, 'atlas-dynamic-performance-v13')
        self.assertEqual(adapted.NOISE_SEED_ID, 'atlas-dynamic-performance-v3')
        from atlas.player_dynamics import PlayerDynamicsService as unchanged
        self.assertIs(unchanged, PlayerDynamicsService)
        self.assertEqual(adapted._storage_research_json('{', tolerant_legacy=True), {})
        with self.assertRaises(JsonStorageCodecError):
            adapted._storage_research_json(b'broken', tolerant_legacy=True)

    def test_full_physical_check_runs_with_the_runtime_sqlite_build(self):
        fixture = self.fixture(test_squad_finance.SquadFinanceTests)
        db = fixture.database
        PlayerDynamicsService(db).ensure_snapshot(2)
        source = Path(db.create_backup("dynamic-inventory"))
        with db.connect() as conn:
            expected = conn.execute("SELECT count(*) FROM player_dynamic_states").fetchone()[0]
            supports_dbstat = conn.execute("SELECT sqlite_compileoption_used('ENABLE_DBSTAT_VTAB')").fetchone()[0]
        report = full_physical_dynamic(source, source.parent, source.parent / "dynamic-progress.json")
        self.assertGreater(expected, 0)
        self.assertEqual(report["rows"], expected)
        self.assertEqual(report["source_dynamic_dbstat_bytes"] is not None, bool(supports_dbstat))

    def test_previous_state_preserves_generation_and_corruption_rolls_back(self):
        fixture = self.fixture(test_squad_finance.SquadFinanceTests)
        db = fixture.database
        service = load_adapted_module().PlayerDynamicsService(db)
        with db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states')
        service.ensure_snapshot(2)

        def generated():
            with db.connect() as conn:
                return [{k: row[k] for k in row.keys() if k != 'id'} for row in conn.execute(
                    'SELECT * FROM player_dynamic_states WHERE snapshot_id=2 ORDER BY player_ea_id')]

        baseline = generated()
        with db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
            for row in conn.execute('SELECT id,stats_json,breakdown_json FROM player_dynamic_states').fetchall():
                conn.execute('UPDATE player_dynamic_states SET stats_json=?,breakdown_json=? WHERE id=?',
                             (pack_json_text(row['stats_json']), pack_json_text(row['breakdown_json']), row['id']))
        service.ensure_snapshot(2)
        self.assertEqual(generated(), baseline)
        with db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
            conn.execute('UPDATE player_dynamic_states SET breakdown_json=? WHERE snapshot_id=1 AND player_ea_id=11',
                         (pack_json_text('{"morale":{"score":80}}')[:-1],))
        with self.assertRaises(JsonStorageCodecError):
            service.ensure_snapshot(2)
        self.assertEqual(generated(), [])

    def test_reused_identity_does_not_become_missing_metadata_or_silent_repair(self):
        fixture = self.fixture(test_reused_estimate_repair.ReusedEstimateRepairTests)
        service = load_adapted_module().PlayerDynamicsService(fixture.db)
        service.ensure_snapshot(4)
        with fixture.db.transaction() as conn:
            for row in conn.execute('SELECT id,breakdown_json FROM player_dynamic_states').fetchall():
                conn.execute('UPDATE player_dynamic_states SET breakdown_json=? WHERE id=?',
                             (pack_json_text(row['breakdown_json']), row['id']))
        before = fixture.states()
        service.ensure_snapshot(4)
        self.assertEqual(fixture.states(), before)
        with fixture.db.transaction() as conn:
            row = conn.execute('SELECT breakdown_json FROM player_dynamic_states WHERE snapshot_id=4 AND player_ea_id=460011').fetchone()
            conn.execute('UPDATE player_dynamic_states SET breakdown_json=? WHERE snapshot_id=4 AND player_ea_id=460011',
                         (row[0][:-1],))
        corrupt = fixture.states()
        with self.assertRaises(JsonStorageCodecError):
            service.ensure_snapshot(4)
        self.assertEqual(fixture.states(), corrupt)

    def test_experimental_generation_invalidates_metadata_without_minting_production_receipts(self):
        fixture = self.fixture(test_squad_finance.SquadFinanceTests)
        db = fixture.database
        with db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states')
        PlayerDynamicsService(db).ensure_snapshot(2)
        with db.transaction() as conn:
            before = {row[0] for row in conn.execute("SELECT snapshot_id FROM derived_generation_receipts WHERE kind='dynamics'")}
            conn.execute('DELETE FROM player_dynamic_states WHERE snapshot_id=2')
        self.assertEqual(before, {1, 2})
        load_adapted_module().PlayerDynamicsService(db).ensure_snapshot(2)
        with db.connect() as conn:
            after = {row[0] for row in conn.execute("SELECT snapshot_id FROM derived_generation_receipts WHERE kind='dynamics'")}
        self.assertEqual(after, {1})

    def test_real_http_flows_are_equal_and_original_database_is_unchanged(self):
        fixture = self.fixture(test_squad_finance.SquadFinanceTests, include_uncontracted=False)
        path = fixture.database.path
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        result = run_flows(path, (1, 2), 11, 22, samples=1)
        self.assertEqual(result['rows_verified'], 6)
        self.assertFalse(result['production_enabled'])
        self.assertTrue(result['source_size_mtime_preserved'])
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
        for variant in result['variants'].values():
            self.assertEqual(len(variant), 7)
            self.assertTrue(all(case['status'] == 200 for case in variant.values()))
        self.assertEqual(set(result['corruptions']), {'stats_json', 'breakdown_json'})
        self.assertTrue(all(case['profile']['status'] == 500 for case in result['corruptions'].values()))


if __name__ == '__main__':
    unittest.main()
