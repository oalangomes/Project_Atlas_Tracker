"""Research gates must not turn one penalty-free match into formula equivalence."""
import json
from pathlib import Path
import sqlite3
from struct import pack_into
import tempfile
import unittest
from contextlib import redirect_stderr
import io
from unittest.mock import patch

from atlas.db import Database
from atlas.save_xg_reconciliation import saved_xg_observation, reconcile_saved_xg, reconciliation_matrix
from test_fc26_save_possession import make_save


class SavedXgReconciliationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "xg.sqlite3")
        self.conn = self.db.connect()
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'a','a','A','','');
            INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,career_date,career_date_sort,
                managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
                VALUES(1,1,'1','1',1,'2026-03-18',20260318,1929,'',1,'1','valid','',''),
                      (2,1,'2','1',1,'2026-03-18',20260318,361,'',2,'2','valid','','');
            INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(9,1,'f',1929,361);
            INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,home_score,away_score,is_completed,managed_team_involved,raw_json)
                VALUES(1,9,'f','2026-03-17',1,0,1,1,'{}'),(2,9,'f','2026-03-17',1,0,1,1,'{}');
            INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,snapshot_id,
                export_status,linkage_status,team0_ea_id,team1_ea_id,imported_at)
                VALUES(1,'1','1',1,9,1,'complete_participant_export','linked',1929,361,'');
        """)
        for side, team in ((0,1929),(1,361)):
            self.conn.execute("INSERT INTO match_team_detailed_stats VALUES(1,?,?,?)",(side,team,json.dumps({"npk_expected_goals":2-side,"penalties_committed":0})))
            for slot in range(18):
                stats={"npk_expected_goals":2-side if slot==0 else 0,"minutes_played":90,"pk_goals":0,"own_goals":0}
                self.conn.execute("INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,stats_json) VALUES(1,?,?,?)",(1000+18*side+slot,side,json.dumps(stats)))
        self.data=bytearray(make_save())
        start=len(b"FBCHUNKS")
        for side in (0,1):
            pack_into("<f",self.data,start+0x11+side*0xC0,2-side)
            pack_into("<f",self.data,start+0x198+side*18*0x92+0x74,2-side)

    def test_recorded_zero_and_participant_identity_at_real_schema(self):
        item=reconcile_saved_xg(self.conn,1,1,bytes(self.data))
        self.assertEqual(item["status"],"comparable")
        self.assertEqual(item["cases"],{"penalty":False,"ownGoal":False,"venue":"home"})
        self.assertEqual(item["sides"][0]["participants"][1]["savedDirectXg"],0)
        matrix=reconciliation_matrix([item,item])
        self.assertEqual(len(matrix["missingCases"]),5)
        self.assertEqual(len(matrix["cells"][0]["fixtures"]),1)
        self.assertFalse(matrix["formulaEquivalenceEstablished"])

    def test_penalty_and_own_goal_stay_distinct_from_npk_without_changing_formula(self):
        self.conn.execute("UPDATE match_team_detailed_stats SET stats_json=? WHERE team_index=0",(json.dumps({"npk_expected_goals":1.3,"penalties_committed":0}),))
        self.conn.execute("UPDATE match_team_detailed_stats SET stats_json=? WHERE team_index=1",(json.dumps({"npk_expected_goals":1,"penalties_committed":1}),))
        self.conn.execute("UPDATE match_player_detailed_stats SET stats_json=? WHERE player_ea_id=1000",(json.dumps({"npk_expected_goals":1.3,"pk_goals":1,"own_goals":1}),))
        item=reconcile_saved_xg(self.conn,1,2,bytes(self.data))
        self.assertEqual(item["cases"],{"penalty":True,"ownGoal":True,"venue":"away"})
        self.assertAlmostEqual(item["sides"][0]["savedMinusNpk"],0.7)
        self.assertEqual(item["sides"][0]["atlasDerivedExpectedGoals"],2)
        self.assertTrue(item["seriesRemainSeparate"])

    def test_missing_counts_never_imply_penalty_free_or_own_goal_free(self):
        self.conn.execute("UPDATE match_team_detailed_stats SET stats_json='{}'")
        self.conn.execute("UPDATE match_player_detailed_stats SET stats_json='{}'")
        item=reconcile_saved_xg(self.conn,1,1,bytes(self.data))
        self.assertEqual(item["status"],"partial")
        self.assertIsNone(item["cases"]["penalty"])
        self.assertIsNone(item["cases"]["ownGoal"])
        self.assertEqual(len(reconciliation_matrix([item])["missingCases"]),6)

    def test_future_export_invalid_save_wrong_career_and_participant_mismatch(self):
        self.assertIsNone(saved_xg_observation(bytes(self.data[:-4])))
        with self.assertRaises(ValueError): reconcile_saved_xg(self.conn,2,1,bytes(self.data))
        self.conn.execute("UPDATE match_stat_exports SET snapshot_id=2")
        self.assertEqual(reconcile_saved_xg(self.conn,1,1,bytes(self.data))["reason"],"no_eligible_matchstats")
        self.conn.execute("UPDATE match_stat_exports SET snapshot_id=1")
        self.conn.execute("UPDATE match_player_detailed_stats SET player_ea_id=999999 WHERE player_ea_id=1000")
        self.assertEqual(reconcile_saved_xg(self.conn,1,1,bytes(self.data))["reason"],"participant_identity_not_reconciled")

    def test_invalid_float_and_player_sum_disagreement_stay_partial(self):
        for value in (float("nan"),float("inf"),-1,8):
            pack_into("<f",self.data,len(b"FBCHUNKS")+0x11,value)
            item=reconcile_saved_xg(self.conn,1,1,bytes(self.data))
            self.assertEqual(item["status"],"partial")
            self.assertFalse(item["sides"][0]["savedTeamPlayerSumAgrees"])
            json.dumps(item,allow_nan=False)

    def test_cli_is_read_only_and_refuses_overwriting_inputs(self):
        from scripts.reconcile_saved_xg import main
        self.conn.commit()
        folder = self.db.path.parent
        save = folder / "CmMgrTest"
        save.write_bytes(self.data)
        output = folder / "audit.json"
        argv = ["audit","--database",str(self.db.path),"--career-id","1","--snapshot-id","1",
                "--save",str(save),"--output",str(output)]
        before = self.db.path.read_bytes()
        with patch("sys.argv",argv), patch("builtins.print"):
            main()
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["matrix"]["states"],{"comparable":1})
        self.assertEqual(before,self.db.path.read_bytes())
        for protected in (save,self.db.path,Path(str(self.db.path)+"-wal")):
            with patch("sys.argv",argv[:-1]+[str(protected)]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): main()

    def test_full_case_coverage_still_requires_semantic_review(self):
        observations = []
        base = reconcile_saved_xg(self.conn,1,1,bytes(self.data))
        for index,(penalty,own_goal,venue) in enumerate(((False,False,"home"),(False,False,"away"),
                (True,False,"home"),(True,False,"away"),(False,True,"home"),(False,True,"away"))):
            observations.append({**base,"fixtureId":100+index,"cases":{"penalty":penalty,"ownGoal":own_goal,"venue":venue}})
        matrix = reconciliation_matrix(observations)
        self.assertTrue(matrix["allCasesObserved"])
        self.assertEqual(matrix["missingCases"],[])
        self.assertFalse(matrix["formulaEquivalenceEstablished"])


if __name__ == "__main__": unittest.main()
