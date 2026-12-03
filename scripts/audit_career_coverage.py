"""Reconcile actual sporting coverage without importing or modifying career data."""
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

from atlas.coverage_audit import audit_career_coverage, audit_markdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--career-id", required=True, type=int)
    parser.add_argument("--snapshot-id", required=True, type=int)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        database = args.database.resolve()
        target = args.output.resolve()
        if (target in {database, Path(str(database) + "-wal"), Path(str(database) + "-shm")}
                or (target.exists() and database.exists() and target.samefile(database))):
            parser.error("Output must not overwrite the database or its WAL/SHM files")
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        audit = audit_career_coverage(conn, args.career_id, args.snapshot_id)
    result = (audit_markdown(audit) if args.format == "markdown" else
              json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
