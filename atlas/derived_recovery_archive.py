"""Scoped SQLite undo archives. Never store or restore imported facts."""
from __future__ import annotations

from contextlib import contextmanager, closing
import json
from pathlib import Path
import sqlite3

from .derived_inputs import _rows, _value
from .derived_recovery import WORLD_TABLES
from .derived_receipts import HISTORICAL_PENDING_TABLE

VERSION = 'atlas-derived-recovery-archive-v1'
TABLES = (*WORLD_TABLES, 'player_dynamic_states', 'derived_generation_receipts')


def archive_tables(plan):
    return (*TABLES, HISTORICAL_PENDING_TABLE) if plan.get('historicalPending') else TABLES


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def predicate(plan, table):
    scope = plan['replacementScope']
    if table == HISTORICAL_PENDING_TABLE:
        return 'snapshot_id IN (SELECT value FROM json_each(?))', (
            json.dumps([row['snapshot_id'] for row in plan['historicalPending']]),)
    if table == 'derived_generation_receipts':
        return ("(kind='world' AND snapshot_id IN (SELECT value FROM json_each(?))) OR "
                "(kind='dynamics' AND snapshot_id IN (SELECT value FROM json_each(?)))",
                (json.dumps(scope['world']), json.dumps(scope['dynamics'])))
    family = 'world' if table in WORLD_TABLES else 'dynamics'
    return 'snapshot_id IN (SELECT value FROM json_each(?))', (json.dumps(scope[family]),)


def table_schema(conn, table):
    rows = conn.execute(f'PRAGMA table_info({quoted(table)})').fetchall()
    if not rows:
        raise ValueError('Missing derivative table: ' + table)
    return {'columns': [row['name'] for row in rows],
            'order': [row['name'] for row in sorted(rows, key=lambda row: row['pk']) if row['pk']],
            'ddlSha256': _value(conn.execute('SELECT sql FROM sqlite_master WHERE type=\'table\' AND name=?',
                                            (table,)).fetchone()[0])['sha256']}


def select_rows(table, schema, where='1', params=()):
    columns = ','.join(map(quoted, schema['columns']))
    order = ','.join(map(quoted, schema['order']))
    return f'SELECT {columns} FROM {quoted(table)} WHERE {where} ORDER BY {order}', params


def scoped_state(conn, plan, schemas):
    return {table: _rows(conn, *select_rows(table, schemas[table], *predicate(plan, table)))
            for table in archive_tables(plan)}


def create_archive(conn, path, plan, metadata):
    """Commit and reread all before-images before any model row is removed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects existing backups, inputs and hard links alike.
    with path.open('xb'):
        pass
    tables = archive_tables(plan)
    schemas = {table: table_schema(conn, table) for table in tables}
    before = scoped_state(conn, plan, schemas)
    manifest = {**metadata, 'version': VERSION, 'status': 'prepared', 'plan': plan,
                'schemas': schemas, 'beforeState': before}
    with closing(sqlite3.connect(path)) as archive:
        archive.execute('PRAGMA synchronous=FULL')
        archive.execute('CREATE TABLE manifest(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT, sha256 TEXT)')
        for table in tables:
            schema = schemas[table]
            # No affinity conversion or source DDL execution in the undo envelope.
            archive.execute(f'CREATE TABLE {quoted(table)} ({",".join(map(quoted, schema["columns"]))})')
            sql, params = select_rows(table, schema, *predicate(plan, table))
            cursor = conn.execute(sql, params)
            insert = f'INSERT INTO {quoted(table)} VALUES({",".join("?" for _ in schema["columns"])})'
            while rows := cursor.fetchmany(256):
                archive.executemany(insert, [tuple(row) for row in rows])
        _write_manifest(archive, manifest)
        archive.commit()
    with open_archive(path) as (_, reread):
        if reread != manifest:
            raise ValueError('Recovery archive metadata failed round-trip')
    return manifest


def _write_manifest(conn, manifest):
    payload = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    conn.execute('INSERT OR REPLACE INTO manifest VALUES(1,?,?)', (payload, _value(manifest)['sha256']))


def update_archive(path, manifest):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=rw', uri=True)) as conn:
        conn.execute('PRAGMA synchronous=FULL')
        _write_manifest(conn, manifest)
        conn.commit()


@contextmanager
def open_archive(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('BEGIN')
        if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Recovery archive failed integrity check')
        row = conn.execute('SELECT payload,sha256 FROM manifest WHERE id=1').fetchone()
        if row is None:
            raise ValueError('Missing recovery archive manifest')
        manifest = json.loads(row['payload'])
        if manifest.get('version') != VERSION or _value(manifest)['sha256'] != row['sha256']:
            raise ValueError('Recovery archive manifest is inconsistent or unsupported')
        tables = archive_tables(manifest['plan'])
        if set(manifest['schemas']) != set(tables) or set(manifest['beforeState']) != set(tables):
            raise ValueError('Recovery archive table scope mismatch')
        for table in tables:
            schema = manifest['schemas'][table]
            actual = [row['name'] for row in conn.execute(f'PRAGMA table_info({quoted(table)})')]
            if actual != schema['columns'] or not schema['order'] or not set(schema['order']) <= set(actual):
                raise ValueError('Recovery archive column scope mismatch')
            if _rows(conn, *select_rows(table, schema)) != manifest['beforeState'][table]:
                raise ValueError('Recovery archive rows failed verification: ' + table)
        yield conn, manifest
