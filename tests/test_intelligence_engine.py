"""Technical fixtures only. No weights or career data required."""
from concurrent.futures import CancelledError
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Timer
import unittest
from unittest.mock import patch

from atlas import intelligence_engine as engine
from atlas.intelligence_process import isolated_env, run_process


SCOPE = {"workspace": "lab", "career_id": 1, "snapshot_id": 179, "season_index": 2}
FACTS = {
    "comissao": {"dados": {"appearances": 15, "season_rating": 7.85, "minutes": 980}},
    "mensal": {"dados": {"opponent_rating": 8.5}},
    "producao": {"dados": {"covered_participants": 23, "per90": {
        "key_passes_per90": {"value": 2.74, "minutes": 1512}}}},
}
PRODUCTS = {"identity": "fixture", "facts": FACTS, "limitations": ["amostra parcial"]}
MODEL = "local:1"
DIGEST = "c" * 64


def candidate():
    return {key: {"texto": "A Comissão cobre 15 atuações. " + title, "fontes": ["comissao"]}
            for key, title in engine.SECTIONS.items()}


def transport(result):
    events = [{"type": "text", "part": {"messageID": "first", "text": "intermediário"}},
              {"type": "text", "part": {"messageID": "final", "text": json.dumps(result)}},
              {"type": "step_finish", "part": {"reason": "stop", "messageID": "final",
                                               "tokens": {"input": 250, "output": 99, "reasoning": 1}}}]
    return b"\n".join(json.dumps({"sessionID": "fixture", **event}).encode() for event in events)


class IntelligenceEngineTests(unittest.TestCase):
    def execute(self, output, role="player"):
        def runner(argv, directory, env, timeout, *, payload=None, cancelled):
            if argv[-1] == "--version":
                return subprocess.CompletedProcess(argv, 0, b"opencode v2.4.6", b"")
            config = json.loads(Path(env["OPENCODE_CONFIG"]).read_bytes())
            self.assertEqual(config["permissions"], [{"action": "*", "resource": "*", "effect": "deny"}])
            self.assertNotIn("mcp", config)
            self.assertEqual(list(config["agents"]), [engine.AGENTS[role]])
            self.assertEqual(argv[argv.index("--agent") + 1], engine.AGENTS[role])
            self.assertEqual(argv[argv.index("--model") + 1], "local/sports")
            provider = config["providers"]["local"]
            self.assertEqual(provider["settings"]["baseURL"], "http://127.0.0.1:11435/v1")
            self.assertEqual(provider["models"]["sports"]["modelID"], MODEL)
            self.assertNotIn("fixture", " ".join(argv))
            self.assertIn("amostra parcial", payload.decode())
            self.assertIn("parecer prévio", payload.decode())
            self.assertNotIn("secret.db", payload.decode())
            return subprocess.CompletedProcess(argv, 0, output, b"")

        with patch.object(engine, "run_process", side_effect=runner), patch.object(
                engine, "local_models", return_value={MODEL: DIGEST}):
            return engine.execute(Path("secret.db"), SCOPE, {"agent": role, "model": MODEL},
                                  PRODUCTS, [{"text": "parecer prévio"}], Event(),
                                  executable=sys.executable, port=11435, timeout=10)

    def test_seven_native_profiles_and_stable_prompt(self):
        profiles = set()
        for role in engine.AGENTS:
            with self.subTest(role=role):
                result = self.execute(transport(candidate()), role)
                profiles.add(result["system_sha256"])
                self.assertEqual(result["model_digest"], DIGEST)
                self.assertEqual(result["session"]["output_tokens"], 99)
                self.assertEqual(result["session"]["completed_tool_events"], 0)
                self.assertEqual([s["title"] for s in result["sections"]], list(engine.SECTIONS.values()))
        self.assertEqual(len(profiles), 7)
        one = engine.build_prompt(SCOPE, {"agent": "match", "model": MODEL}, PRODUCTS, [])
        two = engine.build_prompt(SCOPE, {"agent": "match", "model": "different"}, PRODUCTS, [])
        self.assertEqual(one, two)

    def test_audit_keeps_rejections_out_of_products(self):
        invalid = candidate()
        invalid["sintese"]["fontes"] = ["inventada"]
        payload = transport(invalid)
        for content, code in ((payload, "invalid_references"), (b"bad", "invalid_cli_output"),
                              (payload.replace(b'"fixture"', b'"other"', 1), "incomplete_session"),
                              (payload.replace(b'"output": 99', b'"output": -1'), "generation_telemetry_missing"),
                              (payload + b'\n{"type":"tool_use"}', "unexpected_tool"),
                              (transport({}), "analysis_invalid")):
            with self.subTest(code=code), self.assertRaisesRegex(engine.EngineError, code) as ctx:
                self.execute(content)
            self.assertEqual(ctx.exception.raw, content)
            self.assertEqual(ctx.exception.telemetry["model_digest"], DIGEST)
            self.assertNotIn("sections", ctx.exception.telemetry)

    def test_prebound_references_cannot_borrow_values_from_unrelated_sections(self):
        response = {k: "A Comissão observa 15 atuações." for k in engine.SECTIONS}
        response["evolucao"] = "Conferir o relatório mensal."
        sections = engine._sections(response, FACTS)
        self.assertIn("comissao", sections[0]["refs"])
        response["sintese"] = "A nota foi 8,5."
        with self.assertRaisesRegex(engine.EngineError, "unsupported_number") as caught:
            engine._sections(response, FACTS)
        self.assertEqual(len(caught.exception.rejected["findings"]), 1)

    def test_pr30_literal_sample_and_comparison_errors(self):
        sources = list(FACTS.values())
        engine._check_numbers("Foram 2,74 passes-chave/90 em 1512 minutos e 23 jogos. "
                              "O histórico tem 15 atuações. 8,5 supera 7,85.", sources)
        engine._check_numbers("Foram 2,74 passes-chave por 90 minutos em 23 jogos.", sources)
        for text, code in [
                ("Foram 2,74 passes-chave/90 nos últimos 15 jogos.", "rate_sample_mismatch"),
                ("A taxa de passes chave (2.74) nos últimos 15 jogos.", "rate_sample_mismatch"),
                ("Em 980 minutos, foram 2.74 passes-chave por 90.", "rate_sample_mismatch"),
                ("A nota foi 7,85, abaixo de 7,85.", "contradictory_comparison"),
                ("A nota foi 8,5 inferior a 7,85.", "contradictory_comparison"),
                ("Houve alta de 8,5 para 7,85.", "contradictory_comparison"),
                ("O desempenho variou sem exceder a média geral da comissão.", "comparison_without_baseline"),
                ("Participou de 19 partidas.", "unsupported_number")]:
            with self.subTest(text=text), self.assertRaisesRegex(engine.EngineError, code):
                engine._check_numbers(text, sources)
        with self.assertRaisesRegex(engine.EngineError, "unsupported_number"):
            engine._check_numbers("A nota foi 8,5.", [FACTS["comissao"]])
        partial = {"dados": {**FACTS["producao"]["dados"], "coverage": {"key_passes": 18}}}
        with self.assertRaisesRegex(engine.EngineError, "rate_sample_mismatch"):
            engine._check_numbers("Foram 2,74 passes-chave/90 em 23 jogos.", [partial])

    @patch.object(engine, "HTTPConnection")
    def test_local_only_no_redirect_or_remote_manifest(self, connection):
        local = {"name": MODEL, "size": 2_000_000_000, "digest": DIGEST}
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"models": [
            local, dict(local, remote_model="online", name="large"), dict(local, name="large:cloud"),
            dict(local, remote_host="online", name="foreign"), dict(local, name="tiny", size=10),
        ]})
        self.assertEqual(engine.local_models(), {MODEL: DIGEST})
        connection.assert_called_once_with("127.0.0.1", 11434, timeout=3)
        response.status = 302
        self.assertEqual(engine.local_models(), {})
        self.assertEqual(engine.local_models("11434@host"), {})

    def test_cancellation_and_timeout_end_a_live_subprocess(self):
        with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            directory = Path(temp)
            env, cancelled = isolated_env(directory), Event()
            argv = [sys.executable, "-c", "import time; time.sleep(30)"]
            timer = Timer(0.2, cancelled.set)
            timer.start()
            try:
                with self.assertRaises(CancelledError):
                    run_process(argv, directory, env, 5, cancelled=cancelled)
            finally:
                timer.cancel()
            with self.assertRaises(subprocess.TimeoutExpired):
                run_process(argv, directory, env, 0.1)
