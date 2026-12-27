from __future__ import annotations

import unittest
import json
import sqlite3

from atlas.goalkeeper_metrics import contexts_for_exports, fixture_goalkeepers, summarize_keeper_matches


def fixture(*, second_keeper=False, minutes=90, shots_on_target=5,
            opponent_xg=1.8, conceded=1, team_conceded=1):
    teams = [
        {"teamIndex": 0, "teamEaId": 10,
         "stats": {"saves": 4, "goals_conceded": team_conceded}},
        {"teamIndex": 1, "teamEaId": 20,
         "stats": {"shots_on_target": shots_on_target,
                   "npk_expected_goals": 1.1,
                   "expected_goals_derived": opponent_xg}},
    ]
    players = [{"playerEaId": 1, "teamIndex": 0, "primaryPosition": "GK",
                "stats": {"minutes_played": minutes, "saves": 4,
                          "goals_conceded": conceded, "shots_against": 9}}]
    if second_keeper:
        players.append({"playerEaId": 2, "teamIndex": 0, "primaryPosition": "GK",
                        "stats": {"minutes_played": 15, "saves": 1, "goals_conceded": 0}})
    return teams, players


class GoalkeeperMetricsTests(unittest.TestCase):
    def side(self, **kwargs):
        teams, players = fixture(**kwargs)
        return fixture_goalkeepers(teams, players)["sides"][0]

    def test_one_keeper_reconciles_team_and_opponent(self):
        side = self.side()
        self.assertEqual(side["state"], "single_goalkeeper")
        self.assertEqual(side["metrics"]["saveRatePct"], 80.0)
        self.assertEqual(side["metrics"]["savesPer90"], 4.0)
        self.assertEqual(side["metrics"]["goalsConcededPer90"], 1.0)
        self.assertEqual(side["metrics"]["goalsPrevented"], 0.8)
        self.assertEqual(side["keepers"][0]["shotsAgainst"], 9.0)

    def test_two_keepers_keep_raw_rows_without_team_attribution(self):
        side = self.side(second_keeper=True)
        self.assertEqual(side["state"], "multiple_goalkeepers")
        self.assertEqual(len(side["keepers"]), 2)
        self.assertIsNone(side["eligibleKeeperId"])
        self.assertIsNone(side["metrics"]["saveRatePct"])
        self.assertIsNone(side["metrics"]["goalsPrevented"])
        self.assertIsNone(side["metrics"]["opponentXg"])
        self.assertEqual(side["opponentTeamFacts"]["opponentXg"], 1.8)

    def test_zero_and_unknown_minutes_are_not_attributable(self):
        teams, players = fixture(minutes=0)
        self.assertEqual(fixture_goalkeepers(teams, players)["sides"][0]["state"], "no_goalkeeper")
        players[0]["stats"]["minutes_played"] = None
        self.assertEqual(fixture_goalkeepers(teams, players)["sides"][0]["state"], "uncertain_minutes")
        self.assertEqual(fixture_goalkeepers(teams, [])["sides"][0]["state"], "no_goalkeeper")

    def test_save_rate_denominator_mismatch_remains_visible(self):
        side = self.side(shots_on_target=8)
        self.assertEqual(side["saveRateReason"], "shots_on_target_mismatch")
        self.assertIsNone(side["metrics"]["saveRatePct"])
        self.assertEqual(side["metrics"]["savesPer90"], 4.0)

    def test_missing_total_xg_hides_goals_prevented(self):
        side = self.side(opponent_xg=None)
        self.assertEqual(side["goalsPreventedReason"], "missing_total_opponent_xg")
        self.assertIsNone(side["metrics"]["goalsPrevented"])
        self.assertEqual(side["metrics"]["opponentNpkXg"], 1.1)

    def test_missing_goal_concession_pair_hides_conceded_rate(self):
        side = self.side(team_conceded=None)
        self.assertEqual(side["goalsPreventedReason"], "missing_goal_concession_pair")
        self.assertIsNone(side["metrics"]["goalsConcededPer90"])

    def test_trusted_observed_outfield_position_overrides_registered_gk(self):
        teams, players = fixture()
        evidence = fixture_goalkeepers(
            teams, players,
            observed_positions={1: {"position": "CB", "source": "career_playermatchratinghistory_position"}})
        self.assertEqual(evidence["sides"][0]["state"], "no_goalkeeper")

    def test_aggregate_uses_distinct_metric_samples(self):
        reconciled = self.side()
        mismatch = self.side(shots_on_target=8)
        multiple = self.side(second_keeper=True)
        summary = summarize_keeper_matches([reconciled, mismatch, multiple])
        self.assertEqual(summary["sample"]["appearances"], 3)
        self.assertEqual(summary["sample"]["saveRate"], 1)
        self.assertEqual(summary["sample"]["savesPer90"], 2)
        self.assertEqual(summary["sample"]["excluded"], 1)
        self.assertEqual(summary["saveRatePct"], 80.0)
        self.assertEqual(summary["savesPer90"], 4.0)
        self.assertEqual(summary["goalsPrevented"], 1.6)
        self.assertNotIn("denominators", summary)
        extended = summarize_keeper_matches([reconciled, mismatch, multiple], include_denominators=True)
        bases = extended.pop("denominators")
        self.assertEqual(extended, summary)
        self.assertEqual(bases["saveRatePct"], {"saves": 4, "opponentShotsOnTarget": 5})
        self.assertEqual(bases["savesPer90"], {"minutes": 180})
        rates = summarize_keeper_matches([reconciled, multiple, self.side(team_conceded=2)],
                                         report_appearances=4)["rates"]
        self.assertEqual(rates["saves"]["minutes"], 180)
        self.assertEqual(rates["goals_conceded"]["minutes"], 90)
        self.assertEqual(rates["goalsPrevented"]["coveragePct"], 25)
        self.assertAlmostEqual(rates["goalsPrevented"]["perMinute"], 0.8/90)


class GoalkeeperBatchPositionTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript('''
            CREATE TABLE snapshots(id,career_id,season_index,import_sequence);
            CREATE TABLE fixtures(id,career_id,fixture_key);
            CREATE TABLE match_stat_exports(id INTEGER PRIMARY KEY,snapshot_id,fixture_id,career_id);
            CREATE TABLE match_team_detailed_stats(export_id,team_index,team_ea_id,stats_json);
            CREATE TABLE match_player_detailed_stats(export_id,player_ea_id,team_index,minutes_played,stats_json);
            CREATE TABLE player_states(snapshot_id,ea_player_id,primary_position);
            CREATE TABLE player_match_performances(snapshot_id,fixture_key,player_ea_id,actual_position,actual_position_source);
            INSERT INTO snapshots VALUES(1,1,1,1),(2,1,1,2),(3,1,1,3),(4,2,1,2),(5,1,2,2);
            INSERT INTO fixtures VALUES(10,1,'fixture-10');
            INSERT INTO match_stat_exports VALUES(100,1,10,1);
            INSERT INTO player_states VALUES(1,1,'GK');
        ''')
        teams, players = fixture()
        for team in teams:
            self.conn.execute('INSERT INTO match_team_detailed_stats VALUES(100,?,?,?)',
                (team['teamIndex'], team['teamEaId'], json.dumps(team['stats'])))
        self.conn.execute('INSERT INTO match_player_detailed_stats VALUES(100,1,0,90,?)', (json.dumps(players[0]['stats']),))

    def observe(self, snapshot, position, source='career_playermatchratinghistory_position', player=1):
        self.conn.execute('INSERT INTO player_match_performances VALUES(?,?,?,?,?)',
                          (snapshot, 'fixture-10', player, position, source))

    def side(self, sequence=None):
        return contexts_for_exports(self.conn, [100], as_of_import_sequence=sequence)[100]['sides'][0]

    def test_observed_position_is_bounded_by_career_season_and_selected_cutoff(self):
        self.observe(1, 'GK')
        self.observe(2, 'CB')
        self.observe(3, 'GK')
        self.observe(4, 'GK')  # Other career cannot override the selected CB.
        self.observe(5, 'GK')  # Nor can the next season with the same fixture key.
        early, selected, later = self.side(1), self.side(2), self.side(3)
        self.assertEqual(early['state'], 'single_goalkeeper')
        self.assertEqual(early['keepers'][0]['positionBasis'], 'observed')
        self.assertEqual(selected['state'], 'no_goalkeeper')
        self.assertIsNone(selected['metrics']['saveRatePct'])
        self.assertEqual(later['state'], 'single_goalkeeper')
        self.assertEqual(self.side()['state'], 'single_goalkeeper')  # Default: export's capture cutoff.

    def test_untrusted_latest_position_does_not_erase_trusted_evidence(self):
        self.observe(1, 'CB')
        self.observe(2, 'GK', source='registered_position')
        self.assertEqual(self.side(2)['state'], 'no_goalkeeper')
        self.conn.execute('DELETE FROM player_match_performances')
        side = self.side(2)
        self.assertEqual(side['state'], 'single_goalkeeper')
        self.assertEqual(side['keepers'][0]['positionBasis'], 'registered')

    def test_observed_emergency_keeper_prevents_single_keeper_attribution(self):
        self.observe(1, 'GK')
        self.observe(2, 'GK', player=2)
        self.conn.execute("INSERT INTO player_states VALUES(1,2,'CB')")
        self.conn.execute('INSERT INTO match_player_detailed_stats VALUES(100,2,0,15,?)',
                          (json.dumps({'minutes_played': 15, 'saves': 0, 'goals_conceded': 0}),))
        self.assertEqual(self.side(1)['state'], 'single_goalkeeper')
        side = self.side(2)
        self.assertEqual(side['state'], 'multiple_goalkeepers')
        self.assertIsNone(side['metrics']['opponentXg'])
        self.assertIsNone(side['eligibleKeeperId'])
        self.assertEqual({k['playerEaId'] for k in side['keepers']}, {1, 2})

    def test_batch_queries_stay_bounded_and_read_only_with_more_than_400_exports(self):
        self.observe(1, 'GK')
        self.conn.executemany('INSERT INTO match_stat_exports VALUES(?,1,10,1)',
                              ((i,) for i in range(101, 501)))
        self.conn.commit()
        self.conn.execute('PRAGMA query_only=ON')
        queries = []
        self.conn.set_trace_callback(queries.append)
        result = contexts_for_exports(self.conn, list(range(100, 501)), as_of_import_sequence=2)
        self.assertEqual(len(result), 401)
        self.assertEqual(result[100]['sides'][0]['keepers'][0]['positionBasis'], 'observed')
        self.assertEqual(result[500]['sides'], [])
        self.assertEqual(len([sql for sql in queries if sql.lstrip().startswith('SELECT')]), 6)


if __name__ == "__main__":
    unittest.main()
