"""Semantic claim checking for the isolated Sports MCP pilot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_sports_mcp import SUBJECT, SCOPED, SportsTools, ToolError, encode


def evidence_claim(envelope, row, field="value"):
    value = row["value"]
    if field == "score" and row["metric_id"] == "fixture.result" and row["coverage"] == "available":
        value = [value["home_score"], value["away_score"]]
    elif field == "completion" and row["metric_id"] == "fixture.result":
        value = value["is_completed"] == 1
    elif field != "value":
        raise ValueError("unsupported_projection")
    return {
        "type": row["item_id"], "entity": row["temporal_identity"], "metric": row["metric_id"],
        "metric_version": row["metric_version"], "field": field, "value": value, "unit": row["unit"],
        "scope": envelope["scope"], "origin": row["origin"], "revision": envelope["source_revision"],
        "denominator": row["denominator"], "coverage": row["coverage"], "nature": row["evidence_kind"],
        "references": row["evidence_refs"],
    }


def validate_claim(catalog, claim, *, through_sequence):
    """Verify the exact scoped row and its supported projection; never validate prose."""
    if not isinstance(claim, dict):
        return "invalid_contract"
    try:
        scope = claim["scope"]
        if type(scope["import_sequence"]) is not int:
            return "invalid_contract"
        if scope["import_sequence"] > through_sequence:
            return "future_evidence"
        refs = claim["references"]
        if not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict):
            return "invalid_reference"
        reference = refs[0]
        arguments = {key: scope[key] for key in SCOPED}
        cancelled = Event()
        verification = catalog.call("verify_evidence", {**arguments, "reference": reference}, cancelled)
        if not verification["verified"]:
            return "invalid_reference"
        if verification["scope"] != scope:
            return "scope_mismatch"
        if verification["source_revision"] != claim["revision"]:
            return "stale_revision"
        tool = reference["tool"]
        if tool in SUBJECT:
            arguments[SUBJECT[tool]] = reference["subject_id"]
        arguments["limit"] = 20
        while True:
            envelope = catalog.call(tool, arguments, cancelled)
            if envelope["source_revision"] != verification["source_revision"] or envelope["scope"] != scope:
                return "stale_revision"
            for row in envelope["items"]:
                if row["evidence_refs"] == refs:
                    expected = evidence_claim(envelope, row, claim["field"])
                    for key, value in expected.items():
                        if key not in claim or encode(claim[key]) != encode(value):
                            return f"mismatch:{key}"
                    return "verified" if claim.keys() == expected.keys() else "invalid_contract"
            if not envelope["next_cursor"]:
                return "invalid_reference"
            arguments["cursor"] = envelope["next_cursor"]
    except ToolError as exc:
        return str(exc)
    except (KeyError, TypeError, ValueError, AttributeError):
        return "invalid_contract"


def load_trace(trace):
    pending, calls = {}, []
    for event in trace["mcp"]:
        if event.get("request") == "tools/call":
            pending[event["id"]] = event["parameters"]
        message = event.get("response", {})
        if message.get("id") not in pending:
            continue
        request = pending.pop(message["id"])
        result = message.get("result", {})
        blocks = result.get("content", [])
        response = json.loads(blocks[0]["text"]) if blocks else {"error": "missing_response"}
        # Cursor signatures are ephemeral, and the original opaque token is unnecessary.
        if response.get("next_cursor"):
            response["next_cursor"] = True
        arguments = {key: value for key, value in request["arguments"].items() if key != "cursor"}
        calls.append({"tool": request["name"], "arguments": arguments, "response": response})
    return calls


def replay(source, trace, card):
    from scripts.atlas_sports_opencode_pilot import PROMPT, memory_context

    catalog = SportsTools(source, "sports-pilot", 1, 119, immutable=True)
    calls = load_trace(trace)
    final = "".join(event["content"]["text"] for event in trace["events"]
                    if event.get("sessionUpdate") == "agent_message_chunk").removeprefix("PRONTO")
    verified_calls = [call for call in calls if call["tool"].endswith("verify_evidence")]
    args = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": 119}
    late = catalog.call("match_stats", {**args, "fixture_id": 1723, "limit": 1}, Event())
    early = catalog.call("match_stats", {**args, "snapshot_id": 118, "fixture_id": 1723, "limit": 1}, Event())
    score = evidence_claim(late, late["items"][0], "score")
    completion = evidence_claim(early, early["items"][0], "completion")
    probes = {
        "score_claim_cited_as_hub_totals": {**score, "origin": "hub_season_totals"},
        "score_claim_bound_to_snapshot": score,
        "earlier_completion": completion,
    }
    audit = {key: validate_claim(catalog, claim, through_sequence=late["scope"]["import_sequence"])
             for key, claim in probes.items()}
    return {
        "kind": "recorded_inference_replay", "model": trace["provider_calls"][0]["model_observed"],
        "instructions": {"warmup": "Responda só PRONTO. Aguarde a investigação.",
                         "task_reconstructed_from_baseline": PROMPT + memory_context(card)},
        "provider_calls": trace["provider_calls"], "mcp_calls": calls, "retrieved_memory": card,
        "final_response": final, "references_verified_by_agent": [call["arguments"]["reference"] for call in verified_calls],
        "adjudication": {"claims_transcribed_by_evaluator": probes, "semantic_validation": audit,
                         "publication": "unverified"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "trace", "card", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    report = replay(args.source, json.loads(args.trace.read_text(encoding="utf-8")),
                    json.loads(args.card.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
