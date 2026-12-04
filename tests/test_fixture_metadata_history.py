"""A later fixture upsert must not change metadata displayed at an earlier cut."""
import csv
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.server_query_base import QueryBaseMixin
from atlas.server_query_matches import MatchQueryMixin
from tests import test_operational_recovery as fixtures

KEY = '132:20260101:10:20:1:0'


class Query(QueryBaseMixin, MatchQueryMixin):
    _enrich_fixtures = staticmethod(lambda rows, *args: rows)
    _enrich_players = staticmethod(lambda rows: rows)


class FixtureMetadataHistoryTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.OperationalRecoveryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture, self.db = fixture, fixture.db
        self.query = Query()
        self.query.state = SimpleNamespace(database=self.db, media=SimpleNamespace(
            team_identity=lambda *args, **kwargs: {'stadiums': [{'id': 999, 'name': 'Club stadium'}]},
            stadium_by_id=lambda value: {'id': value, 'name': f'Stadium {value}'} if value else None,
            competition_identity=lambda value, **kwargs: {'id': value},
        ))

    def observe(self, package, result, *, competition='13', stadium='50', **updates):
        row = dict(fixture_key=KEY, competition_object_id=132, date_raw=20260101,
                   home_team_id=10, away_team_id=20, match_group_id=1, fixture_id=0,
                   competition_id=competition, stadium_id=stadium, date='2026-01-01', time='12:00',
                   competition_name='League', is_completed=1, home_score=1, away_score=0,
                   managed_team_involved=1, managed_team_result='W')
        row.update(updates)
        folder = self.fixture.root / 'packages' / package
        with (folder / 'fixtures.csv').open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
        with self.db.transaction() as conn:
            self.fixture.importer._import_fixtures(conn, result.career_id, result.database_snapshot_id, folder)
            return conn.execute('SELECT id FROM fixtures WHERE career_id=? AND fixture_key=?',
                                (result.career_id, row['fixture_key'])).fetchone()[0]

    def values(self, snapshot, fixture):
        with self.db.connect() as conn:
            rows = self.query._fixture_rows(conn, snapshot, managed_only=True, competition_id=132, team_id=10)
        row = next(item for item in rows if item['fixture_id'] == fixture)
        detail = self.query._match_detail(snapshot, fixture)
        for item in (row, detail['match']):
            self.assertEqual(item['static_competition_id'], row['static_competition_id'])
            self.assertEqual(item['stadium_ea_id'], row['stadium_ea_id'])
        return row, detail

    def seed_legacy_payload(self, raw, serial):
        # Insert legacy reader fixtures directly, never disable immutability or
        # require the current importer to accept malformed historic payloads.
        snapshot = self.fixture.a1.database_snapshot_id
        key = f'132:20260101:10:20:1:{serial}'
        with self.db.transaction() as conn:
            fixture = conn.execute('INSERT INTO fixtures(career_id,fixture_key,competition_object_id,'
                                   'home_team_ea_id,away_team_ea_id,static_competition_id,stadium_ea_id) '
                                   'VALUES(1,?,132,10,20,13,50)', (key,)).lastrowid
            conn.execute('INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,time,'
                         'competition_name,is_completed,managed_team_involved,home_score,away_score,raw_json) '
                         'VALUES(?,?,?,\'2026-01-01\',\'12:00\',\'League\',1,1,1,0,?)',
                         (snapshot, fixture, key, raw))
        return snapshot, fixture

    def test_later_import_cannot_change_earlier_list_detail_or_stadium(self):
        fixture = self.observe('a-1', self.fixture.a1)
        snapshot = self.fixture.a1.database_snapshot_id
        before = self.values(snapshot, fixture)
        self.observe('a-2', self.fixture.a2, competition='19', stadium='60')
        self.observe('b-1', self.fixture.b1, competition='99', stadium='90')
        after = self.values(snapshot, fixture)
        self.assertEqual(after, before)
        self.assertEqual(after[0]['static_competition_id'], 13)
        self.assertEqual(after[1]['stadium']['id'], 50)
        self.assertEqual(after[1]['stadiumSource'], 'fixture')
        latest, detail = self.values(self.fixture.a2.database_snapshot_id, fixture)
        self.assertEqual((latest['static_competition_id'], latest['stadium_ea_id']), (19, 60))
        self.assertEqual(detail['stadium']['id'], 60)

    def test_blank_current_metadata_does_not_borrow_from_previous_shared_or_other_career(self):
        fixture = self.observe('a-1', self.fixture.a1)
        self.observe('a-2', self.fixture.a2, competition='', stadium='')
        self.observe('b-1', self.fixture.b1, competition='99', stadium='90')
        row, detail = self.values(self.fixture.a2.database_snapshot_id, fixture)
        self.assertIsNone(row['static_competition_id'])
        self.assertIsNone(row['stadium_ea_id'])
        self.assertEqual(detail['stadium']['id'], 999)
        self.assertEqual(detail['stadiumSource'], 'home_team_fallback')
        self.assertEqual(row['raw']['stadium_id'], '')

    def test_absent_legacy_or_malformed_payload_never_certifies_shared_metadata(self):
        for serial, raw in enumerate(('{}', '[]', 'null', 'invalid-json'), start=1):
            with self.subTest(raw=raw):
                snapshot, fixture = self.seed_legacy_payload(raw, serial)
                row, detail = self.values(snapshot, fixture)
                self.assertIsNone(row['static_competition_id'])
                self.assertIsNone(row['stadium_ea_id'])
                self.assertEqual(detail['stadiumSource'], 'home_team_fallback')

    def test_metadata_is_exact_integral_or_unavailable_without_filling_or_truncation(self):
        for serial, (value, expected) in enumerate((('50.0', 50), ('5e1', 50), ('9007199254740993', 9007199254740993),
                                                  ('0', 0), ('', None), ('50.5', None), ('NaN', None),
                                                  ('Infinity', None), ('1e9999', None)), start=1):
            with self.subTest(value=value):
                snapshot, fixture = self.seed_legacy_payload(json.dumps({'stadium_id': value, 'competition_id': value}), serial)
                row, detail = self.values(snapshot, fixture)
                self.assertEqual((row['static_competition_id'], row['stadium_ea_id']), (expected, expected))
                self.assertEqual(detail['stadium']['id'], expected or 999)

    def test_readers_preserve_sources_and_hub_score_overlay(self):
        fixture = self.observe('a-1', self.fixture.a1)
        self.observe('a-2', self.fixture.a2, stadium='60')
        snapshot = self.fixture.a2.database_snapshot_id
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO hub_match_results VALUES(?,?,?,4,2,NULL,NULL,?)',
                         (snapshot, fixture, 'metadata-hub-test', 'W'))
        before, packages = self.fixture.facts(), self.fixture.packages()
        with patch('atlas.player_dynamics.PlayerDynamicsService.ensure_snapshot', side_effect=AssertionError('no generation')), \
                patch('atlas.world_simulation.WorldSimulationService.ensure_snapshot', side_effect=AssertionError('no generation')):
            row, detail = self.values(snapshot, fixture)
            public_list = self.query._matches(snapshot)
        self.assertEqual((row['home_score'], row['away_score']), (4, 2))
        self.assertEqual(row['result_source'], 'fc26_hub')
        self.assertEqual(detail['stadium']['id'], 60)
        self.assertEqual(public_list['matches'][0]['stadium_ea_id'], 60)
        self.assertEqual(self.fixture.facts(), before)
        self.assertEqual(self.fixture.packages(), packages)


if __name__ == '__main__':
    unittest.main()
