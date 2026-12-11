"""Transactional generation receipts; hashes describe evidence, not model calibration."""
from __future__ import annotations

import json
import sqlite3

VERSION = 'atlas-derived-generation-receipt-v1'
KINDS = ('world', 'dynamics')

# Shared by normal additive initialization and the explicit legacy recovery.
# Recovery executes only this statement, never the broader database migrations.
SCHEMA_SQL = """CREATE TABLE IF NOT EXISTS derived_generation_receipts (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN ('world','dynamics')),
    career_id INTEGER NOT NULL REFERENCES careers(id),
    model_version TEXT NOT NULL,
    receipt_version TEXT NOT NULL,
    input_version TEXT NOT NULL,
    receipt_sha256 TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(snapshot_id, kind)
);"""
HISTORICAL_PENDING_TABLE = 'derived_historical_pending'
HISTORICAL_PENDING_SCHEMA = """CREATE TABLE IF NOT EXISTS derived_historical_pending (
    snapshot_id INTEGER PRIMARY KEY REFERENCES snapshots(id) ON DELETE CASCADE,
    prior_import_sequence INTEGER NOT NULL,
    prior_same_day_sequence INTEGER
);"""


class HistoricalRecoveryPending(RuntimeError):
    def __init__(self, snapshot_id):
        self.snapshot_id = snapshot_id
        super().__init__(f'Derived recovery is pending for snapshot {snapshot_id}.')


def historical_pending_available(conn):
    return conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",
                        (HISTORICAL_PENDING_TABLE,)).fetchone() is not None


def historical_recovery_pending(conn, snapshot_id):
    return historical_pending_available(conn) and conn.execute(
        'SELECT 1 FROM derived_historical_pending WHERE snapshot_id=?', (snapshot_id,)
    ).fetchone() is not None


def require_current_history(conn, snapshot_id):
    if historical_recovery_pending(conn, snapshot_id):
        raise HistoricalRecoveryPending(snapshot_id)


def exclude_historical_pending(conn, snapshot_ids):
    if not snapshot_ids or not historical_pending_available(conn):
        return snapshot_ids
    return [row[0] for row in conn.execute(
        'SELECT value FROM json_each(?) WHERE value NOT IN (SELECT snapshot_id FROM derived_historical_pending)',
        (json.dumps(snapshot_ids),))]


def record_resequenced_generations(conn, cuts):
    if cuts:
        if not historical_pending_available(conn):
            conn.execute(HISTORICAL_PENDING_SCHEMA)
        conn.executemany(
            'INSERT OR IGNORE INTO derived_historical_pending '
            'SELECT s.id,s.import_sequence,s.same_day_sequence FROM snapshots s WHERE s.id=? AND ('
            'EXISTS (SELECT 1 FROM atlas_world_simulation_runs w WHERE w.snapshot_id=s.id) OR '
            'EXISTS (SELECT 1 FROM atlas_league_simulations w WHERE w.snapshot_id=s.id) OR '
            'EXISTS (SELECT 1 FROM atlas_simulated_player_stats w WHERE w.snapshot_id=s.id) OR '
            'EXISTS (SELECT 1 FROM main.player_dynamic_states d WHERE d.snapshot_id=s.id) OR '
            'EXISTS (SELECT 1 FROM derived_generation_receipts r WHERE r.snapshot_id=s.id))',
            ((cut,) for cut in cuts))


def receipt_storage_available(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='derived_generation_receipts'").fetchone() is not None


def invalidate_generation_receipts(conn, snapshot_ids, *, kind):
    if kind not in KINDS:
        raise ValueError('Unknown derived receipt kind')
    if receipt_storage_available(conn):
        ids = exclude_historical_pending(conn, sorted(set(snapshot_ids)))
        conn.execute('DELETE FROM derived_generation_receipts WHERE kind=? AND snapshot_id IN '
                     '(SELECT value FROM json_each(?))', (kind, json.dumps(ids)))


def _reference(conn, snapshot_id, kind):
    row = conn.execute('SELECT receipt_sha256 FROM derived_generation_receipts WHERE snapshot_id=? AND kind=?',
                       (snapshot_id, kind)).fetchone()
    return {'snapshotId': snapshot_id, 'kind': kind, 'receiptSha256': row[0] if row else None}


def output_fingerprint(conn, snapshot_id, kind):
    from .derived_inputs import _table, _rows, _model
    if kind == 'world':
        components = {table: _table(conn, table, [snapshot_id]) for table in
                      ('atlas_league_simulations', 'atlas_simulated_player_stats')}
        components['marker'] = _rows(conn, 'SELECT model_version,league_row_count,player_row_count '
                                    'FROM atlas_world_simulation_runs WHERE snapshot_id=?', (snapshot_id,))
    elif kind == 'dynamics':
        components = {'states': _table(conn, 'player_dynamic_states', [snapshot_id], exclude=('id',),
                                       order_by=('snapshot_id', 'player_ea_id'))}
    else:
        raise ValueError('Unknown derived receipt kind')
    return _model(components)


def output_issues(conn, snapshot_id, kind, context):
    from .player_dynamics import MODEL_ID as DYNAMIC_MODEL
    from .world_simulation import MODEL_ID as WORLD_MODEL
    if kind == 'dynamics':
        invalid = conn.execute(
            'SELECT 1 FROM player_dynamic_states d JOIN snapshots s ON s.id=d.snapshot_id '
            'LEFT JOIN player_states p ON p.snapshot_id=d.snapshot_id AND p.ea_player_id=d.player_ea_id '
            'WHERE d.snapshot_id=? AND (p.ea_player_id IS NULL OR d.career_id<>s.career_id OR d.model_version<>?) LIMIT 1',
            (snapshot_id, DYNAMIC_MODEL)).fetchone()
        missing = conn.execute(
            'SELECT 1 FROM player_states p WHERE p.snapshot_id=? AND NOT EXISTS ('
            'SELECT 1 FROM player_dynamic_states d WHERE d.snapshot_id=p.snapshot_id AND d.player_ea_id=p.ea_player_id) LIMIT 1',
            (snapshot_id,)).fetchone()
        return [name for name, found in (('invalid_dynamic_rows', invalid), ('missing_dynamic_players', missing)) if found]
    marker = conn.execute('SELECT * FROM atlas_world_simulation_runs WHERE snapshot_id=?', (snapshot_id,)).fetchone()
    if marker is None:
        return ['missing_world_marker']
    issues = []
    if marker['model_version'] != context['cacheVersion']:
        issues.append('world_context_mismatch')
    for table, field in (('atlas_league_simulations', 'league_row_count'), ('atlas_simulated_player_stats', 'player_row_count')):
        count = conn.execute(f'SELECT COUNT(*) FROM {table} WHERE snapshot_id=?', (snapshot_id,)).fetchone()[0]
        if count != marker[field]:
            issues.append(field + '_mismatch')
        if conn.execute(f'SELECT 1 FROM {table} WHERE snapshot_id=? AND model_version<>? LIMIT 1',
                        (snapshot_id, WORLD_MODEL)).fetchone():
            issues.append(table + '_model_mismatch')
    return issues


def persist_generation_receipt(conn: sqlite3.Connection, snapshot_id: int, kind: str, inputs: dict):
    """Called after complete model writes, inside their already-held writer transaction."""
    from .derived_inputs import VERSION as INPUT_VERSION, _value, _encoded
    from .finance_core import utc_now
    from .player_dynamics import MODEL_ID as DYNAMIC_MODEL
    from .world_simulation import MODEL_ID as WORLD_MODEL
    if not conn.in_transaction:
        raise RuntimeError('Generation receipts require the model write transaction')
    require_current_history(conn, snapshot_id)
    if kind not in KINDS or inputs['version'] != INPUT_VERSION or inputs['snapshotId'] != snapshot_id:
        raise ValueError('Generation receipt scope/version mismatch')
    if not receipt_storage_available(conn):
        return  # Read/repair adapters to old schemas remain explicitly unrecorded.
    cut = conn.execute('SELECT career_id FROM snapshots WHERE id=?', (snapshot_id,)).fetchone()
    if cut is None or cut['career_id'] != inputs['careerId']:
        raise ValueError('Generation receipt career mismatch')
    issues = output_issues(conn, snapshot_id, kind, inputs['worldContext'])
    if issues:
        raise ValueError('Incomplete derived generation: ' + ', '.join(issues))
    lineage = {}
    if kind == 'dynamics':
        lineage['world'] = _reference(conn, snapshot_id, 'world')
        parent = inputs['predecessorSnapshotId']
        lineage['predecessor'] = _reference(conn, parent, 'dynamics') if parent is not None else None
    output = output_fingerprint(conn, snapshot_id, kind)
    model = WORLD_MODEL if kind == 'world' else DYNAMIC_MODEL
    payload = {'version': VERSION, 'inputVersion': INPUT_VERSION, 'snapshotId': snapshot_id,
               'careerId': cut['career_id'], 'kind': kind, 'modelVersion': model,
               'context': inputs['worldContext'], 'inputs': inputs[kind], 'outputs': output, 'lineage': lineage}
    digest, encoded = _value(payload)['sha256'], _encoded(payload).decode('utf-8')
    now = utc_now()
    conn.execute('INSERT INTO derived_generation_receipts(snapshot_id,kind,career_id,model_version,receipt_version,'
                 'input_version,receipt_sha256,payload_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?) '
                 'ON CONFLICT(snapshot_id,kind) DO UPDATE SET career_id=excluded.career_id,model_version=excluded.model_version,'
                 'receipt_version=excluded.receipt_version,input_version=excluded.input_version,receipt_sha256=excluded.receipt_sha256,'
                 'payload_json=excluded.payload_json,updated_at=excluded.updated_at '
                 'WHERE derived_generation_receipts.receipt_sha256<>excluded.receipt_sha256 '
                 'OR derived_generation_receipts.payload_json<>excluded.payload_json '
                 'OR derived_generation_receipts.career_id<>excluded.career_id '
                 'OR derived_generation_receipts.model_version<>excluded.model_version '
                 'OR derived_generation_receipts.receipt_version<>excluded.receipt_version '
                 'OR derived_generation_receipts.input_version<>excluded.input_version',
                 (snapshot_id, kind, cut['career_id'], model, VERSION, INPUT_VERSION, digest, encoded, now, now))
