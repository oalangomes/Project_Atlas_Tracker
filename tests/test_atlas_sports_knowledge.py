from contextlib import closing
from dataclasses import replace
from hashlib import file_digest
import io
import json
import sqlite3
from threading import Event
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator

from atlas.commission import _commission_metrics
from atlas.intelligence_products import _Products, build_products
from atlas.media_sources import MediaSourceMixin
from atlas.monthly_report_api import compact_report, markdown_download, report_period
from atlas.monthly_reports import build_season_report
from atlas.player_attribute_markdown import attribute_markdown_download
from atlas.player_attribute_reports import build_attribute_report
from atlas.rotation_analysis import initial_starters
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_recovery_rehearsal import readonly
from scripts.atlas_sports_knowledge import ReadOnlyAuthority, SportsKnowledge, TOOLS
from scripts.atlas_sports_mcp import MAX_LINE, MAX_RESPONSE, SportsTools, Stdio, ToolError, digest, encode, open_read, tool_result
from scripts.atlas_sports_readers import performance_summary, player_fixture_quality
from scripts.storage_codec_prototype import copy_all, create_variant
from scripts.storage_player_state_migration import stage
from tests import test_atlas_sports_mcp as legacy_tests


class SportsKnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = cls.sample = legacy_tests.SportsMcpTests()
        sample.setUp()
        cls.addClassCleanup(sample.doCleanups)
        with sample.db.transaction() as conn:
            cls.future = conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                                      "VALUES(?,'future',10,20)", (sample.career,)).lastrowid
            foreign = cls.foreign = conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                                                "VALUES(?,'foreign',10,20)", (sample.fixture.b1.career_id,)).lastrowid
            conn.executemany("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                is_completed,home_score,away_score,managed_team_involved,raw_json)
                VALUES(?,?,?,?,1,9,8,1,'{}')""", [(sample.cut, cls.future, "future", "2099-01-01"),
                                                   (sample.cut, foreign, "foreign", "2026-01-02")])
        root = sample.fixture.root
        sealed = root / "sealed-v2.sqlite3"
        copy_database(sample.db.path, sealed)
        static = stage(sealed, root / "v2-static")
        packed = root / "packed-v2.sqlite3"
        with readonly(sealed) as source, closing(create_variant(packed, True)) as target:
            copy_all(source, target, compressed=True)
        cls.path = install_database(root / "hybrid-v2.sqlite3", source=sealed, static=static, packed=packed).path
        cls.args = sample.args

    def open_catalog(self, **controls):
        return self.enterContext(closing(SportsKnowledge(SportsTools(self.path, "lab", self.sample.career,
                                                                     self.sample.cut, **controls))))

    def call(self, name, **args):
        value = self.api.call(name, self.args | args, Event())
        Draft202012Validator(self.api.describe(name)["outputSchema"]).validate(value)
        return value

    def setUp(self):
        self.api = self.open_catalog(immutable=True)

    def test_packet_exact_scope_and_distinct_response_errors(self):
        packet = _Products(self.api, self.args, Event())
        expected = packet.read("implicit", "get_career_context")
        self.assertEqual(packet.read("explicit", "get_career_context", mode="exact"), expected)
        for field, value, code in (("query_parameters", {}, "invalid_response"),
                                   ("data_revision", "0" * 64, "revision_changed")):
            page = self.api.call("get_career_context", self.args, Event())
            page["context"][field] = value
            with patch.object(self.api, "call", return_value=page), self.assertRaisesRegex(ToolError, code):
                packet.read("wrong", "get_career_context")
            self.assertNotIn("wrong", packet.evidence)

    def test_player_union_counts_fixtures_and_keeps_club_coverage_separate(self):
        rows = []
        for fixture, history, matchstats in ((1, True, True), (2, True, False), (3, False, True)):
            rows.append(({"fixtureId": fixture, "minutes": 90, "rating": 7.5,
                          "detail": {"minutes_played": 90, "game_rating": 7.5} if matchstats else None,
                          "historyMinutes": 90 if history else None, "historyRating": 7.5 if history else None},
                         {"history": history or None, "matchstats": matchstats or None}))
        summary, denominator = performance_summary(rows, 5)
        quality = player_fixture_quality(denominator)
        self.assertEqual(quality["player_fixture_counts"], {"eligible_managed_fixtures_in_query": 5,
                         "player_fixtures_in_history_or_complete_matchstats": 3,
                         "player_fixtures_in_snapshot_history": 2,
                         "player_fixtures_in_complete_matchstats": 2})
        self.assertEqual(quality["observed_fixtures"], 3)
        self.assertNotIn("player_fixture_counts", denominator)
        self.assertEqual(summary["snapshot_history"]["minutes"], 180)
        team = self.call("get_data_quality_report")["quality"]
        self.assertEqual(team["managed_fixture_matchstats_coverage"]["fixtures_by_matchstats_state"], team["states"])
        self.assertNotIn("player_fixture_counts", team)

    def test_rates_retain_native_minutes_for_each_observed_metric(self):
        from atlas.match_stats import aggregate_detailed_stats

        details = [{"minutes_played": 60, "shots": 2, "key_passes": 1},
                   {"minutes_played": 30, "shots": 0}]
        rows = [({"fixtureId": i, "minutes": d["minutes_played"], "detail": d},
                 {"history": None, "matchstats": {"export": 1}}) for i, d in enumerate(details)]
        native = aggregate_detailed_stats(details, precise=True)
        self.assertNotIn("pairedMinutes", native)
        rates = performance_summary(rows, 2)[0]["matchstats"]["per90"]
        self.assertEqual(rates["shots_per90"], {"minutes": 90, "value": native["shots_per90"]})
        self.assertEqual(rates["key_passes_per90"], {"minutes": 60, "value": native["key_passes_per90"]})

    def test_exact_active_scope_and_future_only_schedule(self):
        ctx = self.api.call("get_career_context", {"workspace": "lab", "career_id": self.sample.career}, Event())
        self.assertEqual(ctx["context"]["data_revision"], self.call("get_career_context")["context"]["data_revision"])
        self.assertEqual(self.call("get_career_context", workspace="elsewhere")["error"]["code"], "scope_denied")
        self.assertEqual(self.call("get_career_context", snapshot_id=self.sample.fixture.b1.database_snapshot_id)
                         ["error"]["code"], "cut_unavailable")
        scheduled = self.call("list_matches", from_date="2099-01-01", through_date="2099-01-01")["data"]["items"]
        self.assertEqual([(r["value"]["fixture_id"], r["value"]["fixture_state"], r["value"]["home_score"])
                          for r in scheduled], [(self.future, "scheduled", None)])
        self.assertEqual(self.call("get_match_statistics", fixture_id=self.future)["status"], "unavailable")
        self.assertEqual(self.call("get_match_details", fixture_id=self.foreign)["error"]["code"], "entity_not_found")
        self.assertEqual(self.call("get_team_performance", through_date="2099-01-01")["error"]["code"], "invalid_period")
        comparison = self.call("get_team_performance", team_id=10, other_team_id=20,
                               from_date="2026-01-02", through_date="2026-01-02")
        self.assertEqual([row["value"]["team_id"] for row in comparison["data"]["items"]], [10, 20])
        self.assertEqual(comparison["quality"]["observed_delta_right_minus_left"]["goals_for"], -1)

    def test_native_player_analysis_matches_reports_and_revalidates(self):
        commission = self.call("get_player_analysis", player_id=7)
        monthly = self.call("get_player_analysis", player_id=7, section="monthly")
        with closing(open_read(self.path, Event(), immutable=True)) as conn:
            _, native, _ = _commission_metrics(conn, self.args["career_id"], self.args["snapshot_id"], persist=False)
            season = build_season_report(conn, self.args["career_id"], self.args["season_index"], self.args["snapshot_id"])
        item, = commission["data"]["items"]
        self.assertEqual(item["value"]["player"], next(row for row in native["players"] if row["player_ea_id"] == 7))
        item, = monthly["data"]["items"]
        native_months = {m["month"]: next((row for row in m["players"] if row["playerEaId"] == 7), None)
                         for m in season["months"]}
        self.assertTrue(item["value"]["months"])
        for row in item["value"]["months"]:
            original = native_months[row["month"]]
            self.assertEqual((row["averageRating"], row["per90"]), (original["averageRating"], original["per90"]))
            self.assertEqual([f["fixtureId"] for f in row["superiorOpponents"]],
                             [f["fixtureId"] for f in original["superiorOpponents"]])
        for response in (commission, monthly):
            ref, = response["provenance"]
            context = response["context"]
            proof = {"tool": "get_player_analysis", "item_id": ref["item_id"], "reference_id": ref["reference_id"],
                     "data_revision": context["data_revision"], "query_parameters": context["query_parameters"]}
            answer = self.api.call("get_data_provenance", proof, Event())
            self.assertTrue(answer["data"]["verified"])
            self.assertEqual(answer["provenance"], [ref])

    def test_preferred_side_and_weak_foot_have_independent_sources(self):
        with patch("scripts.atlas_sports_readers.profile_row",
                   return_value={"preferred_foot_id": 1, "raw_json": '{"weak_foot":"5"}'}):
            feet = self.call("get_player_profile", section="feet", player_id=7)
            value = feet["data"]["items"][0]["value"]
            self.assertEqual((value["preferred_foot_id"], value["weak_foot"]), (1, 5))
        with patch("scripts.atlas_sports_readers.profile_row",
                   return_value={"preferred_foot_id": 1, "raw_json": "{}"}):
            feet = self.call("get_player_profile", section="feet", player_id=7)
            self.assertEqual(feet["status"], "partial")
            self.assertIsNone(feet["data"]["items"][0]["value"]["weak_foot"])

    def test_rate_catalog_scope_and_long_player_history(self):
        from scripts.atlas_sports_reports import _player_rows
        tool = "get_sporting_report"
        catalog = self.call(tool, report="performance", section="catalog")["data"]["items"][0]["value"]
        self.assertIn("rates", catalog["sections"])
        self.assertIn("ground_passes_completed", catalog["rateFields"]["passes"])
        for report, section in (("attributes", "rates"), ("performance", "summary")):
            result = self.call(tool, report=report, section=section, foundation="passes")
            self.assertEqual(result["error"]["code"], "invalid_arguments")
        fixtures = [{"fixtureId": i, "opponent": "a" * 400} for i in range(70)]
        player = {"playerEaId": 7, "statistics": {"fixtures": fixtures, "appearances": 70}}
        head, *parts = _player_rows("players", 7, player, {})
        self.assertEqual(head[2]["statistics"]["fixtureParts"], [f"{group}:{key}" for group, key, _, _ in parts])
        self.assertEqual([f for _, _, row, _ in parts for f in row["fixtures"]], fixtures)
        self.assertEqual(player["statistics"]["fixtures"], fixtures)

    def test_native_report_pages_match_monthly_api_and_revalidate(self):
        name = "get_sporting_report"
        query = dict(report="performance", month="2026-01")
        catalog = self.call(name, report="performance", section="catalog")
        self.assertEqual(catalog["quality"]["partial_months"], ["2026-01"])
        with closing(open_read(self.path, Event(), immutable=True)) as conn:
            season = build_season_report(conn, self.sample.career, 1, self.sample.cut)
        screen = compact_report(report_period(season, "2026-01", "2026-01", compare_previous_month=True))
        self.assertEqual(screen["fixtureCount"], 1)  # Neither the foreign fixture nor the future result.
        revision = catalog["context"]["data_revision"]
        for section in ("full", "markdown"):
            rows = {}
            params = dict(**query, section=section, expected_revision=revision, limit=1)
            while True:
                page = self.call(name, **params)
                self.assertEqual(page["status"], "partial")
                self.assertLessEqual(len(encode(tool_result(page))), MAX_RESPONSE)
                item, = page["data"]["items"]
                self.assertNotIn(item["item_id"], rows)
                rows[item["item_id"]] = item["value"]
                cursor = page["data"]["next_cursor"]
                if not cursor:
                    break
                params["cursor"] = cursor
            self.assertGreater(len(rows), 1)
            if section == "full":
                self.assertEqual(rows["summary:team"]["fixtureCount"], screen["fixtureCount"])
                self.assertEqual(rows[f"matches:{self.sample.match}"], screen["months"][0]["matches"][0])
                self.assertEqual(rows["player_months:7:2026-01"]["statistics"], screen["playerStatistics"][7])
            else:
                self.assertEqual("".join(r["content"] for r in rows.values()), markdown_download(season, query["month"])["content"])
            ref, = page["provenance"]
            proof = dict(tool=name, item_id=ref["item_id"], reference_id=ref["reference_id"],
                         data_revision=revision, query_parameters=page["context"]["query_parameters"])
            self.assertTrue(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])
            proof["query_parameters"] = proof["query_parameters"] | {"month": "2025-12"}
            self.assertFalse(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])

    def test_attribute_report_permissions_apply_to_text_structured_data_and_cache(self):
        name = "get_sporting_report"
        params = dict(report="attributes", scope="professional", month="2026-01")
        with closing(open_read(self.path, Event(), immutable=True)) as conn:
            native = build_attribute_report(conn, self.sample.career, 1, self.sample.cut, month="2026-01")
        with closing(SportsKnowledge(self.api.legacy, private_fields=True)) as private:
            for section in ("players", "markdown"):
                query = params | {"section": section}
                public = self.call(name, **query)
                self.assertEqual(public["quality"]["contracts"], "withheld")
                authorized = private.call(name, self.args | query, Event())
                value = authorized["data"]["items"][0]["value"]
                if section == "players":
                    self.assertEqual(value["contract"], native["players"][0]["contract"])
                    self.assertNotIn("contract", public["data"]["items"][0]["value"])
                else:
                    self.assertIsNone(authorized["data"]["next_cursor"])
                    self.assertEqual("".join(i["value"]["content"] for i in authorized["data"]["items"]),
                                     attribute_markdown_download(native)["content"])
                    self.assertNotIn("### Contrato", "".join(i["value"]["content"] for i in public["data"]["items"]))
        self.assertNotIn(name, self.open_catalog(immutable=True, player=7).tool_names)
        self.assertEqual(self.call(name, **params, section="players", player_id=99)["status"], "empty")
        self.assertEqual(self.call(name, **params, query="no such player", section="players")["status"], "empty")

    def test_report_rejects_invalid_combinations_and_cursor_reuse(self):
        name = "get_sporting_report"
        for extra in ({"month": "2026-13"}, {"month": "2026-01", "semester": 1}, {"start_month": "2026-01"},
                      {"scope": "season"}, {"player_id": 7}, {"semester": 3}, {"private_fields": True},
                      {"start_month": "2026-01", "end_month": "2025-07"},
                      {"start_month": "2025-07", "end_month": "2025-08",
                       "other_start_month": "2025-10", "other_end_month": "2025-11"}):
            with self.subTest(extra=extra):
                self.assertEqual(self.call(name, report="performance", **extra)["status"], "error")
        self.assertEqual(self.call(name, report="attributes", section="matches")["status"], "error")
        page = self.call(name, report="performance", section="full", limit=1)
        wrong = self.call(name, report="attributes", section="full", cursor=page["data"]["next_cursor"])
        self.assertEqual(wrong["error"]["code"], "invalid_cursor")

    def test_page_revision_zero_and_verifiable_filtered_reference(self):
        page = self.call("get_match_statistics", fixture_id=self.sample.match, limit=1)
        next_page = self.call("get_match_statistics", fixture_id=self.sample.match, cursor=page["data"]["next_cursor"])
        first, second = (p["data"]["items"][0]["value"]["metrics"] for p in (page, next_page))
        self.assertEqual(first["passes"], 0)
        self.assertNotIn("passes", second)
        proof = {k: page["provenance"][0][k] for k in ("item_id", "reference_id")} | {
            "tool": "get_match_statistics", "data_revision": page["context"]["data_revision"],
            "query_parameters": page["context"]["query_parameters"],
        }
        self.assertTrue(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])
        changed = proof | {"query_parameters": proof["query_parameters"] | {"fixture_id": self.future}}
        self.assertFalse(self.api.call("get_data_provenance", changed, Event())["data"]["verified"])
        self.assertEqual(self.call("get_match_statistics", fixture_id=self.sample.match, limit=51)["error"]["code"],
                         "invalid_arguments")
        self.assertEqual(self.call("get_match_statistics", fixture_id=self.sample.match, expected_revision="0" * 64)
                         ["error"]["code"], "revision_changed")

    def test_evolution_revisions_bind_code_and_policy_without_changing_v1(self):
        tool = "get_match_statistics"
        params = {"fixture_id": self.sample.match, "limit": 1}
        original = self.api.call("career_context", self.args, Event())
        with patch("scripts.atlas_sports_knowledge.runtime_build", return_value="loaded-a"):
            page = self.call(tool, **params)
            proof = {k: page["provenance"][0][k] for k in ("item_id", "reference_id")} | {
                "tool": tool, "data_revision": page["context"]["data_revision"],
                "query_parameters": page["context"]["query_parameters"],
            }
            cursor = params | {"cursor": page["data"]["next_cursor"]}
            self.assertTrue(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])
            self.assertEqual(self.call(tool, **cursor)["status"], "ok")
            with closing(open_read(self.path, Event(), immutable=True)) as conn:
                cut = self.api.legacy._scope(conn, self.args)
                old_token = digest(["2.0", self.args["workspace"], self.args["career_id"], None, cut["id"],
                                    cut["content_hash"], cut["import_sequence"], self.api._witness()])
            self.assertEqual(self.call(tool, **params, expected_revision=old_token)["error"]["code"], "revision_changed")
            with patch.object(self.api, "_read_policy", return_value="changed-policy"):
                self.assertEqual(self.api.call("get_data_provenance", proof, Event())["error"]["code"], "revision_changed")
                self.assertIn(self.call(tool, **cursor)["error"]["code"], ("invalid_cursor", "revision_changed"))
        with patch("scripts.atlas_sports_knowledge.runtime_build", return_value="loaded-b"):
            self.assertEqual(self.api.call("get_data_provenance", proof, Event())["error"]["code"], "revision_changed")
            self.assertIn(self.call(tool, **cursor)["error"]["code"], ("invalid_cursor", "revision_changed"))
            self.assertEqual(self.api.call("career_context", self.args, Event()), original)

    def test_evicted_manifest_during_lazy_read_rejects_evolution_page(self):
        with patch("scripts.atlas_sports_knowledge.runtime_build", side_effect=["loaded", None]):
            self.assertEqual(self.call("get_career_context")["error"]["code"], "revision_changed")

    def test_host_only_private_and_player_scope(self):
        self.assertNotIn("get_player_financial_profile", self.api.tool_names)
        with closing(SportsKnowledge(self.api.legacy, private_fields=True)) as private:
            self.assertIn("get_player_financial_profile", private.tool_names)
        bound = self.open_catalog(immutable=True, player=7)
        self.assertIn("player_dossier", bound.tool_names)
        self.assertIn("get_player_analysis", bound.tool_names)
        self.assertEqual(bound.call("get_player_analysis", self.args | {"player_id": 999}, Event())["error"]["code"],
                         "scope_denied")
        self.assertNotIn("get_current_squad", bound.tool_names)
        self.assertNotIn("compare_players", bound.tool_names)
        self.assertEqual(bound.call("get_player_profile", self.args | {"player_id": 999}, Event())["error"]["code"],
                         "scope_denied")
        self.assertEqual(self.call("search_players", query="' OR 1=1 --")["status"], "empty")
        flat = SportsTools(self.sample.db.path, "lab", self.sample.career, self.sample.cut, immutable=True)
        with self.assertRaisesRegex(ToolError, "layout_h_required"):
            SportsKnowledge(flat)

    def test_department_uses_guarded_evolution_products_for_all_agents(self):
        for agent in ("player", "scout", "match", "squad", "director", "tactical", "commission"):
            with self.subTest(agent=agent):
                request = {"agent": agent, "player_id": 7, "fixture_id": self.sample.match}
                product = build_products(self.path, self.args, request, Event())
                evidence = product["evidence"]
                facts = product["facts"]
                self.assertEqual({k for page in evidence.values() for k in page.get("facts", [])}, facts.keys())
                self.assertEqual(len({p["context"]["data_revision"] for p in evidence.values()}), 1)
                for page in evidence.values():
                    self.assertFalse(page["tool"] in ("get_player_financial_profile", "get_squad_financial_summary"))
                    self.assertEqual(page["context"]["snapshot_id"], self.args["snapshot_id"])
                    self.assertEqual(len(page["items"]), len(page["provenance"]))
                if agent in ("player", "scout"):
                    self.assertEqual(product["identity"], evidence["perfil"]["items"][0]["value"]["identity"]["key"])
                    self.assertNotIn("metrics", facts["comissao"]["dados"])
                    self.assertIn("adequacao", facts)
                elif agent == "match":
                    self.assertEqual(facts["partida"]["dados"]["home_score"], 1)
                    self.assertEqual(facts["matchstats"]["dados"][0]["stats"]["passes"], 0)
                else:
                    self.assertIn("rotation_continuity", facts)
                    if agent in ("squad", "director"):
                        self.assertIn("planejamento", facts)
                    if agent == "tactical":
                        self.assertIn("taticas", evidence)
                        self.assertNotIn("preset_0", facts)

    def test_department_scope_cancellation_and_missing_receipts(self):
        with self.assertRaisesRegex(ToolError, "fixture_unavailable"):
            build_products(self.path, self.args, {"agent": "match", "fixture_id": self.future}, Event())
        with self.assertRaisesRegex(ToolError, "cut_unavailable"):
            build_products(self.path, self.args | {"season_index": 22}, {"agent": "director"}, Event())
        cancelled = Event()
        cancelled.set()
        with self.assertRaisesRegex(ToolError, "cancelled"):
            build_products(self.path, self.args, {"agent": "squad"}, cancelled)
        bad = self.call("get_career_context")
        bad["data"]["items"][0]["value"]["managed_team_name"] = "tampered"
        with patch.object(SportsKnowledge, "call", return_value=bad), self.assertRaisesRegex(ToolError, "invalid_reference"):
            build_products(self.path, self.args, {"agent": "squad"}, Event())
        for section in ("team_identity", "planning", "tactics", "commission", "pools", "sectors"):
            self.assertEqual(self.call("get_current_squad", team_id=20, section=section)["error"]["code"],
                             "scope_denied")

    def test_starters_require_complete_unique_slots(self):
        rows = [{"stats_json": json.dumps({"array_index": slot}), "player_ea_id": slot + 100}
                for slot in range(13)]
        self.assertIsNone(initial_starters(rows[1:]))
        self.assertIsNone(initial_starters(rows + [rows[0]]))
        self.assertEqual(initial_starters(rows), set(range(100, 111)))

    def test_mutable_source_requires_published_h_and_detects_revision_and_epoch(self):
        directory = self.sample.fixture.root / "authority-v2"
        directory.mkdir()
        profile = directory / "profile"
        profile.mkdir()
        copy = directory / "active.sqlite3"
        copy_database(self.path, copy)
        authority = Authority(directory)
        generation = authority.initialize(copy, workspace_id="lab", representation="H")
        (profile / "storage-authority.json").write_text(json.dumps({"workspaceId": "lab", "directory": str(directory)}),
                                                        encoding="utf-8")
        published = ReadOnlyAuthority.for_workspace(profile, "lab")
        tools = SportsTools(copy, "lab", self.sample.career, self.sample.cut)
        with self.assertRaisesRegex(ToolError, "authority_required"):
            SportsKnowledge(tools)
        with closing(SportsKnowledge(tools, authority=published)) as catalog:
            for versions, code in [([2, 3, 4], "revision_unstable"), ([2, 3, 3], "revision_changed"),
                                   ([2, 2, 3, 3], "revision_changed")]:
                with patch.object(catalog, "_data_version", side_effect=versions):
                    failed = catalog.call("get_career_context", self.args, Event())
                    self.assertEqual(failed["error"], {"code": code, "retryable": True})
                    self.assertIsNone(failed["data"])
            before = catalog.call("get_career_context", self.args, Event())["context"]
            self.assertEqual(before["epoch"], generation.epoch)
            identity = before["read_identity"]
            self.assertEqual(identity["contract"], 1)
            self.assertIsNotNone(identity["policy"])
            self.assertIsNotNone(identity["scope"])
            self.assertIsNotNone(identity["data"])
            self.assertIsNone(identity["build"])
            media = MediaSourceMixin()
            media.database = authority.database(generation)
            with patch.object(media.database, "transaction", side_effect=AssertionError("empty write")):
                self.assertEqual(media.reconcile_assignments()["checked"], 0)
            pinned = self.args | {"expected_revision": before["data_revision"]}
            self.assertEqual(catalog.call("get_career_context", pinned, Event())["status"], "ok")
            query = self.args | {"report": "performance", "section": "full", "limit": 1}
            page = catalog.call("get_sporting_report", query, Event())
            Draft202012Validator(catalog.describe("get_sporting_report")["outputSchema"]).validate(page)
            self.assertRegex(page["context"]["read_identity"]["data"], r"^[0-9a-f]{64}$")
            cursor = page["data"]["next_cursor"]
            self.assertTrue(cursor)
            with authority.database(generation).transaction() as conn:
                conn.execute("INSERT INTO app_meta VALUES('sports_mcp_control_revision','changed')")
            rejected = catalog.call("get_career_context", self.args | {"expected_revision": before["data_revision"]}, Event())
            self.assertEqual(rejected["error"]["code"], "revision_changed")
            for constraint in ({"cursor": cursor}, {"expected_revision": before["data_revision"]}):
                result = catalog.call("get_sporting_report", query | constraint, Event())
                self.assertEqual(result["error"]["code"], "revision_changed")
            with patch.object(published, "current", return_value=type(generation)(2, "H", copy)):
                self.assertEqual(catalog.call("get_career_context", self.args, Event())["error"]["code"], "generation_changed")

    def test_media_reconciliation_only_writes_real_changes(self):
        media = MediaSourceMixin()
        sample = legacy_tests.SportsMcpTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        media.database = sample.db
        with media.database.transaction() as conn:
            conn.execute("""INSERT INTO media_assets(media_type,source_path,original_name,source_hash,status,
                processing_state,imported_at,updated_at) VALUES ('other','a','a','a','unknown','not_required','a','a')""")
        with patch.object(media, "_entity_id_sets", return_value=(set(),) * 6), \
                patch.object(media, "_recognize", return_value={}), \
                patch.object(media, "_classify", return_value=("unknown", None, None, "other")) as classify, \
                patch.object(media.database, "transaction", wraps=media.database.transaction) as write:
            self.assertEqual(media.reconcile_assignments(),
                             dict(checked=1, changed=0, assigned=0, stillUnresolved=1))
            write.assert_not_called()
            classify.return_value = ("unknown", "missing", None, "other")
            self.assertEqual(media.reconcile_assignments()["changed"], 1)
            self.assertEqual(media.reconcile_assignments()["changed"], 0)
            write.assert_called_once()

    def test_no_write_cancel_and_time_budget(self):
        with self.path.open("rb") as stream:
            before = file_digest(stream, "sha256").digest()
        self.call("get_data_quality_report")
        with closing(open_read(self.path, Event(), immutable=True)) as conn:
            with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized"):
                conn.execute("DELETE FROM snapshots")
        cancelled = Event()
        cancelled.set()
        self.assertEqual(self.api.call("get_career_context", self.args, cancelled)["error"]["code"], "cancelled")
        def slow_reader(_legacy, conn, _cut, _args, _offset, _size):
            conn.execute("""WITH RECURSIVE sequence(i) AS (VALUES(1) UNION ALL
                SELECT i+1 FROM sequence WHERE i<10000) SELECT sum(i) FROM sequence""").fetchone()
            raise AssertionError("SQLite did not interrupt the expensive query")

        slow = replace(TOOLS["get_data_quality_report"], reader=slow_reader)
        with patch.dict(TOOLS, {"get_data_quality_report": slow}):
            with patch("scripts.atlas_sports_mcp.time.monotonic", side_effect=[0, 21]):
                response = self.api.call("get_data_quality_report", self.args, Event())
        self.assertEqual(response["error"]["code"], "budget_exceeded")
        with self.path.open("rb") as stream:
            self.assertEqual(file_digest(stream, "sha256").digest(), before)

    def test_size_budget_returns_a_cursor_or_safe_error(self):
        name = "get_match_statistics"
        full = self.call(name, fixture_id=self.sample.match)
        self.assertEqual(len(full["data"]["items"]), 2)
        with patch("scripts.atlas_sports_knowledge.MAX_RESPONSE", len(encode(tool_result(full))) - 1):
            limited = self.call(name, fixture_id=self.sample.match)
        self.assertEqual(len(limited["data"]["items"]), 1)
        self.assertTrue(limited["data"]["next_cursor"])
        with patch("scripts.atlas_sports_knowledge.MAX_RESPONSE", 100):
            self.assertEqual(self.call(name, fixture_id=self.sample.match)["error"]["code"], "payload_too_large")

    def test_transport_pages_using_escaped_request_id_and_full_wire_size(self):
        name = "get_match_statistics"
        args = self.args | {"fixture_id": self.sample.match}
        request_id = "⚽" * 128
        output = io.BytesIO()
        transport = Stdio(self.api, output, self.api.tool_names)
        read_page = self.api._read
        padding = ""

        def padded_page(*args):
            rows, quality, warnings = read_page(*args)
            first, second = rows
            second = second | {"value": second["value"] | {"wire_padding": padding}}
            return [first, second], quality, warnings

        with patch.object(self.api, "_read", side_effect=padded_page):
            full = self.call(name, fixture_id=self.sample.match)
            wrapped = tool_result(full)
            size = len(encode({"jsonrpc": "2.0", "id": 1, "result": wrapped}) + b"\n")
            # Each padding character appears in both MCP representations.
            padding = "x" * ((MAX_RESPONSE - size) // 2)
            transport.run_call(1, name, args, Event())
            transport.run_call(request_id, name, args, Event())
        short_line, line = output.getvalue().splitlines(keepends=True)
        self.assertIn(len(short_line), {MAX_RESPONSE, MAX_RESPONSE - 1})
        self.assertEqual(len(json.loads(short_line)["result"]["structuredContent"]["data"]["items"]), 2)
        self.assertLessEqual(len(line), MAX_RESPONSE)
        reply = json.loads(line)
        self.assertEqual(reply["id"], request_id)
        result = reply["result"]
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        data = result["structuredContent"]["data"]
        self.assertEqual(len(data["items"]), 1)
        self.assertTrue(data["next_cursor"])

    def test_private_tool_list_pages_within_the_wire_budget(self):
        with closing(SportsKnowledge(self.api.legacy, private_fields=True)) as private:
            output = io.BytesIO()
            transport = Stdio(private, output, private.tool_names)
            transport.message({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                               "params": {"protocolVersion": "2025-11-25"}})
            transport.message({"jsonrpc": "2.0", "method": "notifications/initialized"})
            request = {"jsonrpc": "2.0", "id": "⚽" * 128, "method": "tools/list"}
            descriptors, params = [], {}
            for _ in private.tool_names:
                transport.message(request | {"params": params})
                line = output.getvalue().splitlines(keepends=True)[-1]
                self.assertLessEqual(len(line), MAX_RESPONSE)
                page = json.loads(line)["result"]
                descriptors.extend(page["tools"])
                if "nextCursor" not in page:
                    break
                params = {"cursor": page["nextCursor"]}
            self.assertTrue(params)
            self.assertEqual(len(descriptors), 37)
            self.assertEqual(descriptors, [private.describe(name) for name in private.tool_names])
            for invalid in ("invalid", []):
                transport.message(request | {"params": {"cursor": invalid}})
                error = json.loads(output.getvalue().splitlines()[-1])["error"]
                self.assertEqual(error["code"], -32602)

    def test_transport_rejects_oversized_input_and_a_second_active_call(self):
        output = io.BytesIO()
        transport = Stdio(self.api, output, self.api.tool_names)
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        transport.serve(io.BytesIO(b" " * (MAX_LINE + 1) + b"\n" + encode(ping) + b"\n"))
        rejected, ordinary = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(rejected["error"]["code"], -32600)
        self.assertEqual(ordinary["result"], {})
        transport.message({"jsonrpc": "2.0", "method": "initialize", "id": 2,
                           "params": {"protocolVersion": "2025-11-25"}})
        transport.message({"jsonrpc": "2.0", "method": "notifications/initialized"})
        started, release = Event(), Event()
        original = self.api.call

        def blocking_call(*args, **kwargs):
            started.set()
            if not release.wait(3):
                raise RuntimeError("The test did not release the first call")
            return original(*args, **kwargs)

        request = {"jsonrpc": "2.0", "method": "tools/call", "id": 3,
                   "params": {"name": "get_career_context", "arguments": self.args}}
        with patch.object(self.api, "call", side_effect=blocking_call):
            transport.message(request)
            thread = transport.pending[2]
            try:
                self.assertTrue(started.wait(3))
                transport.message(request | {"id": 4})
            finally:
                release.set()
                thread.join(timeout=3)
        replies = {reply["id"]: reply for reply in map(json.loads, output.getvalue().splitlines())}
        self.assertEqual(replies[4]["error"]["code"], -32000)
        self.assertFalse(replies[3]["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
