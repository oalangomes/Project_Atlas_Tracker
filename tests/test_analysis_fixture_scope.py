"""PERF-03: narrow candidates without reviving corrected historical matches."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from atlas.db import Database
from atlas.server_http import ApiHandler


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


if __name__=='__main__':
    unittest.main()
