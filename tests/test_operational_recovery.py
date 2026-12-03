"""Real SQLite/import/reset paths on disposable, synthetic snapshot packages."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.db import ClosingConnection, Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotValidationError, ValidatedSnapshot


class OperationalRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='atlas-ops02-')
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.db = Database(self.root / 'workspace' / 'atlas_tracker.sqlite3')
        self.importer = SnapshotImporter(self.db, None)  # Exercise the stage after validation.
        self.active = patch('atlas.importer.active_workspace_database_path', return_value=self.root / 'other.sqlite3')
        self.active.start()
        self.addCleanup(self.active.stop)
        self.raw_root = patch('atlas.career_reset.read_snapshot_root', return_value=None)
        self.raw_root.start()
        self.addCleanup(self.raw_root.stop)
        self.a1 = self.load(self.package('a', 1))
        self.a2 = self.load(self.package('a', 2))
        self.b1 = self.load(self.package('b', 1))

    def package(self, career, day, *, invalid=False):
        folder = self.root / 'packages' / f'{career}-{day}'
        folder.mkdir(parents=True)
        (folder / 'teams.csv').write_text('team_id,team_name,overall\n10,Club,70\n', encoding='utf-8')
        name = '' if invalid else f'Player {career}'
        (folder / 'players.csv').write_text(f'player_id,display_name,team_id,overall\n7,{name},10,{day + 60}\n', encoding='utf-8')
        (folder / 'rosters.csv').write_text('player_id,team_id,primary_position\n7,10,CM\n', encoding='utf-8')
        manifest = {'snapshotId': f'{career}-{day}', 'schemaVersion': '1.2.0', 'career': {
            'fingerprintCandidate': career, 'managerDisplayName': career, 'initialTeamId': 10,
            'initialTeamName': 'Club', 'managedTeamId': 10, 'managedTeamName': 'Club',
            'careerDate': f'2026-01-{day:02}', 'careerDateSort': 20260100 + day},
            'ordering': {'seasonIndex': 1, 'careerDateSort': 20260100 + day,
                         'exportedAtUtc': f'2026-01-{day:02}T12:00:00Z'}, 'files': []}
        (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        return ValidatedSnapshot(folder, manifest, f'content-{career}-{day}')

    def load(self, package):
        result = self.importer.import_validated(package, root=None, move_after=False)
        self.assertEqual(result.status, 'imported')
        return result

    def facts(self, path=None):
        conn = sqlite3.connect(path or self.db.path)
        try:
            return list(conn.iterdump())
        finally:
            conn.close()

    def packages(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (self.root / 'packages').rglob('*') if p.is_file()}

    def test_backup_and_restore_include_committed_wal_while_a_reader_holds_an_older_cut(self):
        packages = self.packages()
        with self.db.connect() as reader:
            reader.execute('BEGIN')
            self.assertEqual(reader.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0], 3)
            self.load(self.package('a', 3))
            self.assertGreater(Path(str(self.db.path) + '-wal').stat().st_size, 0)
            self.assertEqual(reader.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0], 3)
            backup = self.db.create_backup('ops02_wal')
            expected = self.facts()
            restored = self.root / 'restored.sqlite3'
            CareerResetService._copy_database(backup, restored)
            self.assertEqual(self.facts(backup), expected)
            self.assertEqual(self.facts(restored), expected)
            with sqlite3.connect(restored, factory=ClosingConnection) as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0], 4)
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.assertTrue(all(self.packages()[k] == v for k, v in packages.items()))

    def test_import_failure_rolls_back_partial_snapshot_entities_and_states(self):
        package = self.package('new-career', 3, invalid=True)
        original, packages = self.facts(), self.packages()
        with self.assertRaisesRegex(SnapshotValidationError, 'Player without a valid ID or name'):
            self.importer.import_validated(package, root=None, move_after=False)
        self.assertEqual(self.facts(), original)
        self.assertEqual(self.packages(), packages)

    def test_reset_failure_in_mutated_copy_preserves_live_database_and_packages(self):
        reset = CareerResetService(self.db)
        mutate = reset._mutate_copy
        original, packages = self.facts(), self.packages()
        def fail_after_mutation(*args, **kwargs):
            mutate(*args, **kwargs)
            raise RuntimeError('injected validation failure')
        with patch.object(reset, '_mutate_copy', side_effect=fail_after_mutation):
            with self.assertRaisesRegex(RuntimeError, 'injected validation failure'):
                reset.reset_to_snapshot(self.a1.career_id, self.a1.database_snapshot_id)
        self.assertEqual(self.facts(), original)
        self.assertEqual(self.packages(), packages)
        backups = list(self.db.backup_dir().glob('atlas_core_*.sqlite3'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(self.facts(backups[0]), original)

    def test_reset_serializes_concurrent_import_without_losing_the_new_commit(self):
        package = self.package('a', 3)
        packages = self.packages()
        reset = CareerResetService(self.db)
        mutate, guard = reset._mutate_copy, self.db.write_guard
        entered, release, writer_attempted, imported = (threading.Event() for _ in range(4))
        errors, results = [], {}
        def hold_copy(*args, **kwargs):
            entered.set()
            if not release.wait(10):
                raise TimeoutError('reset barrier')
            return mutate(*args, **kwargs)
        @contextmanager
        def observed_guard():
            if threading.current_thread().name == 'ops02-import':
                writer_attempted.set()
            with guard():
                yield
        def run_reset():
            try:
                results['reset'] = reset.reset_to_snapshot(self.a1.career_id, self.a1.database_snapshot_id)
            except Exception as exc:
                errors.append(exc)
        def run_import():
            try:
                results['import'] = self.load(package)
                imported.set()
            except Exception as exc:
                errors.append(exc)
        with patch.object(reset, '_mutate_copy', side_effect=hold_copy), \
             patch.object(self.db, 'write_guard', side_effect=observed_guard):
            reset_thread = threading.Thread(target=run_reset, daemon=True)
            import_thread = threading.Thread(target=run_import, name='ops02-import', daemon=True)
            reset_thread.start()
            try:
                self.assertTrue(entered.wait(10))
                import_thread.start()
                self.assertTrue(writer_attempted.wait(10))
                self.assertFalse(imported.is_set())
            finally:
                release.set()
                reset_thread.join(10)
                if import_thread.ident is not None:
                    import_thread.join(10)
            self.assertFalse(reset_thread.is_alive())
            self.assertFalse(import_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(results['reset']['removedSnapshots'], 1)
        with self.db.connect() as conn:
            self.assertEqual([tuple(row) for row in conn.execute(
                'SELECT external_snapshot_id,import_sequence FROM snapshots WHERE career_id=? ORDER BY import_sequence',
                (self.a1.career_id,))], [('a-1', 1), ('a-3', 2)])
            self.assertEqual(conn.execute('SELECT external_snapshot_id FROM snapshots WHERE career_id=?',
                                         (self.b1.career_id,)).fetchone()[0], 'b-1')
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
            with self.assertRaisesRegex(sqlite3.IntegrityError, 'immutable'):
                conn.execute('DELETE FROM player_states')
        self.assertEqual(self.packages(), packages)

    def test_raw_files_outside_configured_export_root_are_preserved(self):
        source = self.root / 'original-workspace' / 'package'
        source.mkdir(parents=True)
        (source / 'marker.txt').write_text('preserve original', encoding='utf-8')
        configured = self.root / 'copy-export' / 'Snapshots'
        configured.mkdir(parents=True)
        traversal = configured / '..' / '..' / 'original-workspace' / 'package'
        for delete in (False, True):
            with patch('atlas.career_reset.read_snapshot_root', return_value=configured):
                result = CareerResetService(self.db)._handle_raw_files(career_id=1,
                    later_snapshots=[{'source_path': str(traversal)}],
                    removed_match_exports=[{'source_path': str(source)}],
                    removed_pulses=[{'source_path': str(source)}], delete_raw_files=delete)
            self.assertTrue(source.exists())
            self.assertEqual((source / 'marker.txt').read_text(encoding='utf-8'), 'preserve original')
            self.assertEqual(result['rawFilesMoved'], 0)
            self.assertEqual(result['rawFilesDeleted'], 0)
            self.assertTrue(result['rawFileWarnings'])
            self.assertEqual(len(result['rawFileWarnings']), 3)
        with patch('atlas.career_reset.read_snapshot_root', return_value=configured):
            result = CareerResetService(self.db)._handle_raw_files(career_id=1,
                later_snapshots=[{'source_path': str(configured)}], removed_match_exports=[],
                removed_pulses=[], delete_raw_files=True)
        self.assertTrue(configured.is_dir())
        self.assertEqual(result['rawFilesDeleted'], 0)
        self.assertIn('export root itself', result['rawFileWarnings'][0])

    def test_raw_file_fallback_archives_local_copy_and_preserves_external_original(self):
        external = self.root / 'original' / 'package'
        external.mkdir(parents=True)
        (external / 'marker').write_text('original', encoding='utf-8')
        configured = self.root / 'copy-export' / 'Snapshots'
        local = configured / 'imported' / '1' / 'package'
        local.mkdir(parents=True)
        (local / 'marker').write_text('local', encoding='utf-8')
        with patch('atlas.career_reset.read_snapshot_root', return_value=configured):
            result = CareerResetService(self.db)._handle_raw_files(career_id=1,
                later_snapshots=[{'source_path': str(external)}], removed_match_exports=[],
                removed_pulses=[], delete_raw_files=False)
        self.assertEqual(result['rawFilesMoved'], 1)
        self.assertEqual((external / 'marker').read_text(encoding='utf-8'), 'original')
        self.assertFalse(local.exists())
        archive = Path(result['resetArchive']) / 'Snapshots' / 'package' / 'marker'
        self.assertEqual(archive.read_text(encoding='utf-8'), 'local')

    def test_wrong_career_snapshot_is_rejected_before_backup_or_mutation(self):
        original = self.facts()
        with patch.object(self.db, 'create_backup', side_effect=AssertionError('No backup for invalid target')):
            with self.assertRaisesRegex(ValueError, 'does not belong'):
                CareerResetService(self.db).reset_to_snapshot(self.a1.career_id, self.b1.database_snapshot_id)
        self.assertEqual(self.facts(), original)

    def test_insufficient_disk_is_rejected_before_backup_or_mutation(self):
        original, packages = self.facts(), self.packages()
        with patch('atlas.career_reset.shutil.disk_usage', return_value=SimpleNamespace(free=0)), \
             patch.object(self.db, 'create_backup', side_effect=AssertionError('No backup without capacity')):
            with self.assertRaisesRegex(RuntimeError, 'Not enough free disk space'):
                CareerResetService(self.db).reset_to_snapshot(self.a1.career_id, self.a1.database_snapshot_id)
        self.assertEqual(self.facts(), original)
        self.assertEqual(self.packages(), packages)
