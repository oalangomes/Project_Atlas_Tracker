"""Qualify the Player Analyst on the isolated ARGILA checkpoint at cut 179."""
import argparse
from contextlib import closing
from hashlib import file_digest
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from unittest.mock import patch
import urllib.request

from atlas import commission, player_analyst
from atlas.db import open_logical_read
from atlas.intelligence_memory import PlayerMemory
from atlas.intelligence_process import isolated_env
from scripts.atlas_sports_mcp import SportsTools
from tests.test_player_analyst import request


CASES = (
    ("robertson-origem", 259677, 174, "development", True),
    ("robertson", 259677, 179, "development", False),
    ("robertson-repeticao", 259677, 179, "development", False),
    ("hazard", 242289, 179, "performance", False),
    ("brandao", 460020, 179, "development", False),
    ("abdelkarim", 86106, 179, "balanced", False),
    ("szappanos", 268099, 179, "performance", False),
    ("ashby-hammond", 242382, 179, "performance", False),
)


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def native(database, scope, player):
    report_args = (scope["career_id"], scope["snapshot_id"], "player")
    original_open = urllib.request.urlopen
    telemetry = {}

    def track(request_, *args, **kwargs):
        if isinstance(request_, urllib.request.Request) and request_.full_url == "http://127.0.0.1:11434/api/chat":
            with original_open(request_, *args, **kwargs) as upstream:
                data = upstream.read()
            decoded = json.loads(data)
            telemetry.update({key: decoded.get(key) for key in ("eval_count", "prompt_eval_count", "total_duration")})
            return io.BytesIO(data)
        return original_open(request_, *args, **kwargs)

    started = monotonic()
    with closing(open_logical_read(database, immutable=True)) as conn:
        conn.row_factory = sqlite3.Row
        prepared = commission._prepare_commission_report(
            conn, *report_args, None, player, None, "pt-BR", None, local_model=player_analyst.MODEL)
        with patch.object(urllib.request, "urlopen", side_effect=track):
            report = commission.get_commission_report(conn, *report_args, player_ea_id=player,
                                                      force_refresh=True, _prepared=prepared, _persist=False)
    return {"duration_ms": round((monotonic() - started) * 1000), "ollama_counters": telemetry, "report": report}


def run(database, opencode, ai_memory, output, *, memory_only=False, resume=False, selected=()):
    initial = digest(database)
    report = {"source": {"sha256_before": initial, "snapshot": 179, "basis": "ARGILA backup checkpoint"},
              "cases": [], "native": {}}
    if resume:
        report = json.loads(output.read_text(encoding="utf-8"))
        if report["source"]["sha256_before"] != initial:
            raise SystemExit("Qualification source changed before resume")

    def save():
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    with TemporaryDirectory(prefix="m2-memory-", dir=output.parent) as tmp:
        if memory_only:
            origin = {"workspace": "argila-lab", "career_id": 1, "season_index": 2, "snapshot_id": 174}
            catalog = SportsTools(database, "argila-lab", 1, 174, immutable=True, player=259677, assessment=True)
            dossier = catalog.call("player_dossier", {**origin, "player_id": 259677}, Event())
            baseline = {"operation": "follow_up", "metric": "overall", "evidence_ids": ["profile"]}
            with TemporaryDirectory() as io_dir:
                directory = Path(io_dir)
                memory = PlayerMemory(ai_memory, Path(tmp), directory, isolated_env(directory), origin, 259677)
                if not memory.record(baseline, dossier["items"]):
                    raise SystemExit("Could not record the verified memory control")
            report["memory_control_seed"] = {"origin": origin, "entity": 259677, "proposal": baseline,
                                             "evidence": dossier["items"][0]}
        cases = (CASES[1], CASES[3], CASES[-2]) if memory_only else CASES
        completed = {case["label"] for case in report["cases"]}
        for label, player, snapshot, focus, remember in cases:
            if label in completed or (selected and label not in selected):
                continue
            scope = {"workspace": "argila-lab", "career_id": 1, "season_index": 2, "snapshot_id": snapshot}
            payload = request(scope, entity_id=player, output_format="markdown",
                              parameters={"depth": "assessment", "focus": focus, "remember": remember})
            attempts = []
            for _ in range(2):
                response = player_analyst.analyze_player(database, payload, workspace=scope["workspace"],
                                                         executable=opencode, memory_executable=ai_memory,
                                                         memory_store=Path(tmp))
                attempts.append(response)
                missing_review = (memory_only and label == "robertson" and response["status"] == "ok"
                                  and not response["memory"].get("review"))
                if not missing_review and response.get("error", {}).get("code") not in {
                    "mcp_not_called", "mcp_error", "invalid_json", "schema_incompatible", "timeout",
                }:
                    break
            report["cases"].append({"label": label, "request": payload, "attempts": attempts})
            save()
            print(label, response["status"], response.get("error"), len(response["evidence"]), flush=True)
        scope = {"career_id": 1, "snapshot_id": 179}
        if not memory_only:
            for label, player in (("robertson", 259677), ("hazard", 242289)):
                if label in report["native"]:
                    continue
                report["native"][label] = native(database, scope, player)
                save()
    report["source"]["sha256_after"] = digest(database)
    report["source"]["unchanged"] = report["source"]["sha256_after"] == initial
    reports = [case["attempts"][-1] for case in report["cases"]]
    usable = [item for item in reports if item["status"] == "ok"]
    report["checks"] = {
        "different_players_with_assessment": len({item["entity_id"] for item in usable}),
        "memory_reviewed": any(item["memory"].get("review") for item in usable),
        "native_inference_runs": sum(bool(item["ollama_counters"].get("eval_count"))
                                     for item in report["native"].values()),
    }
    for item in reports:
        player_analyst.validator("response").validate(item)
        ids = {row["item_id"] for row in item["evidence"]}
        for insight in (item["result"] or {}).get("insights", []):
            if not set(insight["evidence_ids"]) <= ids:
                raise SystemExit("A published finding references an item outside its dossier")
    save()
    if not report["source"]["unchanged"]:
        raise SystemExit("Qualification source changed")
    if memory_only and not report["checks"]["memory_reviewed"]:
        raise SystemExit("Longitudinal review was not observed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--ai-memory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--memory-only", action="store_true", help="Seed the verified memory control and rerun selected cases.")
    parser.add_argument("--resume", action="store_true", help="Resume a report that stopped before the comparison.")
    parser.add_argument("--case", action="append", default=[], choices=[case[0] for case in CASES])
    args = parser.parse_args()
    run(args.database.resolve(strict=True), args.opencode.resolve(strict=True),
        args.ai_memory.resolve(strict=True), args.output.resolve(), memory_only=args.memory_only,
        resume=args.resume, selected=args.case)
