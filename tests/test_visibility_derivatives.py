"""Global visibility must follow consumers across separate career databases."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.finance_core import FinanceCoreService
from atlas.financial import FinancialService, PROFILE_FILE
from atlas.player_dynamics import PlayerDynamicsService
from atlas.player_finance import PlayerFinanceService
from atlas.settings import SettingsService


class VisibilityDerivativeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='atlas-visibility-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.preference = self.root / 'global_settings.json'
        self.preference.write_text(json.dumps({'hideWomensFootball': True, 'language': 'pt-BR'}), encoding='utf-8')
        setting_path = patch('atlas.settings.global_settings_path', return_value=self.preference)
        setting_path.start()
        self.addCleanup(setting_path.stop)
        self.a, self.b = self.workspace('a'), self.workspace('b')

    def workspace(self, name):
        db = Database(self.root / f'{name}.sqlite3')
        with db.transaction() as conn:
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                         "VALUES(1,?,?,'Career','now','now')", (name, name))
            for sid, day in ((1, '2026-01-01'), (2, '2026-02-01')):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    import_sequence,career_date,career_date_sort,managed_team_ea_id,exported_at_utc,content_hash,
                    import_status,source_path,imported_at) VALUES(?,1,?,'1',1,?,?,?,100,'now',?,'valid','test','now')""",
                    (sid, str(sid), sid, day, int(day.replace('-', '')), str(sid)))
                for team, league, gender in ((100, 13, 0), (200, 13, 0), (300, 53, 1), (400, 53, 1)):
                    conn.execute("INSERT OR IGNORE INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) "
                                 "VALUES(?,1,'team',?,1,1)", (team, str(team)))
                    conn.execute("INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,league_ea_id,league_name,gender,raw_json) "
                                 "VALUES(?,?,?,?,?,?,?,'{}')", (sid, team, team, f'Team {team}', league,
                                                              'Premier League' if not gender else 'Women League', gender))
                    for slot, position in ((1, 'GK'), (2, 'CM')):
                        pid = team * 10 + slot
                        conn.execute("INSERT OR IGNORE INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) "
                                     "VALUES(?,1,'player',?,1,1)", (pid, str(pid)))
                        conn.execute("INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,overall,potential,primary_position,raw_json) "
                                     "VALUES(?,?,?,?,?,70,80,?,?)", (sid, pid, pid, f'Player {pid}', team, position, json.dumps({'gender': gender})))
            conn.execute('UPDATE entities SET last_seen_snapshot_id=2')
        service = PlayerDynamicsService(db)
        service.world.settings = SettingsService(db)
        service.ensure_snapshot(2)
        return service

    def leagues(self, service):
        return [row['leagueEaId'] for row in service.world.simulated_leagues(2)]

    def tables(self, service):
        with service.database.connect() as conn:
            return {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table} ORDER BY rowid')]
                    for table in ('player_dynamic_states', 'atlas_world_simulation_runs', 'atlas_league_simulations',
                                  'atlas_simulated_player_stats', 'player_states', 'team_states')}

    def test_global_change_reaches_an_already_open_second_workspace(self):
        self.assertEqual(self.leagues(self.b), [13])
        self.a.world.settings.save({'hideWomensFootball': False})
        self.assertEqual(set(self.leagues(self.b)), {13, 53})

    def test_preference_save_does_not_mutate_either_workspace_eagerly(self):
        before_a, before_b = self.tables(self.a), self.tables(self.b)
        saved = self.a.world.settings.save({'hideWomensFootball': False})
        self.assertEqual(saved, {'hideWomensFootball': False, 'language': 'pt-BR'})
        self.assertEqual(self.tables(self.a), before_a)
        self.assertEqual(self.tables(self.b), before_b)

    def test_world_regeneration_invalidates_dependent_dynamics_and_refreshes_proxy(self):
        self.assertTrue(self.b.analyze(2, 3002)['stats']['estimatedOnly'])
        before = self.tables(self.b)
        self.a.world.settings.save({'hideWomensFootball': False})
        self.b.world.ensure_snapshot(1)
        with self.b.database.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM player_dynamic_states').fetchone()[0], 0)
        current = self.b.analyze(2, 3002)
        self.assertNotIn('estimatedOnly', current['stats'])
        self.assertGreater(current['stats']['appearances'], 0)
        after = self.tables(self.b)
        for table in ('player_states', 'team_states'):
            self.assertEqual(after[table], before[table])

    def test_readonly_comparison_rejects_old_visibility_without_generation(self):
        profile = Path(__file__).resolve().parents[1] / 'reference/financial' / PROFILE_FILE
        finance = PlayerFinanceService(self.b.database, FinancialService(self.b.database, profile),
                                       FinanceCoreService(self.b.database), self.b)
        self.a.world.settings.save({'hideWomensFootball': False})
        before = self.tables(self.b)
        with self.b.database.connect() as conn, patch.object(self.b.world, 'ensure_snapshot', side_effect=AssertionError('read-only')):
            cut = conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone()
            self.assertEqual(finance.comparison_many(conn, cut, [1002, 3002]), {})
        self.assertEqual(self.tables(self.b), before)
        self.b.ensure_snapshot(2)
        with self.b.database.connect() as conn:
            self.assertEqual(set(finance.comparison_many(conn, cut, [1002, 3002])), {1002, 3002})

    def test_language_and_same_visibility_keep_context_and_ready_states(self):
        self.a.world.settings.save({'hideWomensFootball': False})
        self.b.ensure_snapshot(2)
        before, context = self.tables(self.b), self.b.world.cache_context()
        self.a.world.settings.save({'hideWomensFootball': False, 'language': 'en-GB'})
        self.b.ensure_snapshot(2)
        self.assertEqual(self.tables(self.b), before)
        self.assertEqual(self.b.world.cache_context(), context)
        # No intermediate generation: returning to identical inputs can reuse B.
        self.a.world.settings.save({'hideWomensFootball': True})
        self.a.world.settings.save({'hideWomensFootball': False})
        self.b.ensure_snapshot(2)
        self.assertEqual(self.tables(self.b), before)

    def test_failed_world_generation_restores_world_and_dependent_dynamics(self):
        self.a.world.settings.save({'hideWomensFootball': False})
        before = self.tables(self.b)
        with patch('atlas.world_simulation.invalidate_player_dynamics', side_effect=RuntimeError('rollback')):
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                self.b.world.ensure_snapshot(2)
        self.assertEqual(self.tables(self.b), before)

    def test_generation_stamps_the_captured_context_if_preference_changes_mid_run(self):
        self.a.world.settings.save({'hideWomensFootball': False})
        generate = self.b.world._team_first_player_stats
        changed = False

        def flip(*args, **kwargs):
            nonlocal changed
            if not changed:
                self.a.world.settings.save({'hideWomensFootball': True})
                changed = True
            return generate(*args, **kwargs)

        with patch.object(self.b.world, '_team_first_player_stats', side_effect=flip):
            self.b.world.ensure_snapshot(2)
        with self.b.database.connect() as conn:
            self.assertFalse(self.b.world.visibility_inputs_current(conn, 2))
            version = conn.execute('SELECT model_version FROM atlas_world_simulation_runs WHERE snapshot_id=2').fetchone()[0]
            self.assertTrue(version.endswith('|visibility-v1:0'))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM atlas_league_simulations WHERE snapshot_id=2').fetchone()[0], 4)
        self.assertEqual(self.leagues(self.b), [13])

    def test_legacy_and_initial_language_change_do_not_claim_or_invalidate_unknown_context(self):
        before = self.tables(self.b)
        self.a.world.settings.save({'language': 'es-ES'})
        self.assertEqual(self.b.world.cache_context(), ('atlas-world-simulation-v6', True))
        self.b.ensure_snapshot(2)
        self.assertEqual(self.tables(self.b), before)


if __name__ == '__main__':
    unittest.main()
