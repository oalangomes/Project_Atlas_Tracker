"""Exercise the existing Player Analyst against a static Layout H checkpoint."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from atlas import player_analyst
from atlas.intelligence_process import isolated_env, run_process


SCOPE = {"workspace": "argila", "career_id": 1, "season_index": 2, "snapshot_id": 179}
PLAYER = 259677
GROUPS = (
    ("discovery", ("get_career_context", "list_available_snapshots", "search_players"),
     'Descubra clube e data com get_career_context, o corte mais recente com list_available_snapshots '
     '(limit 1), e o ID com search_players (query "Robertson", limit 1).'),
    ("history", ("get_player_profile", "get_player_history", "compare_player_periods"),
     'Consulte o overall com get_player_profile, a observação anterior com get_player_history (limit 2) e '
     'compare períodos com compare_player_periods. Janelas 2026-08-01 a 2026-10-31 e 2026-11-01 a 2026-12-17. '
     'Passe left_from_date, left_through_date, right_from_date, right_through_date.'),
    ("performance", ("get_player_performance", "get_data_quality_report", "get_data_provenance"),
     'Use get_player_performance (section "summary") e get_data_quality_report. '
     'Valide a referência do item coverage da segunda consulta em get_data_provenance com tool, item_id, '
     'reference_id, data_revision e query_parameters exatamente como retornados, sem inventar valores.'),
)
SINGLE = (
    ("profile_lookup", ("get_player_profile",), "Consulte o overall do perfil. Chame somente atlas_get_player_profile "
     "e cite o overall observado e o snapshot. Seu único passo de investigação é uma chamada exatamente com este JSON: "
     f"{json.dumps(SCOPE | {'player_id': PLAYER, 'section': 'profile'})}."),
    ("history_lookup", ("get_player_history",),
     'Chame somente atlas_get_player_history com limit 2 para obter as datas e overall dos dois cortes mais recentes.'),
    ("period_lookup", ("compare_player_periods",),
     'Chame somente atlas_compare_player_periods com left_from_date=2026-08-01, left_through_date=2026-10-31, '
     'right_from_date=2026-11-01 e right_through_date=2026-12-17. Diga o número de atuações observadas.'),
    ("proof_lookup", ("get_data_provenance",), "Valide em atlas_get_data_provenance os argumentos fornecidos."),
    ("performance_lookup", ("get_player_performance",),
     "Chame somente atlas_get_player_performance. "
     f"Argumentos JSON exatos: {json.dumps(SCOPE | {'player_id': PLAYER, 'section': 'summary'})}. "
     "Repita explicitamente os três campos quality.observed_fixtures (união), quality.fixtures_with_history "
     "(histórico) e quality.fixtures_with_matchstats (MatchStats completo) com seus nomes e valores."),
)


def execute(database, executable, group, output_directory):
    label, names, question = group
    with TemporaryDirectory(prefix="opencode-", dir=output_directory, ignore_cleanup_errors=True) as raw:
        directory = Path(raw)
        env = isolated_env(directory)
        config = player_analyst._config(database, SCOPE, PLAYER)
        config["mcp"]["servers"]["atlas"]["command"] += ["--catalog", "evolution", "--immutable"]
        config["permissions"] = config["permissions"][:2] + [
            {"action": f"atlas_{name}", "resource": "*", "effect": "allow"} for name in names]
        config["agents"][player_analyst.AGENT].update(steps=3 if len(names) == 1 else 8, system=(
            "Você é Player Analyst. Use ferramentas do Sports MCP para fundamentar cada número. "
            "Esta sessão de homologação pede o recorte definido no comando, com uma resposta factual curta. "
            "Use todos os leitores indicados no comando, um por vez. Não compare nota de jogo com overall. "
            "Não acesse arquivos. Pare após obter as evidências e responda em português."))
        path = directory / "opencode.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        env["OPENCODE_CONFIG"] = str(path)
        version = run_process([str(executable), "--version"], directory, env, 12)
        if version.returncode or version.stdout.strip() != b"opencode v2.4.6":
            return {"scenario": label, "error": "opencode_incompatible", "exit_code": version.returncode}
        brief = (f"Escopo exato {json.dumps(SCOPE)}. Use player_id {PLAYER} quando requerido. "
                 f"{question} Responda em até quatro linhas e explicite cobertura.")
        started = monotonic()
        timed_out = False
        try:
            proc = run_process([str(executable), "run", "--standalone", "--agent", player_analyst.AGENT,
                                "--model", "local/sports", "--format", "json", brief], directory, env,
                               75 if len(names) == 1 else 150)
            stdout, exit_code = proc.stdout, proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            with (directory / "stdout").open("rb") as partial:
                stdout = partial.read(1024 * 1024)
            exit_code = None
        elapsed = round((monotonic() - started) * 1000)
    observations, response, tokens = [], [], []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        part = event.get("part", {})
        if event["type"] == "tool_use":
            state = part["state"]
            output = state.get("output", "")
            try:
                reply = player_analyst._json_object(output)
            except (ValueError, player_analyst.AnalysisError):
                reply = {}
            observations.append({"tool": part["tool"], "execution_status": state["status"],
                                 "output_bytes": len(output.encode("utf-8")), "status": reply.get("status"),
                                 "error": reply.get("error"), "verified": (reply.get("data") or {}).get("verified"),
                                 "quality": reply.get("quality"), "scope": {k: (reply.get("context") or {}).get(k) for k in SCOPE}})
        elif event["type"] == "text":
            response.append(part.get("text", ""))
        elif event["type"] == "step_finish":
            tokens.append(part.get("tokens", {}))
    completed = {item["tool"].removeprefix("atlas_") for item in observations
                 if item["execution_status"] == "completed" and item["status"] in ("ok", "partial", "empty")}
    return {"scenario": label, "duration_ms": elapsed, "exit_code": exit_code, "timed_out": timed_out, "calls": observations,
            "total_tool_bytes": sum(item["output_bytes"] for item in observations), "step_tokens": tokens,
            "results": response, "required_missing": sorted(set(names) - completed)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--opencode", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--group", choices=tuple(row[0] for row in GROUPS + SINGLE), action="append")
    args = parser.parse_args()
    if not player_analyst._local_model_available():
        raise SystemExit("The local Ollama model is unavailable")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"model": player_analyst.MODEL, "agent": player_analyst.AGENT, "runs": []}
    for group in (GROUPS + SINGLE if args.group else GROUPS):
        if args.group and group[0] not in args.group:
            continue
        if group[0] == "proof_lookup":
            from contextlib import closing
            from threading import Event
            from scripts.atlas_sports_knowledge import SportsKnowledge
            from scripts.atlas_sports_mcp import SportsTools

            source = SportsTools(args.database, "argila", 1, 179, immutable=True, player=PLAYER)
            with closing(SportsKnowledge(source)) as catalog:
                data = catalog.call("get_data_quality_report", SCOPE, Event())
            proof = {k: data["provenance"][0][k] for k in ("item_id", "reference_id")} | {
                "tool": "get_data_quality_report", "data_revision": data["context"]["data_revision"],
                "query_parameters": data["context"]["query_parameters"],
            }
            group = (*group[:2], group[2] + " Copie exatamente este JSON como argumentos: " + json.dumps(proof))
        try:
            result = execute(args.database.resolve(strict=True), args.opencode.resolve(strict=True), group,
                             args.output.parent.resolve(strict=True))
        except subprocess.TimeoutExpired:
            result = {"scenario": group[0], "error": "timeout"}
        report["runs"].append(result)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(result["scenario"], result.get("duration_ms"), result.get("required_missing", result.get("error")), flush=True)


if __name__ == "__main__":
    main()
