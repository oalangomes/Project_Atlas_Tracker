"""Run a live HTTP A/B comparison with disposable Atlas data and local Ollama."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
import urllib.request

from atlas import commission, player_analyst
from atlas.server_http import AtlasHttpServer
from tests.test_atlas_sports_mcp import SportsMcpTests
from tests.test_player_analyst import request, seed_match


def post(server, career, route, value):
    url = f"http://127.0.0.1:{server.server_port}/api/careers/{career}/commission/{route}"
    req = urllib.request.Request(url, json.dumps(value).encode(), {"Content-Type": "application/json"})
    try:
        response = urllib.request.urlopen(req, timeout=330)
    except HTTPError as error:
        response = error
    with response:
        return {"http_status": response.status, "body": json.load(response)}


def native_baseline(server, career, snapshot):
    native = commission.get_commission_report_for_database
    original_open = urllib.request.urlopen
    counters = {}

    def track(req, *args, **kwargs):
        if isinstance(req, urllib.request.Request) and req.full_url == "http://127.0.0.1:11434/api/chat":
            with original_open(req, *args, **kwargs) as upstream:
                payload = upstream.read()
            metadata = json.loads(payload)
            counters.update({key: metadata.get(key) for key in ("prompt_eval_count", "eval_count", "total_duration")})
            return io.BytesIO(payload)
        return original_open(req, *args, **kwargs)

    started = monotonic()
    with patch.object(commission, "get_commission_report_for_database",
                      side_effect=lambda *a, **kw: native(*a, **kw, _local_model=player_analyst.MODEL)):
        with patch.object(urllib.request, "urlopen", side_effect=track):
            result = post(server, career, "report", {"snapshot_id": snapshot, "player_ea_id": 7,
                                                    "mode": "player", "force_refresh": True})
    return {**result, "duration_ms": round((monotonic() - started) * 1000), "ollama_counters": counters}


def qualify(opencode, ai_memory, store, output, *, depth="brief"):
    samples = SportsMcpTests()
    samples.setUp()
    try:
        seed_match(samples)
        third = samples.fixture.package("a", 3)
        (third.path / "players.csv").write_text(
            "player_id,display_name,team_id,team_name,overall,potential,primary_position,short_passing,stamina,finishing\n"
            "7,Player a,10,Club,63,70,CM,76,72,57\n", encoding="utf-8")
        later = samples.fixture.load(third).database_snapshot_id
        context = {**samples.args, "snapshot_id": later}
        env = {"ATLAS_INTELLIGENCE_WORKSPACE": "lab", "ATLAS_INTELLIGENCE_OPENCODE": str(opencode),
               "ATLAS_INTELLIGENCE_MEMORY_BINARY": str(ai_memory), "ATLAS_INTELLIGENCE_MEMORY_STORE": str(store),
               "ATLAS_OLLAMA_TIMEOUT_SECONDS": "120"}
        identity = SimpleNamespace(apply_payload=lambda value, *args, **kwargs: value)
        state = SimpleNamespace(database=samples.db, club_names=identity, settings=identity)
        report = {}

        def emit(name, result):
            report[name] = result
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(name, result.get("http_status"), result.get("body", {}).get("status"), flush=True)

        with (patch.dict(os.environ, env), patch("atlas.paths.current_workspace_id", return_value="lab"),
              AtlasHttpServer(("127.0.0.1", 0), state) as server):
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                before = samples.fixture.facts()
                before_hash = sha256(samples.db.path.read_bytes()).hexdigest()
                emit("seed", post(server, samples.career, "player-analyst", request(
                    samples.args, parameters={"focus": "development", "remember": True, "depth": depth})))
                emit("opencode", post(server, samples.career, "player-analyst", request(
                    context, output_format="markdown", parameters={"depth": depth})))
                emit("source_check", {"rows_equal": samples.fixture.facts() == before,
                                      "database_sha256_before": before_hash,
                                      "database_sha256_after": sha256(samples.db.path.read_bytes()).hexdigest()})
                emit("native", native_baseline(server, samples.career, later))
            finally:
                server.shutdown()
                thread.join()
        return report
    finally:
        samples.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--ai-memory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--depth", choices=("brief", "assessment"), default="brief")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="atlas-qualification-memory-", dir=args.output.resolve().parent) as tmp:
        # The adapter initializes the isolated stdio store on first access.
        result = qualify(args.opencode.resolve(strict=True), args.ai_memory.resolve(strict=True),
                         Path(tmp), args.output, depth=args.depth)
    source = result["source_check"]
    if (result["opencode"]["body"].get("status") != "ok"
            or not result["seed"]["body"].get("memory", {}).get("recorded")
            or result["opencode"]["body"].get("memory", {}).get("status") != "recovered"
            or result["native"]["http_status"] != 200
            or not result["native"]["ollama_counters"].get("eval_count")
            or not source["rows_equal"] or source["database_sha256_before"] != source["database_sha256_after"]):
        raise SystemExit("Live qualification incomplete. Inspect the saved report.")


if __name__ == "__main__":
    main()
