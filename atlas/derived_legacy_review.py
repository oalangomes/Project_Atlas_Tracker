"""Fence previously stored generations until their existing receipts are verified."""
from __future__ import annotations

from contextlib import contextmanager
import json

from .derived_receipts import (HISTORICAL_PENDING_SCHEMA, SCHEMA_SQL, HistoricalRecoveryPending,
                               VERSION, historical_recovery_pending)


_REVISION_KEY = 'derived_legacy_review_revision'
_TABLE = 'derived_legacy_review'
_WORLD_TABLES = ('atlas_world_simulation_runs', 'atlas_league_simulations', 'atlas_simulated_player_stats')


def legacy_review_revision(conn):
    row = conn.execute('SELECT value FROM app_meta WHERE key=?', (_REVISION_KEY,)).fetchone()
    return tuple(row) if row is not None else None


def restore_legacy_review_revision(conn, previous):
    current = legacy_review_revision(conn)
    if current == previous:
        return
    if previous is None or int(previous[0]) <= 0 or current != (str(-int(previous[0])),):
        raise ValueError('Unexpected legacy review revision during format conversion')
    conn.execute('UPDATE app_meta SET value=? WHERE key=?', (previous[0], _REVISION_KEY))


@contextmanager
def preserve_legacy_review_revision(conn):
    """Physical rewrites keep the already-audited logical source and its revision."""
    previous = legacy_review_revision(conn)
    yield
    restore_legacy_review_revision(conn, previous)


def initialize_legacy_review(conn):
    """Capture the upgrade boundary once, without scanning payloads or issuing receipts."""
    if conn.execute('SELECT 1 FROM app_meta WHERE key=?', (_REVISION_KEY,)).fetchone():
        return
    from .derived_inputs import SOURCE_TABLES
    conn.execute('''CREATE TABLE IF NOT EXISTS derived_legacy_review (
        snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK(kind IN ('world','dynamics')),
        status TEXT,
        revision INTEGER,
        contract TEXT,
        PRIMARY KEY(snapshot_id, kind)
    )''')
    for kind, tables in (('world', _WORLD_TABLES), ('dynamics', ('player_dynamic_states',))):
        stored = ' OR '.join(f'EXISTS (SELECT 1 FROM {table} WHERE snapshot_id=s.id)' for table in tables)
        conn.execute(f'INSERT OR IGNORE INTO {_TABLE}(snapshot_id,kind) '
                     f'SELECT s.id,? FROM snapshots s WHERE {stored} OR EXISTS ('
                     'SELECT 1 FROM derived_generation_receipts r WHERE r.snapshot_id=s.id AND r.kind=?)',
                     (kind, kind))
    conn.execute(f'''INSERT OR IGNORE INTO {_TABLE}(snapshot_id,kind)
        SELECT snapshot_id,CASE kind WHEN 'world' THEN 'dynamics' ELSE 'world' END FROM {_TABLE}''')
    conn.execute('INSERT INTO app_meta(key,value) VALUES(?,?)', (_REVISION_KEY, '-1'))
    if not conn.execute(f'SELECT 1 FROM {_TABLE} LIMIT 1').fetchone():
        return
    # The existing verifier hashes these inputs and outputs. Revoke its cached
    # verdict on the first relevant write in a transaction, including raw SQL.
    sources = (*SOURCE_TABLES, 'snapshots', 'fixtures', 'fixture_observations',
               'player_match_performances', 'match_stat_exports', 'match_player_detailed_stats',
               'youth_player_states', 'team_name_overrides', 'derived_historical_pending',
               *_WORLD_TABLES, 'player_dynamic_states', 'derived_generation_receipts')
    for table in sources:
        for action in ('INSERT', 'UPDATE', 'DELETE'):
            when = ''
            if table in (*_WORLD_TABLES, 'player_dynamic_states', 'derived_generation_receipts'):
                ids = {'INSERT': 'NEW.snapshot_id', 'UPDATE': 'OLD.snapshot_id,NEW.snapshot_id',
                       'DELETE': 'OLD.snapshot_id'}
                # A later model output cannot feed an earlier legacy generation.
                when = f"""WHEN EXISTS (
                    SELECT 1 FROM {_TABLE} l JOIN snapshots cut ON cut.id=l.snapshot_id
                    JOIN snapshots edited ON edited.career_id=cut.career_id
                    WHERE edited.id IN ({ids[action]}) AND edited.import_sequence<=cut.import_sequence)"""
            conn.execute(f"""CREATE TRIGGER legacy_review_{table}_{action.lower()} AFTER {action} ON {table}
                {when}
                BEGIN
                    UPDATE app_meta SET value=-CAST(value AS INTEGER)
                    WHERE key='{_REVISION_KEY}' AND CAST(value AS INTEGER)>0;
                END""")


def _contract(cache_context):
    from .derived_inputs import VERSION as INPUT_VERSION
    from .player_dynamics import MODEL_ID
    return json.dumps([VERSION, INPUT_VERSION, MODEL_ID, *cache_context])


def legacy_evidence(conn, snapshot_id, kind, cache_context):
    """Return None for cuts outside the upgrade boundary."""
    if not conn.execute("SELECT 1 FROM main.sqlite_schema WHERE name=?", (_TABLE,)).fetchone():
        return None
    row = conn.execute(f'''SELECT l.status,l.revision,l.contract,CAST(m.value AS INTEGER)
        FROM {_TABLE} l LEFT JOIN app_meta m ON m.key=? WHERE l.snapshot_id=? AND l.kind=?''',
                       (_REVISION_KEY, snapshot_id, kind)).fetchone()
    if row is None:
        return None
    status, reviewed, contract, revision = row
    return status if revision is not None and revision == reviewed and contract == _contract(cache_context) else 'not_audited'


def require_legacy_generation(conn, snapshot_id, kind, cache_context):
    """Check dependencies before a generating consumer can write any model."""
    if historical_recovery_pending(conn, snapshot_id):
        raise HistoricalRecoveryPending(snapshot_id)
    world_evidence = legacy_evidence(conn, snapshot_id, 'world', cache_context)
    if world_evidence not in (None, 'verified'):
        raise HistoricalRecoveryPending(snapshot_id)
    if kind == 'dynamics' and legacy_dependency_pending(conn, snapshot_id, cache_context):
        raise HistoricalRecoveryPending(snapshot_id)


def legacy_dependency_pending(conn, snapshot_id, cache_context):
    """Include earlier cuts in the canonical football season used for smoothing."""
    from .media_utils import season_start_from_date
    if not conn.execute("SELECT 1 FROM main.sqlite_schema WHERE name=?", (_TABLE,)).fetchone():
        return False
    cuts = conn.execute(f'''SELECT current.career_date,s.career_date,s.id IN
            (SELECT snapshot_id FROM derived_historical_pending) AS pending,
            l.snapshot_id, l.status, l.revision, l.contract, CAST(m.value AS INTEGER)
        FROM snapshots s JOIN snapshots current ON current.id=?
        LEFT JOIN app_meta m ON m.key=?
        LEFT JOIN {_TABLE} l ON l.snapshot_id=s.id
        WHERE s.career_id=current.career_id AND (s.id=current.id OR s.import_sequence<current.import_sequence)
        AND (s.id=current.id OR l.snapshot_id IS NOT NULL OR s.id IN (SELECT snapshot_id FROM derived_historical_pending))
        ''', (snapshot_id, _REVISION_KEY)).fetchall()
    if not cuts:
        return False
    season = season_start_from_date(str(cuts[0][0]))
    contract = _contract(cache_context)
    return any(season_start_from_date(str(date)) == season and
               (pending or (legacy_id is not None and
                            (status != 'verified' or revision is None or reviewed != revision or saved_contract != contract)))
               for _, date, pending, legacy_id, status, reviewed, saved_contract, revision in cuts)


def publish_legacy_review(conn, report, cache_context):
    """Publish only inside the same writer transaction that ran the verifier."""
    if not conn.in_transaction:
        raise RuntimeError('Legacy review requires a writer transaction')
    if not conn.execute("SELECT 1 FROM main.sqlite_schema WHERE name=?", (_TABLE,)).fetchone():
        return
    if not conn.execute(f'SELECT 1 FROM {_TABLE} LIMIT 1').fetchone():
        return
    conn.execute('UPDATE app_meta SET value=1-CAST(value AS INTEGER) WHERE key=? AND CAST(value AS INTEGER)<0',
                 (_REVISION_KEY,))
    contract = _contract(cache_context)
    conn.executemany(f'''UPDATE {_TABLE} SET status=?,contract=?,
        revision=(SELECT CAST(value AS INTEGER) FROM app_meta WHERE key=?)
        WHERE snapshot_id=? AND kind=?''',
                     ((node['status'], contract, _REVISION_KEY, node['snapshotId'], node['kind'])
                      for node in report['nodes']))


def review_legacy_scope(conn, career_id, snapshot_id, *, settings):
    from .derived_receipt_verification import verify_generation_receipt_scope
    from .settings import SettingsService
    from .world_simulation import MODEL_ID
    if conn.in_transaction:
        raise RuntimeError('Legacy review requires ownership of the writer transaction')
    conn.execute('BEGIN IMMEDIATE')
    try:
        if conn.execute("SELECT 1 FROM main.sqlite_schema WHERE name='hybrid_writes'").fetchone():
            raise ValueError('Legacy review requires the operational SQLite layout A')
        conn.execute(SCHEMA_SQL)
        conn.execute(HISTORICAL_PENDING_SCHEMA)
        initialize_legacy_review(conn)
        snapshot_ids = [row[0] for row in conn.execute(f'''SELECT s.id FROM snapshots s
            JOIN snapshots target ON target.id=? AND target.career_id=?
            WHERE s.career_id=target.career_id AND s.import_sequence<=target.import_sequence
            AND (s.id=target.id OR EXISTS (SELECT 1 FROM {_TABLE} l WHERE l.snapshot_id=s.id))
            ORDER BY s.import_sequence,s.id''', (snapshot_id, career_id))]
        if not snapshot_ids:
            raise ValueError('Legacy review target must belong to the explicit career')
        report = verify_generation_receipt_scope(conn, snapshot_ids, settings=settings)
        publish_legacy_review(conn, report, SettingsService.world_context_from_payload(settings, MODEL_ID))
        conn.commit()
        return report
    except BaseException:
        conn.rollback()
        raise
