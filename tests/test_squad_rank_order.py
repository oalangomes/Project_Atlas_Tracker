"""Persisted rank ties must not depend on SQLite's unordered scan direction."""
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest

from atlas.db import Database
from atlas.derived_inputs import derived_input_fingerprints
from atlas.derived_receipts import output_fingerprint
from atlas.player_dynamics import PlayerDynamicsService
from atlas.team_strength import squad_rank_key
from atlas.world_simulation import fallback_league_name


class ScanOrderDatabase:
    def __init__(self, database, reverse):
        self.database, self.reverse, self.path = database, reverse, database.path

    def connect(self):
        conn = self.database.connect()
        conn.execute('PRAGMA reverse_unordered_selects=' + ('ON' if self.reverse else 'OFF'))
        return conn

    @contextmanager
    def transaction(self):
        with self.database.transaction() as conn:
            conn.execute('PRAGMA reverse_unordered_selects=' + ('ON' if self.reverse else 'OFF'))
            yield conn


class SquadRankOrderTests(unittest.TestCase):
    def test_priorities_remain_overall_then_name_with_integer_ea_id_resolving_exact_ties(self):
        players = [{'ea_player_id':pid,'overall':overall,'display_name':name} for pid,overall,name in
                   [(11,60,'Same'),(2,60,'Same'),(8,61,'Z'),(9,60,'A'),(7,None,None),(6,0,'')]]
        before = json.dumps(players)
        expected = [8,9,2,11,6,7]
        for rows in (players,list(reversed(players))):
            self.assertEqual([player['ea_player_id'] for player in sorted(rows,key=squad_rank_key)],expected)
        self.assertEqual(json.dumps(players),before)

    def _generate_reversed(self, names=None, registered_name=None, *, transferred=False, ambiguous=False, reader_noise=False):
        with tempfile.TemporaryDirectory() as folder:
            results = []
            for reverse in (False,True):
                database = Database(Path(folder) / f'{reverse}.sqlite3')
                with database.transaction() as conn:
                    conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'c','f','Career','fixed','fixed')")
                    conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                        career_date,career_date_sort,managed_team_ea_id,import_sequence,exported_at_utc,content_hash,
                        import_status,source_path,imported_at) VALUES(1,1,'same-seed','1',0,'2026-03-01',20260301,100,1,'fixed','h','valid','test','fixed')""")
                    if registered_name is not None:
                        conn.execute("INSERT INTO entities VALUES(13,1,'league','13',1,1)")
                        conn.execute("INSERT INTO league_states(snapshot_id,entity_id,ea_league_id,league_name,raw_json) VALUES(1,13,13,?,'{}')",(registered_name,))
                    positions = ['GK','RB','CB','CB','LB','CDM','CM','CAM','LW','RW','ST','CM']
                    team_ids=(100,200,300,400) if transferred else (100,200)
                    for team in team_ids:
                        conn.execute("INSERT INTO entities VALUES(?,1,'team',?,1,1)",(team,str(team)))
                        conn.execute("""INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,league_ea_id,league_name,raw_json)
                            VALUES(1,?,?,?,13,?,'{}')""",(team,team,f'Team {team}',(names or {}).get(team,'League')))
                        for slot,position in enumerate(positions,1):
                            pid = team + slot
                            conn.execute("INSERT INTO entities VALUES(?,1,'player',?,1,1)",(pid,str(pid)))
                            conn.execute("""INSERT INTO player_states(rowid,snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
                                overall,potential,primary_position,raw_json) VALUES(?,1,?,?,'Same Name',?,60,70,?,'{"birthdate_raw":"20010305"}')""",
                                (1000-pid,pid,pid,200 if transferred and pid==101 else team,position))
                    if transferred:
                        conn.execute("INSERT INTO entities VALUES(700,1,'competition','700',1,1)")
                        conn.execute("INSERT INTO competition_states(snapshot_id,entity_id,competition_object_id,static_competition_id,competition_name,raw_json) VALUES(1,700,700,13,'League','{}')")
                        conn.executemany("INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,current_club_ea_id,competition_object_id,competition_name,appearances,goals,assists,raw_json) VALUES(1,101,?,200,700,'League',?,?,0,'{}')",[(100,8,9),(200,3,1)])
                        if ambiguous:
                            conn.execute("INSERT INTO entities VALUES(800,1,'competition','800',1,1)")
                            conn.execute("INSERT INTO competition_states(snapshot_id,entity_id,competition_object_id,static_competition_id,competition_name,raw_json) VALUES(1,800,800,13,'League','{}')")
                            conn.execute("INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,current_club_ea_id,competition_object_id,competition_name,appearances,goals,assists,raw_json) VALUES(1,101,200,200,800,'League',2,7,0,'{}')")
                adapter = ScanOrderDatabase(database,reverse)
                PlayerDynamicsService(adapter).ensure_snapshot(1)
                if reader_noise:
                    world=PlayerDynamicsService(adapter).world
                    before=world.league_table(1,13)
                    with database.transaction() as conn:
                        conn.executemany("INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,competition_object_id,competition_name,appearances,goals,raw_json) VALUES(1,102,?,?,'League',10,999,'{}')",[(200,800),(999,700)])
                    self.assertEqual(world.league_table(1,13),before)
                if ambiguous:
                    report=PlayerDynamicsService(adapter).world.league_table(1,13)
                    self.assertEqual(report['playerStatisticsStatus'],'unavailable_competition_ambiguity')
                    self.assertEqual(report['topScorers'],[])
                    self.assertEqual(report['topAssists'],[])
                    self.assertEqual(report['topRatings'],[])
                    self.assertEqual(len(report['items']),4)
                report=PlayerDynamicsService(adapter).world.league_table(1,13)
                if transferred and not ambiguous:
                    player=next(row for row in report['topScorers'] if row['player_ea_id']==101)
                    self.assertEqual((player['goals'],player['appearances']),(10,11))
                    self.assertIsNone(player['represented_team_ea_id'])
                    self.assertEqual([part['team_ea_id'] for part in player['representedTeams']],[100,200])
                def normalized(value):
                    if isinstance(value,dict):
                        return {key:normalized(item) for key,item in value.items() if key not in ('created_at','updated_at')}
                    return [normalized(item) for item in value] if isinstance(value,list) else value
                report=normalized(report)
                with adapter.connect() as conn:
                    inputs = derived_input_fingerprints(conn,1,settings={'hideWomensFootball':False})
                    outputs = {kind:output_fingerprint(conn,1,kind) for kind in ('world','dynamics')}
                    ranks = {row['player_ea_id']:json.loads(row['breakdown_json'])['squadRank'] for row in conn.execute('SELECT * FROM player_dynamic_states')}
                    if not transferred:
                        self.assertEqual(ranks,{team+slot:slot for team in (100,200) for slot in range(1,13)})
                    else:
                        self.assertEqual(len(ranks),48)
                    self.assertEqual(inputs['version'],'atlas-derived-inputs-v4')
                    self.assertEqual(inputs['world']['components']['squad-rank-policy'],inputs['dynamics']['components']['squad-rank-policy'])
                    self.assertEqual(outputs['world']['components']['atlas_simulated_player_stats']['rows'],0 if ambiguous else 47 if transferred else 24)
                    observed_goals={team:json.loads(conn.execute('SELECT details_json FROM atlas_simulated_player_stats WHERE team_ea_id=? LIMIT 1',(team,)).fetchone()[0])['teamIntegrity']['observedGoals'] for team in team_ids} if not ambiguous else {}
                    statuses=sorted({json.loads(row[0]).get('playerLayerStatus') for row in conn.execute('SELECT details_json FROM atlas_league_simulations')} - {None})
                    results.append((inputs,outputs,sorted({row[0] for row in conn.execute('SELECT league_name FROM atlas_league_simulations')}),observed_goals,statuses,report))
            return results

    def test_full_world_and_dynamics_match_when_unordered_sql_scans_are_reversed(self):
        results=self._generate_reversed()
        self.assertEqual(results[0],results[1])

    def test_conflicting_or_missing_names_do_not_make_the_world_depend_on_scan_order(self):
        for names,registered,expected in (({100:'First',200:'Other'},None,'Liga 13'),
                                          ({100:None,200:'Captured'},None,'Captured'),
                                          ({100:'First',200:'Other'},'Registered','Registered'),
                                          ({100:'First',200:'Other'},'','Liga 13')):
            with self.subTest(names=names,registered=registered):
                results=self._generate_reversed(names,registered)
                self.assertEqual(results[0],results[1])
                self.assertEqual(results[0][2],[expected])

    def test_fallback_name_uses_captured_consensus_without_choosing_a_conflicting_label(self):
        for names,expected in (([], 'Liga 13'), ([None,'',' '], 'Liga 13'),
                               (['A',None,'A'], 'A'), (['A','B'], 'Liga 13')):
            for values in (names,list(reversed(names))):
                self.assertEqual(fallback_league_name(13,values),expected)

    def test_transfer_keeps_old_and_current_observed_budgets_in_their_represented_clubs(self):
        results=self._generate_reversed(transferred=True)
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0][3],{100:9,200:1,300:0,400:0})

    def test_ambiguous_competition_withholds_synthetic_player_layer_without_double_counting(self):
        results=self._generate_reversed(transferred=True,ambiguous=True)
        self.assertEqual(results[0],results[1])
        self.assertEqual(results[0][4],['unavailable_competition_ambiguity'])

    def test_leaderboard_does_not_borrow_same_name_competition_or_foreign_club_rows(self):
        results=self._generate_reversed(transferred=True,reader_noise=True)
        self.assertEqual(results[0],results[1])
