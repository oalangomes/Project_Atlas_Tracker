"""Keep individual report totals aligned with the fixture sources."""
import unittest

from atlas.match_stats import _WIDE_COUNTERS
from atlas.report_rates import RATE_GROUPS, SAVE_PASS_FIELDS
from atlas.fc26_save_comparison import SHOOTING_DEFENDING_FALLBACK_METRICS
from atlas.report_player_statistics import fixture_strength, period_player_statistics, player_statistics
from atlas.monthly_report_markdown import _individual_stats_lines


class ReportPlayerStatisticsTests(unittest.TestCase):
    def test_ratings_use_unique_appearances_and_unrounded_cumulative_thresholds(self):
        games = [{"fixtureId": index, "rating": value} for index, value in
                 enumerate((None, 0, 11, 6.999, 7, 8, 9))]
        stats = player_statistics(games + [games[-1]])
        self.assertEqual(stats["matchesWithRating"], 4)
        regularity = stats["regularity"]
        self.assertEqual(regularity["medianRating"], 7.5)
        self.assertEqual([regularity[f"ratingAtLeast{cut}"] for cut in (7, 8, 9)], [75, 50, 25])
        self.assertIn("≥ 9 · 25,0% (1/4)", " ".join(_individual_stats_lines(stats)))
        self.assertIsNone(player_statistics(games[:3])["regularity"]["ratingAtLeast9"])

    def test_strength_excludes_unused_bench_and_unpaired_fixtures(self):
        def player(pid, side, minutes, overall):
            return dict(playerEaId=pid, teamIndex=side, stats={"minutes_played": minutes}, overall=overall)
        detail = dict(snapshotId=50, teams=[dict(teamIndex=0, teamEaId=10), dict(teamIndex=1, teamEaId=20)],
                      players=[player(1, 1, 90, 70), player(2, 1, 1, 80), player(3, 1, 0, 99),
                               player(4, 0, 45, 85), player(5, 0, 45, None)])
        strength = fixture_strength(detail, 20, 10)
        self.assertEqual(strength["own"], dict(average=75, known=2, played=2))
        self.assertEqual(strength["opponent"], dict(average=85, known=1, played=2))
        self.assertIsNone(fixture_strength(detail, 20, 30))
        other = dict(own=dict(average=67, known=1, played=1), opponent=dict(average=71, known=1, played=1))
        games = [dict(fixtureId=1, minutes=1, strength=strength), dict(fixtureId=2, minutes=87, strength=other),
                 dict(fixtureId=3, minutes=20), dict(fixtureId=4, minutes=0, strength=strength)]
        result = player_statistics(games + [games[0]])
        self.assertEqual(result["strength"], dict(own=71, opponent=78, gap=7, games=2, eligible=3, partial=1))

    def test_rates_pair_each_metric_to_its_own_minutes_and_preserve_zero(self):
        stats = player_statistics([dict(fixtureId=1, detail=dict(minutes_played=30, shots=0, expected_assists=0.01234)),
                                   dict(fixtureId=2, detail=dict(minutes_played=90, shots=2, passes=1)),
                                   dict(fixtureId=3, detail=dict(passes=3))])
        rates = stats["matchStats"]["rates"]
        self.assertEqual(rates["shots"], dict(perMinute=2/120, per90=1.5, minutes=120, games=2,
                                              total=2, perGame=1, foundation="finalizacao", coveragePct=200/3))
        self.assertAlmostEqual(rates["expected_assists"]["perMinute"], 0.01234/30)
        self.assertNotIn("passes", rates)

    def test_all_individual_counts_and_only_additive_composites_have_one_foundation(self):
        detail = dict.fromkeys(_WIDE_COUNTERS, 1)
        detail.update(minutes_played=45, game_rating=7, pass_accuracy_pct_derived=100,
                      npk_expected_goals=0.123456, expected_assists=0.135795)
        fallback = [field for field, _, _ in SHOOTING_DEFENDING_FALLBACK_METRICS]
        saved = dict.fromkeys([*SAVE_PASS_FIELDS, *fallback], 0)
        stats = player_statistics([dict(fixtureId=4, detail=detail, saveStats=saved)])
        rates = stats["matchStats"]["rates"]
        excluded = {"minutes_played", "shootout_goals", "shootout_saves", "shootout_goals_conceded"}
        composites = {"xg_plus_xa", "npk_finishing_delta", "possession_balance"}
        self.assertEqual(set(rates), (set(_WIDE_COUNTERS) - excluded) | composites)
        self.assertAlmostEqual(rates["xg_plus_xa"]["per90"], (0.123456 + 0.135795)*2)
        self.assertAlmostEqual(rates["npk_finishing_delta"]["perMinute"], (1-0.123456)/45)
        self.assertEqual(rates["possession_balance"]["per90"], 0)
        self.assertEqual(set(stats["careerFile"]["rates"]), set(saved))
        self.assertEqual(stats["careerFile"]["rates"]["shots"]["per90"], 0)
        self.assertEqual(rates["shots"]["per90"], 2)
        fields = [key for group in RATE_GROUPS.values() for key in group]
        self.assertCountEqual(fields, [*rates, *SAVE_PASS_FIELDS, "goalsPrevented"])
        self.assertNotIn("minutes_played", saved)
        markdown = "\n".join(_individual_stats_lines(stats))
        self.assertIn("**Criação**", markdown)
        self.assertIn("Por jogo | Por minuto | Por 90 min", markdown)
        self.assertIn("Passes rasteiros certos | 0,000", markdown)

    def test_save_and_deltas_use_only_time_linked_to_their_own_fixture(self):
        games = [dict(fixtureId=1, detail={"minutes_played": 30, "possession_won": 2}, historyMinutes=29,
                      saveStats={"through_passes_completed": 2}, reconstructed={"assists": 1}),
                 dict(fixtureId=2, historyMinutes=15, saveStats={"through_passes_completed": 0}),
                 dict(fixtureId=3, detail={"minutes_played": 0, "possession_lost": 1}, historyMinutes=88,
                      saveStats={"ground_passes_completed": 3}, reconstructed={"goals": 1}),
                 dict(fixtureId=4, minutes=90, reconstructed={"goals": None})]
        stats = player_statistics([*games, games[0]])
        self.assertNotIn("possession_balance", stats["matchStats"]["rates"])
        save = stats["careerFile"]
        self.assertEqual(save["rates"]["through_passes_completed"], dict(
            foundation="passes", total=2, perGame=1, perMinute=2/45, per90=4, minutes=45, games=2, coveragePct=50))
        self.assertNotIn("ground_passes_completed", save["rates"])
        self.assertEqual(save["values"]["ground_passes_completed"], 3)
        self.assertEqual(stats["officialDeltas"]["matches"], 2)
        self.assertEqual(stats["officialDeltas"]["rates"]["assists"]["per90"], 3)
        self.assertNotIn("goals_derived", stats["officialDeltas"]["rates"])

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
