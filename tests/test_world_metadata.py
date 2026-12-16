"""Legacy missing round metadata is unavailable, not a confirmed zero."""
from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.world_simulation import WorldSimulationService


class WorldMetadataTests(unittest.TestCase):
    def test_league_descriptors_keep_known_zero_and_do_not_invent_missing_or_invalid_rounds(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('CREATE TABLE atlas_league_simulations(snapshot_id,league_ea_id,league_name,'
                         'matches_played,source,details_json)')
            cases = [({},(None,None)),({'completedRounds':0,'totalRounds':38},(0,38)),
                     ({'completedRounds':2.5,'totalRounds':-1},(None,None)),
                     ({'completedRounds':False,'totalRounds':'NaN'},(None,None))]
            for league,(details,_) in enumerate(cases,1):
                conn.execute("INSERT INTO atlas_league_simulations VALUES(1,?, ?,0,'simulated',?)",
                             (league,f'League {league}',json.dumps(details)))
            conn.commit()
            before = list(conn.iterdump())
            world = WorldSimulationService(SimpleNamespace(connect=lambda:conn))
            with patch.object(world,'ensure_snapshot'),patch('atlas.world_simulation.league_rule_summary',return_value=None):
                rows = world.simulated_leagues(1)
            self.assertEqual([(row['completedRounds'],row['totalRounds']) for row in rows],
                             [expected for _,expected in cases])
            self.assertEqual(list(conn.iterdump()),before)
