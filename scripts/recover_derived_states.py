"""Offline scoped derived recovery/undo. Preview by default.

Stop Atlas before applying either operation to its database. This command never
discovers live settings, initializes the full schema or schedules a batch.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.derived_recovery_execution import RepairDatabase, recover_derived_states, restore_derived_recovery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--database', type=Path)
    input_group.add_argument('--authority-lab', type=Path, help='Use the current A generation in the isolated registry')
    parser.add_argument('--career-id', required=True, type=int)
    parser.add_argument('--snapshot-id', required=True, type=int)
    parser.add_argument('--settings', required=True, type=Path, help='Explicit JSON settings copy')
    parser.add_argument('--archive', type=Path, help='New undo archive for recovery; existing archive for restore')
    parser.add_argument('--expected-plan-sha256', help='Reviewed --recovery-plan SHA256; mandatory for recovery --apply')
    parser.add_argument('--restore', action='store_true', help='Validate undo of the archived recovery; preview by default')
    parser.add_argument('--apply', action='store_true', help='Explicitly apply recovery or undo')
    args = parser.parse_args()
    if (args.restore or args.apply) and args.archive is None:
        parser.error('Recovery --apply and --restore require --archive')
    if args.apply and not args.restore and not args.expected_plan_sha256:
        parser.error('Recovery --apply requires --expected-plan-sha256 from a fresh reviewed preview')
    if args.restore and args.expected_plan_sha256:
        parser.error('--restore uses the archived plan, not --expected-plan-sha256')
    try:
        settings = json.loads(args.settings.read_text(encoding='utf-8-sig'))
        if not isinstance(settings, dict):
            raise ValueError('Settings must be a JSON object')
        admission = nullcontext()
        path = args.database
        if args.authority_lab is not None:
            from scripts.atlas_cycle9_authority import Authority

            guarded = Authority.in_artifacts(args.authority_lab).database()
            if guarded.generation.format != 'A':
                raise ValueError('Reconcile the hybrid generation to A before derived recovery.')
            path = guarded.path
            if args.apply:
                admission = guarded.write_guard()
        database = RepairDatabase(path)
        with admission:
            if args.restore:
                result = restore_derived_recovery(database, args.archive, args.career_id, args.snapshot_id,
                                                  settings=settings, apply=args.apply)
            else:
                result = recover_derived_states(database, args.career_id, args.snapshot_id, settings=settings,
                                                 archive_path=args.archive, expected_plan_sha256=args.expected_plan_sha256,
                                                 apply=args.apply)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
