"""Audit saved xG candidates; no imports, feature flags or production formulas change."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from atlas.save_xg_reconciliation import reconcile_saved_xg, reconciliation_matrix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--career-id", type=int, required=True)
    parser.add_argument("--snapshot-id", type=int, required=True)
    parser.add_argument("--save", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protected = [args.database.resolve(), *(p.resolve() for p in args.save)]
    protected += [Path(str(args.database.resolve()) + suffix) for suffix in ("-wal", "-shm")]
    target = args.output.resolve()
    if any(target == path or (target.exists() and path.exists() and target.samefile(path)) for path in protected):
        parser.error("Output must not overwrite a save, database or WAL/SHM file")
    observations = []
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        for path in args.save:
            before = path.stat()
            if not 0 < before.st_size <= 64 * 1024 * 1024:
                parser.error("Save size outside supported bounds")
            with path.open("rb") as file:
                data = file.read(64 * 1024 * 1024 + 1)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                parser.error("Save changed during read")
            observations.append({**reconcile_saved_xg(conn, args.career_id, args.snapshot_id, data), "fileName": path.name})
    report = {"observations": observations, "matrix": reconciliation_matrix(observations)}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report["matrix"]))


if __name__ == "__main__":
    main()
