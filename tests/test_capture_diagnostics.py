from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from atlas.capture_diagnostics import capture_diagnostics
from atlas.db import Database
from atlas.server_http import ApiHandler


class CaptureDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "atlas.sqlite3"
        flags = patch.dict(os.environ, {"LOCALAPPDATA": folder.name,
                           "ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": "0"})
        flags.start()
        self.addCleanup(flags.stop)
        self.db = Database(self.path)
        self.conn = self.db.connect()
        self.addCleanup(self.conn.close)
        self.conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'a','a','A','',''),(2,'b','b','B','','')")
        for sid, career, sequence in ((1, 1, 1), (2, 1, 2), (3, 2, 1)):
            self.conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                season_index,career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                import_sequence,content_hash,import_status,source_path,imported_at)
                VALUES(?,?,?,'1',1,'2025-08-10',20250810,100,'Club','',?,?,'imported','','')""",
                (sid, career, str(sid), sequence, str(sid)))
        for fid in (10, 11, 12, 13):
            self.conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,1,?,100,200)", (fid, str(fid)))
            for sid in (1, 2):
                self.conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                    home_team_name,away_team_name,home_score,away_score,is_completed,managed_team_involved,raw_json)
                    VALUES(?,?,?,'2025-08-10','Club','Rival',0,0,1,1,'{}')""", (sid, fid, str(fid)))
        self.export(1, 10, 1, teams=2, shots=0)
        self.export(2, 10, 2, teams=2, shots=9)
        self.conn.execute("UPDATE match_stat_exports SET superseded_by_export_id=2 WHERE id=1")
        self.export(3, 11, 1, teams=1)
        self.export(4, 13, 1, linkage="pending", teams=2)
        self.export(5, None, None, career=None, linkage="pending", capture="waiting-for-snapshot")
        self.export(6, None, 3, career=2, linkage="ambiguous")
        self.conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,
            player_ea_id,rating,minutes_played,raw_json) VALUES(1,'player','12',7,NULL,0,'{}')""")
        self.conn.execute("""INSERT INTO import_events(occurred_at,level,code,message,details_json)
            VALUES('2026-01-01','error','match_stats_import_failed','Incomplete participant export',?)""",
            (json.dumps({"path": r"C:\exports\partial-package", "error": "incomplete"}),))
        self.conn.commit()

    def export(self, eid, fixture, snapshot, *, career=1, linkage="linked", teams=0, shots=0, capture=None):
        self.conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,
            snapshot_id,export_status,linkage_status,pipeline_capture_id,participant_rows,team_rows,imported_at)
            VALUES(?,?,?,?,?,?,'complete_participant_export',?,?,22,?,'')""",
            (eid, str(eid), str(eid), career, fixture, snapshot, linkage, capture, teams))
        for index in range(teams):
            self.conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,?,?,?)",
                              (eid, index, 100 + index * 100, json.dumps({"shots": shots})))

    def test_partial_or_absent_detail_keeps_basic_result_and_recorded_minutes(self):
        before = self.conn.total_changes
        result = capture_diagnostics(self.conn, 1, 1)
        self.assertEqual(result["evidenceStates"], {"complete": 1, "partial": 1, "absent": 1, "unlinked": 1})
        rows = {row["fixtureId"]: row for row in result["fixtures"]}
        self.assertEqual(rows[11]["reason"], "missing_team_rows")
        self.assertEqual(rows[11]["basicResult"]["homeScore"], 0)
        self.assertEqual(rows[11]["availableIndicators"], [])
        self.assertEqual(rows[12]["recordedPerformances"]["recorded_rows"], 1)
        self.assertEqual(rows[12]["recordedPerformances"]["rows_with_minutes"], 1)
        self.assertEqual(rows[12]["recordedPerformances"]["rows_with_rating"], 0)
        self.assertIn("shots", rows[10]["availableIndicators"][0]["keys"])
        self.assertEqual(self.conn.total_changes, before)

    def test_future_replacement_does_not_change_historical_selected_export(self):
        early = capture_diagnostics(self.conn, 1, 1)
        later = capture_diagnostics(self.conn, 1, 2)
        self.assertEqual(early["fixtures"][0]["source"]["exportId"], 1)
        self.assertEqual(later["fixtures"][0]["source"]["exportId"], 2)
        packages = {row["exportId"]: row for row in early["operational"]["exports"]}
        self.assertEqual(packages[1]["state"], "superseded")
        self.assertTrue(packages[1]["includedDetailedAtCutoff"])
        self.assertFalse(packages[2]["includedDetailedAtCutoff"])
        self.assertFalse(early["operational"]["asOfSnapshot"])

    def test_pending_and_rejected_packages_remain_explicitly_unassigned(self):
        result = capture_diagnostics(self.conn, 1, 1)
        packages = {row["exportId"]: row for row in result["operational"]["exports"]}
        self.assertEqual(packages[5]["scope"], "workspace_unassigned")
        self.assertIsNone(packages[5]["selectedStateAtCutoff"])
        self.assertEqual(packages[5]["captureId"], "waiting-for-snapshot")
        self.assertNotIn(6, packages)
        self.assertEqual(result["operational"]["failures"][0]["fileName"], "partial-package")

    def test_career_guard_read_only_connection_and_caller_transaction_are_preserved(self):
        with self.assertRaises(ValueError):
            capture_diagnostics(self.conn, 2, 1)
        self.conn.execute("INSERT INTO app_meta(key,value) VALUES('caller_change','preserve')")
        self.conn.row_factory = None
        capture_diagnostics(self.conn, 1, 1)
        self.assertTrue(self.conn.in_transaction)
        self.assertIsNone(self.conn.row_factory)
        self.conn.rollback()
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as readonly:
            self.assertEqual(capture_diagnostics(readonly, 1, 1)["fixtureCount"], 4)

    def test_route_requires_exact_positive_cutoff_and_never_mutates_database(self):
        handler = object.__new__(ApiHandler)
        handler.server = SimpleNamespace(state=SimpleNamespace(database=self.db))
        handler._json = Mock()
        path = "/api/careers/1/capture-diagnostics"
        for query in ({}, {"snapshot_id": ["1", "2"]}, {"snapshot_id": ["0"]},
                      {"snapshot_id": ["-1"]}, {"snapshot_id": ["1"], "other": ["1"]},
                      {"snapshot_id": [str(2**64)]}):
            with self.assertRaises(ValueError):
                handler._api_get(path, query)
        before = self.path.read_bytes()
        handler._api_get(path, {"snapshot_id": ["1"]})
        self.assertEqual(handler._json.call_args.args[0]["fixtureCount"], 4)
        self.assertEqual(before, self.path.read_bytes())

    def test_bounded_operational_list_prioritizes_old_unassigned_packages(self):
        for eid in range(100, 205):
            self.export(eid, 10, 2)
        self.conn.commit()
        report = capture_diagnostics(self.conn, 1, 1)
        rows = report["operational"]["exports"]
        self.assertEqual(len(rows), 100)
        self.assertTrue(report["operational"]["exportsTruncated"])
        self.assertEqual(rows[0]["exportId"], 5)
        self.assertFalse(rows[0]["includedDetailedAtCutoff"])

    def test_available_zero_keeps_its_field_source_even_without_matchstats(self):
        self.conn.execute("INSERT INTO fc26_save_possession VALUES(12,1,'hash',0,100)")
        self.conn.commit()
        report = capture_diagnostics(self.conn, 1, 1)
        missing_detail = next(row for row in report["fixtures"] if row["fixtureId"] == 12)
        self.assertEqual(missing_detail["state"], "absent")
        metric = missing_detail["availableIndicators"][0]["values"][0]
        self.assertEqual((metric["key"], metric["value"]), ("possession_pct", 0))
        self.assertNotEqual(metric["source"]["kind"], missing_detail["source"]["kind"])
        complete = next(row for row in report["fixtures"] if row["fixtureId"] == 10)
        shot = next(row for row in complete["availableIndicators"][0]["values"] if row["key"] == "shots")
        self.assertEqual(shot["value"], 0)
        self.assertEqual(shot["source"]["exportId"], 1)


if __name__ == "__main__":
    unittest.main()
