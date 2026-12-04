"""One denominator read must preserve union/season coverage and historical cutoffs."""
import json
import unittest

from atlas.match_stats import _completed_managed_match_counts, detailed_analysis
from tests import test_analysis_fixture_scope as fixtures


class AnalysisMatchDenominatorTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.AnalysisFixtureScopeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.db = fixture.db
        with self.db.transaction() as conn:
            # A calendar can retain a fixture across a season boundary. It counts
            # once in each season and once, not twice, in the combined denominator.
            conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,"
                         "managed_team_involved,is_completed,raw_json) VALUES(8,10,'f10','2025-08-01',1,1,'{}')")
            for export, snapshot, fixture_id in ((1, 30, 10), (2, 8, 60)):
                conn.execute("INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,"
                             "snapshot_id,export_status,linkage_status,imported_at) "
                             "VALUES(?,?,?,1,?,?,'complete_participant_export','linked','now')",
                             (export, str(export), str(export), fixture_id, snapshot))
                for team_index, team_id in ((0, 100), (1, 200)):
                    conn.execute('INSERT INTO match_team_detailed_stats(export_id,team_index,team_ea_id,stats_json) VALUES(?,?,?,?)',
                                 (export, team_index, team_id, json.dumps({'shots': 0, 'npk_expected_goals': 0,
                                                                         'expected_assists': 0, 'minutes_played': 90})))

    def counts(self, career, seasons, sequence=None):
        with self.db.connect() as conn:
            return _completed_managed_match_counts(conn, career, seasons, as_of_import_sequence=sequence)

    def test_union_is_not_the_sum_of_season_counts_and_cutoff_is_canonical(self):
        self.assertEqual(self.counts(1, [1, 2], 6), (5, {1: 4, 2: 2}))
        self.assertEqual(self.counts(1, [1, 2]), (6, {1: 5, 2: 2}))
        self.assertEqual(self.counts(1, [1], 3), (3, {1: 3}))
        self.assertEqual(self.counts(2, [1], 6), (1, {1: 1}))
        self.assertEqual(self.counts(999, [1], 6), (0, {}))
        self.assertEqual(self.counts(1, [999], 6), (0, {}))

    def test_existing_any_eligible_observation_rule_keeps_corrections_and_duplicates(self):
        # Later flags can change the latest-observation population used by other
        # reports. This optimization preserves this existing union denominator.
        self.assertEqual(self.counts(1, [1], 1), (3, {1: 3}))
        self.assertEqual(self.counts(1, [1], 2), (3, {1: 3}))
        self.assertEqual(self.counts(1, [1, 1], 5), (4, {1: 4}))

    def test_detailed_report_keeps_total_season_percentages_and_zero_metrics(self):
        with self.db.connect() as conn:
            before = list(conn.iterdump())
            statements = []
            conn.set_trace_callback(statements.append)
            report = detailed_analysis(conn, 1, [1, 2], 100, as_of_import_sequence=6)
            self.assertEqual(list(conn.iterdump()), before)
        self.assertEqual((report['matchesCovered'], report['totalCompletedMatches'], report['coveragePct']), (2, 5, 40.0))
        self.assertEqual([(row['seasonIndex'], row['totalCompletedMatches'], row['coveragePct'])
                          for row in report['bySeason']], [(1, 4, 25.0), (2, 2, 50.0)])
        self.assertEqual(report['team']['for']['shots'], 0)
        self.assertEqual(report['team']['for']['metricCoverage']['shots'], 2)
        denominator_reads = [sql for sql in statements if 'SELECT DISTINCT s.season_index,fo.fixture_id' in sql]
        self.assertEqual(len(denominator_reads), 1)

    def test_empty_scope_needs_no_queries_and_future_export_stays_excluded(self):
        with self.db.connect() as conn:
            statements = []
            conn.set_trace_callback(statements.append)
            self.assertEqual(_completed_managed_match_counts(conn, 1, []), (0, {}))
            self.assertFalse(statements)
            early = detailed_analysis(conn, 1, [1, 2], 100, as_of_import_sequence=1)
        self.assertEqual(early['matchesCovered'], 1)
        self.assertEqual(early['totalCompletedMatches'], 3)
        self.assertEqual([item['seasonIndex'] for item in early['bySeason']], [1])


if __name__ == '__main__':
    unittest.main()
