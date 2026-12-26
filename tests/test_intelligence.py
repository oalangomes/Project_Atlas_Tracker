"""Host and HTTP contracts. Sporting quality requires the separate real checkpoint runs."""
from concurrent.futures import CancelledError
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.intelligence import Department, TITLES, digest, encode, factual_highlights, validate
from atlas.intelligence_engine import EngineError, SECTIONS
from atlas.intelligence_memory import DepartmentMemory
from atlas.server_http import AtlasHttpServer

BODY = {"career_id": 1, "snapshot_id": 10, "model": "local:test", "agent": "player", "player_id": 5}
PRODUCT = {"identity": "1:5:1", "facts": {"profile": {"overall": 70}},
           "evidence": {"profile": {"tool": "get_player_profile"},
                        "contexto": {"context": {"data_revision": "edition-revision"}}},
           "limitations": ["cobertura parcial"]}
RESULT = {"native_agent": "player-analyst", "sections": [
    {"title": title, "text": "<b>interpretação</b>", "refs": ["profile"]} for title in SECTIONS.values()]}


def cut(job, event):
    sid = job["snapshot_id"]
    return dict(club=1, club_name="Club", season_index=2, career_date="2026-12-10",
                import_sequence=sid, source_hash=str(sid), period_start="2026-07-01",
                imported_at="2026-12-15T10:00:00+00:00")


class DepartmentTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "editions"
        self.service = self.new_service()
        self.addCleanup(self.service.close)
        self.enterContext(patch.object(self.service, "_cut", side_effect=cut))
        self.products = self.enterContext(patch("atlas.intelligence_products.build_products", return_value=PRODUCT))
        self.run_model = self.enterContext(patch("atlas.intelligence_engine.execute", return_value=RESULT))

    def new_service(self):
        return Department(Path("unused"), "lab", self.root, executable=sys.executable, checkpoint=True,
                          models=("local:test",))

    def finish(self, **changes):
        item = self.service.submit(BODY | changes)
        self.idle()
        return self.service.detail(item["id"], item["career_id"])

    def idle(self):
        worker = self.service.worker
        if worker:
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())

    def test_context_and_allowlist(self):
        for extra in ({"model": "cloud"}, {"player_id": False}, {"career_id": 0}, {"comparison_id": 5},
                      {"snapshot_id": 1.5}, {"agent": "commission"}, {"workspace": "other"},
                      {"port": 9000}, {"include_experimental": True}, {"agent": "unknown"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.service.submit(BODY | extra)
        self.assertEqual(len(self.service.catalog(1)["agents"]), 7)
        self.assertEqual(self.service.catalog(1)["jobs"], [])
        for agent in TITLES:
            body = {k: v for k, v in BODY.items() if k != "player_id"}
            if agent in ("scout", "player"):
                body.update(player_id=5, comparison_id=6)
            if agent == "match":
                body.update(fixture_id=3)
            validate(body | {"agent": agent}, self.service.models)
        with self.assertRaisesRegex(ValueError, "workspace H"):
            Department(Path("unused"), "lab", self.root, executable=sys.executable,
                       models=self.service.models).submit(BODY)

    def test_immutable_edition_review_and_restart(self):
        job = self.finish()
        key = job["id"]
        self.assertEqual(job["status"], "completed")
        self.assertIn("&lt;b&gt;", job["markdown"])
        self.assertNotIn("<b>", job["markdown"])
        self.assertIn("cobertura parcial", job["markdown"])
        self.assertEqual(job["evidence"], PRODUCT["evidence"])
        self.assertEqual(self.new_service().detail(key, 1)["context"], job["context"])
        self.assertEqual(job["context"]["cut"]["snapshot_id"], 10)
        self.assertEqual(job["context"]["entities"], ["1:5:1"])
        self.assertEqual(self.new_service().detail(key, 1)["markdown"], job["markdown"])
        self.assertEqual(self.service.catalog(2)["jobs"], [])
        with self.assertRaises(ValueError):
            self.service.review(key, 2, "approved", "Test", "Fixture")
        self.service.review(key, 1, "approved", "Test", "Fixture")
        restored = self.new_service()
        self.assertEqual(restored.detail(key, 1)["qualification"], "approved")
        self.assertEqual(restored.catalog(1)["agents"][0]["qualification"], "experimental")
        with self.assertRaisesRegex(ValueError, "not_reviewable"):
            restored.review(key, 1, "rejected", "Test", "Fixture")
        product_path = self.root / key / "dossier.json"
        content = json.loads(product_path.read_bytes())
        content["facts"] = {}
        product_path.write_text(json.dumps(content), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "edition_mismatch"):
            restored.detail(key, 1)

    def test_prior_rejects_changed_club_season_and_homonym(self):
        job = self.finish()
        self.service.review(job["id"], 1, "approved", "Test", "Fixture")
        for change in ({"club": 9}, {"season_index": 3}, {"identity": "1:5:10"}):
            with self.subTest(change=change):
                self.assertEqual(self.service._sources(job | change, Event()), [])

    def test_restart_excludes_metadata_that_disagrees_with_edition(self):
        job = self.finish()
        path = self.root / job["id"] / "job.json"
        metadata = json.loads(path.read_bytes())
        for change in ({"career_id": 2}, {"club": 9}, {"snapshot_id": 11}, {"season_index": 3},
                       {"period_start": "2026-08-01"}, {"identity": "1:5:10"}, {"context_version": "unknown"}):
            with self.subTest(change=change):
                path.write_text(encode(metadata | change), encoding="utf-8")
                with self.assertLogs("atlas.intelligence", level="WARNING"):
                    restored = self.new_service()
                self.assertEqual(restored.catalog(1)["jobs"], [])
                self.assertEqual(restored.catalog(2)["jobs"], [])
                with self.assertRaisesRegex(ValueError, "job_not_found"):
                    restored.detail(job["id"], change.get("career_id", 1))

    def test_saved_request_cannot_be_reassigned_to_another_player(self):
        job = self.finish()
        self.service.save(self.service.jobs[job["id"]] | {"player_id": 7})
        with self.assertRaisesRegex(ValueError, "edition_mismatch"):
            self.new_service().detail(job["id"], 1)

    def test_comparison_prior_requires_both_temporal_identities(self):
        def compare(player, identity):
            alternative = {"items": [{"value": {"identity": {"key": identity}}}]}
            self.products.return_value = PRODUCT | {
                "evidence": PRODUCT["evidence"] | {"alternativa_perfil": alternative}}
            return self.finish(comparison_id=player)

        first = compare(6, "1:6:10")
        self.service.review(first["id"], 1, "approved", "Test", "Fixture")
        self.assertEqual(len(compare(6, "1:6:10")["prior"]), 1)
        self.assertEqual(compare(7, "1:7:10")["prior"], [])
        self.assertEqual(compare(6, "1:6:11")["prior"], [])
        self.products.return_value = PRODUCT
        self.assertEqual(self.finish()["prior"], [])

    def test_saved_editions_reopen_after_selecting_another_snapshot(self):
        first = self.finish()
        second = self.finish(snapshot_id=11)
        restored = self.new_service()
        self.assertEqual(restored.detail(second["id"], 1)["context"]["cut"]["snapshot_id"], 11)
        reopened = restored.detail(first["id"], 1)
        self.assertEqual(reopened["context"], first["context"])
        self.assertEqual(reopened["evidence"], first["evidence"])
        self.assertIn("snapshot 10", reopened["markdown"])

    def test_editions_from_the_original_prototype_reopen(self):
        job = self.finish()
        key = job["id"]
        product_path = self.root / key / "dossier.json"
        product = json.loads(product_path.read_bytes())
        for entry in (product, self.service.jobs[key]):
            entry.pop("context")
            entry.pop("context_version")
            entry["product_sha256"] = digest(product)
        product_path.write_text(encode(product), encoding="utf-8")
        self.service.save(self.service.jobs[key])
        self.assertEqual(self.new_service().detail(key, 1)["snapshot_id"], 10)

    def test_review_memory_and_temporal_isolation(self):
        self.service.memory = ("binary", "store")
        with patch.object(self.service, "_memory") as provider:
            memory = provider.return_value
            memory.recall.return_value = []
            memory.history.side_effect = lambda jobs: [DepartmentMemory.entry(j) for j in jobs]
            with patch("atlas.intelligence.SportsTools"):
                old = self.finish()
                self.service.review(old["id"], 1, "approved", "Reviewer", "Question to revisit")
                self.assertEqual(memory.publish.call_count, 1)
                future = self.finish(snapshot_id=11)
                self.assertEqual(future["prior"][0]["review"], "Question to revisit")
                self.assertEqual(future["memory_status"], "recalled")
                self.service.review(future["id"], 1, "rejected", "Reviewer", "Insufficient")
                self.assertEqual(memory.publish.call_count, 1)
                self.assertEqual(self.finish(snapshot_id=9)["prior"], [])
                self.assertEqual(self.finish(career_id=2)["prior"], [])
                self.products.return_value = PRODUCT | {"identity": "1:5:11"}
                self.assertEqual(self.finish(snapshot_id=12)["prior"], [])
                memory.history.side_effect = OSError()
                self.assertEqual(self.finish()["memory_status"], "unavailable")

    def test_collective_prior_is_scoped_and_opt_in(self):
        first = self.finish()
        context = {k: v for k, v in BODY.items() if k != "player_id"} | {"agent": "director"}
        def prior(**changes):
            job = self.service.submit(context | changes)
            self.idle()
            return self.service.detail(job["id"], 1)["prior"]

        self.assertEqual(prior(), [])
        self.assertEqual(prior(include_experimental=True)[0]["qualification"], "experimental")
        self.assertEqual(prior(snapshot_id=11, include_experimental=True), [])
        self.service.review(first["id"], 1, "rejected", "Test", "Fixture")
        self.assertEqual(prior(include_experimental=True), [])
        approved = self.finish()
        self.service.review(approved["id"], 1, "approved", "Test", "Fixture")
        self.assertEqual(prior()[0]["id"], approved["id"])

    def test_cancel_pending_running_timeout_and_failure_recovery(self):
        entered, release = Event(), Event()

        def blocked(*args, **kwargs):
            entered.set()
            release.wait(4)
            raise CancelledError()

        self.run_model.side_effect = blocked
        first = self.service.submit(BODY)
        self.assertTrue(entered.wait(3))
        second = self.service.submit(BODY)
        for item in (second, first):
            self.assertEqual(self.service.cancel(item["id"], 1)["status"], "cancelled")
        release.set()
        self.idle()
        self.run_model.assert_called_once()
        self.run_model.side_effect = subprocess.TimeoutExpired("dummy", 1)
        timed_out = self.finish(snapshot_id=11)
        self.assertEqual(timed_out["status"], "timeout")
        self.assertEqual(self.new_service().detail(timed_out["id"], 1)["context"]["cut"]["snapshot_id"], 11)
        self.run_model.side_effect = EngineError("local_model_unavailable")
        self.assertEqual(self.finish()["error"], "local_model_unavailable")
        self.run_model.side_effect = None
        self.assertEqual(self.finish()["status"], "completed")

    def test_restart_does_not_requeue_or_approve_interrupted_work(self):
        job = self.finish()
        self.service.save({"id": job["id"], "workspace": "lab", "career_id": 1, "status": "running"})
        restored = self.new_service().detail(job["id"], 1)
        self.assertEqual(restored["error"], "server_restarted")
        self.assertNotIn("markdown", restored)
        self.run_model.assert_called_once()

    def test_invalid_numbers_are_inspectable_but_cannot_be_approved_or_reused(self):
        error = EngineError("unsupported_number")
        error.rejected = {"sections": RESULT["sections"], "findings": [
            {"section": "Síntese", "code": "unsupported_number"}]}
        error.telemetry = {"native_agent": "player-analyst"}
        self.run_model.side_effect = error
        item = self.finish()
        self.assertEqual((item["status"], item["qualification"]), ("failed", "rejected"))
        self.assertIn("Texto recusado", item["markdown"])
        self.assertFalse((self.root / item["id"] / "dossier.md").exists())
        with self.assertRaisesRegex(ValueError, "not_reviewable"):
            self.service.review(item["id"], 1, "approved", "test", "fixture")
        self.assertEqual(self.service._sources(item | {"agent": "commission", "include_experimental": True},
                                               Event()), [])

    def test_native_goalkeeper_samples_stay_distinct(self):
        lines = list(factual_highlights({"goleiro": {"dados": {
            "saveRatePct": 66.7, "savesPer90": 0.88,
            "denominators": {"saveRatePct": {"saves": 18, "opponentShotsOnTarget": 27},
                             "savesPer90": {"minutes": 1842}},
            "sample": {"saveRate": 15, "savesPer90": 20}}}}))
        self.assertIn("18 defesas em 27 finalizações no alvo, 15 jogos", lines[0])
        self.assertIn("1842 min de 20 partidas", lines[1])

    def test_http_service(self):
        server = AtlasHttpServer(("127.0.0.1", 0), SimpleNamespace())
        server._department = self.service
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def api(path="", payload=None, expected=200, **headers):
            conn = HTTPConnection(*server.server_address, timeout=4)
            try:
                conn.request("POST" if payload else "GET", "/api/intelligence" + path,
                             json.dumps(payload) if payload else None, {"Content-Type": "application/json", **headers})
                response = conn.getresponse()
                self.assertEqual(response.status, expected)
                return json.loads(response.read())
            finally:
                conn.close()

        api("?career_id=1", expected=403, Origin="http://external.example")
        api(payload=BODY, expected=403, Host="external.example")
        api(payload=BODY, expected=400, **{"Content-Type": "text/plain"})
        api(payload={"note": "x"*9000}, expected=413)
        job = api(payload=BODY)
        self.assertEqual(job["status"], "queued")
        self.idle()
        route = "/" + job["id"]
        self.assertTrue(api(route + "?career_id=1")["markdown"])
        api(route + "?career_id=2", expected=404)
        api(route + "/review", {"career_id": 1, "decision": "rejected", "reviewer": "Test", "note": "Fixture"})
        self.assertEqual(api("?career_id=1&snapshot_id=10")["jobs"][0]["qualification"], "rejected")
