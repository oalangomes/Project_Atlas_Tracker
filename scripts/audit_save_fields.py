"""Audit save/MatchStats parity without imports, flag activation or production writes."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.save_field_parity import audit_saved_fields, parity_markdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--career-id", type=int, required=True)
    parser.add_argument("--snapshot-id", type=int, required=True)
    parser.add_argument("--save", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args()
    if args.career_id <= 0 or args.snapshot_id <= 0:
        parser.error("Career and snapshot must be positive IDs")
    protected = [args.database.resolve(), *(path.resolve() for path in args.save)]
    protected += [Path(str(args.database.resolve()) + suffix) for suffix in ("-wal", "-shm", "-journal")]
    targets = [args.output.resolve()] + ([args.markdown.resolve()] if args.markdown else [])

    def same(left, right):
        return left == right or (left.exists() and right.exists() and left.samefile(right))

    if any(same(target, source) for target in targets for source in protected):
        parser.error("Output must not overwrite a database, journal or save")
    if len(targets) == 2 and same(*targets):
        parser.error("JSON and Markdown require different output files")
    try:
        report = {"database": str(args.database.resolve()), "observations": []}
        with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            for path in args.save:
                before = path.stat()
                if not path.is_file() or not 0 < before.st_size <= 64 * 1024 * 1024:
                    parser.error("Save size outside supported bounds")
                with path.open("rb") as source:
                    data = source.read(64 * 1024 * 1024 + 1)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                    parser.error("Save changed during read")
                report["observations"].append({"fileName": path.name,
                    **audit_saved_fields(conn, args.career_id, args.snapshot_id, data)})
        encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        markdown = parity_markdown(report) if args.markdown else None
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8")
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(markdown, encoding="utf-8")
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps([{key: row[key] for key in ("fileName", "status", "reason")} for row in report["observations"]]))


if __name__ == "__main__":
    main()
