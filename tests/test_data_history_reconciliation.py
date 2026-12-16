"""DAD-04: automatic history across promotion, loan/return and season rollover."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from atlas.db import Database
from atlas.manual_data import ManualDataService
from atlas.player_attribute_reports import build_attribute_report
from atlas.player_identity import player_identities
from atlas.player_comparison import compare_players
from atlas.server_queries import QueryApiMixin


class HistoryReconciliationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Database(self.root / "history.sqlite3")
        self.api = object.__new__(QueryApiMixin)
        self.api.state = SimpleNamespace(database=self.db, manual=ManualDataService(self.db), static_dir=self.root,
            media=Mock(), player_dynamics=Mock(), player_finance=SimpleNamespace(analyze=lambda *a: {"market": {}, "dynamic": {}}),
            financial=SimpleNamespace(calculate_player=lambda *a, **kw: {"market_value": {"value": 100}, "weekly_wage": {"value": 10}}))
        self.api._enrich_players = lambda players: players
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) VALUES(1,'a','a','A','',''),(2,'b','b','B','','')")
            for sid, season, day in ((1,0,"2025-06-01"),(2,1,"2025-07-01"),(3,1,"2025-08-01"),
                                     (4,1,"2026-06-28"),(5,1,"2026-06-28"),(6,2,"2026-07-01")):
                conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                    import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,
                    exported_at_utc,content_hash,import_status,source_path,imported_at)
                    VALUES(?,1,?,'1',?,?,?,0,10,'Club','',?,'valid','','')""", (sid,str(sid),season,sid,day,str(sid)))
                if sid == 1:
                    conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(1,1,'player','7',1,1)")
                    conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(10,1,'team','10',1,1)")
                raw = json.dumps({"birthdate_raw":155436, "nationality_id":198, "finishing":50+sid})
                conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
                    team_name,overall,potential,primary_position,raw_json) VALUES(?,1,7,?,?,?, ?,80,'CAM',?)""",
                    (sid, "  ÁLEX  " if sid == 2 else "Alex",20 if sid==3 else 30 if sid==5 else 10,
                     "Club A" if sid < 4 else "Club A FC",60+sid,raw))
                if sid == 1:
                    conn.execute("INSERT INTO youth_player_states VALUES(1,7,'Alex',61,80,'CAM','{}')")
                elif sid != 3 and sid != 5:
                    conn.execute("INSERT INTO roster_states(snapshot_id,team_ea_id,player_ea_id,player_entity_id,team_entity_id,raw_json) VALUES(?,10,7,1,10,'{}')",(sid,))
                if sid in (2,4,6):
                    conn.execute("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                        competition_object_id,competition_name,display_name,appearances,raw_json) VALUES(?,7,10,100,?,'Alex',?,'{}')""",
                        (sid,"League-One" if sid==2 else "League One",2 if sid==2 else 9 if sid==4 else 0))
            conn.execute("INSERT INTO loan_states(snapshot_id,player_ea_id,parent_team_ea_id,loan_team_ea_id,loan_end_date,raw_json) VALUES(3,7,10,20,'2026-06-30','{}')")

    def test_manual_reference_lookup_preserves_latest_departed_and_other_career_rules(self):
        with self.db.transaction() as conn:
            # A departed player remains searchable; latest is chronological, not
            # MAX(snapshot_id). The same EA ID in another career stays separate.
            conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(8,1,'player','8',1,3)")
            for sid, name, team in ((1,'Old name',10),(3,'Departed name',20)):
                conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                    team_ea_id,team_name,overall,potential,primary_position,raw_json)
                    VALUES(?,8,8,?,?,'Club',60,80,'ST','{}')""", (sid,name,team))
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,
                exported_at_utc,content_hash,import_status,source_path,imported_at)
                VALUES(20,1,'earlier-id-test','1',0,0,'2025-05-01',0,10,'Club','','earlier','valid','',''),
                      (21,2,'other-career','1',0,1,'2027-01-01',0,99,'Other','','other','valid','','')""")
            conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(18,2,'player','8',21,21)")
            conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                team_ea_id,team_name,overall,potential,primary_position,raw_json)
                VALUES(20,8,8,'Earlier despite larger ID',10,'Club',50,80,'ST','{}'),
                      (21,18,8,'Wrong career',99,'Other',90,99,'GK','{}')""")
            conn.executemany("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(?,1,'player',?,1,6)",
                             [(i,str(i)) for i in range(100,400)])
            conn.executemany("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                team_ea_id,team_name,overall,potential,primary_position,raw_json)
                VALUES(?,?,?, ?,10,'Club',60,80,'ST','{}')""",
                [(sid,i,i,f'{"A earlier" if sid==1 else "Z current"} {i:03}')
                 for i in range(100,400) for sid in (1,6)])
            expected = [dict(row) for row in conn.execute("""WITH ranked AS (
                SELECT p.ea_player_id,p.display_name,p.primary_position,p.team_name,p.overall,
                       ROW_NUMBER() OVER (PARTITION BY p.ea_player_id ORDER BY s.import_sequence DESC) rn
                FROM player_states p JOIN snapshots s ON s.id=p.snapshot_id WHERE s.career_id=1)
                SELECT ea_player_id,display_name,primary_position,team_name,overall FROM ranked WHERE rn=1
                ORDER BY display_name LIMIT 250""")]
        actual = self.api.state.manual.references(1)['players']
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual),250)
        self.assertEqual([row['display_name'] for row in actual[:2]], ['Alex','Departed name'])
        self.assertTrue(all(row['display_name'].startswith('Z current') for row in actual[2:]))
        self.assertEqual(actual[1]['overall'],60)
        # Searching must filter names only after picking the latest observation.
        # Ranking compact keys must preserve this behavior and full-career scope.
        with self.db.connect() as conn:
            for query, limit in [('Departed',40),('Old name',40),('Wrong career',40),
                                 ('current',7),('100',40),('Z current 10',80)]:
                expected_search = [dict(row) for row in conn.execute("""WITH ranked AS (
                    SELECT p.ea_player_id,p.display_name,p.primary_position,p.team_name,p.overall,
                           ROW_NUMBER() OVER (PARTITION BY p.ea_player_id ORDER BY s.import_sequence DESC) rn
                    FROM player_states p JOIN snapshots s ON s.id=p.snapshot_id WHERE s.career_id=1)
                    SELECT ea_player_id,display_name,primary_position,team_name,overall,'snapshot' source
                    FROM ranked WHERE rn=1 AND (display_name LIKE ? COLLATE NOCASE OR CAST(ea_player_id AS TEXT)=?)
                    ORDER BY CASE WHEN display_name LIKE ? COLLATE NOCASE THEN 0 ELSE 1 END,display_name COLLATE NOCASE LIMIT ?""",
                    (f'%{query}%',query,f'{query}%',limit))]
                self.assertEqual(self.api.state.manual.search_players(1,query,limit),expected_search)

    def test_profile_cutoff_excludes_later_same_day_movement_and_season(self):
        current = self.api._player(4,7)
        self.assertEqual([row["snapshot_id"] for row in current["history"]], [1,2,3,4])
        self.assertEqual([row["event_type"] for row in current["careerPath"]["movements"]], ["loan"])
        self.assertEqual([(row["season_index"],row["appearances"]) for row in current["seasonStats"]], [(1,9)])
        self.assertTrue(all(row["date"] <= "2026-06-28" for row in current["careerPath"]["movements"]))
        future = self.api._player(5,7)
        self.assertEqual([row["event_type"] for row in future["careerPath"]["movements"]], ["loan","transfer"])
        self.assertIsNone(future["careerPath"]["movements"][-1]["fee"])

    def test_profile_roster_and_history_are_stable_across_index_plans(self):
        with self.db.transaction() as conn:
            conn.execute("""INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                            VALUES(30,1,'team','30',4,4)""")
            conn.execute("""INSERT INTO roster_states(snapshot_id,team_ea_id,player_ea_id,player_entity_id,
                            team_entity_id,jersey_number,raw_json) VALUES(4,30,7,1,30,17,'{}')""")
        original = self.api._player(4, 7)
        with self.db.transaction() as conn:
            conn.execute("CREATE INDEX profile_roster_probe ON roster_states(snapshot_id, player_ea_id, team_ea_id DESC)")
        indexed = self.api._player(4, 7)
        self.assertEqual(indexed, original)
        self.assertEqual(indexed["roster"]["team_ea_id"], 10)
        self.assertEqual([r["jersey_number"] for r in indexed["history"] if r["snapshot_id"] == 4], [None, 17])

    def test_promotion_loan_return_and_aliases_keep_one_person_and_season_baselines(self):
        with self.db.connect() as conn:
            snapshots = {sid: conn.execute("SELECT * FROM snapshots WHERE id=?",(sid,)).fetchone() for sid in (1,2,4,6)}
            identities = [player_identities(conn,snapshots[sid],[7])[7] for sid in snapshots]
            self.assertEqual(len({identity.key for identity in identities}),1)
            self.assertEqual(identities[-1].snapshot_ids,{1,2,3,4,5,6})
            self.assertEqual(self.api._snapshot_transfer_events(conn,1,1,player_id=7,as_of_sequence=4),[])
            season = build_attribute_report(conn,1,1,4,scope="season")["players"][0]
            next_season = build_attribute_report(conn,1,2,6,scope="season")["players"][0]
            self.assertEqual(season["comparison"]["values"]["overall"]["initial"],62)
            self.assertEqual(season["comparison"]["values"]["overall"]["current"],64)
            self.assertIsNone(next_season["comparison"]["values"]["overall"]["delta"])
            self.assertEqual(next_season["comparison"]["values"]["overall"]["initial"],66)
        old = self.api._player(2,7)
        self.assertEqual(old["careerPath"]["movements"],[])
        stations = self.api._player(4,7)["careerPath"]["stations"]
        self.assertEqual(len({(s["season_start_year"],s["team_ea_id"]) for s in stations}),len(stations))

    def test_career_event_market_value_uses_only_prior_observations(self):
        points=[{"team_ea_id":10,"team_name":"A", "season_start_year":2025,
                 "effective_date":day,"market_value":value,"source":"snapshot"}
                for day,value in (("2025-07-01",100),("2025-08-02",900))]
        with self.db.connect() as conn:
            path = self.api._player_career_path(conn,1,7,points,as_of_sequence=4,as_of_date="2026-06-28")
        loan = path["movements"][0]
        self.assertEqual(loan["market_value"],100)
        self.assertEqual(loan["market_value_date"],"2025-07-01")

    def test_changed_person_at_same_ea_slot_is_not_a_confirmed_transfer(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(2,1,'player','8',1,6)")
            for sid,name,club in ((1,"Person A",10),(2,"Person B",20)):
                conn.execute("INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,raw_json) VALUES(?,2,8,?,?,'{}')",(sid,name,club))
        with self.db.connect() as conn:
            self.assertEqual(self.api._snapshot_transfer_events(conn,1,1,player_id=8,as_of_sequence=2),[])

    def test_comparison_does_not_inherit_previous_persons_evolution_or_carried_appearance(self):
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id) VALUES(2,1,'player','8',2,4)")
            for sid,name,overall in ((2,"Previous person",40),(4,"Current person",70)):
                conn.execute("INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,overall,potential,primary_position,raw_json) VALUES(?,2,8,?,10,?,80,'ST','{}')",(sid,name,overall))
            conn.execute("INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,team_ea_id,raw_json) VALUES(4,2,10,8,10,'{}')")
            for fid,day,name in ((21,"2025-07-01","Previous person"),(22,"2026-06-28","Current person")):
                conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) VALUES(?,1,?,10,20)",(fid,str(fid)))
                conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,managed_team_involved,raw_json) VALUES(4,?,?,?,1,1,'{}')",(fid,str(fid),day))
                conn.execute("INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,player_ea_id,display_name,date,minutes_played,rating,join_status,raw_json) VALUES(4,?,?,8,?,?,30,7,'joined_by_date','{\"managed_team_id\":10}')",(str(fid),str(fid),name,day))
                sid=2 if fid==21 else 4
                if sid==2:
                    conn.execute("INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,managed_team_involved,raw_json) VALUES(2,?,?,?,1,1,'{}')",(fid,str(fid),day))
                conn.execute("INSERT INTO match_stat_exports(id,external_export_id,content_hash,career_id,fixture_id,snapshot_id,export_status,linkage_status,imported_at) VALUES(?,?,?,1,?,?,'complete_participant_export','linked','')",(fid,str(fid),str(fid),fid,sid))
                conn.execute("INSERT INTO match_team_detailed_stats VALUES(?,0,10,'{}')",(fid,))
                conn.execute("INSERT INTO match_player_detailed_stats(export_id,player_ea_id,team_index,stats_json) VALUES(?,8,0,?)",(fid,json.dumps({"minutes_played":30,"goals_derived":99 if fid==21 else 1})))
        with self.db.connect() as conn:
            snapshot=conn.execute("SELECT * FROM snapshots WHERE id=4").fetchone()
            player=compare_players(conn,snapshot,8,7)["players"][0]
        self.assertEqual(player["profile"]["evolution"]["observations"],1)
        self.assertIsNone(player["profile"]["evolution"]["overallDelta"])
        self.assertEqual([row["fixture_id"] for row in player["appearances"]],[22])
        self.assertEqual(player["production"]["goals_derived"],{"total":1,"games":1})
        self.assertEqual(player["detailGames"],1)


if __name__ == "__main__":
    unittest.main()
