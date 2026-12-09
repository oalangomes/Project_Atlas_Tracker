"""Pair the Cycle 5 Scouting implementation with the current one on the same cuts."""
import argparse
import ast
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import statistics
import subprocess
import sys
import time
from types import MethodType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas import player_dynamics
from atlas.json_storage_codec import unpack_json_text
from scripts.storage_player_state_flows import ReadSidecar


def baseline():
    source = subprocess.check_output([
        "git", "-c", f"safe.directory={ROOT.as_posix()}", "show", "d86e8a8:atlas/player_dynamics.py",
    ], cwd=ROOT, text=True, encoding="utf-8")
    cls = next(node for node in ast.parse(source).body
               if isinstance(node, ast.ClassDef) and node.name == "PlayerDynamicsService")
    call = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "scouting_board")
    namespace = vars(player_dynamics).copy()
    exec(compile(ast.Module(body=[call], type_ignores=[]), "d86e8a8:atlas/player_dynamics.py", "exec"), namespace)
    return namespace["scouting_board"]


class MeasuredCursor:
    def __init__(self, cursor, metric):
        self.cursor, self.metric = cursor, metric

    def _fetch(self, method, *args):
        start = time.perf_counter()
        rows = method(*args)
        self.metric["fetch_ms"] += (time.perf_counter() - start) * 1000
        return rows

    def fetchone(self):
        row = self._fetch(self.cursor.fetchone)
        self.metric["rows_fetched"] += row is not None
        return row

    def fetchall(self):
        rows = self._fetch(self.cursor.fetchall)
        self.metric["rows_fetched"] += len(rows)
        return rows

    def fetchmany(self, count):
        rows = self._fetch(self.cursor.fetchmany, count)
        self.metric["rows_fetched"] += len(rows)
        return rows

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        self.cursor.close()


class MeasuredDatabase:
    def __init__(self, connector, explain=False):
        self.connector, self.explain = connector, explain
        self.unpack = {"calls": 0, "bytes": 0, "ms": 0}
        self.statements = defaultdict(lambda: dict(calls=0, execute_ms=0, fetch_ms=0, rows_fetched=0))

    def decode(self, value):
        start = time.perf_counter()
        output = unpack_json_text(value)
        self.unpack["calls"] += 1
        self.unpack["bytes"] += len(value)
        self.unpack["ms"] += (time.perf_counter() - start) * 1000
        return output

    @contextmanager
    def connect(self):
        with self.connector() as conn:
            conn.create_function("bench_unpack", 1, self.decode, deterministic=True)
            conn.create_function("atlas_unpack", 1, self.decode, deterministic=True)
            yield MeasuredConnection(self, conn)


class MeasuredConnection:
    def __init__(self, db, conn):
        self.db, self.conn = db, conn

    def execute(self, sql, params=()):
        metric = self.db.statements[sql]
        if self.db.explain and "plan" not in metric and sql.startswith("SELECT"):
            metric["plan"] = [row[3] for row in self.conn.execute("EXPLAIN QUERY PLAN " + sql, params)]
        start = time.perf_counter()
        cursor = self.conn.execute(sql, params)
        metric["execute_ms"] += (time.perf_counter() - start) * 1000
        metric["calls"] += 1
        return MeasuredCursor(cursor, metric)


def run(source, static, packed, cut, output):
    sidecar = ReadSidecar(source, static, "B", dynamic_sidecar=packed, decode_dynamic=True)

    def plain():
        from atlas.db import ClosingConnection
        conn = sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True, factory=ClosingConnection)
        conn.row_factory = sqlite3.Row
        return conn

    cases = {"default": {}, "reverse": {"sort": "delta_asc", "limit": 200},
             "position": {"position": "midfield", "sort": "dynamic_desc", "limit": 100},
             "name": {"query": "Plymouth", "limit": 100}, "source": {"source": "observed", "limit": 100}}
    old = baseline()
    report = {}
    for name, options in cases.items():
        results = {}
        for index in range(4):
            implementations = [(variant, connector, version, method)
                               for variant, connector in (("A", plain), ("H", sidecar.connect))
                               for version, method in (("old", old), ("new", player_dynamics.PlayerDynamicsService.scouting_board))]
            for variant, connector, version, method in implementations[::(-1 if index % 2 else 1)]:
                db = MeasuredDatabase(connector, explain=index == 0)
                service = object.__new__(player_dynamics.PlayerDynamicsService)
                service.database = db
                # The cut already has both world and dynamic receipts.
                service.ensure_snapshot = lambda _: None
                start = time.perf_counter()
                payload = MethodType(method, service)(cut, **options)
                materialized = time.perf_counter()
                content = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
                result = {"wall_ms": (materialized - start) * 1000,
                          "serialize_ms": (time.perf_counter() - materialized) * 1000,
                          "sql": db.statements, "decode": db.unpack, "items": len(payload["items"]),
                          "counts": payload["counts"], "sha256": hashlib.sha256(content).hexdigest()}
                results.setdefault(f"{variant}-{version}", []).append(result)
        hashes = {r["sha256"] for trials in results.values() for r in trials}
        medians = {key: statistics.median(r["wall_ms"] + r["serialize_ms"] for r in trials[1:])
                   for key, trials in results.items()}
        report[name] = {"parity": len(hashes) == 1, "median_ms": medians, "trials": results}
        output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(name, report[name]["parity"], medians, flush=True)
    assert all(result["parity"] for result in report.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "static", "packed", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--cut", type=int, required=True)
    args = parser.parse_args()
    run(args.source.resolve(strict=True), args.static.resolve(strict=True), args.packed.resolve(strict=True),
        args.cut, args.output)
