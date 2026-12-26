from contextlib import closing
from http.client import HTTPConnection
import json
import sqlite3
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.db import open_logical_read
from atlas.monthly_reports import build_season_report
from atlas.server_http import AtlasHttpServer
from atlas.sports_read_identity import HEADER, compare_identity
from atlas.sporting_report_witness import witnessed_performance_report
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from tests import test_atlas_sports_knowledge as knowledge


class PerformanceWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = knowledge.SportsKnowledgeTests
        fixture.setUpClass()
        cls.addClassCleanup(fixture.doClassCleanups)
        cls.path = fixture.path
        cls.scope = fixture.args
        cls.args = tuple(fixture.args[k] for k in ("career_id", "season_index", "snapshot_id"))
        cls.export = fixture.sample.export
        cls.authority = Authority(cls.path.parent)
        cls.authority.initialize(cls.path, workspace_id=cls.scope["workspace"], representation="H")

    def test_database_transaction_attests_same_length_matchstats_mutation(self):
        with closing(sqlite3.connect(self.path)) as writer:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
            with closing(open_logical_read(self.path)) as reader:
                reader.execute("BEGIN")
                before, _, first = witnessed_performance_report(reader, *self.args)
                self.assertEqual(before, build_season_report(reader, *self.args))
                self.assertIsNotNone(first)
                with patch.dict("os.environ", {"ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": "1"}):
                    self.assertNotEqual(witnessed_performance_report(reader, *self.args)[2], first)
                row = writer.execute("SELECT stats_json FROM match_team_detailed_stats WHERE export_id=? AND team_index=0",
                                     (self.export,)).fetchone()[0]
                changed = row.replace('"passes": 0', '"passes": 8')
                self.assertNotEqual(row, changed)
                self.assertEqual(len(row), len(changed))
                with writer:
                    writer.execute("UPDATE match_team_detailed_stats SET stats_json=? WHERE export_id=? AND team_index=0",
                                   (changed, self.export))
                try:
                    self.assertEqual(witnessed_performance_report(reader, *self.args)[2], first)
                    with closing(open_logical_read(self.path)) as later:
                        later.execute("BEGIN")
                        _, _, revised = witnessed_performance_report(later, *self.args)
                    self.assertIsNotNone(revised)
                    self.assertNotEqual(revised, first)
                finally:
                    with writer:
                        writer.execute("UPDATE match_team_detailed_stats SET stats_json=? WHERE export_id=? AND team_index=0",
                                       (row, self.export))

    def test_unpinned_or_budget_exhausted_read_leaves_witness_unknown(self):
        with closing(open_logical_read(self.path)) as conn:
            self.assertIsNone(witnessed_performance_report(conn, *self.args)[2])
            conn.execute("BEGIN")
            with patch("atlas.sporting_report_witness.MAX_WITNESS_BYTES", 256):
                report, _, witness = witnessed_performance_report(conn, *self.args)
            self.assertIsNone(witness)
            self.assertEqual(report, build_season_report(conn, *self.args))

    def test_http_snapshot_and_mcp_pages_attest_the_same_sources(self):
        career, season, snapshot = self.args
        legacy = SportsTools(self.path, self.scope["workspace"], career, snapshot)
        state = SimpleNamespace(database=self.authority.database(),
                                settings=SimpleNamespace(get=lambda **_: {"hideWomensFootball": False}),
                                club_names=SimpleNamespace(mapping=lambda _: {}))
        with AtlasHttpServer(("127.0.0.1", 0), state) as server, closing(SportsKnowledge(legacy, authority=self.authority)) as mcp:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                route = f"/api/careers/{career}/sporting-reports?season_index={season}&snapshot_id={snapshot}&view=snapshot"
                build = "a" * 64
                def native_identity(path=route):
                    with closing(HTTPConnection(*server.server_address, timeout=5)) as client:
                        client.request("GET", path)
                        response = client.getresponse()
                        body = json.loads(response.read())
                        self.assertEqual(response.status, 200, body)
                        self.assertNotIn("read_identity", body)
                        return json.loads(response.getheader(HEADER))

                with (patch("atlas.server_http.runtime_build", return_value=build) as http_build,
                      patch("scripts.atlas_sports_knowledge.runtime_build", return_value=build)):
                    identity = native_identity()
                    args = self.scope | {"report": "performance", "section": "full", "limit": 1}
                    page = mcp.call("get_sporting_report", args, Event())
                    self.assertEqual(compare_identity(identity, page["context"]["read_identity"]), "comparable")
                    next_page = mcp.call("get_sporting_report", args | {"cursor": page["data"]["next_cursor"]}, Event())
                    self.assertEqual(next_page["context"]["read_identity"], identity)

                    collective_route = (f"/api/careers/{career}/sporting-reports/collective?season_index={season}"
                                        f"&snapshot_id={snapshot}&product=opposition")
                    collective = mcp.call("get_sporting_report", args | {"section": "collective", "product": "opposition"}, Event())
                    self.assertEqual(compare_identity(native_identity(collective_route),
                                                      collective["context"]["read_identity"]), "comparable")

                    http_build.return_value = "b" * 64
                    self.assertEqual(compare_identity(native_identity(), identity), "build_mismatch")
                    http_build.return_value = build
                    with patch.dict("os.environ", {"ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": "1"}):
                        self.assertEqual(compare_identity(native_identity(), identity), "policy_mismatch")

                    sql = "SELECT stats_json FROM match_team_detailed_stats WHERE export_id=? AND team_index=0"
                    update = "UPDATE match_team_detailed_stats SET stats_json=? WHERE export_id=? AND team_index=0"
                    with closing(sqlite3.connect(self.path)) as writer:
                        original = writer.execute(sql, (self.export,)).fetchone()[0]
                        changed = original.replace('"passes": 0', '"passes": 8')
                        self.assertNotEqual(original, changed)
                        self.assertEqual(len(original), len(changed))
                        with writer:
                            writer.execute(update, (changed, self.export))
                        try:
                            revised = native_identity()
                            self.assertEqual(compare_identity(revised, identity), "data_mismatch")
                            page = mcp.call("get_sporting_report", args, Event())
                            self.assertEqual(compare_identity(revised, page["context"]["read_identity"]), "comparable")
                        finally:
                            with writer:
                                writer.execute(update, (original, self.export))
            finally:
                server.shutdown()
                thread.join(5)
