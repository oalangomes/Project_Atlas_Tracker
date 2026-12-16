"""Read-only fixture identity audit of a consistent Atlas SQLite copy."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.fixture_identity import audit_fixture_identity, fixture_identity_markdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--career-id', type=int)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--markdown', type=Path)
    args = parser.parse_args()
    source = args.database.resolve()
    protected = [source, *(Path(str(source) + suffix) for suffix in ('-wal', '-shm', '-journal'))]
    targets = [args.output.resolve()] + ([args.markdown.resolve()] if args.markdown else [])

    def same(left, right):
        return left == right or (left.exists() and right.exists() and left.samefile(right))

    if any(same(target, original) for target in targets for original in protected):
        parser.error('Output must not overwrite the database or its journals')
    if len(targets) == 2 and same(*targets):
        parser.error('JSON and Markdown require different output files')
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            report = audit_fixture_identity(conn, args.career_id)
            conn.rollback()
        encoded = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        rendered = fixture_identity_markdown(report)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding='utf-8')
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(rendered, encoding='utf-8')
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({'status': report['status'], 'counts': report['counts'], 'conflicts': report['conflicts'],
                      'unverifiedReasons': report['unverifiedReasons']}))


if __name__ == '__main__':
    main()
