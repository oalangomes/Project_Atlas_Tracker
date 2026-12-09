"""Mediate a model-created hypothesis through a private, offline ai-memory store."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.atlas_sports_mcp import SportsTools


SCOPE = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": 118}


def make_card(session, source):
    if session["prompt"]["result"]["stopReason"] != "end_turn":
        raise ValueError("Prior model session did not finish")
    calls = [call for call in session["provider_calls"] if call.get("model_observed") == "qwen3.5:9b" and call.get("usage")]
    if not calls:
        raise ValueError("Prior session lacks proof of local generation")
    content = "".join(update["content"]["text"] for update in session["events"]
                      if update.get("sessionUpdate") == "agent_message_chunk")
    generated, _rest = json.JSONDecoder().raw_decode(content[content.index("{"):])
    claim, recommendation = generated["claim"], generated["recommendation"]
    if any(not isinstance(value, str) or not 1 <= len(value) <= 240 for value in (claim, recommendation)):
        raise ValueError("Prior card is not within its text bounds")
    refs = generated["reference"]
    if isinstance(refs, dict):
        refs = [refs]
    if not isinstance(refs, list) or len(refs) != 1:
        raise ValueError("Expected one match result proof")
    catalog = SportsTools(source, "sports-pilot", 1, 118, immutable=True)
    fixture = catalog.call("match_stats", {**SCOPE, "fixture_id": 1723, "limit": 1}, Event())
    result = fixture["items"][0]
    if result["coverage"] != "absent" or result["evidence_refs"] != refs:
        raise ValueError("Prior evidence is outside the scoped unplayed fixture")
    if not catalog.call("verify_evidence", {**SCOPE, "reference": refs[0]}, Event())["verified"]:
        raise ValueError("Prior reference could not be verified")
    return {"type": "hypothesis", "claim": claim, "recommendation": recommendation, "status": "open",
            "recommendation_execution": "unknown", "contradictory_evidence": [], "previous_hypothesis": None,
            "scope": fixture["scope"], "source_revision": fixture["source_revision"], "evidence": refs}


@contextmanager
def memory_client(binary, store, env):
    command = [str(binary), "serve", "--transport", "stdio", "--no-watcher", "--data-dir", str(store),
               "--workspace", "atlas-lab", "--project", "career-1"]
    with subprocess.Popen(command, cwd=store.parent, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as proc:
        sequence = 0

        def send(method, params=None, *, notify=False):
            nonlocal sequence
            sequence += 1
            packet = {"jsonrpc": "2.0", "method": method}
            if not notify:
                packet["id"] = sequence
            if params is not None:
                packet["params"] = params
            proc.stdin.write(json.dumps(packet) + "\n")
            proc.stdin.flush()
            if notify:
                return None
            for line in proc.stdout:
                message = json.loads(line)
                if message.get("id") == sequence:
                    return message
            raise RuntimeError("ai-memory closed its transport")

        def page(action, project, **extra):
            response = send("tools/call", {"name": f"memory_{action}_page", "arguments": {
                "workspace": "atlas-lab", "project": project, "path": "hypotheses/fixture-1723.md", **extra}})
            result = response.get("result", {})
            if "error" in response or result.get("isError"):
                return None
            return json.loads(result["content"][0]["text"])

        try:
            response = send("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                           "clientInfo": {"name": "atlas-cycle3", "version": "1"}})
            assert "result" in response
            send("notifications/initialized", notify=True)
            yield page
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def recover(card, cutoff, career):
    scope = card["scope"]
    if scope["career_id"] != career or scope["import_sequence"] > cutoff:
        return None
    return card


def run(card, memory):
    assert [row["ifname"] for row in json.loads(subprocess.check_output(["/usr/sbin/ip", "-j", "link"]))] == ["lo"]
    with tempfile.TemporaryDirectory(prefix="atlas-generated-memory-") as temp:
        root = Path(temp)
        home, store = root / "home", root / "memory"
        home.mkdir()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8"}
        version = subprocess.check_output([str(memory), "--version"], env=env, text=True).strip()
        assert version.endswith("3.4.7")
        subprocess.run([str(memory), "init", "--data-dir", str(store)], cwd=root, env=env, check=True,
                       capture_output=True, timeout=30)
        config = tomllib.loads((store / "config.toml").read_text())
        assert not config.get("dream", {}).get("enabled")
        before = sum(path.stat().st_size for path in store.rglob("*") if path.is_file())
        body = "# Hipótese da partida 1723\n\n" + json.dumps(card, ensure_ascii=False, sort_keys=True)
        with memory_client(memory, store, env) as page:
            assert page("write", "career-1", body=body, create_only=True)
        with memory_client(memory, store, env) as page:
            retrieved = page("read", "career-1", max_chars=3500)
            assert retrieved and not retrieved.get("truncated")
            assert page("read", "career-2", max_chars=3500) is None
        restored = json.loads(retrieved["body"].split("\n\n", 1)[1])
        cutoff = card["scope"]["import_sequence"]
        assert restored == card
        assert recover(restored, cutoff - 1, 1) is None
        assert recover(restored, cutoff + 1, 2) is None
        allowed = recover(restored, cutoff + 1, 1)
        assert allowed is not None
        after = sum(path.stat().st_size for path in store.rglob("*") if path.is_file())
        return allowed, {"version": version, "verified_reference": True, "restored_after_restart": True,
                         "cross_career_denied": True, "future_card_denied": True,
                         "card_utf8_bytes": len(body.encode()), "disk_size_change_bytes": after - before}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("prior", "source", "ai-memory", "anchor", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    prior = json.loads(args.prior.read_text(encoding="utf-8"))
    retrieved, report = run(make_card(prior, args.source.resolve()), args.ai_memory.resolve(strict=True))
    args.anchor.write_text(json.dumps(retrieved, ensure_ascii=False, indent=2), encoding="utf-8")
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
