import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from jsonschema import Draft202012Validator

from atlas.remote_web import READ
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from tests import test_atlas_sports_knowledge as knowledge
from tests.sports_domain_cases import assert_product, collect_domain_facts
from tests.test_collective_reports import appearance, month, player, report
from tests.test_sports_report_parity import handler_at, http


class CollectiveTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = knowledge.SportsKnowledgeTests
        fixture.setUpClass()
        cls.addClassCleanup(fixture.doClassCleanups)
        cls.path, cls.scope = fixture.path, fixture.args

    def setUp(self):
        self.handler = handler_at(self.path)
        self.handler.command = "GET"
        self.api = self.enterContext(closing(SportsKnowledge(SportsTools(
            self.path, "lab", self.scope["career_id"], self.scope["snapshot_id"], immutable=True))))

    def screen(self, **filters):
        return http(self.handler, self.scope["career_id"], self.scope["snapshot_id"], "/collective", **filters)

    def page(self, **filters):
        return self.api.call("get_sporting_report", self.scope | {
            "report": "performance", "section": "collective", **filters}, Event())

    def test_collective_is_a_typed_desktop_route_and_managed_tool_section(self):
        path = f"/api/careers/{self.scope['career_id']}/sporting-reports/collective"
        self.assertIsNone(READ.fullmatch(path))
        reply = self.page(product="opposition")
        self.assertEqual(reply["status"], "unavailable")
        self.assertEqual(self.screen(product="opposition")["rows"][0]["reason"], "no_paired_overalls")

    def test_filters_visibility_and_remote_denial_precede_report_read(self):
        with patch("atlas.monthly_reports.build_season_report") as source:
            for filters in ({"product": "opposition", "unknown": ""},
                            {"product": "evolution", "left_start_month": "2026-01"},
                            {"product": "dossier", "player_id": "٧"}):
                with self.subTest(filters=filters), self.assertRaises(ValueError):
                    self.screen(**filters)
            path = f"/api/careers/{self.scope['career_id']}/sporting-reports/collective"
            self.handler.path = path + "?product=opposition&ignored="
            with patch.object(self.handler, "_log_slow_request"):
                self.handler.do_GET()
            self.assertEqual(self.handler._json.call_args.args[0]["error"], "invalid_arguments")
            self.handler.path = path + "?product=opposition&product=dossier"
            with patch.object(self.handler, "_log_slow_request"):
                self.handler.do_GET()
            self.assertEqual(self.handler._json.call_args.args[0]["error"], "invalid_arguments")
            self.handler.state.settings.get = lambda *, migrate: {"hideWomensFootball": True}
            with self.assertRaisesRegex(ValueError, "visibility"):
                self.screen(product="opposition")
            self.handler.remote_request = True
            with self.assertRaisesRegex(ValueError, "scope_denied"):
                self.screen(product="opposition")
            source.assert_not_called()

    def collected(self, filters):
        rows, cursor, revision = [], None, None
        while True:
            page = self.page(**filters, limit=1, **({"cursor": cursor, "expected_revision": revision} if cursor else {}))
            Draft202012Validator(self.api.describe("get_sporting_report")["outputSchema"]).validate(page)
            self.assertIn(page["status"], {"ok", "partial", "unavailable"}, page)
            self.assertEqual(page["context"]["snapshot_id"], self.scope["snapshot_id"])
            self.assertEqual(page["context"]["career_id"], self.scope["career_id"])
            if revision:
                self.assertEqual(page["context"]["data_revision"], revision)
            refs = page["provenance"]
            for row, reference in zip(page["data"]["items"], refs, strict=True):
                self.assertEqual(row["item_id"], reference["item_id"])
                self.assertEqual(row["reference_id"], reference["reference_id"])
                self.assertEqual(reference["source"]["snapshot_id"], self.scope["snapshot_id"])
                rows.append(row)
            revision, cursor = page["context"]["data_revision"], page["data"]["next_cursor"]
            if not cursor:
                break
            self.assertLessEqual(len(rows), 100)
        indexed = collect_domain_facts(rows)
        header = indexed.pop("collective:summary")["value"]
        return header | {"rows": [row["value"] for row in indexed.values()]}

    def test_meaningful_oracles_for_all_products_and_missing_window(self):
        strength = {"own": {"average": 70, "known": 11, "played": 11},
                    "opponent": {"average": 77, "known": 11, "played": 11}}
        december = month("2025-12", player(7, [appearance(1, 1)]), player(8, [appearance(1, 3)]))
        january = month("2026-01",
                        player(7, [appearance(i, 5, rating=8) for i in range(2, 7)]),
                        player(8, [appearance(i, 2, rating=6) for i in range(2, 7)]),
                        matches=[{"fixtureId": i, "strength": strength} for i in range(2, 7)])
        native = report(december, january) | {"snapshotCareerDate": "2026-01-07"}
        rate = {"foundation": "passes", "source": "matchStats", "unit": "total"}
        changes = {"left_start_month": "2025-12", "left_end_month": "2025-12",
                   "right_start_month": "2026-01", "right_end_month": "2026-01"}
        cases = [
            ({"product": "ranking", "metric": "passes", "direction": "desc", "position": "CM", **rate},
             lambda data: [(row["playerEaId"], row["rank"], row["value"]) for row in data["rows"]],
             [(7, 1, 26.), (8, 2, 13.)], [(7, 1, 25.), (8, 2, 10.)]),
            ({"product": "comparison", "player_id": 7, "other_player_id": 8, **rate},
             lambda data: next(row["difference"]["absolute"] for row in data["rows"] if row["metric"] == "passes"),
             13., 15.),
            ({"product": "dossier", "player_id": 7},
             lambda data: (data["rows"][0]["minutes"], len(data["rows"][0]["foundations"])), (540, 8), (450, 8)),
            ({"product": "consistency", "player_id": 7},
             lambda data: (data["rows"][0]["ratedGames"], data["rows"][0]["medianRating"]), (5, 8.), (5, 8.)),
            ({"product": "opposition"},
             lambda data: (data["rows"][0]["games"], data["rows"][0]["gap"]), (5, 7.), (5, 7.)),
            ({"product": "evolution", "player_id": 7, **rate, **changes},
             lambda data: next(row["difference"]["absolute"] for row in data["rows"] if row["metric"] == "passes"),
             24., None),
        ]
        with patch("atlas.monthly_reports.build_season_report", return_value=native):
            for filters, project, expected, expected_month in cases:
                selections = ((filters, expected),) if filters["product"] == "evolution" else (
                    (filters, expected), (filters | {"month": "2026-01"}, expected_month))
                for selection, oracle in selections:
                    with self.subTest(selection=selection):
                        http_data, mcp_data = self.screen(**selection), self.collected(selection)
                        self.assertEqual(http_data, mcp_data)
                        assert_product(self, project(http_data), project(mcp_data), oracle)
            missing = {"product": "dossier", "player_id": 7, "month": "2026-02"}
            http_data, mcp_data = self.screen(**missing), self.collected(missing)
            assert_product(self, http_data["warnings"], mcp_data["warnings"],
                           ["period_outside_observed_season", "no_available_rows", "player_absent"])

    def test_player_bound_catalog_and_cross_career_are_denied(self):
        with closing(SportsKnowledge(SportsTools(self.path, "lab", self.scope["career_id"],
                                                self.scope["snapshot_id"], immutable=True, player=7))) as bound:
            self.assertNotIn("get_sporting_report", bound.tool_names)
            result = bound.call("get_sporting_report", self.scope | {"product": "opposition"}, Event())
            self.assertEqual(result["status"], "error")
            self.assertFalse(result["provenance"])
        with self.assertRaisesRegex(ValueError, "cut_unavailable"):
            http(self.handler, 999, self.scope["snapshot_id"], "/collective", product="opposition")

    def test_schema_and_reader_recuse_invalid_product_combinations(self):
        schema = Draft202012Validator(self.api.describe("get_sporting_report")["inputSchema"])
        base = self.scope | {"report": "performance", "section": "collective"}
        for selection in ({"product": "ranking"}, {"product": "dossier", "player_id": 7, "metric": "passes"},
                          {"product": "opposition", "start_month": "2026-01"},
                          {"product": "opposition", "month": "2026-01", "semester": 1}):
            with self.subTest(selection=selection):
                self.assertFalse(schema.is_valid(base | selection))
                self.assertEqual(self.page(**selection)["status"], "error")
        self.assertTrue(schema.is_valid(base | {"product": "opposition", "semester": 1}))

    def test_both_adapters_reject_native_history_that_could_use_a_future_cut(self):
        directory = Path(self.enterContext(TemporaryDirectory(prefix="atlas-collective-cut-")))
        path = directory / "synthetic.sqlite3"
        copyfile(self.path, path)
        with closing(sqlite3.connect(path)) as writer, writer:
            writer.execute("""INSERT INTO snapshots(career_id,external_snapshot_id,schema_version,season_index,
                career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,import_sequence,
                content_hash,import_status,source_path,imported_at)
                SELECT career_id,'synthetic-future','1',season_index,'2026-08-20',20260820,managed_team_ea_id,
                       managed_team_name,'',import_sequence,'synthetic-future-hash','imported','',''
                FROM snapshots WHERE id=?""", (self.scope["snapshot_id"],))
        career, snapshot = self.scope["career_id"], self.scope["snapshot_id"]
        with (closing(SportsKnowledge(SportsTools(path, "lab", career, snapshot, immutable=True))) as api,
              patch("atlas.monthly_reports.build_season_report") as source):
            with self.assertRaisesRegex(ValueError, "cut_unavailable"):
                http(handler_at(path), career, snapshot, "/collective", product="consistency")
            denied = api.call("get_sporting_report", self.scope | {
                "report": "performance", "section": "collective", "product": "consistency"}, Event())
            self.assertEqual(denied["error"]["code"], "cut_unavailable")
            self.assertFalse(denied["provenance"])
            source.assert_not_called()

    def test_comparison_receipts_keep_side_specific_denominators_and_coverage(self):
        december = month("2025-12", player(7, [appearance(1, 4, rating=8), appearance(2)]),
                        player(8, [appearance(1, 3), appearance(2, 2)]))
        native = report(december) | {"snapshotCareerDate": "2026-01-07"}
        selected = {"product": "comparison", "month": "2025-12", "player_id": 7, "other_player_id": 8,
                    "foundation": "passes", "source": "matchStats", "unit": "per90"}
        with patch("atlas.monthly_reports.build_season_report", return_value=native):
            page = self.page(**selected)
            values = collect_domain_facts(page["data"]["items"])
            self.assertEqual(values["collective:summary"]["coverage"], "partial")
            metric = values["collective:passes"]
            self.assertEqual((metric["coverage"], metric["unit"]), ("partial", "per90"))
            self.assertEqual(metric["denominator"], {"left": {"games": 1, "minutes": 90.},
                                                      "right": {"games": 2, "minutes": 180.}})
            self.assertEqual([metric["value"][side]["rate"]["coveragePct"] for side in ("left", "right")], [50., 100.])
            proof = {"tool": "get_sporting_report", "item_id": metric["item_id"], "reference_id": metric["reference_id"],
                     "data_revision": page["context"]["data_revision"],
                     "query_parameters": page["context"]["query_parameters"]}
            self.assertTrue(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])
            self.assertFalse(self.api.call("get_data_provenance", proof | {"reference_id": "0" * 64},
                                           Event())["data"]["verified"])
