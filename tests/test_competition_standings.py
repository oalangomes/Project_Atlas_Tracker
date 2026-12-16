"""Reconstructed standings cannot invent results or alphabetical tie-breaks."""
import unittest
import json
from types import SimpleNamespace
import sqlite3
from contextlib import closing

from atlas.server_utils import aggregate_standings, reconstruct_standings
from atlas.server_queries import QueryApiMixin
from atlas.match_competitive_context import _prior_league_table
from tests import test_analysis_fixture_scope as fixtures


def game(home=1, away=2, hs=1, aw=0, **updates):
    return dict(home_team_ea_id=home, away_team_ea_id=away, home_team_name=f'Team {home}',
                away_team_name=f'Team {away}', home_score=hs, away_score=aw, is_completed=1) | updates


class CompetitionStandingsTests(unittest.TestCase):
    def test_invalid_completed_games_do_not_create_phantom_clubs_or_results(self):
        cases = [game(hs=None), game(away=None), game(home=0), game(home=1, away=1),
                 game(hs=-1), game(hs='1.5'), game(hs='Infinity'), game(away=2.5)]
        for fixture in cases:
            with self.subTest(fixture=fixture):
                self.assertEqual(aggregate_standings([fixture]), [])

    def test_unresolved_ties_have_no_alphabetical_position_but_keep_zero_scores(self):
        rows = aggregate_standings([game(1, 2, 0, 0), game(3, 4, 0, 0)])
        self.assertEqual([row['position'] for row in rows], [None] * 4)
        self.assertTrue(all(row['played'] == 1 and row['points'] == 1 for row in rows))
        self.assertTrue(all(row['goals_for'] == 0 and row['goal_difference'] == 0 for row in rows))

    def test_missing_completed_result_suppresses_rank_without_discarding_valid_totals(self):
        rows = aggregate_standings([game(), game(3, 4, None, 0)])
        self.assertEqual([row['team_id'] for row in rows], [1, 2])
        self.assertEqual([row['position'] for row in rows], [None, None])
        self.assertEqual([(row['played'], row['points']) for row in rows], [(1, 3), (1, 0)])

    def test_coverage_counts_only_finished_valid_games_and_keeps_exact_zero(self):
        data = reconstruct_standings([game(hs='1e0', aw='0.0'), game(3, 4, 5, 0, is_completed=0)])
        self.assertEqual([(row['team_id'], row['position'], row['played'], row['points']) for row in data['rows']],
                         [(1, 1, 1, 3), (3, None, 0, 0), (4, None, 0, 0), (2, 4, 1, 0)])
        self.assertEqual(data['coverage']['completedFixtures'], 1)
        self.assertEqual(data['coverage']['eligibleCompletedFixtures'], 1)
        self.assertEqual(data['coverage']['unresolvedTieTeams'], 2)
        partial = reconstruct_standings([game(), game(hs=None), game(home=0)])
        self.assertEqual(partial['coverage']['excludedReasons'], {'invalid_score': 1, 'invalid_teams': 1})
        self.assertEqual(partial['coverage']['excludedCompletedFixtures'], 2)
        self.assertEqual(partial['coverage']['rankedTeams'], 0)
        self.assertEqual(reconstruct_standings([])['coverage']['status'], 'empty')

    def test_pending_calendar_includes_clubs_without_counting_unplayed_scores(self):
        data = reconstruct_standings([game(1, 2, 7, 3, is_completed=0),
                                      game(2, 3, None, None, is_completed='0')])
        self.assertEqual([row['team_id'] for row in data['rows']], [1, 2, 3])
        self.assertTrue(all(row['played'] == row['points'] == row['goals_for'] == row['goals_against'] == 0
                            and row['position'] is None for row in data['rows']))
        self.assertEqual(data['coverage']['completedFixtures'], 0)
        self.assertEqual(data['coverage']['status'], 'empty')
        self.assertEqual(data['coverage']['coveredTeams'], 3)
        self.assertEqual(data['coverage']['teamsWithoutResults'], 3)

    def test_invalid_pending_participants_do_not_create_phantom_clubs(self):
        for home, away in ((0, 2), (1, None), (1, 1), (1, 2.5), ('NaN', 2)):
            with self.subTest(home=home, away=away):
                data = reconstruct_standings([game(home, away, is_completed=0)])
                self.assertEqual(data['rows'], [])
                self.assertEqual(data['coverage']['excludedCompletedFixtures'], 0)
        for status in (None, '', 'unknown', 2):
            with self.subTest(status=status):
                self.assertEqual(reconstruct_standings([game(is_completed=status)])['rows'], [])

    def test_pending_order_does_not_change_results_or_rank_and_partial_stays_unknown(self):
        played, pending = game(), game(3, 4, is_completed=0)
        self.assertEqual(reconstruct_standings([played, pending]), reconstruct_standings([pending, played]))
        data = reconstruct_standings([played, pending, game(5, 6, hs=None)])
        self.assertEqual({row['team_id'] for row in data['rows']}, {1, 2, 3, 4})
        self.assertTrue(all(row['position'] is None for row in data['rows']))
        self.assertEqual(data['coverage']['excludedCompletedFixtures'], 1)

    def test_prior_match_context_does_not_drop_missing_results_before_ranking(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""CREATE TABLE team_states(snapshot_id,ea_team_id,league_ea_id);
                CREATE TABLE fixtures(id,career_id,home_team_ea_id,away_team_ea_id);
                CREATE TABLE fixture_observations(snapshot_id,fixture_id,competition_name,date,is_completed,
                    home_team_name,away_team_name,home_score,away_score);
                INSERT INTO team_states VALUES(1,1,13),(1,2,13),(1,3,13),(1,4,13);
                INSERT INTO fixtures VALUES(1,1,1,2),(2,1,3,4),(3,1,1,3);
                INSERT INTO fixture_observations VALUES
                    (1,1,'League','2025-08-01',1,'A','B',1,0),
                    (1,2,'League','2025-08-01',1,'C','D',2,0),
                    (1,3,'League','2025-08-01',1,'A','C',NULL,0);""")
            for away, score in ((3, None), (9999, 1), (0, 1)):
                with self.subTest(away=away, score=score):
                    conn.execute('UPDATE fixtures SET away_team_ea_id=? WHERE id=3', (away,))
                    conn.execute('UPDATE fixture_observations SET home_score=? WHERE fixture_id=3', (score,))
                    self.assertEqual(_prior_league_table(conn, 1, 1, '2025-08-01', 13, 'League'), {})


class CompetitionStandingsApiTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.AnalysisFixtureScopeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.db = fixture.db
        self.api = QueryApiMixin()
        self.api.state = SimpleNamespace(database=self.db, media=SimpleNamespace(
            team_brief=lambda team: {'teamId': team},
            competition_identity=lambda competition, **kwargs: {'competitionObjectId': competition}))
        self.api._enrich_fixtures = lambda rows, *args: rows
        self.api._competition_format = lambda *args: {'type': self.kind, 'hasTable': self.kind != 'knockout', 'leaguePhaseGroups': [1] if self.kind == 'hybrid' else [], 'participantLeagueId':13 if self.kind=='league' else None}
        self.kind = 'league'
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(1,'competition','9000',30,30)")
            entity = conn.execute("SELECT id FROM entities WHERE entity_type='competition'").fetchone()[0]
            conn.execute("INSERT INTO competition_states VALUES(30,?,9000,13,'League','{}')", (entity,))

    def observe(self, fixture, home, away, hs, aw, group=1, *, competition_id=9000):
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO fixtures(id,career_id,fixture_key,competition_object_id,home_team_ea_id,away_team_ea_id) '
                         'VALUES(?,1,?,?,?,?)', (fixture, f'new-{fixture}', competition_id, home, away))
            conn.execute('INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,'
                         'managed_team_involved,home_team_name,away_team_name,home_score,away_score,raw_json) '
                         "VALUES(30,?,?,'2025-08-01',1,1,?,?,?,?,?)",
                         (fixture, f'new-{fixture}', f'Team {home}', f'Team {away}', hs, aw, json.dumps({'match_group_id': group})))

    def test_partial_table_and_current_position_share_unknown_rank_without_writes(self):
        self.observe(101, 100, 200, 1, 0)
        self.observe(102, 100, 200, None, 0)
        with self.db.connect() as conn:
            before = list(conn.iterdump())
        result = self.api._competition(30, 9000)
        self.assertEqual(result['standingsCoverage']['eligibleCompletedFixtures'], 1)
        self.assertEqual(result['standingsCoverage']['excludedCompletedFixtures'], 1)
        self.assertTrue(all(row['position'] is None for row in result['standings']))
        with self.db.connect() as conn:
            self.assertIsNone(self.api._current_league_position(conn, 30, 100))
            self.assertEqual(list(conn.iterdump()), before)

    def test_hybrid_table_counts_only_identified_league_phase(self):
        self.kind = 'hybrid'
        self.observe(101, 100, 200, 1, 0, group=1)
        self.observe(102, 100, 300, 5, 0, group=9)
        result = self.api._competition(30, 9000)
        own = next(row for row in result['standings'] if row['team_id'] == 100)
        self.assertEqual((own['played'], own['points'], own['goals_for']), (1, 3, 1))
        self.assertEqual(result['standingsCoverage']['completedFixtures'], 1)
        self.assertEqual(result['summary']['completed'], 2)
        self.kind = 'knockout'
        cup = self.api._competition(30, 9000)
        self.assertEqual(cup['standings'], [])
        self.assertEqual(cup['standingsCoverage']['status'], 'not_applicable')

    def test_missing_registered_clubs_block_page_and_current_position_without_writes(self):
        self.observe(101,100,200,1,0)
        with self.db.transaction() as conn:
            conn.executemany("INSERT INTO team_league_states(snapshot_id,team_ea_id,league_ea_id,raw_json) VALUES(30,?,13,'{}')",
                             [(team,) for team in (100,200,300,400)])
        with self.db.connect() as conn:
            before=list(conn.iterdump())
        data=self.api._competition(30,9000)
        self.assertEqual(data['standingsCoverage']['participants']['missingTeamIds'],[300,400])
        self.assertTrue(all(row['position'] is None for row in data['standings']))
        self.assertTrue(data["squadOverview"]["registeredLeague"])
        self.assertEqual({club["teamId"] for club in data["squadOverview"]["clubs"]}, {100, 200, 300, 400})
        self.assertIsNone(data["squadOverview"]["averages"]["weeklyPayroll"]["value"])
        with self.db.connect() as conn:
            self.assertIsNone(self.api._current_league_position(conn,30,100))
            self.assertEqual(list(conn.iterdump()),before)

    def test_squad_overview_does_not_expand_a_playoff_to_the_domestic_league(self):
        with self.db.transaction() as conn:
            entity = conn.execute(
                """INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                   VALUES(1,'competition','9001',30,30)"""
            ).lastrowid
            conn.execute("INSERT INTO competition_states VALUES(30,?,9001,13,'Barrages Ligue 1','{}')", (entity,))
            conn.executemany(
                "INSERT INTO team_league_states(snapshot_id,team_ea_id,league_ea_id,raw_json) VALUES(30,?,13,'{}')",
                [(100,), (200,), (300,)],
            )
        self.observe(101, 100, 200, 1, 0, competition_id=9001)
        data = self.api._competition(30, 9001)
        self.assertFalse(data["squadOverview"]["registeredLeague"])
        self.assertEqual({club["teamId"] for club in data["squadOverview"]["clubs"]}, {100, 200})

    def test_confirmed_captured_population_keeps_current_position(self):
        self.observe(101,100,200,1,0)
        with self.db.transaction() as conn:
            conn.executemany("INSERT INTO team_league_states(snapshot_id,team_ea_id,league_ea_id,raw_json) VALUES(30,?,13,'{}')",
                             [(100,),(200,)])
        data=self.api._competition(30,9000)
        self.assertEqual(data['standingsCoverage']['participants']['status'],'matched_registry')
        with self.db.connect() as conn:
            self.assertEqual(self.api._current_league_position(conn,30,100)['position'],1)

    def test_hybrid_population_is_not_assumed_to_be_the_domestic_league(self):
        self.kind='hybrid'
        self.observe(101,100,200,1,0)
        data=self.api._competition(30,9000)
        self.assertEqual(data['standingsCoverage']['participants']['reason'],'league_identity_unverified')
        self.assertTrue(all(row['position'] is None for row in data['standings']))

    def test_participant_inference_cannot_certify_its_own_league_identity(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO reference_leagues(ea_league_id,league_name) VALUES(13,'Known League')")
        self.api.state.media._participant_league_id=lambda *args:(13,1.0)
        inferred=QueryApiMixin._competition_format(self.api,30,9000,'Renamed League',None,[])
        self.assertEqual(inferred['staticCompetitionId'],13)
        self.assertIsNone(inferred['participantLeagueId'])
        exact=QueryApiMixin._competition_format(self.api,30,9000,'Known League',None,[])
        self.assertEqual(exact['participantLeagueId'],13)
        cup=QueryApiMixin._competition_format(self.api,30,9000,'Champions League',13,[])
        self.assertIsNone(cup['participantLeagueId'])


if __name__ == '__main__':
    unittest.main()
