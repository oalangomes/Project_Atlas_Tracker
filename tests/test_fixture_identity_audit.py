"""Fixture identity diagnostics must preserve sources and distinguish unknown keys."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.fixture_identity import audit_fixture_identity, canonical_fixture_identity, fixture_identity_markdown
from atlas.indicator_catalog import SOURCES
from tests import test_operational_recovery as fixtures

ROOT = Path(__file__).resolve().parents[1]
KEY = '132:20260101:10:20:1:0'


class FixtureIdentityAuditTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db

    def observe(self, package, result, **updates):
        row = dict(fixture_key=KEY, fixture_id=0, competition_object_id=132, date_raw=20260101,
                   home_team_id=10, away_team_id=20, match_group_id=1, competition_id=13,
                   stadium_id=50, date='2026-01-01', is_completed=1, managed_team_involved=1)
        row.update(updates)
        folder = self.fixture.root / 'packages' / package
        with (folder / 'fixtures.csv').open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
        with self.db.transaction() as conn:
            self.fixture.importer._import_fixtures(conn, result.career_id, result.database_snapshot_id, folder)

    def seed(self, *, legacy_other=False):
        self.observe('a-1', self.fixture.a1)
        self.observe('a-2', self.fixture.a2)
        self.observe('b-1', self.fixture.b1, fixture_key='legacy-fixture' if legacy_other else KEY)

    def audit(self, career=None):
        with self.db.connect() as conn:
            return audit_fixture_identity(conn, career)

    def legacy_observation(self, snapshot, *, key=KEY, home=99, away=20):
        # Seed historical inconsistencies directly. Reader regressions must not
        # require a future importer to keep accepting contradictory packages.
        raw = dict(fixture_key=key, fixture_id='0', competition_object_id='132', date_raw='20260101',
                   home_team_id=str(home), away_team_id=str(away), match_group_id='1', competition_id='13', stadium_id='50')
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO fixtures(career_id,fixture_key,competition_object_id,home_team_ea_id,away_team_ea_id) '
                         'VALUES(1,?,132,?,?) ON CONFLICT(career_id,fixture_key) DO UPDATE SET home_team_ea_id=excluded.home_team_ea_id',
                         (key, home, away))
            fixture = conn.execute('SELECT id FROM fixtures WHERE career_id=1 AND fixture_key=?', (key,)).fetchone()[0]
            conn.execute('INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,raw_json) VALUES(?,?,?,?)',
                         (snapshot, fixture, key, json.dumps(raw)))

    def test_complete_keys_include_zero_and_absent_terminal_ids_without_guessing_legacy(self):
        identity = canonical_fixture_identity(KEY)
        self.assertEqual(identity['fixture_id'], 0)
        self.assertEqual(identity['home_team_id'], 10)
        self.assertEqual(canonical_fixture_identity('132:20260101:10:20::')['match_group_id'], None)
        for key in ('legacy-fixture', '132:20260101:0:20:1:0', '132:20260101:10', None):
            self.assertIsNone(canonical_fixture_identity(key))

    def test_consistency_is_readonly_and_does_not_certify_derivatives(self):
        self.seed()
        before, packages = self.fixture.facts(), self.fixture.packages()
        with patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')):
            report = self.audit()
        self.assertEqual(report['status'], 'consistent')
        self.assertEqual(report['counts']['fixtures'], 2)
        self.assertEqual(report['counts']['observations'], 3)
        self.assertEqual(report['meaning'], 'identity_consistency_only_not_derived_freshness')
        self.assertIn(report['catalogSource'], SOURCES)
        self.assertEqual(self.fixture.facts(), before)
        self.assertEqual(self.fixture.packages(), packages)

    def test_future_contradiction_is_identified_without_rewriting_earlier_observation(self):
        self.observe('a-1', self.fixture.a1)
        self.legacy_observation(self.fixture.a2.database_snapshot_id)
        report = self.audit(1)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['conflicts'], {'shared_identity_mismatch': 1, 'observed_identity_mismatch': 1})
        self.assertEqual(next(item['snapshotId'] for item in report['examples'] if item['kind'] == 'observed_identity_mismatch'),
                         self.fixture.a2.database_snapshot_id)
        self.assertIn('observed_identity_mismatch', fixture_identity_markdown(report))
        with self.db.connect() as conn:
            original = json.loads(conn.execute('SELECT raw_json FROM fixture_observations WHERE snapshot_id=?',
                                               (self.fixture.a1.database_snapshot_id,)).fetchone()[0])
        self.assertEqual(original['home_team_id'], '10')

    def test_missing_column_is_separate_from_identity_already_present_in_key(self):
        self.observe('a-1', self.fixture.a1, home_team_id='')
        with self.db.transaction() as conn:
            conn.execute('UPDATE fixtures SET home_team_ea_id=NULL WHERE career_id=1')
        report = self.audit(1)
        self.assertEqual(report['status'], 'consistent')
        self.assertEqual(report['missingFields']['observed.home_team_id'], 1)
        self.assertEqual(report['missingFields']['shared.home_team_ea_id'], 1)
        self.assertEqual(report['conflicts'], {})

    def test_legacy_key_is_unverified_and_career_scope_isolated(self):
        self.seed(legacy_other=True)
        self.assertEqual(self.audit()['status'], 'partial')
        current = self.audit(1)
        self.assertEqual(current['status'], 'consistent')
        self.assertEqual(current['counts']['fixtures'], 1)
        self.assertEqual(current['counts']['observations'], 2)
        with self.assertRaisesRegex(ValueError, 'Career not found'):
            self.audit(999)

    def test_unresolved_teams_are_separate_from_legacy_format_and_conflicts(self):
        self.observe('a-1', self.fixture.a1, fixture_key='132:20260101:0:0:1:0',
                     home_team_id=0, away_team_id=0, is_completed=0, managed_team_involved=0)
        report = self.audit(1)
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['unverifiedReasons'], {'unresolved_teams': 1})
        self.assertEqual(report['conflicts'], {})
        self.assertIn('unresolved_teams', fixture_identity_markdown(report))

    def test_structured_unresolved_key_still_detects_contradictory_columns(self):
        self.legacy_observation(self.fixture.a1.database_snapshot_id, key='132:20260101:0:0:1:0', home=10, away=0)
        report = self.audit(1)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['unverifiedReasons'], {'unresolved_teams': 1})
        self.assertEqual(report['conflicts'], {'shared_identity_mismatch': 1, 'observed_identity_mismatch': 1})

    def test_stadium_and_static_competition_variation_are_not_identity_conflicts(self):
        self.observe('a-1', self.fixture.a1)
        self.observe('a-2', self.fixture.a2, stadium_id=60, competition_id=19)
        report = self.audit(1)
        self.assertEqual(report['status'], 'consistent')
        self.assertEqual(report['metadataVariationFixtures'], {'competition_id': 1, 'stadium_id': 1})
        self.assertEqual(report['conflicts'], {})

    def test_bad_payloads_and_cross_career_reference_are_reported(self):
        self.seed()
        with self.db.connect() as conn:
            fid = conn.execute('SELECT id FROM fixtures WHERE career_id=1').fetchone()[0]
            other = conn.execute('SELECT id FROM fixtures WHERE career_id=2').fetchone()[0]
        for day, fixture_id, raw in ((3, fid, '[]'), (4, fid, '{'), (5, other, '{}')):
            imported = self.fixture.load(self.fixture.package('a', day))
            with self.db.transaction() as conn:
                conn.execute('INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,raw_json) VALUES(?,?,?,?)',
                             (imported.database_snapshot_id, fixture_id, KEY, raw))
        report = self.audit(1)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(report['conflicts']['invalid_payload_shape'], 1)
        self.assertEqual(report['conflicts']['unreadable_payload'], 1)
        self.assertEqual(report['conflicts']['career_mismatch'], 1)

    def test_empty_scope_is_not_certified(self):
        self.assertEqual(self.audit()['status'], 'empty')

    def test_cli_outputs_and_overwrite_guards_preserve_database(self):
        self.seed()
        before = hashlib.sha256(self.db.path.read_bytes()).hexdigest()
        output, markdown = self.fixture.root / 'audit.json', self.fixture.root / 'audit.md'
        command = [sys.executable, str(ROOT / 'scripts/audit_fixture_identity.py'), '--database', str(self.db.path)]
        completed = subprocess.run(command + ['--output', str(output), '--markdown', str(markdown)], capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['status'], 'consistent')
        self.assertIn('não comprova', markdown.read_text(encoding='utf-8'))
        for target, extra in ((self.db.path, []), (Path(str(self.db.path) + '-wal'), []),
                              (output, ['--markdown', str(output)])):
            with self.subTest(target=target):
                failed = subprocess.run(command + ['--output', str(target), *extra], capture_output=True)
                self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(hashlib.sha256(self.db.path.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
