"""Competition media must use this observation, not another career or cached guess."""
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest

from atlas.db import ClosingConnection
from atlas.media_identity import MediaIdentityMixin
from atlas.media_utils import competition_name_key
from tests import test_operational_recovery as fixtures

OBJECT = 9000
NAME = 'Custom competition'


class CompetitionIdentityContextTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        self.media = MediaIdentityMixin()
        self.media.database = self.db

    def competition(self, result, static, *, object_id=OBJECT, name=NAME, raw=None):
        payload = json.dumps({'competition_id': static}) if raw is None else raw
        with self.db.transaction() as conn:
            entity = self.fixture.importer._entity(conn, result.career_id, result.database_snapshot_id,
                                                  'competition', object_id, {})
            conn.execute('INSERT INTO competition_states VALUES(?,?,?,?,?,?)',
                         (result.database_snapshot_id, entity, object_id, static, name, payload))

    def link(self, media_id, source, *, name=NAME, object_id=OBJECT):
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO competition_media_links VALUES(?,?,?,?,?,?,?)',
                         (object_id, competition_name_key(name), name, media_id, source, 1.0, '2026-01-01'))

    def identity(self, result, **kwargs):
        return self.media.competition_identity(OBJECT, snapshot_id=result.database_snapshot_id, **kwargs)

    def test_missing_selected_observation_does_not_borrow_future_or_other_career(self):
        self.competition(self.fixture.a2, 19)
        self.competition(self.fixture.b1, 99, name='Other career')
        identity = self.identity(self.fixture.a1)
        self.assertEqual(identity['competitionName'], f'Competition {OBJECT}')
        self.assertIsNone(identity['mediaCompetitionId'])
        self.assertIsNone(identity['mappingSource'])
        self.assertIsNone(self.media._competition_row(OBJECT, 999999))
        self.assertEqual(self.identity(self.fixture.a2)['mediaCompetitionId'], 19)
        self.assertEqual(self.identity(self.fixture.b1)['mediaCompetitionId'], 99)

    def test_observed_values_are_order_independent_and_reads_preserve_all_states(self):
        for result, static in ((self.fixture.a1, 13), (self.fixture.a2, 19), (self.fixture.b1, 99)):
            self.competition(result, static)
        before = self.fixture.facts()
        for result, expected in ((self.fixture.a2, 19), (self.fixture.b1, 99),
                                 (self.fixture.a1, 13), (self.fixture.a2, 19)):
            self.assertEqual(self.identity(result)['mediaCompetitionId'], expected)
        self.assertEqual(self.fixture.facts(), before)

    def test_unverified_automatic_links_are_not_an_alternative_to_current_evidence(self):
        self.link(99, 'snapshot_static_id')
        self.competition(self.fixture.a1, None)
        self.competition(self.fixture.a2, 19)
        unknown = self.identity(self.fixture.a1)
        self.assertIsNone(unknown['mediaCompetitionId'])
        known = self.identity(self.fixture.a2)
        self.assertEqual(known['mediaCompetitionId'], 19)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT media_ea_id FROM competition_media_links').fetchone()[0], 99)

    def test_manual_name_and_wildcard_preferences_keep_precedence(self):
        self.competition(self.fixture.a1, 13)
        self.link(19, 'snapshot_static_id')
        self.link(77, 'manual', name='')
        before = self.fixture.facts()
        self.assertEqual(self.identity(self.fixture.a1)['mediaCompetitionId'], 77)
        self.assertEqual(self.fixture.facts(), before)
        self.link(88, 'manual', name='Exact manual name')
        before = self.fixture.facts()
        exact = self.identity(self.fixture.a1, competition_name='Exact manual name')
        self.assertEqual((exact['mediaCompetitionId'], exact['mappingSource']), (88, 'manual'))
        self.assertEqual(self.identity(self.fixture.a1)['mappingSource'], 'manual')
        self.assertEqual(self.fixture.facts(), before)
        # Only the explicit manual fixture above added data, never a display read.
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM competition_media_links WHERE source='manual'").fetchone()[0], 2)

    def test_crosswalk_still_wins_over_wrong_static_id_without_writes(self):
        self.competition(self.fixture.a1, 13)
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO reference_competition_mappings(ea_competition_id,source_object_id,competition_name,competition_name_key) '
                         'VALUES(77,9001,?,?)', (NAME, competition_name_key(NAME)))
        before = self.fixture.facts()
        result = self.identity(self.fixture.a1)
        self.assertEqual((result['mediaCompetitionId'], result['mappingSource']), (77, 'reference_crosswalk_name'))
        self.assertEqual(self.fixture.facts(), before)

    def test_display_works_with_a_strictly_readonly_database(self):
        self.competition(self.fixture.a1, 13)
        def connect():
            conn = sqlite3.connect(Path(self.db.path).as_uri() + '?mode=ro', uri=True, factory=ClosingConnection)
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA query_only=ON')
            return conn
        def transaction():
            raise AssertionError('display must not persist an automatic mapping')
        self.media.database = SimpleNamespace(connect=connect, transaction=transaction)
        self.assertEqual(self.identity(self.fixture.a1)['mediaCompetitionId'], 13)

    def test_removing_mapping_requires_the_competition_in_the_selected_snapshot(self):
        self.competition(self.fixture.a2, 19)
        self.link(77, 'manual')
        before = self.fixture.facts()
        with self.assertRaisesRegex(ValueError, 'selected snapshot'):
            self.media.set_competition_mapping(self.fixture.a1.database_snapshot_id, OBJECT, None)
        self.assertEqual(self.fixture.facts(), before)

    def test_explicit_rebuild_persists_automatic_maps_and_keeps_manual_choices(self):
        self.competition(self.fixture.a1, 13)
        self.competition(self.fixture.a1, 19, object_id=9001, name='Second competition')
        self.link(77, 'manual')
        result = self.media.rebuild_competition_mappings(self.fixture.a1.database_snapshot_id)
        mapped = {item['competitionObjectId']: item for item in result['items']}
        self.assertEqual(mapped[OBJECT]['mappingSource'], 'manual')
        self.assertEqual(mapped[9001]['mediaCompetitionId'], 19)
        with self.db.connect() as conn:
            rows = [tuple(row) for row in conn.execute('SELECT competition_object_id,media_ea_id,source FROM competition_media_links ORDER BY competition_object_id')]
        self.assertEqual(rows, [(OBJECT, 77, 'manual'), (9001, 19, 'snapshot_static_id')])

    def test_explicit_manual_assignment_and_removal_keep_the_existing_contract(self):
        self.competition(self.fixture.a1, 13)
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO media_assets(media_type,entity_type,ea_id,source_path,original_name,source_hash,"
                         "status,imported_at,updated_at) VALUES('competition_logo','competition',77,'logo','logo.png',"
                         "'synthetic','assigned','2026-01-01','2026-01-01')")
        snapshot = self.fixture.a1.database_snapshot_id
        manual = self.media.set_competition_mapping(snapshot, OBJECT, 77)
        self.assertEqual((manual['mediaCompetitionId'], manual['mappingSource']), (77, 'manual'))
        restored = self.media.set_competition_mapping(snapshot, OBJECT, None)
        self.assertEqual((restored['mediaCompetitionId'], restored['mappingSource']), (13, 'snapshot_static_id'))
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM competition_media_links').fetchone()[0], 0)

    def test_malformed_legacy_object_is_not_used_as_a_static_id(self):
        self.competition(self.fixture.a1, None, raw='[]')
        self.assertIsNone(self.identity(self.fixture.a1)['mediaCompetitionId'])


if __name__ == '__main__':
    unittest.main()
