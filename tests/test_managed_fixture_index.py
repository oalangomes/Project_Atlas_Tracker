"""The managed-calendar index must preserve historical and pending-game coverage."""
from pathlib import Path
import tempfile
import unittest

from atlas.db import Database
from atlas.derived_inputs import derived_input_fingerprints
from atlas.match_stats import _completed_managed_match_counts


class ManagedFixtureIndexTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='atlas-managed-index-')
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'calendar.sqlite3')
        with self.db.transaction() as conn:
            for career in (1, 2):
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                             "VALUES(?,?,?,'Career','now','now')", (career,str(career),str(career)))
            for sid, career, season, sequence, day in (
                    (1,1,1,1,'2025-07-01'), (2,1,1,2,'2025-08-01'),
                    (3,2,1,1,'2025-07-01'), (4,1,2,3,'2026-07-01')):
                conn.execute("INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,"
                             "career_date,career_date_sort,managed_team_ea_id,exported_at_utc,content_hash,"
                             "import_status,source_path,imported_at,import_sequence) "
                             "VALUES(?,?,?,'1',?,?,?,100,'now',?,'valid','test','now',?)",
                             (sid,career,str(sid),season,day,int(day.replace('-','')),str(sid),sequence))
            for fid in range(1, 202):
                conn.execute('INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,?,?,?,?)',
                             (fid,2 if fid==201 else 1,str(fid),100 if fid==1 else None,200 if fid==1 else None))
            for sid in (1,2):
                for fid in range(1,201):
                    managed = int(fid in (1,2,3) and not (sid==2 and fid==1))
                    completed = int(not (sid==1 and fid==2))
                    conn.execute('INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,is_completed,'
                                 "managed_team_involved,raw_json) VALUES(?,?,?,?,?,'{}')",
                                 (sid,fid,str(fid),completed,managed))
            conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,is_completed,"
                         "managed_team_involved,raw_json) VALUES(3,201,'201',1,1,'{}'),(4,1,'1',0,1,'{}')")

    def test_covering_counts_keep_any_eligible_observation_career_and_season_union(self):
        with self.db.connect() as conn:
            self.assertEqual(_completed_managed_match_counts(conn,1,[1],as_of_import_sequence=1), (2,{1:2}))
            # Fixture 1's later unmanaged flag does not erase its prior eligibility.
            self.assertEqual(_completed_managed_match_counts(conn,1,[1,2],as_of_import_sequence=3), (3,{1:3}))
            self.assertEqual(_completed_managed_match_counts(conn,2,[1]), (1,{1:1}))
            plan = conn.execute('EXPLAIN QUERY PLAN SELECT fixture_id FROM fixture_observations '
                                'WHERE snapshot_id=2 AND managed_team_involved=1 AND is_completed=1').fetchall()
            self.assertTrue(any('COVERING INDEX idx_fixture_obs_managed' in row['detail'] for row in plan))
            index = next(row for row in conn.execute('PRAGMA index_list(fixture_observations)')
                         if row['name']=='idx_fixture_obs_managed')
            self.assertEqual(index['partial'], 1)

    def test_pending_managed_observation_is_indexed_and_still_accepts_hub_overlay(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO hub_match_results(snapshot_id,fixture_id,capture_id,home_score,away_score,managed_team_result) "
                         "VALUES(4,1,'pending-fixture',2,1,'W')")
        with self.db.connect() as conn:
            raw = conn.execute('SELECT fixture_id,is_completed FROM fixture_observations '
                               'WHERE snapshot_id=4 AND managed_team_involved=1').fetchone()
            self.assertEqual(tuple(raw), (1,0))
            plan = conn.execute('EXPLAIN QUERY PLAN SELECT fixture_id,is_completed FROM fixture_observations '
                                'WHERE snapshot_id=4 AND managed_team_involved=1').fetchall()
            self.assertTrue(any('COVERING INDEX idx_fixture_obs_managed' in row['detail'] for row in plan))
            current = conn.execute('SELECT is_completed,home_score,away_score FROM current_fixture_observations '
                                   'WHERE snapshot_id=4 AND fixture_id=1').fetchone()
            self.assertEqual(tuple(current), (1,2,1))

    def test_additive_initialization_preserves_facts_other_work_and_input_fingerprints(self):
        with self.db.transaction() as conn:
            conn.execute('DROP INDEX idx_fixture_obs_managed')
            conn.execute('CREATE TABLE preservation_canary(value TEXT)')
            conn.execute("INSERT INTO preservation_canary VALUES('other work')")
        with self.db.connect() as conn:
            before = [tuple(row) for row in conn.execute('SELECT * FROM fixture_observations ORDER BY snapshot_id,fixture_id')]
            inputs = derived_input_fingerprints(conn,2,settings={'hideWomensFootball':False})
            # Older schemas remain readable; the query never requires an index hint.
            self.assertEqual(_completed_managed_match_counts(conn,1,[1]), (3,{1:3}))
        self.db = Database(self.db.path)
        with self.db.connect() as conn:
            after = [tuple(row) for row in conn.execute('SELECT * FROM fixture_observations ORDER BY snapshot_id,fixture_id')]
            self.assertEqual(after,before)
            self.assertEqual(conn.execute('SELECT value FROM preservation_canary').fetchone()[0],'other work')
            self.assertEqual(derived_input_fingerprints(conn,2,settings={'hideWomensFootball':False}),inputs)
            self.assertTrue(any(row['name']=='idx_fixture_obs_managed'
                                for row in conn.execute('PRAGMA index_list(fixture_observations)')))
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')


if __name__ == '__main__':
    unittest.main()
