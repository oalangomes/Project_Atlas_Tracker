"""FUT-03: stage observations never imply an exact promotion date."""
from pathlib import Path
import tempfile
import unittest

from atlas.db import Database
from atlas.player_identity import player_identities
from atlas.youth_trajectory import academy_journey


class AcademyJourneyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'journey.sqlite3')
        with self.db.transaction() as conn:
            for career in (1,2):
                conn.execute("INSERT INTO careers VALUES(?,?,?,'Career',NULL,NULL,NULL,'x','x')",
                             (career,f'c{career}',f'f{career}'))
            observations = (
                (40,1,'2025-07-01',58,None,True),(3,2,'2025-07-01',60,80,True),
                (20,3,'2025-08-01',61,81,True),(8,4,'2025-08-02',62,81,False),
                (15,5,'2025-09-01',64,82,False))
            for sid,seq,day,*_ in observations:
                self.snapshot(conn,sid,seq,day)
            conn.execute("INSERT INTO entities VALUES(1,1,'player','101',40,15)")
            conn.execute("INSERT INTO entities VALUES(2,1,'team','10',40,15)")
            conn.execute("INSERT INTO entities VALUES(3,1,'player','202',40,15)")
            for sid,seq,day,overall,potential,academy in observations:
                self.player(conn,sid,overall,potential)
                if academy:
                    conn.execute("INSERT INTO youth_player_states VALUES(?,101,'Prospect',?,?,'CM','{}')",
                                 (sid,overall,potential))
            self.snapshot(conn,90,1,'2025-07-01',career=2)
            conn.execute("INSERT INTO youth_player_states VALUES(90,101,'Foreign youth',99,99,'ST','{}')")

    def snapshot(self, conn, sid, sequence, day, *, season=1, career=1):
        conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
            import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,
            exported_at_utc,content_hash,import_status,source_path,imported_at)
            VALUES(?,?,?,'1',?,?,?,0,10,'Home','x',?,'valid','x','x')""",
            (sid,career,f's{sid}',season,sequence,day,f'h{sid}'))

    def player(self, conn, sid, overall, potential, *, roster=True, name='Prospect'):
        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
            overall,potential,primary_position,raw_json) VALUES(?,1,101,?,10,?,?,'CM','{}')""",
            (sid,name,overall,potential))
        if roster:
            conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,
                player_ea_id,team_ea_id,raw_json) VALUES(?,1,2,101,10,'{}')""",(sid,))

    def read(self, sid, pid=101):
        with self.db.connect() as conn:
            conn.execute('PRAGMA query_only=ON')
            snapshot = conn.execute('SELECT * FROM snapshots WHERE id=?',(sid,)).fetchone()
            player = conn.execute('SELECT * FROM player_states WHERE snapshot_id=? AND ea_player_id=?',(sid,pid)).fetchone()
            identity = player_identities(conn,snapshot,[pid])[pid]
            return academy_journey(conn,snapshot,player,identity)

    def test_distinct_dated_stages_and_transition_keep_observation_interval(self):
        first = self.read(40)
        self.assertEqual(first['state'],'academy')
        self.assertEqual(first['academy'][0]['delta'],{'overall':None,'potential':None})
        journey = self.read(15)
        self.assertEqual(journey['state'],'professional')
        self.assertEqual([point['snapshot_id'] for point in journey['academy']],[3,20])
        self.assertEqual([point['overall'] for point in journey['academy']],[60,61])
        self.assertEqual(journey['academy'][1]['delta'],{'overall':1,'potential':1})
        self.assertEqual(journey['professional'][0]['delta'],{'overall':None,'potential':None})
        self.assertEqual(journey['professional'][1]['delta'],{'overall':2,'potential':1})
        self.assertEqual(journey['transition'],{
            'last_academy':{'snapshot_id':20,'date':'2025-08-01'},
            'first_senior':{'snapshot_id':8,'date':'2025-08-02'},'exact_promotion_date':None})

    def test_academy_absence_and_player_on_other_club_do_not_prove_promotion(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO youth_player_states VALUES(40,202,'Other',50,70,'ST','{}')")
            for sid in (40,15):
                conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                    team_ea_id,overall,potential,raw_json) VALUES(?,3,202,'Other',20,50,70,'{}')""",(sid,))
        journey = self.read(15,202)
        self.assertEqual(journey['state'],'outside_observed_stages')
        self.assertEqual(journey['professional'],[])
        self.assertIsNone(journey['transition'])
        self.assertIsNone(journey['first_captured_appearance'])

    def test_future_same_day_import_and_recycled_id_never_rewrite_previous_journey(self):
        before = self.read(15)
        with self.db.transaction() as conn:
            self.snapshot(conn,99,6,'2025-09-01')
            self.player(conn,99,50,90,name='Replacement')
            conn.execute("INSERT INTO youth_player_states VALUES(99,101,'Replacement',50,90,'CM','{}')")
        self.assertEqual(self.read(15),before)
        replacement = self.read(99)
        self.assertTrue(replacement['identity']['reusedEaId'])
        self.assertEqual([point['snapshot_id'] for point in replacement['academy']],[99])
        self.assertEqual(replacement['professional'],[])
        self.assertIsNone(replacement['transition'])

    def test_later_season_keeps_career_journey_and_positive_linked_match(self):
        with self.db.transaction() as conn:
            self.snapshot(conn,25,6,'2026-07-01',season=2)
            self.player(conn,25,65,82)
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                         "VALUES(1,1,'f1',20,10)")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                home_team_name,away_team_name,is_completed,managed_team_involved,raw_json)
                VALUES(25,1,'f1','2026-07-01','Away','Home',1,1,'{}')""")
            conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,join_status,
                player_ea_id,display_name,date,minutes_played,raw_json)
                VALUES(25,'f1','f1','joined_by_date',101,'Prospect','2026-07-01',17,'{"managed_team_id":10}')""")
        journey = self.read(25)
        self.assertEqual([point['season_index'] for point in journey['professional']],[1,1,2])
        self.assertEqual(journey['transition']['first_senior']['snapshot_id'],8)
        self.assertEqual((journey['first_captured_appearance']['fixture_id'],
                          journey['first_captured_appearance']['minutes_played']),(1,17))
        self.assertEqual(journey['appearance_scope'],'selected_snapshot_history')

    def prospect_registration(self,conn,team_id,roster_team=10):
        conn.execute("INSERT INTO entities VALUES(4,1,'player','303',40,15)")
        conn.execute("INSERT INTO entities VALUES(5,1,'team','20',40,15)")
        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
            overall,potential,primary_position,raw_json) VALUES(40,4,303,'Second prospect',10,50,75,'CM','{}')""")
        conn.execute("INSERT INTO youth_player_states VALUES(40,303,'Second prospect',50,75,'CM','{}')")
        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
            overall,potential,primary_position,raw_json) VALUES(15,4,303,'Second prospect',?,60,80,'CM','{}')""",(team_id,))
        conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,
            team_ea_id,raw_json) VALUES(15,4,?,303,?,'{}')""",(2 if roster_team==10 else 5,roster_team))

    def foreign_registration(self,conn,*,day='2025-10-01'):
        self.snapshot(conn,100,6,day)
        conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
            overall,potential,primary_position,raw_json) VALUES(100,1,101,'Prospect',20,66,83,'CM','{}')""")
        conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,
            team_ea_id,raw_json) VALUES(100,1,2,101,10,'{}')""")

    def test_conflicting_club_registration_does_not_prove_first_professional_stage(self):
        with self.db.transaction() as conn:self.prospect_registration(conn,20)
        journey=self.read(15,303)
        self.assertEqual(journey['state'],'outside_observed_stages')
        self.assertEqual(journey['professional'],[]);self.assertIsNone(journey['transition'])
        self.assertEqual(journey['academy'][0]['overall'],50)
        self.assertIsNone(journey['first_captured_appearance'])

    def test_explicit_foreign_club_point_does_not_replace_confirmed_history(self):
        before=self.read(15)
        with self.db.transaction() as conn:self.foreign_registration(conn)
        current=self.read(100)
        self.assertEqual(current['state'],'outside_observed_stages')
        for field in ('academy','professional','transition'):
            self.assertEqual(current[field],before[field])
        self.assertNotIn(66,[row['overall'] for row in current['professional']])

    def test_same_day_conflict_keeps_earlier_confirmed_observation_and_previous_cut(self):
        before=self.read(15)
        with self.db.transaction() as conn:self.foreign_registration(conn,day='2025-09-01')
        self.assertEqual(self.read(15),before)
        current=self.read(100)
        self.assertEqual(current['state'],'outside_observed_stages')
        self.assertEqual(current['professional'],before['professional'])
        self.assertEqual(current['professional'][-1]['snapshot_id'],15)

    def test_missing_player_club_is_not_an_explicit_conflict_with_managed_roster(self):
        with self.db.transaction() as conn:self.prospect_registration(conn,None)
        journey=self.read(15,303)
        self.assertEqual(journey['state'],'professional')
        self.assertEqual(journey['professional'][0]['snapshot_id'],15)
        self.assertEqual(journey['transition']['first_senior']['snapshot_id'],15)

    def test_foreign_roster_does_not_become_managed_stage_from_player_registration_alone(self):
        with self.db.transaction() as conn:self.prospect_registration(conn,10,roster_team=20)
        journey=self.read(15,303)
        self.assertEqual(journey['state'],'outside_observed_stages')
        self.assertEqual(journey['professional'],[]);self.assertIsNone(journey['transition'])

    def test_captured_earlier_appearance_survives_current_club_conflict(self):
        with self.db.transaction() as conn:
            self.foreign_registration(conn)
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(1,1,'past-match',20,10)")
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,home_team_name,
                away_team_name,is_completed,managed_team_involved,raw_json)
                VALUES(100,1,'past-match','2025-09-01','Rival','Home',1,1,'{}')""")
            conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,join_status,
                player_ea_id,display_name,date,minutes_played,raw_json)
                VALUES(100,'past-match','past-match','joined_by_date',101,'Prospect','2025-09-01',17,'{"managed_team_id":10}')""")
        journey=self.read(100)
        self.assertEqual(journey['state'],'outside_observed_stages')
        self.assertEqual((journey['first_captured_appearance']['fixture_id'],journey['first_captured_appearance']['minutes_played']),(1,17))
        self.assertEqual(journey['transition']['first_senior']['snapshot_id'],8)


if __name__ == '__main__':
    unittest.main()
