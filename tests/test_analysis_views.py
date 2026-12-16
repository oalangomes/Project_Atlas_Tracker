import sqlite3
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.db import Database
from atlas.server_http import ApiHandler


class AnalysisViewTests(unittest.TestCase):
    def test_timeline_keeps_squad_events_without_full_statistics_or_world_loan_comparisons(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / 'timeline.sqlite3')
            with db.transaction() as conn:
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(1,'c1','f1','Career','x','x')")
                for snapshot,sequence,team in ((30,1,10),(4,2,20),(20,3,20)):
                    conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                        career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                        content_hash,import_status,source_path,imported_at,import_sequence)
                        VALUES(?,1,?,'1',1,?,?,?,'Club','x',?,'valid','x','x',?)""",
                        (snapshot,f's{snapshot}',f'2025-07-0{sequence}',20250700+sequence,team,f'h{snapshot}',sequence))
                for entity,kind,ea_id in ((100,'team',10),(200,'team',20),
                                          (1,'player',1),(2,'player',2),(3,'player',3),(4,'player',4)):
                    conn.execute('INSERT INTO entities VALUES(?,1,?,?,30,20)',(entity,kind,str(ea_id)))
                for snapshot,team,players in ((30,10,(1,2,3)),(4,20,(1,3,4)),(20,20,(1,3,4))):
                    for player in players:
                        overall = 60 if snapshot==30 else 62
                        if player==3:
                            overall = None if snapshot==30 else 0
                        if snapshot==20:
                            overall = 80
                        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                            overall,potential,team_ea_id,primary_position,raw_json)
                            VALUES(?,?,?, ?,?,70,?,'CM','{}')""",(snapshot,player,player,f'Player {player}',overall,team))
                        conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,
                            player_ea_id,team_ea_id,raw_json) VALUES(?,?,?,?,?,'{}')""",
                            (snapshot,player,100 if team==10 else 200,player,team))
                        conn.execute("""INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,wage,
                            duration_months,raw_json) VALUES(?,?,?,0,12,'{}')""",(snapshot,player,team))
                conn.execute("INSERT INTO loan_states(snapshot_id,player_ea_id,parent_team_ea_id,loan_team_ea_id,"
                             "loan_end_date,raw_json) VALUES(4,4,10,20,'2026-06-30','{}')")

            statements = []
            class TracedDatabase:
                def connect(self):
                    connection = db.connect()
                    connection.set_trace_callback(statements.append)
                    return connection
            handler = object.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=TracedDatabase()))
            timeline = handler._chronology(1,4)
            self.assertEqual(timeline['snapshot']['id'],4)
            self.assertEqual(timeline['summary']['by_type'],{'snapshot':2,'loan':1,'squad':2,'development':1})
            additions = [event for event in timeline['events'] if event['type']=='squad']
            self.assertEqual({event['player_id'] for event in additions},{2,4})
            development = next(event for event in timeline['events'] if event['type']=='development')
            self.assertEqual((development['player_id'],development['data']['overall_delta']),(1,2))
            self.assertEqual(development['presentation'],{'key':'development','values':{'player':'Player 1','before':60,'after':62}})
            by_player = {event['player_id']:event['presentation'] for event in additions}
            self.assertEqual(by_player[4]['key'],'squad_arrival')
            self.assertEqual(by_player[2]['key'],'squad_departure')
            self.assertEqual(by_player[4]['values']['overall'],62)
            self.assertTrue(all(event['data'].get('snapshot_id')!=20 for event in timeline['events']))
            scans = '\n'.join(statements)
            self.assertNotIn('FROM season_stat_states',scans)
            self.assertNotIn('FROM team_league_states',scans)
            self.assertNotIn('SELECT * FROM loan_states',scans)
            comparison = handler._compare(1,30,4)
            self.assertTrue(comparison['managedTeamChanged'])
            self.assertEqual(comparison['summary']['new_loans'],1)
            self.assertEqual(comparison['changedPlayers'][0]['wage_delta'],0)

    def test_performance_view_uses_only_match_data_and_accepts_all_seasons(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE snapshots(id INTEGER, career_id INTEGER, season_index INTEGER,
                                   import_sequence INTEGER, managed_team_ea_id INTEGER,
                                   career_date TEXT, managed_team_name TEXT);
            INSERT INTO snapshots VALUES (9, 1, 0, 3, 100,'2025-08-01','A'),
                (10, 1, 1, 4, 100,'2026-08-01','A'), (11, 2, 1, 5, 200,'2026-09-01','B');
        """)
        handler = ApiHandler.__new__(ApiHandler)
        handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(connect=lambda: conn)))
        handler._json = Mock()
        path = "/api/careers/1/analysis"
        query = {"snapshot_id": ["9"], "season_index": ["-1"], "view": ["performance"]}

        with patch("atlas.server_query_analysis.detailed_analysis", return_value={"matchesCovered": 8}) as detailed, \
             patch("atlas.server_query_analysis.defense_context", return_value={"available": True}) as defense:
            handler._api_get(path, query)

        detailed.assert_called_once_with(conn, 1, [0], 100, as_of_import_sequence=3)
        defense.assert_called_once_with(conn, 1, [0], 100, as_of_import_sequence=3)
        payload = handler._json.call_args.args[0]
        self.assertEqual((payload["snapshotId"], payload["selectedSnapshotId"]), (9, 9))
        self.assertEqual([option["season_index"] for option in payload["seasonOptions"]], [0])
        self.assertEqual(payload["selectedSeasonIndex"], -1)
        self.assertEqual(payload["matchIntelligence"], {"matchesCovered": 8})
        self.assertEqual(payload["defenseContext"], {"available": True})
        with self.assertRaisesRegex(ValueError, "Unsupported analysis view"):
            handler._api_get(path, {**query, "view": ["unknown"]})

    def test_automatic_chronology_and_records_exclude_manual_season_overlays(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Database(Path(folder) / "records.sqlite3")
            with db.transaction() as conn:
                conn.executescript("""
                    INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                        VALUES(1,'c1','f1','Plymouth','x','x');
                    INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                        career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,content_hash,
                        import_status,source_path,imported_at,import_sequence)
                        VALUES(1,1,'s1','1',0,'2025-08-02',20250802,10,'Plymouth','x','h1','valid','x','x',1);
                    INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                        competition_object_id,display_name,appearances,goals,raw_json)
                        VALUES(1,8,10,5,'Imported player',3,2,'{}');
                    INSERT INTO manual_seasons(id,career_id,season_index,label,start_year,end_year,
                        managed_team_ea_id,created_at,updated_at) VALUES(1,1,0,'Legacy',2025,2026,10,'x','x');
                    INSERT INTO manual_competitions(id,manual_season_id,competition_type,competition_name,
                        created_at,updated_at) VALUES(1,1,'cup','Legacy cup','x','x');
                    INSERT INTO manual_player_stats(manual_competition_id,player_ea_id,player_key,
                        display_name,appearances,goals,created_at,updated_at)
                        VALUES(1,8,'ea:8','Imported player',100,100,'x','x');
                    INSERT INTO manual_transactions(manual_season_id,transaction_type,direction,player_key,
                        display_name,to_team_ea_id,fee,created_at,updated_at)
                        VALUES(1,'transfer','incoming','ea:8','Imported player',10,999999,'x','x');
                """)
            handler = ApiHandler.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=db))
            records = handler._analysis(1, 1, view="records")["records"]
            goals = next(row for row in records["playerRecords"] if row["label"] == "Most goals")
            self.assertEqual((goals["value"], goals["source"]), (2, "imported"))
            self.assertEqual(records["transferRecords"], [])
            chronology = handler._chronology(1, 1)
            self.assertEqual([event["type"] for event in chronology["events"]], ["snapshot"])
            self.assertEqual(chronology["summary"]["manual"], 0)
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT goals FROM manual_player_stats").fetchone()[0], 100)
