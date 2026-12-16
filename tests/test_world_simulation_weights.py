"""PERF-02: local reuse must preserve seeded team-season outcomes and budgets."""
import hashlib
import json
import unittest
from unittest.mock import patch

import atlas.world_simulation as world


class WorldSimulationWeightTests(unittest.TestCase):
    def arguments(self):
        positions = ['GK','RB','CB','CB','LB','CDM','CM','CAM','LW','RW','ST'] * 2
        return {'seed':'perf02-weight-sample', 'squad':[
            {'ea_player_id':i+1,'overall':75-i//3,'potential':82,'primary_position':position}
            for i,position in enumerate(positions)], 'team_matches':8,'team_goals_for':12,
            'team_goals_against':5,'team_strength':70,'team_overall':70,
            'ages':{i:22 for i in range(1,23)},'injuries':{},'ranks':{i:(i,22) for i in range(1,23)}}

    def test_full_hybrid_and_zero_match_outcomes_match_pre_optimization_seeded_results(self):
        # Whole-output fingerprints captured from committed world v6 before PERF-02 reuse.
        cases = [
            ({}, 'b52a8ebc98ee19627c61555a687fc1c07acad25d02eaf63c94777b77f40aa272'),
            ({'observed_rows':{11:{'appearances':3,'goals':2,'assists':1,'goals_conceded':0}}},
             'e6dd87f0a75756b7191617416d9a31e71d158d69eca1533902b43364fbb4be70'),
            ({'team_matches':0,'team_goals_for':0,'team_goals_against':0},
             'f7c54f2fb9f063b418fedb1fa0cda84b0d95540810b8a0b3e09497c2c47e6b33'),
        ]
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                result,integrity = world.WorldSimulationService._team_first_player_stats(**(self.arguments()|overrides))
                raw = json.dumps((result,integrity),sort_keys=True,separators=(',',':')).encode()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),expected)
                self.assertTrue(integrity['goalBudgetSatisfied'])
                self.assertLessEqual(integrity['maxPlayersActuallyUsedInSyntheticMatch'],16)
                self.assertLessEqual(integrity['maxSubsActuallyUsedInSyntheticMatch'],5)
                self.assertEqual(sum(row['goals'] for row in result.values())+integrity['observedGoals'],
                                 integrity['teamGoalsFor'])

    def test_weights_are_bounded_to_one_call_and_changed_injury_is_not_reused(self):
        arguments = self.arguments()
        with patch.object(world,'_expected_usage',wraps=world._expected_usage) as calculate:
            healthy = world.WorldSimulationService._team_first_player_stats(**arguments)
            self.assertLessEqual(calculate.call_count,len(arguments['squad']))
        injured = world.WorldSimulationService._team_first_player_stats(**(arguments|{'injuries':{1:1}}))
        self.assertEqual(healthy[0][1]['appearances'],8)
        self.assertEqual(injured[0][1]['appearances'],5)
        raw = json.dumps(injured,sort_keys=True,separators=(',',':')).encode()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         'fd92e1311e6ddcc183a9541af11455b6749f4863d4e902ae058783e05ebd2a46')
        self.assertEqual(world.WorldSimulationService._team_first_player_stats(**arguments),healthy)


if __name__ == '__main__':
    unittest.main()
