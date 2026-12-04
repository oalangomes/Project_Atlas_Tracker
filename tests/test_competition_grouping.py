"""Calendar grouping codes must not become official rounds or phases."""
import json
import unittest

from atlas.server_utils import fixture_group_info, fixture_group_value
from tests import test_competition_standings as standings_tests


class CompetitionGroupingTests(unittest.TestCase):
    def test_zero_group_is_preserved_and_does_not_borrow_an_official_round(self):
        for zero in (0, '0', '0.0'):
            with self.subTest(zero=zero):
                row = {'raw': {'match_group_id': zero, 'matchday': 8}}
                self.assertEqual(fixture_group_info(row), {
                    'key': 'group-0', 'label': 'Calendar group 0', 'order': 0,
                    'source': 'match_group_id', 'value': 0,
                })
                self.assertEqual(fixture_group_value(row), ('group-0', 'Calendar group 0', 0))

    def test_only_explicit_integral_fields_identify_the_group_source(self):
        for field, label in (('match_group_id', 'Calendar group'), ('matchday', 'Matchday'),
                             ('round', 'Round'), ('stage_id', 'Stage code')):
            with self.subTest(field=field):
                group = fixture_group_info({'raw_json': json.dumps({field: '3e0'})})
                self.assertEqual((group['source'], group['value'], group['label']), (field, 3, f'{label} 3'))
                self.assertEqual((group['key'], group['order']), ('group-3', 3))

    def test_invalid_codes_fall_back_to_the_observed_date_without_round_inference(self):
        for code in (True, False, '1.5', -1, 'NaN', 'Infinity', [], 2**63):
            with self.subTest(code=code):
                group = fixture_group_info({'date': '2026-07-05', 'raw': {'match_group_id': code}})
                self.assertEqual(group['source'], 'date')
                self.assertEqual(group['value'], '2026-07-05')
                self.assertEqual(group['key'], 'date-2026-07-05')
        # These fields alone never supplied calendar group keys in the existing contract.
        self.assertEqual(fixture_group_info({'raw': {'round_name': 'Final', 'round_number': 8}})['source'], 'date')
        self.assertIsNone(fixture_group_info({'raw_json': '[]'})['value'])

    def test_explicit_fallback_does_not_truncate_a_malformed_primary_group(self):
        group = fixture_group_info({'raw': {'match_group_id': '1.9', 'matchday': 5}})
        self.assertEqual((group['source'], group['value']), ('matchday', 5))


class CompetitionGroupingApiTests(unittest.TestCase):
    def test_mixed_sources_do_not_label_a_merged_group_as_an_official_round(self):
        harness = standings_tests.CompetitionStandingsApiTests()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        with harness.db.transaction() as conn:
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,competition_object_id,home_team_ea_id,away_team_ea_id) "
                         "VALUES(101,1,'new-101',9000,100,200)")
            conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,"
                         "managed_team_involved,home_team_name,away_team_name,home_score,away_score,raw_json) "
                         "VALUES(30,101,'new-101','2025-08-01',1,1,'Team 100','Team 200',1,0,?)",
                         (json.dumps({'matchday': 1}),))
        harness.observe(102, 100, 200, 0, 0, group=1)
        with harness.db.connect() as conn:
            before = list(conn.iterdump())
        result = harness.api._competition(30, 9000)
        group = result['fixtureGroups'][0]
        self.assertEqual((group['key'], group['source'], group['value'], group['label']),
                         ('group-1', 'mixed', 1, 'Calendar group 1'))
        self.assertEqual([row['fixture_id'] for row in group['fixtures']], [101, 102])
        self.assertEqual((group['completed'], group['upcoming']), (2, 0))
        with harness.db.connect() as conn:
            self.assertEqual(list(conn.iterdump()), before)


if __name__ == '__main__':
    unittest.main()
