import sqlite3
import unittest

from atlas.server_query_matches import pre_match_history
from atlas.pre_match_selection import _team_form


class PreMatchHistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE fixtures (id, career_id, home_team_ea_id, away_team_ea_id);
            CREATE TABLE fixture_observations (
                snapshot_id, fixture_id, date, time, competition_name, home_team_name,
                away_team_name, is_completed, home_score, away_score, home_penalties, away_penalties);
            CREATE TABLE roster_states (snapshot_id, team_ea_id, player_ea_id, teamsheet_slot_raw);
            CREATE TABLE player_states (snapshot_id, ea_player_id, display_name);
            INSERT INTO roster_states VALUES (7,10,42,9),(8,10,53,9),(7,20,83,3);
            INSERT INTO player_states VALUES (7,42,'Selected'),(8,53,'Later'),(7,83,'Opponent');
        """)
        self.snap = {"id": 7, "career_id": 1, "career_date": "2026-03-29", "managed_team_ea_id": 10}
        self.target = {"fixture_id": 99, "date": "2026-04-01", "home_team_ea_id": 10, "away_team_ea_id": 20}

    def add_result(self, fid, day, home, away, snapshot=7, career=1, completed=1, score=(1, 0)):
        self.db.execute("INSERT INTO fixtures VALUES (?,?,?,?)", (fid, career, home, away))
        self.db.execute("INSERT INTO fixture_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (snapshot, fid, day, "12:00", "League", "Home", "Away", completed, *score, None, None))

    def test_matches_both_venues_and_separates_form_within_cutoff(self):
        self.add_result(1, "2025-09-11", 20, 10, score=(0, 0))
        self.add_result(2, "2026-02-22", 10, 20)
        self.add_result(3, "2026-03-29", 10, 30)
        self.add_result(4, "2026-03-30", 20, 10)  # Beyond selected career date.
        self.add_result(5, "2026-02-22", 10, 20, snapshot=8)
        self.add_result(6, "2026-02-22", 10, 20, career=2)
        self.add_result(7, "2026-03-20", 10, 20, completed=0)
        self.add_result(8, "2026-03-20", 10, 20, score=(None, 0))
        self.add_result(9, "2026-03-28", 30, 20)
        self.add_result(10, "2026-03-30", 30, 20)
        history = pre_match_history(self.db, self.snap, self.target)
        self.assertEqual([r["fixture_id"] for r in history["meetings"]], [2, 1])
        self.assertEqual([r["fixture_id"] for r in history["recent"]], [3, 2, 1])
        self.assertEqual([r["fixture_id"] for r in history["opponentRecent"]], [9, 2, 1])
        self.assertEqual(history["meetings"][1]["home_score"], 0)
        self.assertEqual([r["ea_player_id"] for r in history["savedSquad"]], [42])
        earlier = pre_match_history(self.db, self.snap, {**self.target, "date": "2026-02-22"})
        self.assertEqual([r["fixture_id"] for r in earlier["meetings"]], [1])

    def test_first_meeting_without_managed_team_has_no_managed_squad_or_form(self):
        self.add_result(1, "2025-09-11", 20, 10)
        history = pre_match_history(self.db, self.snap, {**self.target, "home_team_ea_id": 30})
        self.assertEqual(history["meetings"], [])
        self.assertEqual([r["fixture_id"] for r in history["opponentRecent"]], [1])
        self.assertNotIn("savedSquad", history)

    def test_comparison_uses_equal_samples_and_the_displayed_penalty_outcome(self):
        self.add_result(1, '2026-03-23', 20, 10, score=(1, 1))
        self.db.execute('UPDATE fixture_observations SET home_penalties=3,away_penalties=4 WHERE fixture_id=1')
        self.add_result(2, '2026-03-22', 10, 20, score=(0, 0))
        self.add_result(3, '2026-03-21', 10, 20, score=(0, 2))
        self.add_result(4, '2026-03-20', 10, 30, score=(5, 0))
        self.add_result(5, '2026-03-24', 20, 30, score=(-1, 0))
        history = pre_match_history(self.db, self.snap, self.target)
        self.assertEqual([row['outcome'] for row in history['recent']], [1, 0, -1, 1])
        self.assertEqual([row['outcome'] for row in history['opponentRecent']], [-1, 0, 1])
        self.assertEqual(_team_form(history), {'sample': 3, 'own_count': 4, 'opponent_count': 3,
                                               'own_points': 4, 'opponent_points': 4})
        history['opponentRecent'].pop()
        self.assertIsNone(_team_form(history)['own_points'])
