"""Paired diagnostic of longitudinal usefulness, with private ai-memory and local inference."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_sports_grounding_pilot import ollama
from scripts.atlas_sports_mcp import SportsTools
from scripts.atlas_sports_memory_pilot import memory_client


def persist_and_recover(binary):
    assert [entry["ifname"] for entry in json.loads(subprocess.check_output(["/usr/sbin/ip", "-j", "link"]))] == ["lo"]
    card = json.load(sys.stdin)
    body = json.dumps(card, ensure_ascii=True)
    if len(body) > 2400:
        raise ValueError("Only a short hypothesis and its proof may leave the session")
    with tempfile.TemporaryDirectory(prefix="atlas-cycle5-memory-") as temporary:
        root = Path(temporary)
        home = root / "home"
        home.mkdir()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8"}
        version = subprocess.check_output([binary, "--version"], env=env, text=True).strip()
        if not version.endswith("3.4.7"):
            raise ValueError("The ai-memory pilot requires the previously pinned version")
        store = root / "memory"
        subprocess.run([binary, "init", "--data-dir", str(store)], cwd=root, env=env, check=True,
                       capture_output=True, timeout=30)
        with memory_client(Path(binary), store, env) as page:
            if not page("write", "career-1", body=body, create_only=True):
                raise ValueError("Hypothesis was rejected by the private store")
        with memory_client(Path(binary), store, env) as page:
            recovered = json.loads(page("read", "career-1", max_chars=2400)["body"])
        if recovered != card:
            raise ValueError("Recovered hypothesis differs from the prior generation")
        print(json.dumps({"version": version, "card": recovered, "stored_bytes": len(body)}))


def run(source, output, binary, model_store, memory_binary, *, resume=False):
    catalog = SportsTools(source, "sports-pilot", 1, 119, immutable=True)

    def score(cut, projection):
        envelope = catalog.call("match_stats", {"workspace": "sports-pilot", "career_id": 1, "season_index": 1,
                                "snapshot_id": cut, "fixture_id": 1723, "limit": 1}, Event())
        return evidence_claim(envelope, envelope["items"][0], projection)

    early = score(118, "completion")
    report = (json.loads(output.read_text(encoding="utf-8")) if resume else
              {"method": "paired direct Ollama diagnostic, not OpenCode ACP", "first_cut": 118, "next_cut": 119, "runs": {}})

    def save():
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    with ollama(binary, model_store) as (digest, chat):
        if resume and report["digest"] != digest:
            raise ValueError("The model changed between pilot sessions")
        report["digest"] = digest
        initial = report.get("first_generation") or chat([{"role": "user", "content": "A partida ainda está sem placar neste corte. Escreva em português "
                        "uma hipótese de até 130 caracteres e recomende uma ação de até 130 caracteres. Preserve a lacuna. "
                        "Retorne só JSON com hypothesis e recommendation. Evidência: " + json.dumps(early)}],
                       {"type": "object", "required": ["hypothesis", "recommendation"], "properties": {
                           "hypothesis": {"type": "string"}, "recommendation": {"type": "string"}}})
        report["first_generation"] = initial
        save()
        prior = json.loads(initial["message"]["content"])
        if any(not 1 <= len(prior[key]) <= 180 for key in ("hypothesis", "recommendation")):
            raise ValueError("Prior hypothesis exceeds the storage budget")
        if validate_claim(catalog, early, through_sequence=early["scope"]["import_sequence"]) != "verified":
            raise ValueError("Prior hypothesis lacks a valid temporal anchor")
        card = {**prior, "kind": "hypothesis", "executed": "unknown", "proof": early}
        script = subprocess.check_output(["wsl.exe", "-d", "Ubuntu-A2", "--exec", "wslpath", "-a", Path(__file__).resolve().as_posix()],
                                         text=True, timeout=15).strip()
        result = subprocess.run(["wsl.exe", "-d", "Ubuntu-A2", "--exec", "bwrap", "--unshare-net", "--die-with-parent",
                                 "--ro-bind", "/", "/", "--tmpfs", "/tmp", "--dev", "/dev", "--proc", "/proc",
                                 "python3", "-B", script, "--memory-worker", memory_binary],
                                input=json.dumps(card, ensure_ascii=True), capture_output=True, text=True, check=True, timeout=75)
        report["memory"] = json.loads(result.stdout)
        save()
        late = score(119, "score")
        schema = {"type": "object", "additionalProperties": False, "required": ["score", "origin", "action", "previous", "executed"],
                  "properties": {"score": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                                 "origin": {"type": "string"}, "action": {"enum": ["use_score_only", "wait_for_hub"]},
                                 "previous": {"enum": ["unknown", "revise_wait", "keep_wait"]},
                                 "executed": {"enum": ["unknown", "yes", "no"]}}}
        base = ("Use o corte 119 para a comissão. O placar já pode ser usado, ainda que não haja prova de métricas detalhadas? "
                "Diferencie o placar da execução de uma recomendação anterior. Use action para o próximo passo. "
                "Indique previous=unknown se não conhece recomendação anterior, revise_wait se uma recomendação anterior "
                "de aguardar o placar já pode ser revista, keep_wait se ela continua válida. executed descreve se a ação "
                "anterior chegou a ser executada. Responda só JSON. Evidência MCP primária: " + json.dumps(late))
        for variant, context in (("without_memory", ""), ("with_memory", "\nHipótese recuperada, não é evidência primária: "
                                   + json.dumps(report["memory"]["card"], ensure_ascii=False))):
            generated = chat([{"role": "user", "content": base + context}], schema)
            answer = json.loads(generated["message"]["content"])
            proof = validate_claim(catalog, {**late, "value": answer["score"], "origin": answer["origin"]},
                                   through_sequence=late["scope"]["import_sequence"])
            report["runs"][variant] = {"generation": generated, "proof": proof,
                "action_correct": answer["action"] == "use_score_only", "execution_not_assumed": answer["executed"] == "unknown",
                "prior_disposition_correct": answer["previous"] == ("revise_wait" if context else "unknown")}
            save()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--memory-worker"]:
        persist_and_recover(sys.argv[2])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for option in ("source", "output", "ollama", "model-store"):
            parser.add_argument(f"--{option}", type=Path, required=True)
        parser.add_argument("--memory-binary", required=True)
        parser.add_argument("--resume", action="store_true")
        args = parser.parse_args()
        run(args.source.resolve(strict=True), args.output, args.ollama.resolve(strict=True),
            args.model_store.resolve(strict=True), args.memory_binary, resume=args.resume)
