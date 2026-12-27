"""Parity through the real report adapters, with independent fixture expectations."""
import sqlite3
import tempfile
import unittest
from contextlib import closing, nullcontext
from copy import deepcopy
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from atlas.club_names import ClubNameService
from atlas.report_rates import rate_record
from atlas.server_http import ApiHandler
from atlas.settings import SettingsService
from scripts.atlas_cycle6_hybrid import HybridDatabase
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from scripts.atlas_sports_reports import read_report
from tests import test_atlas_sports_knowledge as knowledge
from tests.test_monthly_report_api import sample_report
from tests.test_player_attribute_reports import sample_database


def handler_at(path, **settings):
    handler = ApiHandler.__new__(ApiHandler)
    handler.server = SimpleNamespace(state=SimpleNamespace(
        database=SimpleNamespace(path=path, read_only=nullcontext),
        settings=SimpleNamespace(get=lambda *, migrate: {"hideWomensFootball": False}),
        club_names=SimpleNamespace(mapping=lambda _: {}), player_finance=None, **settings))
    handler._json = Mock()
    return handler


def http(handler, career, snapshot, route="", **filters):
    path = f"/api/careers/{career}/sporting-reports{route}"
    args = dict(season_index=1, snapshot_id=snapshot) | filters
    handler.path = f"{path}?{urlencode(args)}"
    handler._api_get(path, {k: [str(v)] for k, v in args.items()})
    return handler._json.call_args.args[0]


class ReportParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Existing deterministic checkpoints, built exclusively from test fixtures.
        fixture = knowledge.SportsKnowledgeTests
        fixture.setUpClass()
        cls.addClassCleanup(fixture.doClassCleanups)
        cls.path, cls.args = fixture.path, fixture.args

    def setUp(self):
        self.handler = handler_at(self.path)
        self.api = self.enterContext(closing(SportsKnowledge(SportsTools(
            self.path, "lab", self.args["career_id"], self.args["snapshot_id"], immutable=True))))

    def screen(self, route="", **filters):
        return http(self.handler, self.args["career_id"], self.args["snapshot_id"], route, **filters)

    def pages(self, limit=50, api=None, **filters):
        api = api or self.api
        args = self.args | {"limit": limit} | filters
        rows, refs = {}, {}
        while True:
            page = api.call("get_sporting_report", args, Event())
            self.assertIn(page["status"], {"ok", "partial", "empty"}, page)
            for row, ref in zip(page["data"]["items"], page["provenance"], strict=True):
                self.assertNotIn(row["item_id"], rows)
                rows[row["item_id"]] = row["value"]
                refs[row["item_id"]] = ref["reference_id"]
            cursor = page["data"]["next_cursor"]
            if cursor is None:
                return rows, refs
            args["cursor"] = cursor

    def check_pass_sample(self, rates):
        self.assertEqual(rates["games"], 3)
        self.assertEqual(rates["minutes"], 277)
        self.assertEqual(rates["total"], 34)
        self.assertAlmostEqual(rates["perMinute"], 34 / 277)
        self.assertAlmostEqual(rates["per90"], 3060 / 277)
        self.assertAlmostEqual(rates["perGame"], 34 / 3)
        self.assertEqual(rates["coveragePct"], 75)

    def test_month_rates(self):
        season = sample_report()
        season.update(snapshotId=self.args["snapshot_id"], snapshotCareerDate="2026-01-07")
        month = season["months"][0]
        month.update(month="2026-01", exports=3, rosterChanges={"added": [7], "removed": []})
        player = month["players"][0]
        player.update(overall=64, comparison={"overallDelta": 2})
        player["appearances"] = []
        month["matches"] = []
        for i, (minutes, rating, passes) in enumerate(zip((90, 97, 90, 35), (6, 7, 8.5, 9.5), (0, 12, 22, None))):
            strength = {"own": {"average": 64 + i, "known": 1, "played": 1},
                        "opponent": {"average": 69 + i, "known": 1, "played": 2}}
            game = {"fixtureId": i + 5, "date": f"2026-01-0{i+1}", "strength": strength,
                    "exportId": i + 1 if passes is not None else None}
            matchstats = {"minutes_played": minutes, "passes": passes, "shots": 1, "assists": 0,
                          "dribbles": 0, "tackles": 1, "aerial_duels_attempted": 0,
                          "fouls_committed": 0, "saves": 2} if passes is not None else None
            month["matches"].append(game)
            player["appearances"].append({**game, "minutes": minutes, "rating": rating, "detail": matchstats})
        player["appearances"][0].update(saveStats={"ground_passes_completed": 7},
                                         reconstructed={"goals": 1, "assists": 2},
                                         goalkeeperContext={
                                             "state": "single_goalkeeper", "eligibleKeeperId": 7,
                                             "keepers": [{"playerEaId": 7, "minutes": 90, "saves": 2}],
                                         })
        query = dict(report="performance", month="2026-01")
        with patch("atlas.monthly_reports.build_season_report", side_effect=lambda *_: deepcopy(season)):
            screen = self.screen(month=query["month"])
            player_stats = screen["playerStatistics"][7]
            expected_foundations = {"finalizacao", "criacao", "passes", "posse", "defesa",
                                    "duelos", "disciplina", "goleiro"}
            self.assertEqual(player_stats["regularity"]["medianRating"], 7.75)
            for threshold, expected in ((7, 75), (8, 50), (9, 25)):
                self.assertEqual(player_stats["regularity"][f"ratingAtLeast{threshold}"], expected)
            self.assertEqual(player_stats["strength"], {
                "own": 65.5, "opponent": 70.5, "gap": 5, "games": 4, "eligible": 4, "partial": 4})
            self.assertEqual(screen["months"][0]["players"][0]["overall"], 64)
            full, _ = self.pages(section="full", **query)
            self.assertEqual(full["player_months:7:2026-01"]["statistics"], player_stats)
            self.assertEqual(full["player_months:7:2026-01"]["overall"], 64)
            self.assertEqual(full["player_months:7:2026-01"]["comparison"]["overallDelta"], 2)
            self.assertIsNone(full["matches:8"]["exportId"])
            interval = {"start_month": "2026-01", "end_month": "2026-01"}
            interval_rows, _ = self.pages(report="performance", section="player_months", **interval)
            self.assertIsNone(self.screen(**interval)["months"][0]["players"][0]["comparison"])
            self.assertIsNone(interval_rows["player_months:7:2026-01"]["comparison"])

            rows, refs = self.pages(section="rates", **query)
            self.assertEqual((rows, refs), self.pages(limit=1, section="rates", **query))
            self.assertEqual({r["foundation"] for r in rows.values()}, expected_foundations)
            self.assertEqual({r["source"] for r in rows.values()}, {
                "matchStats", "careerFile", "officialDeltas", "goalkeeperContext"})
            for source in {r["source"] for r in rows.values()}:
                sourced = {key: cell for r in rows.values() if r["source"] == source
                           for key, cell in r["rates"].items()}
                self.assertEqual(sourced, player_stats[source]["rates"], source)
            for key, metric, total, minutes, games in (
                ("finalizacao:matchStats", "shots", 3, 277, 3),
                ("criacao:matchStats", "assists", 0, 277, 3),
                ("posse:matchStats", "dribbles", 0, 277, 3),
                ("defesa:matchStats", "tackles", 3, 277, 3),
                ("duelos:matchStats", "aerial_duels_attempted", 0, 277, 3),
                ("disciplina:matchStats", "fouls_committed", 0, 277, 3),
                ("goleiro:matchStats", "saves", 6, 277, 3),
                ("passes:careerFile", "ground_passes_completed", 7, 90, 1),
                ("criacao:officialDeltas", "assists", 2, 90, 1),
                ("goleiro:goalkeeperContext", "saves", 2, 90, 1),
            ):
                with self.subTest(metric=metric, key=key):
                    rate = rows[f"rates:7:{key}"]["rates"][metric]
                    self.assertEqual((rate["total"], rate["minutes"], rate["games"]), (total, minutes, games))
                    self.assertAlmostEqual(rate["per90"], total * 90 / minutes)
                    self.assertEqual(rate["coveragePct"], games * 25)
            passing = "rates:7:passes:matchStats"
            self.check_pass_sample(player_stats["matchStats"]["rates"]["passes"])
            self.check_pass_sample(rows[passing]["rates"]["passes"])

            def wrong(field, total, minutes, games, appearances):
                return rate_record(field, total, minutes + 1 if field == "passes" else minutes, games, appearances)

            with (patch("atlas.match_stats.rate_record", side_effect=wrong),
                  closing(SportsKnowledge(self.api.legacy)) as mutated_api):
                bad_http = self.screen(month=query["month"])["playerStatistics"][7]["matchStats"]["rates"]["passes"]
                bad_rows, _ = self.pages(api=mutated_api, section="rates", **query)
                bad_mcp = bad_rows[passing]["rates"]["passes"]
            self.assertEqual(bad_http, bad_mcp)
            for bad in (bad_http, bad_mcp):
                with self.assertRaises(AssertionError):
                    self.check_pass_sample(bad)

    def test_inclusive_union_and_civil_semester(self):
        union = dict(start_month="2025-12", end_month="2026-01",
                     other_start_month="2025-11", other_end_month="2025-12")
        screen = self.screen(**union)
        rows, _ = self.pages(report="performance", section="matches", **union)
        self.assertEqual(screen["period"]["startMonth"], "2025-11")
        self.assertEqual(screen["period"]["endMonth"], "2026-01")
        self.assertEqual(list(rows.values()), [g for m in screen["months"] for g in m["matches"]])
        with self.assertRaisesRegex(ValueError, "[Oo]verlap"):
            self.screen(**(union | {"other_end_month": "2025-11"}))
        disjoint = union | {"other_end_month": "2025-11"}
        denied = self.api.call("get_sporting_report", self.args | {"report": "performance"} | disjoint, Event())
        self.assertEqual(denied["error"]["code"], "invalid_period")
        for semester in (1, 2):
            screen = self.screen("/semester", semester=semester)
            rows, _ = self.pages(report="performance", section="full", semester=semester)
            if screen["includedMonths"]:
                self.assertEqual({k: rows["summary:team"][k] for k in screen if k != "players"},
                                 {k: v for k, v in screen.items() if k != "players"})
                self.assertEqual([v for k, v in rows.items() if k.startswith("players:")], screen["players"])
            else:
                self.assertEqual(rows, {})

    def test_markdown_fragments_preserve_month_and_interval(self):
        for filters in ({"month": "2026-01"}, {"start_month": "2026-01", "end_month": "2026-01"}):
            with self.subTest(filters=filters):
                screen = self.screen(format="markdown", **filters)
                query = dict(report="performance", section="markdown") | filters
                rows, refs = self.pages(**query)
                self.assertEqual((rows, refs), self.pages(limit=1, **query))
                self.assertGreater(len(rows), 1)
                self.assertEqual("".join(r["content"] for r in rows.values()), screen["content"])
                self.assertEqual({r["fileName"] for r in rows.values()}, {screen["fileName"]})
                name = "atlas-2026-01" if "month" in filters else "atlas-2026-01_a_2026-01"
                self.assertTrue(screen["fileName"].startswith(name + "-snapshot"))

    def test_attribute_languages_receipts_and_private_scope(self):
        name = "get_sporting_report"
        attrs = {"report": "attributes", "section": "markdown", "scope": "professional"}
        private = self.enterContext(closing(SportsKnowledge(self.api.legacy, private_fields=True)))
        for language, title in (("pt-BR", "Contrato atual"), ("en-GB", "Current contract"), ("es-ES", "Contrato actual")):
            with self.subTest(language=language):
                query = attrs | {"language": language}
                export = self.screen("/attributes", view="snapshot", format="markdown", language=language)
                rows, refs = self.pages(**query)
                self.assertEqual((rows, refs), self.pages(limit=1, **query))
                self.assertEqual(export["content"], "".join(v["content"] for v in rows.values()))
                self.assertNotIn(f"### {title}", export["content"])
                private_rows, _ = self.pages(api=private, **query)
                self.assertIn(f"### {title}", "".join(v["content"] for v in private_rows.values()))
                page = self.api.call(name, self.args | query | {"limit": 1}, Event())
                ref, = page["provenance"]
                proof = {"tool": name, "item_id": ref["item_id"], "reference_id": ref["reference_id"],
                         "data_revision": page["context"]["data_revision"],
                         "query_parameters": page["context"]["query_parameters"]}
                self.assertTrue(self.api.call("get_data_provenance", proof, Event())["data"]["verified"])
                receipt = private.call("get_data_provenance", proof, Event())
                self.assertEqual(receipt["error"]["code"], "revision_changed")
        for invalid in ({"language": "de-DE"}, {"private_fields": True}, {"section": "summary", "language": "en-GB"}):
            denied = self.api.call(name, self.args | attrs | invalid, Event())
            self.assertEqual(denied["error"]["code"], "invalid_arguments")

    def test_snapshot_presentation_disables_migration_and_database_writes(self):
        state = self.handler.state
        state.database = database = HybridDatabase(self.path)
        state.club_names = ClubNameService(database)
        state.settings = SettingsService(database)
        connect = database.connect

        def checked_connect():
            conn = connect()
            self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
            return conn

        with tempfile.TemporaryDirectory() as directory:
            absent = Path(directory) / "settings.json"
            with (patch.object(database, "connect", side_effect=checked_connect) as present,
                  patch("atlas.settings.global_settings_path", return_value=absent),
                  patch.object(state.settings, "_read_global_payload",
                               wraps=state.settings._read_global_payload) as preferences):
                report = self.screen("/attributes", view="snapshot")
                self.assertEqual(report["playerCount"], 1)
                preferences.assert_called_once_with(migrate=False)
                self.assertGreaterEqual(present.call_count, 2)
                self.assertFalse(absent.exists())

    def test_snapshot_rejects_incompatible_policy_before_search(self):
        state = self.handler.state
        state.database = database = HybridDatabase(self.path)
        state.club_names = ClubNameService(database)
        state.settings = SettingsService(database)
        scenarios = ((True, {}), (False, {99999: "Alias outside requested rows"}))
        for hide_women, aliases in scenarios:
            with (patch.object(state.settings, "get", return_value={"hideWomensFootball": hide_women}),
                  patch.object(state.club_names, "mapping", return_value=aliases),
                  patch("atlas.sporting_report_queries.snapshot_attributes") as load):
                for filters in ({}, {"q": "absent player"}, {"scope": "youth", "format": "markdown"}):
                    with self.subTest(filters=filters, hide_women=hide_women):
                        with self.assertRaisesRegex(ValueError, "visibility"):
                            self.screen("/attributes", view="snapshot", **filters)
                        load.assert_not_called()


class AttributeParityTests(unittest.TestCase):
    def test_snapshot_policy_all_scopes_and_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "attributes.sqlite3"
            with closing(sqlite3.connect(path)) as conn:
                sample_database(conn)
                conn.execute("INSERT INTO youth_player_states VALUES (3,12,'Junior','GK',52,81)")
                conn.execute("UPDATE player_states SET raw_json=json_set(raw_json,'$.trait1',1) WHERE snapshot_id=3 AND ea_player_id=7")
                conn.commit()
                conn.row_factory = sqlite3.Row
                cut = dict(conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone()) | {"content_hash": "test"}
                def deny_finance(action, table, _column, _database, _origin):
                    return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and table == "contract_states" else sqlite3.SQLITE_OK

                conn.set_authorizer(deny_finance)
                legacy = SimpleNamespace(player=None)
                reader = Mock()
                handler = handler_at(path, save_playstyles_reader=reader)
                cache = {}
                for scope, ids in (("professional", [7, 8]), ("youth", [12]), ("loans", [9]), ("season", [7, 11, 12, 9, 8])):
                    with self.subTest(scope=scope):
                        def mcp(section, **args):
                            rows, quality, _ = read_report(legacy, conn, cut, {
                                "report": "attributes", "scope": scope, "section": section, "month": "2025-08",
                            } | args, 0, 50, revision="test", private_fields=False, cache=cache)
                            self.assertEqual(quality["eligible_players"], len(ids))
                            return [r["value"] for r in rows]

                        filters = dict(view="snapshot", scope=scope, month="2025-08")
                        screen = http(handler, 1, 3, "/attributes", **filters)
                        self.assertEqual(screen["playerCount"], len(ids))
                        self.assertEqual([p["playerEaId"] for p in screen["players"]], ids)
                        self.assertEqual(screen["savePlayStyles"]["state"], "unavailable")
                        self.assertTrue(all(p["savePlayStyles"]["state"] == "unavailable" for p in screen["players"]))
                        self.assertEqual([m["month"] for p in screen["players"] for m in p["months"]], ["2025-08"] * len(ids))
                        self.assertEqual(mcp("players"), [{k: v for k, v in p.items() if k != "months"}
                                                          for p in screen["players"]])
                        self.assertNotIn("weeklyWage", str(cache))
                        for language in ("pt-BR", "en-GB", "es-ES"):
                            export = http(handler, 1, 3, "/attributes", format="markdown", language=language, **filters)
                            self.assertEqual(export["content"], "".join(r["content"] for r in mcp("markdown", language=language)))
                reader.read.assert_not_called()
                with self.assertRaisesRegex(ValueError, "finance"):
                    http(handler, 1, 3, "/attributes", view="snapshot", private_fields="true")

if __name__ == "__main__":
    unittest.main()
