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

    def test_each_counter_requires_its_own_known_total_without_displacing_recorded_zero(self):
        rows = [part(100,None,player=i,assists=7) for i in range(1,7)]
        rows += [part(100,0,player=101,assists=None),part(100,2,player=102,apps=None,assists=0)]
        for pid, invalid in enumerate((-1,1.5,'bad',float('nan'),float('inf')),201):
            rows.append(part(100,invalid,player=pid,assists=0))
        players = aggregate_competition_players(rows)
        before = deepcopy(players)
        scorers, assists, _, _ = competition_leaders(players)
        self.assertEqual([row['player_ea_id'] for row in scorers],[102,101])
        self.assertEqual(scorers[1]['goals'],0)
        self.assertIsNone(scorers[1]['assists'])
        self.assertIsNone(scorers[0]['appearances'])
        self.assertEqual([row['player_ea_id'] for row in assists],[1,2,3,4,5])
        self.assertTrue(all(row['goals'] is None for row in assists))
        self.assertEqual(players,before)

    def test_secondary_unknown_is_not_treated_as_a_known_zero_tie(self):
        for primary, secondary in (('goals','assists'),('assists','goals')):
            with self.subTest(primary=primary):
                rows = [part(100,1,player=1,assists=1),part(100,1,player=2,assists=1)]
                rows[0].update(display_name='A unknown',**{primary:2,secondary:None})
                rows[1].update(display_name='Z known',**{primary:2,secondary:0})
                players=aggregate_competition_players(rows)
                board=competition_leaders(players)[0 if primary=='goals' else 1]
                self.assertEqual([row['player_ea_id'] for row in board],[2,1])
                self.assertIsNone(board[1][secondary])

    def test_explicit_zero_appearances_cannot_lead_counters_in_either_source(self):
        for source in ('captured','estimated'):
            with self.subTest(source=source):
                rows=[part(100,99,player=1,apps=0,assists=99),part(100,0,player=2,apps=1)]
                players=aggregate_competition_players(rows if source=='captured' else [],
                                                     rows if source=='estimated' else [])
                before=deepcopy(players)
                for board in competition_leaders(players)[:2]:
                    self.assertEqual([row['player_ea_id'] for row in board],[2])
                    self.assertEqual((board[0]['goals'],board[0]['assists']),(0,0))
                self.assertEqual(players,before)
                self.assertEqual(competition_leaders(players[:1])[:2],([],[]))


class CompetitionLeadersApiTests(unittest.TestCase):
    def test_captured_competition_keeps_known_counters_without_using_absent_or_unplayed_totals(self):
        harness=standings_tests.CompetitionStandingsApiTests();harness.setUp()
        self.addCleanup(harness.doCleanups)
        harness.api.state.media.player_media=lambda player:None
        with harness.db.transaction() as conn:
            conn.executemany("INSERT INTO season_stat_states(snapshot_id,player_ea_id,competition_object_id,"
                             "represented_team_ea_id,display_name,appearances,goals,assists,raw_json) "
                             "VALUES(30,?,9000,100,?,?,?,?,'{}')",[
                                 (101,'Unknown goals',1,None,10),(102,'Known zero',1,0,None),
                                 (103,'Unplayed',0,99,99),(104,'Unknown appearances',None,2,0)])
        with harness.db.connect() as conn:before=list(conn.iterdump())
        report=harness.api._competition(30,9000)
        self.assertEqual([row['player_ea_id'] for row in report['topScorers']],[104,102])
        self.assertEqual([row['player_ea_id'] for row in report['topAssists']],[101,104])
        self.assertIsNone(report['topAssists'][0]['goals'])
        with harness.db.connect() as conn:self.assertEqual(list(conn.iterdump()),before)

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
