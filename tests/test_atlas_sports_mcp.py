from contextlib import closing
import hashlib
import io
import json
from queue import Queue
import sqlite3
import subprocess
import sys
from threading import Event, Thread
import unittest
from unittest.mock import patch

from atlas.derived_legacy_review import initialize_legacy_review, legacy_review_revision
from atlas.match_stats import detailed_match
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database, materialize
from scripts.atlas_sports_mcp import SportsTools, Stdio, ToolError, encode, open_read
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_recovery_rehearsal import readonly
from scripts.storage_codec_prototype import copy_all, create_variant
from scripts.storage_player_state_migration import stage
from tests import test_operational_recovery as samples


class SportsMcpTests(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = samples.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.db = fixture.db
        self.career = fixture.a1.career_id
        self.cut = fixture.a2.database_snapshot_id
        self.args = {"workspace": "lab", "career_id": self.career, "season_index": 1, "snapshot_id": self.cut}
        self.tools = SportsTools(self.db.path, "lab", self.career, self.cut)
        with self.db.transaction() as db:
            self.match = db.execute("""INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                VALUES(?,'test',10,20)""", (self.career,)).lastrowid
            db.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                is_completed,home_score,away_score,managed_team_involved,raw_json)
                VALUES(?,?,'test','2026-01-02',1,1,0,1,'{}')""", (self.cut, self.match))
            self.export = db.execute("""INSERT INTO match_stat_exports(external_export_id,content_hash,export_status,
                fixture_id,career_id,snapshot_id,linkage_status,linkage_method,imported_at)
                VALUES('control','abc','complete_participant_export',?,?,?,'linked','manual_verified','2026-01-02')""",
                (self.match, self.career, self.cut)).lastrowid
            db.executemany("INSERT INTO match_team_detailed_stats(export_id,team_index,team_ea_id,stats_json) VALUES(?,?,?,?)", [
                (self.export, 0, 10, json.dumps({"passes": 0, "shots": 4, "npk_expected_goals": 0.3})),
                (self.export, 1, 20, json.dumps({"shots": 0})),
            ])

    def call(self, name, **extra):
        return self.tools.call(name, {**self.args, **extra}, Event())

    def test_all_six_tools_keep_the_same_evidence_on_hybrid(self):
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM app_meta WHERE key='derived_legacy_review_revision'")
            conn.execute("INSERT OR IGNORE INTO derived_legacy_review(snapshot_id,kind) VALUES(?,'world')", (self.cut,))
            initialize_legacy_review(conn)
            conn.execute("UPDATE app_meta SET value='2' WHERE key='derived_legacy_review_revision'")
        sealed = self.fixture.root / "sealed.sqlite3"
        copy_database(self.db.path, sealed)
        static = stage(sealed, self.fixture.root / "static")
        packed = self.fixture.root / "packed.sqlite3"
        with readonly(sealed) as source, closing(create_variant(packed, True)) as target:
            copy_all(source, target, compressed=True)
            player = source.execute("SELECT ea_player_id FROM player_states WHERE snapshot_id=?", (self.cut,)).fetchone()[0]
        hybrid = install_database(self.fixture.root / "hybrid.sqlite3", source=sealed, static=static, packed=packed)
        with hybrid.connect() as conn:
            self.assertEqual(legacy_review_revision(conn), ("2",))
        client = SportsTools(hybrid.path, "lab", self.career, self.cut)
        for name, extra in (("career_context", {}), ("data_coverage", {}),
                            ("match_stats", {"fixture_id": self.match}), ("recent_form", {}),
                            ("player_progress", {"player_id": player})):
            with self.subTest(tool=name):
                expected = self.call(name, **extra)
                actual = client.call(name, {**self.args, **extra}, Event())
                self.assertEqual(bool(actual.pop("next_cursor")), bool(expected.pop("next_cursor")))
                self.assertEqual(actual, expected)
                if expected["items"]:
                    reference = expected["items"][0]["evidence_refs"][0]
                    verified = client.call("verify_evidence", {**self.args, "reference": reference}, Event())
                    self.assertTrue(verified["verified"])
                    self.assertEqual(verified, self.call("verify_evidence", reference=reference))
                if name == "player_progress":
                    self.assertTrue(expected["items"])
        with closing(open_read(hybrid.path, Event(), immutable=True)) as conn:
            with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized"):
                conn.execute("DROP VIEW temp.player_states")
        materialized = self.fixture.root / "materialized.sqlite3"
        copy_database(hybrid.path, materialized)
        materialize(materialized)
        with readonly(materialized) as conn:
            self.assertEqual(legacy_review_revision(conn), ("2",))

    def test_pages_and_evidence_match_the_reader_and_preserve_no_observation_vs_zero(self):
        first = self.call("match_stats", fixture_id=self.match, limit=2)
        second = self.call("match_stats", fixture_id=self.match, cursor=first["next_cursor"])
        self.assertEqual(first["source_revision"], second["source_revision"])
        values = {row["item_id"]: row for row in first["items"] + second["items"]}
        with self.db.connect() as db:
            existing = detailed_match(db, self.match, career_id=self.career, season_index=1, as_of_import_sequence=2)
        self.assertEqual(values["0:passes"]["value"], existing["teams"][0]["stats"]["passes"])
        self.assertEqual((values["0:passes"]["value"], values["0:passes"]["coverage"]), (0, "available"))
        self.assertEqual((values["1:passes"]["value"], values["1:passes"]["coverage"]), (None, "absent"))
        reference = values["0:passes"]["evidence_refs"][0]
        self.assertTrue(self.call("verify_evidence", reference=reference)["verified"])
        self.assertFalse(self.call("verify_evidence", reference={**reference, "sha256": "0" * 64})["verified"])
        self.assertEqual(self.call("data_coverage")["items"][0]["coverage"], "complete")
        with self.assertRaisesRegex(ToolError, "invalid_cursor"):
            self.call("career_context", cursor=first["next_cursor"])
        with self.assertRaisesRegex(ToolError, "invalid_arguments"):
            self.call("career_context", limit=51)

    def test_consistent_copy_before_hub_totals_still_exposes_legacy_fixtures(self):
        with self.db.transaction() as db:
            db.execute("DROP VIEW current_hub_season_stats")
        result = self.call("match_stats", fixture_id=self.match)
        self.assertEqual(result["items"][0]["value"]["home_score"], 1)
        self.assertIn("This copy predates the Hub season-totals view.", result["limitations"])

    def test_recent_form_is_bounded_by_managed_team_calendar_and_cut(self):
        with self.db.transaction() as db:
            day = db.execute("SELECT career_date FROM snapshots WHERE id=?", (self.cut,)).fetchone()[0]
            included = []
            for key, date, completed, managed, career in (
                ("previous", "2025-12-31", 1, 1, self.career),
                ("today", day, 1, 1, self.career),
                ("scheduled", day, 0, 1, self.career),
                ("outside", "2099-01-01", 1, 1, self.career),
                ("other_team", day, 1, 0, self.career),
                ("other_career", day, 1, 1, self.fixture.b1.career_id),
            ):
                fixture = db.execute("""INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                                      VALUES(?,?,10,20)""", (career, key)).lastrowid
                db.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                            home_score,away_score,managed_team_involved,raw_json)
                            VALUES(?,?,?,?,?,0,0,?,'{}')""", (self.cut, fixture, key, date, completed, managed))
                if key in ("previous", "today"):
                    included.append(fixture)
                if key == "scheduled":
                    scheduled = fixture
                if key == "other_career":
                    foreign = fixture
        first = self.call("recent_form", limit=1)
        self.assertEqual(first["items"][0]["temporal_identity"], {"fixture_id": included[-1]})
        self.assertEqual(first["items"][0]["value"]["home_score"], 0)
        reference = first["items"][0]["evidence_refs"][0]
        self.assertTrue(self.call("verify_evidence", reference=reference)["verified"])
        second = self.call("recent_form", cursor=first["next_cursor"])
        self.assertEqual({row["item_id"] for row in second["items"]}, {str(included[0]), str(self.match)})
        result = self.call("match_stats", fixture_id=scheduled)["items"][0]
        self.assertEqual((result["coverage"], result["value"]["home_score"]), ("absent", None))
        with self.assertRaisesRegex(ToolError, "fixture_unavailable"):
            self.call("match_stats", fixture_id=foreign)
        self.assertNotIn(str(foreign), {row["item_id"] for row in self.call("data_coverage")["items"]})

    def test_match_stats_does_not_expose_an_export_bound_to_a_foreign_career_cut(self):
        with self.db.transaction() as db:
            db.execute("UPDATE match_stat_exports SET snapshot_id=? WHERE id=?",
                       (self.fixture.b1.database_snapshot_id, self.export))
        result = self.call("match_stats", fixture_id=self.match)
        self.assertEqual([row["item_id"] for row in result["items"]], ["result"])

    def test_claims_must_match_value_provenance_revision_nature_and_scope(self):
        result = self.call("match_stats", fixture_id=self.match)
        score = evidence_claim(result, result["items"][0], "score")
        derived = self.call("data_coverage")
        coverage = evidence_claim(derived, derived["items"][0])
        player = self.call("player_progress", player_id=7)
        player_claim = evidence_claim(player, player["items"][0])
        reference = score["references"][0]
        seq = result["scope"]["import_sequence"]
        cases = [
            ("genuine score", score, seq, "verified"),
            ("right value wrong origin", {**score, "origin": "fc26_hub"}, seq, "mismatch:origin"),
            ("wrong score", {**score, "value": [0, 1]}, seq, "mismatch:value"),
            ("wrong number type", {**score, "value": [True, 0]}, seq, "mismatch:value"),
            ("missing proof", {**score, "references": [{**reference, "sha256": "1" * 64}]}, seq, "invalid_reference"),
            ("another player", {**player_claim, "entity": {**player_claim["entity"], "eaPlayerId": 8}},
             seq, "mismatch:entity"),
            ("another fixture", {**score, "entity": {"fixture_id": self.match + 1}}, seq, "mismatch:entity"),
            ("another cut", {**score, "scope": {**score["scope"], "snapshot_id": self.fixture.a1.database_snapshot_id}},
             seq, "fixture_unavailable"),
            ("later proof", score, seq - 1, "future_evidence"),
            ("derived as observed", {**coverage, "nature": "observed"}, seq, "mismatch:nature"),
            ("hypothesis as verified fact", {**score, "nature": "hypothesis"}, seq, "mismatch:nature"),
            ("outdated memory revision", {**score, "revision": "old"}, seq, "stale_revision"),
            ("valid reference wrong interpretation", {**score, "denominator": {"fixtures": 2}}, seq, "mismatch:denominator"),
            ("unverified free text", {**score, "text": "Extra statement"}, seq, "invalid_contract"),
        ]
        for label, claim, cutoff, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(validate_claim(self.tools, claim, through_sequence=cutoff), expected)

    def test_cut_scope_and_recycled_ea_id(self):
        with self.assertRaisesRegex(ToolError, "scope_denied"):
            self.call("career_context", career_id=self.fixture.b1.career_id)
        with self.assertRaisesRegex(ToolError, "scope_denied"):
            self.call("career_context", workspace="other")
        pkg = self.fixture.package("a", 3)
        (pkg.path / "players.csv").write_text("player_id,display_name,team_id,overall\n7,Other Player,10,72\n",
                                              encoding="utf-8")
        newer = self.fixture.load(pkg).database_snapshot_id
        with self.assertRaisesRegex(ToolError, "cut_unavailable"):
            self.call("career_context", snapshot_id=newer)
        with self.assertRaisesRegex(ToolError, "invalid_arguments"):
            self.call("player_progress", player_id=True)
        old = self.call("player_progress", player_id=7)["items"]
        self.tools = SportsTools(self.db.path, "lab", self.career, newer)
        rows = self.call("player_progress", player_id=7, snapshot_id=newer)["items"]
        self.assertEqual([row["source"]["snapshot_id"] for row in rows], [newer])
        self.assertTrue(rows[0]["temporal_identity"]["reusedEaId"])
        self.assertNotEqual(rows[0]["temporal_identity"]["key"], old[0]["temporal_identity"]["key"])

    def test_hub_revision_invalidates_cursor_and_history_excludes_provisional_evidence(self):
        token = "pmc_20261208_155531_5ad40054"
        with self.db.transaction() as db:
            pending = db.execute("""INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id)
                VALUES(?,'hub',10,20)""", (self.career,)).lastrowid
            db.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                managed_team_involved,home_penalties,away_penalties,raw_json)
                VALUES(?,?,'hub','2026-01-02',0,1,4,2,'{}')""", (self.cut, pending))
            db.execute("INSERT INTO hub_match_results VALUES(?,?,?,2,0,NULL,NULL,'W')", (self.cut, pending, token))
            db.execute("INSERT INTO hub_season_stat_batches VALUES(?,'one','[]')", (token,))
        observed = self.call("match_stats", fixture_id=pending)["items"][0]
        self.assertEqual(observed["origin"], "fc26_hub")
        self.assertIsNone(observed["value"]["home_penalties"])
        self.assertIsNone(observed["value"]["away_penalties"])
        first = self.call("match_stats", fixture_id=self.match, limit=1)
        with self.db.transaction() as db:
            db.execute("UPDATE hub_season_stat_batches SET content_hash='two' WHERE capture_id=?", (token,))
        with self.assertRaisesRegex(ToolError, "revision_changed"):
            self.call("match_stats", fixture_id=self.match, cursor=first["next_cursor"])
        self.fixture.load(self.fixture.package("a", 3))
        old = self.call("match_stats", fixture_id=pending)["items"][0]
        self.assertEqual((old["origin"], old["coverage"]), ("snapshot", "absent"))

    def test_partial_export_bounds_and_sqlite_write_protection(self):
        with self.db.transaction() as db:
            db.execute("UPDATE match_stat_exports SET export_status='partial_save_recovery' WHERE id=?", (self.export,))
            db.execute("UPDATE match_team_detailed_stats SET stats_json=? WHERE export_id=? AND team_index=0",
                       (json.dumps({"source": "fc26_save_mxif", "stats": {"shots_total": 0, "xg": .51}}), self.export))
        rows = self.call("match_stats", fixture_id=self.match)["items"]
        partial = next(row for row in rows if row["item_id"] == "0:shots")
        self.assertEqual((partial["origin"], partial["coverage"], partial["value"]), ("fc26_save_mxif", "partial", 0))
        self.assertFalse(any("npk" in row["metric_id"] for row in rows))
        for sql in ("DELETE FROM snapshots", "ATTACH ':memory:' AS injectable", "PRAGMA query_only=OFF"):
            with closing(open_read(self.db.path, Event())) as conn:
                with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized"):
                    conn.execute(sql)
        with patch.object(self.tools, "_context", return_value=([{"item_id": "x", "value": "x" * 65536}], [])):
            with self.assertRaisesRegex(ToolError, "payload_too_large"):
                self.call("career_context")
        cancel = Event()
        cancel.set()
        with self.assertRaisesRegex(ToolError, "cancelled"):
            self.tools.call("career_context", self.args, cancel)
        with closing(open_read(self.db.path, cancel)) as conn:
            with self.assertRaisesRegex(sqlite3.OperationalError, "interrupted"):
                conn.execute("""WITH RECURSIVE seq(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM seq WHERE n<100000)
                    SELECT SUM(n) FROM seq""")

    def test_stdio_real_subprocess_preserves_both_files_and_operational_rows(self):
        before = hashlib.sha256(self.db.path.read_bytes()).digest()
        files = sorted(str(p.relative_to(self.fixture.root)) for p in self.fixture.root.rglob("*") if p.is_file())
        with subprocess.Popen([sys.executable, "-B", "-m", "scripts.atlas_sports_mcp",
                               "--database", str(self.db.path), "--workspace", "lab", "--career-id", str(self.career),
                               "--through-snapshot", str(self.cut), "--immutable"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            replies = Queue()

            def read():
                for line in child.stdout:
                    replies.put(json.loads(line))

            Thread(target=read, daemon=True).start()

            def send(method, params=None, id_=None):
                message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
                if id_ is not None:
                    message["id"] = id_
                child.stdin.write(encode(message) + b"\n")
                child.stdin.flush()
                return replies.get(timeout=5) if id_ is not None else None

            try:
                self.assertEqual(send("initialize", {"protocolVersion": "2025-11-25"}, 1)["result"]["protocolVersion"],
                                 "2025-11-25")
                send("notifications/initialized")
                listed = send("tools/list", id_=2)["result"]["tools"]
                self.assertEqual({tool["name"] for tool in listed},
                                 {"career_context", "data_coverage", "match_stats", "player_progress",
                                  "recent_form", "verify_evidence"})
                failure = send("tools/call", {"name": "sql", "arguments": {"sql": "DELETE FROM snapshots"}}, 3)
                self.assertEqual(failure["error"]["code"], -32602)
                result = send("tools/call", {"name": "match_stats", "arguments": {**self.args, "fixture_id": self.match}}, 4)
                self.assertFalse(result["result"]["isError"])
                self.assertEqual(result["result"]["structuredContent"]["items"][0]["value"]["home_score"], 1)
            finally:
                child.stdin.close()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            self.assertEqual(child.returncode, 0, child.stderr.read())
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).digest(), before)
        self.assertEqual(files, sorted(str(p.relative_to(self.fixture.root)) for p in self.fixture.root.rglob("*") if p.is_file()))

    def test_stdio_cancels_an_inflight_tool_and_accepts_a_later_ping(self):
        started = Event()

        class Blocking:
            def call(self, name, args, cancelled):
                started.set()
                if not cancelled.wait(5):
                    raise AssertionError("Cancellation not received.")
                raise ToolError("cancelled")

        output = io.BytesIO()
        stdio = Stdio(Blocking(), output)

        def message(method, id_=None, **params):
            msg = {"jsonrpc": "2.0", "method": method, "params": params}
            if id_ is not None:
                msg["id"] = id_
            stdio.message(msg)

        message("initialize", 1, protocolVersion="2025-11-25")
        message("notifications/initialized")
        message("tools/call", 2, name="career_context", arguments=self.args)
        self.assertTrue(started.wait(3))
        thread = stdio.pending[2]
        message("notifications/cancelled", requestId=2)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        message("ping", 3)
        self.assertEqual([json.loads(line)["id"] for line in output.getvalue().splitlines()], [1, 3])


if __name__ == "__main__":
    unittest.main()
