"""One live, experimental Robertson dossier session on the sealed ARGILA H/179 cut."""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.request import ProxyHandler, build_opener

from atlas.individual_dossier import DossierEvidence, DossierEvidenceError, opencode_pages
from atlas.intelligence_process import OutputLimit, isolated_env, run_process
from atlas.player_analyst import AGENT, MODEL, _config, _json_object
from tests.qualify_individual_dossier import _facts, _markdown, _queries
from tests.qualify_sports_mcp_evolution import PLAYER, SCOPE, checksum, session


CHECKPOINT_SHA = "5769672b03c492db159e49ac7d100047e200532e58946e370bdfe8f1a459a242"
MODEL_SHA = "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
SUMMARY_READER = "get_player_performance"
SUMMARY_QUERY = SCOPE | {"player_id": PLAYER}
OPTIONS = {
    "historico": ("historico",), "matchstats": ("matchstats",),
    "periodos": ("janela_anterior", "janela_recente"), "evolucao": ("evolucao",), "perfil": ("perfil",),
    "cobertura": ("uniao_partidas", "elegiveis", "exports_clube"),
}


def _ollama_installation(address, model_id=MODEL, expected_digest=MODEL_SHA):
    client = build_opener(ProxyHandler({}))
    with client.open(f"{address}/api/tags", timeout=4) as reply:
        models = json.load(reply)["models"]
    model = next((row for row in models if row["name"] == model_id), None)
    if (model is None or model.get("digest") != expected_digest or model.get("size", 0) < 10**9
            or model.get("remote_model") or model.get("remote_host")):
        raise DossierEvidenceError("pinned_local_model_unavailable")
    with client.open(f"{address}/api/version", timeout=4) as reply:
        version = json.load(reply)["version"]
    return {"version": version, "model": model_id, "digest": model["digest"]}


def _brief(facts):
    profile = facts["perfil"]["value"]
    period_rates = [facts[key]["value"]["matchstats"]["per90"]["npk_xg_per90"]
                    for key in ("janela_anterior", "janela_recente")]
    context = {
        "perfil": {key: profile[key] for key in ("display_name", "primary_position", "alternate_positions")},
        # These two options require the in-session summary. The host still
        # verifies its own full dossier independently of model behavior.
        "historico": "consulte snapshot_history no resumo do Sports MCP",
        "matchstats": "consulte matchstats no resumo do Sports MCP",
        "periodos": {"npk_xg_por_90_agosto_outubro_e_novembro_dezembro": period_rates},
        "evolucao": facts["evolucao"]["value"],
        "cobertura": {"aparições_na_união": facts["uniao_partidas"]["value"],
                      "jogos_elegíveis": facts["elegiveis"]["value"],
                      "exports_do_clube": facts["exports_clube"]["value"]},
    }
    return (
        "Antes da resposta, use uma vez atlas_get_player_performance com estes argumentos exatos: "
        f"{json.dumps(SUMMARY_QUERY)}. "
        "Depois, escolha de duas a quatro opções por nome. Inclua historico e matchstats. "
        "Escreva em português um diagnóstico curto e uma ação concreta de acompanhamento para a comissão. "
        "Separe contribuição observada de função tática presumida. Não escreva números, datas, fórmulas, "
        "nomes de ferramentas ou IDs de recibos no diagnóstico nem na ação. O Atlas preencherá os números. "
        'Responda apenas com um objeto JSON: {"evidencias":["historico","matchstats"],'
        '"diagnostico":"uma frase qualitativa","acompanhamento":"uma ação em uma frase"}. '
        f"Estas são as opções e seus fatos iniciais: {json.dumps(context, ensure_ascii=False)}"
    )


def _completed_text(stdout):
    events = [_json_object(line) for line in stdout.splitlines() if line.strip()]
    sessions = {e.get("sessionID") for e in events if e.get("sessionID")}
    finishes = [e["part"] for e in events if e["type"] == "step_finish"]
    if (len(sessions) != 1 or any(e["type"] == "error" for e in events)
            or not finishes or finishes[-1]["reason"] != "stop"):
        raise DossierEvidenceError("incomplete_session")
    final = finishes[-1]["messageID"]
    text = "".join(e["part"]["text"] for e in events
                   if e["type"] == "text" and e["part"]["messageID"] == final).strip()
    wrapper = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", text, flags=re.DOTALL)
    candidate = _json_object(wrapper[1] if wrapper else text)
    tokens = sum(part.get("tokens", {}).get("output", 0) for part in finishes)
    if tokens <= 0:
        raise DossierEvidenceError("generation_telemetry_missing")
    reads = sum(e["type"] == "tool_use" and e["part"]["state"]["status"] == "completed" for e in events)
    return candidate, {"id": next(iter(sessions)), "output_tokens": tokens, "steps": len(finishes),
                       "input_tokens": sum(part.get("tokens", {}).get("input", 0) for part in finishes),
                       "reasoning_tokens": sum(part.get("tokens", {}).get("reasoning", 0) for part in finishes),
                       "reported_cost": sum(part.get("cost", 0) for part in finishes),
                       "completed_tool_events": reads, "format": "json_fenced" if wrapper else "json"}


def _candidate(stdout):
    candidate, session_data = _completed_text(stdout)
    if candidate.keys() != {"evidencias", "diagnostico", "acompanhamento"}:
        raise DossierEvidenceError("invalid_candidate")
    selected = candidate["evidencias"]
    if (not isinstance(selected, list) or not 2 <= len(selected) <= 4
            or any(not isinstance(key, str) or key not in OPTIONS for key in selected)
            or len(set(selected)) != len(selected) or not {"historico", "matchstats"} <= set(selected)):
        raise DossierEvidenceError("invalid_evidence_selection")
    for key in ("diagnostico", "acompanhamento"):
        prose = candidate[key]
        if (not isinstance(prose, str) or not prose.strip() or len(prose) > 420
                or "\n" in prose or "\r" in prose or any(char.isdigit() for char in prose)):
            raise DossierEvidenceError("invalid_interpretation")
    return candidate, session_data


def _run(database, executable, address, directory, prompt, output, report, timeout, *,
         player=PLAYER, tools=(SUMMARY_READER,), system=None, output_limit=None, model_id=MODEL):
    config = _config(database, SCOPE, player)
    config["agents"][AGENT].update(steps=5, system=system or (
        "Você é analista do Plymouth em escopo experimental. Investigue Robertson no recorte fixo. "
        "Escolha evidências fornecidas e formule interpretação cautelosa. A verificação e os dados "
        "do relatório são responsabilidade do Atlas. Siga exatamente o formato solicitado."))
    config["permissions"][-1:] = [{"action": f"atlas_{tool}", "resource": "*", "effect": "allow"} for tool in tools]
    config["mcp"]["servers"]["atlas"]["command"] += ["--catalog", "evolution", "--immutable"]
    config["providers"]["local"]["settings"]["baseURL"] = f"{address}/v1"
    config["providers"]["local"]["models"]["sports"].update(name=model_id, modelID=model_id)
    if output_limit is not None:
        config["providers"]["local"]["models"]["sports"]["limit"]["output"] = output_limit
    env = isolated_env(directory)
    config_path = directory / "opencode.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    env["OPENCODE_CONFIG"] = str(config_path)
    version = run_process([str(executable), "--version"], directory, env, 10)
    if version.returncode or version.stdout.strip() != b"opencode v2.4.6":
        raise DossierEvidenceError("opencode_incompatible")
    started = monotonic()
    report.update(opencode="2.4.6", session_attempts=1)
    try:
        process = run_process([str(executable), "run", "--standalone", "--agent", AGENT,
                               "--model", "local/sports", "--format", "json", prompt], directory, env, timeout)
        report["exit_code"] = process.returncode
        if process.returncode:
            raise DossierEvidenceError("opencode_error")
        return process.stdout
    finally:
        report["duration_ms"] = round((monotonic() - started) * 1000)
        for name in ("stdout", "stderr"):
            path = directory / name
            with path.open("rb") as handle:
                (output / ("opencode.jsonl" if name == "stdout" else "opencode.stderr")).write_bytes(handle.read(1024**2))


def _review(stdout, evidence, ids, facts, report):
    candidate, report["session"] = _candidate(stdout)
    selected = {key: [facts[slot]["selector"] for slot in OPTIONS[key]] for key in candidate["evidencias"]}
    report.update(candidate=candidate, selections=selected, facts=facts)
    report["receipts"] = {e: evidence.receipt(e) for e in dict.fromkeys(
        fact["selector"]["evidence_id"] for fact in facts.values())}
    if report["session"]["completed_tool_events"] == 0:
        raise DossierEvidenceError("required_mcp_read_missing")
    pages = opencode_pages(stdout)
    if any(tool != SUMMARY_READER for tool, _ in pages):
        raise DossierEvidenceError("unexpected_live_reading")
    for tool, page in pages:
        if evidence.capture(tool, page) != {"summary": ids["summary"]}:
            raise DossierEvidenceError("live_summary_mismatch")
    report["live_reading"] = evidence.receipt(ids["summary"])
    report["live_tool_calls"] = len(pages)


def _render(report, accepted):
    markdown = _markdown(report["facts"]).replace("bancada-h179.json", "sessao-h179.json", 1)
    intro = ("Seleção definida pela bancada. Valores resolvidos pelo Atlas a partir do Sports MCP.\n"
             "Diagnóstico e recomendações estão no exemplar editorial do Robertson.")
    if not accepted:
        return markdown.replace(intro, (
            "**Resultado parcial.** O Atlas preencheu e verificou o bloco factual. O OpenCode selecionou evidências, "
            "mas a leitura MCP obrigatória ficou ausente. A interpretação candidata permanece no registro JSON "
            "para revisão e fica fora do parecer publicado."), 1)
    labels = ", ".join(dict.fromkeys(s["evidence_id"] for group in report["selections"].values() for s in group))
    diagnosis = html.escape(report["candidate"]["diagnostico"])
    action = html.escape(report["candidate"]["acompanhamento"])
    markdown = markdown.replace("Dossiê factual de bancada", "Dossiê de sessão experimental", 1)
    markdown = markdown.replace(intro, "O Atlas preencheu e verificou os fatos. O OpenCode selecionou as evidências "
                                      "e produziu a interpretação experimental ao fim do relatório.", 1)
    return markdown + ("\n## Interpretação experimental do OpenCode\n\n"
                       f"- **Diagnóstico.** {diagnosis}\n- **Acompanhamento.** {action}\n"
                       f"- **Evidências selecionadas.** {labels}.\n\nRevisão esportiva humana pendente.\n")


def qualify(database, executable, port, output, timeout, replay=None):
    output.mkdir(parents=True, exist_ok=False)
    report = {"scope": SCOPE, "player_id": PLAYER, "session_attempts": 0, "status": "rejected"}
    report["sha256_before"] = checksum(database)
    try:
        if report["sha256_before"] != CHECKPOINT_SHA:
            raise DossierEvidenceError("checkpoint_mismatch")
        if replay is not None:
            original = _json_object((replay / "sessao-h179.json").read_bytes())
            if (original.get("session_attempts") != 1 or original.get("scope") != SCOPE
                    or original.get("player_id") != PLAYER or original.get("opencode") != "2.4.6"
                    or original.get("ollama", {}).get("digest") != MODEL_SHA
                    or original.get("sha256_before") != CHECKPOINT_SHA or original.get("sha256_after") != CHECKPOINT_SHA):
                raise DossierEvidenceError("replay_scope_mismatch")
            report["source_session"] = {k: original[k] for k in ("session_attempts", "opencode", "ollama", "duration_ms")}
            stdout = (replay / "opencode.jsonl").read_bytes()
        else:
            address = f"http://127.0.0.1:{port}"
            report["ollama"] = _ollama_installation(address)
        with session(database, "--catalog", "evolution") as ask:
            def call(tool, args):
                return ask("tools/call", {"name": tool, "arguments": args})["result"]["structuredContent"]

            evidence = DossierEvidence(SCOPE, PLAYER, call)
            ids = _queries(call, evidence)
            facts = _facts(evidence, ids)
            if replay is None:
                with TemporaryDirectory(prefix="cli-", dir=output, ignore_cleanup_errors=True) as raw:
                    stdout = _run(database, executable, address, Path(raw), _brief(facts), output, report, timeout)
            _review(stdout, evidence, ids, facts, report)
    except (DossierEvidenceError, ValueError, OSError, subprocess.TimeoutExpired, OutputLimit) as exc:
        report["error"] = str(exc) if isinstance(exc, DossierEvidenceError) else type(exc).__name__
    report["sha256_after"] = checksum(database)
    if report["sha256_after"] != report["sha256_before"]:
        report["error"] = "checkpoint_changed"
    if "error" not in report:
        report["status"] = "accepted_experimental"
        (output / "sessao-h179.md").write_text(_render(report, True), encoding="utf-8")
    elif report["error"] == "required_mcp_read_missing":
        report["status"] = "factual_verified_procedure_incomplete"
        (output / "sessao-h179.md").write_text(_render(report, False), encoding="utf-8")
    (output / "sessao-h179.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--opencode", type=Path)
    parser.add_argument("--ollama-port", type=int, choices=range(1, 65536), metavar="PORT")
    parser.add_argument("--replay", type=Path, help="Review an existing capture without an additional OpenCode session.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=300, choices=range(1, 301), metavar="SECONDS")
    args = parser.parse_args()
    if args.replay is None and (args.opencode is None or args.ollama_port is None):
        parser.error("provide --opencode and --ollama-port for a live session, or --replay for an existing capture")
    if args.replay is not None and (args.opencode is not None or args.ollama_port is not None):
        parser.error("--replay cannot be combined with the live session options")
    report = qualify(args.database.resolve(strict=True), args.opencode.resolve(strict=True) if args.opencode else None,
                     args.ollama_port, args.output.resolve(), args.timeout, args.replay)
    print(f'{report["status"]}: {report["session_attempts"]} new session(s), '
          f'{len(report.get("receipts", {}))} verified receipts')
    if "error" in report:
        print(report["error"])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
