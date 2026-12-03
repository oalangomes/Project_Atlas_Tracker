"""Movement identities retain scalar semantics while avoiding connection growth."""
import copy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.media_identity import MediaIdentityMixin
from atlas.server_queries import QueryApiMixin


class CountingDatabase:
    def __init__(self, database):
        self.database = database
        self.connections = 0

    def connect(self):
        self.connections += 1
        return self.database.connect()


class MovementMediaTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'media.sqlite3')
        self.counted = CountingDatabase(self.db)
        self.media = MediaIdentityMixin()
        self.media.database = self.counted
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO reference_teams(ea_team_id,team_name,color1,color2,color3) "
                         "VALUES(10,'Original','#112233','#112233','#445566')")
            for asset_id, entity, ea_id, season, active, status, stamp in (
                (1,'club',10,2025,1,'assigned','2026-03-01'),
                (2,'club',10,None,1,'assigned','2026-01-01'),
                (3,'club',10,0,1,'assigned','2026-01-01'),
                (4,'club',20,2024,1,'assigned','2026-02-01'),
                (5,'club',20,2025,1,'assigned','2026-03-01'),
                (6,'club',20,0,0,'assigned','2026-04-01'),
                (7,'club',20,0,1,'ignored','2026-04-01'),
                (8,'player',7,None,1,'assigned','2026-01-01'),
                (9,'player',7,2025,1,'assigned','2026-03-01'),
            ):
                conn.execute("""INSERT INTO media_assets(id,media_type,entity_type,ea_id,season_start,
                    source_path,original_name,source_hash,content_hash,status,is_active,imported_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,'source',?,?,?,?,?)""",
                    (asset_id,'club_logo' if entity=='club' else 'player_portrait',entity,ea_id,season,
                     f'asset-{asset_id}',f'{asset_id}.png',str(asset_id)*32,status,active,stamp,stamp))

    def test_bulk_matches_scalar_with_assets_missing_references_and_season_fallbacks(self):
        teams = [0,10,20,999,10]
        players = [0,7,8,7]
        expected_teams = {i:self.media.team_brief(i) for i in teams}
        expected_players = {i:self.media.player_media(i) for i in players}
        self.assertEqual(self.media.team_brief_many(teams), expected_teams)
        self.assertEqual(self.media.player_media_many(players), expected_players)
        self.assertEqual(expected_teams[10]['logo']['id'],3)
        self.assertEqual(expected_teams[20]['logo']['id'],5)
        self.assertEqual(expected_players[7]['portrait']['id'],8)
        self.assertEqual(expected_teams[999]['colors'],[])
        self.assertIsNone(expected_players[8]['portrait'])
        self.counted.connections = 0
        self.assertEqual(self.media.team_brief_many([]),{})
        self.assertEqual(self.media.player_media_many([]),{})
        self.assertEqual(self.counted.connections,0)

    def test_batches_stay_within_parameter_limit_and_reobserve_changes_next_request(self):
        ids = list(range(2000))
        self.media.team_brief_many(ids)
        self.assertEqual(self.counted.connections,2)
        before = self.media.team_brief_many([10])[10]
        with self.db.transaction() as conn:
            conn.execute("UPDATE reference_teams SET team_name='Changed',color1='#abcdef' WHERE ea_team_id=10")
            conn.execute("UPDATE media_assets SET is_active=0 WHERE id=3")
        after = self.media.team_brief_many([10])[10]
        self.assertEqual(before['referenceName'],'Original')
        self.assertEqual(after,self.media.team_brief(10))
        self.assertEqual(after['referenceName'],'Changed')
        self.assertEqual(after['logo']['id'],2)

    def test_complete_movement_payloads_match_scalar_enrichment_without_per_event_connections(self):
        handler = object.__new__(QueryApiMixin)
        handler.state = SimpleNamespace(database=self.counted,media=self.media)
        handler._snapshot = lambda conn,sid: {'id':sid,'career_id':1,'import_sequence':2}
        handler._season_context = lambda *a: (1,[{'season_index':1}],{'managed_team_ea_id':10,'label':'2025/26'})
        transfers = [dict(player_ea_id=7,display_name='Known',from_team_ea_id=10,to_team_ea_id=20,
                          fee=0,source='manual'),
                     dict(player_ea_id=None,display_name='Unlinked',from_team_ea_id=None,to_team_ea_id=999,
                          fee=None,source='manual')]
        loans = [dict(player_ea_id=7,display_name='Known',parent_team_ea_id=10,loan_team_ea_id=20,source='snapshot'),
                 dict(player_ea_id=None,display_name='Unlinked',parent_team_ea_id=None,loan_team_ea_id=10,source='manual')]
        handler._season_transfer_events = lambda *a,**kw: copy.deepcopy(transfers)
        handler._season_loan_events = lambda *a,**kw: copy.deepcopy(loans)
        for method in (handler._transfers,handler._loans):
            with patch.object(self.media,'team_brief_many',side_effect=lambda ids:{i:self.media.team_brief(i) for i in ids}), \
                 patch.object(self.media,'player_media_many',side_effect=lambda ids:{i:self.media.player_media(i) for i in ids}):
                expected = method(113,1)
            self.counted.connections = 0
            actual = method(113,1)
            self.assertEqual(actual,expected)
            self.assertEqual(self.counted.connections,4)
        transfers *= 500
        self.counted.connections = 0
        self.assertEqual(len(handler._transfers(113,1)['all']),1000)
        self.assertEqual(self.counted.connections,4)


if __name__ == '__main__':
    unittest.main()
