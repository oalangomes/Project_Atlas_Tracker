"""A club alias is an input to the existing world table's final tie break."""
from pathlib import Path
import unittest
from unittest.mock import patch

from atlas.club_names import ClubNameService
from atlas.finance_core import FinanceCoreService
from atlas.financial import FinancialService, PROFILE_FILE
from atlas.player_finance import PlayerFinanceService
from tests import test_club_name_administration as admin_fixtures
from tests import test_visibility_derivatives as world_fixtures


class ClubNameDerivativeTests(unittest.TestCase):
    def setUp(self):
        fixture = world_fixtures.VisibilityDerivativeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.service, self.db = fixture, fixture.b, fixture.b.database
        self.names = ClubNameService(self.db)

    def table(self):
        return self.service.world.league_table(2, 13)['items']

    def test_alias_refreshes_the_existing_tie_break_and_preserves_facts_other_workspace(self):
        before = self.table()
        self.assertEqual([row['team_ea_id'] for row in before], [100, 200])
        tables, other = self.fixture.tables(self.service), self.fixture.tables(self.fixture.a)
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'})
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM atlas_world_simulation_runs').fetchone()[0], 0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM player_dynamic_states').fetchone()[0], 0)
        after = self.table()
        self.assertEqual([row['team_ea_id'] for row in after], [200, 100])
        self.assertEqual(after[1]['team_name'], 'ZZZ renamed')
        def numeric(rows):
            return {r['team_ea_id']: tuple(r[k] for k in ('points', 'wins', 'draws', 'losses', 'goals_for', 'goals_against'))
                    for r in rows}
        self.assertEqual(numeric(after), numeric(before))
        for table in ('player_states', 'team_states'):
            self.assertEqual(self.fixture.tables(self.service)[table], tables[table])
        self.assertEqual(self.fixture.tables(self.fixture.a), other)

    def test_removing_alias_restores_table_and_repeated_removal_keeps_cache(self):
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'})
        self.assertEqual([row['team_ea_id'] for row in self.table()], [200, 100])
        self.names.delete(1, 100)
        self.assertEqual([row['team_ea_id'] for row in self.table()], [100, 200])
        self.service.ensure_snapshot(2)
        before = self.fixture.tables(self.service)
        self.names.delete(1, 100)
        self.assertEqual(self.fixture.tables(self.service), before)

    def test_note_only_or_identical_save_does_not_invalidate_ready_states(self):
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'})
        self.service.ensure_snapshot(2)
        before = self.fixture.tables(self.service)
        self.names.save(1, {'eaTeamId': 100, 'displayName': ' ZZZ renamed ', 'note': 'Updated note'})
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed', 'note': 'Updated note'})
        self.assertEqual(self.fixture.tables(self.service), before)
        item = next(row for row in self.names.list(1)['items'] if row['eaTeamId'] == 100)
        self.assertEqual(item['note'], 'Updated note')

    def test_alias_save_and_delete_roll_back_with_partial_invalidation(self):
        def attempt(action):
            before, aliases = self.fixture.tables(self.service), self.names.mapping(1)
            with patch('atlas.derived_state.invalidate_player_dynamics', side_effect=RuntimeError('rollback')):
                with self.assertRaisesRegex(RuntimeError, 'rollback'):
                    action()
            self.assertEqual(self.fixture.tables(self.service), before)
            self.assertEqual(self.names.mapping(1), aliases)

        attempt(lambda: self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'}))
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'})
        self.service.ensure_snapshot(2)
        attempt(lambda: self.names.delete(1, 100))

    def test_readonly_finance_waits_for_new_dynamics_after_rename(self):
        profile = Path(__file__).resolve().parents[1] / 'reference/financial' / PROFILE_FILE
        finance = PlayerFinanceService(self.db, FinancialService(self.db, profile), FinanceCoreService(self.db), self.service)
        self.names.save(1, {'eaTeamId': 100, 'displayName': 'ZZZ renamed'})
        before = self.fixture.tables(self.service)
        with self.db.connect() as conn, patch.object(self.service, 'ensure_snapshot', side_effect=AssertionError('read-only')):
            cut = conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone()
            self.assertEqual(finance.comparison_many(conn, cut, [1002]), {})
        self.assertEqual(self.fixture.tables(self.service), before)
        self.service.ensure_snapshot(2)
        with self.db.connect() as conn:
            self.assertGreater(finance.comparison_many(conn, cut, [1002])[1002]['marketValue'], 0)

    def test_club_absent_from_world_keeps_cache_and_is_named_when_later_included(self):
        before = self.fixture.tables(self.service)
        self.names.save(1, {'eaTeamId': 300, 'displayName': 'Custom women club'})
        self.assertEqual(self.fixture.tables(self.service), before)
        self.service.world.settings.save({'hideWomensFootball': False})
        rows = self.service.world.league_table(2, 53)['items']
        self.assertEqual(next(row['team_name'] for row in rows if row['team_ea_id'] == 300), 'Custom women club')

    def test_same_team_id_in_another_career_keeps_its_markers_and_states(self):
        fixture = admin_fixtures.ClubNameAdministrationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with self.db.connect() as conn:
            source = dict(conn.execute('SELECT * FROM atlas_league_simulations WHERE snapshot_id=2 AND team_ea_id=100').fetchone())
        with fixture.db.transaction() as conn:
            for sid, career in ((50, 1), (60, 2)):
                conn.execute("INSERT INTO atlas_world_simulation_runs(snapshot_id,model_version,created_at,updated_at) "
                             "VALUES(?,'atlas-world-simulation-v6','now','now')", (sid,))
                conn.execute("""INSERT INTO player_dynamic_states(career_id,snapshot_id,player_ea_id,base_overall,potential,
                    dynamic_overall,dynamic_delta,form_score,morale_score,fitness_score,performance_source,confidence,
                    model_version,created_at,updated_at) VALUES(?,?,7,70,80,70,0,50,50,100,'simulated',0.5,
                    'atlas-dynamic-performance-v13','now','now')""", (career, sid))
            source.update(snapshot_id=50, team_ea_id=10)
            conn.execute(f"INSERT INTO atlas_league_simulations ({','.join(source)}) VALUES ({','.join('?' for _ in source)})", tuple(source.values()))
        def other():
            with fixture.db.connect() as conn:
                return ([tuple(row) for row in conn.execute('SELECT * FROM atlas_world_simulation_runs WHERE snapshot_id=60')],
                        [tuple(row) for row in conn.execute('SELECT * FROM player_dynamic_states WHERE career_id=2')])
        before = other()
        fixture.service.save(1, {'eaTeamId': 10, 'displayName': 'New name'})
        self.assertEqual(other(), before)
        with fixture.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM player_dynamic_states WHERE career_id=1').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
