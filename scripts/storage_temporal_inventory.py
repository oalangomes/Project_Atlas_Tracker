"""Measure exact byte-level payload and state repetition across selected Atlas cuts."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import marshal
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.storage_codec_prototype import copy_selected, create_variant, verify_lossless


TABLES = {
    "player_dynamic_states": ("stats_json", "breakdown_json"),
    "atlas_simulated_player_stats": ("details_json",),
    "roster_states": ("raw_json",),
    "season_stat_states": ("raw_json",),
}
# Observation metadata is excluded only for repetition analysis. The physical
# dynamic-state prototype still stores and verifies every original column.
OBSERVATION_METADATA = {"id", "snapshot_id", "created_at", "updated_at"}


def digest(value):
    return hashlib.sha256(marshal.dumps(value, 2)).digest()


def size_bytes(value):
    return len(value.encode("utf-8")) if isinstance(value, str) else len(value or b"")


def observe(conn, table, payload_columns, cuts):
    begin = time.monotonic()
    columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})") if row[1] not in OBSERVATION_METADATA]
    indexes = [columns.index(column) for column in payload_columns]
    states, payloads, lengths = set(), set(), []
    by_cut = {}
    for cut in cuts:
        count = 0
        for row in conn.execute(f"SELECT {','.join(columns)} FROM {table} WHERE snapshot_id=?", (cut,)):
            values = tuple(row[index] for index in indexes)
            states.add(digest(row))
            payloads.add(digest(values))
            lengths.append(sum(size_bytes(value) for value in values))
            count += 1
        by_cut[cut] = count
    p95 = statistics.quantiles(lengths, n=100, method="inclusive")[94] if len(lengths) >= 2 else None
    return {"observations_total": conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0],
            "observations_sample": len(lengths), "rows_by_cut": by_cut, "payload_bytes_sample": sum(lengths),
            "payload_size_bytes": {"min": min(lengths, default=None), "median": statistics.median(lengths) if lengths else None,
                                   "p95": p95, "max": max(lengths, default=None)},
            "unique_states_sample": len(states), "unique_payloads_sample": len(payloads),
            "elapsed_s": round(time.monotonic() - begin, 3)}


def run(path, cuts, physical_cuts, work_dir):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        result = {"source_bytes": path.stat().st_size, "sample_cuts": cuts, "tables": {}}
        for table, payloads in TABLES.items():
            result["tables"][table] = observe(conn, table, payloads, cuts)
            print(table, flush=True)
        with tempfile.TemporaryDirectory(prefix="atlas-dynamic-", dir=work_dir) as temp:
            plain, packed = (Path(temp) / name for name in ("text.sqlite3", "zlib.sqlite3"))
            with closing(create_variant(plain, False)) as original, closing(create_variant(packed, True)) as compressed:
                _, write_text = copy_selected(conn, original, physical_cuts, None, False)
                _, write_packed = copy_selected(conn, compressed, physical_cuts, None, True)
                start = time.monotonic()
                matched = verify_lossless(original, compressed)
                verify_seconds = time.monotonic() - start
            result["physical_dynamic"] = {"cuts": physical_cuts, "matched_rows": matched, "text_bytes": plain.stat().st_size,
                "zlib_bytes": packed.stat().st_size, "text_write_s": write_text, "zlib_write_s": write_packed,
                "reconstruction_s": verify_seconds}
    return result


def full_logical_volumes(path):
    results = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        for table, columns in TABLES.items():
            start = time.monotonic()
            payload_length = " + ".join(f"COALESCE(length(CAST({name} AS BLOB)),0)" for name in columns)
            total, bytes_, min_, max_ = conn.execute(
                f"SELECT count(*), COALESCE(sum(n),0), min(n), max(n) FROM (SELECT {payload_length} AS n FROM {table})"
            ).fetchone()
            results[table] = {"observations": total, "payload_bytes": int(bytes_), "min_payload_bytes": min_,
                              "max_payload_bytes": max_, "elapsed_s": round(time.monotonic() - start, 3)}
            print(table, flush=True)
    return {"source_bytes": path.stat().st_size, "full_logical_volumes": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--logical-only", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(source) + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            parser.error("checkpoint the isolated source before running the inventory")
    if args.logical_only:
        result = full_logical_volumes(source)
    else:
        result = run(source, (2, 40, 64, 81, 112, 125, 126), (2, 64, 126), args.work_dir)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
