"""A complete-looking table cannot hide clubs known at the selected cut."""
from contextlib import closing
import sqlite3
import unittest

from atlas.competition_population import captured_league_population
from atlas.server_utils import reconstruct_standings
from atlas.match_competitive_context import _prior_league_table
from tests.test_competition_standings import game


class CompetitionPopulationTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.executescript('''CREATE TABLE team_states(snapshot_id,ea_team_id,league_ea_id);
            CREATE TABLE team_league_states(snapshot_id,team_ea_id,league_ea_id);
            INSERT INTO team_states VALUES(7,1,13),(7,2,13),(7,3,13),(7,4,13),(8,5,13),(9,6,99);
            INSERT INTO team_league_states SELECT * FROM team_states;''')

    def table(self, games):
        return reconstruct_standings(games, participant_population=captured_league_population(self.conn,7,13))

    def test_known_pending_clubs_complete_the_captured_population_without_results(self):
        before = list(self.conn.iterdump())
        table = self.table([game(), game(3,4,is_completed=0)])
        coverage = table['coverage']['participants']
        self.assertEqual(coverage['status'], 'matched_registry')
        self.assertEqual((coverage['snapshotId'],coverage['registeredTeams'],coverage['tableTeams']), (7,4,4))
        self.assertEqual(coverage['registrySources'], ['team_states','team_league_states'])
        loser = next(row for row in table['rows'] if row['team_id']==2)
        self.assertEqual(loser['position'],4)
        self.assertEqual(list(self.conn.iterdump()),before)

    def test_missing_clubs_keep_valid_totals_and_suppress_all_positions(self):
        table = self.table([game()])
        coverage = table['coverage']['participants']
        self.assertEqual(coverage['status'],'registry_mismatch')
        self.assertEqual(coverage['missingTeamIds'],[3,4])
        self.assertEqual(coverage['unexpectedTeamIds'],[])
        self.assertEqual([(r['team_id'],r['played'],r['points']) for r in table['rows']],[(1,1,3),(2,1,0)])
        self.assertTrue(all(r['position'] is None and r['position_status']=='participant_coverage' for r in table['rows']))

    def test_extra_calendar_clubs_are_not_silently_dropped(self):
        table=self.table([game(),game(3,4,is_completed=0),game(5,6,is_completed=0)])
        self.assertEqual(table['coverage']['participants']['unexpectedTeamIds'],[5,6])
        self.assertEqual(len(table['rows']),6)
        self.assertTrue(all(r['position'] is None for r in table['rows']))

    def test_disagreeing_registries_have_no_preferred_fallback(self):
        self.conn.execute('DELETE FROM team_league_states WHERE snapshot_id=7 AND team_ea_id=4')
        table=self.table([game(),game(3,4,is_completed=0)])
        population=table['coverage']['participants']
        self.assertEqual((population['status'],population['reason']),('unavailable','registries_disagree'))
        self.assertIsNone(population['registeredTeams'])
        self.assertTrue(all(r['position'] is None for r in table['rows']))

    def test_membership_never_borrows_a_future_or_other_league_cut(self):
        self.assertEqual(captured_league_population(self.conn,7,13)['teamIds'],[1,2,3,4])
        self.assertEqual(captured_league_population(self.conn,8,13)['teamIds'],[5])
        self.assertEqual(captured_league_population(self.conn,9,13)['reason'],'league_membership_missing')
        self.assertEqual(captured_league_population(self.conn,10,13)['reason'],'registry_unavailable')
        self.assertEqual(captured_league_population(self.conn,7,None)['reason'],'league_identity_unverified')

    def test_single_legacy_registry_is_explicit_and_not_proof_of_full_capture(self):
        self.conn.execute('DROP TABLE team_league_states')
        population=captured_league_population(self.conn,7,13)
        self.assertEqual(population['status'],'available')
        self.assertEqual(population['registrySources'],['team_states'])
        with closing(sqlite3.connect(':memory:')) as empty:
            self.assertEqual(captured_league_population(empty,7,13)['reason'],'registry_unavailable')

    def test_invalid_registered_id_or_unknown_completion_cannot_certify_the_table(self):
        for value in (0,1.5,'Infinity'):
            with self.subTest(value=value):
                self.conn.execute('UPDATE team_league_states SET team_ea_id=? WHERE snapshot_id=7 AND team_ea_id=4',(value,))
                population=captured_league_population(self.conn,7,13)
                self.assertEqual(population['reason'],'invalid_registry_team')
                self.conn.execute('UPDATE team_league_states SET team_ea_id=4 WHERE snapshot_id=7 AND team_ea_id=?',(value,))
        table=self.table([game(),game(3,4,is_completed=None)])
        self.assertEqual(table['coverage']['participants']['missingTeamIds'],[3,4])
        self.assertTrue(all(r['position'] is None for r in table['rows']))

    def test_pre_match_consumer_rejects_registry_disagreement(self):
        self.conn.row_factory=sqlite3.Row
        self.conn.executescript('''CREATE TABLE fixtures(id,career_id,home_team_ea_id,away_team_ea_id);
            CREATE TABLE fixture_observations(snapshot_id,fixture_id,competition_name,date,is_completed,
                home_team_name,away_team_name,home_score,away_score);
            INSERT INTO fixtures VALUES(1,1,1,2),(2,1,3,4);
            INSERT INTO fixture_observations VALUES
                (7,1,'League','2025-08-01',1,'A','B',3,0),
                (7,2,'League','2025-08-01',1,'C','D',1,0);''')
        table=_prior_league_table(self.conn,1,7,'2025-08-01',13,'League')
        self.assertEqual(table[1]['position'],1)
        self.conn.execute('DELETE FROM team_league_states WHERE snapshot_id=7 AND team_ea_id=4')
        self.assertEqual(_prior_league_table(self.conn,1,7,'2025-08-01',13,'League'),{})
