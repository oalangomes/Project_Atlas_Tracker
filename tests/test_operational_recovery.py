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
import zipfile
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.db import ClosingConnection, Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotValidationError, ValidatedSnapshot, SnapshotValidator
from atlas.match_stats_importer import matchstats_content_hash, PARTICIPANTS_FILE, TEAMS_FILE, SUMMARY_FILE
from atlas.llm_credentials import initialize_storage, update_config, public_config
from atlas.server_http import ApiHandler


class OperationalRecoveryTests(unittest.TestCase):
    def test_reset_removes_all_tasks_of_removed_replay_jobs_even_at_retained_snapshots(self):
        from atlas.commission import REPORT_VERSION, _ensure_replay_schema
        with self.db.transaction() as conn:
            _ensure_replay_schema(conn)
            fixture=conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,'replay-reset',10,20)",
                                 (self.a1.career_id,)).lastrowid
            for job,career,parent,child in (
                ('removed',self.a1.career_id,self.a2.database_snapshot_id,self.a1.database_snapshot_id),
                ('kept',self.a1.career_id,self.a1.database_snapshot_id,self.a1.database_snapshot_id),
                ('other',self.b1.career_id,self.b1.database_snapshot_id,self.b1.database_snapshot_id)):
                conn.execute("""INSERT INTO technical_commission_replay_runs
                    (job_id,career_id,season_index,snapshot_id,model,language,report_version,status,total_tasks)
                    VALUES(?,?,1,?,'unit','pt-BR',?,'queued',1)""",(job,career,parent,REPORT_VERSION))
                conn.execute("""INSERT INTO technical_commission_replay_tasks
                    (job_id,sequence,snapshot_id,import_sequence,season_index,event_date,fixture_id,stage,mode,label)
                    VALUES(?,1,?,1,1,'2026-01-01',?,'match','match','controlled')""",(job,child,fixture))
            kept_runs=[tuple(row) for row in conn.execute("SELECT * FROM technical_commission_replay_runs WHERE job_id<>'removed' ORDER BY job_id")]
            kept_tasks=[tuple(row) for row in conn.execute("SELECT * FROM technical_commission_replay_tasks WHERE job_id<>'removed' ORDER BY job_id")]
        result=CareerResetService(self.db).reset_to_snapshot(self.a1.career_id,self.a1.database_snapshot_id)
        self.assertTrue(result['ok'])
        with self.db.connect() as conn:
            self.assertIsNotNone(conn.execute('SELECT 1 FROM snapshots WHERE id=?',(self.a1.database_snapshot_id,)).fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM technical_commission_replay_runs WHERE job_id='removed'").fetchone())
            self.assertIsNone(conn.execute("SELECT 1 FROM technical_commission_replay_tasks WHERE job_id='removed'").fetchone())
            self.assertEqual([tuple(row) for row in conn.execute('SELECT * FROM technical_commission_replay_runs ORDER BY job_id')],kept_runs)
            self.assertEqual([tuple(row) for row in conn.execute('SELECT * FROM technical_commission_replay_tasks ORDER BY job_id')],kept_tasks)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')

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
        registry = self.db.path.parent / 'workspaces.json'
        registry.write_text(json.dumps({'workspaces':[{'id':'main','dataDir':'.'}]}), encoding='utf-8')
        registry_path = patch('atlas.raw_package_usage.workspace_registry_path', return_value=registry)
        registry_path.start()
        self.addCleanup(registry_path.stop)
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

    def raw_snapshot_identity(self, folder, external_id='raw-packet'):
        files={p.name:{} for p in folder.iterdir() if p.is_file() and p.name!='manifest.json'}
        (folder/'manifest.json').write_text(json.dumps({'snapshotId':external_id,
            'files':[{'name':name} for name in files]}),encoding='utf-8')
        return {'content_hash':SnapshotValidator._content_hash(folder,files), 'external_snapshot_id':external_id}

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

    def test_failed_full_backup_never_appears_in_the_backup_list(self):
        previous = self.db.create_backup('completed')
        expected = self.facts(previous)
        real_connect = sqlite3.connect

        class InterruptedBackup(sqlite3.Connection):
            def backup(connection, target, *args, **kwargs):
                target.execute('CREATE TABLE partial_copy(id INTEGER)')
                self.assertEqual([row['name'] for row in self.db.list_backups()], [previous.name])
                raise sqlite3.OperationalError('interrupted backup')

        def connect(path, *args, **kwargs):
            if path == self.db.path:
                kwargs['factory'] = InterruptedBackup
            return real_connect(path, *args, **kwargs)

        with patch('atlas.db.sqlite3.connect', side_effect=connect):
            with self.assertRaisesRegex(sqlite3.OperationalError, 'interrupted backup'):
                self.db.create_backup('interrupted')
        self.assertEqual(list(self.db.backup_dir().iterdir()), [previous])
        self.assertEqual(self.facts(previous), expected)

    def test_full_backup_publishes_a_consistent_pair_during_an_external_wal_commit(self):
        real_connect = sqlite3.connect
        committed = threading.Event()

        class InterleavedCopy(sqlite3.Connection):
            def backup(connection, target, *args, **kwargs):
                def progress(state, remaining, total):
                    if committed.is_set():
                        return
                    self.assertEqual(self.db.list_backups(), [])
                    # A separate SQLite writer does not share the Atlas Python lock.
                    with real_connect(self.db.path, timeout=3, factory=ClosingConnection) as other:
                        other.executemany("INSERT INTO app_meta VALUES(?,?)",
                                          (("concurrent_a", "new"), ("concurrent_b", "new")))
                    committed.set()
                return super().backup(target, pages=2, progress=progress)

        def connect(path, *args, **kwargs):
            if path == self.db.path:
                kwargs["factory"] = InterleavedCopy
            return real_connect(path, *args, **kwargs)

        with patch("atlas.db.sqlite3.connect", side_effect=connect):
            backup = self.db.create_backup("concurrent_external_writer")
        self.assertTrue(committed.is_set())
        with real_connect(backup, factory=ClosingConnection) as restored:
            self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            count = restored.execute("SELECT COUNT(*) FROM app_meta WHERE key GLOB 'concurrent_?'").fetchone()[0]
            self.assertIn(count, (0, 2))
        self.assertEqual([row["name"] for row in self.db.list_backups()], [backup.name])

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

    def test_reset_serializes_config_updates_and_get_that_can_migrate_credentials(self):
        with self.db.connect() as conn:
            initialize_storage(conn)
            update_config(conn,{'model':'controlled-before'})
        for method in ('POST','GET'):
            with self.subTest(method=method):
                reset = CareerResetService(self.db)
                mutate, guard = reset._mutate_copy, self.db.write_guard
                entered, release, attempted, completed = (threading.Event() for _ in range(4))
                errors, responses = [], []
                handler = object.__new__(ApiHandler)
                handler.server = SimpleNamespace(state=SimpleNamespace(database=self.db))
                handler._json = lambda value,*args: responses.append(value)

                def hold(*args,**kwargs):
                    entered.set()
                    if not release.wait(10):
                        raise TimeoutError('reset barrier')
                    return mutate(*args,**kwargs)

                @contextmanager
                def observed_guard():
                    if threading.current_thread().name == 'ops02-config':
                        attempted.set()
                    with guard():
                        yield

                def run_reset():
                    try:
                        reset.reset_to_snapshot(self.a1.career_id,self.a1.database_snapshot_id)
                    except Exception as exc:
                        errors.append(exc)

                def run_config():
                    try:
                        if method == 'POST':
                            handler._api_post('/api/llm/config',{'model':'controlled-after'})
                        else:
                            handler._api_get('/api/llm/config',{})
                        completed.set()
                    except Exception as exc:
                        errors.append(exc)

                with patch.object(reset,'_mutate_copy',side_effect=hold), \
                     patch.object(self.db,'write_guard',side_effect=observed_guard):
                    reset_thread = threading.Thread(target=run_reset,daemon=True)
                    config_thread = threading.Thread(target=run_config,name='ops02-config',daemon=True)
                    reset_thread.start()
                    try:
                        self.assertTrue(entered.wait(10))
                        config_thread.start()
                        self.assertTrue(attempted.wait(10))
                        self.assertFalse(completed.is_set())
                    finally:
                        release.set()
                        reset_thread.join(10)
                        if config_thread.ident is not None:
                            config_thread.join(10)
                    self.assertFalse(reset_thread.is_alive())
                    self.assertFalse(config_thread.is_alive())
                self.assertEqual(errors,[])
                self.assertTrue(completed.is_set())
                self.assertEqual(responses[0]['model'],'controlled-after')
                with self.db.connect() as conn:
                    self.assertEqual(public_config(conn)['model'],'controlled-after')
                    self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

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
        identity=self.raw_snapshot_identity(local)
        with patch('atlas.career_reset.read_snapshot_root', return_value=configured):
            result = CareerResetService(self.db)._handle_raw_files(career_id=1,
                later_snapshots=[{'source_path': str(external), **identity}], removed_match_exports=[],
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

    def test_same_name_different_snapshot_content_is_preserved_for_archive_and_delete(self):
        configured=self.root/'shared'/'Snapshots'
        local=configured/'imported'/'1'/'same-name'
        local.mkdir(parents=True)
        (local/'players.csv').write_text('player_id\n999\n',encoding='utf-8')
        (local/'manifest.json').write_text(json.dumps({'snapshotId':'expected','files':[{'name':'players.csv'}]}),encoding='utf-8')
        before={p.name:p.read_bytes() for p in local.iterdir()}
        for delete in (False,True):
            with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
                result=CareerResetService(self.db)._handle_raw_files(career_id=1,
                    later_snapshots=[{'source_path':str(self.root/'missing'/'same-name'),
                        'content_hash':'0'*64,'external_snapshot_id':'expected'}],
                    removed_match_exports=[],removed_pulses=[],delete_raw_files=delete)
            self.assertTrue(local.is_dir())
            self.assertEqual({p.name:p.read_bytes() for p in local.iterdir()},before)
            self.assertEqual(result['rawFilesMoved']+result['rawFilesDeleted'],0)
            self.assertTrue(result['rawFileWarnings'])

    def test_hash_and_snapshot_id_are_both_required_before_raw_removal(self):
        configured=self.root/'shared'/'Snapshots'
        local=configured/'ready'/'packet';local.mkdir(parents=True)
        (local/'players.csv').write_text('player_id\n7\n',encoding='utf-8')
        identity=self.raw_snapshot_identity(local)
        before={p.name:p.read_bytes() for p in local.iterdir()}
        for changed in ({'content_hash':None},{'external_snapshot_id':'other'},{'content_hash':'f'*64}):
            with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
                result=CareerResetService(self.db)._handle_raw_files(career_id=1,
                    later_snapshots=[{'source_path':str(local),**identity,**changed}],
                    removed_match_exports=[],removed_pulses=[],delete_raw_files=True)
            self.assertEqual(result['rawFilesDeleted'],0)
            self.assertEqual({p.name:p.read_bytes() for p in local.iterdir()},before)
            self.assertTrue(result['rawFileWarnings'])

    def test_mismatching_first_candidate_does_not_hide_a_matching_local_copy(self):
        configured=self.root/'shared'/'Snapshots'
        wrong=configured/'ready'/'packet';right=configured/'imported'/'1'/'packet'
        for folder,value in ((wrong,'wrong'),(right,'correct')):
            folder.mkdir(parents=True);(folder/'marker').write_text(value,encoding='utf-8')
        self.raw_snapshot_identity(wrong)
        identity=self.raw_snapshot_identity(right)
        with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
            result=CareerResetService(self.db)._handle_raw_files(career_id=1,
                later_snapshots=[{'source_path':str(wrong),**identity}],
                removed_match_exports=[],removed_pulses=[],delete_raw_files=False)
        self.assertEqual(result['rawFilesMoved'],1)
        self.assertEqual((wrong/'marker').read_text(),'wrong')
        self.assertFalse(right.exists())
        self.assertEqual((Path(result['resetArchive'])/'Snapshots'/'packet'/'marker').read_text(),'correct')

    def test_snapshot_file_list_cannot_read_outside_package_during_identity_check(self):
        local=self.root/'packet';local.mkdir()
        for name in ('../private.csv','C:\\private.csv','nested/file.csv','nested\\file.csv'):
            (local/'manifest.json').write_text(json.dumps({'snapshotId':'packet','files':[{'name':name}]}),encoding='utf-8')
            with patch.object(SnapshotValidator,'_content_hash',side_effect=AssertionError('No external read')):
                error=CareerResetService._raw_identity_error('Snapshots',{'external_snapshot_id':'packet','content_hash':'0'*64},local)
            self.assertEqual(error,'unsafe or ambiguous snapshot file list')

    def test_matchstats_directory_and_zip_use_the_importers_byte_identity(self):
        configured=self.root/'shared'/'Snapshots';configured.mkdir(parents=True)
        match_root=configured.parent/'MatchStats'/'ready';match_root.mkdir(parents=True)
        files={name:f'field\n{number}\n'.encode() for number,name in enumerate((PARTICIPANTS_FILE,TEAMS_FILE,SUMMARY_FILE))}
        digest=matchstats_content_hash(files)
        for zipped in (False,True):
            local=match_root/('packet.zip' if zipped else 'packet')
            if zipped:
                with zipfile.ZipFile(local,'w') as archive:
                    for name,data in files.items():archive.writestr('export/'+name,data)
            else:
                local.mkdir()
                for name,data in files.items():(local/name).write_bytes(data)
            with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
                service=CareerResetService(self.db)
                result=service._handle_raw_files(career_id=1,later_snapshots=[],removed_pulses=[],
                    removed_match_exports=[{'source_path':str(local),'content_hash':'0'*64}],delete_raw_files=True)
                self.assertEqual(result['rawFilesDeleted'],0);self.assertTrue(local.exists())
                result=service._handle_raw_files(career_id=1,later_snapshots=[],removed_pulses=[],
                    removed_match_exports=[{'source_path':str(local),'content_hash':digest}],delete_raw_files=True)
            self.assertEqual(result['rawFilesDeleted'],1);self.assertFalse(local.exists())

    def test_unverifiable_legacy_family_is_preserved_inside_shared_root(self):
        configured=self.root/'shared'/'Snapshots';configured.mkdir(parents=True)
        local=configured.parent/'legacy-pulse';local.write_text('captured bytes',encoding='utf-8')
        with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
            result=CareerResetService(self.db)._handle_raw_files(career_id=1,later_snapshots=[],removed_match_exports=[],
                removed_pulses=[{'source_path':str(local),'content_hash':hashlib.sha256(local.read_bytes()).hexdigest()}],
                delete_raw_files=True)
        self.assertEqual(result['rawFilesDeleted'],0)
        self.assertEqual(local.read_text(),'captured bytes')
        self.assertTrue(any('verification unavailable' in warning for warning in result['rawFileWarnings']))

    def test_malformed_snapshot_manifest_preserves_files_and_returns_a_warning(self):
        configured=self.root/'shared'/'Snapshots'
        local=configured/'ready'/'packet';local.mkdir(parents=True)
        for payload in ('[]','null','42','{invalid'):
            with self.subTest(payload=payload):
                (local/'manifest.json').write_text(payload,encoding='utf-8')
                with patch('atlas.career_reset.read_snapshot_root',return_value=configured):
                    result=CareerResetService(self.db)._handle_raw_files(career_id=1,
                        later_snapshots=[{'source_path':str(local),'external_snapshot_id':'packet','content_hash':'0'*64}],
                        removed_match_exports=[],removed_pulses=[],delete_raw_files=True)
                self.assertEqual(result['rawFilesDeleted'],0)
                self.assertEqual((local/'manifest.json').read_text(),payload)
                self.assertTrue(result['rawFileWarnings'])

    def test_insufficient_disk_is_rejected_before_backup_or_mutation(self):
        original, packages = self.facts(), self.packages()
        with self.db.connect() as conn:
            pages = conn.execute("PRAGMA page_count").fetchone()[0]
            page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        required = pages * page_size * 3 + 1024**3
        for free in (0, required - 1):
            with self.subTest(free=free), \
                 patch('atlas.career_reset.shutil.disk_usage', return_value=SimpleNamespace(free=free)), \
                 patch.object(self.db, 'create_backup', side_effect=AssertionError('No backup without capacity')):
                with self.assertRaisesRegex(RuntimeError, f"Estimated requirement: {required:,} bytes"):
                    CareerResetService(self.db).reset_to_snapshot(self.a1.career_id, self.a1.database_snapshot_id)
        self.assertEqual(self.facts(), original)
        self.assertEqual(self.packages(), packages)
