"""Audit derived structure and optional generation receipts, without generation."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.derived_state_audit import audit_derived_states, derived_state_markdown
from atlas.derived_recovery import plan_derived_recovery, derived_recovery_markdown
from atlas.derived_legacy_review import review_legacy_scope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, type=Path)
    parser.add_argument('--career-id', type=int)
    parser.add_argument('--snapshot-id', type=int)
    parser.add_argument('--settings', type=Path, help='Optional explicit JSON settings copy; never discover or migrate live settings')
    parser.add_argument('--input-fingerprints', action='store_true',
                        help='Offline current-input digests for one snapshot; requires --snapshot-id and --settings; not generation receipts')
    parser.add_argument('--verify-receipts', action='store_true',
                        help='Offline verification of recorded input/output receipts and dependencies; requires --snapshot-id and --settings')
    parser.add_argument('--recovery-plan', action='store_true',
                        help='Read-only recovery impact preview; requires --career-id, --snapshot-id and --settings; never applies changes')
    parser.add_argument('--review-legacy', action='store_true',
                        help='Offline writer. Publish scoped review verdicts only; requires --career-id, --snapshot-id and --settings')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--markdown', type=Path)
    args = parser.parse_args()
    if (args.input_fingerprints or args.verify_receipts) and (args.snapshot_id is None or args.settings is None):
        parser.error('--input-fingerprints / --verify-receipts require --snapshot-id and --settings')
    if args.recovery_plan:
        if args.career_id is None or args.snapshot_id is None or args.settings is None:
            parser.error('--recovery-plan requires --career-id, --snapshot-id and --settings')
        if args.input_fingerprints or args.verify_receipts:
            parser.error('--recovery-plan already verifies its scope; use it separately from the other modes')
    if args.review_legacy:
        if args.career_id is None or args.snapshot_id is None or args.settings is None:
            parser.error('--review-legacy requires --career-id, --snapshot-id and --settings')
        if args.recovery_plan or args.input_fingerprints or args.verify_receipts or args.markdown:
            parser.error('--review-legacy is a separate JSON-only mode')
    source = args.database.resolve()
    protected = [source, *(Path(str(source) + suffix) for suffix in ('-wal', '-shm', '-journal'))]
    if args.settings:
        protected.append(args.settings.resolve())
    targets = [args.output.resolve()] + ([args.markdown.resolve()] if args.markdown else [])

    def same(left, right):
        return left == right or (left.exists() and right.exists() and left.samefile(right))

    if any(same(target, original) for target in targets for original in protected):
        parser.error('Output must not overwrite the database, journals or settings input')
    if len(targets) == 2 and same(*targets):
        parser.error('JSON and Markdown require different output files')
    try:
        settings_raw = args.settings.read_bytes() if args.settings else None
        settings = json.loads(settings_raw.decode('utf-8-sig')) if settings_raw is not None else None
        if settings_raw is not None and not isinstance(settings, dict):
            raise ValueError('Settings must be a JSON object')
        if args.review_legacy:
            with closing(sqlite3.connect(source.as_uri() + '?mode=rw', uri=True, timeout=30)) as conn:
                reviewed = review_legacy_scope(conn, args.career_id, args.snapshot_id, settings=settings)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(reviewed, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(json.dumps({'status': reviewed['status'], 'checkedNodes': reviewed['checkedNodes']}))
            return
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as conn:
            conn.execute('PRAGMA query_only=ON')
            report = (plan_derived_recovery(conn, args.career_id, args.snapshot_id, settings=settings) if args.recovery_plan else
                      audit_derived_states(conn, args.career_id, args.snapshot_id, settings=settings,
                                           include_inputs=args.input_fingerprints, verify_receipts=args.verify_receipts))
        if settings_raw is not None:
            context = report if args.recovery_plan else report['worldContext']
            context['settingsSha256'] = hashlib.sha256(settings_raw).hexdigest()
        rendered = derived_recovery_markdown(report) if args.recovery_plan else derived_state_markdown(report)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(rendered, encoding='utf-8')
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    summary = {'status': report['status'], 'meaning': report['meaning']}
    if args.recovery_plan:
        summary.update(generation=report['generation'], outsideStoredCuts=report['outsideStoredCuts'])
    else:
        summary['counts'] = report['counts']
    if args.verify_receipts:
        summary['receiptStatus'] = report['generationReceipts']['status']
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
