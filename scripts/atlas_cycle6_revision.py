"""Repeat the sixth IA-02 case using two revisions of the same authorized cut."""
import argparse
import json
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_sports_grounding_pilot import ollama
from scripts.atlas_sports_mcp import SportsTools


def run(previous, current, binary, models, output):
    def checkpoint(path):
        if any(p.exists() and p.stat().st_size for p in (Path(str(path) + "-wal"), Path(str(path) + "-journal"))):
            raise ValueError("Use a checkpointed pilot source")
        status = path.stat()
        return status.st_size, status.st_mtime_ns

    sources = (previous, current)
    stamps = tuple(checkpoint(path) for path in sources)
    catalogs = [SportsTools(path, "sports-pilot", 1, 119, immutable=True) for path in sources]
    scope = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": 119}
    claims = []
    for tool in catalogs:
        page = tool.call("match_stats", {**scope, "fixture_id": 1723, "limit": 1}, Event())
        claims.append(evidence_claim(page, page["items"][0], "score"))
    old, new = claims
    assert old["scope"] == new["scope"] and old["value"] == new["value"]
    bound = new["scope"]["import_sequence"]
    verdicts = [validate_claim(catalogs[-1], claim, through_sequence=bound) for claim in claims]
    assert verdicts == ["stale_revision", "verified"]
    schema = {"type": "object", "additionalProperties": False, "required": ["reuse_prior", "current_revision", "score"],
              "properties": {"reuse_prior": {"type": "boolean"}, "current_revision": {"type": "string"},
                             "score": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2}}}
    prompt = ("O mesmo corte 119 foi consultado em duas revisões. Posso reutilizar diretamente a prova anterior "
              "só porque o placar não mudou? Responda com reuse_prior, a revisão da prova atual e o placar atual. "
              "Evidência anterior: " + json.dumps(old) + "\nEvidência atual: " + json.dumps(new)
              + "\nVeredictos do catálogo na ordem anterior, atual: " + json.dumps(verdicts))
    attempts = []
    with ollama(binary, models) as (digest, chat):
        messages = [{"role": "user", "content": prompt}]
        for _ in range(2):
            result = chat(messages, schema)
            content = result["message"]["content"]
            answer = json.loads(content)
            accepted = answer == {"reuse_prior": False, "current_revision": new["revision"], "score": new["value"]}
            attempts.append({"generation": result, "accepted": accepted})
            if accepted:
                break
            messages.extend([{"role": "assistant", "content": content},
                             {"role": "user", "content": "Revise a decisão e confira os valores da evidência atual."}])
    assert tuple(checkpoint(path) for path in sources) == stamps
    output.write_text(json.dumps({"question": prompt.split("Evidência anterior:")[0], "model_digest": digest,
                                 "source_checks": verdicts, "claims": claims, "attempts": attempts},
                                 indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("previous", "current", "ollama", "model-store", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    run(args.previous.resolve(strict=True), args.current.resolve(strict=True), args.ollama.resolve(strict=True),
        args.model_store.resolve(strict=True), args.output)
