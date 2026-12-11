"""Input changes must be detectable without generating or blessing old caches."""
import hashlib
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.derived_inputs import derived_input_fingerprints
from atlas.derived_state_audit import audit_derived_states, derived_state_markdown
from atlas.player_dynamics import PlayerDynamicsService
from atlas.world_simulation import MODEL_ID as WORLD_MODEL
from tests import test_dynamics_temporal_evidence as fixtures
from tests import test_player_identity as identity_fixtures

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {'hideWomensFootball': False, 'language': 'pt-BR'}


class DerivedInputTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.DynamicsTemporalEvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        fixture.dynamics.ensure_snapshot(2)

    def fingerprint(self, cut=2, settings=None):
        with self.db.connect() as conn:
            return derived_input_fingerprints(conn, cut, settings=SETTINGS if settings is None else settings)

    @staticmethod
    def hashes(report):
        return report['world']['sha256'], report['dynamics']['sha256']

    def test_repeatable_read_is_private_and_never_generates_or_certifies_a_cache(self):
        with self.db.connect() as conn:
            before = list(conn.iterdump())
        with patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.settings.SettingsService._read_global_payload', side_effect=AssertionError('no live configuration')):
            one, two = self.fingerprint(), self.fingerprint()
            with self.db.connect() as conn:
                report = audit_derived_states(conn, 1, 2, settings=SETTINGS, include_inputs=True)
                self.assertEqual(list(conn.iterdump()), before)
        self.assertEqual(one, two)
        self.assertEqual(one['predecessorSnapshotId'], 1)
        self.assertEqual(one['generationReceipt'], 'not_available')
        self.assertEqual(report['inputFingerprint'], 'not_available')
        self.assertEqual(report['status'], 'unverified')
        self.assertEqual(report['inputFingerprints'], one)
        self.assertIn('Não comprovam as entradas usadas na geração', derived_state_markdown(report))
        self.assertNotIn('First', json.dumps(one))  # Player names/raw attributes are never emitted.

    def test_archived_v1_guard_matches_pre_change_hashes_without_certifying_a_receipt(self):
        from atlas.derived_inputs import _recovery_input_fingerprints
        before = self.fingerprint()
        with self.db.connect() as conn:
            legacy = _recovery_input_fingerprints(conn,2,settings=SETTINGS,input_version='atlas-derived-inputs-v1')
            self.assertEqual(_recovery_input_fingerprints(conn,2,settings=SETTINGS,input_version='atlas-derived-inputs-v4'),before)
            v3 = _recovery_input_fingerprints(conn,2,settings=SETTINGS,input_version='atlas-derived-inputs-v3')
            self.assertEqual(v3['world']['sha256'],'10a6723e8567667f1fbef8364f093a60da4d4a54723de02279d64a63fc775a3d')
            self.assertEqual(v3['dynamics']['sha256'],'797a6bed7ce8f5266b27fe1da94d05405a34c258577e0dbc3b5ef5fb06bf520f')
            v2 = _recovery_input_fingerprints(conn,2,settings=SETTINGS,input_version='atlas-derived-inputs-v2')
            self.assertEqual(v2['world']['sha256'],'f88baffb491c1a7f32ce56d5894dd2bcdea2cd3a8352dcd17244b6a324e8bddb')
            self.assertEqual(v2['dynamics']['sha256'],'af5860a12d6b9e5ccc0e1f1b682b0dc02f147edfdb0927ce999b6d4198fa507b')
            with self.assertRaisesRegex(ValueError,'Unsupported archived input contract'):
                _recovery_input_fingerprints(conn,2,settings=SETTINGS,input_version='unrecognized')
        # Captured by the committed c1e3381 v1 reader, independently of this adapter.
        self.assertEqual(legacy['world']['sha256'],'dfc17e28e33161416c69a36b4971c96a27c4a3189f7090fe01bc8afd83746148')
        self.assertEqual(legacy['dynamics']['sha256'],'fb035591a4046426964c63691d85b757d005b492174ffd7507f3a957610fb62a')
        self.assertEqual(legacy['version'],'atlas-derived-inputs-v1')
        self.assertEqual(legacy['generationReceipt'],'not_available')
        self.assertEqual(self.fingerprint(),before)

    def test_alias_and_visibility_inputs_change_but_notes_and_language_do_not(self):
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,note,created_at,updated_at) "
                         "VALUES(1,100,'Renamed','note','now','now')")
        renamed = self.fingerprint()
        self.assertNotEqual(self.hashes(before), self.hashes(renamed))
        with self.db.transaction() as conn:
            conn.execute("UPDATE team_name_overrides SET note='another note',updated_at='later'")
        self.assertEqual(renamed, self.fingerprint(settings=SETTINGS | {'language': 'es-ES'}))
        self.assertNotEqual(self.hashes(renamed), self.hashes(self.fingerprint(settings=SETTINGS | {'hideWomensFootball': True})))

    def test_league_name_policy_is_signed_by_world_and_inherited_by_dynamics(self):
        before=self.fingerprint()
        self.assertIn('league-name-policy',before['world']['components'])
        with patch('atlas.derived_inputs.LEAGUE_NAME_POLICY_ID','another-policy'):
            after=self.fingerprint()
        self.assertNotEqual(before['world']['sha256'],after['world']['sha256'])
        self.assertNotEqual(before['dynamics']['sha256'],after['dynamics']['sha256'])

    def test_observed_league_policy_is_signed_and_inherited_by_dynamics(self):
        before=self.fingerprint()
        self.assertIn('observed-league-policy',before['world']['components'])
        with patch('atlas.derived_inputs.OBSERVED_LEAGUE_POLICY_ID','another-policy'):
            after=self.fingerprint()
        self.assertNotEqual(before['world']['sha256'],after['world']['sha256'])
        self.assertNotEqual(before['dynamics']['sha256'],after['dynamics']['sha256'])

    def test_current_player_sources_are_hashed_while_unconsumed_contracts_are_excluded(self):
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,wage,raw_json) VALUES(2,22,100,0,'{}')")
        self.assertEqual(self.hashes(before), self.hashes(self.fingerprint()))
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) "
                         "VALUES(44,1,'player','44',2,2)")
            conn.execute("INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,overall,raw_json) "
                         "VALUES(2,44,44,'New',60,'{}')")
        after = self.fingerprint()
        for model in ('world', 'dynamics'):
            self.assertNotEqual(before[model]['sha256'], after[model]['sha256'])
            self.assertEqual(after[model]['components']['player_states']['rows'], 4)

    def test_predecessor_values_are_inputs_but_current_output_and_generation_timestamps_are_not(self):
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute("UPDATE player_dynamic_states SET dynamic_delta=9 WHERE snapshot_id=2")
            conn.execute("UPDATE player_dynamic_states SET updated_at='later'")
            conn.execute("UPDATE atlas_world_simulation_runs SET updated_at='later'")
        self.assertEqual(self.hashes(before), self.hashes(self.fingerprint()))
        with self.db.transaction() as conn:
            conn.execute('UPDATE player_dynamic_states SET dynamic_delta=9 WHERE snapshot_id=1 AND player_ea_id=11')
        after = self.fingerprint()
        self.assertEqual(before['world'], after['world'])
        self.assertNotEqual(before['dynamics']['sha256'], after['dynamics']['sha256'])

    def test_matchstats_future_revision_keeps_the_older_selection_and_changes_the_later_cut(self):
        self.fixture.detail(1, 1, 20, 6)
        old = self.fingerprint(1)
        self.fixture.detail(2, 2, 20, 9, linkage='pending')
        self.assertEqual(old, self.fingerprint(1))
        later = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute("UPDATE match_stat_exports SET linkage_status='linked' WHERE id=2")
            conn.execute('UPDATE match_stat_exports SET superseded_by_export_id=2 WHERE id=1')
        self.assertEqual(old, self.fingerprint(1))
        after = self.fingerprint()
        self.assertEqual(after['selectedExportIds'], [2])
        self.assertEqual(old['selectedExportIds'], [1])
        self.assertNotEqual(later['dynamics']['sha256'], after['dynamics']['sha256'])
        with self.db.transaction() as conn:
            conn.execute("UPDATE match_stat_exports SET linkage_confidence=0.9,linkage_method='pipeline_capture_verified' WHERE id=2")
        self.assertEqual(after, self.fingerprint())

    def test_selected_detail_values_and_shared_fixture_identity_are_detected(self):
        self.fixture.detail(1, 1, 20, 6)
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute('UPDATE match_player_detailed_stats SET game_rating=8 WHERE export_id=1')
        detail = self.fingerprint()
        self.assertEqual(before['world'], detail['world'])
        self.assertNotEqual(before['dynamics']['sha256'], detail['dynamics']['sha256'])
        with self.db.transaction() as conn:
            conn.execute('UPDATE fixtures SET home_team_ea_id=200,away_team_ea_id=100 WHERE id=20')
        changed = self.fingerprint()
        # The fixture is only observed at cut 1: it affects reconstruction history,
        # not the current cut's competition catalog.
        self.assertEqual(detail['world'], changed['world'])
        self.assertNotEqual(detail['dynamics']['sha256'], changed['dynamics']['sha256'])

    def test_row_order_is_stable_and_the_callers_transaction_and_factory_are_preserved(self):
        with self.db.transaction() as conn:
            for team in (200, 100):
                conn.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at) "
                             "VALUES(1,?,?,'now','now')", (team, f'Club {team}'))
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM team_name_overrides')
            for team in (100, 200):
                conn.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at) "
                             "VALUES(1,?,?,'other','other')", (team, f'Club {team}'))
        self.assertEqual(before, self.fingerprint())
        with self.db.connect() as conn:
            conn.row_factory = None
            conn.execute('BEGIN')
            self.assertEqual(before, derived_input_fingerprints(conn, 2, settings=SETTINGS))
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            with self.assertRaises(ValueError):
                derived_input_fingerprints(conn, 999, settings=SETTINGS)
            self.assertTrue(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            conn.rollback()

    def test_stored_world_values_enter_dynamics_without_changing_world_source_inputs(self):
        before = self.fingerprint()
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO atlas_simulated_player_stats(snapshot_id,player_ea_id,team_ea_id,league_ea_id,competition_name,"
                         "appearances,average_rating,goals,assists,saves,goals_conceded,clean_sheets,confidence,model_version,created_at,updated_at) "
                         "VALUES(2,11,100,13,'League',1,8,1,0,0,0,0,0.6,?,'now','now')", (WORLD_MODEL,))
        after = self.fingerprint()
        self.assertEqual(before['world'], after['world'])
        self.assertNotEqual(before['dynamics']['sha256'], after['dynamics']['sha256'])
        self.assertEqual(after['dynamics']['components']['atlas_simulated_player_stats']['rows'], 1)

    def test_existing_read_transaction_keeps_one_view_across_a_concurrent_alias_commit(self):
        with self.db.connect() as reader:
            reader.execute('BEGIN')
            before = derived_input_fingerprints(reader, 2, settings=SETTINGS)
            with self.db.transaction() as writer:
                writer.execute("INSERT INTO team_name_overrides(career_id,ea_team_id,display_name,created_at,updated_at) "
                               "VALUES(1,100,'New name','now','now')")
            self.assertEqual(before, derived_input_fingerprints(reader, 2, settings=SETTINGS))
            reader.rollback()
        self.assertNotEqual(self.hashes(before), self.hashes(self.fingerprint()))

    def test_current_generator_table_reads_have_a_declared_input_component(self):
        reads = set()
        database = self.db

        def authorize(action, table, column, *_):
            if action == sqlite3.SQLITE_READ:
                # SQLite also authorizes FK parent checks and JSON/schema helpers
                # while writing outputs; they are not additional model inputs.
                if table in ('sqlite_master', 'json_each') or (table, column) == ('careers', 'id'):
                    return sqlite3.SQLITE_OK
                reads.add(table)
            return sqlite3.SQLITE_OK

        class TracingDatabase:
            path = database.path
            def connect(self):
                conn = database.connect()
                conn.set_authorizer(authorize)
                return conn
            @contextmanager
            def transaction(self):
                with database.transaction() as conn:
                    conn.set_authorizer(authorize)
                    yield conn

        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states')
            conn.execute('DELETE FROM atlas_world_simulation_runs')
        PlayerDynamicsService(TracingDatabase()).ensure_snapshot(2)
        declared = {'snapshots', 'team_states', 'league_states', 'player_states', 'roster_states',
                    'competition_states', 'season_stat_states', 'team_league_states', 'team_name_overrides',
                    'fixture_observations', 'fixtures', 'player_match_performances', 'player_dynamic_states',
                    'atlas_league_simulations', 'atlas_simulated_player_stats', 'atlas_world_simulation_runs',
                    'youth_player_states', 'match_stat_exports', 'match_player_detailed_stats',
                    # Provenance and admission metadata do not participate in the model.
                    'derived_generation_receipts', 'derived_historical_pending', 'derived_legacy_review', 'app_meta'}
        self.assertFalse(reads - declared, f'Generator inputs need an explicit fingerprint component: {reads - declared}')
        self.assertTrue({'snapshots', 'player_states', 'player_dynamic_states', 'match_stat_exports'} <= reads)

    def test_cli_requires_one_cut_and_explicit_settings_and_keeps_generation_unverified(self):
        folder = self.db.path.parent
        output, markdown, settings = [folder / name for name in ('inputs.json', 'inputs.md', 'settings.json')]
        settings.write_text(json.dumps(SETTINGS), encoding='utf-8')
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        command = [sys.executable, str(ROOT / 'scripts/audit_derived_states.py'), '--database', str(self.db.path),
                   '--output', str(output), '--input-fingerprints']
        for options in ([], ['--snapshot-id', '2'], ['--settings', str(settings)]):
            failure = subprocess.run(command + options, capture_output=True)
            self.assertNotEqual(failure.returncode, 0)
            self.assertFalse(output.exists())
        completed = subprocess.run(command + ['--snapshot-id', '2', '--settings', str(settings), '--markdown', str(markdown)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(report['inputFingerprints']['meaning'], 'current_inputs_only_not_generation_receipt')
        self.assertEqual(report['status'], 'unverified')
        self.assertIn('Assinaturas das entradas atuais', markdown.read_text(encoding='utf-8'))
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)


class IdentityInputTests(unittest.TestCase):
    def test_academy_identity_fingerprint_tracks_the_same_incarnation_boundary_as_the_model(self):
        fixture = identity_fixtures.PlayerIdentityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.seed()
        with fixture.db.connect() as conn:
            before = derived_input_fingerprints(conn, 4, settings=SETTINGS)
        with fixture.db.transaction() as conn:
            fixture.observation(conn, 2, 'Raúl Vargas', 60, 85, 155770, 83)
        with fixture.db.connect() as conn:
            after = derived_input_fingerprints(conn, 4, settings=SETTINGS)
        self.assertEqual(before['world'], after['world'])
        self.assertNotEqual(before['dynamics']['components']['academy-identities'], after['dynamics']['components']['academy-identities'])


if __name__ == '__main__':
    unittest.main()
