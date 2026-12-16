"""Reset cannot dispose of a package used by another workspace."""
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotValidator, ValidatedSnapshot
from atlas.raw_package_usage import RawPackageUsage
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database
from scripts.atlas_cycle9_authority import Authority
from tests import test_operational_recovery as fixtures


class SharedRawPackagesTests(unittest.TestCase):
    def setUp(self):
        self.h = fixtures.OperationalRecoveryTests()
        self.h.setUp()
        self.addCleanup(self.h.doCleanups)
        self.root = self.h.root
        self.export = self.root / 'shared' / 'Snapshots'
        self.registry = self.h.db.path.parent / 'workspaces.json'
        self.other_path = self.h.db.path.parent / 'workspaces' / 'ws_aaaaaaaaaaaa' / 'atlas_tracker.sqlite3'
        self.first, _ = self.load_real_identity(1)
        self.second, self.package = self.load_real_identity(2)

    def load_real_identity(self, day):
        original = self.h.package('shared', day)
        folder = self.export / 'imported' / '1' / original.path.name
        shutil.copytree(original.path, folder)
        manifest = dict(original.manifest)
        files = {p.name:{} for p in folder.iterdir() if p.is_file() and p.name != 'manifest.json'}
        manifest['files'] = [{'name':name} for name in files]
        (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        packet = ValidatedSnapshot(folder, manifest, SnapshotValidator._content_hash(folder,files))
        return self.h.load(packet), packet

    def register_other(self, root=None, **changes):
        record = dict(id='ws_aaaaaaaaaaaa',dataDir='workspaces/ws_aaaaaaaaaaaa',
                      snapshotRoot=str(root or self.export),archived=True)
        record.update(changes)
        self.registry.write_text(json.dumps({'workspaces':[
            {'id':'main','dataDir':'.','snapshotRoot':str(self.export)},record]}), encoding='utf-8')

    def clone(self):
        self.other_path.parent.mkdir(parents=True)
        CareerResetService._copy_database(self.h.db.path,self.other_path)
        self.register_other()

    def publish_other_hybrid(self):
        self.other_path.parent.mkdir(parents=True)
        legacy = Database(self.other_path)
        self.register_other()
        profile = self.other_path.parent
        workspace_id = profile.name
        authority = Authority(profile)
        initial = authority.initialize(legacy.path, workspace_id=workspace_id)
        hybrid = install_database(profile / 'atlas_storage_v2.sqlite3')
        published = authority.switch(initial, lambda _: hybrid.path)
        (profile / 'storage-authority.json').write_text(json.dumps(
            {'workspaceId': workspace_id, 'directory': str(profile)},
        ), encoding='utf-8')
        legacy.path.rename(self.root / 'retired.sqlite3')
        return authority.database(published)

    def reset(self, delete=False):
        with patch('atlas.career_reset.read_snapshot_root',return_value=self.export):
            return CareerResetService(self.h.db).reset_to_snapshot(
                self.first.career_id,self.first.database_snapshot_id,delete_raw_files=delete)

    def row(self):
        with self.h.db.connect() as conn:
            return dict(conn.execute('SELECT * FROM snapshots WHERE id=?',
                                     (self.second.database_snapshot_id,)).fetchone())

    def test_reset_preserves_shared_snapshot_and_archived_workspace_for_archive_and_delete(self):
        self.clone()
        other_before = self.h.facts(self.other_path)
        files_before = {p.name:p.read_bytes() for p in self.package.path.iterdir()}
        row = self.row()
        result = self.reset()
        self.assertEqual(result['removedSnapshots'],1)
        self.assertEqual((result['rawFilesMoved'],result['rawFilesDeleted']),(0,0))
        self.assertTrue(any('ws_aaaaaaaaaaaa' in warning for warning in result['rawFileWarnings']))
        with self.h.db.connect() as conn:
            self.assertIsNone(conn.execute('SELECT id FROM snapshots WHERE id=?',
                                           (self.second.database_snapshot_id,)).fetchone())
        with patch('atlas.career_reset.read_snapshot_root',return_value=self.export):
            deleted = CareerResetService(self.h.db)._handle_raw_files(career_id=self.first.career_id,
                later_snapshots=[row],removed_match_exports=[],removed_pulses=[],delete_raw_files=True)
        self.assertEqual(deleted['rawFilesDeleted'],0)
        self.assertEqual({p.name:p.read_bytes() for p in self.package.path.iterdir()},files_before)
        self.assertEqual(self.h.facts(self.other_path),other_before)
        self.assertFalse((self.export.parent / 'ResetArchive').exists())

    def test_identical_bytes_in_a_private_copy_do_not_claim_the_current_physical_package(self):
        private = self.root / 'other-export' / 'Snapshots'
        copied = private / 'imported' / '1' / self.package.path.name
        shutil.copytree(self.package.path,copied)
        other = Database(self.other_path)
        SnapshotImporter(other,None).import_validated(
            ValidatedSnapshot(copied,self.package.manifest,self.package.content_hash),root=None,move_after=False)
        self.register_other(private)
        before = self.h.facts(self.other_path)
        result = self.reset()
        self.assertEqual(result['rawFilesMoved'],1)
        self.assertFalse(self.package.path.exists())
        self.assertTrue(copied.is_dir())
        self.assertEqual(self.h.facts(self.other_path),before)

    def test_unreadable_other_database_preserves_raw_files_without_cancelling_database_reset(self):
        self.clone()
        self.other_path.write_bytes(b'not a database')
        result = self.reset(delete=True)
        self.assertEqual(result['removedSnapshots'],1)
        self.assertEqual(result['rawFilesDeleted'],0)
        self.assertTrue(self.package.path.is_dir())
        self.assertTrue(any('could not be verified' in warning for warning in result['rawFileWarnings']))

    def test_retired_a_does_not_block_archiving_an_unreferenced_export(self):
        self.publish_other_hybrid()
        result = self.reset()
        self.assertEqual(result['rawFilesMoved'], 1)
        self.assertFalse(self.package.path.exists())
        self.assertFalse(self.other_path.exists())

    def test_published_h_reference_protects_a_shared_export(self):
        database = self.publish_other_hybrid()
        with database.write_guard():
            HybridImporter(database, None).import_validated(self.package, root=None, move_after=False)

        result = self.reset(delete=True)
        self.assertEqual(result['rawFilesDeleted'], 0)
        self.assertTrue(self.package.path.is_dir())
        self.assertTrue(any('still referenced by ws_aaaaaaaaaaaa' in warning
                            for warning in result['rawFileWarnings']))

    def test_unreadable_binding_does_not_fall_back_to_retired_a(self):
        self.clone()
        binding = self.other_path.parent / 'storage-authority.json'
        binding.write_text('{invalid', encoding='utf-8')

        result = self.reset(delete=True)
        self.assertEqual(result['rawFilesDeleted'], 0)
        self.assertTrue(self.package.path.is_dir())
        self.assertTrue(any('could not be verified in ws_aaaaaaaaaaaa' in warning
                            for warning in result['rawFileWarnings']))

    def test_registry_failure_is_not_repaired_or_treated_as_exclusive_ownership(self):
        self.registry.write_text('{invalid',encoding='utf-8')
        before = self.registry.read_bytes()
        result = self.reset(delete=True)
        self.assertEqual(result['removedSnapshots'],1)
        self.assertEqual(result['rawFilesDeleted'],0)
        self.assertTrue(self.package.path.is_dir())
        self.assertEqual(self.registry.read_bytes(),before)
        self.assertTrue(any('registry' in warning for warning in result['rawFileWarnings']))

    def test_unsafe_registry_path_is_not_opened_and_preserves_packages(self):
        self.register_other(dataDir='../../external')
        result = self.reset(delete=True)
        self.assertEqual(result['rawFilesDeleted'],0)
        self.assertTrue(self.package.path.exists())
        self.assertFalse(self.other_path.exists())

    def test_reference_fallback_and_recorded_hash_mismatch_still_protect_the_same_path(self):
        other = Database(self.other_path)
        with other.transaction() as conn:
            conn.execute("INSERT INTO match_stat_exports(external_export_id,content_hash,source_path,"
                         "export_status,imported_at) VALUES('x',?,?,'imported','x')",
                         ('f'*64,str(self.root/'old-location'/'packet.zip')))
        self.register_other()
        source = self.export.parent/'MatchStats'/'ready'/'packet.zip'
        source.parent.mkdir(parents=True);source.write_bytes(b'packet')
        row = {'content_hash':'a'*64,'source_path':str(source)}
        usage = RawPackageUsage(self.h.db.path,self.export,[('MatchStats',row,source.parent)])
        self.assertIn('ws_aaaaaaaaaaaa',usage.preservation_reason('MatchStats',row,source.resolve()))
        self.assertEqual(source.read_bytes(),b'packet')

    def test_shared_matchstats_byte_identity_is_preserved_for_archive_and_delete(self):
        from atlas.match_stats_importer import matchstats_content_hash, PARTICIPANTS_FILE, TEAMS_FILE, SUMMARY_FILE
        folder = self.export.parent/'MatchStats'/'ready'/'packet'
        folder.mkdir(parents=True)
        files = {name:f'field\n{number}\n'.encode() for number,name in enumerate(
            (PARTICIPANTS_FILE,TEAMS_FILE,SUMMARY_FILE))}
        for name,data in files.items():
            (folder/name).write_bytes(data)
        digest = matchstats_content_hash(files)
        other = Database(self.other_path)
        with other.transaction() as conn:
            conn.execute("INSERT INTO match_stat_exports(external_export_id,content_hash,source_path,"
                         "export_status,imported_at) VALUES('x',?,?,'imported','x')",(digest,str(folder)))
        self.register_other()
        before = self.h.facts(self.other_path)
        for delete in (False,True):
            with patch('atlas.career_reset.read_snapshot_root',return_value=self.export):
                result = CareerResetService(self.h.db)._handle_raw_files(career_id=1,later_snapshots=[],
                    removed_match_exports=[{'content_hash':digest,'source_path':str(folder)}],
                    removed_pulses=[],delete_raw_files=delete)
            self.assertEqual((result['rawFilesMoved'],result['rawFilesDeleted']),(0,0))
            self.assertEqual({p.name:p.read_bytes() for p in folder.iterdir()},files)
        self.assertEqual(self.h.facts(self.other_path),before)
