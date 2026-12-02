import json
import sqlite3
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.player_comparison import compare_players
from atlas.player_attributes import ATTRIBUTE_KEYS, recorded_attributes
from atlas.server_http import ApiHandler


class ComparisonFiltersTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE snapshots(id,career_id,season_index,import_sequence,career_date);
            CREATE TABLE roster_states(snapshot_id,team_ea_id,player_ea_id,primary_position);
            CREATE TABLE player_states(snapshot_id,ea_player_id,display_name,overall,potential,primary_position,
                                       raw_json,height,weight,preferred_foot_id,contract_valid_until);
            CREATE TABLE contract_states(snapshot_id,player_ea_id,wage);
            CREATE TABLE team_states(snapshot_id,ea_team_id,league_ea_id);
            CREATE TABLE league_states(snapshot_id,ea_league_id,country_id,level);
            CREATE TABLE fixtures(id,career_id,home_team_ea_id,away_team_ea_id,fixture_key,competition_object_id);
            CREATE TABLE fixture_observations(snapshot_id,fixture_id,date,home_team_name,away_team_name,competition_name,is_completed);
            CREATE TABLE player_match_performances(snapshot_id,player_ea_id,fixture_key,minutes_played,rating,
                                                   actual_position,actual_position_source,raw_json,artificial_key);
            CREATE TABLE match_team_detailed_stats(export_id,team_index,team_ea_id);
            CREATE TABLE match_player_detailed_stats(export_id,team_index,player_ea_id,stats_json);
            CREATE TABLE fc26_save_possession(fixture_id,snapshot_id,mxif_sha256);
            CREATE TABLE fc26_save_participation(fixture_id,team_ea_id,mflp_sha256,players_json);
            INSERT INTO snapshots VALUES (1,1,1,1,'2026-03-01'),(2,1,1,2,'2026-04-20'),
                (3,1,1,3,'2026-04-25'),(4,2,1,1,'2026-03-31'),(5,1,2,1,'2026-03-31');
            INSERT INTO roster_states VALUES (2,1,31,'ST'),(2,1,32,'ST');
            INSERT INTO contract_states VALUES (2,31,1250);
        """)
        self.snapshot = {"id":2,"career_id":1,"season_index":1,"import_sequence":2,
                         "career_date":"2026-04-20","managed_team_ea_id":1}
        for sid, ovr in [(1,60),(2,62),(3,99),(4,98),(5,97)]:
            for pid in (31,32):
                self.conn.execute("INSERT INTO player_states VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (sid,pid,str(pid),ovr,80,'ST',json.dumps({"weak_foot":"4","skill_moves":"3","position_2":"CAM"}),180,75,2,'2028'))
        for tid, level, country in [(1,2,10),(2,1,10),(3,2,10),(4,3,10),(5,1,20)]:
            self.conn.execute("INSERT INTO team_states VALUES (1,?,?)",(tid,tid))
            self.conn.execute("INSERT INTO league_states VALUES (1,?,?,?)",(tid,country,level))
        self.details = {31:[],32:[]}
        for fid, rival, competition in [(1,2,5),(2,3,5),(3,4,6),(4,5,5),(5,2,5)]:
            self.conn.execute("INSERT INTO fixtures VALUES (?,1,1,?,?,?)",(fid,rival,str(fid),competition))
            date = '2026-04-25' if fid == 5 else f'2026-04-0{fid}'
            self.conn.execute("INSERT INTO fixture_observations VALUES (2,?,?, 'Club','Rival','Competition',1)",(fid,date))
            self.conn.execute("INSERT INTO match_team_detailed_stats VALUES (?,0,1)",(fid,))
            for pid in (31,32):
                role = 'CAM' if fid == 3 else 'ST'
                self.conn.execute("INSERT INTO player_match_performances VALUES (2,?,?,90,7,?,?,'{\"managed_team_id\":1}',?)",
                                  (pid,str(fid),role,'career_playerlastmatchhistory_latest_match',f'{fid}-{pid}'))
                self.details[pid].append({"fixtureKey":str(fid),"fixtureId":fid,"exportId":fid,"snapshotId":2,"teamIndex":0,
                                          "stats":{"minutes_played":90,"goals_derived":1,"assists":1}})
            starter, substitute = (31,32) if fid % 2 else (32,31)
            for slot,pid in enumerate([starter,*range(100,110),substitute]):
                if fid != 4 or slot != 10:  # incomplete XI must not classify utilization
                    self.conn.execute("INSERT INTO match_player_detailed_stats VALUES (?,0,?,?)",
                                      (fid,pid,json.dumps({"array_index":slot})))
        self.mock = patch('atlas.player_comparison.detailed_player_matches', side_effect=lambda _c,_career,pid,**kw:self.details[pid])
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def compare(self, **filters):
        return compare_players(self.conn,self.snapshot,31,32,**filters)

    def test_all_is_default_and_does_not_require_a_shared_position(self):
        result = self.compare()
        self.assertEqual(result['position'],'')
        self.assertEqual(result['players'][0]['filteredSummary']['games'],4)
        self.assertEqual(result['players'][0]['unknownCounts']['utilization'],1)
        self.assertEqual(result['players'][0]['unknownCounts']['opponentDivision'],1)
        self.assertEqual(result['sharedFilteredFixtures'],[1,2,3,4])

    def test_intersection_of_position_utilization_competition_and_division(self):
        result = self.compare(month='2026-04',position='ST',utilization='starter',competition=5,opponent_division='higher')
        self.assertEqual([r['fixture_id'] for r in result['players'][0]['filteredAppearances']],[1])
        self.assertEqual(result['players'][1]['filteredAppearances'],[])
        self.assertEqual(result['players'][0]['generalSummary']['games'],3)
        self.assertEqual(result['players'][0]['filteredSummary']['games'],1)
        self.assertEqual(result['metrics'][0]['values'][0]['per90'],1)
        self.assertIsNone(result['metrics'][0]['values'][1]['per90'])

    def test_lower_same_foreign_and_unknown_utilization(self):
        self.assertEqual([r['fixture_id'] for r in self.compare(opponent_division='lower')['players'][0]['filteredAppearances']],[3])
        self.assertEqual([r['fixture_id'] for r in self.compare(opponent_division='same')['players'][0]['filteredAppearances']],[2])
        self.assertEqual([r['fixture_id'] for r in self.compare(utilization='substitute')['players'][0]['filteredAppearances']],[2])
        self.assertEqual(self.compare()['players'][0]['appearances'][3]['divisionContext']['sourceSnapshotId'],1)

    def test_conflicting_position_or_utilization_is_not_guessed(self):
        self.conn.execute("INSERT INTO player_match_performances VALUES (1,31,'1',90,7,'CAM',?,'{\"managed_team_id\":1}','conflict')",
                          ('career_playerlastmatchhistory_latest_match',))
        self.conn.execute("INSERT INTO fc26_save_possession VALUES (1,2,'hash')")
        self.conn.execute("INSERT INTO fc26_save_participation VALUES (1,1,'hash',?)",
                          (json.dumps({'31':{'role':'substitute_entered'}}),))
        row = next(r for r in self.compare()['players'][0]['appearances'] if r['fixture_id']==1)
        self.assertIsNone(row['position'])
        self.assertIsNone(row['utilization'])
        self.assertEqual(row['positionSource'],'conflicting_positions')

    def test_profile_and_evolution_respect_cutoff_and_ignore_match_filters(self):
        a = self.compare()['players'][0]['profile']
        b = self.compare(position='CAM',opponent_division='same')['players'][0]['profile']
        self.assertEqual(a,b)
        self.assertEqual(a['evolution']['overallDelta'],2)
        self.assertEqual(a['evolution']['last']['snapshotId'],2)
        self.assertEqual(a['finance']['weeklyWage'],1250)
        monthly = self.compare(month='2026-04')['players'][0]['profile']
        self.assertEqual(monthly['evolution']['observations'],1)
        self.assertIsNone(monthly['evolution']['overallDelta'])

    def test_current_attributes_do_not_use_growth_and_keep_valid_zero_and_null(self):
        self.conn.execute('CREATE TABLE player_growth_states(snapshot_id,player_ea_id,raw_json)')
        raw = {'finishing':66,'balance':0,'sprint_speed':None,'dribbling':True,'short_passing':2.5,
               'stamina':'nan','acceleration':100,'curve':-1,'long_passing':'45','penalties':'0'}
        self.conn.execute('UPDATE player_states SET raw_json=? WHERE snapshot_id=2 AND ea_player_id=31', (json.dumps(raw),))
        self.conn.execute('INSERT INTO player_growth_states VALUES (2,31,?)',
                          (json.dumps({'finishing':42,'balance':80,'sprint_speed':76,'ball_control':51,
                                       'short_passing':80,'stamina':87,'contract_date':'2000-01-01'}),))
        profile = self.compare()['players'][0]['profile']
        flat = {k:v for values in profile['attributes'].values() for k,v in values.items()}
        self.assertEqual(set(flat), set(ATTRIBUTE_KEYS))
        self.assertEqual(flat, recorded_attributes(raw))
        self.assertEqual((flat['finishing'], flat['balance'], flat['long_passing'], flat['penalties']), (66,0,45,0))
        for field in ('sprint_speed','ball_control','dribbling','short_passing','stamina','acceleration','curve'):
            self.assertIsNone(flat[field], field)
        self.assertEqual(profile['growthAttributes']['shooting']['finishing'],42)
        self.assertEqual(profile['growthAttributes']['dribbling']['balance'],80)
        self.assertEqual(profile['attributeProvenance']['current'],
                         {'source':'player_states.raw_json','snapshotId':2,'careerDate':'2026-04-20'})
        source = profile['attributeProvenance']['growth']
        self.assertEqual((source['recordedSnapshotId'], source['recordedCareerDate']), (2,'2026-04-20'))
        self.assertIsNone(source['baselineDate'])
        self.assertEqual(source['baselineDateReason'],'not_recorded')

    def test_growth_reference_stays_at_cutoff_and_is_not_carried_from_other_observations(self):
        self.conn.execute('CREATE TABLE player_growth_states(snapshot_id,player_ea_id,raw_json)')
        for sid,value in ((1,40),(2,42),(3,99),(4,98),(5,97)):
            self.conn.execute('INSERT INTO player_growth_states VALUES (?,31,?)',(sid,json.dumps({'finishing':value})))
        base = self.compare()['players'][0]['profile']
        for filters in ({'month':'2026-03'},{'position':'CAM','opponent_division':'same'}):
            profile = self.compare(**filters)['players'][0]['profile']
            for field in ('attributes','growthAttributes','attributeProvenance'):
                self.assertEqual(profile[field],base[field])
        self.assertEqual(base['growthAttributes']['shooting']['finishing'],42)
        other = self.compare()['players'][1]['profile']
        self.assertIsNone(other['growthAttributes'])
        self.assertIsNone(other['attributeProvenance']['growth'])
        self.conn.execute('DELETE FROM player_growth_states WHERE snapshot_id=2')
        missing = self.compare()['players'][0]['profile']
        self.assertIsNone(missing['growthAttributes'])
        self.assertIsNone(missing['attributeProvenance']['growth'])

    def test_profile_without_growth_table_preserves_current_attributes(self):
        self.conn.execute('UPDATE player_states SET raw_json=? WHERE snapshot_id=2 AND ea_player_id=31',
                          (json.dumps({'finishing':0,'ball_control':70}),))
        profile = self.compare()['players'][0]['profile']
        self.assertEqual(profile['attributes']['shooting']['finishing'],0)
        self.assertEqual(profile['attributes']['dribbling']['ball_control'],70)
        self.assertIsNone(profile['growthAttributes'])
        self.assertIsNone(profile['attributeProvenance']['growth'])

    def test_no_details_still_has_profile_ratings_and_general_appearances(self):
        self.details = {31:[],32:[]}
        result = self.compare()
        self.assertEqual(result['players'][0]['ratedGames'],4)
        self.assertEqual(result['players'][0]['profile']['weakFoot'],4)
        self.assertIsNone(result['metrics'][0]['values'][0]['per90'])

    def test_missing_detail_minutes_keeps_total_but_not_rate(self):
        self.details[31][0]['stats'].pop('minutes_played')
        value = self.compare()['metrics'][0]['values'][0]
        self.assertEqual(value['total'],4)
        self.assertEqual(value['rateCoverage']['games'],3)

    def test_explicit_zero_matchstats_minutes_does_not_count_as_detailed_participation(self):
        self.details[31][0]['stats']['minutes_played']=0
        result=self.compare()
        self.assertEqual(result['players'][0]['generalSummary']['games'],4)
        self.assertEqual(result['metrics'][0]['values'][0]['games'],3)

    def test_future_and_other_season_history_cannot_override_the_cut(self):
        for sid in (3,4,5):
            self.conn.execute("INSERT INTO player_match_performances VALUES (?,31,'1',99,10,'GK',?,'{\"managed_team_id\":1}',?)",
                              (sid,'career_playerlastmatchhistory_latest_match',str(sid)))
        row = next(r for r in self.compare()['players'][0]['appearances'] if r['fixture_id']==1)
        self.assertEqual((row['minutes'],row['rating'],row['position']),(90,7,'ST'))

    def test_invalid_filters_and_duplicate_players_are_errors(self):
        for kwargs in ({'position':'INVALID'},{'utilization':'bench'},{'opponent_division':'stronger'},{'month':'2026-05'}):
            with self.assertRaises(ValueError):self.compare(**kwargs)
        with self.assertRaises(ValueError):compare_players(self.conn,self.snapshot,31,31)

    def test_http_contract_dispatches_combined_filters_and_cutoff_finances(self):
        self.conn.execute('CREATE TABLE player_growth_states(snapshot_id,player_ea_id,raw_json)')
        self.conn.execute('INSERT INTO player_growth_states VALUES (2,31,?)',(json.dumps({'finishing':42}),))
        before = self.conn.total_changes
        finance = Mock()
        finance.comparison_many.return_value = {31:{'marketValue':500000,'modelId':'existing','careerDate':'2026-04-20'}}
        api = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(connect=lambda:nullcontext(self.conn)),
                                                    player_finance=finance),
                              _snapshot=lambda conn,sid:self.snapshot, _json=Mock())
        ApiHandler._api_get(api,'/api/snapshots/2/player-comparison',{
            'first':['31'],'second':['32'],'month':['2026-04'],'competition':['5'],
            'position':['ST'],'utilization':['starter'],'opponentDivision':['higher']})
        result=api._json.call_args.args[0]
        self.assertEqual(result['players'][0]['filteredSummary']['games'],1)
        self.assertEqual(result['players'][0]['profile']['finance']['marketValue'],500000)
        profile = json.loads(json.dumps(result))['players'][0]['profile']
        self.assertIsNone(profile['attributes']['shooting']['finishing'])
        self.assertEqual(profile['growthAttributes']['shooting']['finishing'],42)
        self.assertIsNone(profile['attributeProvenance']['growth']['baselineDate'])
        self.assertEqual(self.conn.total_changes,before)
        finance.comparison_many.assert_called_once_with(self.conn,self.snapshot,[31,32])
