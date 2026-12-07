import ast
import json
import pathlib
import re
import sqlite3
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from unittest.mock import Mock, patch

from atlas import comparison_metrics, defense_context, goalkeeper_metrics, match_stats
from atlas.commission import STAT_FIELDS, analyze_players
from atlas.db import SCHEMA_SQL
from atlas.indicator_catalog import indicator_catalog
from atlas.monthly_reports import ROLE_FIELDS, _role, _monthly_player
from atlas.player_attribute_reports import VALUE_KEYS, _comparison
from atlas.player_comparison import _profile
from atlas.report_player_statistics import _DERIVED_FIELDS, _source_statistics
from atlas.server_http import ApiHandler
from scripts.generate_indicator_catalog import markdown


ROOT = pathlib.Path(__file__).resolve().parents[1]


class IndicatorCatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = indicator_catalog()
        self.rows = self.catalog["indicators"]
        self.by_id = {row["id"]: row for row in self.rows}

    def test_complete_metadata_unique_ids_and_existing_sources(self):
        self.assertEqual(len(self.rows), len(self.by_id))
        schema = sqlite3.connect(':memory:')
        self.addCleanup(schema.close)
        schema.executescript(SCHEMA_SQL)
        tables = {row[0] for row in schema.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        symbols_by_file = {}
        for source in self.catalog["sources"].values():
            self.assertTrue(set(source["tables"]).issubset(tables), source)
        for row in self.rows:
            for key in ("id", "field", "family", "source", "origin", "formula", "unit", "universe", "cutoff", "consumers", "reference", "guard"):
                self.assertTrue(row[key], (row["id"], key))
            self.assertIn(row["source"], self.catalog["sources"])
            self.assertIn(row["cutoff"], self.catalog["cutoffs"])
            self.assertTrue(set(row["consumers"]).issubset(self.catalog["consumers"]))
            file, symbol = row["reference"].split(":")
            if file not in symbols_by_file:
                symbols_by_file[file] = {node.name for node in ast.walk(ast.parse((ROOT / file).read_text(encoding="utf-8")))
                                         if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
            self.assertIn(symbol, symbols_by_file[file], row["id"])

    def test_consumers_are_real_routes_and_presentation_entry_points(self):
        server = ast.parse((ROOT / "atlas/server_http.py").read_text(encoding="utf-8"))
        routes = [node.value for node in ast.walk(server) if isinstance(node, ast.Constant)
                  and isinstance(node.value, str) and node.value.startswith("/api/")]
        for name, consumer in self.catalog["consumers"].items():
            example = re.sub(r"\{\w+\}", "1", consumer["api"])
            self.assertTrue(any(re.fullmatch(route, example) for route in routes), (name, example))
            if consumer["frontend"]:
                text = (ROOT / consumer["frontend"]).read_text(encoding="utf-8")
                self.assertIn("function " + consumer["presentation"] + "(", text, name)

    def test_captured_and_world_leader_contracts_match_separate_consumers(self):
        from tests.test_competition_standings import CompetitionStandingsApiTests
        fixture=CompetitionStandingsApiTests();fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        report=fixture.api._competition(30,9000)
        captured=[row for row in self.rows if row['family']=='competition-leaders']
        self.assertEqual({row['field'] for row in captured},
                         {'topScorers','topAssists','topRatings','ratingMinimumAppearances'})
        self.assertTrue({row['field'] for row in captured}.issubset(report))
        self.assertEqual(report['ratingMinimumAppearances'],3)
        for row in captured:
            self.assertEqual((row['source'],row['origin'],row['consumers']),('snapshot','derived',['competition']))
            self.assertNotIn('modelId',row)
        self.assertIn('season_stat_states',self.catalog['sources']['snapshot']['tables'])
        world=[row for row in self.rows if row['source']=='world' and row['field']=='ratingMinimumAppearances']
        self.assertEqual(len(world),1)
        self.assertEqual((world[0]['unit'],world[0]['consumers']),('rated appearances',['world']))

    def test_catalogue_covers_real_aggregate_outputs_and_report_fields(self):
        sample = {key: 1 for key in match_stats._SUM_FIELDS}
        sample.update(minutes_played=90, game_rating=7)
        actual = match_stats.aggregate_detailed_stats([sample])
        fields = {row["field"] for row in self.rows if row["family"] == "detail"}
        self.assertTrue(set(actual).issubset(fields), set(actual) - fields)
        self.assertTrue(set(_DERIVED_FIELDS).issubset(fields))
        self.assertTrue(set(STAT_FIELDS).issubset(fields))
        self.assertTrue({field for group in ROLE_FIELDS.values() for field in group}.issubset(fields))
        source = _source_statistics([sample])
        self.assertTrue(set(source["values"]).issubset(fields))

    def test_comparison_catalogue_matches_runtime_registry(self):
        actual = comparison_metrics.comparison_metrics([[], []], keeper=True)
        self.assertEqual({row["metric"] for row in actual},
                         {row["field"] for row in self.rows if row["family"] == "comparison"})
        empty = comparison_metrics.metric_value([], "shots", ("shots",), "count")
        zero = comparison_metrics.metric_value([{"fixture_id": 1, "shots": 0, "minutes_played": 90}], "shots", ("shots",), "count")
        self.assertIsNone(empty["total"])
        self.assertEqual(zero["total"], 0)
        partial = comparison_metrics.metric_value([
            {"fixture_id": 1, "shots": 2, "minutes_played": 30},
            {"fixture_id": 2, "shots": 4, "minutes_played": None},
        ], "shots", ("shots",), "count")
        self.assertEqual(partial["total"], 6)
        self.assertEqual(partial["per90"], 6)
        self.assertEqual(partial["rateCoverage"]["fixtures"], [1])

    def test_keeper_rate_is_not_fc26_save_success_when_pairs_disagree(self):
        teams = [{"teamIndex": 0, "stats": {"saves": 4, "goals_conceded": 1}},
                 {"teamIndex": 1, "stats": {"shots_on_target": 8, "expected_goals_derived": 2}}]
        players = [{"teamIndex": 0, "playerEaId": 7, "primaryPosition": "GK",
                    "stats": {"minutes_played": 90, "saves": 4, "goals_conceded": 1}}]
        keeper = goalkeeper_metrics.fixture_goalkeepers(teams, players)["sides"][0]
        self.assertIsNone(keeper["metrics"]["saveRatePct"])
        self.assertEqual(keeper["saveRateReason"], "shots_on_target_mismatch")
        detailed = match_stats.aggregate_detailed_stats([players[0]["stats"]])
        self.assertEqual(detailed["save_success_pct_derived"], 80)
        fields = {row["field"] for row in self.rows if row["family"] == "goalkeeper"}
        self.assertEqual(set(keeper["metrics"]), fields)
        self.assertNotEqual(self.by_id["goalkeeper.saveRatePct"]["formula"], self.by_id["detail.save_success_pct_derived"]["formula"])

    def test_defense_catalogue_marks_exposure_and_pair_minutes_as_estimates(self):
        for key in ("xgaPer90Estimated", "shotsPer90Estimated", "shotsOnTargetPer90Estimated", "cleanSheetExposurePctEstimated", "overlapUpperBoundMinutes"):
            self.assertEqual(self.by_id["defense." + key]["origin"], "estimate")
        empty = defense_context.build_defense_context([])
        fields = {row["field"] for row in self.rows if row["family"] == "defense"}
        self.assertTrue(set(empty["sectors"][0]["estimatedContext"]["metrics"]).issubset(fields))

    def test_current_attributes_and_separate_growth_reference_match_catalogue(self):
        self.assertEqual(set(VALUE_KEYS), {row["field"] for row in self.rows if row["family"] == "attribute"})
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE player_states(snapshot_id,ea_player_id,overall,potential,raw_json);
            CREATE TABLE player_growth_states(snapshot_id,player_ea_id,raw_json);
            CREATE TABLE snapshots(id,career_id,season_index,import_sequence,career_date);
            INSERT INTO snapshots VALUES(1,1,1,1,'2026-06-28');
            INSERT INTO player_states VALUES(1,7,65,70,'{}');
            INSERT INTO player_growth_states VALUES(1,7,'{"finishing":42}');
        """)
        snapshot = dict(conn.execute("SELECT * FROM snapshots").fetchone())
        profile = _profile(conn, snapshot, 7, "", {"player_growth_states"}, {})
        self.assertIsNone(profile["attributes"]["shooting"]["finishing"])
        self.assertEqual(profile["growthAttributes"]["shooting"]["finishing"], 42)
        self.assertIsNone(profile["attributeProvenance"]["growth"]["baselineDate"])
        current_only = _comparison(None, {"snapshotId": 1, "date": "2026-06-28", "values": {}})
        self.assertIsNone(current_only["values"]["finishing"]["current"])
        self.assertEqual(self.by_id["attribute.finishing"]["source"], self.by_id["comparison-profile.finishing"]["source"])
        self.assertNotEqual(self.by_id["attribute.finishing"]["source"], self.by_id["comparison-growth.finishing"]["source"])

    def test_role_groups_keep_attacking_midfield_distinct_from_strikers(self):
        self.assertEqual(_role("CAM"), "MID")
        self.assertEqual(_role("LAM"), "MID")
        self.assertEqual(_role("RAM"), "MID")
        self.assertEqual(_role("ST"), "ATT")
        self.assertEqual(_role(None), "UNKNOWN")

    def test_monthly_rate_gate_differs_from_comparison_paired_sample(self):
        player = {"position": "ST", "overall": 65}
        matches = [{"detail": {"shots": 2, "minutes_played": 30}, "minutes": 30, "rating": None,
                    "fixtureId": 1, "position": None, "superior": False},
                   {"detail": {"shots": 4}, "minutes": None, "rating": None,
                    "fixtureId": 2, "position": None, "superior": False}]
        report = _monthly_player(player, matches, None)
        self.assertNotIn("shots", report["per90"])
        self.assertIn("every detailed appearance", self.by_id["monthly-per90.shots"]["guard"])
        form = analyze_players([{"ea_player_id": 7, "display_name": "Example", "primary_position": "ST"}], [
            {"player_ea_id": 7, "fixture_key": "a", "date": "2026-01-01", "minutes_played": 30, "rating": 6},
            {"player_ea_id": 7, "fixture_key": "b", "date": "2026-01-02", "minutes_played": 90, "rating": 8},
        ])["players"][0]
        self.assertEqual(form["recent_rating"], 7.5)
        self.assertIn("minute-weighted", self.by_id["commission-player.recent_rating"]["formula"])

    def test_snapshot_evidence_projects_optional_saved_shooting(self):
        # DAD-05 closes CAT-03; functional flag/cutoff tests cover the projection.
        from atlas.metric_evidence import fixture_evidence
        tree = ast.parse((ROOT / "atlas/metric_evidence.py").read_text(encoding="utf-8"))
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "snapshot_fixture_evidence")
        calls = [node for node in ast.walk(fn) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "fixture_evidence"]
        self.assertTrue(calls)
        self.assertIn("save_shooting_defending", {kw.arg for call in calls for kw in call.keywords})
        save = {"kind": "fc26_save_mxif", "sourceSnapshotId": 1, "mxifSha256": "synthetic",
                "homeTeamEaId": 10, "awayTeamEaId": 20, "homePct": 50, "awayPct": 50}
        stats = {"home": {"shots": 0}, "away": {"shots": 3}, "source": {"kind": "fc26_save_mxif"}}
        output = fixture_evidence({"id": 1}, 1, save_possession=save, save_shooting_defending=stats)
        self.assertEqual(next(row["value"] for row in output["teams"][0]["indicators"] if row["key"] == "shots"), 0)

    def test_real_http_contract_is_static_and_rejects_snapshot_coverage_queries(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/api/indicators/catalog", timeout=5) as response:
                payload = json.load(response)
                self.assertEqual(response.status, 200)
                self.assertEqual(payload["version"], self.catalog["version"])
                self.assertEqual(len(payload["indicators"]), len(self.rows))
            handler = ApiHandler.__new__(ApiHandler)
            with self.assertRaisesRegex(ValueError, "not career or snapshot coverage"):
                handler._api_get("/api/indicators/catalog", {"snapshot_id": ["127"]})
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)

    def test_catalogue_endpoint_has_no_state_or_database_access(self):
        handler = ApiHandler.__new__(ApiHandler)
        handler._json = Mock()
        with patch("sqlite3.connect", side_effect=AssertionError("no database")), \
             patch("atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot", side_effect=AssertionError("no dynamics")), \
             patch("atlas.world_simulation.WorldSimulationService.ensure_snapshot", side_effect=AssertionError("no simulation")):
            handler._api_get("/api/indicators/catalog", {})
        payload = handler._json.call_args.args[0]
        self.assertEqual(payload["coverageMeaning"], "definitions_only_not_career_coverage")
        self.assertFalse(handler._json.call_args.kwargs["apply_presentation"])
        json.dumps(payload)
        payload["sources"]["snapshot"]["tables"].clear()
        self.assertTrue(indicator_catalog()["sources"]["snapshot"]["tables"])

    def test_generated_matrix_is_current(self):
        self.assertEqual((ROOT / "docs/indicator-catalog-matrix.md").read_text(encoding="utf-8"), markdown())
