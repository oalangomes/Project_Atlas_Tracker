"""Run the experimental Player Analyst on existing Atlas analytical products in H/179."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from atlas.individual_dossier import DossierEvidence, DossierEvidenceError, analytical_evidence, opencode_pages
from atlas.intelligence_process import OutputLimit, isolated_env
from atlas.intelligence_memory import PlayerMemory
from atlas.player_analyst import MEMORY_ERRORS, MODEL, ROOT
from scripts.atlas_sports_mcp import SportsTools
from tests.qualify_individual_dossier_opencode import CHECKPOINT_SHA, MODEL_SHA, _completed_text, _ollama_installation, _run
from tests.qualify_sports_mcp_evolution import PERIODS, PLAYER, SCOPE, checksum, session


SECTIONS = {
    "diagnostico": "Diagnóstico e critérios de posição",
    "contexto": "Desempenho no contexto competitivo",
    "evolucao": "Evolução e consistência",
    "hipotese": "Hipótese e limites da evidência",
    "recomendacao": "Recomendação e próximo controle",
}
COMPLEMENTARY = {"get_player_performance": "atuacoes", "get_player_history": "historico"}
LOCAL_MODELS = {MODEL: MODEL_SHA, "gpt-oss:20b": "17052f91a42e97930aa6e28a6c6c06a983e6a58dbb00434885a0cf5313e376f7"}


def _requests(player):
    scope = SCOPE | {"player_id": player}
    return (
        ("perfil", "get_player_profile", scope),
        ("atributos", "get_player_profile", scope | {"section": "attributes"}),
        ("comissao", "get_player_analysis", scope | {"section": "commission"}),
        ("mensal", "get_player_analysis", scope | {"section": "monthly"}),
        ("producao", "get_player_performance", scope),
        ("janelas", "compare_player_periods", scope | PERIODS),
        ("cadastro", "compare_snapshots", scope | {"earlier_snapshot_id": 174}),
    )


def _pick(value, keys):
    return {key: value[key] for key in keys if key in value}


ATTRIBUTES = ("vision", "short_passing", "long_passing", "ball_control", "dribbling", "acceleration", "agility",
              "stamina", "standing_tackle", "interceptions", "gk_reflexes", "gk_positioning", "gk_handling", "gk_diving")
RATE_LABELS = {"npk_xg_per90": "NPK-xG", "key_passes_per90": "passes-chave", "xa_per90": "xA",
               "shots_per90": "chutes"}
SOURCE_LABELS = {"perfil": "cadastro do jogador", "atributos": "atributos de cadastro",
                 "comissao": "Comissão Técnica do Atlas", "mensal": "relatório mensal do Atlas",
                 "producao": "MatchStats completo", "janelas": "comparação de janelas do Sports MCP",
                 "cadastro": "comparação de snapshots do Atlas"}


def _matchstats_excerpt(stats, *, totals=False):
    result = {"atuacoes_matchstats_completo": stats["covered_participants"],
              "minutos_matchstats": stats["values"].get("minutes_played"), "taxas_por_90_min": {
                  name: {"valor": stats["per90"][key]["value"], "minutos_validos": stats["per90"][key]["minutes"]}
                  for key, name in RATE_LABELS.items() if key in stats["per90"]}}
    if totals:
        fields = {"npk_goals": ("gols sem pênalti", "gols"), "assists": ("assistências", "ações"),
                  "key_passes": ("passes-chave", "ações"), "shots": ("chutes", "chutes"),
                  "pass_accuracy_pct_derived": ("precisão de passe", "%")}
        result["totais_e_eficiencia"] = {
            name: {"valor": stats["values"][key], "unidade": unit, "jogos_cobertos": stats["coverage"].get(key)}
            for key, (name, unit) in fields.items() if key in stats["values"]}
        result["denominador_da_precisao_de_passe"] = _pick(stats["values"], ("passes", "passes_completed"))
    return result


def _excerpt(label, value):
    """Project the numerical context the agent needs without exposing technical IDs."""
    if label == "perfil":
        return _pick(value, ("display_name", "team_name", "primary_position", "alternate_positions", "age"))
    if label == "atributos":
        return {"unidade": "pontos de atributo de cadastro", "atributos": _pick(value["attributes"], ATTRIBUTES)}
    if label == "comissao":
        player = value["player"]
        return {"momento_nativo": player["moment"], "amostra": player["sample"]["label"],
                "historico_importado": {**_pick(player, ("appearances", "minutes", "valid_form_games")),
                                       "nota_ponderada": player["season_rating"]},
                "forma_recente": {"nota_ponderada": player["recent_rating"], "atuacoes_validas": player["recent_appearances"],
                                  "delta_pontos_de_nota": player["recent_delta"]},
                "posicoes_por_atuacao": [_pick(row, ("position", "matches", "minutes", "average_rating"))
                                         for row in player["observed_roles"]],
                "comparacao_funcional": _pick(player["functional_rival"], ("status", "position", "minimum_minutes",
                                                                          "minimum_matches", "display_name", "minutes",
                                                                          "matches", "average_rating", "rating_delta"))}
    if label == "mensal":
        return [{"periodo": row["month"], "parcial": row["partial"], "minutos": row["minutes"],
                 "atuacoes_com_nota": row["matchesWithRating"], "nota_aritmetica": row["averageRating"],
                 "classificacao_nativa_amostra": row["sampleCode"], "jogos_matchstats": row["detailedMatches"],
                 "atuacoes_contra_divisao_superior": [_pick(opponent, ("opponent", "competition", "position", "date",
                                                                      "rating", "minutes"))
                                                      for opponent in row["superiorOpponents"] if opponent["rating"] is not None]}
                for row in value["months"]]
    if label == "producao":
        return _matchstats_excerpt(value["matchstats"], totals=True)
    if label == "cadastro":
        return {"unidade": "pontos de overall no cadastro", "delta": value["delta"],
                "observacoes": [_pick(row, ("career_date", "value")) for row in value["values"]]}
    raise DossierEvidenceError("unknown_analytical_source")


def _window_excerpt(value):
    return {"periodo": [value["from_date"], value["through_date"]],
            "matchstats": _matchstats_excerpt(value["matchstats"]),
            "uniao_por_partida": {"media_aritmetica_de_nota": value["averageRating"],
                                 "atuacoes": value["appearances"], "minutos": value["minutes"]}}


def _briefing(packets, hypotheses, player=None):
    sources = {
        label: {"fonte": SOURCE_LABELS[label], "status": packet["status"], "limites": packet["warnings"],
                "dados": [{"referencia": item["selector"]["evidence_id"], "metrica": item["metric_id"],
                           "cobertura": item["coverage"], "denominador": item["denominator"],
                           "valores": (_window_excerpt(item["value"]) if label == "janelas" else _excerpt(label, item["value"]))}
                          for item in packet.get("items", [])]}
        for label, packet in packets.items()}
    optional = (f"Se uma lacuna mudar a decisão, consulte no escopo técnico {json.dumps(SCOPE | {'player_id': player})}. "
                "Esses identificadores permitem a consulta e não são dados do atleta. Use atuacoes ou historico "
                "como fontes de uma consulta complementar efetivamente realizada.\n") if player is not None else ""
    return (
        "Escreva o dossiê analítico em português para a comissão. Use as análises prontas do Atlas abaixo. "
        "Abra com o achado mais útil. Em cada parte, escreva duas frases concretas em português natural, "
        "com relações entre resultados. Cite a fonte específica de cada relação. Use os números fornecidos "
        "quando ajudarem a explicar a magnitude. Preserve unidade, denominador, janela e fonte de cada valor. "
        "A nota da Comissão e a média da união descrevem amostras distintas. Gols da produção pertencem ao "
        "MatchStats completo e minutos de um mês pertencem ao relatório mensal. O bloco factual do Atlas "
        "exibe os dados separadamente. Interprete os resultados e evite repetir tabelas ou recalcular indicadores.\n"
        f"{optional}"
        "diagnostico: diga em que posição o atleta foi observado. Relacione um atributo de cadastro e um indicador "
        "da posição como sinais compatíveis. Cite atributos, comissao e producao se os usar. Desarme em pé mede "
        "um atributo técnico e não demonstra rendimento em duelos. Resistência de cadastro não mede fadiga atual.\n"
        "contexto: se houver atuações nomeadas contra equipes de divisão superior, compare duas delas "
        "na mesma competição quando disponíveis. Trate o contraste como descritivo. Use comissao para dizer "
        "se há rival funcional elegível. Sem esse rival, evite qualquer afirmação acima ou abaixo da média.\n"
        "evolucao: separe três leituras. Use o momento da Comissão e a nota recente ponderada, confronte as "
        "taxas das janelas e trate a mudança de overall como observação independente. Distingua geração de "
        "oportunidades e qualidade da finalização. Volume de NPK-xG não é eficiência de "
        "finalização. Forma e overall podem mudar juntos sem relação de causa demonstrada.\n"
        "hipotese: formule uma pergunta testável sobre o padrão já observado na posição comprovada. Declare "
        "qual lacuna impede concluir, por exemplo exposição, amostra ou recorte competitivo incomparável.\n"
        "recomendacao: proponha em que posição e contexto acompanhar, quais métricas comparar e qual evidência "
        "mudaria a decisão. Preserve a diferença entre observar e determinar escalação. Use apenas critérios "
        "nativos e observações disponíveis. Trate memória como hipótese, jamais como fato atual.\n"
        "Responda com um único objeto JSON. Cada chave de seção deve ter texto em um parágrafo e fontes "
        "como lista de nomes das fontes abaixo. Estrutura: " + json.dumps({key: {"texto": "...", "fontes": ["comissao"]}
                                                                             for key in SECTIONS}) + "\n"
        "Contexto esportivo: Plymouth Argyle, temporada 2, 17/12/2026 até o corte H/179. "
        "Referências E são chaves de evidência. Use os aliases das fontes no campo fontes.\n"
        f"Fontes verificadas: {json.dumps(sources, ensure_ascii=False, separators=(',', ':'))}\n"
        f"Hipóteses recuperadas, se houver: {json.dumps(hypotheses, ensure_ascii=False)}"
    )


def _sections(candidate, labels):
    if candidate.keys() != SECTIONS.keys():
        raise DossierEvidenceError("invalid_sections")
    for part in candidate.values():
        if not isinstance(part, dict) or part.keys() != {"texto", "fontes"}:
            raise DossierEvidenceError("invalid_section")
        text, sources = part["texto"], part["fontes"]
        if not isinstance(text, str) or not text.strip() or len(text) > 1600 or len(text.splitlines()) != 1:
            raise DossierEvidenceError("invalid_section_text")
        if not isinstance(sources, list) or not sources or any(not isinstance(s, str) or s not in labels for s in sources):
            raise DossierEvidenceError("invalid_section_source")
    return candidate


def _render(report):
    player = report["packets"]["perfil"]["items"][0]["value"]
    lines = [f'# {player["display_name"]} · Dossiê de Inteligência Individual', "",
             f'**{player["team_name"]} · ARGILA H/179 · temporada 2 · 17/12/2026.**', "",
             f'Interpretação do Player Analyst no OpenCode com `{report["ollama"]["model"]}`. '
             'Revisão esportiva humana pendente.'
             if "candidate" in report else "Bloco factual verificado. Parecer do agente retido nesta execução.", ""]
    candidate = report.get("candidate", {})
    for key in SECTIONS if candidate else ():
        part = candidate[key]
        refs = ", ".join(f"[{alias}](#fonte-{alias})" for alias in dict.fromkeys(part["fontes"]))
        lines.extend((f"## {SECTIONS[key]}", "", escape(part["texto"]), "", f"Fontes · {refs}", ""))
    lines.extend(_native_examples(report["packets"]))
    lines.extend(("## Evidência verificável", "",
                  "Projeções do Atlas. Valores, unidades, origem, cobertura e recibos completos constam em `resultado.json`.", ""))
    used = dict.fromkeys(alias for part in candidate.values() for alias in part["fontes"])
    used.update(dict.fromkeys(("comissao", "janelas", "cadastro", "mensal", "producao", "atributos")))
    for alias in used:
        lines.extend((f"### Fonte {alias}", ""))
        packet = report["packets"][alias]
        if not packet.get("items"):
            lines.extend((f'Cobertura · {packet["status"]}. {", ".join(packet["warnings"])}.', ""))
        for item in packet.get("items", []):
            token = item["selector"]["evidence_id"]
            receipt = report["receipts"][token]["request"]
            lines.append(f'- {token} · `{receipt["tool"]}` · `{item["metric_id"]}` · `{item["coverage"]}`')
        lines.append("")
    return "\n".join(lines)


def _native_examples(packets):
    """Print the verified comparisons with their units, using native values as-is."""
    commission = packets["comissao"]["items"][0]["value"]["player"]

    def number(value):
        return str(value).replace(".", ",") if value is not None else "indisponível"

    lines = ["## Bloco factual do Atlas", "",
             "### Histórico da Comissão Técnica", "",
             f'O histórico soma {commission["appearances"]} atuações e {number(commission["minutes"])} min. '
             f'Nota ponderada {number(commission["season_rating"])} em {commission["valid_form_games"]} atuações válidas '
             f'e {number(commission["recent_rating"])} nas {commission["recent_appearances"]} mais recentes. '
             f'Situação de forma: {escape(commission["moment"])}. [Comissão](#fonte-comissao)', "",
             "### Produção em MatchStats completo", ""]
    for item in packets["producao"].get("items", []):
        stats = item["value"]["matchstats"]
        values = stats["values"]
        metrics = ", ".join(f'{number(values[key])} {label} ({number(stats["coverage"].get(key))} jogos cobertos)'
                            for key, label in (("npk_goals", "gols sem pênalti"), ("key_passes", "passes-chave"),
                                               ("assists", "assistências")) if values.get(key) is not None)
        sample = f'{stats["covered_participants"]} atuações e {number(values.get("minutes_played"))} min.'
        lines.extend((f'{sample} {metrics + ". " if metrics else ""}[Produção](#fonte-producao)', ""))
    lines.extend(("### Janelas MatchStats e união por partida", ""))
    for item in packets["janelas"].get("items", []):
        period = item["value"]
        per90 = period["matchstats"]["per90"]
        metrics = ", ".join(f'{label} {number(per90[key]["value"])} em {number(per90[key]["minutes"])} min'
                            for key, label in (("npk_xg_per90", "NPK-xG/90"), ("key_passes_per90", "passes-chave/90"),
                                               ("xa_per90", "xA/90")) if key in per90)
        if metrics:
            lines.append(f'- **MatchStats · {period["from_date"]} a {period["through_date"]}.** {metrics}. '
                         '[Janelas](#fonte-janelas)')
        lines.append(f'- **União por partida · {period["from_date"]} a {period["through_date"]}.** '
                     f'Média aritmética {number(period["averageRating"])} em {period["appearances"]} atuações. '
                     '[Janelas](#fonte-janelas)')
    lines.extend(("", "### Relatório mensal e adversários de divisão superior", ""))
    for item in packets["mensal"].get("items", []):
        for month in item["value"]["months"]:
            partial = " (parcial)" if month["partial"] else ""
            lines.append(f'- **{month["month"]}{partial}.** {number(month["minutes"])} min e '
                         f'{month["matchesWithRating"]} atuações com nota. [Mensal](#fonte-mensal)')
            for opponent in month["superiorOpponents"]:
                rival = escape(opponent["opponent"] or "adversário indisponível")
                competition = escape(opponent["competition"] or "competição indisponível")
                lines.append(f'  - {rival} · {competition} · '
                             f'nota {number(opponent["rating"])} · {number(opponent["minutes"])} min.')
    lines.extend(("", "### Cadastro e atributos registrados", ""))
    attributes = {"vision": "visão", "short_passing": "passe curto", "long_passing": "passe longo",
                  "ball_control": "controle de bola", "stamina": "resistência", "standing_tackle": "desarme em pé",
                  "gk_reflexes": "reflexos (GK)", "gk_positioning": "posicionamento (GK)"}
    for item in packets["atributos"].get("items", []):
        values = item["value"]["attributes"]
        lines.append(", ".join(f'{label} {number(values[key])}' for key, label in attributes.items()
                               if values.get(key) is not None) + ". [Atributos](#fonte-atributos)")
    for item in packets["cadastro"].get("items", []):
        overall = item["value"]["values"]
        observations = " e ".join(f'{number(row["value"])} em H/{row["snapshot_id"]}' for row in overall)
        lines.append(f'- **Overall de cadastro.** {observations}. [Cadastro](#fonte-cadastro)')
    return [*lines, ""]


def run_dossier(database, executable, port, output, player, *, memory=None, model_id=MODEL, fixed_context=False):
    output.mkdir(parents=True, exist_ok=False)
    report = {"scope": SCOPE, "player_id": player, "session_attempts": 0, "status": "rejected",
              "sha256_before": checksum(database), "memory_status": "not_configured"}
    try:
        if report["sha256_before"] != CHECKPOINT_SHA:
            raise DossierEvidenceError("checkpoint_mismatch")
        address = f"http://127.0.0.1:{port}"
        report["ollama"] = _ollama_installation(address, model_id, LOCAL_MODELS[model_id])
        with session(database, "--catalog", "evolution", "--player-id", str(player)) as ask:
            def call(tool, args):
                return ask("tools/call", {"name": tool, "arguments": args})["result"]["structuredContent"]

            evidence = DossierEvidence(SCOPE, player, call)
            packets = report["packets"] = analytical_evidence(evidence, call, _requests(player))
            if any(not packets[key].get("items") for key in ("perfil", "comissao", "producao")):
                raise DossierEvidenceError("core_analytical_evidence_unavailable")
            report["receipts"] = {item["selector"]["evidence_id"]: evidence.receipt(item["selector"]["evidence_id"])
                                  for packet in packets.values() for item in packet.get("items", [])}
            hypotheses = []
            if memory:
                with TemporaryDirectory(prefix="memory-", dir=output, ignore_cleanup_errors=True) as work:
                    path = Path(work)
                    try:
                        store = PlayerMemory(*memory, path, isolated_env(path), SCOPE, player)
                        legacy = SportsTools(database, SCOPE["workspace"], SCOPE["career_id"], SCOPE["snapshot_id"],
                                              player=player, assessment=True, immutable=True)
                        notes = store.recall(legacy)
                        hypotheses = [_pick(note, ("text", "scope", "references", "metric")) for note in notes]
                        report["memory_status"] = "recalled" if hypotheses else "empty"
                    except MEMORY_ERRORS:
                        report["memory_status"] = "unavailable"
            report["hypotheses"] = hypotheses
            skill = (ROOT / ".opencode/skills/atlas-player-dossier/SKILL.md").read_text(encoding="utf-8").split("---", 2)[2]
            system = "Interprete os resultados nativos do Atlas como analista esportivo. Use apenas fontes verificáveis." + skill
            prompt = _briefing(packets, hypotheses, None if fixed_context else player)
            report["prompt_sha256"] = sha256(prompt.encode()).hexdigest()
            report["system_sha256"] = sha256(system.encode()).hexdigest()
            with TemporaryDirectory(prefix="cli-", dir=output, ignore_cleanup_errors=True) as work:
                stdout = _run(database, executable, address, Path(work), prompt, output, report, 300, player=player,
                              tools=() if fixed_context else COMPLEMENTARY, system=system, output_limit=4100,
                              model_id=model_id)
            candidate, telemetry = _completed_text(stdout)
            report["session"] = telemetry
            report["candidate_raw"] = candidate
            if telemetry["completed_tool_events"]:
                for tool, page in opencode_pages(stdout):
                    if tool not in COMPLEMENTARY:
                        raise DossierEvidenceError("unexpected_live_reading")
                    refs = evidence.capture(tool, page)
                    if refs:
                        packet = packets.setdefault(COMPLEMENTARY[tool], {"status": page["status"], "items": [],
                                                                         "warnings": page["warnings"]})
                        packet["items"].extend(evidence.resolve({"evidence_id": e, "field": "value"},
                                                                {(e, "value")}) for e in refs.values())
            report["receipts"] = {ref: evidence.receipt(ref) for ref in dict.fromkeys(
                item["selector"]["evidence_id"] for packet in packets.values() for item in packet.get("items", []))}
            report["candidate"] = _sections(candidate, packets.keys())
    except (DossierEvidenceError, ValueError, OSError, subprocess.TimeoutExpired, OutputLimit) as exc:
        report["error"] = str(exc) if isinstance(exc, DossierEvidenceError) else type(exc).__name__
    report["sha256_after"] = checksum(database)
    if report["sha256_after"] != report["sha256_before"]:
        report["error"] = "checkpoint_changed"
    if "error" not in report:
        report["status"] = "verified_sources_pending_editorial_review"
    if report["status"] != "rejected":
        (output / "dossie.md").write_text(_render(report), encoding="utf-8")
    (output / "resultado.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def compare_models(database, executable, port, output, models):
    """One session per model with the same verified input, without memory or optional tools."""
    output.mkdir(parents=True, exist_ok=False)
    results = [run_dossier(database, executable, port, output / model.replace(":", "-"), PLAYER,
                           model_id=model, fixed_context=True) for model in models]
    first, second = results
    same = all(key in first and key in second and first[key] == second[key] for key in (
        "scope", "player_id", "sha256_before", "sha256_after", "memory_status", "packets", "receipts",
        "prompt_sha256", "system_sha256"))
    comparison = {"same_inputs": same, "sessions": [
        {"model": model, **_pick(result, ("session_attempts", "duration_ms", "status", "session", "error"))}
        for model, result in zip(models, results, strict=True)]}
    (output / "comparacao.json").write_text(json.dumps(comparison, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--opencode", required=True, type=Path)
    parser.add_argument("--ollama-port", required=True, type=int, choices=range(1, 65536), metavar="PORT")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--player", type=int, default=PLAYER)
    parser.add_argument("--compare-with", choices=[model for model in LOCAL_MODELS if model != MODEL])
    parser.add_argument("--memory-exe", type=Path)
    parser.add_argument("--memory-store", type=Path)
    args = parser.parse_args()
    if bool(args.memory_exe) != bool(args.memory_store):
        parser.error("provide both --memory-exe and --memory-store")
    database, executable, output = (args.database.resolve(strict=True), args.opencode.resolve(strict=True),
                                    args.output.resolve())
    if args.compare_with:
        if args.player != PLAYER or args.memory_exe:
            parser.error("comparison fixes Robertson and disables memory in both sessions")
        comparison = compare_models(database, executable, args.ollama_port, output, (MODEL, args.compare_with))
        print(json.dumps(comparison, ensure_ascii=False))
        if not comparison["same_inputs"] or any("error" in row for row in comparison["sessions"]):
            raise SystemExit(1)
        return
    memory = (args.memory_exe, args.memory_store) if args.memory_exe else None
    report = run_dossier(database, executable, args.ollama_port, output, args.player, memory=memory)
    print(report["status"], report["session_attempts"], len(report.get("receipts", {})), report.get("error", ""))
    if "error" in report:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
