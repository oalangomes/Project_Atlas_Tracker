import sqlite3
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.db import Database
from atlas.server_http import ApiHandler


class AnalysisViewTests(unittest.TestCase):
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
