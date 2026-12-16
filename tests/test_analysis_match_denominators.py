"""One denominator read must preserve union/season coverage and historical cutoffs."""
import json
from dataclasses import FrozenInstanceError
import unittest
from unittest.mock import patch

from atlas.match_stats import _completed_managed_match_counts, detailed_analysis, managed_fixture_scope
from atlas.manual_data import ManualDataService
from tests import test_analysis_fixture_scope as fixtures


class AnalysisMatchDenominatorTests(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.AnalysisFixtureScopeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.db = fixture.db
        self.api = fixture.api
        self.api.server.state.manual = ManualDataService(self.db)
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

    def test_shared_candidates_preserve_union_seasons_duplicates_and_cutoffs(self):
        with self.db.connect() as conn:
            before=list(conn.iterdump())
            for career in (1,2,999):
                for seasons in ([1],[1,2],[2,1,1],[999],[]):
                    for sequence in (None,1,3,6,8):
                        with self.subTest(career=career,seasons=seasons,sequence=sequence):
                            scope=managed_fixture_scope(conn,career,seasons,as_of_import_sequence=sequence)
                            counts=_completed_managed_match_counts(conn,career,seasons,as_of_import_sequence=sequence)
                            self.assertEqual((scope.completed_matches,dict(scope.completed_by_season)),counts)
                            self.assertEqual(_completed_managed_match_counts(conn,career,seasons,
                                as_of_import_sequence=sequence,fixture_scope=scope),counts)
                            self.assertTrue(scope.matches(career,list(reversed(seasons)),sequence))
            self.assertEqual(list(conn.iterdump()),before)

    def test_shared_coverage_does_not_turn_old_completion_into_a_current_result(self):
        with self.db.connect() as conn:
            scope=managed_fixture_scope(conn,1,[1],as_of_import_sequence=3)
            rows=self.api._analysis_fixture_rows(conn,1,[1],3,fixture_scope=scope)
            self.assertEqual([row['fixture_id'] for row in rows],[10])
            self.assertEqual(scope.completed_matches,3)
            # Membership/completion corrections are ranked before final filtering.
            self.assertIn(20,scope.fixture_ids);self.assertIn(30,scope.fixture_ids)
            self.assertEqual([tuple(row) for row in rows],
                [tuple(row) for row in self.api._analysis_fixture_rows(conn,1,[1],3)])

    def test_pending_candidates_and_large_ids_are_kept_without_inflating_coverage(self):
        large=2**62+201
        with self.db.transaction() as conn:
            conn.execute('INSERT INTO fixtures(id,career_id,fixture_key) VALUES(?,1,?)',(large,'large'))
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,
                managed_team_involved,is_completed,raw_json) VALUES(12,?,'large',1,0,'{}')""",(large,))
        with self.db.connect() as conn:
            scope=managed_fixture_scope(conn,1,[1],as_of_import_sequence=5)
            self.assertIn(large,scope.fixture_ids);self.assertNotIn(None,scope.fixture_ids)
            self.assertEqual(scope.completed_matches,4)
            self.assertEqual([tuple(row) for row in self.api._analysis_fixture_rows(conn,1,[1],5,fixture_scope=scope)],
                             [tuple(row) for row in self.api._analysis_fixture_rows(conn,1,[1],5)])

    def test_shared_scope_is_immutable_and_incompatible_context_is_not_reused(self):
        with self.db.connect() as conn:
            scope=managed_fixture_scope(conn,2,[1],as_of_import_sequence=6)
            with self.assertRaises(FrozenInstanceError):scope.career_id=1
            for career,seasons,sequence in ((1,[1],6),(2,[1],5),(2,[1,2],6),(2,[1],None)):
                self.assertFalse(scope.matches(career,seasons,sequence))
                self.assertEqual(_completed_managed_match_counts(conn,career,seasons,as_of_import_sequence=sequence,fixture_scope=scope),
                                 _completed_managed_match_counts(conn,career,seasons,as_of_import_sequence=sequence))
                if sequence is not None:
                    self.assertEqual([tuple(row) for row in self.api._analysis_fixture_rows(conn,career,seasons,sequence,fixture_scope=scope)],
                                     [tuple(row) for row in self.api._analysis_fixture_rows(conn,career,seasons,sequence)])

    def test_empty_scope_is_reused_without_a_denominator_query_and_counts_cannot_be_mutated(self):
        with self.db.connect() as conn:
            statements=[];conn.set_trace_callback(statements.append)
            empty=managed_fixture_scope(conn,1,[],as_of_import_sequence=6)
            self.assertFalse(statements);self.assertEqual(empty.fixture_ids,())
            scope=managed_fixture_scope(conn,1,[999],as_of_import_sequence=6)
            statements.clear()
            self.assertEqual(_completed_managed_match_counts(conn,1,[999],as_of_import_sequence=6,fixture_scope=scope),(0,{}))
            self.assertFalse(statements)
            self.assertEqual(self.api._analysis_fixture_rows(conn,1,[999],6,fixture_scope=scope),[])
            scope=managed_fixture_scope(conn,1,[1,2],as_of_import_sequence=6)
            _,counts=_completed_managed_match_counts(conn,1,[1,2],as_of_import_sequence=6,fixture_scope=scope)
            counts[1]=900
            self.assertEqual(dict(scope.completed_by_season),{1:4,2:2})

    def test_shared_detailed_report_is_identical_and_does_not_repeat_denominator_read(self):
        with self.db.connect() as conn:
            for seasons,sequence in (([1,2],6),([1],1),([1,2],8)):
                expected=detailed_analysis(conn,1,seasons,100,as_of_import_sequence=sequence)
                scope=managed_fixture_scope(conn,1,seasons,as_of_import_sequence=sequence)
                statements=[];conn.set_trace_callback(statements.append)
                actual=detailed_analysis(conn,1,seasons,100,as_of_import_sequence=sequence,fixture_scope=scope)
                conn.set_trace_callback(None)
                self.assertEqual(actual,expected)
                self.assertFalse(any('SELECT DISTINCT s.season_index,fo.fixture_id' in sql for sql in statements))

    def test_analysis_shares_only_within_matching_view_and_cut(self):
        for view in (None,'overview','season-report','performance','squad','seasons','records'):
            with self.subTest(view=view),patch('atlas.server_query_analysis.managed_fixture_scope',wraps=managed_fixture_scope) as shared:
                result=self.api._analysis(1,8,1,view=view)
                # Snapshot 8 is in season 2: season 1's latest source precedes the global cut.
                self.assertEqual(shared.call_count,0)
                self.assertEqual(result['selectedSeasonIndex'],1)
        for view in (None,'overview','season-report','performance','squad','seasons','records'):
            with self.subTest(view=view),patch('atlas.server_query_analysis.managed_fixture_scope',wraps=managed_fixture_scope) as shared:
                result=self.api._analysis(1,12,1,view=view)
                self.assertEqual(shared.call_count,1 if view in (None,'overview','season-report') else 0)
                if view in (None,'overview','season-report'):
                    self.assertEqual(result['matchIntelligence']['totalCompletedMatches'],4)
                    self.assertEqual(result['metrics']['matches'],4)

    def test_aggregate_keeps_cross_season_union_and_individual_season_samples(self):
        result=self.api._analysis(1,8,-1)
        self.assertEqual(result['matchIntelligence']['totalCompletedMatches'],5)
        self.assertEqual(result['metrics']['matches'],5)
        self.assertEqual([(row['season_index'],row['matches']) for row in result['seasonComparison']],[(1,4),(2,2)])


if __name__ == '__main__':
    unittest.main()
