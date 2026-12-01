"""Keep individual report totals aligned with the fixture sources."""
import unittest

from atlas.report_player_statistics import period_player_statistics, player_statistics


class ReportPlayerStatisticsTests(unittest.TestCase):
    def test_period_recomputes_rates_and_separates_match_save_and_snapshot_counts(self):
        august = {"fixtureId": 1, "date": "2025-08-31", "minutes": 43, "historyMinutes": 42, "rating": 7,
                  "detail": {"passes_completed": 8, "passes": 10, "saves": 0, "minutes_played": 43,
                             "game_rating": 7, "blocks": 0},
                  "saveStats": {"ground_passes_completed": 4}, "reconstructed": {"goals": 1}}
        september = {"fixtureId": 2, "date": "2025-09-01", "minutes": 90, "rating": 8,
                     "detail": {"passes_completed": 15, "passes": 30, "saves": 5, "minutes_played": 90,
                                "game_rating": 8},
                     "saveStats": {"ground_passes_completed": 0}}
        basic = {"fixtureId": 3, "date": "2025-09-15", "minutes": 10, "rating": None}
        months = [{"players": [{"playerEaId": 7, "appearances": [august]}]},
                  {"players": [{"playerEaId": 7, "appearances": [september, basic, august]},
                               {"playerEaId": 8}]}]
        totals = period_player_statistics(months)
        player = totals[7]
        self.assertEqual((player["appearances"], player["minutes"], player["averageRating"]), (3, 143, 7.5))
        self.assertEqual(player["matchStats"]["values"]["pass_accuracy_pct_derived"], 57.5)
        self.assertEqual(player["matchStats"]["coverage"]["pass_accuracy_pct_derived"], 2)
        self.assertEqual(player["matchStats"]["values"]["blocks"], 0)
        self.assertEqual(player["matchStats"]["coverage"]["blocks"], 1)
        self.assertEqual(player["careerFile"]["values"], {"ground_passes_completed": 4})
        self.assertEqual(player["officialDeltas"]["values"], {"goals_derived": 1})
        self.assertNotIn("goals_derived", player["matchStats"]["values"])
        self.assertEqual((player["fixtures"][0]["historyMinutes"], player["fixtures"][0]["detailedMinutes"]), (42, 43))
        self.assertFalse(player["fixtures"][-1]["hasMatchStats"])
        self.assertEqual(totals[8]["matchStats"]["values"], {})
        self.assertIsNone(totals[8]["minutes"])

    def test_ratio_with_incomplete_inputs_is_unavailable_and_basic_game_stays_in_coverage(self):
        player = player_statistics([
            {"fixtureId": 1, "date": "2026-01-01", "detail": {"passes": 5, "passes_completed": 4}},
            {"fixtureId": 2, "date": "2026-01-02", "detail": {"passes": 7}},
            {"fixtureId": 3, "date": "2026-01-03"},
        ])
        self.assertEqual(player["appearances"], 3)
        self.assertEqual(player["matchStats"]["coverage"]["passes_completed"], 1)
        self.assertNotIn("pass_accuracy_pct_derived", player["matchStats"]["values"])
