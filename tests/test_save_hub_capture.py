"""Post-Hub save enrichment without fabricating a full career snapshot."""
import json
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from tests import test_fc26_save_possession as fixtures
from atlas.fc26_save_possession import SavePossessionImporter, decode_save_possession, snapshot_save_passes
from atlas.fc26_save_participation import PlayerParticipation, SavedParticipation, persist_save_participation
from atlas.watcher import HotFolderWatcher


class SaveHubCaptureTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.SavePossessionTests()
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups);self.addCleanup(self.fixture.directory.cleanup)
        self.db=self.fixture.db;self.importer=self.fixture.importer
        self.fixture.write_save()
        self.match=decode_save_possession(fixtures.make_save())
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'c','fp','Career','','')")
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,career_date,
                career_date_sort,managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
                VALUES(2,1,'s','1',1,'2026-03-16',20260316,1929,'',2,'h','imported','','')""")
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(9,1,'fixture',1929,361)")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                managed_team_involved,raw_json) VALUES(2,9,'fixture','2026-03-17',0,1,'{}')""")

    def confirm(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO hub_match_results VALUES(2,9,'capture',1,0,NULL,NULL,'W')")
            conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,snapshot_id,
                export_status,linkage_status,pipeline_capture_id,team0_ea_id,team1_ea_id,imported_at)
                VALUES(1,'e','hash',1,9,2,'complete_participant_export','linked','capture',1929,361,'x')""")
            for index,team,ids in ((0,1929,range(1000,1011)),(1,361,range(1018,1029))):
                conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,?,?,'{}')",(1,index,team))
                for pid in ids:
                    conn.execute("INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,minutes_played,stats_json) VALUES(1,?,?,96,'{}')",(pid,index))

    def test_late_receipt_retries_unchanged_save_and_exposes_passes(self):
        path=self.fixture.root/'CmMgrC1'
        path.write_bytes(path.read_bytes()+b'mcos\x00CM_News_Result\x00momp')
        os.utime(path,(1,1))
        self.assertEqual(self.importer.scan_once(),0)
        self.assertEqual(self.importer.scan_once(),0)
        self.confirm()
        self.assertEqual(self.importer.scan_once(),1)
        self.assertEqual(self.importer.scan_once(),0)
        with self.db.connect() as conn:
            self.assertEqual(SavePossessionImporter._linked_observation(conn,self.match),(9,2))
            snapshot=dict(conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone())
            self.assertEqual(snapshot_save_passes(conn,snapshot,9)[9]['home']['through_passes_completed'],32)
            self.assertEqual(conn.execute('SELECT is_completed FROM fixture_observations').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM fc26_save_career_feed').fetchone()[0],0)
        # A genuine later snapshot can admit career context without rewriting
        # the original fixture-level save provenance into a newer observation.
        self.fixture.add_observation(snapshot=3)
        self.assertEqual(self.importer.scan_once(),1)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT snapshot_id FROM fc26_save_career_feed').fetchone()[0],3)
            self.assertEqual(conn.execute('SELECT snapshot_id FROM fc26_save_possession').fetchone()[0],2)

    def test_proof_updates_retry_without_new_snapshot_or_export(self):
        self.confirm()
        with self.db.transaction() as conn:conn.execute("UPDATE match_stat_exports SET linkage_status='ambiguous'")
        self.assertEqual(self.importer.scan_once(),0)
        with self.db.transaction() as conn:conn.execute("UPDATE match_stat_exports SET linkage_status='linked'")
        self.assertEqual(self.importer.scan_once(),1)

    def test_incomplete_mismatched_superseded_and_wrong_team_proofs_are_rejected(self):
        self.confirm()
        changes=[("UPDATE match_stat_exports SET export_status='partial_save_recovery'",),
                 ("UPDATE match_stat_exports SET pipeline_capture_id='other'",),
                 ("UPDATE match_stat_exports SET career_id=NULL",),
                 ("UPDATE match_stat_exports SET superseded_by_export_id=1",),
                 ("UPDATE hub_match_results SET home_score=2",),
                 ("UPDATE match_team_detailed_stats SET team_ea_id=999 WHERE team_index=1",),
                 ("UPDATE match_player_detailed_stats SET player_ea_id=9000 WHERE player_ea_id=1000",),
                 ("DELETE FROM match_player_detailed_stats WHERE player_ea_id=1000",)]
        with self.db.connect() as conn:
            for (sql,) in changes:
                with self.subTest(sql=sql):
                    conn.execute('SAVEPOINT control');conn.execute(sql)
                    self.assertIsNone(SavePossessionImporter._linked_observation(conn,self.match))
                    conn.execute('ROLLBACK TO control');conn.execute('RELEASE control')

    def test_conflicting_raw_score_or_other_career_is_not_overridden(self):
        self.confirm()
        self.fixture.add_observation(snapshot=3,score=9)
        with self.db.connect() as conn:self.assertIsNone(SavePossessionImporter._linked_observation(conn,self.match))
        self.fixture.add_observation(career=2,snapshot=4,fixture=10)
        with self.db.connect() as conn:self.assertIsNone(SavePossessionImporter._linked_observation(conn,self.match))

    def test_historical_cutoff_does_not_expose_later_save_anchor(self):
        self.confirm();self.importer.scan_once()
        with self.db.connect() as conn:
            snapshot=dict(conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone())
            self.assertEqual(snapshot_save_passes(conn,{**snapshot,'import_sequence':1},9),{})

    def test_hub_roles_match_participants_without_equating_the_two_clocks(self):
        self.confirm()
        self.importer.scan_once()
        state=SavedParticipation(1929,tuple(PlayerParticipation(pid,0,0,90,0) for pid in range(1000,1011)),'mflp')
        with self.db.transaction() as conn:
            self.assertEqual(persist_save_participation(conn,9,2,state),1)
            payload=json.loads(conn.execute('SELECT players_json FROM fc26_save_participation').fetchone()[0])
            self.assertEqual(payload['1000']['minutesPlayedInternal'],90)
            conn.execute('DELETE FROM fc26_save_participation')
            conn.execute('UPDATE match_player_detailed_stats SET minutes_played=0 WHERE player_ea_id=1000')
            self.assertEqual(persist_save_participation(conn,9,2,state),0)

    def test_same_watcher_cycle_confirms_hub_before_save_enrichment(self):
        events=[]
        snapshot_importer=SimpleNamespace(database=self.db)
        ms=SimpleNamespace(scan_once=lambda:(events.append('matchstats'),self.confirm()),last_linked_matches=[])
        watcher=HotFolderWatcher(snapshot_importer,match_stats_importer=ms)
        watcher.save_possession=self.importer
        with patch('atlas.watcher.read_snapshot_root',return_value=None):watcher.scan_once()
        with self.db.connect() as conn:self.assertEqual(conn.execute('SELECT COUNT(*) FROM fc26_save_possession').fetchone()[0],1)

    def test_idle_scan_leaves_save_reader_asleep_until_link_or_stable_update(self):
        links = SimpleNamespace(scan_once=lambda: None, last_linked_matches=[])
        watcher = HotFolderWatcher(SimpleNamespace(database=self.db), match_stats_importer=links)
        reads = []
        watcher.save_possession = SimpleNamespace(scan_once=lambda: reads.append("read"))
        with patch('atlas.watcher.read_snapshot_root', return_value=None):
            watcher.scan_once(read_save=False)
            watcher.scan_once(read_save=False)
            self.assertEqual(reads, [])
            links.last_linked_matches = [{"fixture_id": 9}]
            watcher.scan_once(read_save=False)
            self.assertEqual(reads, ["read"])
            links.last_linked_matches = []
            with patch('atlas.watcher.time.monotonic', return_value=10.0):
                watcher._save_changed()
                watcher.scan_once(read_save=False)
            with patch('atlas.watcher.time.monotonic', return_value=12.0):
                watcher.scan_once(read_save=False)
                watcher.scan_once(read_save=False)
        self.assertEqual(reads, ["read", "read"])

    def test_startup_rechecks_an_existing_save_after_the_settle_interval(self):
        self.confirm()
        watcher = HotFolderWatcher(SimpleNamespace(database=self.db))
        watcher.save_possession = self.importer
        with patch('atlas.watcher.threading.Thread'), \
             patch('atlas.save_directory_notifications.SaveDirectoryNotifications'), \
             patch('atlas.watcher.read_snapshot_root', return_value=None):
            with patch('atlas.watcher.time.monotonic', return_value=10.0):
                watcher.start()
                watcher.scan_once(read_save=False)
            with self.db.connect() as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM fc26_save_possession').fetchone()[0], 0)
            with patch('atlas.watcher.time.monotonic', return_value=12.0), \
                 patch.object(self.importer, 'scan_once', wraps=self.importer.scan_once) as scan:
                watcher.scan_once(read_save=False)
                watcher.scan_once(read_save=False)
                scan.assert_called_once_with()
            with self.db.connect() as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM fc26_save_possession').fetchone()[0], 1)


if __name__=='__main__':unittest.main()
