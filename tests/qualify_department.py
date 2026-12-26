"""Run the production queue on a sealed ARGILA H checkpoint, never on the active workspace."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time

from atlas.intelligence import Department, encode, write
from atlas.intelligence_engine import local_models
from atlas.intelligence_memory import PlayerMemory
from atlas.intelligence_process import isolated_env
from scripts.atlas_sports_mcp import SportsTools
from tests.qualify_individual_dossier_opencode import CHECKPOINT_SHA
from tests.qualify_sports_mcp_evolution import SCOPE, PLAYER, FIXTURE, checksum

CASES = {
    "robertson": dict(agent="player", player_id=PLAYER),
    "hazard": dict(agent="player", player_id=242289),
    "italo": dict(agent="player", player_id=70419),
    "tolaj": dict(agent="player", player_id=266886, comparison_id=271325),
    "forest": dict(agent="match", fixture_id=FIXTURE),
    "squad": dict(agent="squad"),
    "tactical": dict(agent="tactical"),
    "cantwell": dict(agent="scout", player_id=225748, comparison_id=PLAYER),
    "director": dict(agent="director", include_experimental=True),
    "commission": dict(agent="commission", include_experimental=True),
}


def seed(database, binary, store):
    # Repeat the grounded M2 control. This is a monitoring question, not an approved opinion.
    origin = SCOPE | {"snapshot_id": 174}
    catalog = SportsTools(database, origin["workspace"], origin["career_id"], 174,
                          immutable=True, player=PLAYER, assessment=True)
    dossier = catalog.call("player_dossier", {**origin, "player_id": PLAYER}, Event())
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        memory = PlayerMemory(binary, store, directory, isolated_env(directory), origin, PLAYER)
        if not memory.record({"operation": "follow_up", "metric": "overall", "evidence_ids": ["profile"]},
                             dossier["items"]):
            raise RuntimeError("memory_seed_failed")


def run(args):
    before = checksum(args.database)
    if before != CHECKPOINT_SHA:
        raise ValueError("unexpected_checkpoint")
    models = args.model or ["gpt-oss:20b"]
    if set(models) - local_models(args.port).keys():
        raise ValueError("local_model_unavailable")
    store = args.output / "memory"
    store.mkdir(parents=True)
    seed(args.database, args.memory_binary, store)
    department = Department(args.database, SCOPE["workspace"], args.output / "editions", checkpoint=True,
                            memory=(args.memory_binary, store), port=args.port, executable=args.opencode,
                            timeout=args.timeout, models=models)
    report = {"before": before, "runs": [], "timeout_seconds": args.timeout}
    try:
        for model in models:
            for label in args.case or CASES:
                if (args.output / "stop-after-current").exists():
                    return
                job = department.submit(dict(CASES[label], career_id=SCOPE["career_id"],
                                             snapshot_id=SCOPE["snapshot_id"], model=model))
                print(model, label, job["id"], flush=True)
                while True:
                    detail = department.detail(job["id"], SCOPE["career_id"])
                    if detail["status"] not in ("queued", "running"):
                        break
                    time.sleep(0.5)
                print(detail["status"], detail.get("error", ""), detail.get("memory_status", ""), flush=True)
                run = {k: detail[k] for k in job}
                run.update(case=label, error=detail.get("error"), memory=detail.get("memory_status"))
                folder = args.output / "editions" / job["id"]
                result = detail.get("result", {})
                if not result and (folder / "audit.json").is_file():
                    result = json.loads((folder / "audit.json").read_bytes())["telemetry"]
                run.update({k: v for k, v in result.items() if k != "sections"})
                for older in report["runs"]:
                    if older["case"] == label:
                        run["same_input"] = all(run.get(k) and run[k] == older.get(k)
                                                for k in ("prompt_sha256", "system_sha256"))
                        break
                report["runs"].append(run)
                write(args.output / "qualification.json", encode(report))
    finally:
        department.close()
        report["after"] = checksum(args.database)
        write(args.output / "qualification.json", encode(report))
        if report["after"] != before:
            raise RuntimeError("checkpoint_changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--memory-binary", type=Path, required=True)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", action="append")
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--timeout", type=int, default=300)
    run(parser.parse_args())
