"""Read-only quality audit for cached Atlas technical commission reports.

Usage:
  python -m scripts.audit_commission_reports --db path/to/atlas.sqlite3 --career-id 1

Does not contact Ollama, modify the database, or claim to score football reasoning.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any

from atlas.commission import (PLAYER_REPORT_MODES, REPORT_VERSION, _report_cache_eligible,
                              _report_recommendation_target_conflict, _validate_report_item)
from atlas.commission_prompt_policy import claim_signature, is_generic_claim


_SECTIONS = ("observations", "recommendations", "strengths",
             "development_areas", "training_suggestions")
_QUALITY_MODES = PLAYER_REPORT_MODES | {"match", "match_player", "next_match", "team_identity"}
_QUALITY_VERDICTS = {"adds_context", "repeats_data", "generic", "unsupported", "requires_review"}

def _open_read_only(db_path: Path, immutable: bool = False) -> sqlite3.Connection:
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    wal = db_path.with_name(db_path.name + "-wal")
    if immutable and wal.exists() and wal.stat().st_size:
        raise ValueError("Immutable audit requires a checkpointed database without pending WAL writes.")
    conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro" + ("&immutable=1" if immutable else ""), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def evaluate_report(payload: dict[str, Any]) -> dict[str, Any]:
    """Flags measurable failure modes; human review is required for sporting value."""
    report = payload.get("report") or {}
    if not isinstance(report, dict):
        report = {}
    facts = payload.get("fact_catalog") or []
    valid_refs = {str(fact.get("id")) for fact in facts if isinstance(fact, dict)}
    mode = str(payload.get("mode") or "")
    context = {"mode": mode, "facts": facts}
    totals = Counter()
    seen: set[str] = set()
    sample: list[str] = []

    def inspect(item: Any, section: str) -> None:
        if not isinstance(item, dict) or not str(item.get("text") or "").strip():
            return
        text = str(item["text"])
        totals["total_claims"] += 1
        signature = claim_signature(text)
        if signature in seen:
            totals["duplicate_claims"] += 1
        seen.add(signature)
        if is_generic_claim(text, section):
            totals["generic_claims"] += 1
            if len(sample) < 3:
                sample.append(text[:160])
        references = item.get("fact_refs")
        if not isinstance(references, list) or not references or not set(references).issubset(valid_refs):
            totals["missing_or_invalid_refs"] += 1
        if section == "recommendations" and _report_recommendation_target_conflict(context, mode, text):
            totals["opponent_targeted_recommendations"] += 1

    inspect(report.get("summary"), "summary")
    for section in _SECTIONS:
        for item in report.get(section) or []:
            inspect(item, section)
    summary = report.get("summary") or {}
    if isinstance(summary, dict) and summary.get("model_generated") is False:
        totals["deterministic_summary_fallback"] += 1
    if payload.get("review_required"):
        totals["review_required"] += 1
    if report.get("formation"):
        value = report["formation"]
        allowed = next((f.get("value") for f in facts if f.get("id") == "formation_options"), [])
        if not isinstance(value, dict) or value.get("shape") not in (allowed or []):
            totals["unsupported_formation"] += 1
    return {"mode": mode, "flags": dict(totals), "examples": sample}


def audit_database(db_path: Path, career_id: int | None = None,
                   limit: int = 5000, *, immutable: bool = False) -> dict[str, Any]:
    con = _open_read_only(db_path, immutable)
    try:
        table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_report_cache'"
        ).fetchone()
        if not table:
            return {"scanned": 0, "warning": "No technical_commission_report_cache table"}
        sql = ("SELECT career_id,snapshot_id,mode,scope_key,payload_json "
               "FROM technical_commission_report_cache")
        args: list[Any] = []
        if career_id is not None:
            sql += " WHERE career_id=?"
            args.append(career_id)
        sql += " ORDER BY snapshot_id,mode,scope_key LIMIT ?"
        args.append(limit)
        totals: Counter[str] = Counter()
        modes: Counter[str] = Counter()
        flagged = []
        scanned = 0
        for row in con.execute(sql, args):
            scanned += 1
            try:
                payload = json.loads(row["payload_json"] or "{}")
                quality = evaluate_report(payload)
            except (TypeError, ValueError, json.JSONDecodeError):
                totals["invalid_payload_json"] += 1
                continue
            modes[str(row["mode"])] += 1
            totals.update(quality["flags"])
            if any(quality["flags"].get(key, 0) for key in (
                    "generic_claims", "duplicate_claims", "missing_or_invalid_refs",
                    "opponent_targeted_recommendations", "unsupported_formation",
                    "deterministic_summary_fallback")) and len(flagged) < 30:
                flagged.append({"career_id": int(row["career_id"]),
                                "snapshot_id": int(row["snapshot_id"]),
                                "mode": str(row["mode"]),
                                "scope_key": str(row["scope_key"]),
                                "flags": quality["flags"],
                                "generic_examples": quality["examples"]})
        return {"scanned": scanned, "by_mode": dict(modes),
                "flags": dict(totals), "flagged_examples": flagged,
                "caveat": "These checks measure structure, specificity and contradictions; "
                          "they do not prove sporting correctness or causal insight."}
    finally:
        con.close()


def audit_cache_eligibility(db_path: Path, career_id: int | None = None,
                            limit: int = 5000, *, immutable: bool = False) -> dict[str, Any]:
    """Apply the read path's eligibility gate without generating or rewriting reports."""
    con = _open_read_only(db_path, immutable)
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_report_cache'").fetchone()
        if not exists:
            return {"scanned": 0, "warning": "No technical_commission_report_cache table"}
        where, args = (" WHERE career_id=?", [career_id]) if career_id is not None else ("", [])
        total = con.execute("SELECT COUNT(*) FROM technical_commission_report_cache" + where, args).fetchone()[0]
        sql = ("SELECT * FROM technical_commission_report_cache"
               + where + " ORDER BY career_id,snapshot_id,mode,scope_key,rowid LIMIT ?")
        counts: Counter[str] = Counter({key: 0 for key in (
            "scanned", "eligible", "ineligible", "current_version", "current_eligible", "current_ineligible")})
        modes: dict[str, Counter[str]] = {}
        digest = hashlib.sha256()
        for row in con.execute(sql, [*args, max(1, limit)]):
            digest.update(json.dumps(tuple(row), ensure_ascii=False, default=str).encode("utf-8") + b"\n")
            try:
                value = json.loads(row["payload_json"])
                current = isinstance(value, dict) and int(value.get("report_version") or 0) == REPORT_VERSION
            except (ValueError, TypeError):
                current = False
            eligible = _report_cache_eligible(row["payload_json"], ":coach:" in row["scope_key"], expected_mode=row["mode"])
            key = "eligible" if eligible else "ineligible"
            counts["scanned"] += 1
            counts[key] += 1
            counts["current_version"] += int(current)
            counts["current_" + key] += int(current)
            modes.setdefault(str(row["mode"]), Counter())[key] += 1
        return {"reportVersion": REPORT_VERSION, **dict(counts), "totalRowsMatched": total,
                "truncated": counts["scanned"] < total, "byMode": {k: dict(v) for k, v in modes.items()},
                "scannedRowsSha256": digest.hexdigest(),
                "caveat": "Eligibility against stored facts only; no provider calls, cache writes or sporting quality score."}
    finally:
        con.close()


def _json_sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def review_saved_claims(payload: dict[str, Any], reviews: dict[str, Any]) -> dict[str, Any]:
    """Keep rule validation, specificity and the recorded qualitative review separate."""
    facts, report = payload.get("fact_catalog"), payload.get("report")
    if (not isinstance(facts, list) or not isinstance(report, dict)
            or any(not isinstance(f, dict) or not isinstance(f.get("id"), str) or "value" not in f for f in facts)):
        return {"status": "invalid_report_structure", "claims": []}
    facts_by_id = {f["id"]: f for f in facts}
    if len(facts_by_id) != len(facts):
        return {"status": "duplicate_fact_ids", "claims": []}
    match = facts_by_id.get("match", {}).get("value")
    context = {"mode": payload.get("mode"), "facts": facts,
               "managed_team": match.get(match.get("managed_team_side")) if isinstance(match, dict) else None}
    entries = [("summary", 0, report.get("summary"))]
    for section in _SECTIONS:
        items = report.get(section) or []
        if not isinstance(items, list):
            return {"status": "invalid_report_structure", "claims": []}
        entries.extend((section, index, item) for index, item in enumerate(items))
    claims, seen, deterministic = [], set(), 0
    counts: Counter[str] = Counter()
    for section, index, item in entries:
        if item is None:
            continue
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            return {"status": "invalid_report_structure", "claims": []}
        if item.get("model_generated") is False:
            deterministic += 1
            continue
        digest = _json_sha256({"section": section, "index": index, "claim": item})
        reasons: list[str] = []
        try:
            supported = _validate_report_item(context, payload.get("mode"), deepcopy(item),
                                               set(facts_by_id), section, reasons)
        except (TypeError, ValueError, AttributeError, KeyError):
            supported = False
            reasons.append("invalid_claim_or_fact_structure")
        refs = item.get("fact_refs")
        refs = refs if isinstance(refs, list) else []
        signature = claim_signature(item["text"])
        duplicate = signature in seen
        seen.add(signature)
        qualitative = deepcopy(reviews.get(digest))
        counts["supported" if supported else "rejected"] += 1
        counts["reviewed" if qualitative else "pending_review"] += 1
        claims.append({"sha256": digest, "section": section, "index": index,
                       "text": item["text"], "kind": item.get("kind"),
                       "rule_validation": {"accepted": bool(supported), "reasons": reasons},
                       "specificity": {"generic": is_generic_claim(item["text"], section), "duplicate": duplicate},
                       "references": [{"id": ref, "value_sha256": _json_sha256(facts_by_id[ref]["value"])
                                       if isinstance(ref, str) and ref in facts_by_id else None} for ref in refs],
                       "qualitative_review": qualitative})
    unmatched = sorted(set(reviews) - {claim["sha256"] for claim in claims})
    return {"status": "unmatched_review_hashes" if unmatched else "reviewed" if not counts["pending_review"] else "pending_review",
            "counts": dict(counts), "deterministic_items": deterministic,
            "unmatched_review_hashes": unmatched, "claims": claims}


def audit_quality_sample(db_path: Path, manifest: dict[str, Any], career_id: int | None = None,
                         *, immutable: bool = False) -> dict[str, Any]:
    """Replay exact saved payloads; missing or replaced cases never select a substitute."""
    if not isinstance(manifest, dict) or manifest.get("version") != 1 or not isinstance(manifest.get("cases"), list):
        raise ValueError("Quality sample requires version 1 and a cases list")
    labels = set()
    for case in manifest["cases"]:
        if (not isinstance(case, dict) or not isinstance(case.get("case_id"), str)
                or not case["case_id"] or case["case_id"] in labels
                or not isinstance(case.get("mode"), str) or case["mode"] not in _QUALITY_MODES
                or any(type(case.get(key)) is not int or case[key] < 1 for key in ("career_id", "snapshot_id"))
                or any(not isinstance(case.get(key), str) or not case[key] for key in ("scope_key", "model", "source_hash"))
                or not re.fullmatch(r"[0-9a-f]{64}", str(case.get("payload_sha256", "")))
                or not isinstance(case.get("reviews", {}), dict)):
            raise ValueError("Invalid or duplicate pinned quality case")
        if career_id is not None and case["career_id"] != career_id:
            raise ValueError("Pinned case belongs to a different career")
        for digest, review in case.get("reviews", {}).items():
            if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or not isinstance(review, dict)
                    or review.get("verdict") not in _QUALITY_VERDICTS
                    or not isinstance(review.get("rationale"), str) or not review["rationale"].strip()):
                raise ValueError("Invalid qualitative review; require a claim hash, verdict and rationale")
        labels.add(case["case_id"])
    con = _open_read_only(db_path, immutable)
    try:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        where, args = (" WHERE career_id=?", [career_id]) if career_id is not None else ("", [])
        inventory: dict[str, Counter] = {mode: Counter() for mode in sorted(_QUALITY_MODES)}
        digest, total = hashlib.sha256(), 0
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='technical_commission_report_cache'").fetchone()
        rows = con.execute("SELECT * FROM technical_commission_report_cache" + where
                           + " ORDER BY career_id,snapshot_id,mode,scope_key,rowid", args) if exists else []
        for row in rows:
            digest.update(json.dumps(tuple(row), ensure_ascii=False, default=str).encode("utf-8") + b"\n")
            total += 1
            counts = inventory.setdefault(row["mode"], Counter())
            counts["total"] += 1
            try:
                payload = json.loads(row["payload_json"])
            except (ValueError, TypeError):
                payload = None
            if isinstance(payload, dict) and payload.get("report_version") == REPORT_VERSION:
                counts["current_version"] += 1
        cases = []
        for case in manifest["cases"]:
            info = {key: case[key] for key in ("case_id", "career_id", "snapshot_id", "mode", "scope_key", "model", "source_hash", "payload_sha256")}
            info["tags"] = case.get("tags", [])
            rows = con.execute("""SELECT payload_json FROM technical_commission_report_cache
                WHERE career_id=? AND snapshot_id=? AND mode=? AND scope_key=? AND model=? AND source_hash=?""",
                tuple(case[key] for key in ("career_id", "snapshot_id", "mode", "scope_key", "model", "source_hash"))).fetchall() if exists else []
            if len(rows) != 1:
                cases.append({**info, "status": "pinned_report_missing" if not rows else "ambiguous_pinned_report"})
                continue
            raw = rows[0]["payload_json"]
            if not isinstance(raw, str):
                cases.append({**info, "status": "invalid_payload"})
                continue
            actual = hashlib.sha256(raw.encode("utf-8")).hexdigest()
            if actual != case["payload_sha256"]:
                cases.append({**info, "status": "payload_changed", "actual_payload_sha256": actual})
                continue
            try:
                payload = json.loads(raw)
            except (TypeError, ValueError):
                payload = None
            if not isinstance(payload, dict) or payload.get("mode") != case["mode"]:
                cases.append({**info, "status": "invalid_payload"})
                continue
            eligible = _report_cache_eligible(raw, ":coach:" in case["scope_key"], expected_mode=case["mode"])
            reviewed = review_saved_claims(payload, case.get("reviews", {}))
            cases.append({**info, "report_version": payload.get("report_version"), "cache_eligible": eligible,
                          **reviewed})
            if payload.get("report_version") == REPORT_VERSION:
                inventory[case["mode"]]["matched_current_cases"] += 1
        return {"version": 1, "report_version": REPORT_VERSION, "sample_sha256": _json_sha256(manifest),
                "reviewer": manifest.get("reviewer"), "scanned_rows": total, "scanned_rows_sha256": digest.hexdigest(),
                "inventory_by_mode": {mode: dict(counts) for mode, counts in inventory.items()}, "cases": cases,
                "missing_current_sample_modes": sorted(mode for mode in _QUALITY_MODES if not inventory[mode]["matched_current_cases"]),
                "caveat": "Rule validation is not sporting quality. Qualitative verdicts are recorded reviews, not automatic scores. "
                          "No provider calls, cache writes, replacement samples or replay authorization."}
    finally:
        con.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="SQLite file (opened read-only)")
    parser.add_argument("--career-id", type=int, default=None)
    parser.add_argument("--limit", type=int, default=5000)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--cache-eligibility", action="store_true", help="Audit the current cache reuse gate without replay or generation.")
    selection.add_argument("--quality-sample", type=Path, help="Review a fixed JSON sample with exact payload hashes; --limit does not apply.")
    parser.add_argument("--immutable", action="store_true", help="Open a checkpointed database with no WAL writes.")
    args = parser.parse_args()
    if args.quality_sample:
        result = audit_quality_sample(args.db, json.loads(args.quality_sample.read_text(encoding="utf-8")),
                                      args.career_id, immutable=args.immutable)
    elif args.cache_eligibility:
        result = audit_cache_eligibility(args.db, args.career_id, max(1, args.limit), immutable=args.immutable)
    else:
        result = audit_database(args.db, args.career_id, max(1, args.limit), immutable=args.immutable)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
