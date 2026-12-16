"""Reconcile the retained Cycle 6 SQLite into a disposable A database."""

from contextlib import closing
from itertools import zip_longest
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.commission import get_commission_report_for_database
from atlas.db import Database
from atlas.derived_legacy_review import preserve_legacy_review_revision
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.match_stats_importer import MatchStatsImporter
from atlas.player_dynamics import PlayerDynamicsService
from atlas.settings import SettingsService
from scripts.atlas_cycle5_publication import Publication
from scripts.atlas_cycle6_hybrid import HybridDatabase, HybridImporter, _views
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_state_migration import atomic_json
from scripts.storage_player_states_prototype import FIELDS


HYBRID_TABLES = ('observations', 'versions', 'cuts', 'experiment', 'hybrid_writes')
HYBRID_TRIGGERS = ('hybrid_no_plain_static', 'hybrid_dynamic_insert', 'hybrid_dynamic_update')
ORDERS = {'player_states': 'snapshot_id,ea_player_id', 'player_dynamic_states': 'id'}


class InjectedFailure(RuntimeError):
    pass


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


def copy_database(origin, destination):
    destination.touch(exist_ok=False)
    with closing(read_only(origin)) as source, closing(sqlite3.connect(destination)) as target:
        source.backup(target)


def materialize(path, *, fail=False, rollback_journal=False):
    with closing(sqlite3.connect(path)) as conn:
        if rollback_journal and conn.execute("PRAGMA journal_mode=DELETE").fetchone() != ("delete",):
            raise ValueError("The isolated reversal database could not use a rollback journal.")
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        with conn, preserve_legacy_review_revision(conn):
            _views(conn)
            for trigger in HYBRID_TRIGGERS:
                conn.execute(f'DROP TRIGGER {trigger}')
            conn.execute('INSERT INTO main.player_states SELECT * FROM temp.player_states')
            if fail:
                raise InjectedFailure('Static rows inserted; candidate transaction interrupted')
            conn.execute('''UPDATE main.player_dynamic_states
                SET stats_json=atlas_unpack(stats_json),breakdown_json=atlas_unpack(breakdown_json)''')
            conn.execute('DROP VIEW temp.player_states')
            conn.execute('DROP VIEW temp.player_dynamic_states')
            for table in HYBRID_TABLES:
                conn.execute(f'DROP TABLE {table}')
            conn.execute('DROP INDEX hybrid_snapshot_scope')
            if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
                raise RuntimeError('Candidate failed the foreign-key check')


def quote(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def schema(conn):
    return set(conn.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL"))


def _compare_rows(source, target):
    absent = object()
    count = 0
    while True:
        # Read each file in batches before switching to the other file on disk.
        old_rows = source.fetchmany(2048)
        new_rows = target.fetchmany(2048)
        if not old_rows and not new_rows:
            return count, True
        for old, new in zip_longest(old_rows, new_rows, fillvalue=absent):
            if old is absent or new is absent or old != new or any(type(a) is not type(b) for a, b in zip(old, new)):
                return count, False
            count += 1


def verification_files(*paths):
    files = {}
    for path in paths:
        for entry in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-journal")):
            try:
                stat = entry.stat()
            except FileNotFoundError:
                if entry == path:
                    raise
                continue
            if entry == path or stat.st_size:
                files[str(entry)] = [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns]
    return files


def _validate_sqlite(conn, tables, progress, checked_steps, save):
    # quick_check covers the whole file, including shared pages and the
    # freelist. Each table check supplies the UNIQUE and index consistency
    # checks skipped by quick_check. Foreign keys are checked separately.
    checks = [("sqlite/quick_check", "PRAGMA main.quick_check", [("ok",)])]
    checks.extend((f"sqlite/{table}", f"PRAGMA main.integrity_check({quote(table)})", [("ok",)])
                  for table in tables)
    checks.extend((f"foreign_keys/{table}", f"PRAGMA main.foreign_key_check({quote(table)})", [])
                  for table in tables if conn.execute(f"PRAGMA main.foreign_key_list({quote(table)})").fetchone())
    for label, statement, expected in checks:
        if label in checked_steps:
            continue
        progress(label)
        rows = conn.execute(statement).fetchmany(5)
        if rows != expected:
            raise RuntimeError(f"Candidate failed {label}: {rows}")
        checked_steps.append(label)
        save()


def verify(hybrid, candidate, *, check_hybrid=False, progress=lambda _: None, audit_path=None):
    counts = {}
    stamp = None
    audit = {}
    if audit_path is not None:
        stamp = {"files": verification_files(hybrid, candidate), "checkHybrid": check_hybrid}
        previous = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.is_file() else {}
        audit = previous if previous.get("inputs") == stamp else {"inputs": stamp, "tables": {}, "checks": []}
        counts = audit["tables"]

    def save():
        if audit_path is not None:
            if verification_files(hybrid, candidate) != stamp["files"]:
                raise RuntimeError("The SQLite verification inputs changed during the audit.")
            atomic_json(audit_path, audit)

    with closing(read_only(hybrid)) as source, closing(read_only(candidate)) as target:
        for connection in (source, target):
            connection.execute("PRAGMA cache_size=-524288")
        _views(source)
        canonical = {item for item in schema(source)
                     if item[2] not in HYBRID_TABLES and not item[1].startswith('hybrid_')}
        if canonical != schema(target):
            raise RuntimeError('Canonical schema differs')
        for kind, name, _, definition in sorted(canonical):
            if kind != 'table' or name in counts or audit.get("parityComplete"):
                continue
            progress(name)
            table = quote(name)
            identifiers = sorted((r[5], quote(r[1])) for r in target.execute(f'PRAGMA table_info({quote(name)})') if r[5])
            order = ORDERS.get(name) or ','.join(key for _, key in identifiers) or 'rowid'
            logical = f'SELECT * FROM {table} ORDER BY {order}'
            if name == 'player_states':
                direct = {'ea_player_id', 'display_name', 'team_ea_id'}
                fields = ','.join(f'{"o" if field in direct else "v"}.{field}' for field in FIELDS)
                joined = f'SELECT o.snapshot_id,{fields} FROM main.observations o LEFT JOIN main.versions v ON v.id=o.version_id'
                count, equal = _compare_rows(source.execute(f'{joined} ORDER BY o.rowid'),
                                             target.execute(f'SELECT * FROM {table} ORDER BY rowid'))
                if not equal:
                    count, equal = _compare_rows(source.execute(f'{joined} ORDER BY o.snapshot_id,o.ea_player_id'),
                                                 target.execute(logical))
            elif name == 'player_dynamic_states' or 'WITHOUT ROWID' in definition.upper():
                count, equal = _compare_rows(source.execute(logical), target.execute(logical))
            else:
                # The original copy generally preserves physical row order.
                # Exact row equality proves parity there; otherwise compare by key.
                physical = f'SELECT * FROM {table} ORDER BY rowid'
                count, equal = _compare_rows(source.execute(physical), target.execute(physical))
                if not equal:
                    count, equal = _compare_rows(source.execute(logical), target.execute(logical))
            if not equal:
                raise RuntimeError(f'Value or SQLite type differs in {name}, row {count + 1}')
            counts[name] = count
            save()
        if audit_path is not None:
            if audit.get("parityComplete"):
                progress("reusing_verified_parity")
            audit["parityComplete"] = True
            save()
            checked = source if check_hybrid else target
            checked.execute("PRAGMA cache_size=-2097152")
            checked.execute("PRAGMA mmap_size=8589934592")
            names = [r[0] for r in checked.execute(
                "SELECT name FROM main.sqlite_schema WHERE type='table' ORDER BY name")]
            _validate_sqlite(checked, names, progress, audit["checks"], save)
            return counts
        progress("integrity_check")
        checked = source if check_hybrid else target
        integrity = checked.execute('PRAGMA integrity_check').fetchall()
        if integrity != [('ok',)]:
            raise RuntimeError(f'Candidate failed the SQLite integrity check: {integrity[:5]}')
        progress("foreign_key_check")
        violation = checked.execute('PRAGMA foreign_key_check').fetchone()
        if violation is not None:
            raise RuntimeError(f'Candidate failed the foreign-key check: {violation}')
    return counts


def publish_control_report(database, *, before_result=lambda: None, force_refresh=False):
    with closing(database.connect()) as conn:
        career, cut, fixture = conn.execute('''SELECT s.career_id,s.id,f.fixture_id
            FROM snapshots s JOIN fixture_observations f ON f.snapshot_id=s.id
            WHERE f.is_completed=1 AND f.managed_team_involved=1
            ORDER BY s.import_sequence DESC,f.date DESC,f.fixture_id DESC LIMIT 1''').fetchone()
    generated = {"available": True, "cached": False, "model": "cycle8-control",
                 "report": {"summary": {"text": "Controle de reconciliação"}}}
    def controlled_inference(*args, **kwargs):
        before_result()
        return generated

    with patch('atlas.commission.get_commission_report', side_effect=controlled_inference):
        result = get_commission_report_for_database(database, career, cut, 'match', fixture_id=fixture,
                                                    _local_model='cycle8-control', force_refresh=force_refresh)
    if not result.get('available'):
        raise RuntimeError('Synthetic report did not publish through the Atlas writer')


def ingest_paired_capture(database, lab, predecessor, paired, match_export, hub_dir):
    validator = SnapshotValidator(SnapshotContract(CONTRACT))
    importer = HybridImporter(database, validator)
    before = importer.import_folder(Path(shutil.copytree(predecessor, lab / predecessor.name)))
    if before.status != 'imported':
        raise RuntimeError(f'Native predecessor did not import: {before.status}')

    token = match_export.name.removeprefix('FC26_MatchStats_')
    root = lab / 'MatchStats' / 'ready'
    root.mkdir(parents=True)
    shutil.copytree(match_export, root / match_export.name)
    receipts = root.parent / 'hub-results'
    receipts.mkdir()
    for name in (f'{token}.csv', f'{token}.season.csv'):
        shutil.copyfile(hub_dir / name, receipts / name)
    matchstats = MatchStatsImporter(database)
    with patch.object(matchstats, 'roots', return_value=[root]):
        results = matchstats.scan_once()
        with closing(database.connect()) as conn:
            initial = conn.execute('SELECT linkage_method FROM match_stat_exports WHERE pipeline_capture_id=?',
                                   (token,)).fetchone()
        if not initial or initial[0] != 'hub_fixture_verified':
            raise RuntimeError('Hub proof did not link MatchStats to its predecessor')
        imported = importer.import_folder(Path(shutil.copytree(paired, lab / paired.name)))
        if imported.status != 'imported':
            raise RuntimeError(f'Native paired snapshot did not import: {imported.status}')
        matchstats.scan_once()
    if len(results) != 1 or results[0].status != 'imported':
        raise RuntimeError('Native MatchStats package did not import')
    dynamics = PlayerDynamicsService(database)
    dynamics.world.settings = SettingsService(database)
    dynamics.ensure_snapshot(imported.database_snapshot_id)
    with closing(database.connect()) as conn:
        linked = conn.execute('''SELECT snapshot_id,linkage_method,participant_rows,team_rows
            FROM match_stat_exports WHERE pipeline_capture_id=?''', (token,)).fetchone()
        if (not linked or linked['snapshot_id'] != imported.database_snapshot_id
                or linked['linkage_method'] != 'pipeline_capture_verified'
                or linked['participant_rows'] <= 0 or linked['team_rows'] != 2):
            raise RuntimeError('Native MatchStats package did not retain its paired identity')
        season = conn.execute('SELECT rows_json FROM hub_season_stat_batches WHERE capture_id=?', (token,)).fetchone()
        if not season:
            raise RuntimeError('Native official season statistics did not import')
        return {'capture_id': token, 'predecessor': before.database_snapshot_id, 'scope': dict(linked),
                'official_season_rows': len(json.loads(season[0]))}


def run(origin, lab, package, paired_inputs=()):
    artifact_root = Path(__file__).resolve().parents[1] / 'artifacts' / 'atlas-cycle8-2026-12-10'
    if lab.parent != artifact_root:
        raise ValueError('Use a new directory within the dedicated Cycle 8 artifacts directory')
    lab.mkdir(exist_ok=False)
    private_package = lab / package.name
    shutil.copytree(package, private_package)
    hybrid = lab / 'hybrid.sqlite3'
    candidate = lab / 'candidate.sqlite3'
    selected = lab / 'selected-a.sqlite3'
    copy_database(origin, hybrid)
    running = HybridDatabase(hybrid)
    paired_capture = ingest_paired_capture(running, lab, *paired_inputs) if paired_inputs else None
    publish_control_report(running)
    reopened = HybridDatabase(hybrid)
    with closing(reopened.connect()) as reader:
        reader.execute('BEGIN')
        count = reader.execute('SELECT count(*) FROM player_states').fetchone()[0]
        epoch = reader.execute('SELECT epoch FROM hybrid_writes').fetchone()[0]
        if epoch <= 0:
            raise RuntimeError('Missing committed hybrid writes in the retained source')
        copy_database(hybrid, candidate)
        try:
            materialize(candidate, fail=True)
        except InjectedFailure:
            with closing(read_only(candidate)) as interrupted:
                if interrupted.execute('SELECT count(*) FROM main.player_states').fetchone()[0] != 0:
                    raise RuntimeError('Interrupted conversion leaked partially committed rows')
        else:
            raise RuntimeError('Checkpoint did not inject a failure')
        materialize(candidate)
        counts = verify(hybrid, candidate)
        if reader.execute('SELECT count(*) FROM player_states').fetchone()[0] != count:
            raise RuntimeError('Existing reader changed during reconciliation')
        regular = Database(candidate)
        settings = SettingsService(regular)._read_global_payload(migrate=False)
        with closing(regular.connect()) as conn:
            receipts = Publication._verify_receipts(conn, settings)
    # The lab selects a different path after proof, while the Cycle 6 rollback
    # stays guarded. No in-place replacement or cross-process cutover occurs.
    candidate.rename(selected)
    restored = Database(selected)
    validator = SnapshotValidator(SnapshotContract(CONTRACT))
    imported = SnapshotImporter(restored, validator).import_folder(private_package)
    if imported.status != 'imported':
        raise RuntimeError(f'Expected a new native cut after reopening A: {imported.status}')
    with closing(restored.connect()) as conn:
        after = conn.execute('SELECT count(*) FROM snapshots').fetchone()[0]
        control_reports = conn.execute('SELECT count(*) FROM technical_commission_report_cache').fetchone()[0]
        fk = conn.execute('PRAGMA foreign_key_check').fetchone()
    if after != counts['snapshots'] + 1 or control_reports != 1 or fk is not None:
        raise RuntimeError('New import did not preserve prior cuts and the control report')
    evidence = {'tables': counts, 'receipts_verified': receipts, 'epoch_observed': epoch,
                'reader_rows': count, 'interrupted_transaction_rolled_back': True,
                'native_snapshot_after_reopen': imported.database_snapshot_id, 'snapshots_after_reopen': after,
                'synthetic_reports_after_reopen': control_reports, 'native_paired_capture': paired_capture}
    (lab / 'reconciliation.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('origin', 'lab', 'package'):
        parser.add_argument('--' + option, type=Path, required=True)
    for option in ('predecessor', 'paired', 'match-export', 'hub-dir'):
        parser.add_argument('--' + option, type=Path)
    args = parser.parse_args()
    paired_inputs = (args.predecessor, args.paired, args.match_export, args.hub_dir)
    if any(paired_inputs) and not all(paired_inputs):
        parser.error('--predecessor, --paired, --match-export and --hub-dir must be supplied together')
    lab = args.lab.resolve()
    with patch.dict(os.environ, LOCALAPPDATA=str(lab / 'local'), USERPROFILE=str(lab / 'user')):
        run(args.origin.resolve(strict=True), lab, args.package.resolve(strict=True),
            tuple(path.resolve(strict=True) for path in paired_inputs if path))
