"""Fixture identity must be protected before shared metadata can be overwritten."""
import csv
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidationError, SnapshotValidator
from atlas.match_stats_importer import MatchStatsImporter
from atlas.player_dynamics import PlayerDynamicsService
from atlas.fixture_identity import audit_fixture_identity
from atlas.watcher import HotFolderWatcher
from tests import test_operational_recovery as fixtures
from tests.test_match_stats_pipeline_linkage import _write_ready

ROOT = Path(__file__).resolve().parents[1]
KEY = '132:20260103:10:20:1:0'


class FixtureIdentityIngestionTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        self.contract = SnapshotContract(ROOT / 'schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json')
        self.validator = SnapshotValidator(self.contract)
        self.importer = SnapshotImporter(self.db, self.validator)
        self.serial = 0

    def packet(self, *, metadata=None, **changes):
        self.serial += 1
        folder = self.fixture.root / 'packets' / str(self.serial)
        folder.mkdir(parents=True)
        rows = {
            'career_metadata.csv': [dict(key='career_date', value=f'2026-01-{self.serial + 2:02}')],
            'players.csv': [dict(player_id=7, display_name='Player a', team_id=10, overall=70, potential=80, primary_position='CM')],
            'teams.csv': [dict(team_id=10, team_name='Club', league_id=13, overall=70, profitability=5)],
            'rosters.csv': [dict(player_id=7, team_id=10, primary_position='CM')],
            'fixtures.csv': [dict(fixture_key=KEY, competition_object_id=132, date_raw=20260103,
                                  home_team_id=10, away_team_id=20, match_group_id=1, fixture_id=0,
                                  date='2026-01-03', is_completed=1, managed_team_involved=1) | changes],
        }
        rows['career_metadata.csv'].extend(dict(key=key, value=value) for key, value in (metadata or {}).items())
        entries = []
        for name, values in rows.items():
            columns = list(self.contract.data['files'][name]['requiredColumns'])
            for row in values:
                columns.extend(key for key in row if key not in columns)
            path = folder / name
            with path.open('w', encoding='utf-8', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=columns)
                writer.writeheader()
                writer.writerows(values)
            entries.append(dict(name=name, status='ok', byteSize=path.stat().st_size, rowCount=len(values)))
        external = f'identity-a-{self.serial}'
        manifest = {'schemaVersion': '1.2.0', 'snapshotId': external, 'status': 'complete',
                    'career': {'fingerprintCandidate': 'a', 'managerDisplayName': 'a', 'initialTeamId': 10,
                               'initialTeamName': 'Club', 'managedTeamId': 10, 'managedTeamName': 'Club',
                               'seasonIndex': 1, 'careerDate': f'2026-01-{self.serial + 2:02}',
                               'careerDateSort': 20260102 + self.serial},
                    'ordering': {'seasonIndex': 1, 'careerDateSort': 20260102 + self.serial,
                                 'managedCompletedFixtureCount': self.serial, 'globalCompletedFixtureCount': self.serial,
                                 'exportedAtUtc': f'2026-01-{self.serial + 2:02}T12:00:00Z', 'snapshotId': external},
                    'files': entries}
        (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (folder / 'READY').write_text('', encoding='utf-8')
        return folder

    def test_watcher_imports_post_hub_snapshot_and_promotes_same_match_export(self):
        baseline = self.importer.import_folder(self.packet(is_completed=0))
        cap = 'pmc_20261210_082811_8cbe4543'
        root = self.fixture.root / 'export'
        match_ready = root / 'MatchStats' / 'ready'
        match_ready.mkdir(parents=True)
        receipts = match_ready.parent / 'hub-results'
        receipts.mkdir()
        (receipts / f'{cap}.csv').write_text(
            'capture_id,career_fingerprint,managed_team_id,fixture_key,home_score,away_score,home_penalties,away_penalties\n'
            f'{cap},a,10,{KEY},0,2,255,255\n', encoding='utf-8',
        )
        match_package = _write_ready(match_ready, 'post-hub', cap)
        (match_package / '20_match_export_summary.csv').write_text(
            'status,pipeline_capture_id,career_fingerprint_candidate\n'
            f'complete_participant_export,{cap},a\n', encoding='utf-8',
        )
        snapshot_root = root / 'Snapshots'
        ready = snapshot_root / 'ready'
        ready.mkdir(parents=True)
        matchstats = MatchStatsImporter(self.db)
        watcher = HotFolderWatcher(self.importer, match_stats_importer=matchstats)
        with patch('atlas.watcher.read_snapshot_root', return_value=snapshot_root), \
                patch.object(matchstats, 'roots', return_value=[match_ready]), \
                patch.object(watcher.save_possession, 'scan_once'):
            self.assertEqual(watcher.scan_once(read_save=False), [])
            with self.db.connect() as conn:
                original = conn.execute(
                    'SELECT id,snapshot_id,linkage_method FROM match_stat_exports WHERE pipeline_capture_id=?',
                    (cap,),
                ).fetchone()
            self.assertEqual(tuple(original)[1:], (baseline.database_snapshot_id, 'hub_fixture_verified'))
            packet = self.packet(home_score=0, away_score=2, metadata={
                'post_match_capture_id': cap, 'export_trigger': 'auto_verified_post_match_hub',
            })
            packet.rename(ready / packet.name)
            result, = watcher.scan_once(read_save=False)
            self.assertEqual(result.status, 'imported')
            self.assertEqual(watcher.scan_once(read_save=False), [])
        with self.db.connect() as conn:
            metadata = dict(conn.execute('SELECT key,value FROM snapshot_metadata WHERE snapshot_id=?',
                                         (result.database_snapshot_id,)))
            export = conn.execute(
                'SELECT id,snapshot_id,linkage_method FROM match_stat_exports WHERE pipeline_capture_id=?', (cap,),
            ).fetchall()
        self.assertEqual(metadata['post_match_capture_id'], cap)
        self.assertEqual(metadata['export_trigger'], 'auto_verified_post_match_hub')
        self.assertEqual([tuple(row) for row in export], [
            (original['id'], result.database_snapshot_id, 'pipeline_capture_verified'),
        ])

    def rewrite_fixtures(self, folder, rows, *, refresh_manifest=True):
        path = folder / 'fixtures.csv'
        with path.open(encoding='utf-8', newline='') as handle:
            columns = csv.DictReader(handle).fieldnames
        with path.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        if refresh_manifest:
            manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
            entry = next(item for item in manifest['files'] if item['name'] == 'fixtures.csv')
            entry.update(byteSize=path.stat().st_size, rowCount=len(rows))
            (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')

    def test_public_validator_rejects_all_six_contradictory_components(self):
        for field, value in (('home_team_id', 99), ('away_team_id', 99), ('competition_object_id', 133),
                             ('date_raw', 20260104), ('match_group_id', 2), ('fixture_id', 99)):
            with self.subTest(field=field):
                folder = self.packet(**{field: value})
                with self.assertRaises(SnapshotValidationError) as raised:
                    self.validator.validate(folder)
                error = raised.exception
                self.assertEqual(error.code, 'fixture_identity_mismatch')
                self.assertEqual(error.details['row'], 2)
                self.assertEqual(error.details['conflicts'][0]['field'], field)

    def test_placeholders_legacy_keys_and_absent_columns_remain_compatible(self):
        cases = [
            {'fixture_key': '132:20260218:0:0:1:179', 'home_team_id': 0, 'away_team_id': 0,
             'date_raw': 20260218, 'date': '2026-02-18', 'fixture_id': 179, 'is_completed': 0, 'managed_team_involved': 0},
            {'fixture_key': 'legacy-fixture'},
            {'fixture_key': '132:20260103:10:20::', 'match_group_id': None, 'fixture_id': None},
            {'competition_object_id': '', 'date_raw': ' ', 'home_team_id': '', 'away_team_id': '',
             'match_group_id': '', 'fixture_id': ''},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                folder = self.packet(**changes)
                raw = (folder / 'fixtures.csv').read_bytes()
                result = self.importer.import_folder(folder)
                self.assertEqual(result.status, 'imported')
                self.assertEqual((folder / 'fixtures.csv').read_bytes(), raw)
                with self.db.connect() as conn:
                    payload = json.loads(conn.execute('SELECT raw_json FROM fixture_observations WHERE snapshot_id=?',
                                                     (result.database_snapshot_id,)).fetchone()[0])
                self.assertEqual(payload['fixture_key'], changes.get('fixture_key', KEY))
                if 'home_team_id' in changes:
                    self.assertEqual(payload['home_team_id'], str(changes['home_team_id']))

    def test_integral_representations_survive_but_fractional_nonfinite_values_are_rejected(self):
        folder = self.packet(competition_object_id='132.0', home_team_id=' 10 ', away_team_id='20e0',
                             date_raw='20260103.0', match_group_id='1.0', fixture_id='0.0')
        result = self.importer.import_folder(folder)
        self.assertEqual(result.status, 'imported')
        with self.db.connect() as conn:
            self.assertEqual(tuple(conn.execute('SELECT competition_object_id,home_team_ea_id,away_team_ea_id FROM fixtures').fetchone()),
                             (132, 10, 20))
            self.assertEqual(audit_fixture_identity(conn, 1)['status'], 'consistent')
        large_team = 2**53 + 1
        large_key = f'132:20260103:{large_team}:20:1:0'
        result = self.importer.import_folder(self.packet(fixture_key=large_key, home_team_id=large_team))
        self.assertEqual(result.status, 'imported')
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT home_team_ea_id FROM fixtures WHERE fixture_key=?', (large_key,)).fetchone()[0],
                             large_team)
        for value in ('132.5', 'NaN', 'Infinity', '1e9999', 'not-an-id'):
            with self.subTest(value=value):
                folder = self.packet(competition_object_id=value)
                with self.assertRaises(SnapshotValidationError) as raised:
                    self.validator.validate(folder)
                self.assertEqual(raised.exception.code, 'fixture_identity_mismatch')
                self.assertIsNone(raised.exception.details['conflicts'][0]['actual'])
                self.assertNotIn(value, json.dumps(raised.exception.details))

    def test_transaction_guard_rolls_back_if_validated_file_changes_before_import(self):
        existing = self.importer.import_folder(self.packet())
        PlayerDynamicsService(self.db).ensure_snapshot(existing.database_snapshot_id)
        folder = self.packet()
        validated = self.validator.validate(folder)
        with (folder / 'fixtures.csv').open(encoding='utf-8', newline='') as handle:
            rows = list(csv.DictReader(handle))
        rows[0]['home_team_id'] = '99'
        self.rewrite_fixtures(folder, rows, refresh_manifest=False)
        before, packages, raw = self.fixture.facts(), self.fixture.packages(), (folder / 'fixtures.csv').read_bytes()
        with self.assertRaises(SnapshotValidationError) as raised:
            self.importer.import_validated(validated, root=None, move_after=False)
        self.assertEqual(raised.exception.code, 'fixture_identity_mismatch')
        self.assertEqual(self.fixture.facts(), before)
        self.assertEqual(self.fixture.packages(), packages)
        self.assertEqual((folder / 'fixtures.csv').read_bytes(), raw)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT home_team_ea_id FROM fixtures').fetchone()[0], 10)

    def test_failed_packet_is_archived_intact_with_existing_data_preserved(self):
        packages = self.fixture.packages()
        for listed in (True, False):
            with self.subTest(listed=listed):
                folder = self.packet(home_team_id=99)
                if not listed:
                    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
                    manifest['files'] = [row for row in manifest['files'] if row['name'] != 'fixtures.csv']
                    (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
                raw = hashlib.sha256((folder / 'fixtures.csv').read_bytes()).hexdigest()
                result = self.importer.import_folder(folder, root=self.fixture.root / 'hot', move_after=True)
                self.assertEqual(result.status, 'failed')
                archived = Path(result.destination)
                self.assertEqual(hashlib.sha256((archived / 'fixtures.csv').read_bytes()).hexdigest(), raw)
                error = json.loads((archived / 'import_error.json').read_text(encoding='utf-8'))
                self.assertEqual(error['code'], 'fixture_identity_mismatch')
        self.assertEqual(self.fixture.packages(), packages)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0], 3)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM fixtures').fetchone()[0], 0)

    def test_empty_fixture_csv_keeps_zero_row_count(self):
        folder = self.packet()
        self.rewrite_fixtures(folder, [])
        validated = self.validator.validate(folder)
        self.assertEqual(validated.row_counts['fixtures.csv'], 0)
        result = self.importer.import_validated(validated, root=None, move_after=False)
        self.assertEqual(result.status, 'imported')
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM fixture_observations WHERE snapshot_id=?',
                                          (result.database_snapshot_id,)).fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
