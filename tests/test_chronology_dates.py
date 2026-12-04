import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from atlas.db import Database
from atlas.server_http import ApiHandler


class ChronologyDateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.database = Database(Path(self.temporary.name) / "chronology.sqlite3")
        with self.database.transaction() as conn:
            conn.executemany("""INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                VALUES(?,?,?,'Career','x','x')""", [(1,'c1','f1'),(2,'c2','f2')])
            for sid,career,sequence,day in ((30,1,1,'2025-03-31'),(4,1,2,'2025-04-30'),(20,2,1,'2025-03-31')):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,exported_at_utc,content_hash,
                    import_status,source_path,imported_at,import_sequence)
                    VALUES(?,?,?,'1',0,?,?,10,'x',?,'valid','x','x',?)""",
                    (sid,career,f's{sid}',day,int(day.replace('-','')),f'h{sid}',sequence))
        self.handler = object.__new__(ApiHandler)
        self.handler.server = SimpleNamespace(state=SimpleNamespace(database=self.database))

    def loan(self, player, day, snapshot=30):
        with self.database.transaction() as conn:
            conn.execute("""INSERT INTO loan_states(snapshot_id,player_ea_id,parent_team_ea_id,
                loan_team_ea_id,loan_end_date,raw_json) VALUES(?,?,20,10,?,'{}')""", (snapshot,player,day))

    def youth(self, player, months):
        with self.database.transaction() as conn:
            conn.execute("""INSERT INTO youth_player_states(snapshot_id,player_ea_id,display_name,raw_json)
                VALUES(30,?,'Prospect',?)""", (player,json.dumps({'months_in_squad':months})))

    def events(self):
        return self.handler._chronology(1,30)

    def test_missing_fixture_loan_and_rating_dates_never_become_the_snapshot_day(self):
        self.loan(101,None)
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(5,1,'match',10,20)")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                home_score,away_score,managed_team_involved,raw_json) VALUES(30,5,'match',NULL,1,2,0,1,'{}')""")
            conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,player_ea_id,
                date,rating,raw_json) VALUES(30,'rating',101,NULL,9,'{}')""")
        payload = self.events()
        unknown = [event for event in payload['events'] if event['type'] != 'snapshot']
        self.assertEqual({event['source'] for event in unknown},
                         {'loans.csv','fixtures.csv','derived from fixtures','match_ratings.csv'})
        self.assertTrue(all(event['date'] is None and event['precision'] == 'unknown' for event in unknown))
        self.assertEqual(payload['summary']['unknown'],4)
        self.assertEqual(payload['summary']['exact'],0)
        self.assertEqual(payload['summary']['snapshot_based'],1)
        self.assertEqual(payload['events'][0]['date'],'2025-03-31')
        self.assertTrue(all(event['date'] is None for event in payload['events'][1:]))
        self.assertEqual(next(event for event in unknown if event['type']=='match')['fixture_id'],5)
        with self.database.connect() as conn:
            self.assertIsNone(conn.execute('SELECT date FROM fixture_observations').fetchone()[0])
            self.assertIsNone(conn.execute('SELECT date FROM player_match_performances').fetchone()[0])

    def test_invalid_calendar_days_and_instants_are_unknown_without_losing_events(self):
        values = ['', '2025-02-29', '2025-13-01', '2025-W13-1', '2025-03-31T00:00:00Z']
        for player,day in enumerate(values,100): self.loan(player,day)
        payload = self.events()
        loans = [event for event in payload['events'] if event['type']=='loan']
        self.assertEqual(len(loans),len(values))
        self.assertTrue(all(event['date'] is None and event['precision']=='unknown' for event in loans))
        self.assertEqual(payload['summary']['unknown'],len(values))

    def test_recorded_past_and_future_dates_keep_precision_and_order(self):
        for player,day in ((101,'2024-02-29'),(102,'2026-06-30')): self.loan(player,day)
        loans = [event for event in self.events()['events'] if event['type']=='loan']
        self.assertEqual([(event['date'],event['precision']) for event in loans],
                         [('2026-06-30','exact'),('2024-02-29','exact')])
        self.assertEqual(self.events()['summary']['unknown'],0)

    def test_youth_zero_months_is_recorded_while_missing_invalid_and_out_of_range_stay_unknown(self):
        invalid = [None,'',-1,1.5,True,'bad','NaN',999999999]
        for player,value in enumerate([0,'0',1,*invalid],100): self.youth(player,value)
        payload = self.events()
        youth = {event['player_id']:event for event in payload['events'] if event['type']=='youth'}
        self.assertEqual((youth[100]['date'],youth[100]['precision']),('2025-03-31','estimated'))
        self.assertEqual((youth[101]['date'],youth[101]['precision']),('2025-03-31','estimated'))
        self.assertEqual((youth[102]['date'],youth[102]['precision']),('2025-02-28','estimated'))
        for player in range(103,103+len(invalid)):
            self.assertIsNone(youth[player]['date'])
            self.assertEqual(youth[player]['precision'],'unknown')
        self.assertEqual(youth[100]['data']['months_in_squad'],0)
        self.assertIsNone(youth[103]['data']['months_in_squad'])
        self.assertEqual(payload['summary']['estimated'],3)
        self.assertEqual(payload['summary']['unknown'],len(invalid))

    def test_contract_dates_are_validated_without_inventing_missing_signings(self):
        with self.database.transaction() as conn:
            for player,day in ((101,'20240229'),(102,'2025-02-29'),(103,None)):
                conn.execute("""INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,raw_json)
                    VALUES(30,?,10,?)""",(player,json.dumps({'contract_date':day})))
        contracts = {event['player_id']:event for event in self.events()['events'] if event['type']=='contract'}
        self.assertEqual(set(contracts),{101,102})
        self.assertEqual((contracts[101]['date'],contracts[101]['precision']),('2024-02-29','exact'))
        self.assertIsNone(contracts[102]['date'])
        self.assertEqual(contracts[102]['precision'],'unknown')

    def test_newer_snapshots_and_other_careers_cannot_fill_missing_event_dates(self):
        self.loan(101,None)
        self.loan(101,'2026-06-30',snapshot=4)
        self.loan(101,'2027-06-30',snapshot=20)
        current = next(event for event in self.events()['events'] if event['type']=='loan')
        self.assertIsNone(current['date'])
        self.assertEqual(current['precision'],'unknown')
        latest = self.handler._chronology(1)
        self.assertEqual(latest['snapshot']['id'],4)
        self.assertEqual(next(event for event in latest['events'] if event['type']=='loan')['date'],'2026-06-30')
        with self.assertRaisesRegex(ValueError,'No snapshot'):
            self.handler._chronology(1,20)

    def test_localizable_events_keep_captured_values_and_unknown_award_codes(self):
        self.loan(101,'2026-06-30')
        with self.database.transaction() as conn:
            conn.execute("""INSERT INTO youth_player_states(snapshot_id,player_ea_id,display_name,overall,potential,
                primary_position,raw_json) VALUES(30,102,'<Captured name>',0,NULL,'CB','{"months_in_squad":0}')""")
            conn.execute("""INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,wage,duration_months,raw_json)
                VALUES(30,101,10,0,0,'{"contract_date":"20250301","player_role":3}')""")
            conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                VALUES(5,1,'match',10,20)""")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                home_score,away_score,managed_team_involved,competition_name,away_team_name,raw_json)
                VALUES(30,5,'match','2025-03-01',1,2,0,1,'<League>','<Opponent>','{}')""")
            conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,player_ea_id,
                display_name,date,rating,raw_json) VALUES(30,'rating',101,'<Captured name>','2025-03-01',9.5,'{}')""")
            conn.execute("""INSERT INTO generic_snapshot_rows(snapshot_id,file_name,row_key,raw_json)
                VALUES(30,'player_awards.csv',1,?)""",
                (json.dumps({'player_id':101,'display_name':'<Captured name>','award_type_id':0,'count':2}),))
        payload = self.events()
        presentations = {event['presentation']['key']:event['presentation']['values'] for event in payload['events']}
        self.assertEqual(set(presentations),{'snapshot','match','contract','loan_end','youth','award','biggest_win','best_rating'})
        self.assertEqual(presentations['match'],{'opponent':'<Opponent>','competition':'<League>','goalsFor':2,'goalsAgainst':0})
        self.assertEqual(presentations['contract'],{'player':101,'role':3,'months':0,'wage':0})
        self.assertEqual(presentations['youth']['player'],'<Captured name>')
        self.assertEqual((presentations['youth']['overall'],presentations['youth']['potential']),(0,None))
        self.assertEqual((presentations['award']['awardType'],presentations['award']['count']),(0,2))
        self.assertEqual(presentations['best_rating'],{'player':'<Captured name>','rating':9.5})
        self.assertTrue(presentations['loan_end']['incoming'])
        self.assertIsNone(presentations['loan_end']['club'])
        self.assertEqual(presentations['snapshot'],{'snapshot':'s30','season':1})
        self.assertTrue(all(isinstance(event['title'],str) and isinstance(event['description'],str) for event in payload['events']))
