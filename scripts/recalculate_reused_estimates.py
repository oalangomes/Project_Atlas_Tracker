"""Repair only cached estimates after an academy EA ID changes person.

Preview by default. --apply writes an undo JSON before a guarded transaction.
The running Atlas must be stopped while applying a repair to its database.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.player_dynamics import IDENTITY_VERSION, PlayerDynamicsService
from atlas.derived_state import dependent_dynamic_cuts
from atlas.derived_receipts import receipt_storage_available


class RepairDatabase:
    """Reuse one connection during repair so recursive reads see repaired parents."""
    def __init__(self, path: Path):
        self.path = path.resolve()
        self.active = None

    @contextmanager
    def connect(self):
        if self.active is not None:
            yield self.active
            return
        conn = sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self):
        if self.active is None:
            raise RuntimeError('Apply requires an explicit guarded repair transaction.')
        yield self.active


def plan_repair(conn, career_id):
    snapshots = list(conn.execute('SELECT * FROM snapshots WHERE career_id=? ORDER BY import_sequence,id', (career_id,)))
    if not snapshots:
        raise ValueError('Career has no snapshots.')
    plan = []
    for snapshot in snapshots:
        identities = PlayerDynamicsService._academy_identities(conn, snapshot)
        pending = PlayerDynamicsService._pending_identity_estimates(conn, snapshot['id'], identities)
        if pending:
            rows = [dict(r) for r in conn.execute(
                'SELECT * FROM player_dynamic_states WHERE snapshot_id=? AND player_ea_id IN (SELECT value FROM json_each(?)) ORDER BY player_ea_id',
                (snapshot['id'], json.dumps(sorted(pending))))]
            plan.append({'snapshotId': snapshot['id'], 'date': snapshot['career_date'],
                         'rows': rows, 'identities': {str(pid): identities[pid].public() for pid in sorted(pending)}})
    return plan


def repair(database, career_id, output_dir, *, apply=False):
    with database.connect() as conn:
        plan = plan_repair(conn, career_id)
        receipt_cuts = dependent_dynamic_cuts(conn, [entry['snapshotId'] for entry in plan])
        receipts = ([dict(row) for row in conn.execute(
            "SELECT * FROM derived_generation_receipts WHERE kind='dynamics' AND snapshot_id IN "
            '(SELECT value FROM json_each(?)) ORDER BY snapshot_id', (json.dumps(receipt_cuts),))]
                    if receipt_storage_available(conn) else [])
    pairs = [(p['snapshotId'], r['player_ea_id']) for p in plan for r in p['rows']]
    summary = {'careerId': career_id, 'database': str(database.path), 'identityVersion': IDENTITY_VERSION,
               'snapshots': len(plan), 'rows': len(pairs), 'playerIds': sorted({p[1] for p in pairs}), 'applied': False}
    if not apply or not pairs:
        return summary
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    undo_path = output_dir / f'reused-estimates-{stamp}-before.json'
    recovery = {'summary': summary, 'plan': plan, 'generationReceipts': receipts, 'receiptSnapshotIds': receipt_cuts}
    undo_path.write_text(json.dumps(recovery, ensure_ascii=False, indent=2), encoding='utf-8')
    # Re-read to ensure the recovery artifact is complete before any write.
    if json.loads(undo_path.read_text(encoding='utf-8')) != recovery:
        raise RuntimeError('Recovery artifact did not round-trip.')
    conn = sqlite3.connect(database.path.as_uri() + '?mode=rw', uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    changes = []
    started = time.perf_counter()
    try:
        conn.execute('BEGIN IMMEDIATE')
        current_cuts = dependent_dynamic_cuts(conn, [entry['snapshotId'] for entry in plan])
        current_receipts = ([dict(row) for row in conn.execute(
            "SELECT * FROM derived_generation_receipts WHERE kind='dynamics' AND snapshot_id IN "
            '(SELECT value FROM json_each(?)) ORDER BY snapshot_id', (json.dumps(current_cuts),))]
                            if receipt_storage_available(conn) else [])
        if current_cuts != receipt_cuts or current_receipts != receipts:
            raise RuntimeError('Generation receipts changed concurrently; rerun the preview.')
        conn.execute('CREATE TEMP TABLE repair_allowed(snapshot_id INTEGER,player_id INTEGER,PRIMARY KEY(snapshot_id,player_id))')
        conn.executemany('INSERT INTO repair_allowed VALUES(?,?)', pairs)
        for action, alias in [('UPDATE', 'OLD'), ('INSERT', 'NEW'), ('DELETE', 'OLD')]:
            conn.execute(f'''CREATE TEMP TRIGGER repair_guard_{action.lower()} BEFORE {action} ON main.player_dynamic_states
                WHEN NOT EXISTS(SELECT 1 FROM repair_allowed WHERE snapshot_id={alias}.snapshot_id AND player_id={alias}.player_ea_id)
                BEGIN SELECT RAISE(ABORT,'Estimate repair attempted to touch an unplanned player'); END''')
        if receipt_storage_available(conn):
            conn.execute('CREATE TEMP TABLE repair_receipts_allowed(snapshot_id INTEGER PRIMARY KEY)')
            conn.executemany('INSERT INTO repair_receipts_allowed VALUES(?)', [(sid,) for sid in receipt_cuts])
            conn.execute('''CREATE TEMP TRIGGER repair_guard_receipt_delete BEFORE DELETE ON main.derived_generation_receipts
                WHEN OLD.kind<>'dynamics' OR NOT EXISTS(SELECT 1 FROM repair_receipts_allowed WHERE snapshot_id=OLD.snapshot_id)
                BEGIN SELECT RAISE(ABORT,'Estimate repair attempted to touch an unplanned generation receipt'); END''')
        writes = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}
        conn.set_authorizer(lambda op, table, col, db, source:
                            sqlite3.SQLITE_DENY if op in writes and table not in {'player_dynamic_states', 'sqlite_sequence'}
                            and not (op == sqlite3.SQLITE_DELETE and table == 'derived_generation_receipts')
                            else sqlite3.SQLITE_OK)
        # Detect a changed source after preview/backup rather than overwriting it.
        for entry in plan:
            for old in entry['rows']:
                row = conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id=? AND player_ea_id=?',
                                   (entry['snapshotId'], old['player_ea_id'])).fetchone()
                if row is None or dict(row) != old:
                    raise RuntimeError('Estimate changed concurrently; rerun the preview.')
        database.active = conn
        service = PlayerDynamicsService(database)
        for entry in plan:
            sid = entry['snapshotId']
            service.ensure_snapshot(sid, recalculate_ids=[r['player_ea_id'] for r in entry['rows']])
            for old in entry['rows']:
                new = dict(conn.execute('SELECT * FROM player_dynamic_states WHERE snapshot_id=? AND player_ea_id=?',
                                        (sid, old['player_ea_id'])).fetchone())
                breakdown = json.loads(new['breakdown_json'])
                expected = entry['identities'][str(old['player_ea_id'])]
                if breakdown.get('identityVersion') != IDENTITY_VERSION or breakdown.get('identity') != expected:
                    raise RuntimeError('Recalculated estimate has the wrong identity.')
                if expected['firstSnapshotId'] == sid and breakdown.get('previousDelta') is not None:
                    raise RuntimeError('New player inherited the previous occupant delta.')
                fields = ['dynamic_overall', 'dynamic_delta', 'form_score', 'morale_score', 'fitness_score', 'confidence', 'stats_json']
                changed = [key for key in fields if new[key] != old[key]]
                changes.append({'snapshotId': sid, 'playerEaId': old['player_ea_id'], 'identity': expected,
                                'changedFields': changed, 'beforeDelta': old['dynamic_delta'],
                                'afterDelta': new['dynamic_delta'], 'previousDelta': breakdown.get('previousDelta')})
            print(json.dumps({'snapshotId': sid, 'recalculated': len(entry['rows'])}), flush=True)
        invalid = conn.execute('''SELECT COUNT(*) FROM repair_allowed a
            LEFT JOIN player_dynamic_states d ON d.snapshot_id=a.snapshot_id AND d.player_ea_id=a.player_id
            LEFT JOIN snapshots s ON s.id=d.snapshot_id
            WHERE d.id IS NULL OR s.id IS NULL OR d.career_id<>s.career_id''').fetchone()[0]
        if invalid:
            raise RuntimeError('Repaired row references failed verification; rolling back the repair.')
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        database.active = None
        conn.close()
    summary.update({'applied': True, 'backup': str(undo_path), 'seconds': round(time.perf_counter() - started, 3),
                    'receiptRowsInvalidated': len(receipts),
                    'numericallyChangedRows': sum(bool(c['changedFields']) for c in changes), 'changes': changes})
    report_path = output_dir / f'reused-estimates-{stamp}-result.json'
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    summary['report'] = str(report_path)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--career-id', type=int, required=True)
    parser.add_argument('--output-dir', type=Path, default=Path('artifacts/player-identity-repair'))
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    result = repair(RepairDatabase(args.database), args.career_id, args.output_dir, apply=args.apply)
    print(json.dumps({k: v for k, v in result.items() if k != 'changes'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
