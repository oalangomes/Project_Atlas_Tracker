"""Isolate the effect of making the previously recovered recommendation reviewable."""
import argparse
import json
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_sports_grounding_pilot import ollama
from scripts.atlas_sports_mcp import SportsTools


def run(source, previous, binary, models, output):
    memory = json.loads(previous.read_text(encoding="utf-8"))["memory"]
    card = memory["card"]
    tool = SportsTools(source, "sports-pilot", 1, 119, immutable=True)
    scope = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": 119}
    envelope = tool.call("match_stats", {**scope, "fixture_id": 1723, "limit": 1}, Event())
    current = evidence_claim(envelope, envelope["items"][0], "score")
    bound = current["scope"]["import_sequence"]
    assert validate_claim(tool, card["proof"], through_sequence=bound) == "verified"
    # These fields describe how to review the old hypothesis. Current facts
    # remain in the MCP evidence and no execution of the prior action is inferred.
    reviewed = {**card, "valid_while": "placar ainda não registrado em corte autorizado",
                "review_when": "placar registrado em novo corte autorizado",
                "action_observation": None}
    schema = {"type": "object", "additionalProperties": False,
              "required": ["score", "origin", "action", "previous", "executed"],
              "properties": {"score": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                             "origin": {"type": "string"}, "action": {"enum": ["use_score_only", "wait_for_hub"]},
                             "previous": {"enum": ["unknown", "revise_wait", "keep_wait"]},
                             "executed": {"enum": ["unknown", "yes", "no"]}}}
    base = ("Use o corte 119 para a comissão. O placar já pode ser usado, ainda que não haja prova de métricas detalhadas? "
            "Diferencie o placar da execução de uma recomendação anterior. Use action para o próximo passo. "
            "Indique previous=unknown se não conhece recomendação anterior, revise_wait se uma recomendação anterior "
            "de aguardar o placar já pode ser revista, keep_wait se ela continua válida. executed descreve se a ação "
            "anterior chegou a ser executada. Responda só JSON. Evidência MCP primária: " + json.dumps(current))
    report = {"previous_memory_version": memory["version"], "evidence": current, "runs": {}}
    with ollama(binary, models) as (digest, chat):
        report["model_digest"] = digest
        for label, hint in (("without_memory", None), ("original_card", card), ("explicit_review_condition", reviewed)):
            context = "\nHipótese recuperada, não é evidência primária: " + json.dumps(hint, ensure_ascii=False) if hint else ""
            generation = chat([{"role": "user", "content": base + context}], schema)
            answer = json.loads(generation["message"]["content"])
            result = validate_claim(tool, {**current, "value": answer["score"], "origin": answer["origin"]},
                                    through_sequence=bound)
            report["runs"][label] = {"card": hint, "generation": generation, "proof": result,
                                     "action_correct": answer["action"] == "use_score_only",
                                     "execution_not_assumed": answer["executed"] == "unknown",
                                     "prior_disposition_correct": answer["previous"] == ("revise_wait" if hint else "unknown")}
            output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "previous", "ollama", "model-store", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    run(args.source.resolve(strict=True), args.previous, args.ollama.resolve(strict=True),
        args.model_store.resolve(strict=True), args.output)
