"""Exercise real imports, queue claims and report publication on a disposable database."""

import io
import json
import threading
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import URLError

from atlas.automatic_match_reports import (
    AutomaticMatchReportWorker, PROVIDER_RETRY_DELAYS, activate_automatic_match_reports, automatic_match_status,
)
from atlas.career_reset import CareerResetService
from atlas.match_stats_importer import MatchStatsImporter
from atlas.server_http import ApiHandler
from atlas.watcher import HotFolderWatcher
from tests import test_operational_recovery as samples


class AutomaticMatchReportTests(unittest.TestCase):
    def setUp(self):
        self.fixture = samples.OperationalRecoveryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.db = self.fixture.db
        self.career = self.fixture.a1.career_id
        self.worker = AutomaticMatchReportWorker(self.db)
        self.enterContext(patch.dict("os.environ", {"ATLAS_AUTO_MATCH_ANALYSIS": "1"}))
        with patch("atlas.automatic_match_reports.time.time", return_value=datetime(2026, 1, 3, tzinfo=timezone.utc).timestamp()):
            activate_automatic_match_reports(self.db)
        self.enterContext(patch("atlas.commission.resolve_report_model", return_value=("gemini", "test-selected", "synthetic")))
        self.enterContext(patch("atlas.commission.read_llm_config", return_value={
            "provider": "gemini", "keys": {"gemini": "synthetic"}, "cloud_consent": True, "cloud_failover_consent": False,
        }))
        self.provider = self.enterContext(patch("atlas.commission._cloud_report_payload", side_effect=self.response))
        self.enterContext(patch("atlas.commission.urllib.request.urlopen", side_effect=AssertionError("No external calls")))

    def response(self, *args, **kwargs):
        return ({"summary": {"text": "Partida registrada no Atlas.", "kind": "fact", "fact_refs": ["match"]},
                 "observations": [], "recommendations": [], "strengths": [], "development_areas": [],
                 "training_suggestions": [], "information_requests": [], "formation": None}, "unit-responder")

    def import_match(self, day=3, *, completed=True, date="2026-01-03", key="scheduled", career="a", exported_at=None):
        pkg = self.fixture.package(career, day)
        if exported_at:
            pkg.manifest["ordering"]["exportedAtUtc"] = exported_at
        score = "2,0" if completed else ","
        (pkg.path / "fixtures.csv").write_text(
            "fixture_key,date,home_team_id,away_team_id,home_team_name,away_team_name,is_completed,managed_team_involved,home_score,away_score\n"
            f"{key},{date},10,20,Club,Rival,{int(completed)},1,{score}\n", encoding="utf-8",
        )
        imported = self.fixture.load(pkg)
        return imported.database_snapshot_id, pkg

    def queue(self):
        with self.db.connect() as conn:
            return conn.execute("SELECT * FROM automatic_match_reports ORDER BY fixture_id").fetchall()

    def state(self, cut, known=""):
        job, = self.queue()
        with self.db.connect() as conn:
            return automatic_match_status(conn, self.career, job["fixture_id"], cut, known)

    def due(self):
        with self.db.transaction() as conn:
            conn.execute("UPDATE automatic_match_reports SET ready_at=0")

    def complete_export(self, method="manual_verified", hub_snapshot=None):
        job, = self.queue()
        with self.db.transaction() as conn:
            export_id = conn.execute(
                """INSERT INTO match_stat_exports(external_export_id,content_hash,export_status,imported_at)
                   VALUES('detail','complete-hash','complete_participant_export','2026-01-03')"""
            ).lastrowid
            conn.executemany("INSERT INTO match_team_detailed_stats(export_id,team_index,stats_json) VALUES(?,?,?)", [
                (export_id, 0, json.dumps({"goals_derived": 2, "shots": 5})),
                (export_id, 1, json.dumps({"goals_derived": 0, "shots": 2})),
            ])
            if hub_snapshot is not None:
                conn.execute("""INSERT INTO hub_match_results(snapshot_id,fixture_id,capture_id,home_score,away_score,managed_team_result)
                                VALUES(?,?,'test-hub',2,0,'W')""", (hub_snapshot, job["fixture_id"]))
                MatchStatsImporter._activate_fixture_export(conn, export_id, career_id=self.career, fixture_id=job["fixture_id"],
                    snapshot_id=hub_snapshot, confidence=1.0, mapping={0: 10, 1: 20}, method=method)
        if hub_snapshot is None:
            MatchStatsImporter(self.db).link_export(self.career, {
                "exportId": export_id, "fixtureId": job["fixture_id"], "team0EaId": 10, "team1EaId": 20,
            })
        return export_id

    def test_wait_and_update_once_when_complete_matchstats_is_late(self):
        confirmed_at = time.time()
        with patch("atlas.automatic_match_reports.time.time", return_value=confirmed_at):
            cut, package = self.import_match()
        self.assertEqual(self.fixture.importer.import_validated(package, root=None, move_after=False).status, "duplicate")
        self.assertEqual(self.state(cut)["state"], "waiting_matchstats")
        with patch("atlas.automatic_match_reports.time.time", return_value=confirmed_at + 59):
            self.assertFalse(self.worker.run_once())
        with patch("atlas.automatic_match_reports.time.time", return_value=confirmed_at + 60):
            self.assertTrue(self.worker.run_once())
        limited = self.state(cut)
        self.assertEqual((limited["state"], limited["complete"]), ("ready", False))
        self.assertIn("matchstats_missing", {fact["id"] for fact in limited["result"]["fact_catalog"]})
        self.complete_export()
        waiting = self.state(cut)
        self.assertEqual((waiting["state"], waiting["revision"]), ("queued", limited["revision"]))
        self.assertNotIn("result", self.state(cut, known=waiting["revision"]))
        self.assertTrue(self.worker.run_once())
        full = self.state(cut)
        self.assertTrue(full["complete"])
        self.assertIn("matchstats", {fact["id"] for fact in full["result"]["fact_catalog"]})
        self.assertFalse(self.worker.run_once())
        self.assertEqual(self.provider.call_count, 2)

    def test_hub_promotion_releases_wait_and_manual_request_joins_automatic_job(self):
        hub_cut, _ = self.import_match(completed=False)
        cut, _ = self.import_match(4)
        export_id = self.complete_export("hub_fixture_verified", hub_snapshot=hub_cut)
        self.assertEqual(self.state(cut)["state"], "waiting_matchstats")
        self.assertFalse(self.worker.run_once())
        MatchStatsImporter(self.db)._promote_hub_links()
        self.assertEqual(self.state(cut)["state"], "queued")
        payloads = []
        handler = SimpleNamespace(state=SimpleNamespace(database=self.db), _json=payloads.append)
        job, = self.queue()
        ApiHandler._api_post(handler, f"/api/careers/{self.career}/commission/report-jobs",
                             {"mode": "match", "snapshot_id": cut, "fixture_id": job["fixture_id"]})
        self.assertEqual(payloads[0], {"job_id": job["job_id"], "status": "queued", "automatic": True})
        self.assertTrue(self.worker.run_once())
        self.assertTrue(self.state(cut)["complete"])
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT snapshot_id FROM match_stat_exports WHERE id=?", (export_id,)).fetchone()[0], cut)
        self.assertEqual(self.provider.call_count, 1)

    def link_live_hub(self, hub_cut, imported_at):
        with self.db.transaction() as conn:
            fixture_id = conn.execute(
                "SELECT fixture_id FROM fixture_observations WHERE snapshot_id=? AND fixture_key='scheduled'",
                (hub_cut,),
            ).fetchone()["fixture_id"]
            capture = "pmc_20260103_120000_01234567"
            export_id = conn.execute(
                """INSERT INTO match_stat_exports(external_export_id,content_hash,export_status,imported_at,pipeline_capture_id)
                   VALUES('live','live-hash','complete_participant_export',?,?)""", (imported_at, capture),
            ).lastrowid
            conn.executemany("INSERT INTO match_team_detailed_stats(export_id,team_index,stats_json) VALUES(?,?,?)", [
                (export_id, 0, json.dumps({"goals_derived": 2, "shots": 5})),
                (export_id, 1, json.dumps({"goals_derived": 0, "shots": 2})),
            ])
            conn.execute("""INSERT INTO hub_match_results(snapshot_id,fixture_id,capture_id,home_score,away_score,managed_team_result)
                            VALUES(?,?,?,?,?,?)""", (hub_cut, fixture_id, capture, 2, 0, 'W'))
            MatchStatsImporter._activate_fixture_export(
                conn, export_id, career_id=self.career, fixture_id=fixture_id,
                snapshot_id=hub_cut, confidence=1.0, mapping={0: 10, 1: 20}, method="hub_fixture_verified",
            )
        return fixture_id

    def test_verified_hub_match_generates_once_before_snapshot_promotion(self):
        hub_cut, _ = self.import_match(completed=False)
        self.link_live_hub(hub_cut, "2026-01-03T12:00:00Z")
        self.assertEqual(self.state(hub_cut)["state"], "queued")
        self.assertTrue(self.worker.run_once())
        live = self.state(hub_cut)
        self.assertTrue(live["complete"])
        facts = {f["id"]: f for f in live["result"]["fact_catalog"]}
        self.assertEqual(facts["match"]["value"]["score"], [2, 0])
        self.assertEqual(facts["match"]["source"], "Verified FC26 Hub result")
        cut, _ = self.import_match(4)
        MatchStatsImporter(self.db)._promote_hub_links()
        self.assertFalse(self.worker.run_once())
        self.assertEqual(self.state(cut)["revision"], live["revision"])
        self.assertEqual(self.state(hub_cut, live["revision"]), {"state": "missing"})
        self.assertEqual(self.provider.call_count, 1)

    def test_activation_can_enqueue_one_existing_hub_fixture_with_local_model(self):
        hub_cut, _ = self.import_match(completed=False)
        fixture_id = self.link_live_hub(hub_cut, "2026-01-02T21:00:00Z")
        self.assertEqual(self.queue(), [])
        activate_automatic_match_reports(self.db, local_model="qwen3.5:9b", fixture_id=fixture_id)
        with patch("atlas.commission.get_commission_report_for_database", return_value={}) as generate:
            self.assertTrue(self.worker.run_once())
        self.assertEqual(generate.call_args.kwargs["_local_model"], "qwen3.5:9b")
        self.assertEqual(generate.call_args.kwargs["fixture_id"], fixture_id)

    def configure_local_hub_job(self):
        cut, _ = self.import_match(completed=False)
        fixture_id = self.link_live_hub(cut, "2026-01-03T12:00:00Z")
        activate_automatic_match_reports(self.db, local_model="qwen3.5:9b", fixture_id=fixture_id)
        return cut

    def ollama_response(self, request, *, timeout):
        self.assertTrue(request.full_url.startswith("http://127.0.0.1:11434/"))
        if request.full_url.endswith("/api/tags"):
            return io.BytesIO(b'{"models":[{"name":"qwen3.5:9b","size":1}]}')
        self.assertTrue(request.full_url.endswith("/api/chat"))
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "qwen3.5:9b")
        prompt = json.loads(payload["messages"][1]["content"])
        self.assertNotIn("_report_player_rows", prompt)
        self.assertIn("matchstats", {item["id"] for item in prompt["facts"]})
        return io.BytesIO(json.dumps({"message": {"content": json.dumps(self.response()[0])}}).encode())

    def test_local_provider_can_recover_after_the_original_retry_budget(self):
        cut = self.configure_local_hub_job()
        job_id = self.queue()[0]["job_id"]
        now = time.time()
        with patch("atlas.commission.urllib.request.urlopen", side_effect=URLError(ConnectionRefusedError())):
            for attempt, delay in enumerate(PROVIDER_RETRY_DELAYS, 1):
                with patch("atlas.automatic_match_reports.time.time", return_value=now):
                    self.assertTrue(self.worker.run_once())
                job = self.queue()[0]
                self.assertEqual((job["state"], job["attempts"], job["ready_at"]), ("queued", attempt, now + delay))
                now += delay
        with patch("atlas.automatic_match_reports.time.time", return_value=now), patch(
            "atlas.commission.urllib.request.urlopen", side_effect=self.ollama_response,
        ):
            self.assertTrue(self.worker.run_once())
            self.assertFalse(self.worker.run_once())
        status = self.state(cut)
        self.assertEqual((status["state"], status["complete"]), ("ready", True))
        self.assertEqual(status["result"]["provider"], "ollama")
        self.assertEqual(self.queue()[0]["job_id"], job_id)

    def test_local_permanent_model_failure_is_not_retried(self):
        cut = self.configure_local_hub_job()
        with patch("atlas.commission.urllib.request.urlopen", return_value=io.BytesIO(b'{"models": []}')) as http:
            with self.assertLogs("atlas.automatic_match_reports", level="WARNING") as logs:
                self.assertTrue(self.worker.run_once())
            self.assertFalse(self.worker.run_once())
        self.assertEqual(http.call_count, 1)
        self.assertIn("reason=model_not_installed", logs.output[0])
        self.assertEqual(self.state(cut)["state"], "failed")
        self.assertEqual(self.queue()[0]["attempts"], 1)

    def test_local_timeout_invalid_json_and_rejected_claims_do_not_publish(self):
        cut = self.configure_local_hub_job()
        rejected, _ = self.response()
        rejected["summary"]["fact_refs"] = ["invented"]
        cases = (
            ("inference_timeout", TimeoutError()),
            ("invalid_response", '{"summary":'),
            ("validation_failed", json.dumps(rejected)),
        )
        for reason, response in cases:
            with self.subTest(reason=reason):
                def respond(request, *, timeout):
                    if request.full_url.endswith("/api/tags"):
                        return self.ollama_response(request, timeout=timeout)
                    if isinstance(response, Exception):
                        raise response
                    return io.BytesIO(json.dumps({"message": {"content": response}}).encode())

                self.due()
                with patch("atlas.commission.urllib.request.urlopen", side_effect=respond), self.assertLogs(
                    "atlas.automatic_match_reports", level="WARNING",
                ) as logs:
                    self.assertTrue(self.worker.run_once())
                self.assertIn(f"reason={reason}", logs.output[0])
                self.assertNotIn("result", self.state(cut))
        self.assertEqual(self.state(cut)["state"], "failed")

    def test_late_complete_report_cannot_escape_its_snapshot_cut(self):
        initial_cut, _ = self.import_match()
        self.due()
        self.assertTrue(self.worker.run_once())
        limited = self.state(initial_cut)
        later_cut, _ = self.import_match(4)
        self.complete_export()
        self.assertTrue(self.worker.run_once())
        self.assertEqual(self.state(later_cut)["snapshot_id"], later_cut)
        historical = self.state(initial_cut)
        self.assertEqual((historical["state"], historical["revision"]), ("historical", limited["revision"]))
        self.assertFalse(historical["complete"])
        CareerResetService(self.db).reset_to_snapshot(self.career, initial_cut)
        self.assertEqual(self.state(initial_cut)["revision"], limited["revision"])
        self.assertEqual(self.state(initial_cut)["state"], "ready")

    def test_provisional_hub_export_is_not_used_if_the_deadline_expires_before_promotion(self):
        hub_cut, _ = self.import_match(completed=False)
        cut, _ = self.import_match(4)
        self.complete_export("hub_fixture_verified", hub_snapshot=hub_cut)
        self.due()
        self.assertTrue(self.worker.run_once())
        self.assertFalse(self.state(cut)["complete"])
        MatchStatsImporter(self.db)._promote_hub_links()
        self.assertTrue(self.worker.run_once())
        self.assertTrue(self.state(cut)["complete"])

    def test_committed_hub_promotion_wakes_idle_worker_even_if_the_scan_fails_later(self):
        hub_cut, _ = self.import_match(completed=False)
        cut, _ = self.import_match(4)
        self.complete_export("hub_fixture_verified", hub_snapshot=hub_cut)
        self.due()
        self.assertTrue(self.worker.run_once())
        self.assertFalse(self.state(cut)["complete"])

        idle, generating = threading.Event(), threading.Event()
        real_wait = self.worker._wake.wait

        def observe_wait(timeout=None):
            if timeout is None:
                idle.set()
            return real_wait(timeout)

        def respond(*args, **kwargs):
            generating.set()
            return self.response(*args, **kwargs)

        self.provider.side_effect = respond
        self.enterContext(patch.object(self.worker._wake, "wait", side_effect=observe_wait))
        self.worker.start()
        self.addCleanup(self.worker.stop)
        self.assertTrue(idle.wait(3))
        importer = MatchStatsImporter(self.db)
        watcher = HotFolderWatcher(self.fixture.importer, match_stats_importer=importer)
        with patch("atlas.watcher.read_snapshot_root", return_value=None), \
                patch.object(importer, "roots", return_value=[]), \
                patch("atlas.match_stats_importer.import_hub_season_stats", side_effect=OSError("later scan stage")):
            watcher.scan_once(read_save=False)

        self.assertTrue(generating.wait(3), "the promoted job was committed without a wake-up")
        self.worker.stop()
        self.assertTrue(self.state(cut)["complete"])

    def test_snapshot_queue_wakes_only_after_commit_and_ignores_duplicate(self):
        from atlas.automatic_match_reports import record_completed_matches

        wake = self.db.automatic_reports_wake
        self.assertFalse(wake.is_set())
        cut, _ = self.import_match()
        self.assertTrue(wake.is_set())
        wake.clear()
        with self.db.transaction() as conn:
            record_completed_matches(conn, self.career, cut)
        self.assertFalse(wake.is_set())

        with self.assertRaisesRegex(ValueError, "rollback"):
            with self.db.transaction() as conn:
                conn.execute("DELETE FROM automatic_match_reports")
                record_completed_matches(conn, self.career, cut)
                self.assertFalse(wake.is_set())
                raise ValueError("rollback")
        self.assertFalse(wake.is_set())
        self.assertEqual(len(self.queue()), 1)

    def test_link_during_inference_reschedules_without_publishing_limited_report(self):
        cut, _ = self.import_match()
        self.due()

        def respond(*args, **kwargs):
            self.complete_export()
            return self.response(*args, **kwargs)

        self.provider.side_effect = respond
        self.assertTrue(self.worker.run_once())
        status = self.state(cut)
        self.assertEqual(status["state"], "queued")
        self.assertNotIn("result", status)
        self.provider.side_effect = self.response
        self.assertTrue(self.worker.run_once())
        self.assertTrue(self.state(cut)["complete"])

    def test_hub_promoted_during_inference_publishes_only_the_new_cut(self):
        hub_cut, _ = self.import_match(completed=False)
        fixture_id = self.link_live_hub(hub_cut, "2026-01-03T12:00:00Z")
        promoted_cut = None

        def respond(*args, **kwargs):
            nonlocal promoted_cut
            promoted_cut, _ = self.import_match(4)
            MatchStatsImporter(self.db)._promote_hub_links()
            return self.response(*args, **kwargs)

        self.provider.side_effect = respond
        self.assertTrue(self.worker.run_once())
        self.assertEqual(self.state(hub_cut), {"state": "missing", "complete": False})
        self.assertEqual(self.state(promoted_cut)["state"], "queued")
        self.provider.side_effect = self.response
        self.assertTrue(self.worker.run_once())
        self.assertEqual(self.state(promoted_cut)["state"], "ready")
        self.assertFalse(self.worker.run_once())
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT snapshot_id FROM technical_commission_report_cache WHERE mode='match' AND scope_key=?",
                (f"fixture:{fixture_id}",),
            ).fetchall()
        self.assertEqual([row["snapshot_id"] for row in rows], [promoted_cut])

    def test_restart_recovers_a_claim_and_retries_without_losing_the_job(self):
        cut, _ = self.import_match()
        self.due()
        with self.db.transaction() as conn:
            conn.execute("UPDATE automatic_match_reports SET state='running',claim_token='prior-instance'")
        with patch.object(self.worker, "_run"):
            self.worker.start()
            self.worker.stop()
        self.assertEqual(self.state(cut)["state"], "queued")
        self.provider.side_effect = TimeoutError("test timeout")
        for _ in range(3):
            self.due()
            self.assertTrue(self.worker.run_once())
        self.assertEqual(self.state(cut)["state"], "failed")
        self.assertFalse(self.worker.run_once())

    def test_history_and_first_snapshot_are_not_enqueued(self):
        self.import_match(date="2026-01-01", key="historic")
        self.import_match(4, key="older-export", exported_at="2026-01-02T21:00:00Z")
        self.import_match(5, key="first-career-match", career="new")
        self.assertEqual(self.queue(), [])

    def test_background_inference_leaves_sqlite_writer_available(self):
        cut, _ = self.import_match()
        self.due()
        entered, release = threading.Event(), threading.Event()

        def respond(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test provider barrier")
            return self.response(*args, **kwargs)

        self.provider.side_effect = respond
        self.worker.start()
        try:
            self.assertTrue(entered.wait(5))
            self.assertEqual(self.state(cut)["state"], "running")
            self.import_match(4, completed=False)
        finally:
            release.set()
            self.worker.stop()
        self.assertEqual(self.state(cut)["state"], "ready")

    def test_idle_worker_sleeps_until_notified_and_keeps_existing_deadline(self):
        waiting = threading.Event()
        intervals = []
        real_wait = self.worker._wake.wait

        def observe_wait(timeout=None):
            intervals.append(timeout)
            waiting.set()
            return real_wait(timeout)

        self.enterContext(patch.object(self.worker._wake, "wait", side_effect=observe_wait))
        self.worker.start()
        self.addCleanup(self.worker.stop)
        self.assertTrue(waiting.wait(3))
        self.assertEqual(intervals, [None])
        cut, _ = self.import_match()
        with self.db.transaction() as conn:
            conn.execute("UPDATE automatic_match_reports SET ready_at=?", (time.time() + 0.2,))
        self.worker.notify()
        deadline = time.monotonic() + 5
        while self.state(cut)["state"] != "ready" and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.state(cut)["state"], "ready")
        self.assertEqual(self.provider.call_count, 1)
        self.assertTrue(any(interval is not None and interval > 0 for interval in intervals))

    def test_reset_removes_the_rolled_back_match_and_its_pending_work(self):
        self.import_match()
        CareerResetService(self.db).reset_to_snapshot(self.career, self.fixture.a2.database_snapshot_id)
        self.assertEqual(self.queue(), [])
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reset_notifies_when_a_retained_match_needs_another_report(self):
        retained, _ = self.import_match()
        later, _ = self.import_match(4)
        self.complete_export()
        self.assertTrue(self.worker.run_once())
        self.assertTrue(self.state(later)["complete"])
        wake = self.db.automatic_reports_wake
        wake.clear()
        CareerResetService(self.db).reset_to_snapshot(self.career, retained)
        self.assertEqual(self.state(retained)["state"], "queued")
        self.assertTrue(wake.is_set())
