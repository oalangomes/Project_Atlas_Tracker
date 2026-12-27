"""HTTP projection and read-only access for sporting reports."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.monthly_report_api import compact_report, markdown_download, report_period
from atlas.monthly_report_markdown import _individual_stats_lines
from atlas.server_http import ApiHandler
from scripts.atlas_sports_reports import _project, _selection


def sample_report():
    return {
        "careerId": 1, "careerFingerprint": "career", "seasonIndex": 1,
        "snapshotId": 2, "snapshotCareerDate": "2025-08-31", "teamEaId": 10,
        "teamName": "Club", "fixtureCount": 1, "playerCount": 1,
        "months": [{
            "month": "2025-08", "partial": True, "snapshotIdForPlayerState": 2,
            "competitions": {}, "pointsLeague": 3, "goalsFor": 2,
            "goalsAgainst": 1, "resultCoverage": 1, "pointsPct": 100,
            "exports": 0, "metricCoverage": {}, "rosterChanges": None,
            "matches": [{"fixtureId": 5, "date": "2025-08-20", "opponent": "A",
                         "goalsFor": 2, "goalsAgainst": 1, "standouts": [],
                         "teamStats": {"shots": 4, "private_raw": 99},
                         "evidence": {"state": "missing", "reason": "no export"}}],
            "players": [{"playerEaId": 7, "name": "Player", "minutes": 90,
                         "sampleCode": "short", "private_raw": "omit"}],
        }],
    }


class MonthlyReportApiTests(unittest.TestCase):
    def test_mcp_unions_overlaps_once_and_distinguishes_an_empty_month(self):
        report = sample_report()
        august = report["months"][0]
        august["partial"] = False
        report["snapshotCareerDate"] = "2025-10-04"
        report["months"].append({**august, "month": "2025-10", "partial": True,
                                 "matches": [{**august["matches"][0], "date": "2025-10-02", "fixtureId": 6}]})
        cut = dict(career_date=report["snapshotCareerDate"], id=2, managed_team_ea_id=10, content_hash="test")
        calendar = ["2025-08", "2025-09", "2025-10"]
        query = dict(report="performance", section="matches", start_month="2025-08", end_month="2025-10",
                     other_start_month="2025-10", other_end_month="2025-10")
        rows, quality, _ = _project(report, cut, query, calendar, _selection(query), False)
        self.assertEqual([r["value"]["fixtureId"] for r in rows], [5, 6])
        self.assertEqual(quality["fixtures"], 2)
        self.assertEqual(quality["partial_months"], ["2025-10"])
        self.assertEqual(quality["months_without_matches"], ["2025-09"])
        query = dict(report="performance", month="2025-09")
        rows, quality, warnings = _project(report, cut, query, calendar, _selection(query), False)
        self.assertEqual(rows, [])
        self.assertIn("no_completed_managed_matches", warnings)

    def test_goalkeeper_markdown_explains_global_and_context_samples_without_changing_zero(self):
        empty = {"values": {}}
        stats = {"appearances": 3, "matchStats": empty, "careerFile": empty, "officialDeltas": empty,
                 "goalkeeperContext": {"sample": {"appearances": 2, "saveRate": 1, "savesPer90": 2,
                                                   "goalsConceded": 2, "goalsPrevented": 0},
                    "saveRatePct": 0, "savesPer90": 0, "goalsConcededPer90": 1,
                    "goalsPrevented": None, "goalsPreventedPer90": None}}
        text = '\n'.join(_individual_stats_lines(stats))
        self.assertIn('Cobertura sobre 3 atuações no período; 2 têm registros', text)
        self.assertIn('| Defesas / chutes do rival no alvo | 0% | 1/3 |', text)
        self.assertIn('| Defesas por 90 | 0 | 2/3 |', text)
        self.assertNotIn('| xGA − GA |', text)
        del stats['goalkeeperContext']['sample']['appearances']
        legacy = '\n'.join(_individual_stats_lines(stats))
        self.assertNotIn('Cobertura sobre', legacy)
        self.assertIn('| Defesas / chutes do rival no alvo | 0% | 1/3 |', legacy)

    def test_projection_keeps_null_and_omits_raw_details(self):
        result = compact_report(sample_report())
        match = result["months"][0]["matches"][0]
        self.assertEqual(match["teamStats"]["shots"], 4)
        self.assertIsNone(match["teamStats"]["passes"])
        self.assertEqual(match["evidenceState"], "missing")
        self.assertNotIn("private_raw", str(result))
        self.assertEqual(result["months"][0]["players"][0]["sampleCode"], "short")

    def test_download_uses_selected_month_without_relative_navigation(self):
        with patch("atlas.monthly_report_api.render_season", return_value="season text") as season_renderer:
            season = markdown_download(sample_report())
        self.assertEqual(season["content"], "season text")
        self.assertFalse(season_renderer.call_args.kwargs["navigation"])
        with patch("atlas.monthly_report_api.render_month", return_value="month text") as month_renderer:
            result = markdown_download(sample_report(), "2025-08")
        self.assertEqual(result["fileName"], "atlas-2025-08-snapshot-2.md")
        self.assertEqual(result["content"], "month text")
        self.assertFalse(month_renderer.call_args.kwargs["navigation"])
        with self.assertRaises(ValueError):
            markdown_download(sample_report(), "2025-09")

    def test_http_route_opens_database_read_only_and_filters_month(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "atlas.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                conn.execute("CREATE TABLE existing (id INTEGER)")
            handler = ApiHandler.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=path)))
            handler._json = Mock()

            def build(conn, career_id, season_index, snapshot_id):
                self.assertEqual((career_id, season_index, snapshot_id), (1, 1, 2))
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("CREATE TABLE forbidden (id INTEGER)")
                return sample_report()

            with patch("atlas.monthly_reports.build_season_report", side_effect=build):
                handler._api_get("/api/careers/1/sporting-reports", {
                    "season_index": ["1"], "snapshot_id": ["2"], "month": ["2025-08"]})
                payload = handler._json.call_args.args[0]
                self.assertEqual(len(payload["months"]), 1)
                self.assertEqual(payload["fixtureCount"], 1)
                handler._api_get("/api/careers/1/sporting-reports", {
                    "season_index": ["1"], "snapshot_id": ["2"],
                    "start_month": ["2025-09"], "end_month": ["2025-10"], "format": ["markdown"]})
                download = handler._json.call_args.args[0]
                self.assertEqual(download["fileName"], "atlas-2025-09_a_2025-10-snapshot-2.md")
                self.assertIn("Nenhuma partida concluída", download["content"])
                with self.assertRaises(ValueError):
                    handler._api_get("/api/careers/1/sporting-reports", {
                        "season_index": ["1"], "snapshot_id": ["2"], "month": ["2025-13"]})
                with self.assertRaises(ValueError):
                    handler._api_get("/api/careers/1/sporting-reports", {
                        "season_index": ["1"], "snapshot_id": ["2"], "month": ["2025-09"]})

    def test_cross_year_period_keeps_only_selected_months_and_resets_baseline(self):
        source = sample_report()
        source["snapshotCareerDate"] = "2026-02-12"
        august = source["months"][0]
        source["months"] += [
            {**august, "month": "2025-12", "rosterChanges": {"added": [7], "removed": []}},
            {**august, "month": "2026-02", "players": [*august["players"], {"playerEaId": 8}]},
        ]
        period = compact_report(report_period(source, "2025-12", "2026-02"))
        self.assertEqual(period["availableMonths"], ["2025-08", "2025-12", "2026-02"])
        self.assertEqual([month["month"] for month in period["months"]], ["2025-12", "2026-02"])
        self.assertEqual((period["fixtureCount"], period["playerCount"]), (2, 2))
        self.assertIsNone(period["months"][0]["rosterChanges"])
        self.assertEqual(source["months"][1]["rosterChanges"]["added"], [7])
        self.assertTrue(period["period"]["partial"])

    def test_invalid_or_conflicting_period_parameters_are_rejected_before_building(self):
        handler = ApiHandler.__new__(ApiHandler)
        base = {"season_index": ["1"], "snapshot_id": ["2"]}
        for filters in (
            {"start_month": ["2026-01"]},
            {"start_month": ["2026-03"], "end_month": ["2026-01"]},
            {"start_month": ["2026-13"], "end_month": ["2027-01"]},
            {"start_month": ["2026-01"], "end_month": ["2026-03"], "month": ["2026-02"]},
        ):
            with self.subTest(filters=filters), self.assertRaises(ValueError):
                handler._api_get("/api/careers/1/sporting-reports", base | filters)


if __name__ == "__main__":
    unittest.main()
