"""Receipts need matching current inputs, outputs and recursively checked lineage."""
import json
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.derived_receipt_verification import verify_generation_receipts
from tests import test_visibility_derivatives as fixtures
from tests import test_dynamics_invalidation as match_fixtures



class ReceiptVerificationTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.VisibilityDerivativeTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture, self.service, self.db = fixture, fixture.b, fixture.b.database
        self.settings = json.loads(fixture.preference.read_text())

    def verify(self):
        with self.db.connect() as conn:
            return verify_generation_receipts(conn, 2, settings=self.settings)

    def dump(self):
        with self.db.connect() as conn:
            return list(conn.iterdump())

    def test_full_graph_is_verified_without_generation_or_source_writes(self):
        before = self.dump()
        with patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.settings.SettingsService._read_global_payload', side_effect=AssertionError('no live preferences')):
            report = self.verify()
        self.assertEqual(report['status'], 'verified')
        self.assertEqual(report['checkedNodes'], 4)
        self.assertTrue(all(row['status'] == 'verified' for row in report['nodes']))
        self.assertEqual(self.dump(), before)

    def test_absent_legacy_receipts_are_not_inferred_from_matching_versions(self):
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM derived_generation_receipts')
        before = self.dump()
        with patch('atlas.derived_inputs.derived_input_fingerprints', side_effect=AssertionError('no evidence to verify')):
            report = self.verify()
        self.assertEqual(report['status'], 'pending')
        self.assertEqual(report['dynamics']['status'], 'missing')
        self.assertEqual(report['world']['status'], 'missing')
        self.assertEqual(self.dump(), before)

    def test_old_input_contract_is_preserved_but_not_certified_or_regenerated(self):
        for version in ('atlas-derived-inputs-v1','atlas-derived-inputs-v2','atlas-derived-inputs-v3'):
            with self.db.transaction() as conn:
                conn.execute("UPDATE derived_generation_receipts SET input_version=? WHERE snapshot_id=2 AND kind='dynamics'",(version,))
            before = self.dump()
            with patch('atlas.derived_inputs.derived_input_fingerprints',side_effect=AssertionError('no automatic input migration')):
                report = self.verify()
                self.service.ensure_snapshot(2)
            self.assertEqual(report['dynamics']['status'],'incompatible')
            self.assertEqual(report['dynamics']['reasons'],['unsupported_receipt_contract_or_model'])
            self.assertEqual(self.dump(),before)

    def test_missing_ancestor_receipt_blocks_verification_of_an_unchanged_child(self):
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM derived_generation_receipts WHERE snapshot_id=1 AND kind='world'")
        report = self.verify()
        self.assertTrue(report['dynamics']['inputMatches'])
        self.assertTrue(report['dynamics']['outputMatches'])
        self.assertEqual(report['dynamics']['status'], 'dependencies_unverified')
        self.assertEqual(report['world']['status'], 'verified')
        self.assertEqual(report['status'], 'pending')

    def test_changed_dynamic_output_cannot_pass_on_matching_inputs(self):
        with self.db.transaction() as conn:
            conn.execute('UPDATE player_dynamic_states SET form_score=form_score+1 WHERE snapshot_id=2 AND player_ea_id=1001')
        report = self.verify()
        self.assertEqual(report['status'], 'stale')
        self.assertTrue(report['dynamics']['inputMatches'])
        self.assertFalse(report['dynamics']['outputMatches'])
        self.assertEqual(report['dynamics']['changedOutputsComponents'], ['states'])

    def test_changed_world_output_invalidates_both_its_proof_and_dynamic_inputs(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE atlas_league_simulations SET team_name='External change' WHERE snapshot_id=2 AND team_ea_id=100")
        report = self.verify()
        self.assertEqual(report['world']['status'], 'stale')
        self.assertEqual(report['dynamics']['status'], 'stale')
        self.assertIn('atlas_league_simulations', report['dynamics']['changedInputsComponents'])

    def test_untracked_source_change_is_detected_without_clearing_or_rewriting_cache(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at) "
                         "VALUES(1,100,'External change','now','now')")
        before = self.dump()
        report = self.verify()
        self.assertEqual(report['status'], 'stale')
        self.assertIn('aliases', report['world']['changedInputsComponents'])
        self.assertEqual(self.dump(), before)

    def test_corrupt_payload_and_unknown_version_are_not_accepted(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE derived_generation_receipts SET payload_json='[]' WHERE snapshot_id=2 AND kind='dynamics'")
        self.assertEqual(self.verify()['dynamics']['status'], 'review')
        with self.db.transaction() as conn:
            conn.execute("UPDATE derived_generation_receipts SET receipt_version='future-v99' WHERE snapshot_id=2 AND kind='dynamics'")
        self.assertEqual(self.verify()['dynamics']['status'], 'incompatible')

    def test_changed_parent_receipt_token_cannot_verify_an_unchanged_child(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE derived_generation_receipts SET receipt_sha256=? WHERE snapshot_id=1 AND kind='dynamics'", ('a' * 64,))
        node = self.verify()['dynamics']
        self.assertEqual(node['status'], 'stale')
        self.assertIn('dependency_receipt_changed', node['reasons'])

    def test_generation_records_the_captured_context_even_if_preferences_change_mid_run(self):
        self.fixture.a.world.settings.save({'hideWomensFootball': False})
        generate = self.service.world._team_first_player_stats
        changed = []

        def flip(*args, **kwargs):
            if not changed:
                changed.append(True)
                self.fixture.a.world.settings.save({'hideWomensFootball': True})
            return generate(*args, **kwargs)

        with patch.object(self.service.world, '_team_first_player_stats', side_effect=flip):
            self.service.world.ensure_snapshot(2)
        with self.db.connect() as conn:
            receipt = json.loads(conn.execute("SELECT payload_json FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='world'").fetchone()[0])
        self.assertFalse(receipt['context']['hideWomensFootball'])
        self.settings = json.loads(self.fixture.preference.read_text())
        self.assertEqual(self.verify()['world']['status'], 'stale')

    def test_existing_read_transaction_and_factory_are_preserved(self):
        with self.db.connect() as conn:
            conn.row_factory = None
            conn.execute('BEGIN')
            self.assertEqual(verify_generation_receipts(conn, 2, settings=self.settings)['status'], 'verified')
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            with self.assertRaises(ValueError):
                verify_generation_receipts(conn, 999, settings=self.settings)
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            conn.rollback()

    def test_additive_initialization_preserves_legacy_rows_without_backfilling(self):
        before = self.fixture.tables(self.service)
        with self.db.transaction() as conn:
            conn.execute('DROP TABLE derived_generation_receipts')
        old = self.verify()
        self.assertEqual(old['status'], 'pending')
        self.assertIn('receipt_storage_unavailable', old['world']['reasons'])
        Database(self.db.path)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM derived_generation_receipts').fetchone()[0], 0)
        self.assertEqual(self.fixture.tables(self.service), before)



class ReceiptCutoffTests(unittest.TestCase):
    def test_future_matchstats_revision_preserves_the_earlier_recorded_inputs(self):
        fixture = match_fixtures.DynamicsInvalidationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.fixture.detail(2, 2, 20, 9, linkage='pending')
        fixture.activate(2, 2)
        with fixture.db.connect() as conn:
            report = verify_generation_receipts(conn, 1, settings={'hideWomensFootball': False})
        self.assertTrue(report['dynamics']['inputMatches'])
        self.assertTrue(report['dynamics']['outputMatches'])
        self.assertEqual(report['dynamics']['status'], 'dependencies_unverified')  # Fixture world markers are legacy.


if __name__ == '__main__':
    unittest.main()
