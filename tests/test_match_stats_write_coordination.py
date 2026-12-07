"""MatchStats proof selection and status publication wait for real disposable resets."""
from contextlib import contextmanager
import json
import threading
import unittest
from unittest.mock import patch

from atlas.match_stats_importer import MatchStatsImporter
from tests import test_commission_write_coordination as coordination


class MatchStatsWriteCoordinationTests(unittest.TestCase):
    def setUp(self):
        self.harness=coordination.CommissionWriteCoordinationTests();self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        self.fixture=self.harness.fixture;self.db=self.harness.db
        self.importer=MatchStatsImporter(self.db)

    def pending(self,summary=None,**fields):
        values={'external_export_id':'controlled-pending','content_hash':'controlled-pending',
                'imported_at':'2000-01-01','linkage_status':'unlinked',
                'raw_summary_json':json.dumps(summary or {}),'export_status':'complete_participant_export',**fields}
        with self.db.transaction() as conn:
            cursor=conn.execute(f"INSERT INTO match_stat_exports({','.join(values)}) VALUES({','.join('?' for _ in values)})",tuple(values.values()))
            return cursor.lastrowid

    def status(self,eid):
        with self.db.connect() as conn:
            row=conn.execute('SELECT * FROM match_stat_exports WHERE id=?',(eid,)).fetchone()
            return dict(row) if row else None

    def candidate(self,sid):
        with self.db.transaction() as conn:
            fid=conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,'reconcile-candidate',10,20)",
                             (self.fixture.a1.career_id,)).lastrowid
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                managed_team_involved,is_completed,home_score,away_score,raw_json)
                VALUES(?,?,'reconcile-candidate','2026-01-01',1,1,1,0,'{}')""",(sid,fid))
            conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,
                player_ea_id,date,minutes_played,raw_json) VALUES(?,'candidate-player','reconcile-candidate',7,'2026-01-01',90,'{}')""",(sid,))
        return fid

    def participants(self,eid):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,minutes_played,stats_json) VALUES(?,7,0,90,'{}')",(eid,))
            for team,goals in ((0,1),(1,0)):
                conn.execute('INSERT INTO match_team_detailed_stats(export_id,team_index,stats_json) VALUES(?,?,?)',
                             (eid,team,json.dumps({'goals_derived':goals,'own_goals':0})))

    def test_required_career_status_waits_for_reset_and_is_not_lost(self):
        eid=self.pending();self.assertFalse(self.harness.during_reset(lambda:self.importer.reconcile_export(eid)))
        self.assertEqual(self.status(eid)['linkage_status'],'career_required')

    def test_invalid_career_status_waits_for_reset_and_is_not_lost(self):
        eid=self.pending({'career_id':999999})
        self.assertFalse(self.harness.during_reset(lambda:self.importer.reconcile_export(eid)))
        self.assertEqual(self.status(eid)['linkage_status'],'career_invalid')

    def test_retained_candidate_is_selected_after_reset_with_scoreline_and_mapping_unchanged(self):
        sid=self.fixture.a1.database_snapshot_id;fid=self.candidate(sid)
        eid=self.pending({'career_id':self.fixture.a1.career_id});self.participants(eid)
        self.assertTrue(self.harness.during_reset(lambda:self.importer.reconcile_export(eid)))
        current=self.status(eid)
        self.assertEqual((current['snapshot_id'],current['fixture_id'],current['team0_ea_id'],current['team1_ea_id']),
                         (sid,fid,10,20))
        self.assertEqual(current['linkage_status'],'linked');self.assertAlmostEqual(current['linkage_confidence'],0.86)
        self.assertEqual(current['linkage_method'],'roster_and_scoreline')
        self.assertTrue(self.importer.reconcile_export(eid));self.assertEqual(self.status(eid),current)

    def test_removed_candidate_is_never_used_for_a_retained_pending_export(self):
        self.candidate(self.fixture.a2.database_snapshot_id)
        eid=self.pending({'career_id':self.fixture.a1.career_id});self.participants(eid)
        before=self.status(eid)
        self.assertFalse(self.harness.during_reset(lambda:self.importer.reconcile_export(eid)))
        self.assertEqual(self.status(eid),before)

    def test_removed_export_does_not_reappear_or_claim_a_link(self):
        eid=self.pending({'career_id':self.fixture.a1.career_id},career_id=self.fixture.a1.career_id,
                         snapshot_id=self.fixture.a2.database_snapshot_id)
        self.assertFalse(self.harness.during_reset(lambda:self.importer.reconcile_export(eid)))
        self.assertIsNone(self.status(eid))

    def test_hub_promotion_does_not_select_a_confirmation_removed_by_reset(self):
        a1=self.fixture.a1.database_snapshot_id;a2=self.fixture.a2.database_snapshot_id
        with self.db.transaction() as conn:
            fid=conn.execute("INSERT INTO fixtures(career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,'hub-guard',10,20)",
                             (self.fixture.a1.career_id,)).lastrowid
            for sid,complete in ((a1,0),(a2,1)):
                conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                    managed_team_involved,is_completed,home_score,away_score,raw_json)
                    VALUES(?,?,'hub-guard','2026-01-01',1,?,1,0,'{}')""",(sid,fid,complete))
            conn.execute("""INSERT INTO hub_match_results(snapshot_id,fixture_id,capture_id,home_score,away_score,managed_team_result)
                VALUES(?,?,'controlled-hub',1,0,'W')""",(a1,fid))
        eid=self.pending(career_id=self.fixture.a1.career_id,snapshot_id=a1,fixture_id=fid,
                         linkage_method='hub_fixture_verified',linkage_status='linked')
        before=self.status(eid)
        self.harness.during_reset(lambda:self.importer._promote_hub_links())
        self.assertEqual(self.status(eid),before)

    def test_pending_queue_releases_the_guard_between_exports(self):
        one=self.pending({'career_id':999},external_export_id='one',content_hash='one')
        two=self.pending({'career_id':999},external_export_id='two',content_hash='two')
        guard=self.db.write_guard;events=[]
        @contextmanager
        def observed():
            events.append('enter')
            with guard():yield
            events.append('exit')
        with patch.object(self.db,'write_guard',side_effect=observed):self.importer.reconcile_pending()
        self.assertEqual(events,['enter','exit','enter','exit','enter','exit'])
        self.assertEqual(self.status(one)['linkage_status'],'career_invalid')
        self.assertEqual(self.status(two)['linkage_status'],'career_invalid')

    def test_exception_releases_the_guard_for_another_writer(self):
        with patch.object(self.importer,'_link_by_pipeline_capture',side_effect=ValueError('controlled')):
            with self.assertRaisesRegex(ValueError,'controlled'):self.importer.reconcile_export(999)
        completed=threading.Event();errors=[]
        def peer():
            try:
                with self.db.transaction() as conn:
                    conn.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('unit','info','after-failure','unit')")
                completed.set()
            except Exception as exc:errors.append(exc)
        thread=threading.Thread(target=peer,daemon=True);thread.start();self.assertTrue(completed.wait(3));thread.join(3)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[])


if __name__=='__main__':unittest.main()
