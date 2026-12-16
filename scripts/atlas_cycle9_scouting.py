"""Profile Atlas Scouting against the retained Cycle 6 pair during a native import."""

from contextlib import closing, contextmanager
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import subprocess
import sys
from threading import Event, Thread
import time

from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.player_dynamics import PlayerDynamicsService
from scripts.atlas_cycle6_hybrid import HybridDatabase, HybridImporter
from scripts.atlas_cycle6_scouting import MeasuredDatabase
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_state_flows import transfers


CASES = {
    "season_1": (2, {}),
    "season_2": (4, {}),
    "ascending": (4, {"sort": "delta_asc", "limit": 200}),
    "text": (4, {"query": "Plymouth", "limit": 100}),
    "combined": (4, {"query": "Plymouth", "position": "midfield", "source": "simulated",
                     "sort": "dynamic_desc", "limit": 50}),
}


class RollbackTrial(Exception):
    """Leave the benchmark pair at the same logical revision for the next trial."""


def read_case(database, case, *, explain=False):
    cut, options = case

    @contextmanager
    def readonly():
        with database.read_only(), closing(database.connect()) as conn:
            yield conn

    metrics = MeasuredDatabase(readonly, explain=explain)
    service = object.__new__(PlayerDynamicsService)
    service.database = metrics
    service.ensure_snapshot = lambda _: None  # The reader only uses stored cuts.
    wall, cpu = time.perf_counter_ns(), time.thread_time_ns()
    raw = service.scouting_board(cut, **options)
    fetched = time.perf_counter_ns()
    payload = json.dumps(raw, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    end = time.perf_counter_ns()
    return {
        "start_ns": wall, "end_ns": end, "elapsed_ms": (end - wall) / 1e6,
        "cpu_ms": (time.thread_time_ns() - cpu) / 1e6,
        "serialization_ms": (end - fetched) / 1e6,
        "items": len(raw["items"]), "sha256": hashlib.sha256(payload).hexdigest(),
        "unpack": metrics.unpack, "sql": list(metrics.statements.values()),
        "statements": list(metrics.statements) if explain else None,
    }


def concurrent(database, case, stage, operation):
    started = Event()
    result = {}
    transaction = database.transaction

    @contextmanager
    def measured_transaction():
        attempt = time.perf_counter_ns()
        try:
            with transaction() as conn:
                entered = time.perf_counter_ns()
                result.update(lock_admission_ms=(entered - attempt) / 1e6, entered_ns=entered)
                if stage == "dynamic":
                    result["phase_start_ns"] = entered
                    started.set()
                try:
                    yield conn
                finally:
                    if stage == "dynamic":
                        result["phase_end_ns"] = time.perf_counter_ns()
                raise RollbackTrial
        finally:
            result["transaction_end_ns"] = time.perf_counter_ns()

    def run():
        cpu = time.thread_time_ns()
        try:
            operation(started, result)
            result["unexpected"] = "returned without reaching transaction rollback"
        except RollbackTrial:
            result["rolled_back"] = True
        except Exception as exc:
            result["error"] = repr(exc)
        finally:
            result["cpu_ms"] = (time.thread_time_ns() - cpu) / 1e6
            started.set()

    database.transaction = measured_transaction
    worker = Thread(target=run)
    io_start = transfers()
    worker.start()
    try:
        if not started.wait(60) or "phase_start_ns" not in result:
            raise RuntimeError(f"Writer did not reach {stage}: {result}")
        sample = read_case(database, case) if case is not None else None
    finally:
        worker.join()
        database.transaction = transaction
    if not result.get("rolled_back"):
        raise RuntimeError(result)
    if sample is not None:
        measure_overlap(sample, result)
    wal = database.path.with_name(database.path.name + "-wal")
    result["wal_bytes_after_trial"] = wal.stat().st_size if wal.exists() else 0
    io_end = transfers()
    if io_start is not None and io_end is not None:
        result["process_io_transfer_bytes"] = [after - before for before, after in zip(io_start, io_end)]
    return {"reader": sample, "writer": result}


def measure_overlap(sample, result):
    for phase in ("phase", "transaction"):
        start = result["phase_start_ns"] if phase == "phase" else result["entered_ns"]
        end = result[phase + "_end_ns"]
        result[phase + "_overlap_ms"] = max(0, min(sample["end_ns"], end) - max(sample["start_ns"], start)) / 1e6


def static_trial(database, importer_type, package, case, *, announce=lambda: None):
    importer = importer_type(database, None)
    persist = importer._persist_player_states
    resequence = importer._resequence

    def operation(started, result):
        def observed(*args):
            began = time.perf_counter_ns()
            result["phase_start_ns"] = began
            started.set()
            announce()
            try:
                return persist(*args)
            finally:
                end = time.perf_counter_ns()
                result.update(phase_end_ns=end, static_ms=(end - began) / 1e6)

        def observed_resequence(*args):
            began = time.perf_counter_ns()
            try:
                return resequence(*args)
            finally:
                result["resequence_ms"] = (time.perf_counter_ns() - began) / 1e6

        importer._persist_player_states = observed
        importer._resequence = observed_resequence
        importer.import_validated(package, root=None, move_after=False)

    return concurrent(database, case, "static", operation)


def process_static_trial(lab, package, database, label, case, *, explain=False):
    marker = lab / "static-worker-phase.txt"
    token = f"{label}-{time.perf_counter_ns()}"
    with subprocess.Popen(
        [sys.executable, "-B", "-m", __spec__.name, str(lab), str(package),
         "--worker", label, token], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    ) as child:
        until = time.monotonic() + 30
        try:
            while not marker.exists() or marker.read_text(encoding="ascii") != token:
                if child.poll() is not None or time.monotonic() > until:
                    raise RuntimeError("Independent writer did not announce its phase.")
                time.sleep(0.005)
            before = transfers()
            reader = read_case(database, case, explain=explain)
            after = transfers()
            if before is not None and after is not None:
                reader["process_io_transfer_bytes"] = [end - start for start, end in zip(before, after)]
            stdout, stderr = child.communicate(timeout=60)
            if child.returncode:
                raise RuntimeError(stderr[-2500:])
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()
    trial = json.loads(stdout)
    trial["reader"] = reader
    measure_overlap(reader, trial["writer"])
    return trial


def separate_trials(lab, package, pairs):
    """Control whether both participants share one Python interpreter."""
    paths = {"A": lab / "A.sqlite3", "H": lab / "H.sqlite3"}
    variants = {"A": Database, "H": HybridDatabase}
    database = {label: variants[label](path) for label, path in paths.items()}
    validator = SnapshotValidator(SnapshotContract(CONTRACT))
    validated = validator.validate(package)
    case = CASES["text"]
    results = {label: {"thread": [], "process": []} for label in paths}
    for turn in range(pairs):
        for label in (("A", "H") if turn % 2 == 0 else ("H", "A")):
            for kind in (("thread", "process") if turn % 2 == 0 else ("process", "thread")):
                if kind == "thread":
                    importer = SnapshotImporter if label == "A" else HybridImporter
                    trial = static_trial(database[label], importer, validated, case)
                else:
                    trial = process_static_trial(lab, package, database[label], label, case)
                if trial["writer"]["phase_overlap_ms"] <= 0:
                    raise RuntimeError("Missing overlap in the interpreter control.")
                results[label][kind].append(trial)
    hashes = {trial["reader"]["sha256"] for side in results.values() for rows in side.values() for trial in rows}
    if len(hashes) != 1:
        raise RuntimeError("Reader and independent writer did not preserve Scouting content.")
    evidence = {"cut": 4, "options": case[1], "pairs": pairs, "parity": hashes.pop(), "results": results}
    (lab / "scouting-process.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    for label, side in results.items():
        print(label, {kind: summarize([r["reader"] for r in rows]) for kind, rows in side.items()}, flush=True)


def dynamic_trials(lab, pairs):
    """Regenerate a fixed group of players and roll the result back every time."""
    databases = {"A": Database(lab / "A.sqlite3"), "H": HybridDatabase(lab / "H.sqlite3")}
    with closing(databases["A"].connect()) as conn:
        players = [r[0] for r in conn.execute("""SELECT player_ea_id FROM player_dynamic_states
            WHERE snapshot_id=4 ORDER BY player_ea_id LIMIT 1024""")]
    if len(players) != 1024:
        raise RuntimeError("Expected both four-cut Scouting controls to be retained.")
    evidence = {"sqlite": sqlite3.sqlite_version, "derived_cut": 4, "ids": players, "pairs": pairs, "cases": {}}
    for index, name in enumerate(("season_2", "text", "combined")):
        case = CASES[name]
        results = {label: {"idle": [], "dynamic": []} for label in databases}
        for turn in range(pairs):
            for label in (("A", "H") if (turn + index) % 2 == 0 else ("H", "A")):
                db = databases[label]
                results[label]["idle"].append(read_case(db, case))
                service = PlayerDynamicsService(db)
                results[label]["dynamic"].append(concurrent(
                    db, case, "dynamic", lambda *_: service.ensure_snapshot(4, recalculate_ids=players),
                ))
        hashes = {r["sha256"] for side in results.values() for r in side["idle"]}
        hashes.update(r["reader"]["sha256"] for side in results.values() for r in side["dynamic"])
        if len(hashes) != 1:
            raise RuntimeError(f"Scouting content changed during dynamic generation in {name}.")
        for side in results.values():
            side["idle_summary"] = summarize(side["idle"])
            overlap = [trial["reader"] for trial in side["dynamic"] if trial["writer"]["phase_overlap_ms"] > 0]
            if len(overlap) != pairs:
                raise RuntimeError(f"Missing dynamic overlap for {name}.")
            side["dynamic_summary"] = summarize(overlap)
        evidence["cases"][name] = {"cut": case[0], "parity": hashes.pop(), **results}
        (lab / "scouting-dynamic.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(name, [round(results[label]["dynamic_summary"]["p50_ms"], 1) for label in ("A", "H")], flush=True)


def summarize(samples):
    values = [sample["elapsed_ms"] for sample in samples]
    return {"n": len(values), "min_ms": min(values), "p50_ms": statistics.median(values),
            "max_ms": max(values), "cpu_p50_ms": statistics.median(s["cpu_ms"] for s in samples)}


def residual_static_trials(lab, package, pairs, databases, evidence):
    result_path = lab / "scouting-residual.json"
    for index, name in enumerate(("season_1", "season_2", "ascending", "combined")):
        case = CASES[name]
        cases = {"cut": case[0], "filters": case[1], "plans": {}, "A": [], "H": []}
        hashes = set()
        for label, (database, _) in databases.items():
            cases["plans"][label] = read_case(database, case, explain=True)
            hashes.add(cases["plans"][label]["sha256"])
        for turn in range(pairs):
            for label in (("A", "H") if (index + turn) % 2 == 0 else ("H", "A")):
                trial = process_static_trial(lab, package, databases[label][0], label, case)
                if trial["writer"]["phase_overlap_ms"] <= 0:
                    raise RuntimeError(f"Missing static overlap for {name} in {label}.")
                cases[label].append(trial)
                hashes.add(trial["reader"]["sha256"])
        if len(hashes) != 1:
            raise RuntimeError(f"Scouting content changed in {name}.")
        cases["parity"] = hashes.pop()
        cases["summary"] = {label: summarize([trial["reader"] for trial in cases[label]]) for label in databases}
        cases["ratio"] = cases["summary"]["H"]["p50_ms"] / cases["summary"]["A"]["p50_ms"]
        evidence["cases"][name] = cases
        result_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(name, cases["summary"], f"{cases['ratio']:.4f}x", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    parser.add_argument("package", type=Path, nargs="?")
    parser.add_argument("--pairs", type=int, choices=range(3, 11), default=5)
    parser.add_argument("--dynamic", action="store_true", help="reuse the completed static experiment’s database pair")
    parser.add_argument("--separate", action="store_true", help="compare same-process and independent writers")
    parser.add_argument("--residual-static", action="store_true", help="measure remaining cases with an independent writer")
    parser.add_argument("--worker", nargs=2, metavar=("VARIANT", "TOKEN"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "artifacts"
    area = root / "atlas-cycle9-2026-12-10"
    lab = args.lab.resolve()
    markers = (lab / "scouting.json", lab / "scouting-residual.json")
    if lab.parent != area or ((args.dynamic or args.separate) and not markers[0].is_file()) or (
            args.worker and not any(path.is_file() for path in markers)):
        parser.error("Use the designated Cycle 9 artifacts directory.")
    os.environ.update(LOCALAPPDATA=str(lab / "local"), USERPROFILE=str(lab / "user"),
                      SQLITE_TMPDIR=str(lab))
    if args.dynamic:
        dynamic_trials(lab, args.pairs)
        return
    if args.worker:
        label, token = args.worker
        package = SnapshotValidator(SnapshotContract(CONTRACT)).validate(args.package.resolve(strict=True))
        kind, importer = {"A": (Database, SnapshotImporter), "H": (HybridDatabase, HybridImporter)}[label]
        trial = static_trial(kind(lab / (label + ".sqlite3")), importer, package, None,
                             announce=lambda: (lab / "static-worker-phase.txt").write_text(token, encoding="ascii"))
        print(json.dumps(trial))
        return
    if args.separate:
        separate_trials(lab, args.package.resolve(strict=True), args.pairs)
        return
    if args.package is None or lab.exists():
        parser.error("Supply a native package and a new laboratory directory.")
    sources = root / "atlas-cycle6-2026-12-09" / "direct-native"
    source_a = sources / "reference.sqlite3"
    source_h, = sources.glob("generation-*/direct.sqlite3")
    budget = 4 * (source_a.stat().st_size + source_h.stat().st_size) + 256 * 1024**2
    if budget > 5 * 1024**3 or shutil.disk_usage(area).free < budget:
        raise RuntimeError(f"Scouting disk preflight refused {budget} bytes.")
    lab.mkdir()
    package = SnapshotValidator(SnapshotContract(CONTRACT)).validate(args.package.resolve(strict=True))
    databases = {}
    for label, source, database_type, importer_type in (
        ("A", source_a, Database, SnapshotImporter), ("H", source_h, HybridDatabase, HybridImporter)
    ):
        target = lab / (label + ".sqlite3")
        copy_database(source, target)
        databases[label] = (database_type(target), importer_type)
    evidence = {
        "sqlite": sqlite3.sqlite_version, "pairs": args.pairs, "budget_bytes": budget,
        "inputs": {"A": str(source_a.relative_to(root)), "H": str(source_h.relative_to(root)),
                   "snapshot": package.snapshot_id, "content_hash": package.content_hash},
        "plans": {}, "cases": {},
    }
    if args.residual_static:
        (lab / "scouting-residual.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        residual_static_trials(lab, args.package.resolve(strict=True), args.pairs, databases, evidence)
        return
    for name, case in CASES.items():
        evidence["plans"][name] = {label: read_case(db, case, explain=True)
                                   for label, (db, _) in databases.items()}
    for ci, (name, case) in enumerate(CASES.items()):
        results = {label: {"idle": [], "static": []} for label in databases}
        for turn in range(args.pairs):
            for label in (("A", "H") if (turn + ci) % 2 == 0 else ("H", "A")):
                db, importer = databases[label]
                results[label]["idle"].append(read_case(db, case))
                results[label]["static"].append(static_trial(db, importer, package, case))
        hashes = {r["sha256"] for side in results.values() for r in side["idle"]}
        hashes.update(r["reader"]["sha256"] for side in results.values() for r in side["static"])
        if len(hashes) != 1:
            raise RuntimeError(f"Scouting content changed in {name}.")
        for side in results.values():
            side["idle_summary"] = summarize(side["idle"])
            overlap = [trial["reader"] for trial in side["static"] if trial["writer"]["phase_overlap_ms"] > 0]
            if len(overlap) != args.pairs:
                raise RuntimeError(f"Missing static overlap for {name}.")
            side["static_summary"] = summarize(overlap)
        evidence["cases"][name] = {"cut": case[0], "filters": case[1], "parity": hashes.pop(), **results}
        (lab / "scouting.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(name, [round(results[label]["static_summary"]["p50_ms"], 1) for label in ("A", "H")], flush=True)


if __name__ == "__main__":
    main()
