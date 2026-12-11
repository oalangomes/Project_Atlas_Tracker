"""Explicit offline recovery/undo, using the normal generators in one transaction."""
from __future__ import annotations

from contextlib import contextmanager, closing
from pathlib import Path
import shutil
import sqlite3

from .derived_inputs import _rows, _value, _recovery_input_fingerprints, LEGACY_VERSION as LEGACY_INPUT_VERSION
from .derived_recovery import VERSION as PLAN_VERSION, plan_derived_recovery
from .derived_recovery_archive import (archive_tables, create_archive, open_archive, update_archive,
                                       table_schema, scoped_state, predicate, select_rows, quoted)
from .derived_receipt_verification import verify_generation_receipt_scope
from .derived_legacy_review import publish_legacy_review
from .derived_receipts import HISTORICAL_PENDING_TABLE, SCHEMA_SQL
from .derived_state import invalidate_player_dynamics
from .player_dynamics import PlayerDynamicsService
from .settings import SettingsService
from .repair_database import RepairDatabase


class _ExplicitSettings(SettingsService):
    def __init__(self, database, payload):
        super().__init__(database)
        self.payload = dict(payload)

    def _read_global_payload(self, *, migrate=True):
        return dict(self.payload)


def _require_plain_storage(conn):
    if conn.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
        raise ValueError('Reconcile the hybrid generation to A before derived recovery.')


@contextmanager
def _writer(database):
    if database.active is not None:
        raise RuntimeError('Recovery cannot nest another repair transaction')
    with closing(sqlite3.connect(database.path.as_uri() + '?mode=rw', uri=True,
                                timeout=30, cached_statements=0)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        _require_plain_storage(conn)
        database.active = conn
        try:
            yield conn
            conn.set_authorizer(None)
            conn.commit()
        except BaseException:
            conn.set_authorizer(None)
            conn.rollback()
            raise
        finally:
            database.active = None


def _capacity(conn, database_path, archive_path):
    """Conservative operational gate, not a promise about model expansion size."""
    size = conn.execute('PRAGMA page_count').fetchone()[0] * conn.execute('PRAGMA page_size').fetchone()[0]
    margin = max(1024 ** 3, size // 10)
    # Like the existing reset gate, reserve three logical DB sizes plus margin.
    # This bounds our undo envelope, model/journal work and rollback headroom.
    paths = (database_path.parent, archive_path.parent)
    same_device = paths[0].stat().st_dev == paths[1].stat().st_dev
    requirements = [(paths[0], size * 3 + margin)] if same_device else [
        (paths[0], size * 2 + margin), (paths[1], size + margin)]
    for path, required in requirements:
        available = shutil.disk_usage(path).free
        if available < required:
            raise RuntimeError(f'Insufficient recovery disk capacity: need {required} bytes at {path}; available {available}. '
                               'No undo archive or model writes started.')


def _monitored_cuts(conn, plan):
    ids = {cut['snapshotId'] for cut in plan['prerequisites']}
    for table in archive_tables(plan):
        where, params = predicate(plan, table)
        ids.update(row[0] for row in conn.execute(f'SELECT DISTINCT snapshot_id FROM {quoted(table)} WHERE {where}', params))
    return sorted(ids)


def _input_state(conn, plan, snapshot_ids, settings):
    # Include every backed-up cut, including cached descendants outside the
    # generation chain. Otherwise a later source edit could be overwritten by
    # restoring an old descendant into an intentionally empty invalidated cache.
    result = {'career': _rows(conn, 'SELECT * FROM careers WHERE id=?', (plan['careerId'],)),
              'snapshots': _rows(conn, 'SELECT * FROM snapshots WHERE career_id=? ORDER BY id', (plan['careerId'],)),
              'cuts': {}}
    for sid in snapshot_ids:
        fingerprint = _recovery_input_fingerprints(conn, sid, settings=settings,
                                                  input_version=plan.get('inputVersion', LEGACY_INPUT_VERSION))
        result['cuts'][str(sid)] = {kind: fingerprint[kind]['sha256'] for kind in ('world', 'dynamics')}
    return result


def _install_guards(conn, plan):
    career_id = plan['careerId']
    tables = archive_tables(plan)
    for table in tables:
        def allowed(alias):
            scope = plan['replacementScope']
            if table == 'derived_generation_receipts':
                world = ','.join(map(str, scope['world'])) or 'NULL'
                dynamic = ','.join(map(str, scope['dynamics'])) or 'NULL'
                expression = (f"(({alias}.kind='world' AND {alias}.snapshot_id IN ({world})) OR "
                              f"({alias}.kind='dynamics' AND {alias}.snapshot_id IN ({dynamic})))")
            elif table == HISTORICAL_PENDING_TABLE:
                ids = ','.join(str(row['snapshot_id']) for row in plan['historicalPending'])
                expression = f'{alias}.snapshot_id IN ({ids})'
            else:
                family = 'dynamics' if table == 'player_dynamic_states' else 'world'
                ids = ','.join(map(str, scope[family])) or 'NULL'
                expression = f'{alias}.snapshot_id IN ({ids})'
            if table in ('player_dynamic_states', 'derived_generation_receipts'):
                expression += f' AND {alias}.career_id={career_id}'
            return '(' + expression + ')'
        for action, aliases in (('INSERT', ('NEW',)), ('DELETE', ('OLD',)), ('UPDATE', ('OLD', 'NEW'))):
            condition = ' AND '.join(allowed(alias) for alias in aliases)
            conn.execute(f'''CREATE TEMP TRIGGER recovery_{table}_{action.lower()} BEFORE {action} ON main.{quoted(table)}
                WHEN NOT COALESCE(({condition}),0) BEGIN SELECT RAISE(ABORT,'Recovery write outside planned derivative scope'); END''')
    writes = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}
    ddl = {getattr(sqlite3, 'SQLITE_' + name) for name in (
        'ATTACH', 'DETACH', 'ALTER_TABLE', 'DROP_TABLE', 'DROP_INDEX', 'DROP_TRIGGER', 'DROP_VIEW',
        'CREATE_TABLE', 'CREATE_INDEX', 'CREATE_TRIGGER', 'CREATE_VIEW', 'CREATE_VTABLE', 'DROP_VTABLE',
        'CREATE_TEMP_TABLE', 'CREATE_TEMP_INDEX', 'CREATE_TEMP_TRIGGER', 'CREATE_TEMP_VIEW',
        'DROP_TEMP_TABLE', 'DROP_TEMP_INDEX', 'DROP_TEMP_TRIGGER', 'DROP_TEMP_VIEW')}

    def authorize(op, table, column, database, source):
        # Models must not accidentally publish a partially recovered chain.
        # Only the outer writer clears this guard before commit/rollback.
        if op == sqlite3.SQLITE_TRANSACTION:
            return sqlite3.SQLITE_DENY
        if op == sqlite3.SQLITE_PRAGMA:
            with_argument = {'table_info', 'table_xinfo', 'foreign_key_check', 'index_info', 'index_list', 'index_xinfo'}
            without_argument = {'database_list', 'page_count', 'page_size', 'schema_version', 'compile_options'}
            if table.lower() not in with_argument and not (table.lower() in without_argument and column is None):
                return sqlite3.SQLITE_DENY
        if (op == sqlite3.SQLITE_UPDATE and table == 'app_meta' and column == 'value'
                and database == 'main' and (source or '').startswith('legacy_review_')):
            return sqlite3.SQLITE_OK
        if op in ddl or (op in writes and (database != 'main' or table not in {*tables, 'sqlite_sequence'})):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    conn.set_authorizer(authorize)


def recover_derived_states(database, career_id, snapshot_id, *, settings, archive_path=None,
                           expected_plan_sha256=None, apply=False):
    if not isinstance(settings, dict):
        raise ValueError('Recovery requires explicit settings')
    settings = dict(settings)
    if not apply:
        with database.connect() as conn:
            _require_plain_storage(conn)
            return {'applied': False, 'plan': plan_derived_recovery(conn, career_id, snapshot_id, settings=settings)}
    if archive_path is None or not expected_plan_sha256:
        raise ValueError('Apply requires a new undo archive and the reviewed plan SHA256')
    archive_path = Path(archive_path).resolve()
    protected = {database.path, *(Path(str(database.path) + suffix) for suffix in ('-wal', '-shm', '-journal'))}
    if archive_path in protected:
        raise ValueError('Undo archive must not overwrite the database or its journal paths')
    if archive_path.exists():
        raise ValueError('Undo archive must not overwrite any existing file')
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with _writer(database) as conn:
        plan = plan_derived_recovery(conn, career_id, snapshot_id, settings=settings)
        if plan['planSha256'] != expected_plan_sha256:
            raise ValueError('Recovery plan changed; review a fresh preview')
        if plan['status'] == 'no_recovery_needed':
            return {'applied': False, 'status': 'no_recovery_needed', 'planSha256': plan['planSha256']}
        _capacity(conn, database.path, archive_path)
        conn.execute(SCHEMA_SQL)  # Only the shared additive receipt table, inside this transaction.
        monitored = _monitored_cuts(conn, plan)
        manifest = create_archive(conn, archive_path, plan, {
            'sourceFile': str(database.path), 'settingsPayloadSha256': _value(settings)['sha256'],
            'monitoredCuts': monitored, 'models': plan['models']})
        _install_guards(conn, plan)
        if plan.get('historicalPending'):
            where, params = predicate(plan, HISTORICAL_PENDING_TABLE)
            conn.execute(f'DELETE FROM {quoted(HISTORICAL_PENDING_TABLE)} WHERE {where}', params)
        invalidate_player_dynamics(conn, plan['generation']['dynamics'])
        for table in ('atlas_world_simulation_runs', 'derived_generation_receipts'):
            where, params = predicate(plan, table)
            conn.execute(f'DELETE FROM {quoted(table)} WHERE {where}', params)
        service = PlayerDynamicsService(database, explicit_recovery=True)
        service.world.settings = _ExplicitSettings(database, settings)
        selected = set(plan['generation']['dynamics'])
        for cut in plan['prerequisites']:
            if cut['snapshotId'] in selected:
                service.ensure_snapshot(cut['snapshotId'])
        verification = verify_generation_receipt_scope(conn, [cut['snapshotId'] for cut in plan['prerequisites']], settings=settings)
        if verification['status'] != 'verified':
            raise RuntimeError('Recovered generation receipts did not verify; rolling back')
        manifest.update(status='ready_to_commit', postState=scoped_state(conn, plan, manifest['schemas']),
                        postInputs=_input_state(conn, plan, monitored, settings))
        update_archive(archive_path, manifest)  # Durable postcondition before the source commit.
        conn.set_authorizer(None)
        publish_legacy_review(conn, verification, service.world.cache_context(read_only=True))
    archive_status = _mark_after_commit(archive_path, manifest, 'committed')
    return {'applied': True, 'archive': str(archive_path), 'archiveStatus': archive_status,
            'careerId': career_id, 'snapshotId': snapshot_id, 'planSha256': plan['planSha256'],
            'receiptStatus': verification['status'], 'checkedNodes': verification['checkedNodes'],
            'generation': plan['generation'], 'outsideStoredCutsInvalidated': plan['outsideStoredCuts']}


def _mark_after_commit(path, manifest, status):
    old_status = manifest['status']
    manifest['status'] = status
    try:
        update_archive(path, manifest)
        return status
    except (OSError, sqlite3.Error):
        # The database commit already succeeded. The durable ready-to-commit
        # postconditions still permit guarded undo after an ambiguous shutdown.
        return old_status


def _validate_restore(conn, database, manifest, career_id, snapshot_id, settings):
    plan = manifest['plan']
    if (manifest['status'] not in ('committed', 'ready_to_commit') or plan['version'] != PLAN_VERSION or
            plan['careerId'] != career_id or plan['snapshotId'] != snapshot_id or
            manifest['sourceFile'] != str(database.path) or _value(settings)['sha256'] != manifest['settingsPayloadSha256']):
        raise ValueError('Restore requires the original database, career, snapshot, settings and committed postconditions')
    if _value({key: value for key, value in plan.items() if key != 'planSha256'})['sha256'] != plan['planSha256']:
        raise ValueError('Archived recovery plan is inconsistent')
    ids = set()
    for family in ('world', 'dynamics'):
        values = plan['replacementScope'][family]
        if any(type(sid) is not int or sid <= 0 for sid in values):
            raise ValueError('Invalid restore snapshot scope')
        ids.update(values)
    if any(type(row['snapshot_id']) is not int or row['snapshot_id'] not in plan['replacementScope']['world']
           for row in plan.get('historicalPending', ())):
        raise ValueError('Invalid historical recovery scope')
    for sid in ids:
        row = conn.execute('SELECT career_id FROM snapshots WHERE id=?', (sid,)).fetchone()
        if row is None or row['career_id'] != career_id:
            raise ValueError('Restore cannot write another career')
    if {table: table_schema(conn, table) for table in archive_tables(plan)} != manifest['schemas']:
        raise ValueError('Derivative schema changed after recovery')
    if scoped_state(conn, plan, manifest['schemas']) != manifest['postState']:
        raise ValueError('Recovered derivatives changed; refusing to overwrite subsequent work')
    if _input_state(conn, plan, manifest['monitoredCuts'], settings) != manifest['postInputs']:
        raise ValueError('Career sources or dependencies changed; refusing stale restoration')
    return plan


def restore_derived_recovery(database, archive_path, career_id, snapshot_id, *, settings, apply=False):
    if not isinstance(settings, dict):
        raise ValueError('Restore requires explicit settings')
    settings = dict(settings)
    with open_archive(archive_path) as (archive, manifest):
        connection = _writer(database) if apply else database.connect()
        with connection as conn:
            if not apply:
                _require_plain_storage(conn)
            conn.execute('SAVEPOINT atlas_derived_restore_check')
            try:
                plan = _validate_restore(conn, database, manifest, career_id, snapshot_id, settings)
                if apply:
                    _capacity(conn, database.path, Path(archive_path).resolve())
                    _install_guards(conn, plan)
                    for table in archive_tables(plan):
                        where, params = predicate(plan, table)
                        conn.execute(f'DELETE FROM {quoted(table)} WHERE {where}', params)
                        schema = manifest['schemas'][table]
                        cursor = archive.execute(*select_rows(table, schema))
                        insert = (f'INSERT INTO {quoted(table)} ({",".join(map(quoted, schema["columns"]))}) '
                                  f'VALUES({",".join("?" for _ in schema["columns"])})')
                        while rows := cursor.fetchmany(256):
                            conn.executemany(insert, [tuple(row) for row in rows])
                    if scoped_state(conn, plan, manifest['schemas']) != manifest['beforeState']:
                        raise RuntimeError('Restored derivative rows do not match the undo archive')
                    for table in archive_tables(plan):
                        if conn.execute(f'PRAGMA foreign_key_check({quoted(table)})').fetchone():
                            raise RuntimeError('Restored derivative references failed verification')
            except BaseException:
                conn.execute('ROLLBACK TO SAVEPOINT atlas_derived_restore_check')
                raise
            finally:
                conn.execute('RELEASE SAVEPOINT atlas_derived_restore_check')
    status = _mark_after_commit(archive_path, manifest, 'restored') if apply else manifest['status']
    return {'restored': apply, 'status': 'restored' if apply else 'restore_ready', 'archiveStatus': status,
            'careerId': career_id, 'snapshotId': snapshot_id,
            'receiptTableRetained': not plan['receiptStorageAvailable']}
