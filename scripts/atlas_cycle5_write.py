"""Profile B write classes on the existing six-package laboratory database."""
from __future__ import annotations

import argparse
import cProfile
from contextlib import closing
import json
from pathlib import Path
import pstats
import sqlite3
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.storage_player_state_flows import transfers
from scripts.storage_player_states_prototype import run


def benchmark(source, lab):
    lab.mkdir(exist_ok=False)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as conn:
        seasons = dict(conn.execute("SELECT id,season_index FROM snapshots"))
    series = {}
    for index, variants in enumerate(("ABX", "XBA", "AXB")):
        for variant in variants:
            report = run(source, lab / f"{index}-{variant}", "A" if variant == "A" else "B",
                         incremental=variant != "A", identity_batches=variant == "X", io_counters=transfers)
            series.setdefault(variant, []).append(report)
            print(index, variant, report["writeSeconds"], flush=True)

    for variant in "ABX":
        profiles = {}

        def profile(cut):
            return profiles.setdefault(cut, cProfile.Profile())

        run(source, lab / f"profile-{variant}", "A" if variant == "A" else "B", incremental=variant != "A",
            identity_batches=variant == "X", write_profile=profile)
        for cut, stats in profiles.items():
            with (lab / f"profile-{variant}-{cut}.txt").open("w", encoding="utf-8") as stream:
                pstats.Stats(stats, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(65)

    rows = []
    for a, b, experimental in zip(*(series[v][0]["cutWrites"] for v in "ABX"), strict=True):
        cut = a["snapshot"]
        times = {v: statistics.median(next(row["transaction_s"] for row in report["cutWrites"] if row["snapshot"] == cut)
                                      for report in series[v]) for v in series}
        rows.append({"cut": cut, "season": seasons[cut], "rows": a["rows"], "new_versions": b["newVersions"],
                     "elapsed_medians_s": times, "B_over_A": times["B"] / times["A"],
                     "batched_over_A": times["X"] / times["A"],
                     "batched_lookups": experimental["versionLookups"]})
    (lab / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--lab", type=Path, required=True)
    args = parser.parse_args()
    benchmark(args.source.resolve(strict=True), args.lab.resolve())
