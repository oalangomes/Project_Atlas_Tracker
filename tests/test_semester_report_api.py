import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.server_http import ApiHandler
from atlas.semester_report import build_semester_report
from scripts.atlas_sports_reports import _project
from tests.test_monthly_report_api import sample_report


class SemesterReportApiTests(unittest.TestCase):
    def test_mcp_uses_civil_semester_and_preserves_native_coverage_and_players(self):
        report = sample_report()
        august = report["months"][0]
        report["snapshotCareerDate"] = "2026-01-07"
        report["months"].append({**august, "month": "2026-01",
                                 "matches": [{**august["matches"][0], "date": "2026-01-02", "fixtureId": 8}]})
        cut = dict(id=2, managed_team_ea_id=10, career_date="2026-01-07", content_hash="test")
        for semester in (1, 2):
            query = dict(report="performance", semester=semester, section="full")
            rows, _, _ = _project(report, cut, query, ["2025-08", "2026-01"], None, False)
            native = build_semester_report(report, semester)
            summary = rows[0]["value"]
            for key in ("metrics", "includedMonths", "excludedMonths", "coverage", "periodLabel"):
                self.assertEqual(summary[key], native[key])
            self.assertEqual([r["value"] for r in rows if r["item_id"].startswith("players:")], native["players"])
            self.assertEqual(summary["fixtureCount"], 1)
            bounds = ("2026-01", "2026-06") if semester == 1 else ("2025-07", "2025-12")
            self.assertEqual((summary["period"]["startMonth"], summary["period"]["endMonth"]), bounds)
            self.assertEqual(summary["period"]["partial"], semester == 1)

    def test_route_reads_the_database_without_writing_and_validates_the_semester(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "atlas.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("CREATE TABLE existing (id INTEGER)")
            handler = ApiHandler.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=path)))
            handler._json = Mock()

            def season(conn, career_id, season_index, snapshot_id):
                self.assertEqual((career_id, season_index, snapshot_id), (1, 2, 9))
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("CREATE TABLE forbidden (id INTEGER)")
                return {"months": []}

            with patch("atlas.monthly_reports.build_season_report", side_effect=season), \
                 patch("atlas.semester_report.build_semester_report", return_value={"semester": 2}) as aggregate:
                handler._api_get("/api/careers/1/sporting-reports/semester", {
                    "season_index": ["2"], "snapshot_id": ["9"], "semester": ["2"]})
                self.assertEqual(handler._json.call_args.args[0], {"semester": 2})
                aggregate.assert_called_once_with({"months": []}, 2)
                with self.assertRaisesRegex(ValueError, "Semester"):
                    handler._api_get("/api/careers/1/sporting-reports/semester", {
                        "season_index": ["2"], "snapshot_id": ["9"], "semester": ["3"]})


if __name__ == "__main__":
    unittest.main()
