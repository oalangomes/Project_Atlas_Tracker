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


def recall_revision(revisions, catalog, *, workspace, career, cutoff):
    """Select the latest admitted revision and revalidate its original Atlas evidence."""
    from scripts.atlas_sports_grounding import validate_claim

    previous = None
    for card in revisions:
        scope = card["available_from"]
        if scope["workspace"] != workspace or scope["career_id"] != career:
            return None
        if scope["import_sequence"] > cutoff:
            break
        if card["kind"] not in {"observation_note", "hypothesis", "coach_decision", "unexecuted_recommendation"}:
            return None
        if (card["supersedes"] != (previous["revision"] if previous else None)
                or (previous and (card["card_id"] != previous["card_id"]
                                  or card["revision"] <= previous["revision"]
                                  or scope["import_sequence"] < previous["available_from"]["import_sequence"]))):
            return None
        previous = card
    if previous is None:
        return None
    for proof in previous["original_evidence"] + previous["contradictory_evidence"]:
        if validate_claim(catalog, proof, through_sequence=previous["available_from"]["import_sequence"]) != "verified":
            return None
    return {**previous, "is_primary_evidence": False}


def governance_probe(source, memory, original):
    from scripts.atlas_sports_grounding import evidence_claim

    assert [row["ifname"] for row in json.loads(subprocess.check_output(["/usr/sbin/ip", "-j", "link"]))] == ["lo"]
    catalog = SportsTools(source, "sports-pilot", 1, 119, immutable=True)
    facts = [catalog.call("match_stats", {**SCOPE, "snapshot_id": cut, "fixture_id": 1723, "limit": 1}, Event())
             for cut in (118, 119)]
    early, late = facts
    if (original["scope"], original["evidence"], original["source_revision"]) != (
            early["scope"], early["items"][0]["evidence_refs"], early["source_revision"]):
        raise ValueError("Historical memory anchor has no matching evidence")
    original_proof = evidence_claim(early, early["items"][0], "completion")
    outcome = evidence_claim(late, late["items"][0], "score")
    first = {"card_id": "fixture-1723", "revision": 1, "supersedes": None, "status": "open",
             "kind": "hypothesis", "text": original["claim"], "recommendation": original["recommendation"],
             "recommendation_execution": "unknown", "available_from": early["scope"],
             "original_evidence": [original_proof], "contradictory_evidence": []}
    latest = {**first, "revision": 2, "supersedes": 1, "status": "superseded_by_observation",
              "kind": "observation_note", "text": "O corte 119 registrou a conclusão da partida.",
              "available_from": late["scope"], "contradictory_evidence": [outcome]}
    with tempfile.TemporaryDirectory(prefix="atlas-memory-governance-") as temp:
        root = Path(temp)
        home, store = root / "home", root / "memory"
        home.mkdir()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8"}
        version = subprocess.check_output([str(memory), "--version"], env=env, text=True).strip()
        assert version.endswith("3.4.7")
        subprocess.run([str(memory), "init", "--data-dir", str(store)], cwd=root, env=env, check=True,
                       capture_output=True, timeout=30)
        assert not tomllib.loads((store / "config.toml").read_text()).get("dream", {}).get("enabled")
        with memory_client(memory, store, env) as page:
            assert page("write", "career-1", body=json.dumps([first], ensure_ascii=False), create_only=True)
        with memory_client(memory, store, env) as page:
            recovered = json.loads(page("read", "career-1", max_chars=10000)["body"])
            assert recovered == [first]
            assert page("write", "career-1", body=json.dumps([*recovered, latest], ensure_ascii=False))
        with memory_client(memory, store, env) as page:
            recovered = json.loads(page("read", "career-1", max_chars=10000)["body"])
            assert recovered == [first, latest]
            assert page("read", "career-2", max_chars=10000) is None
    high, low = late["scope"]["import_sequence"], early["scope"]["import_sequence"]

    def recall(cards, cutoff, career=1):
        return recall_revision(cards, catalog, workspace="sports-pilot", career=career, cutoff=cutoff)

    assert recall(recovered, low)["revision"] == 1
    assert recall(recovered, high)["revision"] == 2
    assert recall(recovered, low - 1) is None and recall(recovered, high, 2) is None
    assert recall([first, {**latest, "supersedes": 42}], high) is None
    assert recall([first, {**latest, "contradictory_evidence": [{**outcome, "revision": "old"}]}], high) is None
    assert not recall(recovered, high)["is_primary_evidence"]
    return {"version": version, "sessions": 3, "earlier_revision": 1, "later_revision": 2,
            "cross_career_and_future_denied": True, "invalid_lineage_and_stale_revision_denied": True,
            "primary_evidence": "sports_mcp", "revisions": recovered}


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
    for option in ("source", "ai-memory", "anchor"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--governance", action="store_true")
    args = parser.parse_args()
    if args.governance:
        print(json.dumps(governance_probe(args.source.resolve(), args.ai_memory.resolve(strict=True),
                                          json.loads(args.anchor.read_text(encoding="utf-8"))), ensure_ascii=False))
        sys.exit(0)
    if not args.prior or not args.output:
        parser.error("--prior and --output are required for the original pilot")
    prior = json.loads(args.prior.read_text(encoding="utf-8"))
    retrieved, report = run(make_card(prior, args.source.resolve()), args.ai_memory.resolve(strict=True))
    args.anchor.write_text(json.dumps(retrieved, ensure_ascii=False, indent=2), encoding="utf-8")
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
