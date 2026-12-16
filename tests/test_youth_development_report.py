import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import json

from atlas.commission import _briefing_facts, _deterministic_report_summary
from atlas.db import Database
from atlas.manual_data import ManualDataService
from atlas.server_queries import QueryApiMixin


class YouthDevelopmentReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.tmp.name) / "atlas.sqlite3")
        with self.database.transaction() as conn:
            conn.execute("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                            VALUES(1,'career','fingerprint','Career','now','now')""")
            conn.executemany(
                """INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,import_sequence,
                                           career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                                           content_hash,import_status,source_path,imported_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [(1, 1, 'one', '1', 0, 1, '2025-08-01', 20250801, 10, 'Home', 'now', 'one', 'valid', 'test', 'now'),
                 (2, 1, 'two', '1', 0, 2, '2025-09-01', 20250901, 10, 'Home', 'now', 'two', 'valid', 'test', 'now')],
            )
            conn.executemany(
                """INSERT INTO youth_player_states(snapshot_id,player_ea_id,display_name,overall,potential,primary_position,raw_json)
                   VALUES(?,?,?,?,?,?,?)""",
                [(1, 101, 'Prospect', 60, 84, 'CM', '{}'), (2, 101, 'Prospect', 63, 84, 'CM', '{}')],
            )

    def tearDown(self):
        self.tmp.cleanup()

    def test_uses_registered_path_and_exposes_academy_data_boundary(self):
        with self.database.connect() as conn:
            context, fact_ids, scope = _briefing_facts(conn, 1, 2, 'youth_development', None, 101)

        facts = {item['id']: item['value'] for item in context['facts']}
        self.assertEqual(scope, 'youth_development:101')
        self.assertEqual(facts['youth_profile']['registered_position'], 'CM')
        self.assertEqual([row['overall'] for row in facts['youth_trajectory']], [60, 63])
        self.assertEqual(facts['academy_data_limitations']['youth_5v5_match_statistics'], 'unavailable')
        self.assertEqual(facts['academy_data_limitations']['automatic_position_change'], 'not supported')
        self.assertIn('professional_evidence', fact_ids)
        summary = _deterministic_report_summary(context)
        self.assertIn('não há estatísticas ou minutos de partidas da base', summary['text'])
        self.assertIn('academy_data_limitations', summary['fact_refs'])

    def test_rejects_a_player_missing_from_the_selected_youth_snapshot(self):
        with self.database.connect() as conn:
            with self.assertRaisesRegex(ValueError, 'not in the youth export'):
                _briefing_facts(conn, 1, 2, 'youth_development', None, 999)

    def api(self):
        api = object.__new__(QueryApiMixin)
        api.state = SimpleNamespace(database=self.database, manual=ManualDataService(self.database),
            financial=SimpleNamespace(calculate_player=lambda *a,**kw:
                {'market_value':{'value':1},'weekly_wage':{'value':1}}))
        api._enrich_players = lambda players: players
        return api

    def seed_roster(self):
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO entities VALUES(1,1,'player','101',1,2)")
            conn.execute("INSERT INTO entities VALUES(2,1,'team','10',1,2)")
            conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                overall,potential,primary_position,team_ea_id,raw_json)
                VALUES(2,1,101,'Prospect',63,84,'CM',10,'{}')""")
            conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,
                player_ea_id,team_ea_id,raw_json) VALUES(2,1,2,101,10,'{}')""")

    def test_academy_roster_registration_does_not_become_professional_presence(self):
        self.seed_roster()
        player = self.api()._youth(2)['players'][0]
        self.assertTrue(player['roster_observed'])
        self.assertFalse(player['professional_roster_observed'])
        self.assertIsNone(player['firstProfessionalAppearance'])
        self.assertEqual([point['overall'] for point in player['academyCheckpoints']],[63,60])
        with self.database.connect() as conn:
            context,_,_ = _briefing_facts(conn,1,2,'youth_development',None,101)
        facts = {item['id']:item['value'] for item in context['facts']}
        professional = facts['professional_evidence']
        self.assertFalse(professional['on_managed_club_roster'])
        self.assertIsNone(professional['professional_overall'])
        self.assertIsNone(professional['first_captured_professional_appearance'])

    def seed_match(self, conn, fixture, day, *, minutes=31, joined='joined_by_date',
                   managed_id=10, completed=1, involved=1, name='Prospect', performance_date=None,
                   snapshot=2, position_source='career_playermatchratinghistory_position'):
        key = f'fixture-{fixture}'
        conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                     "VALUES(?,1,?,10,20)",(fixture,key))
        conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
            home_team_name,away_team_name,is_completed,managed_team_involved,raw_json)
            VALUES(?,?,?,?, 'Home','Away',?,?,'{}')""",(snapshot,fixture,key,day,completed,involved))
        conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,join_status,
            player_ea_id,display_name,date,minutes_played,actual_position,actual_position_source,raw_json)
            VALUES(?,?,?, ?,101,?,?,?,'CM',?,?)""",
            (snapshot,key,key,joined,name,day if performance_date is None else performance_date,
             minutes,position_source,json.dumps({'managed_team_id':managed_id})))

    def test_first_captured_appearance_and_positions_share_positive_linked_identity_evidence(self):
        self.seed_roster()
        with self.database.transaction() as conn:
            invalid = [
                {'minutes':0},{'minutes':-1},{'joined':'unmatched'},
                {'managed_id':20},{'managed_id':30},{'completed':0},{'involved':0},
                {'name':'Another player'},{'performance_date':'2025-08-31'},
            ]
            for fixture,kwargs in enumerate(invalid,1):
                self.seed_match(conn,fixture,f'2025-08-{fixture:02}',**kwargs)
            self.seed_match(conn,20,'2025-08-20',minutes=17)
            self.seed_match(conn,21,'2025-08-21',minutes=31)
            self.seed_match(conn,22,'2025-10-01',minutes=90)  # Future to the cut.
            self.seed_match(conn,23,'2025-08-22',position_source='registered_position')
        player = self.api()._youth(2)['players'][0]
        appearance = player['firstProfessionalAppearance']
        self.assertEqual((appearance['fixture_id'],appearance['minutes_played'],appearance['snapshot_id']),
                         (20,17,2))
        self.assertEqual(appearance['source'],'managed_team_match_players')
        self.assertFalse(player['professional_roster_observed'])
        with self.database.connect() as conn:
            context,_,_ = _briefing_facts(conn,1,2,'youth_development',None,101)
        evidence = next(item['value'] for item in context['facts'] if item['id']=='professional_evidence')
        self.assertEqual(evidence['first_captured_professional_appearance'],appearance)
        self.assertEqual([row['date'] for row in evidence['trusted_observed_positions']],
                         ['2025-08-21','2025-08-20'])
        with self.database.connect() as conn:
            from atlas.player_identity import player_identities
            from atlas.youth_trajectory import professional_appearances
            snapshot = conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone()
            youth = conn.execute('SELECT * FROM youth_player_states WHERE snapshot_id=2').fetchone()
            rows = professional_appearances(conn,snapshot,{101:youth},player_identities(conn,snapshot,[101]))[101]
        self.assertIsNone(rows[-1]['actual_position'])
        self.assertIsNone(rows[-1]['actual_position_source'])

    def test_reused_id_does_not_carry_earlier_match_dates_into_new_identity(self):
        with self.database.transaction() as conn:
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,
                exported_at_utc,content_hash,import_status,source_path,imported_at)
                VALUES(3,1,'three','1',0,3,'2025-10-01',20251001,10,'Home','now','three','valid','test','now')""")
            conn.execute("INSERT INTO youth_player_states VALUES(3,101,'Replacement',60,85,'CM','{}')")
            self.seed_match(conn,1,'2025-08-20',name='Replacement',snapshot=3)
            self.seed_match(conn,2,'2025-10-01',name='Replacement',snapshot=3,minutes=12)
        player = self.api()._youth(3)['players'][0]
        self.assertTrue(player['identity']['reusedEaId'])
        self.assertEqual([point['overall'] for point in player['academyCheckpoints']],[60])
        self.assertEqual((player['firstProfessionalAppearance']['fixture_id'],
                          player['firstProfessionalAppearance']['minutes_played']),(2,12))


if __name__ == '__main__':
    unittest.main()
