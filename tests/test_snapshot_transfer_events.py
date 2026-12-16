import sqlite3
import unittest
from contextlib import closing
import json
from pathlib import Path
import tempfile

from atlas.db import Database
from atlas.derived_inputs import derived_input_fingerprints
from atlas.server_query_analysis import AnalysisQueryMixin


class SnapshotTransferEventsTests(unittest.TestCase):
    def test_global_transfers_use_physical_hybrid_assignments_under_the_logical_view(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)',
                             [(1, 1, 1, 1, '2025-07-01'), (2, 1, 1, 2, '2025-07-02')])
            conn.executemany("INSERT INTO player_states VALUES(?,11,'Player',?,NULL,60,'CM','{}')",
                             [(1, 10), (2, 20)])
            query = AnalysisQueryMixin()
            expected = query._snapshot_transfer_events(conn, 1, 1)
            self.assertEqual(len(expected), 1)
            conn.executescript("""
                ALTER TABLE main.player_states RENAME TO observations;
                CREATE INDEX player_assignment ON observations(snapshot_id,ea_player_id,team_ea_id);
                CREATE TABLE hybrid_writes(id INTEGER PRIMARY KEY,epoch INTEGER);
                CREATE TEMP VIEW player_states AS SELECT * FROM main.observations;
            """)
            self.assertEqual(query._snapshot_transfer_events(conn, 1, 1), expected)

    def test_covering_assignments_pair_by_rowid_with_full_schema_and_refresh_after_import(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Database(Path(folder) / 'assignments.sqlite3')
            with database.transaction() as conn:
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(1,'c1','f1','Career','x','x')")
                for snapshot,sequence in ((40,1),(3,2),(20,3)):
                    conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                        career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                        content_hash,import_status,source_path,imported_at,import_sequence)
                        VALUES(?,1,?,'1',1,'2025-07-01',20250701,10,'Club','x',?,'valid','x','x',?)""",
                        (snapshot,f's{snapshot}',f'h{snapshot}',sequence))
                for player in (1,2,3,4):
                    conn.execute("INSERT INTO entities VALUES(?,1,'player',?,40,20)",(player,str(player)))
                # Player order, team order and physical rowids deliberately differ.
                rows = [(901,40,3,30),(31,40,1,10),(508,40,4,None),(42,40,2,0),
                        (16,3,4,10),(700,3,2,30),(200,3,1,20),(800,3,3,0),
                        (6,20,1,30),(9,20,2,30),(2,20,3,None)]
                for row_id,snapshot,player,team in rows:
                    conn.execute("""INSERT INTO player_states(rowid,snapshot_id,entity_id,ea_player_id,display_name,
                        team_ea_id,team_name,overall,primary_position,raw_json) VALUES(?,?,?,?,?,?,?,60,'CM','{}')""",
                        (row_id,snapshot,player,player,f'Player {player}',team,f'Team {team}'))
            with database.connect() as conn:
                statements = []
                conn.set_trace_callback(statements.append)
                query = AnalysisQueryMixin()
                row_factory = conn.row_factory
                actual = query._snapshot_transfer_events(conn,1,1,as_of_sequence=3)
                self.assertIs(conn.row_factory,row_factory)
                self.assertEqual(conn.execute('SELECT id FROM snapshots WHERE id=40').fetchone()['id'],40)
                self.assertEqual([(event['fromSnapshotId'],event['toSnapshotId'],event['player_ea_id'],
                                   event['from_team_ea_id'],event['to_team_ea_id']) for event in actual],
                                 [(40,3,1,10,20),(40,3,2,0,30),(40,3,3,30,0),(3,20,1,20,30)])
                native_reads = [sql for sql in statements if 'SELECT json_group_array(ea_player_id),json_group_array(team_ea_id)' in sql]
                self.assertEqual(len(native_reads),3)
                self.assertTrue(all('COVERING INDEX idx_player_states_assignment' in str([
                    tuple(row) for row in conn.execute('EXPLAIN QUERY PLAN '+sql)]) for sql in native_reads))
                self.assertFalse(any('json_group_array(rowid)' in sql for sql in statements))
                # Read-only legacy callers need no migration or index hint.
                conn.execute('DROP INDEX idx_player_states_assignment')
                statements.clear()
                self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=3),actual)
                covering_reads = [sql for sql in statements if 'json_group_array(rowid)' in sql]
                self.assertEqual(len(covering_reads),6)
                self.assertTrue(all('COVERING INDEX' in ' '.join(str(tuple(row)) for row in
                    conn.execute('EXPLAIN QUERY PLAN '+sql)) for sql in covering_reads))
                self.assertTrue(all('TEMP B-TREE' not in ' '.join(str(tuple(row)) for row in
                    conn.execute('EXPLAIN QUERY PLAN '+sql)) for sql in covering_reads))
                indexed = [event for player in (1,2,3,4) for event in query._snapshot_transfer_events(
                    conn,1,1,player_id=player,as_of_sequence=3)]
                sequence = {40:1,3:2,20:3}
                indexed.sort(key=lambda event:(sequence[event['toSnapshotId']],event['player_ea_id']))
                self.assertEqual(actual,indexed)
                conn.execute('CREATE INDEX idx_player_states_assignment ON player_states(snapshot_id,ea_player_id,team_ea_id)')
                # A fresh import must not retain physical IDs or old assignments.
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                    content_hash,import_status,source_path,imported_at,import_sequence)
                    VALUES(8,1,'s8','1',1,'2025-07-01',20250701,10,'Club','x','h8','valid','x','x',4)""")
                conn.execute("""INSERT INTO player_states(rowid,snapshot_id,entity_id,ea_player_id,display_name,
                    team_ea_id,team_name,overall,primary_position,raw_json)
                    VALUES(1000,8,1,1,'Player 1',40,'Team 40',60,'CM','{}')""")
                refreshed = query._snapshot_transfer_events(conn,1,1,as_of_sequence=4)
                self.assertEqual(refreshed[-1]['to_team_ea_id'],40)
                self.assertEqual((refreshed[-1]['fromSnapshotId'],refreshed[-1]['toSnapshotId']),(20,8))
                self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=3),actual)
                self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=2),actual[:3])

    def test_assignment_index_initialization_preserves_facts_and_derived_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / 'migration.sqlite3')
            with db.transaction() as conn:
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'c','f','Career','x','x')")
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,exported_at_utc,content_hash,import_status,
                    source_path,imported_at,import_sequence) VALUES(1,1,'s','1',1,'2025-07-01',20250701,10,'x','h','valid','x','x',1)""")
                conn.execute("INSERT INTO entities VALUES(1,1,'player','11',1,1)")
                conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,raw_json)
                    VALUES(1,1,11,'Player',0,'{}')""")
                conn.execute('DROP INDEX idx_player_states_assignment')
                conn.execute('CREATE TABLE preservation_canary(value TEXT)')
                conn.execute("INSERT INTO preservation_canary VALUES('other work')")
            with db.connect() as conn:
                before = [tuple(row) for row in conn.execute('SELECT rowid,* FROM player_states')]
                inputs = derived_input_fingerprints(conn,1,settings={'hideWomensFootball':False})
            Database(db.path)
            Database(db.path)
            with db.connect() as conn:
                self.assertEqual([tuple(row) for row in conn.execute('SELECT rowid,* FROM player_states')],before)
                self.assertEqual(derived_input_fingerprints(conn,1,settings={'hideWomensFootball':False}),inputs)
                self.assertEqual(conn.execute('SELECT value FROM preservation_canary').fetchone()[0],'other work')
                indexes = [row for row in conn.execute('PRAGMA index_list(player_states)') if row['name']=='idx_player_states_assignment']
                self.assertEqual(len(indexes),1)
                self.assertEqual(indexes[0]['partial'],0)
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')

    def test_wrong_or_partial_assignment_index_keeps_legacy_covering_reads(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)',[(1,1,1,1,'2025-07-01'),(2,1,1,2,'2025-07-02')])
            conn.executemany("INSERT INTO player_states VALUES(?,11,'Player',?,NULL,60,'CM','{}')",[(1,10),(2,20)])
            query = AnalysisQueryMixin()
            expected = query._snapshot_transfer_events(conn,1,1)
            for definition in ('(snapshot_id,team_ea_id)', '(snapshot_id,ea_player_id,team_ea_id) WHERE team_ea_id<0'):
                conn.execute('CREATE INDEX idx_player_states_assignment ON player_states'+definition)
                statements = [];conn.set_trace_callback(statements.append)
                self.assertEqual(query._snapshot_transfer_events(conn,1,1),expected)
                self.assertEqual(len([sql for sql in statements if 'json_group_array(rowid)' in sql]),4)
                self.assertFalse(any('SELECT ea_player_id,team_ea_id FROM player_states' in sql for sql in statements))
                conn.set_trace_callback(None);conn.execute('DROP INDEX idx_player_states_assignment')

    def database(self, factory=sqlite3.Connection):
        conn = sqlite3.connect(":memory:", factory=factory)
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

    def test_grouped_rowids_preserve_large_integer_ids_and_native_club_values(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)', [
                (1,1,1,1,'2025-07-01'), (2,1,1,2,'2025-07-02')])
            players = [2 ** 53 + 1, 2 ** 63 - 2, 11, 12]
            for sid in (1, 2):
                for index, pid in enumerate(players):
                    team = ([2 ** 63 - 1, 0, None, 10] if sid == 1 else [0, 2 ** 63 - 1, 10, None])[index]
                    row_id = -100 + index if sid == 1 else 2 ** 63 - 100 + index
                    conn.execute('INSERT INTO player_states(rowid,snapshot_id,ea_player_id,display_name,team_ea_id,'
                                 "team_name,overall,primary_position,raw_json) VALUES(?,?,?,?,?,NULL,60,'CM','{}')",
                                 (row_id,sid,pid,f'Player {pid}',team))
            before = list(conn.iterdump())
            query = AnalysisQueryMixin()
            events = query._snapshot_transfer_events(conn, 1, 1)
            self.assertEqual([event['player_ea_id'] for event in events], players[:2])
            self.assertEqual([(event['from_team_ea_id'],event['to_team_ea_id']) for event in events],
                             [(2 ** 63 - 1,0),(0,2 ** 63 - 1)])
            self.assertEqual(events, [event for pid in players[:2] for event in
                                      query._snapshot_transfer_events(conn,1,1,player_id=pid)])
            self.assertEqual(list(conn.iterdump()), before)
            conn.execute('CREATE INDEX idx_player_states_assignment ON player_states(snapshot_id,ea_player_id,team_ea_id)')
            self.assertEqual(query._snapshot_transfer_events(conn,1,1),events)

    def test_empty_observations_do_not_bridge_a_snapshot_gap(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)', [
                (sid,1,1,sid,f'2025-07-0{sid}') for sid in range(1,5)])
            conn.executemany("INSERT INTO player_states VALUES(?,7,'Player',?,NULL,60,'CM','{}')",
                             [(1,10),(3,20),(4,30)])
            query = AnalysisQueryMixin()
            self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=3), [])
            events = query._snapshot_transfer_events(conn,1,1,as_of_sequence=4)
            self.assertEqual([(event['fromSnapshotId'],event['toSnapshotId']) for event in events], [(3,4)])
            conn.execute('CREATE INDEX idx_player_states_assignment ON player_states(snapshot_id,ea_player_id,team_ea_id)')
            self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=3), [])
            self.assertEqual(query._snapshot_transfer_events(conn,1,1,as_of_sequence=4), events)

    def test_indexed_reader_retains_native_fallback_for_legacy_blob_club_values(self):
        with closing(self.database()) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)', [
                (1,1,1,1,'2025-07-01'), (2,1,1,2,'2025-07-02')])
            conn.executemany("INSERT INTO player_states VALUES(?,7,'Player',?,NULL,60,'CM','{}')",
                             [(1,b'legacy-club'), (2,20)])
            conn.execute('CREATE INDEX idx_player_states_assignment ON player_states(snapshot_id,ea_player_id,team_ea_id)')
            query = AnalysisQueryMixin()
            before = list(conn.iterdump())
            actual = query._snapshot_transfer_events(conn,1,1)
            expected = query._snapshot_transfer_events(conn,1,1,player_id=7)
            self.assertEqual(actual,expected)
            self.assertEqual(len(actual),1)
            self.assertEqual(actual[0]['from_team_ea_id'],b'legacy-club')
            self.assertEqual(list(conn.iterdump()),before)

    def test_indexed_reader_propagates_interrupt_without_retrying_native_read(self):
        calls = []

        class InterruptedCursor(sqlite3.Cursor):
            def execute(self, sql, *args, **kwargs):
                calls.append(sql)
                if 'json_group_array(ea_player_id)' in sql:
                    raise sqlite3.OperationalError('interrupted')
                return super().execute(sql, *args, **kwargs)

        class InterruptedConnection(sqlite3.Connection):
            def cursor(self, *args, **kwargs):
                kwargs.setdefault('factory', InterruptedCursor)
                return super().cursor(*args, **kwargs)

        with closing(self.database(factory=InterruptedConnection)) as conn:
            conn.executemany('INSERT INTO snapshots VALUES(?,?,?,?,?)', [
                (1,1,1,1,'2025-07-01'), (2,1,1,2,'2025-07-02')])
            conn.executemany("INSERT INTO player_states VALUES(?,7,'Player',?,NULL,60,'CM','{}')",
                             [(1,10), (2,20)])
            conn.execute('CREATE INDEX idx_player_states_assignment ON player_states(snapshot_id,ea_player_id,team_ea_id)')
            with self.assertRaisesRegex(sqlite3.OperationalError, 'interrupted'):
                AnalysisQueryMixin()._snapshot_transfer_events(conn,1,1)
            self.assertEqual(len(calls),1)
