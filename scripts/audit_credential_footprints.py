"""Inventory historical credential-shaped bytes and known settings without emitting values."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3


SIGNATURES = {
    "google_api_shape": re.compile(rb"AIza[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"),
    "groq_api_shape": re.compile(rb"gsk_[A-Za-z0-9]{40,80}(?![A-Za-z0-9])"),
    "openai_api_shape": re.compile(rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,220}(?![A-Za-z0-9_-])"),
    "anthropic_api_shape": re.compile(rb"sk-ant-[A-Za-z0-9_-]{30,220}(?![A-Za-z0-9_-])"),
    "bearer_assignment": re.compile(rb"(?:Authorization|authorization)[\x22\s:=]{1,12}(?:Bearer|bearer) [A-Za-z0-9._-]{16,220}"),
}
SUFFIXES = {".sqlite", ".sqlite3", ".db", ".log", ".json", ".jsonl", ".txt", ".md", ".ini", ".env", ".html", ".bak", ".csv"}


def raw_counts(path):
    counts, size, tail = Counter(), 0, b""
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024**2), b""):
            size += len(block)
            data = tail + block
            boundary = max(0, len(data) - 512)
            for name, pattern in SIGNATURES.items():
                counts[name] += sum(match.start() < boundary for match in pattern.finditer(data))
            tail = data[boundary:]
        for name, pattern in SIGNATURES.items():
            counts[name] += sum(1 for _ in pattern.finditer(tail))
    return size, {key: count for key, count in counts.items() if count}


def key_slots(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        if not conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='app_settings'").fetchone():
            return {"settings_table_absent": 1}
        row = conn.execute("SELECT value FROM app_settings WHERE key='llm_config'").fetchone()
        if row is None:
            return {"llm_config_absent": 1}
        doc = json.loads(row[0])
        counts = Counter()
        for slot in (doc.get("keys") or {}).values():
            if not isinstance(slot, str) or not slot.strip():
                counts["empty_or_invalid"] += 1
            elif slot.startswith("dpapi:"):
                counts["dpapi_wrapped"] += 1
            else:
                counts["plaintext_settings_slot"] += 1
        return dict(counts) or {"no_key_slots": 1}


def inventory(roots):
    files, errors, matches, settings = set(), [], [], []
    for root in roots:
        root = root.resolve()
        if root.is_file():
            files.add(root)
        elif root.is_dir():
            files.update(file for file in root.rglob("*") if file.is_file() and not file.is_symlink()
                         and (file.suffix.lower() in SUFFIXES or file.name.endswith(("-wal", "-journal"))
                              or file.name.startswith(".env")))
        else:
            errors.append({"path": str(root), "phase": "root_missing"})
    total_bytes, scanned = 0, 0
    for file in sorted(files):
        if file.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
            try:
                settings.append({"path": str(file), "counts": key_slots(file)})
            except (OSError, ValueError, sqlite3.Error, AttributeError, TypeError):
                errors.append({"path": str(file), "phase": "settings_unreadable"})
        try:
            size, counts = raw_counts(file)
        except OSError:
            errors.append({"path": str(file), "phase": "bytes_unreadable"})
            continue
        total_bytes += size
        scanned += 1
        if counts:
            matches.append({"path": str(file), "counts": counts})
    return {"files_scanned": scanned, "bytes_scanned": total_bytes, "signature_classes": list(SIGNATURES),
            "matches": matches, "known_settings": settings, "gaps": errors,
            "limits": ["Raw ASCII signatures cover selected formats and can overlap or yield false positives.",
                       "Compressed artifacts, arbitrary encodings, other accounts and other locations are outside this run."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(inventory(args.roots), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
