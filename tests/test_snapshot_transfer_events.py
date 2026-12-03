import sqlite3
import unittest
from contextlib import closing
import json

from atlas.server_query_analysis import AnalysisQueryMixin


class SnapshotTransferEventsTests(unittest.TestCase):
    def database(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE snapshots(id INTEGER PRIMARY KEY, career_id INTEGER, season_index INTEGER,
                                   import_sequence INTEGER, career_date TEXT);
            CREATE TABLE player_states(snapshot_id INTEGER, ea_player_id INTEGER, display_name TEXT,
                                       team_ea_id INTEGER, team_name TEXT, overall INTEGER,
                                       primary_position TEXT, raw_json TEXT,
                                       PRIMARY KEY(snapshot_id,ea_player_id));
            CREATE TABLE loan_states(snapshot_id INTEGER, player_ea_id INTEGER,
                                     parent_team_ea_id INTEGER, loan_team_ea_id INTEGER,
                                     PRIMARY KEY(snapshot_id,player_ea_id,parent_team_ea_id,loan_team_ea_id));
        """)
        return conn

    def test_global_candidates_match_indexed_player_history_with_many_moves_and_missing_observations(self):
        with closing(self.database()) as conn:
            snapshots = [(40,1,0,1,'2025-06-30'), (3,1,1,2,'2025-07-01'),
                         (20,1,1,3,'2025-07-02'), (8,1,1,4,'2025-07-03'),
                         (15,1,2,5,'2026-07-01'), (90,2,1,1,'2025-07-01')]
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)',snapshots)
            rows = []
            for snapshot,_,_,sequence,_ in snapshots:
                for player in range(1,1404):
                    if (player==11 and snapshot==3) or (player==12 and snapshot==20):
                        continue
                    team = 10 if sequence==1 else 20 if sequence==2 else 30 if player%2==0 else 20
                    if sequence>=4:
                        team = 40
                    if player==1401:
                        team = None
                    if player==1402:
                        team = 0 if sequence in (1,3) else 20
                    if player==1403 and sequence==1:
                        continue
                    name = f'Player {player}' if player!=9 or sequence==1 else 'Replacement'
                    rows.append((snapshot,player,name,team,f'Team {team}',60,'CM','{}'))
            conn.executemany('INSERT INTO player_states VALUES(?,?,?,?,?,?,?,?)',rows)
            conn.executemany('INSERT INTO loan_states VALUES(?,?,?,?)',[(40,7,10,20),(3,8,20,10)])
            query = AnalysisQueryMixin()
            for cutoff in (2,3,4):
                with self.subTest(cutoff=cutoff):
                    actual = query._snapshot_transfer_events(conn,1,1,as_of_sequence=cutoff)
                    indexed = [event for player in range(1,1404) for event in
                               query._snapshot_transfer_events(conn,1,1,player_id=player,as_of_sequence=cutoff)]
                    sequence = {row[0]:row[3] for row in snapshots}
                    indexed.sort(key=lambda event:(sequence[event['toSnapshotId']],event['player_ea_id']))
                    self.assertEqual(actual,indexed)
                    self.assertFalse(any(event['player_ea_id'] in (7,8,9,11,1401)
                                         for event in actual if event['toSnapshotId']==3))
                    self.assertTrue(any(event['from_team_ea_id']==0 for event in actual))
                    self.assertTrue(all(event['toSnapshotId'] not in (15,90) for event in actual))

    def test_global_scan_refreshes_assignments_and_retains_identity_loan_and_gap_guards(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)',[
                (1,1,0,1,'2025-06-30'),(2,1,1,2,'2025-07-01'),
                (3,1,1,3,'2025-07-02'),(4,1,1,4,'2025-07-03')])
            rows = [(snapshot,player,f'Player {player}',10 if snapshot==1 else 20,
                     None,60,'CM',json.dumps({'birthdate_raw':19800101+player}))
                    for snapshot in (1,2,3,4) for player in (1,2,3,4)]
            conn.executemany('INSERT INTO player_states VALUES(?,?,?,?,?,?,?,?)',rows)
            conn.execute("UPDATE player_states SET raw_json=? WHERE snapshot_id>=2 AND ea_player_id=2",
                         (json.dumps({'birthdate_raw':20000101}),))
            conn.execute('INSERT INTO loan_states VALUES(1,3,10,20)')
            conn.execute('DELETE FROM player_states WHERE snapshot_id=2 AND ea_player_id=4')
            query = AnalysisQueryMixin()
            first = query._snapshot_transfer_events(conn,1,1,as_of_sequence=3)
            self.assertEqual([(event['player_ea_id'],event['fromSnapshotId'],event['toSnapshotId'])
                              for event in first],[(1,1,2)])
            conn.execute('UPDATE player_states SET team_ea_id=30 WHERE snapshot_id=3 AND ea_player_id=1')
            second = query._snapshot_transfer_events(conn,1,1,as_of_sequence=3)
            self.assertEqual([(event['player_ea_id'],event['fromSnapshotId'],event['toSnapshotId'])
                              for event in second],[(1,1,2),(1,2,3)])
            self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=2),first)

    def test_reports_only_club_changes_without_a_matching_loan(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                CREATE TABLE snapshots(id INTEGER, career_id INTEGER, season_index INTEGER,
                                       import_sequence INTEGER, career_date TEXT);
                CREATE TABLE player_states(snapshot_id INTEGER, ea_player_id INTEGER, display_name TEXT,
                                           team_ea_id INTEGER, team_name TEXT, overall INTEGER,
                                           primary_position TEXT, raw_json TEXT,
                                           PRIMARY KEY(snapshot_id, ea_player_id));
                CREATE TABLE loan_states(snapshot_id INTEGER, player_ea_id INTEGER,
                                         parent_team_ea_id INTEGER, loan_team_ea_id INTEGER,
                                         PRIMARY KEY(snapshot_id, player_ea_id, parent_team_ea_id, loan_team_ea_id));
                INSERT INTO snapshots VALUES
                    (1, 1, 0, 1, '2025-05-31'), (2, 1, 1, 2, '2025-07-01'),
                    (3, 2, 0, 1, '2025-06-01'), (4, 1, 1, 3, '2025-07-31');
                INSERT INTO player_states VALUES
                    (1, 11, 'Transfer', 100, 'Origin', 60, 'CM', '{}'),
                    (2, 11, '', 200, NULL, 62, 'CAM', '{"primary_position_id":18}'),
                    (1, 12, 'Unchanged', 100, NULL, 60, 'CM', '{}'),
                    (2, 12, 'Unchanged', 100, NULL, 60, 'CM', '{}'),
                    (1, 13, 'Unknown club', NULL, NULL, 60, 'CM', '{}'),
                    (2, 13, 'Unknown club', 200, NULL, 60, 'CM', '{}'),
                    (2, 14, 'Other career', 200, NULL, 60, 'CM', '{}'),
                    (3, 14, 'Other career', 100, NULL, 60, 'CM', '{}'),
                    (1, 15, 'Earlier loan', 100, NULL, 60, 'CM', '{}'),
                    (2, 15, 'Earlier loan', 200, NULL, 60, 'CM', '{}'),
                    (1, 16, 'New loan', 100, NULL, 60, 'CM', '{}'),
                    (2, 16, 'New loan', 200, NULL, 60, 'CM', '{}'),
                    (4, 12, 'Unchanged', 300, NULL, 60, 'CM', '{}');
                INSERT INTO loan_states VALUES (1, 15, 100, 200), (2, 16, 100, 200),
                                               (2, 14, 200, 100), (3, 11, 100, 200);
            """)
            query = AnalysisQueryMixin()
            events = query._snapshot_transfer_events(conn, 1, 1)
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, team_id=100), events)
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, team_id=200), events[:1])
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, team_id=300), events[1:])
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, team_id=900), [])
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, player_id=11), events[:1])
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, player_id=12), events[1:])
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1, player_id=15), [])

        self.assertEqual([event["player_ea_id"] for event in events], [11, 12])
        self.assertEqual(events[0], {
            "eventKey": "derived:1:2:11:100:200", "date": "2025-07-01", "season_index": 1,
            "fromSnapshotId": 1, "toSnapshotId": 2, "player_ea_id": 11,
            "display_name": "Transfer", "overall": 62, "primary_position": "CAM",
            "primary_position_id": 18, "from_team_ea_id": 100, "from_team_name": "Origin",
            "to_team_ea_id": 200, "to_team_name": "Team 200", "fee": None, "currency": "EUR",
            "source": "snapshot_difference", "source_label": "Derived", "event_status": "Completed",
        })
