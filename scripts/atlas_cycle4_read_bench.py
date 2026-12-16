"""Compare HTTP reads and physical storage without touching the running Atlas."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.db import ClosingConnection
from scripts.storage_codec_flows import load_adapted_module
from scripts.storage_codec_prototype import benchmark, copy_selected, create_variant, verify_lossless
from scripts.storage_player_state_flows import ReadSidecar, run_trial
from scripts.storage_player_states_prototype import sample_signature


class TimedConnection(ClosingConnection):
    queries = defaultdict(lambda: [0, 0.0])

    def execute(self, sql, parameters=(), /):
        caller = sys._getframe(1)
        key = (Path(caller.f_code.co_filename).name, caller.f_lineno, " ".join(sql.split())[:180])
        start = time.perf_counter()
        try:
            return super().execute(sql, parameters)
        finally:
            result = self.queries[key]
            result[0] += 1
            result[1] += time.perf_counter() - start


def dynamic_sidecars(source, lab, snapshots, profile_cut):
    def build(path, packed):
        with closing(create_variant(path, packed)) as target:
            count, elapsed = copy_selected(conn, target, snapshots, None, packed)
            return {"rows": count, "write_s": elapsed, "bytes": path.stat().st_size,
                    "microqueries": benchmark(target, profile_cut, packed)}

    plain, packed = lab / "dynamic-text.sqlite3", lab / "dynamic-zlib.sqlite3"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        text, zlib = build(plain, False), build(packed, True)
    start = time.perf_counter()
    with closing(sqlite3.connect(plain)) as left, closing(sqlite3.connect(packed)) as right:
        matched = verify_lossless(left, right)
        if matched != text["rows"] or matched != zlib["rows"]:
            raise AssertionError("Dynamic rows missing")
    return packed, {"cuts": snapshots, "text": text, "zlib": zlib,
                    "verified_rows": matched, "verify_s": time.perf_counter() - start}


def roster_sidecar(source, path):
    uri = source.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(path, uri=True)) as conn, conn:
        conn.execute("ATTACH DATABASE ? AS original", (uri,))
        ddl = conn.execute("""SELECT sql FROM original.sqlite_schema WHERE tbl_name='roster_states'
                              AND type IN ('table','index') AND sql IS NOT NULL ORDER BY type DESC""").fetchall()
        for sql, in ddl:
            conn.execute(sql)
        conn.execute("INSERT INTO main.roster_states SELECT * FROM original.roster_states")
        conn.commit()
        before = path.stat().st_size
        conn.execute("CREATE INDEX idx_roster_profile ON roster_states(snapshot_id, player_ea_id, team_ea_id)")
    return {"table_bytes": before, "index_increment_bytes": path.stat().st_size - before}


def bench(args, lab):
    source = args.source.resolve(strict=True)
    signature = sample_signature(source)
    sidecars = args.sidecars.resolve(strict=True)
    os.environ["LOCALAPPDATA"] = os.environ["USERPROFILE"] = str(lab)
    packed, roster = None, None
    result = {"trials": []}
    if args.hybrid:
        packed, result["dynamic"] = dynamic_sidecars(source, lab, args.cuts, args.snapshot)
        sys.modules["atlas.player_dynamics"] = load_adapted_module("atlas.player_dynamics")
        result["static_bytes"] = {variant: (sidecars / f"full-4KiB-{variant}/players.sqlite3").stat().st_size
                                  for variant in "AB"}
        args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    elif args.profile_index:
        roster = lab / "roster.sqlite3"
        result["profile_index"] = roster_sidecar(source, roster)
    routes = {"profile_with_attribute_history", "comparison", "scouting", "commission_fact_preparation"}
    all_routes = routes | {"full_squad", "aggregate", "all_seasons", "sports_mcp_player_progress"}
    if not args.hybrid:
        routes = {"profile_with_attribute_history"}
    for label in args.order:
        variant = label.upper()
        db = ReadSidecar(source, sidecars / f"full-4KiB-{variant}/players.sqlite3", variant,
                         dynamic_sidecar=packed if variant == "B" else None,
                         roster_sidecar=roster if label.islower() else None)
        if not args.hybrid:
            db.connection_factory = TimedConnection
            TimedConnection.queries.clear()
        trial = run_trial(db, args.snapshot, args.first, args.second, args.samples, 120, all_routes - routes)
        if not args.hybrid:
            trial["sqlite_execute"] = sorted(
                [(name, line, sql, count, seconds) for (name, line, sql), (count, seconds)
                 in TimedConnection.queries.items()], key=lambda row: -row[-1])
        result["trials"].append({"variant": variant, "profile_index": label.islower(), **trial})
        args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if sample_signature(source) != signature:
        raise ValueError("Source changed")
    for route in routes:
        hashes = [trial["routes"][route].get("sha256") for trial in result["trials"]]
        if None in hashes or len(set(hashes)) != 1:
            raise AssertionError(f"Incomplete or differing response at {route}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source", "sidecars", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--hybrid", action="store_true")
    modes.add_argument("--profile-index", action="store_true")
    parser.add_argument("--order", default="ABBA", choices=["AB", "BA", "ABBA", "BAAB", "AaBb", "aAbB"])
    parser.add_argument("--cuts", type=int, nargs="+", default=[2, 10, 20, 30, 40, 50, 60, 70, 81, 90, 100, 110, 120, 126])
    parser.add_argument("--snapshot", type=int, default=126)
    parser.add_argument("--first", type=int, default=266886)
    parser.add_argument("--second", type=int, default=70419)
    parser.add_argument("--samples", type=int, default=2)
    args = parser.parse_args()
    if any(label.islower() for label in args.order) != args.profile_index:
        parser.error("Use AaBb or aAbB with --profile-index.")
    args.output = args.output.resolve()
    with tempfile.TemporaryDirectory(prefix="atlas-cycle4-read-", dir=args.output.parent) as tmp:
        bench(args, Path(tmp))


if __name__ == "__main__":
    main()
