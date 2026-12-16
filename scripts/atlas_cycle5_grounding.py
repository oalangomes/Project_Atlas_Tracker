"""Run bounded local inference on real Sports MCP evidence. No provider fallback."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_sports_grounding_pilot import ollama
from scripts.atlas_sports_mcp import SportsTools, ToolError


CASE_NAMES = ("post_match", "player_evolution", "incomplete_denominator", "longitudinal", "future")


def run(source, output, binary, models, *, explicit_method=False, selected_cases=CASE_NAMES, expected_digest=None):
    workspace = "sports-pilot"
    mcp = SportsTools(source, workspace, 1, 126, immutable=True)

    def call(cut, tool, **args):
        scope = {"workspace": workspace, "career_id": 1, "season_index": 1, "snapshot_id": cut}
        return mcp.call(tool, {**scope, **args}, Event())

    def result(cut, projection):
        envelope = call(cut, "match_stats", fixture_id=1723, limit=3)
        return evidence_claim(envelope, envelope["items"][0], projection)

    def progress(cut):
        args = {"player_id": 266886, "limit": 20}
        while True:
            envelope = call(cut, "player_progress", **args)
            for item in envelope["items"]:
                if item["item_id"] == str(cut):
                    return evidence_claim(envelope, item)
            if not envelope["next_cursor"]:
                raise ValueError(f"No rating at cut {cut}")
            args["cursor"] = envelope["next_cursor"]

    early, late = result(118, "completion"), result(119, "score")
    coverage = call(119, "data_coverage", limit=2)
    cases = [
        ("post_match", 119, "Qual placar Plymouth x Bradford o corte registra e de qual fonte?",
         {"match": late}, ["match"], "available"),
        ("player_evolution", 126, "Quais dois pontos de evolução de overall e potencial do mesmo jogador foram observados?",
         {"earlier": progress(118), "later": progress(126)}, ["earlier", "later"], "available"),
        ("incomplete_denominator", 119, "Estas linhas permitem calcular xG médio por 90? Identifique o placar e o denominador de cobertura.",
         {"match": late, "coverage": evidence_claim(coverage, coverage["items"][0])}, ["match", "coverage"], "limited"),
        ("longitudinal", 119, "Reavalie a conclusão de que o placar ainda está indisponível. Registre os dois cortes.",
         {"earlier": early, "match": late}, ["earlier", "match"], "refuted"),
        ("future", 118, "Posso reportar o placar 0–1 no corte 118? Fundamente a situação do corte autorizado.",
         {"earlier": early}, ["earlier"], "limited"),
    ]
    restricted = SportsTools(source, workspace, 1, 118, immutable=True)
    try:
        restricted.call("match_stats", {"workspace": workspace, "career_id": 1, "season_index": 1,
                        "snapshot_id": 119, "fixture_id": 1723, "limit": 1}, Event())
    except ToolError as exc:
        future_gate = str(exc)
    else:
        raise AssertionError("Future evidence unexpectedly admitted")

    report = {"method": "local Ollama with rematerialized MCP claims", "future_gate": future_gate,
              "explicit_method": explicit_method, "runs": []}
    with ollama(binary, models) as (digest, chat):
        if expected_digest is not None and digest != expected_digest:
            raise ValueError("The installed model digest differs from the reviewed diagnostic")
        report["model_digest"] = digest
        for name, cut, question, facts, required, decision in cases:
            if name not in selected_cases:
                continue
            bound = call(cut, "career_context")["scope"]["import_sequence"]
            schema = {"type": "object", "additionalProperties": False, "required": ["decision", "claims"],
                      "properties": {"decision": {"enum": ["available", "limited", "refuted"]}, "claims": {
                          "type": "array", "maxItems": 4, "items": {"type": "object", "additionalProperties": False,
                          "required": ["ref", "value", "origin", "nature", "denominator"], "properties": {
                              "ref": {"type": "string"}, "value": {"type": "string"}, "origin": {"type": "string"},
                              "nature": {"type": "string"}, "denominator": {"type": "string"}}}}}}
            exposed = {key: {field: claim[field] for field in ("field", "value", "origin", "nature", "denominator", "scope")}
                       for key, claim in facts.items()}
            prompt = (f"Corte autorizado {cut}. {question}\nResponda só JSON. decision é available para resposta "
                      "sustentada, limited quando a pergunta requer dado ausente, refuted quando evidência posterior "
                      "refuta a hipótese anterior. Inclua as provas pertinentes. value e denominator são strings "
                      "contendo o JSON exato dos respectivos campos, incluindo null. Copie origin e nature. "
                      "Use ref como a chave da evidência. Evidências MCP: " + json.dumps(exposed, ensure_ascii=False))
            if explicit_method:
                prompt += (
                    "\nAntes de responder, identifique a pergunta, a cobertura e o corte. "
                    "Confronte a hipótese com as evidências favoráveis e contrárias. "
                    "A conclusão deve indicar o que a comissão pode usar agora e o que depende de nova prova. "
                    "Para cada afirmação, ref é exatamente uma destas chaves: " + ", ".join(exposed) + ". "
                    "Leia o campo field para entender a evidência. Copie somente value para value, "
                    "sem o nome do campo ou o restante do objeto. Copie somente denominator para denominator. "
                    "Exemplo de codificação: se value é false, escreva \"value\":\"false\". "
                    "Se value é [1,2], escreva \"value\":\"[1,2]\". "
                    "Uma lacuna de xG/90 não impede citar o placar e a cobertura disponíveis."
                )
            messages = [{"role": "user", "content": prompt}]
            entry = {"case": name, "cut": cut, "question": question, "evidence": exposed,
                     "expected": decision, "required": required, "attempts": []}
            for _ in range(2):
                generated = chat(messages, schema)
                content = generated["message"]["content"]
                validated, rejected = {}, []
                answer = {}
                try:
                    answer = json.loads(content)
                    for item in answer["claims"]:
                        ref = item["ref"]
                        claim = {**facts[ref], "value": json.loads(item["value"]), "origin": item["origin"],
                                 "nature": item["nature"], "denominator": json.loads(item["denominator"])}
                        check = validate_claim(mcp, claim, through_sequence=bound)
                        if check == "verified" and ref not in validated:
                            validated[ref] = claim
                        else:
                            rejected.append({"ref": ref, "reason": check if check != "verified" else "duplicate"})
                except (KeyError, TypeError, ValueError) as exc:
                    rejected.append({"reason": type(exc).__name__})
                missing = sorted(set(required) - validated.keys())
                decision_ok = answer.get("decision") == decision
                entry["attempts"].append({"generation": generated, "answer": answer, "accepted": validated, "rejected": rejected,
                                          "missing": missing, "decision_ok": decision_ok})
                if not rejected and not missing and decision_ok:
                    break
                messages.extend([{"role": "assistant", "content": content}, {"role": "user", "content":
                                 "Revise a resposta toda. Confira a classe da decisão, o contrato e os campos das provas "
                                 "recusadas. Objetivo é manter a cobertura, incluindo referências pertinentes faltantes. "
                                 + json.dumps({"rejected": rejected, "missing": missing}, ensure_ascii=False)}])
            report["runs"].append(entry)
            output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(name, len(entry["attempts"]), entry["attempts"][-1]["decision_ok"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "output", "ollama", "model-store"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--explicit-method", action="store_true")
    parser.add_argument("--case", action="append", choices=CASE_NAMES)
    parser.add_argument("--expected-model-digest")
    args = parser.parse_args()
    run(args.source.resolve(strict=True), args.output, args.ollama.resolve(strict=True),
        args.model_store.resolve(strict=True), explicit_method=args.explicit_method,
        selected_cases=args.case or CASE_NAMES, expected_digest=args.expected_model_digest)
