"""PERF-03: narrow candidates without reviving corrected historical matches."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.server_http import ApiHandler
from atlas.manual_data import ManualDataService


class AnalysisFixtureScopeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'analysis.sqlite3')
        with self.db.transaction() as conn:
            for career in (1,2):
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(?,?,?,'Career','x','x')",(career,f'c{career}',f'f{career}'))
            # IDs deliberately differ from chronology, including a later season.
            for snapshot,career,season,sequence in ((30,1,1,1),(4,1,1,2),(20,1,1,3),
                    (9,1,1,4),(12,1,1,5),(6,2,1,6),(7,1,1,8),(8,1,2,6)):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                    content_hash,import_status,source_path,imported_at,import_sequence)
                    VALUES(?,?,?,'1',?,'2025-08-01',20250801,100,'Own','x',?,'valid','x','x',?)""",
                    (snapshot,career,f's{snapshot}',season,f'h{snapshot}',sequence))
            for fixture in (10,20,30,40,50,60,70):
                conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                             "VALUES(?,?,?,100,200)",(fixture,2 if fixture==50 else 1,f'f{fixture}'))
            observations = [
                (30,10,1,1,2),(30,20,1,1,9),(30,30,1,1,8),(30,40,0,1,7),(30,70,0,1,1),
                (4,20,1,0,9),     # Completed status corrected after first observation.
                (20,30,0,1,8),    # Club membership removed after first observation.
                (9,70,1,1,1),     # Membership can also become known later.
                (12,20,1,1,3),(12,30,1,1,5),  # Restored with corrected score.
                (6,50,1,1,30),    # Other career.
                (7,40,1,1,40),    # Future import, even though career date is the same.
                (8,60,1,1,6),     # Other season.
            ]
            for snapshot,fixture,managed,completed,score in observations:
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                    competition_name,home_team_name,away_team_name,managed_team_involved,is_completed,
                    home_score,away_score,managed_team_result,raw_json)
                    VALUES(?,?,?,'2025-08-01','League','Own','Rival',?,?,?,0,'W','{}')""",
                    (snapshot,fixture,f'f{fixture}',managed,completed,score))
        self.api = object.__new__(ApiHandler)
        self.api.server = SimpleNamespace(state=SimpleNamespace(database=self.db))

    def test_overview_and_records_keep_completion_and_membership_corrections(self):
        for snapshot,matches,goals in ((4,2,10),(20,1,2),(9,2,3),(12,4,11)):
            for view in ('overview','records'):
                with self.subTest(snapshot=snapshot,view=view):
                    data = self.api._analysis(1,snapshot,1,view=view)
                    self.assertEqual((data['metrics']['matches'],data['metrics']['goals_for']),(matches,goals))
                    self.assertEqual(data['metrics']['wins'],matches)
                    if view=='records':
                        win = next(row for row in data['records']['matchRecords'] if row['label']=='Biggest win')
                        self.assertEqual(win['fixture_id'],30 if snapshot in (4,12) else 10)
                        self.assertIn(win['observation_snapshot_id'],(30,12))
                        for streak in data['records']['streakRecords']:
                            self.assertEqual(len(streak['fixtures']),streak['value'])
                            self.assertTrue(all(fixture['fixture_id']!=40 for fixture in streak['fixtures']))

    def test_all_seasons_excludes_other_career_and_future_imports(self):
        current = self.api._analysis(1,8,1,view='overview')
        all_seasons = self.api._analysis(1,8,-1,view='overview')
        self.assertEqual((current['metrics']['matches'],current['metrics']['goals_for']),(4,11))
        self.assertEqual((all_seasons['metrics']['matches'],all_seasons['metrics']['goals_for']),(5,17))
        comparison = self.api._analysis(1,8,-1,view='seasons')['seasonComparison']
        self.assertEqual([(row['season_index'],row['matches'],row['goals_for']) for row in comparison],
                         [(1,4,11),(2,1,6)])
        other = self.api._analysis(2,6,1,view='overview')
        self.assertEqual((other['metrics']['matches'],other['metrics']['goals_for']),(1,30))
        with self.assertRaisesRegex(ValueError,'Snapshot does not belong'):
            self.api._analysis(2,8,view='overview')
        with self.db.connect() as conn:
            self.assertEqual(self.api._analysis_fixture_rows(conn,1,[],6),[])

    def test_aggregate_reuses_its_fixture_scope_in_season_comparison(self):
        self.api.server.state.manual=ManualDataService(self.db)
        with patch.object(self.api,'_analysis_fixture_rows',wraps=self.api._analysis_fixture_rows) as reads:
            data=self.api._analysis(1,12,1)
        self.assertEqual(data['metrics']['matches'],4)
        self.assertEqual(data['seasonComparison'][0]['matches'],4)
        self.assertEqual(reads.call_count,1)

    def test_cross_season_fixture_correction_keeps_independent_season_samples(self):
        with self.db.transaction() as conn:
            for snapshot,completed,score in ((4,1,2),(8,0,0)):
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                    managed_team_involved,is_completed,home_score,away_score,raw_json)
                    VALUES(?,40,'f40','2025-08-01',1,?,?,0,'{}')""",(snapshot,completed,score))
        data=self.api._analysis(1,8,-1)
        self.assertEqual(data['metrics']['matches'],5)
        self.assertEqual([(r['season_index'],r['matches']) for r in data['seasonComparison']],[(1,5),(2,1)])

    def test_empty_shared_scope_is_not_a_miss_and_other_career_or_cut_is_not_reused(self):
        with self.db.connect() as conn:
            options=self.api._season_options(conn,1,as_of_sequence=1,include_manual=False)
            with patch.object(self.api,'_analysis_fixture_rows',side_effect=AssertionError('Already read this empty scope')):
                empty=self.api._season_comparison(conn,1,options,[],{},fixture_rows_by_scope={(1,1,1):[]})
            self.assertEqual(empty[0]['matches'],0)
            with patch.object(self.api,'_analysis_fixture_rows',wraps=self.api._analysis_fixture_rows) as reads:
                data=self.api._season_comparison(conn,1,options,[],{},fixture_rows_by_scope={(2,1,1):[],(1,1,2):[]})
            self.assertEqual(reads.call_count,1)
            self.assertEqual(data[0]['matches'],3)

    def test_narrow_rank_recovers_full_winning_observation_with_large_rowid(self):
        payload='{"marker":"'+('captured '*256)+'"}'
        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO fixture_observations(rowid,snapshot_id,fixture_id,fixture_key,date,
                managed_team_involved,is_completed,home_score,away_score,raw_json)
                VALUES(?,9,10,'f10','2025-08-01',1,1,13,0,?)""",(2**62+101,payload))
        with self.db.connect() as conn:
            row=next(row for row in self.api._analysis_fixture_rows(conn,1,[1],4) if row['fixture_id']==10)
        self.assertEqual((row['snapshot_id'],row['import_sequence'],row['home_score']),(9,4,13))
        self.assertEqual(row['raw_json'],payload)
        self.assertEqual(row['fixture_id:1'],10)
        self.assertNotIn('observation_rowid',row.keys())


if __name__=='__main__':
    unittest.main()
