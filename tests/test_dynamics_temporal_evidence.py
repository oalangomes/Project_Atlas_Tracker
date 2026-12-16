"""Pending historical dynamics must not acquire MatchStats from later imports."""
import json
import unittest
from unittest.mock import patch

from atlas.match_stats import linked_match_export, linked_match_exports
from atlas.player_dynamics import MODEL_ID, NOISE_SEED_ID, PlayerDynamicsService
from tests import test_squad_finance as fixtures


class DynamicsTemporalEvidenceTests(unittest.TestCase):
    def setUp(self):
        # Reuse the full-schema, two-snapshot finance fixture and its ready world runs.
        fixture = fixtures.SquadFinanceTests()
        # The archived fingerprints depend on this three-player input set.
        fixture.setUp(include_uncontracted=False)
        self.addCleanup(fixture.doCleanups)
        self.db, self.dynamics = fixture.database, fixture.dynamics
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states')

    def detail(self, export, snapshot, fixture, rating, *, career=1, status='complete_participant_export', linkage='linked'):
        with self.db.transaction() as conn:
            conn.execute('INSERT OR IGNORE INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,?,?,100,200)',
                         (fixture,career,str(fixture)))
            conn.execute("""INSERT OR IGNORE INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                is_completed,managed_team_involved,raw_json) VALUES(?,?,?,'2026-01-31',1,1,'{}')""",
                (snapshot,fixture,str(fixture)))
            conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,
                snapshot_id,fixture_id,export_status,linkage_status,imported_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                (export,str(export),str(export),career,snapshot,fixture,status,linkage,'now'))
            conn.execute("""INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,
                minutes_played,game_rating,stats_json) VALUES(?,11,0,90,?,?)""",
                (export,rating,json.dumps({'npk_expected_goals':0,'expected_assists':0})))

    def evidence(self, sequence, season=0):
        with self.db.connect() as conn:
            return PlayerDynamicsService._detailed_match_evidence(conn,1,season,as_of_import_sequence=sequence)

    def states(self):
        with self.db.connect() as conn:
            # Re-insertion changes only the SQLite surrogate row ID.
            return [{key:r[key] for key in r.keys() if key!='id'} for r in conn.execute(
                'SELECT * FROM player_dynamic_states ORDER BY snapshot_id,player_ea_id')]

    def test_later_import_and_supersession_cannot_change_recalculated_earlier_state(self):
        self.detail(1,1,20,6)
        self.dynamics.ensure_snapshot(1)
        before = self.states()
        self.detail(2,2,20,9)
        with self.db.transaction() as conn:
            conn.execute('UPDATE match_stat_exports SET superseded_by_export_id=2 WHERE id=1')
            conn.execute('DELETE FROM player_dynamic_states')
        self.dynamics.ensure_snapshot(1)
        self.assertEqual(self.states(), before)
        early, later = self.evidence(1)[11], self.evidence(2)[11]
        self.assertEqual((early['matches'],early['averageRating']), (1,6))
        self.assertEqual((later['matches'],later['averageRating']), (1,9))
        with self.db.connect() as conn:
            for cutoff, expected in ((1,1),(2,2)):
                batch = linked_match_exports(conn,1,0,cutoff)
                single = linked_match_export(conn,20,career_id=1,season_index=0,as_of_import_sequence=cutoff)
                self.assertEqual(batch[20]['id'], expected)
                self.assertEqual(single['id'], expected)

    def test_one_eligible_export_per_fixture_excludes_partial_and_unlinked_records(self):
        self.detail(1,1,20,6)
        self.detail(2,2,20,10,status='partial')
        self.detail(3,2,30,10,linkage='pending')
        self.detail(4,2,40,7,status='participant_export_complete_with_unresolved_nonparticipant')
        self.detail(5,2,40,8)
        data = self.evidence(2)[11]
        self.assertEqual(data['matches'],2)
        self.assertEqual(data['minutes'],180)
        self.assertEqual(data['averageRating'],7)
        with self.db.connect() as conn:
            batch = linked_match_exports(conn,1,0,2)
            self.assertEqual({fid:row['id'] for fid,row in batch.items()}, {20:1,40:5})
            for fid,row in batch.items():
                single = linked_match_export(conn,fid,career_id=1,season_index=0,as_of_import_sequence=2)
                self.assertEqual(row['id'],single['id'])
        self.assertEqual(self.evidence(0), {})

    def test_pending_chain_is_identical_whether_newest_or_oldest_is_opened_first(self):
        self.detail(1,1,20,6)
        self.detail(2,2,30,9)
        self.dynamics.ensure_snapshot(2)
        newest_first = self.states()
        with self.db.transaction() as conn:
            conn.execute('DELETE FROM player_dynamic_states')
        self.dynamics.ensure_snapshot(1)
        self.dynamics.ensure_snapshot(2)
        self.assertEqual(self.states(),newest_first)
        states = {(r['snapshot_id'],r['player_ea_id']):r for r in newest_first}
        first = json.loads(states[1,11]['breakdown_json'])
        second = json.loads(states[2,11]['breakdown_json'])
        self.assertEqual(first['seasonPerformance']['detailedMatchEvidence']['matches'],1)
        self.assertEqual(second['seasonPerformance']['detailedMatchEvidence']['matches'],2)
        self.assertEqual(second['previousDelta'],states[1,11]['dynamic_delta'])
        self.assertEqual(NOISE_SEED_ID,'atlas-dynamic-performance-v3')

    def test_model_revision_regenerates_legacy_states_without_reusing_v12(self):
        self.dynamics.ensure_snapshot(2)
        with self.db.transaction() as conn:
            conn.execute("UPDATE player_dynamic_states SET model_version='atlas-dynamic-performance-v12'")
        with patch.object(self.dynamics,'_detailed_match_evidence',wraps=self.dynamics._detailed_match_evidence) as load:
            self.dynamics.ensure_snapshot(2)
        self.assertEqual(load.call_count,2)
        self.assertEqual({r['model_version'] for r in self.states()},{MODEL_ID})
        self.assertEqual(MODEL_ID,'atlas-dynamic-performance-v13')

    def test_career_and_season_are_scoped_before_selecting_latest_exports(self):
        self.detail(1,1,20,6)
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(2,'b','b','B','now','now')")
            for sid,career,season in ((3,2,0),(4,1,1)):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,
                    season_index,import_sequence,career_date,career_date_sort,exported_at_utc,
                    content_hash,import_status,source_path,imported_at)
                    VALUES(?,?,?,'1',?,2,'2026-03-01',0,'now',?,'valid','test','now')""",
                    (sid,career,str(sid),season,str(sid)))
        self.detail(2,3,30,10,career=2)
        self.detail(3,4,40,9)
        self.assertEqual(self.evidence(2)[11]['averageRating'],6)
        self.assertEqual(self.evidence(2,season=1)[11]['averageRating'],9)


if __name__ == '__main__':
    unittest.main()
