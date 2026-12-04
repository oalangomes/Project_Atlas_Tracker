"""PERF-03: first-observation metadata and temporal loan consolidation."""
import json
import sqlite3
import unittest
from unittest.mock import Mock

from atlas.server_query_analysis import AnalysisQueryMixin


class SeasonLoanEventsTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript('''
            CREATE TABLE snapshots(id INTEGER PRIMARY KEY,career_id INTEGER,season_index INTEGER,
                import_sequence INTEGER,career_date TEXT);
            INSERT INTO snapshots VALUES(40,1,0,1,'2025-06-30'),(3,1,1,2,'2025-07-03'),
                (20,1,1,3,'2025-07-02'),(8,1,1,4,'2025-07-01'),
                (15,1,2,5,'2026-07-01'),(90,2,1,1,'2025-07-01');
            CREATE TABLE loan_states(snapshot_id INTEGER,player_ea_id INTEGER,parent_team_ea_id INTEGER,
                loan_team_ea_id INTEGER,loan_end_date TEXT,is_loan_to_buy INTEGER,
                PRIMARY KEY(snapshot_id,player_ea_id,parent_team_ea_id,loan_team_ea_id));
            CREATE TABLE player_states(snapshot_id INTEGER,ea_player_id INTEGER,display_name TEXT,
                overall INTEGER,primary_position TEXT,raw_json TEXT,PRIMARY KEY(snapshot_id,ea_player_id));
            CREATE TABLE team_states(snapshot_id INTEGER,ea_team_id INTEGER,team_name TEXT,
                PRIMARY KEY(snapshot_id,ea_team_id));
        ''')
        self.query = AnalysisQueryMixin()
        self.query._manual_transaction_events = Mock(return_value=[])

    def loans(self, **scope):
        return self.query._season_loan_events(self.conn,1,1,include_manual=False,**scope)

    def test_metadata_stays_at_first_observation_while_dates_follow_import_order(self):
        self.conn.executemany('INSERT INTO loan_states VALUES(?,?,?,?,?,?)',[
            (40,1,10,20,'2032-06-30',1),(3,1,10,20,'2031-06-30',0),
            (20,1,10,20,'2027-06-30',1),(8,1,10,20,'',1),
            (15,1,10,20,'2033-06-30',1),(90,1,10,20,'2034-06-30',1)])
        self.conn.executemany('INSERT INTO player_states VALUES(?,?,?,?,?,?)',[
            (3,1,'First name',60,'CM',json.dumps({'primary_position_id':14})),
            (20,1,'Renamed',70,'ST',json.dumps({'primary_position_id':25}))])
        self.conn.executemany('INSERT INTO team_states VALUES(?,?,?)',[
            (3,10,'First parent'),(3,20,'First loan'),(20,10,'Renamed parent'),(20,20,'Renamed loan')])
        early = self.loans(as_of_sequence=2)[0]
        final = self.loans(as_of_sequence=4)[0]
        self.assertIs(self.conn.row_factory, sqlite3.Row)
        self.assertEqual(self.conn.execute('SELECT career_date FROM snapshots WHERE id=3').fetchone()['career_date'],
                         '2025-07-03')
        self.assertEqual((early['date'],early['last_observed_date'],early['loan_end_date']),
                         ('2025-07-03','2025-07-03','2031-06-30'))
        self.assertEqual((final['date'],final['first_observed_date'],final['last_observed_date'],final['loan_end_date']),
                         ('2025-07-03','2025-07-03','2025-07-01','2027-06-30'))
        self.assertEqual((final['sourceSnapshotId'],final['display_name'],final['overall'],
                          final['primary_position'],final['primary_position_id'],final['is_loan_to_buy']),
                         (3,'First name',60,'CM',14,0))
        self.assertEqual((final['parent_team_name'],final['loan_team_name']),('First parent','First loan'))
        self.assertIsNone(final['fee'])
        self.assertEqual(self.loans(team_id=10,player_id=1,as_of_sequence=4),[final])
        self.assertEqual(self.loans(team_id=20,as_of_sequence=4),[final])
        self.assertEqual(self.loans(team_id=99,as_of_sequence=4),[])
        self.assertEqual(self.loans(player_id=2,as_of_sequence=4),[])
        self.assertEqual(self.loans(as_of_sequence=1),[])
        self.query._manual_transaction_events.assert_not_called()

    def test_absent_first_metadata_and_empty_end_dates_are_not_filled_from_later_states(self):
        self.conn.executemany('INSERT INTO loan_states VALUES(?,?,?,?,?,?)',[
            (3,1,10,20,None,None),(20,1,10,20,'',1),
            (3,2,10,20,'',0),(20,2,10,20,None,1),(20,1,10,30,None,0)])
        self.conn.executemany('INSERT INTO player_states VALUES(?,?,?,?,?,?)',[
            (20,1,'Later player',70,'ST','{}'),(20,2,'Later second',80,'GK','{}')])
        self.conn.executemany('INSERT INTO team_states VALUES(?,?,?)',[(20,10,'Later parent'),(20,20,'Later loan')])
        events = self.loans(as_of_sequence=3)
        self.assertEqual(len(events),3)
        first = next(event for event in events if event['eventKey']=='loan:1:1:10:20')
        second = next(event for event in events if event['player_ea_id']==2)
        self.assertEqual((first['display_name'],first['parent_team_name'],first['loan_team_name']),
                         ('Player 1','Team 10','Team 20'))
        self.assertEqual((first['overall'],first['primary_position'],first['primary_position_id'],
                          first['loan_end_date'],first['is_loan_to_buy']),(None,None,None,None,None))
        self.assertEqual(second['loan_end_date'],'')
        new_pair = next(event for event in events if event['loan_team_ea_id']==30)
        self.assertEqual((new_pair['display_name'],new_pair['parent_team_name']),('Later player','Later parent'))

    def test_large_group_set_and_manual_overlay_keep_filters_and_stable_order(self):
        self.conn.executemany('INSERT INTO loan_states VALUES(?,?,?,?,?,?)',[
            (snapshot,player,10,20,None,0) for snapshot in (3,20) for player in range(1,1101)])
        self.conn.executemany('INSERT INTO player_states VALUES(?,?,?,?,?,?)',[
            (3,player,f'Player {player:04}',60,'CM','{}') for player in range(1,1101)])
        events = self.loans(as_of_sequence=3)
        self.assertEqual(len(events),1100)
        self.assertEqual((events[0]['display_name'],events[-1]['display_name']),('Player 1100','Player 0001'))
        self.assertTrue(all(event['sourceSnapshotId']==3 and event['last_observed_date']=='2025-07-02' for event in events))
        manual = {'eventKey':'manual:loan:1','player_ea_id':5000,'display_name':'Manual',
                  'date':'2025-08-01','from_team_ea_id':10,'to_team_ea_id':30,
                  'from_team_name':'Parent','to_team_name':'Other','source':'manual'}
        self.query._manual_transaction_events.return_value = [manual]
        combined = self.query._season_loan_events(self.conn,1,1,team_id=30,player_id=5000,as_of_sequence=3)
        self.assertEqual(len(combined),1)
        self.assertEqual((combined[0]['eventKey'],combined[0]['parent_team_name'],combined[0]['loan_team_ea_id']),
                         ('manual:loan:1','Parent',30))
        self.query._manual_transaction_events.assert_called_once_with(self.conn,1,1,'loan')


if __name__ == '__main__':
    unittest.main()
