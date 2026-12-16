import unittest
import sqlite3
from unittest.mock import patch

from atlas.player_comparison import _rates, compare_players, comparison_options


class ComparisonCoverageTests(unittest.TestCase):
    def test_per90_uses_minutes_only_from_matches_with_the_metric(self):
        recorded = [
            {"minutes_played": 90, "assists": 0},
            {"minutes_played": 90, "assists": 1},
            {"minutes_played": 90, "assists": 2},
            {"minutes_played": 90, "assists": 0},
            {"minutes_played": 90, "assists": 1},
        ]
        missing = [{"minutes_played": 200}, {"assists": 100}, {"minutes_played": 0, "assists": 100}]
        self.assertEqual(_rates(recorded + missing, "assists"), {"games": 5, "minutes": 450, "value": 0.8})
        self.assertEqual(_rates(recorded[:-1] + missing, "assists"), {"games": 4, "minutes": 360, "value": 0.75})

    def test_a_short_minute_sample_is_visible_even_with_five_games(self):
        rows = [{"minutes_played": 89, "saves": 0}] * 5
        self.assertEqual(_rates(rows, "saves"), {"games": 5, "minutes": 445, "value": 0.0})

    def test_scope_keeps_competitions_and_individual_evidence_separate(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE roster_states (snapshot_id,team_ea_id,player_ea_id,primary_position);
            CREATE TABLE player_states (snapshot_id,ea_player_id,display_name,overall,potential,primary_position);
            CREATE TABLE fixtures (id,career_id,home_team_ea_id,away_team_ea_id,fixture_key,competition_object_id);
            CREATE TABLE fixture_observations (snapshot_id,fixture_id,date,home_team_name,away_team_name,competition_name,is_completed);
            CREATE TABLE snapshots (id,career_id,season_index,import_sequence,career_date);
            CREATE TABLE player_match_performances (snapshot_id,player_ea_id,fixture_key,minutes_played,rating,
                actual_position,actual_position_source,raw_json,artificial_key);
            CREATE TABLE match_team_detailed_stats (export_id,team_index,team_ea_id);
            INSERT INTO snapshots VALUES (13,1,0,13,'2026-04-13'),(14,1,0,14,'2026-04-14');
            INSERT INTO roster_states VALUES (13,1,31,'ST'),(13,1,32,'ST');
            INSERT INTO player_states VALUES (13,31,'A',76,83,'ST'),(13,32,'B',73,80,'ST');
            INSERT INTO fixtures VALUES (21,1,1,2,'league',5),(22,1,1,2,'cup',6),(23,1,1,2,'tomorrow',5);
            INSERT INTO fixture_observations VALUES (13,21,'2026-04-08','Club','Rival','Liga',1),
                (13,22,'2026-03-28','Club','Rival','Copa',1),(13,23,'2026-04-14','Club','Rival','Liga',1);
            INSERT INTO player_match_performances VALUES
                (13,31,'league',90,7.42,'ST','career_playerlastmatchhistory_latest_match','{"managed_team_id":"1"}','a'),
                (13,32,'league',60,7,'ST','career_playerlastmatchhistory_latest_match','{"managed_team_id":"1"}','b'),
                (13,31,'cup',84,6.45,NULL,NULL,'{"managed_team_id":"1"}','cup-a'),
                (13,32,'cup',26,6.35,NULL,NULL,'{"managed_team_id":"1"}','cup-b'),
                (14,32,'league',90,10,'ST','career_playerlastmatchhistory_latest_match','{"managed_team_id":"1"}','later');
            INSERT INTO match_team_detailed_stats VALUES (41,0,1),(42,0,1),(43,0,2);
        """)
        snapshot = {"id": 13, "career_id": 1, "season_index": 0, "import_sequence": 13,
                    "managed_team_ea_id": 1, "career_date": "2026-04-13"}
        def detail(_conn, _career, player, **_filters):
            if player == 32:
                return [{"fixtureKey": "league", "fixtureId": 21, "exportId": 43, "teamIndex": 0,
                         "stats": {"game_rating": 9, "minutes_played": 90, "goals_derived": 9}},
                        {"fixtureKey": "cup", "fixtureId": 22, "exportId": 42, "teamIndex": 0,
                         "stats": {"game_rating": 6.875, "goals_derived": 0}}]
            return [{"fixtureKey": "league", "fixtureId": 21, "exportId": 41, "teamIndex": 0,
                     "stats": {"game_rating": 7.465, "minutes_played": 91.25, "goals_derived": 0}},
                    {"fixtureKey": "cup", "fixtureId": 22, "exportId": 42, "teamIndex": 0,
                     "stats": {"game_rating": 0, "minutes_played": 91, "goals_derived": 5}}]
        self.assertEqual(comparison_options(conn, snapshot)["months"], ["2026-04", "2026-03"])
        with patch("atlas.player_comparison.detailed_player_matches", side_effect=detail):
            result = compare_players(conn, snapshot, 31, 32, competition=5)
            cup = compare_players(conn, snapshot, 31, 32, competition=6)
        self.assertEqual(result["fixtureCount"], 1)
        self.assertEqual(result["sharedFixtures"], [21])
        self.assertEqual((result["players"][0]["minutes"], result["players"][0]["meanRating"]), (91.25, 7.465))
        first = result["players"][0]["filteredAppearances"][0]
        self.assertEqual((first["historyMinutes"], first["historyRating"], first["detailedMinutes"], first["detailedRating"]),
                         (90, 7.42, 91.25, 7.465))
        self.assertEqual((first["minutesSource"], first["ratingSource"]), ("matchstats", "matchstats"))
        self.assertEqual(result["players"][0]["production"]["goals_derived"], {"total": 0, "games": 1})
        self.assertEqual((result["players"][1]["minutes"], result["players"][1]["meanRating"]), (60, 7))
        self.assertEqual(result["players"][1]["production"], {})
        self.assertEqual(result["metrics"][0]["values"][0]["value"], 0)
        self.assertTrue(result["metrics"][0]["values"][0]["smallSample"])
        self.assertIsNone(result["metrics"][0]["values"][1]["value"])
        self.assertEqual(result["position"], "")
        cup_first, cup_second = [player["appearances"][0] for player in cup["players"]]
        self.assertEqual((cup_first["minutes"], cup_first["minutesSource"], cup_first["rating"], cup_first["ratingSource"]),
                         (91, "matchstats", 6.45, "career"))
        self.assertEqual((cup_second["minutes"], cup_second["minutesSource"], cup_second["rating"], cup_second["ratingSource"]),
                         (26, "career", 6.875, "matchstats"))
        goals = next(row for row in cup["metrics"] if row["metric"] == "goals_derived")
        self.assertIsNone(goals["values"][1]["per90"], "History minutes cannot enter MatchStats rates")
        conn.execute("UPDATE player_states SET primary_position='CAM' WHERE ea_player_id=31")
        with patch("atlas.player_comparison.detailed_player_matches", side_effect=detail):
            families = compare_players(conn, snapshot, 31, 32, competition=5)
        self.assertEqual(families["players"][0]["registered_position"], "CAM")
        self.assertEqual(families["players"][0]["positionFamily"], "attacking_midfield")
        self.assertEqual(families["players"][0]["appearances"][0]["positionFamily"], "striker")
        self.assertEqual(families["players"][1]["positionFamily"], "striker")
