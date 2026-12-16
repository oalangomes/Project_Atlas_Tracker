"""Measure the same indexed HTTP routes before, during and after local inference."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threading import Event
import time
from urllib.parse import urlsplit
from urllib.request import Request, ProxyHandler, build_opener


MODEL = "qwen3.5:9b"
API = "http://127.0.0.1:11434/api/chat"
PATHS = ("full_squad", "aggregate")


def generate(started):
    body = {"model": MODEL, "stream": False, "think": False, "keep_alive": "2m",
            "options": {"num_predict": 800}, "messages": [{"role": "user", "content":
                "Em português, descreva doze exercícios diferentes para treinar passe e movimentação num time fictício. "
                "Para cada exercício, explique a montagem, a execução e como medir o resultado."}]}
    http = build_opener(ProxyHandler({}))
    request = Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    start = time.monotonic()
    started.set()
    with http.open(request, timeout=120) as response:
        observed = json.load(response)
    end = time.monotonic()
    if observed.get("model") != MODEL or not observed.get("eval_count"):
        raise ValueError("Local inference was not verified")
    return {"started": start, "finished": end, "model": observed["model"], "tokens": observed["eval_count"],
            "load_ns": observed["load_duration"], "generation_ns": observed["eval_duration"]}


def sample(server):
    http = build_opener(ProxyHandler({}))
    rows = []
    for name in PATHS:
        start = time.monotonic()
        with http.open(server["host"] + server["routes"][name], timeout=60) as response:
            first = time.monotonic()
            size = len(response.read())
            backend = response.headers.get("Server-Timing")
        end = time.monotonic()
        rows.append({"route": name, "started": start, "finished": end, "first_headers_ms": (first - start) * 1000,
                     "body_ms": (end - start) * 1000, "server_timing": backend, "bytes": size})
    return rows


def compare(server):
    url = urlsplit(server["host"])
    if url.scheme != "http" or url.hostname != "127.0.0.1" or any(not server["routes"][key].startswith("/api/") for key in PATHS):
        raise ValueError("Expected the isolated Atlas loopback server")
    begin = sample(server)
    started = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(generate, started)
        if not started.wait(10):
            future.result()
            raise TimeoutError("Generation process did not start")
        during = sample(server)
        llm = future.result()
    for row in during:
        row["overlap_inference"] = min(llm["finished"], row["finished"]) > max(llm["started"], row["started"])
    return {"snapshot": server["snapshot"], "before": begin, "during": during, "after": sample(server), "ollama": llm}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(json.loads(args.address.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
