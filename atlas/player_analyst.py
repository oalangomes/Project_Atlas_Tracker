"""Atlas request/response contract and OpenCode CLI v2.4.6 adapter."""
from contextlib import contextmanager
import html
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Event
import time
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

from jsonschema import Draft202012Validator

from scripts.atlas_sports_mcp import SportsTools, ToolError, encode

from .intelligence_memory import MemoryFailure, PlayerMemory
from .intelligence_process import OutputLimit, isolated_env, run_process
from .player_analyst_claims import UnsupportedClaim, metric_unit, observed_metric, render_claim

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3.5:9b"
SCHEMA_VERSION = "player-analyst/v1"
AGENT = "player-analyst"
TASK = "evaluate-player"
SCHEMA = json.loads((ROOT / "schemas/player-analyst-v1.json").read_text(encoding="utf-8"))
PROMPT = Path(__file__).with_name("player_analyst_prompt.md").read_text(encoding="utf-8")
BRIEF_PROMPT = PROMPT.split("\n## Avaliação detalhada\n", 1)[0]
METHODOLOGY_PROMPT = Path(__file__).with_name("player_analyst_methodology.md")
METHODOLOGY_SKILLS = ("atlas-sports-investigation", "atlas-player-dossier")
SLOT = BoundedSemaphore(1)
LOG = logging.getLogger(__name__)
SECTIONS = {
    "context": "Identidade e contexto", "profile": "Perfil registrado",
    "performance": "Desempenho observado", "usage": "Utilização na amostra",
    "development": "Evolução no corte", "follow_up": "Prioridades e acompanhamento",
}
MEMORY_ERRORS = (MemoryFailure, OSError, ValueError, TypeError, AttributeError, KeyError, ToolError,
                 sqlite3.Error, subprocess.TimeoutExpired, OutputLimit)


class AnalysisError(Exception):
    pass


def validator(section):
    return Draft202012Validator({**SCHEMA, "$ref": f"#/$defs/{section}"})


def _config(database, scope, player, *, assessment=False, methodology=False):
    import sys

    config = {
        "permissions": [
            {"action": "*", "resource": "*", "effect": "deny"},
            {"action": "integration.use", "resource": "atlas", "effect": "allow"},
            {"action": "atlas_player_dossier", "resource": "*", "effect": "allow"},
        ],
        "lsp": False, "autoupdate": False, "share": "disabled",
        "agents": {AGENT: {"mode": "primary", "system": PROMPT if assessment else BRIEF_PROMPT, "steps": 3}},
        "mcp": {"servers": {"atlas": {"type": "local", "codemode": False, "timeout": 25_000, "command": [
            sys.executable, "-I", "-B", str(ROOT / "scripts" / "atlas_sports_mcp.py"), "--database", str(database),
            "--workspace", scope["workspace"], "--career-id", str(scope["career_id"]),
            "--through-snapshot", str(scope["snapshot_id"]), "--player-id", str(player),
            *(["--assessment"] if assessment else []),
        ]}}},
        "providers": {"local": {
            "name": "Atlas local Ollama", "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": "http://127.0.0.1:11434/v1", "apiKey": "local-ollama"},
            "models": {"sports": {"name": MODEL, "modelID": MODEL,
                                 "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                                 "limit": {"context": 16384, "output": 2200}}},
        }},
    }
    if methodology:
        config["skills"] = [str(ROOT / ".opencode" / "skills")]
        config["permissions"].extend({"action": "skill", "resource": skill, "effect": "allow"}
                                     for skill in METHODOLOGY_SKILLS)
        config["agents"][AGENT].update(description="Analista individual da comissão técnica do Atlas",
                                      system=METHODOLOGY_PROMPT.read_text(encoding="utf-8"))
    return config


def _local_model_available():
    try:
        with build_opener(ProxyHandler({})).open("http://127.0.0.1:11434/api/tags", timeout=3) as response:
            models = json.loads(response.read(256 * 1024))["models"]
        return any(model["name"] == MODEL and model["size"] > 10**9
                   and not (model.get("remote_model") or model.get("remote_host")) for model in models)
    except (OSError, ValueError, TypeError, KeyError):
        return False


@contextmanager
def _claim_slot():
    if not SLOT.acquire(blocking=False):
        raise AnalysisError("busy")
    try:
        yield
    finally:
        SLOT.release()


def _json_object(text):
    def strict_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate field")
        return result

    def invalid_constant(_):
        raise ValueError("non-finite number")

    result = json.loads(text, object_pairs_hook=strict_object, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError("expected JSON object")
    return result


def _read_completed(stdout, execution, *, cli_window=None):
    text_parts, receipts, finishes, sessions = [], [], [], set()
    saw_mcp_error = saw_error = False
    mcp_calls, timestamps = [], []
    try:
        for line in stdout.splitlines():
            if not line.strip():
                continue
            event = _json_object(line)
            kind, part = event["type"], event.get("part", {})
            if type(event.get("timestamp")) is int:
                timestamps.append(event["timestamp"])
            if event.get("sessionID"):
                sessions.add(event["sessionID"])
            if kind == "text":
                text_parts.append((part["messageID"], part["text"]))
            elif kind == "tool_use":
                if part["tool"] not in ("atlas_player_dossier", "atlas_verify_evidence"):
                    raise AnalysisError("unexpected_tool")
                state = part["state"]
                mcp_calls.append({"tool": part["tool"], "status": state["status"],
                                  "output_bytes": len(state.get("output", "").encode("utf-8"))})
                if state["status"] != "completed":
                    saw_mcp_error = True
                elif part["tool"] == "atlas_player_dossier":
                    receipt = _json_object(state["output"])
                    if "code" in receipt:
                        saw_mcp_error = True
                    else:
                        receipts.append((state["input"], receipt))
            elif kind == "step_finish":
                finishes.append(part)
            elif kind == "error":
                saw_error = True
        if len(sessions) == 1:
            execution["session_id"] = next(iter(sessions))
        execution["mcp_calls"] = mcp_calls
        if timestamps:
            execution["cli_event_span_ms"] = max(timestamps) - min(timestamps)
            if cli_window and cli_window[0] <= min(timestamps) <= max(timestamps) <= cli_window[1]:
                execution["first_event_ms"] = min(timestamps) - cli_window[0]
                execution["last_event_to_exit_ms"] = cli_window[1] - max(timestamps)
        if finishes:
            for key in ("input", "output", "reasoning"):
                if any(type(part["tokens"][key]) is not int or part["tokens"][key] < 0 for part in finishes):
                    raise ValueError("invalid counter")
            execution["tokens"] = {key: sum(part["tokens"][key] for part in finishes)
                                   for key in ("input", "output", "reasoning")}
            execution["tokens"]["cache_read"] = sum(part["tokens"].get("cache", {}).get("read", 0) for part in finishes)
            execution["reported_cost"] = sum(part["cost"] for part in finishes)
        if saw_mcp_error:
            raise AnalysisError("mcp_error")
        if execution["exit_code"] or saw_error:
            raise AnalysisError("opencode_error")
        if len(sessions) != 1 or not finishes or finishes[-1]["reason"] != "stop":
            raise AnalysisError("incomplete_execution")
        if not receipts:
            raise AnalysisError("mcp_not_called")
        final_message = finishes[-1]["messageID"]
        return "".join(chunk for message, chunk in text_parts if message == final_message), receipts
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        raise AnalysisError("invalid_cli_output") from exc


def _verify_receipts(catalog, receipts, scope, player):
    expected = {**scope, "player_id": player}
    dossier = catalog.call("player_dossier", expected, Event())
    for arguments, delivered in receipts:
        if arguments != expected or delivered.get("next_cursor") or encode(delivered) != encode(dossier):
            raise AnalysisError("mcp_evidence_mismatch")
    return dossier


def _markdown(response):
    def escaped(value):
        return html.escape(str(value)).replace("\n", " ").replace("\r", " ").replace("|", "&#124;")

    def literal(value):
        # JSON inside HTML code spans avoids Markdown links and HTML from source data.
        return f"<code>{escaped(json.dumps(value, ensure_ascii=False))}</code>"

    context = response["context"]
    lines = ["# Player Analyst", "",
             f'Jogador {response["entity_id"]} · carreira {context["career_id"]} · '
             f'snapshot {context["snapshot_id"]} · {response["status"]}', "",
             f'Execução `{response["execution_id"]}`']
    if response["evidence"]:
        lines.extend(("", "## Evidências", "", "| ID | Origem | Valor | Referência SHA-256 |", "|---|---|---|---|"))
        for row in response["evidence"]:
            lines.append(f'| {row["item_id"]} | {row["origin"]} | {literal(row["value"])} | '
                         f'{row["evidence_refs"][0]["sha256"]} |')
    insights = (response["result"] or {}).get("insights", [])
    if insights:
        result = response["result"]
        groups = [("Avaliação", range(len(insights)))]
        if "sections" in result:
            groups = [("Resumo executivo", result["summary_indices"])]
            groups.extend((SECTIONS[section], indices) for section, indices in result["sections"].items())
        for title, indices in groups:
            lines.extend(("", f"## {title}", ""))
            for index in indices:
                insight = insights[index]
                kind = {"interpretation": "Interpretação", "hypothesis": "Hipótese",
                        "recommendation": "Recomendação"}[insight["kind"]]
                lines.append(f'- {kind} · {literal(insight["text"])} · {", ".join(insight["evidence_ids"])}')
    if response["memory"]["recalled"]:
        lines.extend(("", "## Hipóteses recuperadas", ""))
        for note in response["memory"]["recalled"]:
            lines.append(f'- Corte {note["scope"]["snapshot_id"]} · {literal(note["text"])}')
    if response["memory"].get("review"):
        review = response["memory"]["review"]
        lines.extend(("", "## Confronto longitudinal", "", f'- {review["status"]} · {literal(review["text"])}'))
    limits = [*response["limitations"], *response["warnings"]]
    if response.get("error"):
        limits.append(response["error"]["code"])
    if limits:
        lines.extend(("", "## Limitações e avisos", "", *(f"- {literal(limit)}" for limit in limits)))
    return "\n".join(lines) + "\n"


def analyze_player(database: Path, payload: dict, *, workspace: str, executable: Path | None,
                   memory_executable: Path | None = None, memory_store: Path | None = None,
                   timeout: float = 180) -> dict:
    """Execute a scoped Player Analyst request and return the validated Atlas envelope."""
    if not isinstance(payload, dict):
        raise ValueError("invalid_request")
    # Validate the full contract, preserving a typed execution error for an unknown agent.
    agent = payload.get("agent_id")
    if not isinstance(agent, str) or not 1 <= len(agent) <= 80:
        raise ValueError("invalid_request")
    if not validator("request").is_valid({**payload, "agent_id": AGENT}):
        raise ValueError("invalid_request")
    if executable is not None:
        executable = Path(executable).resolve()
    scope, player = payload["context"], payload["entity_id"]
    execution = {"duration_ms": 0, "exit_code": None, "stderr_bytes": 0, "tokens": None,
                 "reported_cost": None, "model": MODEL, "session_id": None}
    response = {"schema_version": SCHEMA_VERSION, "execution_id": uuid4().hex, "status": "error",
                "agent_id": agent, "task_id": TASK, "entity_id": player, "context": scope, "result": None,
                "evidence": [], "limitations": [], "warnings": [],
                "memory": {"status": "disabled", "recalled": [], "recorded": False}, "execution": execution}
    started = time.monotonic()
    try:
        if agent != AGENT:
            raise AnalysisError("agent_not_found")
        if scope["workspace"] != workspace:
            raise AnalysisError("scope_denied")
        if not executable or not executable.is_file() or (os.name == "nt" and executable.suffix.lower() != ".exe"):
            raise AnalysisError("opencode_unavailable")
        with _claim_slot(), TemporaryDirectory(prefix="atlas-player-analyst-", ignore_cleanup_errors=True) as temporary:
            _analyze(Path(database), payload, executable,
                     memory_executable, memory_store, timeout, Path(temporary), response)
    except AnalysisError as exc:
        response["error"] = {"code": str(exc)}
    except ToolError as exc:
        response["error"] = {"code": str(exc) if str(exc) in {"cut_unavailable", "scope_denied"} else "mcp_error"}
    except subprocess.TimeoutExpired:
        response["error"] = {"code": "timeout"}
    except OutputLimit:
        response["error"] = {"code": "output_limit"}
    except (OSError, sqlite3.Error):
        response["error"] = {"code": "execution_unavailable"}
    if "error" in response:
        response.update(status="error", result=None, evidence=[])
    execution["duration_ms"] = round((time.monotonic() - started) * 1000)
    if payload["output_format"] == "markdown":
        response["markdown"] = _markdown(response)
    validator("response").validate(response)
    LOG.info("player_analyst execution=%s status=%s duration_ms=%d error=%s",
             response["execution_id"], response["status"], execution["duration_ms"], response.get("error"))
    return response


def _analyze(database, payload, executable, memory_executable, memory_store, timeout, directory, response):
    scope, player = response["context"], response["entity_id"]
    execution, memory = response["execution"], response["memory"]
    params = payload.get("parameters", {})
    assessment = params.get("depth") == "assessment"
    catalog = SportsTools(database, scope["workspace"], scope["career_id"], scope["snapshot_id"],
                          player=player, assessment=assessment)
    phases = execution["phases_ms"] = {}
    env = isolated_env(directory)
    config = directory / "opencode.json"
    config.write_text(json.dumps(_config(catalog.database, scope, player, assessment=assessment)), encoding="utf-8")
    env["OPENCODE_CONFIG"] = str(config)
    started = time.perf_counter()
    version = run_process([str(executable), "--version"], directory, env, 8)
    phases["cli_version"] = round((time.perf_counter() - started) * 1000)
    if version.returncode or version.stdout.strip() != b"opencode v2.4.6":
        raise AnalysisError("opencode_incompatible")
    if not _local_model_available():
        raise AnalysisError("local_model_unavailable")
    store = None
    started = time.perf_counter()
    if memory_executable and memory_store:
        try:
            store = PlayerMemory(memory_executable, memory_store, directory, env, scope, player)
            memory["recalled"] = store.recall(catalog)
            memory["status"] = "recovered" if memory["recalled"] else "empty"
        except MEMORY_ERRORS:
            store = None
            memory["status"] = "unavailable"
            response["warnings"].append("memory_read_failed")
    elif memory_executable or memory_store:
        memory["status"] = "unavailable"
        response["warnings"].append("memory_configuration_incomplete")
    phases["memory_recall"] = round((time.perf_counter() - started) * 1000)
    args = {**scope, "player_id": player}
    prompt = {"sports_mcp_arguments": args, "task": TASK, "focus": params.get("focus", "balanced"),
              "depth": params.get("depth", "brief"),
              "schema": SCHEMA_VERSION, "recovered_hypotheses": [
                  {"context": note["scope"], "text": note["text"]} for note in memory["recalled"]
              ]}
    example = {"insights": [{"operation": "follow_up", "metric": "overall", "evidence_ids": ["profile"]}]}
    if assessment:
        example["insights"] = [
            {"operation": "observe", "metric": "age", "evidence_ids": ["context"]},
            {"operation": "observe", "metric": "minutes_played", "evidence_ids": ["usage"]},
            *example["insights"],
        ]
    briefing = ("Use atlas_player_dossier primeiro. Depois, retorne JSON. "
                f"Exemplo de estrutura: {json.dumps(example)}. "
                "Selecione só os itens comprovados pelo dossiê para o foco pedido.\n"
                + json.dumps(prompt, ensure_ascii=False))
    execution["prompt_bytes"] = len(((PROMPT if assessment else BRIEF_PROMPT) + briefing).encode("utf-8"))
    started = time.perf_counter()
    launched_ms = time.time_ns() // 1_000_000
    try:
        proc = run_process([str(executable), "run", "--standalone", "--agent", AGENT, "--model", "local/sports",
                            "--format", "json", briefing], directory, env, timeout)
    finally:
        phases["cli_wall"] = round((time.perf_counter() - started) * 1000)
    exited_ms = time.time_ns() // 1_000_000
    started = time.perf_counter()
    execution.update(exit_code=proc.returncode, stderr_bytes=len(proc.stderr))
    text, receipts = _read_completed(proc.stdout, execution, cli_window=(launched_ms, exited_ms))
    dossier = _verify_receipts(catalog, receipts, scope, player)
    rows = dossier["items"]
    evidence = {row["item_id"]: row for row in rows}
    if assessment and memory["recalled"]:
        # The comparison is an independent check of two verified observations.
        memory["review"] = _review_memory(memory["recalled"][0], scope, evidence)
    try:
        text = text.strip()
        blocks = re.findall(r"```(?:json)?[^\S\n]*\n(.*?)\n[^\S\n]*```", text, re.DOTALL | re.IGNORECASE)
        analysis = _json_object(blocks[0] if len(blocks) == 1 and text.count("```") == 2 else text)
    except (ValueError, RecursionError) as exc:
        raise AnalysisError("invalid_json") from exc
    if not validator("proposal_batch").is_valid(analysis):
        raise AnalysisError("schema_incompatible")
    insights, sections, hypothesis = [], {}, None
    for proposal in analysis["insights"]:
        try:
            insight = render_claim(proposal, evidence)
        except UnsupportedClaim as exc:
            response["warnings"].append(f"insight_rejected:{exc}")
            continue
        if assessment:
            section, nature = _assessment_section(proposal, evidence)
            insight.update(nature=nature, metric=proposal["metric"], unit=metric_unit(proposal["metric"]))
        if insight not in insights:
            if assessment:
                sections.setdefault(section, []).append(len(insights))
            insights.append(insight)
        if hypothesis is None and insight["kind"] == "hypothesis":
            hypothesis = proposal
    status = ("not_found" if "profile" not in evidence else "insufficient_data" if not insights
              or not any(row["metric_id"] in {"player.match", "player.rating_progress"} for row in rows) else "ok")
    result = {"insights": insights}
    if assessment:
        result.update(sections=sections, summary_indices=list(range(min(len(insights), 2))))
    response.update(status=status, result=result, limitations=dossier["limitations"],
                    evidence=[{**row, "source_revision": dossier["source_revision"]} for row in rows])
    phases["validate"] = round((time.perf_counter() - started) * 1000)
    started = time.perf_counter()
    if params.get("remember"):
        if store and hypothesis and status == "ok":
            try:
                memory["recorded"] = store.record(hypothesis, rows)
            except MEMORY_ERRORS:
                response["warnings"].append("memory_write_failed")
        else:
            response["warnings"].append("memory_write_skipped")
    phases["memory_write"] = round((time.perf_counter() - started) * 1000)


def _review_memory(note, scope, evidence):
    """Confront a stability hypothesis with a later observation of the same field."""
    result = {"status": "inconclusive", "evidence_ids": [],
              "origin_snapshot": note["scope"]["snapshot_id"],
              "text": "A hipótese segue aberta. Falta um novo ponto de perfil comparável neste corte."}
    if (note["scope"]["snapshot_id"] == scope["snapshot_id"] or "profile" not in evidence
            or note["baseline_source"] not in {"player.profile", "player.rating_progress"}):
        return result
    try:
        label, current = observed_metric(evidence["profile"], note["metric"])
    except UnsupportedClaim:
        return result
    baseline = note["baseline"]
    return {**result, "status": "unchanged_at_cut" if current == baseline else "revised_at_cut",
            "evidence_ids": ["profile"],
            "current_reference": evidence["profile"]["evidence_refs"][0],
            "text": f"{label} · {baseline} no corte de origem e {current} no corte atual. "
                    "O confronto é pontual e não estabelece tendência futura."}


def _assessment_section(proposal, evidence):
    operation = proposal["operation"]
    if operation in {"follow_up", "recommend"}:
        return "follow_up", "hypothesis" if operation == "follow_up" else "recommendation"
    if operation == "trend":
        return ("context", "interpretation") if proposal["metric"] == "team_name" else ("development", "calculation")
    row = evidence[proposal["evidence_ids"][0]]
    section = {"player.context": "context", "player.match": "performance", "player.sample_usage": "usage",
               "player.rating_progress": "development"}.get(row["metric_id"], "profile")
    derived = row["evidence_kind"] == "derived" or (section == "context" and proposal["metric"] == "age")
    return section, "calculation" if derived else "observed"


def analyze_configured_player(database, payload):
    def setting(name):
        value = os.environ.get(f"ATLAS_INTELLIGENCE_{name}")
        return Path(value) if value else None

    from .paths import current_workspace_id

    configured = os.environ.get("ATLAS_INTELLIGENCE_WORKSPACE", "")
    workspace = configured if configured == current_workspace_id() else ""
    return analyze_player(database, payload, workspace=workspace,
                          executable=setting("OPENCODE"), memory_executable=setting("MEMORY_BINARY"),
                          memory_store=setting("MEMORY_STORE"))
