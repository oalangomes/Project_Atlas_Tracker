"""Run a fixed Plymouth pilot through the native Commission and local Ollama."""
from __future__ import annotations

import argparse
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas import commission
from scripts.audit_commission_reports import evaluate_report


MODEL = "qwen3.5:9b"
ENDPOINT = "http://127.0.0.1:11434/api/chat"
CASES = (
    ("post_match", "match", 119, 1723, None),
    ("recent_form", "player_form", 126, None, 266886),
    ("player_development", "player", 81, None, 266886),
)


def run(source):
    actual_open = commission.urllib.request.urlopen
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        for case, mode, cut, fixture, player in CASES:
            calls = []

            def observe(request, *, timeout):
                if request.full_url == "http://127.0.0.1:11434/api/tags" and request.get_method() == "GET":
                    return actual_open(request, timeout=timeout)
                payload = json.loads(request.data)
                if request.full_url != ENDPOINT or payload.get("model") != MODEL:
                    raise RuntimeError("Provider outside the local pilot")
                with actual_open(request, timeout=timeout) as response:
                    raw = response.read()
                info = json.loads(raw)
                calls.append({key: info.get(key) for key in (
                    "model", "done_reason", "prompt_eval_count", "eval_count", "total_duration", "load_duration"
                )})
                calls[-1]["configured_model"] = payload["model"]
                calls[-1]["output_token_limit"] = payload["options"]["num_predict"]
                if info.get("model") != MODEL or not info.get("eval_count"):
                    raise ValueError("Ollama response does not prove the requested generation")
                return io.BytesIO(raw)

            prepared = commission._prepare_commission_report(conn, 1, cut, mode, fixture, player, None, "pt", None,
                                                             local_model=MODEL)
            start = time.monotonic()
            with patch.object(commission.urllib.request, "urlopen", observe):
                result = commission.get_commission_report(conn, 1, cut, mode, fixture, player, force_refresh=True,
                                                          language="pt", _prepared=prepared, _persist=False)
            yield {"case": case, "cut": cut, "provider_calls": calls, "wall_s": round(time.monotonic() - start, 2),
                   "audit": evaluate_report(result), "result": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        for row in run(args.source.resolve()):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print(row["case"], row["provider_calls"], flush=True)


if __name__ == "__main__":
    main()
