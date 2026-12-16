"""Inspect selected-cut club registrations in a read-only SQLite copy."""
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
from atlas.registration_audit import audit_player_registrations, registration_markdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, type=Path)
    parser.add_argument('--career-id', required=True, type=int)
    parser.add_argument('--snapshot-id', required=True, type=int)
    parser.add_argument('--player-id', action='append', type=int)
    parser.add_argument('--format', choices=('json','markdown'), default='json')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    source = args.database.resolve()
    protected = [source, *(Path(str(source)+suffix) for suffix in ('-wal','-shm','-journal'))]
    if args.output:
        target = args.output.resolve()
        if any(target == path or target.exists() and path.exists() and target.samefile(path) for path in protected):
            parser.error('Output must not overwrite the database or its journals')
    try:
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as conn:
            conn.execute('PRAGMA query_only=ON')
            report = audit_player_registrations(conn,args.career_id,args.snapshot_id,args.player_id)
        value = registration_markdown(report) if args.format == 'markdown' else json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
        if args.output:
            args.output.write_text(value,encoding='utf-8')
        else:
            sys.stdout.reconfigure(encoding='utf-8');print(value,end='')
    except (OSError,sqlite3.Error,ValueError) as error:
        parser.error(str(error))
    return 0


if __name__=='__main__':raise SystemExit(main())
