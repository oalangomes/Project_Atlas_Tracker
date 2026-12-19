from contextlib import ExitStack
from email.message import Message
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

if find_spec("jsonschema") is None:
    raise unittest.SkipTest("Install requirements-intelligence.txt to run the optional Player Analyst tests.")

from atlas import player_analyst as analyst
from atlas.intelligence_memory import PlayerMemory
from atlas.intelligence_process import isolated_env, run_process
from atlas.server_http import ApiHandler
from scripts.atlas_sports_mcp import SportsTools, ToolError
from tests import test_atlas_sports_mcp as sports_samples


def seed_match(samples):
    with samples.db.transaction() as conn:
        conn.execute("""INSERT INTO match_player_detailed_stats
            (export_id,team_index,player_ea_id,minutes_played,game_rating,stats_json)
            VALUES(?,0,7,81,7.25,?)""", (samples.export, json.dumps({
                "minutes_played": 81, "game_rating": 7.25, "goals": 0, "assists": 1, "passes": 29,
            })))


def request(scope, **overrides):
    return {"agent_id": "player-analyst", "task_id": "evaluate-player", "entity_id": 7, "context": scope,
            "output_schema": "player-analyst/v1", "output_format": "json", **overrides}


class PlayerAnalystTests(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = sports_samples.SportsMcpTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.database, self.scope = fixture.db.path, fixture.args
        self.executable = Path(sys.executable)
        self.params = {**self.scope, "player_id": 7}

    def events(self, analysis, dossier=None, *, params=None, tool_error=False, assessment=False):
        args = params or self.params
        if dossier is None:
            catalog = SportsTools(self.database, "lab", self.fixture.career, self.fixture.cut,
                                  player=args["player_id"], assessment=assessment)
            dossier = catalog.call("player_dossier", args, Event())
        state = {"status": "error", "input": args} if tool_error else {
            "status": "completed", "input": args, "output": json.dumps(dossier)}
        events = [
            {"type": "tool_use", "part": {"tool": "atlas_player_dossier", "state": state}},
            {"type": "text", "part": {"text": "discard intermediate text", "messageID": "earlier"}},
            {"type": "text", "part": {"text": analysis, "messageID": "last"}},
            {"type": "step_finish", "part": {"messageID": "last", "reason": "stop", "cost": 0,
                                             "tokens": {"input": 12, "output": 8, "reasoning": 0}}},
        ]
        return b"".join(json.dumps({**event, "sessionID": "session"}).encode() + b"\n" for event in events)

    def invoke(self, payload=None, stdout=b"", *, exit_code=0, failure=None, **options):
        with ExitStack() as stack:
            stack.enter_context(patch.object(analyst, "_local_model_available", return_value=True))
            stack.enter_context(patch.object(analyst, "run_process", side_effect=[
                subprocess.CompletedProcess([], 0, b"opencode v2.4.6\n", b""),
                failure or subprocess.CompletedProcess([], exit_code, stdout, b"synthetic diagnostic"),
            ]))
            return analyst.analyze_player(self.database, payload or request(self.scope), workspace="lab",
                                          executable=options.pop("executable", self.executable), **options)

    def test_success_binds_source_and_formats_once(self):
        seed_match(self.fixture)
        output = json.dumps({"insights": [{"operation": "observe", "metric": "game_rating",
                                            "evidence_ids": [f"match:{self.fixture.match}"]}]})
        before = self.database.read_bytes()
        result = self.invoke(request(self.scope, output_format="markdown"), self.events(output))
        self.assertEqual(result["status"], "ok")
        self.assertIn("## Evidências", result["markdown"])
        self.assertIn("nota de jogo = 7,25", result["result"]["insights"][0]["text"])
        match = result["evidence"][-1]
        self.assertEqual(match["value"]["game_rating"], 7.25)
        self.assertEqual(match["value"]["goals"], 0)
        self.assertNotIn("shots", match["value"])
        self.assertEqual(result["execution"]["tokens"]["output"], 8)
        self.assertNotIn("synthetic diagnostic", json.dumps(result))
        self.assertEqual(self.database.read_bytes(), before)

    def test_methodology_profile_registers_only_bundled_skills(self):
        scope = {"workspace": "lab", "career_id": 1, "snapshot_id": 179}
        default = analyst._config(self.database, scope, 7)
        method = analyst._config(self.database, scope, 7, methodology=True)
        self.assertNotIn("skills", default)
        self.assertEqual(default["mcp"], method["mcp"])
        self.assertEqual(method["permissions"][:len(default["permissions"])], default["permissions"])
        skill_rules = method["permissions"][len(default["permissions"]):]
        self.assertEqual({rule["resource"] for rule in skill_rules}, set(analyst.METHODOLOGY_SKILLS))
        for rule in skill_rules:
            self.assertEqual((rule["action"], rule["effect"]), ("skill", "allow"))
            self.assertTrue((Path(method["skills"][0]) / rule["resource"] / "SKILL.md").is_file())
        self.assertIn("Revalide e revise", method["agents"][analyst.AGENT]["system"])

    def test_methodology_control_requires_a_real_cited_proof(self):
        from tests.qualify_player_analyst_methodology import assess
        from tests.qualify_sports_mcp_opencode import SCOPE

        profile, summary, single, older, newer = (char * 64 for char in "abcde")
        facts = {"snapshot_id": 179, "player_id": 7, "overall": 69,
                 "history": {"fixtures": 2, "minutes": 180, "weighted_game_rating": 7.5}}
        claims = facts | {"evidence_refs": [profile, summary], "limitations": ["Amostra parcial"],
                          "interpretation": None, "recommendation": "Acompanhar a nota."}
        scope = {"scope": SCOPE, "status": "ok", "input": {"player_id": 7}}
        calls = [scope | {"tool": "atlas_get_player_profile", "references": [profile]},
                 scope | {"tool": "atlas_get_data_quality_report", "references": []},
                 scope | {"tool": "atlas_get_player_performance", "references": [summary, single], "items": [
                      {"item_id": "summary", "reference_id": summary, "metric_id": "player.performance",
                       "value": {"snapshot_history": {"recorded_fixtures": 2, "minutes": 180,
                                                      "weighted_rating_15_minutes": 7.5}}},
                      {"item_id": "14", "reference_id": single, "metric_id": "player.appearance", "value": {}}]}]
        run = {"results": [json.dumps(claims)], "calls": calls, "exit_code": 0, "timed_out": False}
        self.assertFalse(assess(run, facts)["accepted"])
        proof = scope | {"tool": "atlas_get_data_provenance", "references": [profile, single], "verified": True}
        calls.append(proof)
        self.assertFalse(assess(run, facts)["checks"]["essential_proof"])
        proof["references"].append(summary)
        self.assertTrue(assess(run, facts)["accepted"])
        calls[2]["input"] = {"player_id": 7, "from_date": "2026-01-01"}
        self.assertFalse(assess(run, facts)["central_evidence"]["performance_history"])
        calls[2]["input"] = {"player_id": 8}
        self.assertFalse(assess(run, facts)["central_evidence"]["performance_history"])
        calls[2]["input"] = scope["input"]
        for bad in ({"interpretation": ["narrativa"]}, {"recommendation": False}, {"limitations": [42]},
                    {"overall": True}, {"evidence_refs": ["placeholder"]}, {"extra": "fora do contrato"}):
            with self.subTest(bad=bad):
                run["results"] = [json.dumps(claims | bad)]
                self.assertFalse(assess(run, facts)["accepted"])
        run["results"] = [f"```json\n{json.dumps(claims)}\n```"]
        fenced = assess(run, facts)
        self.assertFalse(fenced["accepted"])
        self.assertTrue(fenced["facts"]["overall"])
        facts["longitudinal"] = {"earlier_snapshot_id": 178, "earlier_overall": 68, "latest_overall": 69}
        run["results"] = [json.dumps(claims | {"longitudinal": facts["longitudinal"],
                                                "evidence_refs": [summary, older, newer]})]
        calls.append(scope | {"tool": "atlas_get_player_history", "references": [older, newer], "items": [
            {"item_id": str(cut), "reference_id": ref, "metric_id": "player.history", "value": {"overall": overall}}
            for cut, ref, overall in ((178, older, 68), (179, newer, 69))]})
        proof["references"].append(older)
        self.assertFalse(assess(run, facts)["central_evidence"]["longitudinal_overall"])
        proof["references"].append(newer)
        self.assertTrue(assess(run, facts)["accepted"])
        comparison = "f" * 64
        calls.pop()
        calls.append(scope | {"tool": "atlas_compare_snapshots", "references": [comparison], "items": [
            {"item_id": "comparison", "reference_id": comparison, "metric_id": "player.snapshot_delta",
             "value": {"player_id": 7, "metric": "overall",
                       "values": [{"snapshot_id": 178, "value": 68}, {"snapshot_id": 179, "value": 69}]}}]})
        proof["references"].append(comparison)
        run["results"] = [json.dumps(claims | {"longitudinal": facts["longitudinal"],
                                                "evidence_refs": [summary, comparison]})]
        self.assertTrue(assess(run, facts)["accepted"])

    def test_known_coverage_states(self):
        empty = '{"insights":[]}'
        result = self.invoke(stdout=self.events(empty))
        self.assertEqual(result["status"], "insufficient_data")
        params = {**self.params, "player_id": 999}
        result = self.invoke(request(self.scope, entity_id=999), self.events(empty, params=params))
        self.assertEqual((result["status"], result["evidence"]), ("not_found", []))

    def test_subprocess_and_contract_errors(self):
        for name, kwargs in (
            ("agent_not_found", {"payload": request(self.scope, agent_id="unknown")}),
            ("opencode_unavailable", {"executable": self.database.with_suffix(".missing")}),
            ("timeout", {"failure": subprocess.TimeoutExpired(["opencode"], 1)}),
            ("opencode_error", {"exit_code": 7}),
            ("invalid_cli_output", {"stdout": b"invalid NDJSON"}),
            ("invalid_json", {"stdout": self.events("invalid analysis JSON")}),
            ("schema_incompatible", {"stdout": self.events('{"summary":"old contract"}')}),
            ("mcp_error", {"stdout": self.events('{"insights":[]}', tool_error=True)}),
        ):
            with self.subTest(name=name):
                self.assertEqual(self.invoke(**kwargs)["error"]["code"], name)
        with self.assertRaisesRegex(ValueError, "invalid_request"):
            self.invoke(request(self.scope, output_schema="player-analyst/v0"))

    def test_rejects_cross_scale_and_unsubstantiated_claims_but_keeps_supported_ones(self):
        seed_match(self.fixture)
        match = f"match:{self.fixture.match}"
        accepted = {"operation": "trend", "metric": "overall",
                    "evidence_ids": [str(self.fixture.fixture.a1.database_snapshot_id), str(self.fixture.cut)]}
        refused = [
            ({"operation": "trend", "metric": "overall", "evidence_ids": ["profile", match]},
             "incompatible_comparison"),
            ({"operation": "observe", "metric": "game_rating", "evidence_ids": ["profile"]}, "incompatible_metric"),
            ({"operation": "observe", "metric": "pass_accuracy", "evidence_ids": [match]}, "incompatible_metric"),
            ({"operation": "observe", "metric": "shots", "evidence_ids": [match]}, "unobserved_metric"),
            ({"operation": "observe", "metric": "overall", "evidence_ids": ["999"]}, "unknown_evidence"),
            ({"operation": "observe", "metric": "assists", "evidence_ids": [match],
              "text": "É armador e tem alta precisão de passe."}, "invalid_proposal"),
            ({**accepted, "evidence_ids": accepted["evidence_ids"][::-1]}, "incompatible_comparison"),
        ]
        for proposal, reason in refused:
            with self.subTest(proposal=proposal):
                output = self.events(json.dumps({"insights": [proposal, accepted]}))
                result = self.invoke(request(self.scope, output_format="markdown"), output)
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["warnings"], [f"insight_rejected:{reason}"])
                self.assertEqual(len(result["result"]["insights"]), 1)
                self.assertIn("61 → 62", result["result"]["insights"][0]["text"])
                self.assertNotIn("armador", result["markdown"])

        previous = {"insights": [{"kind": "interpretation", "evidence_ids": [match], "text":
                                  "Rating de jogo superior ao overall, sugerindo desempenho acima da média."}]}
        result = self.invoke(request(self.scope, output_format="markdown"), self.events(json.dumps(previous)))
        self.assertEqual(result["status"], "insufficient_data")
        self.assertEqual(result["result"]["insights"], [])
        self.assertEqual(result["warnings"], ["insight_rejected:invalid_proposal"])
        self.assertNotIn("superior ao overall", result["markdown"])

    def test_memory_renders_only_typed_hypotheses_with_current_references(self):
        catalog = SportsTools(self.database, "lab", self.fixture.career, self.fixture.cut, player=7)
        dossier = catalog.call("player_dossier", self.params, Event())
        profile = dossier["items"][0]
        valid = {"scope": self.scope, "identity": profile["temporal_identity"]["key"],
                 "references": profile["evidence_refs"], "text": "É armador.", "kind": "hypothesis"}
        memory = object.__new__(PlayerMemory)
        memory.player, memory.workspace, memory.scope = 7, "lab", self.scope
        proposal = {"operation": "follow_up", "metric": "overall", "evidence_ids": ["profile"]}
        for note, recalled in ((valid, False), ({**valid, "proposal": proposal, "references": []}, False),
                               ({**valid, "proposal": proposal}, True)):
            with patch.object(memory, "_pages", return_value=iter([{"body": json.dumps(note)}, None])):
                result = memory.recall(catalog)
                self.assertEqual(bool(result), recalled)
                if recalled:
                    self.assertIn("Acompanhar overall", result[0]["text"])
                    self.assertNotIn("armador", result[0]["text"])

    def test_assessment_separates_context_usage_and_sporting_recommendation(self):
        seed_match(self.fixture)
        match = f"match:{self.fixture.match}"
        output = self.events(json.dumps({"insights": [
            {"operation": "observe", "metric": "teamsheet_slot_label", "evidence_ids": ["context"]},
            {"operation": "observe", "metric": "minutes_played", "evidence_ids": ["usage"]},
            {"operation": "recommend", "metric": "game_rating", "evidence_ids": [match]},
        ]}), assessment=True)
        response = self.invoke(request(self.scope, output_format="markdown", parameters={"depth": "assessment"}),
                               output)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["result"]["sections"], {"usage": [0], "follow_up": [1]})
        self.assertIn("insight_rejected:unobserved_metric", response["warnings"])
        self.assertEqual([row["nature"] for row in response["result"]["insights"]],
                         ["calculation", "recommendation"])
        self.assertEqual([row["unit"] for row in response["result"]["insights"]], ["minute", "match_rating"])
        self.assertIn("81", response["result"]["insights"][0]["text"])
        self.assertIn("Utilização na amostra", response["markdown"])
        self.assertEqual(response["execution"]["mcp_calls"][0]["tool"], "atlas_player_dossier")

    def test_memory_confrontation_needs_a_new_comparable_cut(self):
        catalog = SportsTools(self.database, "lab", self.fixture.career, self.fixture.cut, player=7)
        dossier = catalog.call("player_dossier", self.params, Event())
        evidence = {row["item_id"]: row for row in dossier["items"]}
        previous = {**self.scope, "snapshot_id": self.fixture.fixture.a1.database_snapshot_id}
        note = {"scope": previous, "metric": "overall", "baseline_source": "player.profile", "baseline": 61}
        review = analyst._review_memory(note, self.scope, evidence)
        self.assertEqual(review["status"], "revised_at_cut")
        self.assertEqual(review["evidence_ids"], ["profile"])
        self.assertEqual(analyst._review_memory({**note, "baseline": 62}, self.scope, evidence)["status"],
                         "unchanged_at_cut")
        self.assertEqual(analyst._review_memory({**note, "scope": self.scope}, self.scope, evidence)["status"],
                         "inconclusive")
        self.assertEqual(analyst._review_memory({**note, "metric": "potential"}, self.scope, evidence)["status"],
                         "inconclusive")

    def test_assessment_consumes_agent_memory_review_in_both_formats(self):
        origin = {**self.scope, "snapshot_id": self.fixture.fixture.a1.database_snapshot_id}
        earlier = SportsTools(self.database, "lab", self.fixture.career, origin["snapshot_id"],
                             player=7).call("player_dossier", {**origin, "player_id": 7}, Event())["items"][0]
        note = {"scope": origin, "metric": "overall", "baseline_source": "player.profile", "baseline": 61,
                "text": "Acompanhar overall.", "references": earlier["evidence_refs"]}
        output = self.events(json.dumps({"insights": [
            {"operation": "observe", "metric": "overall", "evidence_ids": ["profile"]}]}), assessment=True)
        with patch.object(analyst, "PlayerMemory") as memory:
            memory.return_value.recall.return_value = [note]
            response = self.invoke(request(self.scope, output_format="markdown", parameters={"depth": "assessment"}),
                                   output, memory_executable=self.executable, memory_store=self.database.parent)
            invalid = self.invoke(request(self.scope, parameters={"depth": "assessment"}),
                                  self.events("resposta inválida", assessment=True),
                                  memory_executable=self.executable, memory_store=self.database.parent)
        self.assertEqual(response["memory"]["review"]["status"], "revised_at_cut")
        self.assertIn("61 no corte de origem e 62 no corte atual", response["markdown"])
        self.assertEqual(invalid["error"]["code"], "invalid_json")
        self.assertIsNone(invalid["result"])
        self.assertEqual(invalid["memory"]["review"], response["memory"]["review"])

    def test_team_observations_do_not_prove_a_transfer(self):
        from atlas.player_analyst_claims import UnsupportedClaim, render_claim

        before = {"metric_id": "player.prior_profile", "value": {"team_name": "Clube A"},
                  "temporal_identity": {"key": "1:7:1"}, "source": {"snapshot_id": 1}}
        after = {"metric_id": "player.context", "value": {"team_name": "Clube B"},
                 "temporal_identity": {"key": "1:7:1"}, "source": {"snapshot_id": 4}}
        proposal = {"operation": "trend", "metric": "team_name", "evidence_ids": ["prior_profile", "context"]}
        claim = render_claim(proposal, {"prior_profile": before, "context": after})
        self.assertIn("Clube A no snapshot 1 e Clube B no snapshot 4", claim["text"])
        self.assertIn("natureza de uma movimentação", claim["text"])
        after["temporal_identity"] = {"key": "1:7:4"}
        with self.assertRaisesRegex(UnsupportedClaim, "incompatible_comparison"):
            render_claim(proposal, {"prior_profile": before, "context": after})

    def test_mcp_scope_and_modified_evidence_are_rejected(self):
        catalog = SportsTools(self.database, "lab", self.fixture.career, self.fixture.cut, player=7)
        for scope in ({**self.params, "player_id": 8}, {**self.params, "snapshot_id": self.fixture.cut - 1}):
            with self.assertRaisesRegex(ToolError, "scope_denied"):
                catalog.call("player_dossier", scope, Event())
        dossier = catalog.call("player_dossier", self.params, Event())
        dossier["items"][0]["value"]["overall"] = 99
        response = self.invoke(stdout=self.events('{"insights":[]}', dossier))
        self.assertEqual(response["error"]["code"], "mcp_evidence_mismatch")

    def test_memory_failure_does_not_discard_analysis(self):
        response = self.invoke(stdout=self.events('{"insights":[]}'), memory_executable=self.executable,
                               memory_store=self.database.with_suffix(".missing"))
        self.assertEqual(response["status"], "insufficient_data")
        self.assertEqual(response["memory"]["status"], "unavailable")
        self.assertIn("memory_read_failed", response["warnings"])

    def test_concurrent_request_does_not_start_a_second_process(self):
        with analyst._claim_slot(), patch.object(analyst, "run_process") as run:
            result = analyst.analyze_player(self.database, request(self.scope), workspace="lab",
                                            executable=self.executable)
            self.assertEqual(result["error"]["code"], "busy")
            run.assert_not_called()

    def test_http_dispatch_preserves_native_and_adds_opt_in_route(self):
        handler = Mock(spec=ApiHandler)
        handler.state = SimpleNamespace(database=self.fixture.db)
        handler.client_address = ("127.0.0.1", 1234)
        handler.headers = Message()
        handler.headers["Content-Type"] = "application/json"
        base = f"/api/careers/{self.fixture.career}/commission"
        with patch("atlas.commission.get_commission_report_for_database", return_value={"native": True}) as native:
            ApiHandler._api_post(handler, base + "/report",
                                 {"snapshot_id": self.fixture.cut, "mode": "player", "player_ea_id": 7})
            handler._json.assert_called_once_with({"native": True})
            self.assertEqual(native.call_args.args[1:6], (self.fixture.career, self.fixture.cut, "player", None, 7))
        handler._json.reset_mock()
        with patch.dict(os.environ, {"ATLAS_INTELLIGENCE_OPENCODE": "", "ATLAS_INTELLIGENCE_WORKSPACE": ""}):
            ApiHandler._api_post(handler, base + "/player-analyst", request(self.scope))
            self.assertEqual(handler._json.call_args.args[1], 404)
        with patch.dict(os.environ, {"ATLAS_INTELLIGENCE_OPENCODE": "test", "ATLAS_INTELLIGENCE_WORKSPACE": "lab"}):
            with patch.object(analyst, "analyze_configured_player", return_value={"status": "ok"}) as delegated:
                ApiHandler._api_post(handler, base + "/player-analyst", request(self.scope))
                delegated.assert_called_once_with(self.database, request(self.scope))
                self.assertEqual(handler._json.call_args.args[1], 200)


class ProcessTests(unittest.TestCase):
    def test_timeout_terminates_subprocess_and_descendant(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            env = isolated_env(directory)
            child = "import time; from pathlib import Path; time.sleep(1.6); Path('survived').touch()"
            parent = ("import subprocess, sys, time; from pathlib import Path; "
                      f"subprocess.Popen([sys.executable, '-c', {child!r}]); "
                      "Path('spawned').touch(); time.sleep(15)")
            with self.assertRaises(subprocess.TimeoutExpired):
                run_process([sys.executable, "-c", parent], directory, env, 0.75)
            self.assertTrue((directory / "spawned").is_file())
            time.sleep(1.7)
            self.assertFalse((directory / "survived").exists())
