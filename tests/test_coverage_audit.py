"""Consumer reconciliation with a real SQLite schema and deliberately sparse data."""
from contextlib import closing, redirect_stderr
from http.server import ThreadingHTTPServer
import json
import io
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.request import urlopen

from atlas.coverage_audit import audit_career_coverage, audit_markdown
from atlas.db import Database
from atlas.monthly_reports import _monthly_player
from atlas.metric_evidence import fixture_evidence, snapshot_fixture_evidence
from atlas.server_http import ApiHandler


class CoverageAuditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "atlas.sqlite3"
        self.db = Database(self.path)
        self.conn = self.db.connect()
        self.addCleanup(self.conn.close)
        self.conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'a','a','A','',''),(2,'b','b','B','','')")
        for sid, career, sequence in ((1, 1, 1), (2, 1, 2), (3, 2, 1), (4, 1, 0)):
            self.conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                season_index,career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,import_sequence,
                content_hash,import_status,source_path,imported_at) VALUES(?,?,?,'1',1,'2025-08-10',20250810,100,'Club','',?,?,'imported','','')""",
                (sid, career, str(sid), sequence, str(sid)))
        for fid in range(10, 17):
            self.conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,1,?,100,200)", (fid, str(fid)))
            self.conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                competition_name,home_team_name,away_team_name,home_score,away_score,is_completed,managed_team_involved,raw_json)
                VALUES(?,?,?,'2025-08-10','League','Club','Rival',0,0,1,1,'{}')""", (4 if fid == 16 else 1, fid, str(fid)))
        self.export(1, 10, 1, shots=0)
        self.export(2, 11, 1, status="incomplete_participant_export")
        self.export(3, 12, 1, linkage="pending")
        self.export(4, 14, 2, shots=88)
        self.export(5, 15, 3, career=2, shots=99)
        self.export(6, 16, 4, shots=1)
        self.conn.commit()
        self.flags = patch.dict(os.environ, {"ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": "0",
                         "ATLAS_SAVE_PASSING_COMPARISON": "0", "ATLAS_SAVE_SHOOTING_DEFENDING_COMPARISON": "0"})
        self.flags.start()
        self.addCleanup(self.flags.stop)

    def export(self, eid, fid, sid, *, career=1, status="complete_participant_export", linkage="linked", shots=None):
        self.conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,
            snapshot_id,export_status,linkage_status,team0_ea_id,team1_ea_id,imported_at)
            VALUES(?,?,?,?,?,?,?,?,100,200,'')""", (eid, str(eid), str(eid), career, fid, sid, status, linkage))
        if shots is not None:
            for index, team in ((0, 100), (1, 200)):
                self.conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,?,?,?)",
                                  (eid, index, team, json.dumps({"shots": shots, "passes": 0, "passes_completed": 0})))

    def metric(self, audit, consumer, indicator):
        return next(row for row in audit["consumers"][consumer]["metrics"] if row["indicatorId"] == indicator)

    def test_states_cutoff_foreign_career_zero_and_rotation_universe(self):
        self.export(8, None, 1, linkage="pending")
        audit = audit_career_coverage(self.conn, 1, 1)
        self.assertEqual(audit["fixtureIds"], [10, 11, 12, 13, 14, 15])
        self.assertEqual(audit["evidenceStates"], {"complete": 1, "partial": 1, "unlinked": 1, "absent": 3})
        self.assertEqual([row["exportId"] for row in audit["unassignedExports"]], [8])
        shots = self.metric(audit, "match", "detail.shots")
        self.assertEqual(shots["fixtureIds"], [10])
        self.assertEqual(shots["zeroFixtureIds"], [10])
        self.assertEqual(shots["denominator"]["value"], 1)
        self.assertEqual(shots["missingFixtureIds"], [11, 12, 13, 14, 15])
        self.assertEqual(audit["consumers"]["rotation"]["outsideSelectedSnapshot"], [16])
        self.assertTrue(any(row["kind"] == "fixture_universe" for row in audit["differences"]))
        self.assertFalse(audit["consumers"]["rotation"]["comparisonEligible"])
        self.assertTrue(audit["consumers"]["rotation"]["excludedFromGroups"])
        self.assertIn("# Conferência de cobertura", audit_markdown(audit))
        self.assertNotIn("detail.saves", [r["indicatorId"] for r in audit["consumers"]["temporal"]["metrics"]])
        self.assertIn("save-player.through_passes_completed", audit["consumers"]["temporal"]["outsideTeamAuditIndicatorIds"])

    def test_pair_denominator_zero_is_not_a_zero_percent(self):
        audit = audit_career_coverage(self.conn, 1, 1)
        accuracy = self.metric(audit, "commission", "commission-team.pass_accuracy_pct")
        self.assertEqual(accuracy["fixtureIds"], [10])
        self.assertEqual(accuracy["denominator"], {"kind": "passes", "value": 0})
        self.assertIsNone(accuracy["value"])
        self.assertEqual(accuracy["zeroMatches"], 0)

    def test_read_only_and_enclosing_transaction_preserved(self):
        self.conn.execute("UPDATE careers SET display_name='Pending' WHERE id=1")
        audit_career_coverage(self.conn, 1, 1)
        self.assertTrue(self.conn.in_transaction)
        self.conn.rollback()
        self.assertEqual(self.conn.execute("SELECT display_name FROM careers WHERE id=1").fetchone()[0], "A")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as conn:
            self.assertFalse(conn.in_transaction)
            changes = conn.total_changes
            audit_career_coverage(conn, 1, 1)
            self.assertEqual(changes, conn.total_changes)
            self.assertFalse(conn.in_transaction)
            self.assertIsNone(conn.row_factory)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM careers")

    def test_invalid_career_snapshot_and_team(self):
        for career, snapshot in ((2, 1), (1, 999)):
            with self.assertRaises(ValueError):
                audit_career_coverage(self.conn, career, snapshot)
        self.conn.execute("UPDATE snapshots SET managed_team_ea_id=NULL WHERE id=1")
        with self.assertRaises(ValueError):
            audit_career_coverage(self.conn, 1, 1)

    def test_empty_universe_does_not_claim_full_coverage_or_invent_metrics(self):
        audit = audit_career_coverage(self.conn, 2, 3)
        self.assertEqual(audit["fixtureCount"], 0)
        self.assertEqual(audit["status"], "empty")
        self.assertEqual(audit["evidenceStates"], dict.fromkeys(("complete", "partial", "unlinked", "absent"), 0))
        self.assertIsNone(self.metric(audit, "commission", "commission-team.shots_per_match")["value"])
        self.assertEqual(audit["monthlyDenominators"], [])

    def test_later_snapshot_makes_later_export_eligible_only_in_its_cutoff(self):
        self.conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
            competition_name,is_completed,managed_team_involved,raw_json)
            SELECT 2,fixture_id,fixture_key,date,competition_name,is_completed,managed_team_involved,raw_json
            FROM fixture_observations WHERE snapshot_id=1""")
        early = audit_career_coverage(self.conn, 1, 1)
        late = audit_career_coverage(self.conn, 1, 2)
        self.assertNotIn(14, self.metric(early, "match", "detail.shots")["fixtureIds"])
        self.assertIn({"fixtureId": 14, "value": 88}, self.metric(late, "match", "detail.shots")["values"])
        self.assertNotIn(15, self.metric(late, "match", "detail.shots")["fixtureIds"])

    def test_real_http_response_keeps_snapshot_and_catalogue_contract(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
        server.state = SimpleNamespace(database=SimpleNamespace(path=self.path))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(ApiHandler, "_log_slow_request"):
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/careers/1/coverage-audit?snapshot_id=1", timeout=10) as response:
                    audit = json.load(response)
            self.assertEqual(audit["snapshotId"], 1)
            self.assertEqual(audit["careerId"], 1)
            from atlas.indicator_catalog import VERSION
            self.assertEqual(audit["catalogVersion"], VERSION)
            self.assertEqual(audit["evidenceStates"]["unlinked"], 1)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_monthly_denominator_reports_strict_gate_from_real_producer(self):
        # CAT-05: two detailed rows, one without minutes; history minutes must
        # not turn this into a published monthly /90.
        player = _monthly_player({"playerEaId": 7, "position": "ST"}, [
            {"fixtureId": 10, "minutes": 30, "detail": {"shots": 2, "minutes_played": 30}},
            {"fixtureId": 11, "minutes": 90, "detail": {"shots": 4}},
        ], None)
        report = {"careerId": 1, "careerFingerprint": "a", "seasonIndex": 1, "snapshotId": 1,
                  "snapshotCareerDate": "2025-08-10", "teamEaId": 100, "teamName": "Club", "fixtureCount": 0,
                  "playerCount": 1, "months": [{"month": "2025-08", "matches": [], "players": [player]}]}
        with patch("atlas.coverage_audit.build_season_report", return_value=report):
            audit = audit_career_coverage(self.conn, 1, 1)
        metric = next(row for row in audit["monthlyDenominators"] if row["indicatorId"] == "monthly-per90.shots")
        self.assertIsNone(metric["value"])
        self.assertIsNone(metric["denominatorMinutes"])
        self.assertEqual(metric["fieldMatches"], 2)
        self.assertEqual(metric["minutesMatches"], 1)
        self.assertEqual(metric["pairedPositiveMinutes"], 30)
        self.assertEqual(metric["pairedPositiveMinuteFixtureIds"], [10])

    def test_http_requires_explicit_cutoff_and_uses_read_only_database(self):
        handler = ApiHandler.__new__(ApiHandler)
        handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=self.path)))
        handler._json = Mock()
        for query in ({}, {"snapshot_id": ["1", "2"]}, {"snapshot_id": ["bad"]},
                      {"snapshot_id": ["0"]}, {"snapshot_id": ["1.9"]}, {"snapshot_id": ["inf"]},
                      {"snapshot_id": ["1"], "season_index": ["1"]}):
            with self.assertRaises(ValueError):
                handler._api_get("/api/careers/1/coverage-audit", query)
        handler._api_get("/api/careers/1/coverage-audit", {"snapshot_id": ["1"]})
        self.assertEqual(handler._json.call_args.args[0]["snapshotId"], 1)
        self.assertFalse(handler._json.call_args.kwargs["apply_presentation"])

    def test_cli_exports_markdown_and_refuses_database_or_wal_as_output(self):
        from scripts.audit_career_coverage import main
        target = self.path.parent / "coverage.md"
        argv = ["audit", "--database", str(self.path), "--career-id", "1", "--snapshot-id", "1",
                "--format", "markdown", "--output", str(target)]
        before = self.path.read_bytes()
        with patch("sys.argv", argv):
            self.assertEqual(main(), 0)
        self.assertIn("# Conferência de cobertura", target.read_text(encoding="utf-8"))
        self.assertIn("snapshot 1", target.read_text(encoding="utf-8"))
        self.assertEqual(before, self.path.read_bytes())
        for output in (str(self.path), str(self.path) + "-wal", str(self.path) + "-shm"):
            with patch("sys.argv", argv[:-1] + [output]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as failure:
                    main()
            self.assertEqual(failure.exception.code, 2)

    def test_optional_save_projection_flag_cutoff_and_complete_export_priority(self):
        fields = {"shots": 0, "shots_on_target": 0, "blocks": 0, "clearances": 0, "aerial_duels_won": 0}
        saved = {"shootingAndDefending": {side: {"team": fields, "players": {"7": fields}}
                                          for side in ("home", "away")}}
        self.conn.execute("INSERT INTO fc26_save_possession VALUES(13,1,'hash',50,50)")
        self.conn.execute("INSERT INTO fc26_save_passing_comparison VALUES(13,'reader',?)", (json.dumps(saved),))
        early = dict(self.conn.execute("SELECT * FROM snapshots WHERE id=1").fetchone())
        for enabled in ("0", "1"):
            with patch.dict(os.environ, {"ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": enabled}):
                audit = audit_career_coverage(self.conn, 1, 1)
                shots = self.metric(audit, "match", "save-optional.shots")
                self.assertEqual(shots["zeroFixtureIds"], [13] if enabled == "1" else [])
                self.assertFalse(any(row["kind"] == "save_projection" for row in audit["differences"]))
                evidence = next(row["evidence"] for row in snapshot_fixture_evidence(self.conn, early) if row["fixtureId"] == 13)
                self.assertEqual(evidence["state"], "absent")
                if enabled == "1":
                    values = {row["key"]: row for row in evidence["teams"][0]["indicators"]}
                    for field in fields:
                        self.assertEqual(values[field]["value"], 0)
                        self.assertEqual(values[field]["source"]["sourceSnapshotId"], 1)
                    # The lower-level Partida builder also works without a
                    # possession payload, using reconciled side identity.
                    from atlas.fc26_save_comparison import fixture_save_stat_sources
                    fallback = fixture_save_stat_sources(self.conn, early, 13, None)["saveShootingDefendingFallback"]
                    direct = fixture_evidence(early, 13, save_shooting_defending=fallback)
                    self.assertEqual(direct["teams"][0]["teamEaId"], 100)
        with patch.dict(os.environ, {"ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK": "1"}):
            self.export(7, 13, 1, shots=3)
            audit = audit_career_coverage(self.conn, 1, 1)
            self.assertEqual(self.metric(audit, "match", "save-optional.shots")["coveredMatches"], 0)
            self.assertIn({"fixtureId": 13, "value": 3}, self.metric(audit, "match", "detail.shots")["values"])
            self.conn.execute("DELETE FROM match_team_detailed_stats WHERE export_id=7 AND team_index=1")
            audit = audit_career_coverage(self.conn, 1, 1)
            self.assertEqual(next(row["state"] for row in audit["fixtures"] if row["fixtureId"] == 13), "partial")
            self.assertFalse(any(row["kind"] == "save_projection" for row in audit["differences"]))
            # A saved record arriving after the cutoff must not leak backwards.
            self.conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,is_completed,managed_team_involved,raw_json) VALUES(2,13,'13',1,1,'{}')")
            self.conn.execute("UPDATE fc26_save_possession SET snapshot_id=2 WHERE fixture_id=13")
            self.assertNotIn(13, self.metric(audit_career_coverage(self.conn, 1, 1), "match", "save.possession_pct")["fixtureIds"])


if __name__ == "__main__":
    unittest.main()
