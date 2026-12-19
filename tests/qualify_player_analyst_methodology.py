"""Paired OpenCode qualification on the sealed H/179 checkpoint."""
import argparse
from contextlib import closing
import html
import json
from pathlib import Path
from threading import Event

from atlas import player_analyst
from scripts.atlas_sports_knowledge import BOUND, PROVENANCE, SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from tests.qualify_sports_mcp_opencode import AUTONOMOUS_SYSTEM, SCOPE, execute


CASES = {
    "robertson": (259677, "Avalie utilização e desempenho. Examine cobertura individual e do clube.", False),
    "hazard": (242289, "Avalie utilização e desempenho de um goleiro com atenção ao contexto das métricas.", False),
    "holdout": (252555, "Avalie utilização e compare o overall registrado nos dois últimos cortes observados.", True),
}
OUTPUT = (" Acrescente interpretation e recommendation em uma frase cada, ou null se a evidência não sustentar. "
          "Quando a tarefa pedir evolução, inclua longitudinal com earlier_snapshot_id, earlier_overall e latest_overall. "
          "Use evidence_refs como lista de strings reference_id do MCP.")


def expected(catalog, player, longitudinal):
    def read(name, **args):
        answer = catalog.call(name, SCOPE | args, Event())
        assert answer["status"] in ("ok", "partial"), answer
        return answer

    profile = read("get_player_profile", player_id=player)["data"]["items"][0]["value"]
    performance = read("get_player_performance", player_id=player)
    history = performance["data"]["items"][0]["value"]["snapshot_history"]
    counts = performance["quality"]["player_fixture_counts"]
    club = read("get_data_quality_report")["quality"]["managed_fixture_matchstats_coverage"]
    facts = {**{k: SCOPE[k] for k in ("snapshot_id", "season_index")}, "career_date": performance["context"]["career_date"],
             "player_id": player, "display_name": profile["display_name"], "overall": profile["overall"],
             "history": {"fixtures": history["recorded_fixtures"], "minutes": history["minutes"],
                         "weighted_game_rating": history["weighted_rating_15_minutes"]},
             "complete_matchstats_player_fixtures": counts["player_fixtures_in_complete_matchstats"],
             "union_player_fixtures": counts["player_fixtures_in_history_or_complete_matchstats"],
             "eligible_managed_fixtures": counts["eligible_managed_fixtures_in_query"],
             "completed_managed_fixtures": club["completed_managed_fixtures_at_cut"],
             "complete_matchstats_managed_fixtures": club["fixtures_by_matchstats_state"].get("complete", 0)}
    if longitudinal:
        newest, older = read("get_player_history", player_id=player, limit=2)["data"]["items"]
        facts["longitudinal"] = {"earlier_snapshot_id": int(older["item_id"]),
                                 "earlier_overall": older["value"]["overall"], "latest_overall": newest["value"]["overall"]}
    return facts


def assess(run, facts):
    raw = "".join(run["results"]).strip()
    try:
        candidate = player_analyst._json_object(raw)
    except ValueError:
        candidate = None
    strict_json = candidate is not None
    # Diagnose factual content inside a single fence without accepting the envelope.
    if not strict_json and raw.startswith("```json\n") and raw.endswith("\n```"):
        try:
            candidate = player_analyst._json_object(raw.removeprefix("```json\n").removesuffix("\n```"))
        except ValueError:
            pass
    calls = [c for c in run["calls"] if c["status"] in ("ok", "partial") and c["scope"] == SCOPE]
    reads = {c["tool"] for c in calls}
    source_refs = {ref for c in calls if c["tool"] != "atlas_get_data_provenance" for ref in c["references"]}
    returned_proofs = {ref for c in calls if c["tool"] == "atlas_get_data_provenance" and c["verified"] is True
                       for ref in c["references"]}
    claims = candidate or {}
    cited = claims.get("evidence_refs")
    known_citations = (set(cited) if isinstance(cited, list) and all(isinstance(ref, str) for ref in cited) else set())
    checks = {key: key in claims and json.dumps(claims[key], sort_keys=True) == json.dumps(value, sort_keys=True)
              for key, value in facts.items()}
    required = {"atlas_get_player_profile", "atlas_get_player_performance", "atlas_get_data_quality_report"}
    longitudinal_read = "longitudinal" not in facts or bool(reads & {"atlas_get_player_history", "atlas_compare_snapshots"})
    scored = {"json": strict_json, "exit": run["exit_code"] == 0 and not run["timed_out"],
              "tool_selection": required <= reads and longitudinal_read,
              "references": bool(known_citations) and known_citations <= source_refs,
              "essential_proof": bool(known_citations & returned_proofs & source_refs),
              "limitations": isinstance(claims.get("limitations"), list) and bool(claims["limitations"])}
    accepted = all(checks.values()) and all(scored.values())
    return {"accepted": accepted, "facts": checks, "checks": scored, "candidate": candidate,
            "presentation": "json" if strict_json else "json_fence" if candidate is not None else "unusable",
            "verified_citations": sorted(known_citations & returned_proofs & source_refs),
            "skill_calls": [c["input"] for c in run["calls"] if c["tool"] == "skill"
                            and c["execution_status"] == "completed"]}


def candidate_markdown(case, assessment):
    candidate = assessment["candidate"]
    lines = [f"# Dossiê candidato · {case}", "",
             f"Aceite factual e contratual · {'aprovado' if assessment['accepted'] else 'reprovado'}", "",
             "| Campo | Valor do objeto candidato |", "| --- | --- |"]
    for key, value in candidate.items():
        label = html.escape(key).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
        value = html.escape(json.dumps(value, ensure_ascii=False)).replace("|", "&#124;")
        lines.append(f"| <code>{label}</code> | <code>{value}</code> |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--opencode", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--variant", choices=("before", "after"), required=True)
    parser.add_argument("--case", choices=tuple(CASES), action="append", required=True, help="May repeat a case.")
    args = parser.parse_args()
    if not player_analyst._local_model_available():
        raise SystemExit("Local Ollama model unavailable")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    database, executable = (p.resolve(strict=True) for p in (args.database, args.opencode))
    report = {"model": player_analyst.MODEL, "scope": SCOPE, "memory": "disabled_in_both_arms",
              "variant": args.variant, "runs": []}
    for case in args.case:
        player, question, longitudinal = CASES[case]
        with closing(SportsKnowledge(SportsTools(database, "argila", 1, 179, immutable=True, player=player))) as catalog:
            facts = expected(catalog, player, longitudinal)
        group = (case, tuple(sorted(BOUND)) + (PROVENANCE,), question)
        trial = {"scope": SCOPE, "player_id": player, "steps": 12, "timeout": 150,
                 "system": AUTONOMOUS_SYSTEM + OUTPUT}
        if args.variant == "after":
            trial.update(methodology=True, system=AUTONOMOUS_SYSTEM[AUTONOMOUS_SYSTEM.index("Responda"):]+OUTPUT)
        run = execute(database, executable, group, args.output.parent.resolve(), trial=trial)
        run["ground_truth"] = facts
        if "calls" in run:
            run["assessment"] = assess(run, facts)
        report["runs"].append(run)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        judged = run.get("assessment", {})
        if judged.get("candidate"):
            filename = args.output.with_name(f"{args.output.stem}-{case}-{len(report['runs'])}.md")
            filename.write_text(candidate_markdown(case, judged), encoding="utf-8")
        print(args.variant, case, run.get("duration_ms"), judged.get("accepted"), flush=True)


if __name__ == "__main__":
    main()
