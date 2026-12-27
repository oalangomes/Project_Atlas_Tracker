"""HTTP/MCP match parity against a synthetic calendar and recorded sources."""
from contextlib import closing
from hashlib import sha256
from http import HTTPStatus
import sqlite3
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from atlas.db import open_logical_read
from atlas.server_http import ApiHandler
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_recovery_rehearsal import readonly
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from scripts.storage_codec_prototype import copy_all, create_variant
from scripts.storage_player_state_migration import stage
from tests import test_atlas_sports_mcp as fixtures


class MatchParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = cls.sample = fixtures.SportsMcpTests()
        sample.setUp()
        cls.addClassCleanup(sample.doCleanups)
        cls.cut = sample.cut
        cls.successor_snapshot = sample.fixture.load(sample.fixture.package("a", 3)).database_snapshot_id
        future_snapshot = sample.fixture.load(sample.fixture.package("a", 4)).database_snapshot_id
        cls.reopened = sample.fixture.load(sample.fixture.package("a", 5)).database_snapshot_id
        cls.latest = cls.reopened
        with sample.db.transaction() as conn:
            conn.execute("UPDATE fixtures SET competition_object_id=71 WHERE id=?", (sample.match,))
            cls.absent = cls.add_fixture(conn, "absent", "2026-01-02", 1, 31)
            cls.partial = cls.add_fixture(conn, "partial", "2026-01-01", 1, 20)
            cls.future = cls.add_fixture(conn, "future", "2026-01-04", 1, 20)
            cls.undated = cls.add_fixture(conn, "undated", None, 1, 20)
            cls.out_of_order = cls.add_fixture(conn, "out-of-order", "2026-01-01", 1, 53, snapshot_id=cls.reopened)
            cls.foreign = cls.add_fixture(conn, "foreign", "2026-01-02", 1, 20, sample.fixture.b1.career_id)
            cls.hub = cls.add_fixture(conn, "hub", "2026-01-03", 0, 20, snapshot_id=cls.latest, penalties=(4, 2))
            cls.partial_export = cls.add_export(conn, cls.partial, cls.cut, "partial", "partial_save_recovery")
            cls.successor = cls.add_export(conn, sample.match, cls.successor_snapshot, "successor",
                                          "complete_participant_export")
            cls.hub_export = cls.add_export(conn, cls.hub, cls.latest, "hub", "complete_participant_export")
            conn.execute("UPDATE snapshots SET career_date='2026-02-01' WHERE id=?", (future_snapshot,))
            future_export = cls.add_export(conn, cls.out_of_order, future_snapshot, "future-export",
                                           "complete_participant_export")
            cls.historical_export = cls.add_export(conn, cls.out_of_order, cls.cut, "historical-export",
                                                  "complete_participant_export")
            conn.execute("UPDATE match_stat_exports SET superseded_by_export_id=? WHERE id=?",
                         (future_export, cls.historical_export))
            conn.executemany("INSERT INTO match_team_detailed_stats VALUES(?,?,?,?)", (
                (cls.historical_export, 0, 10, '{"passes":3}'), (cls.historical_export, 1, 53, '{}'),
                (future_export, 0, 10, '{"passes":11}'), (future_export, 1, 53, '{}'),
            ))
            conn.execute("""UPDATE match_stat_exports SET linkage_method='hub_fixture_verified',
                         pipeline_capture_id='capture-hub' WHERE id=?""", (cls.hub_export,))
            conn.execute("INSERT INTO hub_match_results VALUES(?,?, 'capture-hub',0,0,NULL,NULL,'D')", (cls.latest, cls.hub))
            conn.execute("UPDATE match_stat_exports SET superseded_by_export_id=? WHERE id=?",
                         (cls.successor, sample.export))
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                         home_score,away_score,managed_team_involved,raw_json)
                         VALUES(?,?,'test','2026-01-02',1,1,0,1,'{}')""", (cls.successor_snapshot, sample.match))
            conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,0,10,?)",
                         (cls.successor, '{"passes":9}'))
            conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,0,10,?)",
                         (cls.partial_export, '{"source":"fc26_save_mxif","stats":{"shots_total":0,"xg":0.51}}'))
            conn.executemany("INSERT INTO match_team_detailed_stats VALUES(?,?,?, '{}')",
                             ((cls.successor, 1, 20), (cls.partial_export, 1, 20),
                              (cls.hub_export, 0, 10), (cls.hub_export, 1, 20)))
            conn.execute("""INSERT INTO match_player_detailed_stats
                         (export_id,player_ea_id,team_index,minutes_played,game_rating,stats_json)
                         VALUES(?,7,0,65,7.8,'{"shots":1}'),(?,8,1,72,6.9,'{}')""", (sample.export, sample.export))
            conn.execute("INSERT INTO fc26_save_possession VALUES(?,?,?,46,54)", (sample.match, cls.cut, "a" * 64))
        root = sample.fixture.root
        sealed = root / "sealed-matches.sqlite3"
        copy_database(sample.db.path, sealed)
        static = stage(sealed, root / "match-static")
        packed = root / "packed-matches.sqlite3"
        with readonly(sealed) as source, closing(create_variant(packed, True)) as target:
            copy_all(source, target, compressed=True)
        cls.db = install_database(root / "hybrid-matches.sqlite3", source=sealed, static=static, packed=packed)

    @classmethod
    def add_fixture(cls, conn, key, day, completed, opponent, career=None, *, snapshot_id=None, penalties=(None, None)):
        fixture_id = conn.execute("""INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id,
                                  competition_object_id) VALUES(?,?,10,?,71)""",
                                  (career or cls.sample.career, key, opponent)).lastrowid
        conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                        home_score,away_score,home_penalties,away_penalties,managed_team_involved,raw_json)
                        VALUES(?,?,?,?,?,2,0,?,?,1,'{}')""",
                     (snapshot_id or cls.cut, fixture_id, key, day, completed, *penalties))
        return fixture_id

    @classmethod
    def add_export(cls, conn, fixture_id, snapshot_id, key, status):
        return conn.execute("""INSERT INTO match_stat_exports(external_export_id,content_hash,export_status,
                            fixture_id,career_id,snapshot_id,linkage_status,linkage_method,imported_at)
                            VALUES(?,?,?,?,?,?,'linked','manual_verified','2026-01-02')""",
                            (key, key, status, fixture_id, cls.sample.career, snapshot_id)).lastrowid

    def setUp(self):
        self.api = self.enterContext(closing(SportsKnowledge(
            SportsTools(self.db.path, "lab", self.sample.career, self.reopened, immutable=True))))
        self.handler = ApiHandler.__new__(ApiHandler)
        self.handler.server = SimpleNamespace(state=SimpleNamespace(
            database=self.db, club_names=SimpleNamespace(mapping=Mock(return_value={})),
            settings=SimpleNamespace(get=Mock(return_value={"hideWomensFootball": False}))))
        self.handler._json = Mock()
        self.enterContext(patch.object(self.handler, "_match_detail", side_effect=AssertionError("legacy detail")))
        self.enterContext(patch.object(self.handler, "_matches", side_effect=AssertionError("legacy calendar")))
        self.enterContext(patch.object(self.db, "transaction", side_effect=AssertionError("write transaction")))
        self.before = self.database_state()
        self.addCleanup(lambda: self.assertEqual(self.database_state(), self.before))

    def database_state(self):
        with self.db.connect() as conn:
            tables = tuple(conn.iterdump())
        return sha256(self.db.path.read_bytes()).digest(), tables

    def http(self, view, fixture_id=None, snapshot_id=None, **kwargs):
        path = f"/api/snapshots/{snapshot_id or self.cut}/matches"
        if fixture_id is not None:
            path += f"/{fixture_id}"
        query = {key: value if isinstance(value, list) else [str(value)] for key, value in kwargs.items()}
        self.handler._api_get(path, {"view": [view], **query})
        return self.handler._json.call_args.args

    def parity(self, tool, view, fixture_id=None, snapshot_id=None, **kwargs):
        http, *status = self.http(view, fixture_id, snapshot_id, **kwargs)
        self.assertFalse(status)
        args = self.sample.args | {"snapshot_id": snapshot_id or self.cut} | kwargs
        if fixture_id is not None:
            args["fixture_id"] = fixture_id
        if view in {"teams", "participants", "report"}:
            args["section"] = view
        mcp = self.api.call(tool, args, Event())
        self.assertIn(mcp["status"], {"ok", "partial", "empty", "unavailable"})
        self.assertEqual(http["quality"], mcp["quality"])
        self.assertEqual(http["status"], mcp["status"])
        sources = {row["reference_id"]: row["source"] for row in mcp["provenance"]}
        self.assertEqual(http["items"], [{key: value for key, value in item.items() if key != "reference_id"}
                                        | {"source": sources[item["reference_id"]]}
                                        for item in mcp["data"]["items"]])
        self.assertEqual(http["next_offset"] is not None, bool(mcp["data"]["next_cursor"]))
        return http

    def test_calendar_filters_dates_state_and_no_matchstats(self):
        filters = dict(team_id=10, competition_id=71, from_date="2026-01-02", through_date="2026-01-04")
        results = self.parity("list_matches", "calendar", **filters)["items"]
        self.assertEqual([entry["value"]["fixture_id"] for entry in results], [self.sample.match, self.absent, self.future])
        future = self.parity("list_matches", "calendar", **filters, fixture_state="scheduled", limit=1)["items"]
        self.assertEqual([(r["value"]["fixture_id"], r["value"]["is_completed"], r["value"]["home_score"])
                          for r in future], [(self.future, None, None)])
        self.assertEqual(self.parity("get_match_details", "summary", self.absent)["quality"],
                         {"statistics_status": "unavailable"})
        self.assertEqual(self.parity("get_match_statistics", "teams", self.future)["status"], "unavailable")

    def test_hub_score_and_export_share_capture_without_snapshot_penalties(self):
        results = self.parity("list_matches", "calendar", snapshot_id=self.latest, from_date="2026-01-03",
                              through_date="2026-01-03", fixture_state="completed", limit=50)
        result, = results["items"]
        self.assertEqual(result["source"]["capture_id"], "capture-hub")
        self.assertEqual(result["value"]["fixture_id"], self.hub)
        self.assertEqual(result["value"]["home_score"], 0)
        self.assertIsNone(result["value"]["home_penalties"])
        self.assertIsNone(result["value"]["away_penalties"])
        teams = self.parity("get_match_statistics", "teams", self.hub, snapshot_id=self.latest)
        self.assertEqual([r["source"]["export_id"] for r in teams["items"]], [self.hub_export] * 2)
        report = self.parity("get_match_statistics", "report", self.hub, snapshot_id=self.latest)
        self.assertEqual({row["source"]["export"]["export_id"] for row in report["items"]}, {self.hub_export})

    def test_statistics_preserve_zero_partial_and_temporal_supersession(self):
        old = self.parity("get_match_statistics", "teams", self.sample.match, limit=1)
        self.assertEqual(old["items"][0]["value"]["metrics"]["passes"], 0)
        self.assertEqual(old["items"][0]["source"]["export_id"], self.sample.export)
        second_page, = self.http("teams", self.sample.match, limit=1, offset=old["next_offset"])
        self.assertNotIn("passes", second_page["items"][0]["value"]["metrics"])
        new = self.parity("get_match_statistics", "teams", self.sample.match, snapshot_id=self.successor_snapshot)
        self.assertEqual(new["items"][0]["source"]["export_id"], self.successor)
        self.assertEqual(new["items"][0]["value"]["metrics"]["passes"], 9)
        participant = self.parity("get_match_statistics", "participants", self.sample.match, player_id=7)["items"]
        self.assertEqual([(r["value"]["player_id"], r["value"]["metrics"]["minutes_played"])
                          for r in participant], [(7, 65)])
        partial = self.parity("get_match_statistics", "teams", self.partial)
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["items"][0]["value"]["metrics"], {"shots": 0, "xg": .51})
        self.assertEqual(self.parity("get_match_statistics", "report", self.partial)["status"], "unavailable")
        self.assertEqual(self.parity("get_match_statistics", "participants", self.partial)["status"], "unavailable")
        report = self.parity("get_match_statistics", "report", self.sample.match)
        self.assertIn("match_players", [r["item_id"] for r in report["items"]])

    def test_historical_export_survives_successor_outside_career_date_cut(self):
        result = self.parity("get_match_details", "summary", self.out_of_order, snapshot_id=self.reopened)
        self.assertEqual(result["quality"]["statistics_status"], "available")
        result = self.parity("get_match_statistics", "teams", self.out_of_order, snapshot_id=self.reopened)
        self.assertEqual([item["source"]["export_id"] for item in result["items"]], [self.historical_export] * 2)
        self.assertEqual(result["items"][0]["value"]["metrics"]["passes"], 3)
        report = self.parity("get_match_statistics", "report", self.out_of_order, snapshot_id=self.reopened)
        self.assertEqual({item["source"]["export"]["export_id"] for item in report["items"]}, {self.historical_export})

    def test_calendar_stops_at_page_budget_with_a_warning(self):
        with (patch("scripts.atlas_sports_knowledge.MAX_OFFSET", 1),
              patch("atlas.server_query_matches.MATCH_MAX_OFFSET", 1)):
            args = self.sample.args | {"limit": 1}
            first = self.api.call("list_matches", args, Event())
            second = self.api.call("list_matches", args | {"cursor": first["data"]["next_cursor"]}, Event())
            http_first, = self.http("calendar", limit=1)
            http_second, = self.http("calendar", limit=1, offset=http_first["next_offset"])
        self.assertIsNone(second["data"]["next_cursor"])
        self.assertIn("pagination_offset_limit_reached", second["warnings"])
        self.assertIsNone(http_second["next_offset"])
        self.assertIn("pagination_offset_limit_reached", http_second["warnings"])

    def test_match_comparison_and_tactics_retain_sources_and_denominators(self):
        comparison = self.parity("compare_matches", "comparison", self.sample.match, other_fixture_id=self.partial)
        self.assertEqual([r["coverage"] for r in comparison["items"]], ["available", "partial"])
        self.assertEqual(comparison["items"][1]["value"]["teams"], [])
        period = self.parity("get_tactical_metrics", "tactics", from_date="2026-01-01", through_date="2026-01-02")
        self.assertEqual(period["quality"], {"eligible_fixtures": 3, "observed_fixtures": 1, "unavailable": False})
        self.assertEqual(period["items"][0]["value"]["averagePct"], 46)
        fixture = self.parity("get_tactical_metrics", "tactics", self.sample.match, team_id=20)
        self.assertEqual(fixture["items"][0]["value"]["averagePct"], 54)
        outside = self.parity("get_tactical_metrics", "tactics", self.sample.match, team_id=31)
        self.assertEqual(outside["quality"], {"eligible_fixtures": 0})
        pending = self.parity("get_tactical_metrics", "tactics", self.future)
        self.assertEqual(pending["quality"], {"eligible_fixtures": 0})

    def test_invalid_queries_and_remote_access_refused(self):
        for view, fixture, filters, status in (
            ("calendar", None, {"fixture_state": "played"}, HTTPStatus.BAD_REQUEST),
            ("calendar", None, {"limit": 51}, HTTPStatus.BAD_REQUEST),
            ("calendar", None, {"team_id": ["10", "20"]}, HTTPStatus.BAD_REQUEST),
            ("summary", self.foreign, {}, HTTPStatus.NOT_FOUND),
            ("comparison", self.sample.match, {"other_fixture_id": self.future}, HTTPStatus.NOT_FOUND),
            ("report", self.sample.match, {"player_id": 7}, HTTPStatus.BAD_REQUEST),
        ):
            with self.subTest(view=view, fixture=fixture, filters=filters):
                self.assertEqual(self.http(view, fixture, **filters)[1], status)
        self.handler.remote_request = True
        self.assertEqual(self.http("calendar")[1], HTTPStatus.FORBIDDEN)
        self.assertEqual(self.http("summary", self.sample.match)[1], HTTPStatus.FORBIDDEN)

    def test_http_rejects_explicit_empty_filter(self):
        self.handler.path = f"/api/snapshots/{self.cut}/matches?view=calendar&team_id="
        self.handler.do_GET()
        self.assertEqual(self.handler._json.call_args.args, ({"error": "invalid_arguments"}, HTTPStatus.BAD_REQUEST))

    def test_empty_view_never_routes_to_legacy(self):
        base = f"/api/snapshots/{self.cut}/matches"
        for endpoint in (base, f"{base}/{self.sample.match}"):
            for query in ("view=", "view", "view=&view=tactics"):
                with self.subTest(endpoint=endpoint, query=query):
                    self.handler.path = f"{endpoint}?{query}"
                    self.handler.do_GET()
                    self.assertEqual(self.handler._json.call_args.args,
                                     ({"error": "invalid_arguments"}, HTTPStatus.BAD_REQUEST))

    def test_undated_fixture_survives_unbounded_and_state_only_calendar(self):
        records = self.parity("list_matches", "calendar", competition_id=71)["items"]
        self.assertIn(self.undated, {row["value"]["fixture_id"] for row in records})
        unknown, = self.parity("list_matches", "calendar", fixture_state="unknown")["items"]
        self.assertEqual((unknown["value"]["fixture_id"], unknown["value"]["home_score"]), (self.undated, None))
        for period in ({"from_date": "2026-01-01"}, {"through_date": "2026-01-04"}):
            self.assertEqual(self.parity("list_matches", "calendar", fixture_state="unknown", **period)["items"], [])

    def test_visibility_policy_rejects_all_pages_even_when_result_would_be_empty(self):
        self.handler.state.settings.get.return_value = {"hideWomensFootball": True}
        self.assertEqual(self.http("calendar", limit=1)[1], HTTPStatus.FORBIDDEN)
        self.assertEqual(self.http("calendar", limit=1, offset=100)[1], HTTPStatus.FORBIDDEN)
        self.assertEqual(self.http("participants", self.sample.match, player_id=123)[1], HTTPStatus.FORBIDDEN)
        self.handler.state.settings.get.assert_called_with(migrate=False)
        self.handler.state.settings.get.return_value = {"hideWomensFootball": False}
        self.handler.state.club_names.mapping.return_value = {"Club": "Alias"}
        self.assertEqual(self.http("calendar", team_id=234567)[1], HTTPStatus.FORBIDDEN)

    def test_opt_in_keeps_legacy_dispatch_and_enforces_sqlite_read_only(self):
        path = f"/api/snapshots/{self.cut}/matches"
        with patch.object(self.handler, "_matches", return_value={"matches": []}) as calendar:
            self.handler._api_get(path, {})
            calendar.assert_called_once_with(self.cut)
        with patch.object(self.handler, "_match_detail", return_value={"fixture": {}}) as detail:
            self.handler._api_get(f"{path}/{self.sample.match}", {})
            detail.assert_called_once_with(self.cut, self.sample.match)

        def protected(path):
            conn = open_logical_read(path)
            self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                conn.execute("CREATE TEMP TABLE write_probe(id INTEGER)")
            return conn

        with patch("atlas.server_query_matches.open_logical_read", side_effect=protected) as logical:
            self.http("report", self.sample.match)
            logical.assert_called_once_with(self.db.path)
