from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from struct import pack_into
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from atlas.db import Database
from atlas.save_field_parity import audit_saved_fields, parity_markdown
from test_fc26_save_possession import make_save, make_participation_block


class SaveFieldParityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Database(self.root / 'audit.sqlite3')
        self.conn = self.db.connect()
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                VALUES(1,'a','a','A','',''),(2,'b','b','B','','');
            INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,career_date,
                career_date_sort,managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
                VALUES(40,1,'40','1',1,'2026-03-18',20260318,1929,'',1,'40','valid','',''),
                (3,1,'3','1',1,'2026-03-19',20260319,1929,'',2,'3','valid','',''),
                (20,2,'20','1',1,'2026-03-18',20260318,1929,'',1,'20','valid','',''),
                (8,1,'8','1',2,'2027-03-18',20270318,1929,'',3,'8','valid','','');
            INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(9,1,'f',1929,361);
            INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,home_score,away_score,is_completed,managed_team_involved,raw_json)
                VALUES(40,9,'f','2026-03-17',1,0,1,1,'{}'),(3,9,'f','2026-03-17',1,0,1,1,'{}'),
                (8,9,'f','2026-03-17',1,0,1,1,'{}');
        """)
        self.data = bytearray(make_save())
        start = 8
        self.team_stats = {}
        self.player_stats = {}
        for side, total, completed in ((0,138,114),(1,155,136)):
            team = start + 0x11 + side * 0xC0
            for slot, value in ((10,5 if side == 0 else 0),(11,2 if side == 0 else 0),(25,3),
                                (2,2),(40,1),(43,1),(44,3),(45,2),(47,1)):
                pack_into('<I',self.data,team + slot * 4,value)
            self.team_stats[side] = {'passes':total,'passes_completed':completed,'key_passes':3,
                'crosses_attempted':5 if side == 0 else 0,'crosses_delivered':2 if side == 0 else 0,
                'passes_intercepted':0,'offsides':1,'offside_passes':1,'tracker_completed_through_passes_including_lobbed':35 if side == 0 else 32,
                'shots':2,'shots_on_target':1,'blocks':1,'clearances':3,'aerial_duels_won':2,'saves':1}
            for index in range(18):
                pid = 1000 + side * 18 + index
                offset = start + 0x198 + (side * 18 + index) * 0x92
                ptotal = 100 if index == 0 else total-100 if index == 1 else 0
                pcompleted = (80 if side == 0 else 90) if index == 0 else completed-(80 if side == 0 else 90) if index == 1 else 0
                through = (32 if side == 0 else 28) if index == 0 else 0
                lobbed = (3 if side == 0 else 4) if index == 0 else 0
                values = {0x1C:int(index == 2),0x14:ptotal,0x3C:pcompleted,0x4C:through,0x50:lobbed,
                    0x40:5 if index == 0 and side == 0 else 0,0x44:2 if index == 0 and side == 0 else 0,
                    0x54:3 if index == 0 else 0,0x64:2 if index == 0 else 0,0x68:1 if index == 0 else 0,
                    0x70:1 if index == 0 else 0,0x78:1 if index == 0 else 0,0x7C:3 if index == 0 else 0,
                    0x80:4 if index == 0 else 0,0x84:2 if index == 0 else 0}
                for field,value in values.items():pack_into('<I',self.data,offset+field,value)
                if index < 11:
                    self.player_stats[pid] = {'passes':ptotal,'passes_completed':pcompleted,'key_passes':3 if index == 0 else 0,
                        'crosses_attempted':5 if index == 0 and side == 0 else 0,'crosses_delivered':2 if index == 0 and side == 0 else 0,
                        'passes_intercepted':0,'offsides':int(index == 2),'offside_passes':int(index == 0),'tracker_completed_through_passes_including_lobbed':through+lobbed,
                        'shots':2 if index == 0 else 0,'shots_on_target':1 if index == 0 else 0,
                        'shots_off_target_derived':1 if index == 0 else 0,'shots_blocked':0,'blocks':1 if index == 0 else 0,
                        'clearances':3 if index == 0 else 0,'aerial_duels_attempted':4 if index == 0 else 0,
                        'aerial_duels_won':2 if index == 0 else 0,'minutes_played':96}
        self.data += self.participation()
        self.add_export(1,40)

    def participation(self,team=1929,first=1000):
        block=bytearray(make_participation_block(11))
        for offset in (11,16):pack_into('<I',block,offset,team)
        for index in range(11):
            offset=26+90*index
            pack_into('<I',block,offset,first+index)
            block[offset+0x4F]=0;block[offset+0x50]=90;block[offset+0x58]=0
        return block

    def add_export(self,eid,snapshot):
        self.conn.execute("""INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,
            snapshot_id,export_status,linkage_status,team0_ea_id,team1_ea_id,imported_at)
            VALUES(?,?,?,1,9,?,'complete_participant_export','linked',1929,361,'')""",(eid,str(eid),str(eid),snapshot))
        for side,team in ((0,1929),(1,361)):
            self.conn.execute('INSERT INTO match_team_detailed_stats VALUES(?,?,?,?)',(eid,side,team,json.dumps(self.team_stats[side])))
            for pid,stats in self.player_stats.items():
                if (pid-1000)//18==side:
                    self.conn.execute('INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,stats_json) VALUES(?,?,?,?)',
                        (eid,pid,side,json.dumps(stats)))

    def audit(self,cut=40):
        return audit_saved_fields(self.conn,1,cut,bytes(self.data))

    def field(self,result,key,player=None,team=1929):
        return next(r for r in result['fields'] if r['field']==key and r['playerEaId']==player and r['teamEaId']==team)

    def test_zero_undefined_rates_unused_slots_and_internal_clock_are_distinct(self):
        result=self.audit()
        self.assertEqual(result['status'],'compared')
        self.assertEqual(self.field(result,'offsides',1002)['state'],'equal')
        self.assertEqual(self.field(result,'offsides',1002)['savedValue'],1)
        self.assertEqual(self.field(result,'offsides',1000)['savedValue'],0)
        self.assertEqual(self.field(result,'shots_blocked',1000)['savedValue'],0)
        self.assertEqual(self.field(result,'shots_blocked',1000)['state'],'equal')
        self.assertEqual(self.field(result,'pass_accuracy_pct_derived',1002)['state'],'missing_both')
        self.assertEqual(result['participantCoverage']['matchStatsPlayers'],22)
        self.assertEqual(len(result['participantCoverage']['unconfirmedSaveSlotIds']),14)
        self.assertFalse(any(r['playerEaId']==1017 for r in result['fields']))
        minutes=self.field(result,'minutes_played',1000)
        self.assertEqual((minutes['savedValue'],minutes['matchStatsValue'],minutes['numericDifference']),(90,96,-6))
        self.assertEqual(minutes['state'],'not_comparable')
        self.assertFalse(minutes['comparableDefinition'])
        self.assertEqual(self.field(result,'entry_minute',1000)['state'],'not_applicable')
        self.assertFalse(result['xgEquivalenceEstablished'])

    def test_field_divergence_missing_save_and_missing_matchstats_do_not_hide_other_values(self):
        stats=dict(self.team_stats[0],key_passes=4,passes_completed=100)
        stats.pop('blocks')
        self.conn.execute('UPDATE match_team_detailed_stats SET stats_json=? WHERE team_index=0',(json.dumps(stats),))
        pack_into('<I',self.data,8+0x11+11*4,999) # rejected cross completion; other fields remain usable
        result=self.audit()
        self.assertEqual(self.field(result,'key_passes')['numericDifference'],-1)
        self.assertEqual(self.field(result,'key_passes')['state'],'different')
        self.assertEqual(self.field(result,'crosses_delivered')['state'],'missing_save')
        self.assertEqual(self.field(result,'blocks')['state'],'missing_matchstats')
        rate=self.field(result,'pass_accuracy_pct_derived')
        self.assertAlmostEqual(rate['numericDifference'],10.1)
        self.assertEqual(rate['differenceUnit'],'percentage_points')
        self.assertEqual(self.field(result,'shots')['state'],'equal')

    def test_cutoff_supersession_season_and_missing_matchstats_are_respected(self):
        self.add_export(2,3)
        self.conn.execute('UPDATE match_stat_exports SET superseded_by_export_id=2 WHERE id=1')
        self.assertEqual(self.audit()['matchStatsSource']['exportId'],1)
        self.assertEqual(self.audit(3)['matchStatsSource']['exportId'],2)
        self.assertEqual(self.audit(8)['status'],'save_only')
        self.conn.execute("UPDATE match_stat_exports SET export_status='partial'")
        result=self.audit()
        self.assertEqual(result['reason'],'no_eligible_matchstats')
        self.assertEqual(self.field(result,'shots')['state'],'missing_matchstats')
        with self.assertRaises(ValueError):audit_saved_fields(self.conn,2,40,bytes(self.data))
        self.assertEqual(audit_saved_fields(self.conn,2,20,bytes(self.data))['reason'],'no_matching_fixture_at_cutoff')

    def test_away_management_and_observed_team_indices_do_not_use_home_order(self):
        self.conn.execute('UPDATE snapshots SET managed_team_ea_id=361 WHERE id=40')
        self.conn.execute('UPDATE match_team_detailed_stats SET team_index=team_index+10')
        self.conn.execute('UPDATE match_team_detailed_stats SET team_index=11-team_index')
        self.conn.execute('UPDATE match_player_detailed_stats SET team_index=1-team_index')
        self.data=bytearray(make_save())+self.participation(361,1018)
        result=self.audit()
        self.assertEqual(result['status'],'compared')
        self.assertEqual(result['participation']['teamEaId'],361)
        self.assertEqual(self.field(result,'role',1018,361)['savedValue'],'starter_finished')

    def test_duplicate_and_wrong_side_identities_never_emit_field_comparisons(self):
        original=bytes(self.data)
        pack_into('<I',self.data,8+0x198+17*0x92,1000)
        result=self.audit()
        self.assertEqual(result['reason'],'duplicate_save_player_identity')
        self.assertEqual(result['fields'],[])
        self.data=bytearray(original)
        self.conn.execute('UPDATE match_player_detailed_stats SET team_index=1 WHERE player_ea_id=1000')
        self.assertEqual(self.audit()['reason'],'participant_identity_not_reconciled')

    def test_invalid_values_and_unsupported_saves_remain_explicit_and_json_safe(self):
        stats=dict(self.team_stats[0],key_passes=float('nan'))
        self.conn.execute('UPDATE match_team_detailed_stats SET stats_json=? WHERE team_index=0',(json.dumps(stats),))
        result=self.audit()
        row=self.field(result,'key_passes')
        self.assertEqual(row['state'],'invalid_value')
        self.assertEqual(row['invalidSources'],['matchstats'])
        self.assertIsNone(row['matchStatsValue'])
        json.dumps(result,allow_nan=False)
        self.assertEqual(audit_saved_fields(self.conn,1,40,b'unsupported')['reason'],'unsupported_or_unreconciled_save_structure')

    def test_ambiguous_fixture_and_transaction_failure_preserve_factory_and_pending_work(self):
        self.conn.execute('INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(10,1,\'g\',1929,361)')
        self.conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,home_score,away_score,is_completed,managed_team_involved,raw_json) VALUES(40,10,'g','2026-03-17',1,0,1,1,'{}')")
        before=self.conn.total_changes
        self.assertEqual(self.audit()['reason'],'ambiguous_fixture')
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.conn.total_changes,before)
        self.assertIs(self.conn.row_factory,sqlite3.Row)
        self.conn.row_factory=None
        with self.assertRaises(ValueError):audit_saved_fields(self.conn,99,40,bytes(self.data))
        self.assertIsNone(self.conn.row_factory)

    def test_unused_cumulative_counters_do_not_generate_deltas_and_mflp_set_gaps_are_visible(self):
        before=self.audit()
        offset=self.data.find(b'mflp\x01\x01')+26
        # Hub mflp TOTAL_STARTS_OFFSET; neither jumps nor resets date an appearance.
        for counter in (999999,0):
            pack_into('<I',self.data,offset+0x41,counter)
            after=self.audit()
            self.assertFalse(after['cumulativeCounterDeltasUsed'])
            self.assertEqual(before['fields'],after['fields'])
        pack_into('<I',self.data,offset,1011) # valid MXIF slot, absent from MatchStats participants
        result=self.audit()
        self.assertEqual(result['participation']['state'],'participant_sets_differ')
        self.assertEqual(self.field(result,'minutes_played',1000)['state'],'missing_save')
        self.data=bytearray(make_save())+bytearray(make_participation_block(16,overlap=True))
        result=self.audit()
        self.assertNotIn('replacedPlayerEaId',json.dumps(result))
        self.assertEqual(self.field(result,'entry_minute',1011)['savedValue'],68)

    def test_cli_json_markdown_flags_and_source_files_are_preserved(self):
        self.conn.commit()
        source=self.root/'save';source.write_bytes(self.data)
        output,markdown=self.root/'report.json',self.root/'report.md'
        script=Path(__file__).resolve().parents[1]/'scripts/audit_save_fields.py'
        args=[sys.executable,str(script),'--database',str(self.db.path),'--career-id','1','--snapshot-id','40',
              '--save',str(source),'--output']
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.db.path,source)}
        flags={'ATLAS_SAVE_PASSING_COMPARISON':'0','ATLAS_SAVE_SHOOTING_DEFENDING_COMPARISON':'0','ATLAS_SAVE_SHOOTING_DEFENDING_FALLBACK':'0'}
        with patch.dict(os.environ,flags):
            run=subprocess.run(args+[str(output),'--markdown',str(markdown)],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertTrue(all(os.environ[k]==v for k,v in flags.items()))
        report=json.loads(output.read_text(encoding='utf-8'))
        self.assertFalse(any(report['observations'][0]['featureFlags'].values()))
        self.assertEqual(markdown.read_text(encoding='utf-8'),parity_markdown(report))
        for target in (source,self.db.path,Path(str(self.db.path)+'-wal')):
            rejected=subprocess.run(args+[str(target)],capture_output=True,text=True)
            self.assertNotEqual(rejected.returncode,0)
        self.assertEqual(before,{p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before})


if __name__=='__main__':unittest.main()
