"""Controlled sport-domain inputs shared by the desktop and Evolution projections."""
from contextlib import closing
import sqlite3
from threading import Event
import unittest

from tests import test_capture_diagnostics as capture_fixtures
from tests import test_atlas_sports_mcp as sports_fixtures


class DomainProjectionTests(unittest.TestCase):
    def test_indicator_catalog_is_paginated_and_independent_of_report_catalog(self):
        from atlas.sporting_domain_reads import indicator_definitions

        args = {"family": "competition-leaders"}
        first, meta, _ = indicator_definitions(None, None, args, 0, 1)
        second, _, _ = indicator_definitions(None, None, args, 1, 50)
        self.assertEqual(
            [first[0]["item_id"], *[row["item_id"] for row in second]],
            ["competition-leaders.ratingMinimumAppearances", "competition-leaders.topAssists",
             "competition-leaders.topRatings", "competition-leaders.topScorers"],
        )
        self.assertEqual(meta["total_indicators"], 4)
        _, all_meta, _ = indicator_definitions(None, None, {}, 0, 1)
        self.assertGreater(all_meta["total_indicators"], 83)
        self.assertEqual(meta["coverage_meaning"], "definitions_only_not_career_coverage")

    def test_snapshot_catalog_uses_selected_career_and_cut(self):
        from atlas.sporting_domain_reads import snapshots

        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                CREATE TABLE snapshots (id INTEGER, career_id INTEGER, season_index INTEGER,
                    career_date TEXT, import_sequence INTEGER, managed_team_ea_id INTEGER, content_hash TEXT);
                INSERT INTO snapshots VALUES (137,1,1,'2026-01-01',5,10,'cut'),
                    (184,1,1,'2026-02-01',6,10,'future'), (888,2,1,'2026-01-01',4,20,'other');
            """)
            cut = conn.execute("SELECT * FROM snapshots WHERE id=137").fetchone()
            rows, _, _ = snapshots(conn, cut, {}, 0, 50)
            self.assertEqual([row["value"]["id"] for row in rows], [137])

    def test_capture_projection_does_not_read_workspace_errors(self):
        from atlas.sporting_domain_reads import capture_quality

        sample = capture_fixtures.CaptureDiagnosticsTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        conn = sample.conn
        self.addCleanup(conn.set_authorizer, None)

        def deny_workspace_errors(action, table, _column, _database, _origin):
            return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and table == "import_events" else sqlite3.SQLITE_OK

        conn.set_authorizer(deny_workspace_errors)
        cut = conn.execute("SELECT * FROM snapshots WHERE id=1").fetchone()
        rows, meta, _ = capture_quality(conn, cut, {}, 0, 50)
        self.assertEqual(meta["completed_managed_fixtures"], 4)
        self.assertEqual({row["value"]["state"] for row in rows}, {"complete", "partial", "unlinked", "absent"})
        self.assertTrue(all("operational" not in row["value"] for row in rows))

    def test_capture_projection_uses_exact_source_cut_and_rejects_unscoped_fixtures(self):
        from atlas.sporting_domain_reads import capture_quality, coverage_summary

        sample = capture_fixtures.CaptureDiagnosticsTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        conn = sample.conn
        conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
            season_index,career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
            import_sequence,content_hash,import_status,source_path,imported_at)
            VALUES(4,1,'later-with-same-sequence','1',1,'2025-08-20',20250820,100,'Club','',
                   1,'later-with-same-sequence','imported','','')""")
        sample.export(701, 10, 4, teams=2, shots=99)
        conn.execute("UPDATE match_stat_exports SET superseded_by_export_id=701 WHERE id=1")
        conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
            is_completed,managed_team_involved,raw_json) VALUES(4,10,'10','2025-08-10',1,1,'{}')""")
        conn.execute("INSERT INTO fc26_save_possession VALUES(10,4,'future-save',88,12)")
        for fixture_id, career, day in ((100, 1, "2025-08-20"), (101, 1, None), (102, 2, "2025-08-10")):
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key) VALUES(?,?,?)", (fixture_id, career, str(fixture_id)))
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                is_completed,managed_team_involved,raw_json) VALUES(1,?,?,?,1,1,'{}')""",
                (fixture_id, str(fixture_id), day))
        cut = conn.execute("SELECT * FROM snapshots WHERE id=1").fetchone()
        rows, quality, _ = capture_quality(conn, cut, {}, 0, 50)
        by_fixture = {row["value"]["fixtureId"]: row["value"] for row in rows}
        self.assertEqual(sorted(by_fixture), [10, 11, 12, 13])
        self.assertEqual(quality["completed_managed_fixtures"], 4)
        self.assertEqual((by_fixture[10]["source"]["exportId"], by_fixture[10]["source"]["sourceSnapshotId"]), (1, 1))
        self.assertNotIn("possession_pct", {key for item in by_fixture[10]["availableIndicators"] for key in item["keys"]})
        summary, denominator, _ = coverage_summary(conn, cut, {}, 0, 50)
        self.assertEqual(denominator["completed_managed_fixtures"], 4)
        self.assertEqual(summary[0]["value"]["evidenceStates"],
                         {"complete": 1, "partial": 1, "unlinked": 1, "absent": 1})

    def test_scoped_search_keeps_homonyms_separate_and_denies_direct_hidden_id(self):
        from atlas.sporting_domain_reads import search_players
        from atlas.sporting_query_facts import QueryError

        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript("""
                CREATE TABLE player_states (snapshot_id INTEGER, ea_player_id INTEGER, display_name TEXT,
                    team_ea_id INTEGER, primary_position TEXT, overall INTEGER, potential INTEGER);
                INSERT INTO player_states VALUES (137,7,'Ana Silva',10,'ST',64,75),
                    (137,8,'Ana Silva',50,'GK',62,72), (184,7,'Ana Silva',20,'ST',65,75);
            """)
            cut = {"id": 137, "content_hash": "cut"}
            rows, _, _ = search_players(conn, cut, {"query": "silva"}, 0, 50, visible_player=7)
            self.assertEqual([row["value"]["player_id"] for row in rows], [7])
            self.assertEqual(rows[0]["value"]["team_id"], 10)
            with self.assertRaisesRegex(QueryError, "scope_denied"):
                search_players(conn, cut, {"query": "silva", "player_id": 8}, 0, 50, visible_player=7)

    def test_team_trends_retains_empty_months_with_no_score(self):
        from atlas.sporting_domain_reads import team_trends

        sample = capture_fixtures.CaptureDiagnosticsTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        conn = sample.conn
        conn.execute("UPDATE snapshots SET career_date='2025-09-10' WHERE id=1")
        for fixture_id in (99, 100):
            key = f"trend:{fixture_id}"
            conn.execute("""INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id,competition_object_id)
                VALUES(?,1,?,100,200,7)""", (fixture_id, key))
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                is_completed,home_score,away_score,managed_team_involved,raw_json)
                VALUES(1,?,?,'2025-08-10',1,0,0,1,'{}')""", (fixture_id, key))
        cut = conn.execute("SELECT * FROM snapshots WHERE id=1").fetchone()
        rows, meta, _ = team_trends(conn, cut, {
            "from_date": "2025-08-01", "through_date": "2025-09-10", "competition_id": 7,
        }, 0, 50)
        self.assertEqual(meta["calendar_months"], 2)
        self.assertEqual([row["denominator"]["fixtures"] for row in rows], [2, 0])
        self.assertEqual([row["value"]["goals_for"] for row in rows], [0, None])

    def test_commission_and_squad_use_read_only_cut(self):
        from atlas.sporting_domain_reads import commission_ratings, squad_context
        from atlas.sporting_query_facts import QueryError

        sample = sports_fixtures.SportsMcpTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        with sample.db.connect() as conn:
            conn.execute("PRAGMA query_only=ON")
            cut = conn.execute("SELECT * FROM snapshots WHERE id=?", (sample.cut,)).fetchone()
            rows, _, _ = commission_ratings(conn, cut, {}, 0, 50)
            player = next(row["value"] for row in rows if row["item_id"] == "7")
            squad, _, _ = squad_context(conn, cut, {"section": "commission"}, 0, 50)
            season_rating = next(row["value"]["season_rating"] for row in squad if row["item_id"] == "7")
            self.assertEqual(player["season_rating"], season_rating)
            with self.assertRaisesRegex(QueryError, "scope_denied"):
                squad_context(conn, cut, {"section": "commission", "team_id": cut["managed_team_ea_id"] + 1}, 0, 50)
            self.assertEqual(conn.total_changes, 0)

    def test_rotation_filters_opponent_before_calculating_denominators(self):
        from atlas.sporting_domain_reads import rotation

        sample = capture_fixtures.CaptureDiagnosticsTests()
        sample.setUp()
        self.addCleanup(sample.doCleanups)
        cut = sample.conn.execute("SELECT * FROM snapshots WHERE id=1").fetchone()
        rows, own, _ = rotation(sample.conn, cut, {"opponent_id": 200, "venue": "home"}, 0, 50)
        self.assertEqual(len(rows), 4)
        self.assertEqual(own["coverage"]["selectedMatches"], 4)
        self.assertTrue(all(row["value"]["rotationGroup"] is None for row in rows))
        rows, absent, _ = rotation(sample.conn, cut, {"opponent_id": 400}, 0, 50)
        self.assertEqual(rows, [])
        self.assertEqual((absent["coverage"]["completedMatches"], absent["coverage"]["selectedMatches"]), (4, 0))


class QualityTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_atlas_sports_knowledge import SportsKnowledgeTests

        SportsKnowledgeTests.setUpClass.__func__(cls)

    def test_current_sqlite_authorizer_accepts_native_capture_and_coverage_reads(self):
        from scripts.atlas_sports_knowledge import SportsKnowledge
        from scripts.atlas_sports_mcp import SportsTools
        from tests.test_sports_report_parity import handler_at, http

        handler = handler_at(self.path)
        api = self.enterContext(closing(SportsKnowledge(
            SportsTools(self.path, "lab", self.args["career_id"], self.args["snapshot_id"], immutable=True),
        )))
        for route, tool in (("/capture-quality", "get_capture_quality"), ("/coverage-summary", "get_coverage_summary")):
            with self.subTest(tool=tool):
                payload = http(handler, self.args["career_id"], self.args["snapshot_id"], route)
                reply = api.call(tool, self.args, Event())
                self.assertIn(reply["status"], {"ok", "partial"}, reply)
                sources = {row["reference_id"]: row["source"] for row in reply["provenance"]}
                actual = [{key: val for key, val in item.items() if key != "reference_id"}
                          | {"source": sources[item["reference_id"]]} for item in reply["data"]["items"]]
                self.assertEqual(payload["items"], actual)
                self.assertEqual(payload["quality"], reply["quality"])
                self.assertEqual(reply["quality"]["completed_managed_fixtures"], 1)
                if tool == "get_capture_quality":
                    recorded = next(row["value"] for row in actual if row["item_id"] == str(self.sample.match))
                    self.assertEqual(recorded["basicResult"]["homeScore"], 1)
                    self.assertEqual(recorded["state"], "complete")
                else:
                    self.assertEqual(actual[0]["value"]["evidenceStates"]["complete"], 1)
