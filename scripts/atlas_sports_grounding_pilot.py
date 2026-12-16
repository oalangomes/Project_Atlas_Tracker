"""Replay one sporting case with a local model and a fixed MCP fact budget."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time
from urllib.error import URLError
from urllib.request import Request, ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_grounding import evidence_claim, validate_claim
from scripts.atlas_sports_mcp import SportsTools
from scripts.atlas_sports_opencode_pilot import MODEL, PROMPT, memory_context


@contextmanager
def ollama(binary, model_store):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{listener.getsockname()[1]}"
    client = build_opener(ProxyHandler({}))
    with TemporaryDirectory(prefix="atlas-ollama-") as home:
        env = {**os.environ, "OLLAMA_HOST": address, "OLLAMA_NO_CLOUD": "1",
               "OLLAMA_MODELS": str(model_store), "HOME": home, "USERPROFILE": home}
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy",
                    "OLLAMA_API_KEY"):
            env.pop(key, None)
        with subprocess.Popen([str(binary), "serve"], cwd=binary.parent, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                deadline = time.monotonic() + 60
                while True:
                    if process.poll() is not None:
                        raise RuntimeError("The isolated Ollama server exited")
                    try:
                        with client.open(f"http://{address}/api/tags", timeout=2) as response:
                            installed = next((item for item in json.load(response)["models"] if item["name"] == MODEL), None)
                        break
                    except (URLError, TimeoutError):
                        if time.monotonic() > deadline:
                            raise TimeoutError("The isolated Ollama server did not start")
                        time.sleep(0.25)
                if not installed:
                    raise RuntimeError("The pinned model is absent in the local store")

                def chat(messages, schema=None):
                    params = {"model": MODEL, "messages": messages, "think": False, "stream": False,
                              "options": {"seed": 1723, "temperature": 0, "num_predict": 900}, "keep_alive": "2m"}
                    if schema:
                        params["format"] = schema
                    req = Request(f"http://{address}/api/chat", json.dumps(params).encode(),
                                  headers={"Content-Type": "application/json"})
                    with client.open(req, timeout=180) as response:
                        result = json.load(response)
                    if result.get("model") != MODEL or not result.get("done") or not result.get("eval_count"):
                        raise ValueError("No local generation receipt for the pinned model")
                    return result

                yield installed["digest"], chat
            finally:
                process.terminate()
                process.wait(timeout=15)


SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["claims"],
    "properties": {"claims": {"type": "array", "minItems": 2, "maxItems": 2, "items": {
        "type": "object", "additionalProperties": False,
        "required": ["reference", "field", "value", "origin", "coverage", "nature"],
        "properties": {
            "reference": {"type": "string", "enum": ["E118", "E119"]},
            "field": {"type": "string", "enum": ["completion", "score"]},
            "value": {"anyOf": [{"type": "boolean"},
                                {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "integer"}}]},
            "origin": {"type": "string"}, "coverage": {"type": "string"},
            "nature": {"type": "string", "enum": ["observed", "derived"]},
        },
    }}},
}


def run(args):
    catalog = SportsTools(args.source, "sports-pilot", 1, 119, immutable=True)
    calls, result_handles = [], {}
    for cut in (118, 119):
        scope = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": cut}
        for tool, inputs in (("career_context", {}), ("data_coverage", {"limit": 3}),
                             ("match_stats", {"fixture_id": 1723, "limit": 4})):
            inputs = {**scope, **inputs}
            envelope = catalog.call(tool, inputs, Event())
            if envelope["next_cursor"]:
                envelope["next_cursor"] = True
            calls.append({"tool": tool, "arguments": inputs, "response": envelope})
            if tool == "match_stats":
                result_handles[f"E{cut}"] = envelope, envelope["items"][0]
    scope = calls[-1]["response"]["scope"]
    ref = result_handles["E119"][1]["evidence_refs"][0]
    verify_args = {key: value for key, value in scope.items() if key != "import_sequence"}
    verify_args["reference"] = ref
    calls.append({"tool": "verify_evidence", "arguments": verify_args,
                  "response": catalog.call("verify_evidence", verify_args, Event())})
    card = json.loads(args.card.read_text(encoding="utf-8"))
    early, result = result_handles["E118"]
    if (card["scope"], card["source_revision"], card["evidence"]) != (
            early["scope"], early["source_revision"], result["evidence_refs"]):
        raise ValueError("Stale memory input")
    prompt = (PROMPT + "\nNeste replay controlado as chamadas já foram executadas. Use as respostas a seguir. "
              "E118 e E119 identificam o primeiro item de match_stats do corte correspondente.\n"
              + json.dumps(calls, ensure_ascii=False))
    report = {"calls": calls, "card": card, "runs": []}
    with ollama(args.ollama.resolve(strict=True), args.model_store.resolve(strict=True)) as (digest, chat):
        report["model_digest"] = digest
        for variant in args.variants:
            instruction = prompt + (memory_context(card) if variant != "B" else "")
            if variant == "D":
                instruction += (
                    "\nPara a variante diagnóstica retorne somente duas afirmações JSON. "
                    "Para E118 informe completion (booleano), e para E119 informe score "
                    "(array [mandante, visitante]). Informe origin, coverage e o campo evidence_kind "
                    "(observed ou derived) ao preencher nature. "
                    "Não inclua recomendação ou texto livre neste contrato.")
            generated = chat([{"role": "user", "content": instruction}], SCHEMA if variant == "D" else None)
            entry = {"variant": variant, "instruction": instruction, "generation": generated,
                     "publication": "unverified"}
            if variant == "D":
                claims, problems, seen = [], [], set()
                try:
                    model_claims = json.loads(generated["message"]["content"])["claims"]
                    for proposed in model_claims:
                        handle, field = proposed["reference"], proposed["field"]
                        seen.add((handle, field))
                        envelope, row = result_handles[handle]
                        claim = evidence_claim(envelope, row, field)
                        claim.update({key: proposed[key] for key in ("value", "origin", "coverage", "nature")})
                        claims.append(claim)
                        problems.append(validate_claim(catalog, claim, through_sequence=scope["import_sequence"]))
                    if len(claims) != 2 or seen != {("E118", "completion"), ("E119", "score")}:
                        problems.append("required_claims_missing")
                except (KeyError, ValueError, TypeError):
                    problems.append("invalid_contract")
                entry.update(claims=claims, validation=problems,
                             publication="lab_claims_verified" if problems == ["verified", "verified"] else "unverified")
            report["runs"].append(entry)
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(variant, generated["eval_count"], entry["publication"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "card", "ollama", "model-store", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--variants", default="BCD", choices=["BCD", "D"])
    run(parser.parse_args())
