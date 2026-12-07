"""Transferred players retain disjoint club totals and captured-source precedence."""
from copy import deepcopy
import unittest

from atlas.competition_leaders import aggregate_competition_players, competition_leaders
from tests import test_competition_standings as standings_tests


def part(team, goals, *, player=101, apps=3, rating=7.0, assists=0):
    return dict(player_ea_id=player, display_name='Player', represented_team_ea_id=team,
                represented_team_name=f'Team {team}', appearances=apps, goals=goals,
                assists=assists, average_rating=rating)


class CompetitionLeadersTests(unittest.TestCase):
    def test_transfer_sums_clubs_and_weights_ratings_by_rated_appearances(self):
        rows = [part(100,9,apps=8,rating=8,assists=2), part(200,1,apps=3,rating=6)]
        before = deepcopy(rows)
        result = aggregate_competition_players(rows)
        self.assertEqual(result, aggregate_competition_players(list(reversed(rows))))
        self.assertEqual(rows, before)
        player = result[0]
        self.assertEqual((player['goals'],player['assists'],player['appearances']), (10,2,11))
        self.assertEqual((player['average_rating'],player['ratedAppearances']), (7.45,11))
        self.assertIsNone(player['represented_team_ea_id'])
        self.assertEqual([r['team_ea_id'] for r in player['representedTeams']], [100,200])
        self.assertEqual(player['source'], 'fc26')

    def test_captured_partition_replaces_only_its_club_estimate(self):
        observed = [part(100,9)]
        simulated = [part(100,50),part(200,1)]
        player = aggregate_competition_players(observed,simulated,aliases={100:'Alias'})[0]
        self.assertEqual(player['goals'],10)
        self.assertEqual(player['source'],'mixed')
        self.assertEqual([(r['team_name'],r['source']) for r in player['representedTeams']],
                         [('Alias','fc26'),('Team 200','atlas_simulation')])

    def test_partial_metric_and_rating_coverage_do_not_become_complete_zero_or_sample(self):
        rows = [part(100,9,apps=1),part(200,None,apps=10,rating=None)]
        player = aggregate_competition_players(rows)[0]
        self.assertIsNone(player['goals'])
        self.assertEqual(player['ratedAppearances'],1)
        self.assertEqual(player['appearances'],11)
        self.assertEqual(competition_leaders([player])[2],[])

    def test_equal_names_and_counts_use_integer_id_for_all_top_fives(self):
        rows = [part(100,1,player=player) for player in (11,9,8,7,6,2)]
        leaders = competition_leaders(aggregate_competition_players(rows))
        self.assertEqual(leaders,competition_leaders(aggregate_competition_players(rows[::-1])))
        for board in leaders[:3]:
            self.assertEqual([r['player_ea_id'] for r in board],[2,6,7,8,9])

    def test_invalid_identities_cannot_be_presented_as_a_known_club(self):
        for team in (None,0,-1,1.5):
            self.assertEqual(aggregate_competition_players([part(team,9)]),[])

    def test_single_partition_keeps_its_values_and_missing_rating(self):
        row = part(100,0,rating=None)
        player = aggregate_competition_players([row])[0]
        for field in row:
            self.assertEqual(player[field],row[field])
        self.assertEqual(player['ratedAppearances'],0)


class CompetitionLeadersApiTests(unittest.TestCase):
    def test_captured_competition_sums_only_this_snapshot_and_competition_without_writes(self):
        harness = standings_tests.CompetitionStandingsApiTests()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        harness.api.state.media.player_media = lambda player: None
        with harness.db.transaction() as conn:
            conn.executemany("INSERT INTO season_stat_states(snapshot_id,player_ea_id,competition_object_id,"
                             "represented_team_ea_id,display_name,appearances,goals,assists,average_rating,raw_json) "
                             "VALUES(30,101,?,?,'Player',?,?,0,7,'{}')",
                             [(9000,100,8,9),(9000,200,3,1),(9001,100,10,99)])
        with harness.db.connect() as conn:
            before = list(conn.iterdump())
        report = harness.api._competition(30,9000)
        self.assertEqual(len(report['topScorers']),1)
        player = report['topScorers'][0]
        self.assertEqual((player['goals'],player['appearances']),(10,11))
        self.assertEqual([r['team_ea_id'] for r in player['representedTeams']],[100,200])
        with harness.db.connect() as conn:
            self.assertEqual(list(conn.iterdump()),before)
