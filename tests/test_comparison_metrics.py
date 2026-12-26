import math
import unittest

from atlas.comparison_metrics import comparison_metrics, differences, metric_value, regularity
from atlas.match_stats import aggregate_detailed_stats


class ComparisonMetricTests(unittest.TestCase):
    def test_composites_use_only_the_intersection_and_rate_minutes_are_separate(self):
        rows = [
            {"fixture_id": 1, "minutes_played": 90, "goals_derived": 1, "assists": 2},
            {"fixture_id": 2, "minutes_played": 90, "goals_derived": 10},
            {"fixture_id": 3, "minutes_played": 0, "goals_derived": 2, "assists": 0},
            {"fixture_id": 4, "goals_derived": 3, "assists": 1},
        ]
        value = metric_value(rows, "goal_involvements", ("goals_derived", "assists"), "count")
        self.assertEqual(value["total"], 9)
        self.assertEqual(value["per90"], 3)
        self.assertEqual(value["fixtures"], [1, 3, 4])
        self.assertEqual(value["rateCoverage"]["fixtures"], [1])
        self.assertTrue(value["smallSample"])

    def test_ratios_are_pooled_not_averaged_and_do_not_pair_different_fixtures(self):
        rows = [{"fixture_id": 1, "passes": 10, "passes_completed": 5},
                {"fixture_id": 2, "passes": 90, "passes_completed": 81},
                {"fixture_id": 3, "passes_completed": 100}, {"fixture_id": 4, "passes": 100}]
        value = metric_value(rows, "pass_accuracy", ("passes_completed", "passes"), "percent")
        self.assertEqual(value["total"], 86)
        self.assertEqual(value["denominator"], 100)
        self.assertEqual(value["fixtures"], [1, 2])

    def test_pressure_gap_requires_all_four_components(self):
        rows = [{"fixture_id": 1, "passes": 10, "passes_completed": 9,
                 "passes_under_pressure": 2, "passes_completed_under_pressure": 1},
                {"fixture_id": 2, "passes": 100, "passes_completed": 100}]
        fields = ("passes_completed_under_pressure", "passes_under_pressure", "passes_completed", "passes")
        value = metric_value(rows, "pressure_accuracy_gap", fields, "pp")
        self.assertEqual(value["total"], -40)
        self.assertEqual(value["fixtures"], [1])

    def test_zero_missing_and_nonfinite_have_distinct_semantics(self):
        rows = [{"fixture_id": 1, "minutes_played": 90, "assists": 0},
                {"fixture_id": 2, "minutes_played": 90, "assists": math.nan},
                {"fixture_id": 3, "assists": True}, {"fixture_id": 4, "assists": -1}]
        value = metric_value(rows, "assists", ("assists",), "count")
        self.assertEqual((value["total"], value["per90"], value["fixtures"]), (0, 0, [1]))
        ratio = metric_value(rows, "minutes_per_assist", ("minutes_played", "assists"), "minutes")
        self.assertIsNone(ratio["total"])
        self.assertEqual(ratio["reason"], "zero_denominator")
        missing = metric_value(rows, "shots", ("shots",), "count")
        self.assertEqual(missing["reason"], "missing_components")

    def test_minutes_per_involvement_uses_paired_minutes_not_period_minutes(self):
        rows = [{"fixture_id": 1, "minutes_played": 90, "goals_derived": 1, "assists": 2},
                {"fixture_id": 2, "minutes_played": 90, "goals_derived": 3},
                {"fixture_id": 3, "goals_derived": 10, "assists": 10}]
        value = metric_value(rows, "minutes_per_involvement", ("minutes_played", "goals_derived", "assists"), "minutes")
        self.assertEqual(value["total"], 30)
        self.assertEqual(value["denominator"], 3)

    def test_precise_sums_and_differences_precede_display_rounding(self):
        a = [{"fixture_id": 1, "minutes_played": 90, "npk_expected_goals": .12349, "expected_assists": .01001}]
        b = [{"fixture_id": 2, "minutes_played": 90, "npk_expected_goals": .12341, "expected_assists": .01002}]
        metric = next(m for m in comparison_metrics([a,b], keeper=False) if m["metric"] == "npkxg_plus_xa")
        self.assertAlmostEqual(metric["differences"]["total"]["absolute"], .00007)
        self.assertEqual(aggregate_detailed_stats(a)["npk_expected_goals"], .123)
        self.assertEqual(aggregate_detailed_stats(a, precise=True)["npk_expected_goals"], .12349)

    def test_swap_reverses_absolute_and_recalculates_relative(self):
        self.assertEqual(differences(5,10), {"absolute": -5, "relative": -50})
        self.assertEqual(differences(10,5), {"absolute": 5, "relative": 100})
        self.assertIsNone(differences(5,0)["relative"])
        self.assertIsNone(differences(-2,-1,signed=True)["relative"])
        self.assertEqual(differences(None,1), {"absolute": None, "relative": None})

    def test_signed_balances_have_total_and_per90_but_no_relative_difference(self):
        a = [{"fixture_id": 1, "minutes_played": 45, "npk_goals": 0, "npk_expected_goals": 1.5}]
        b = [{"fixture_id": 2, "minutes_played": 90, "npk_goals": 1, "npk_expected_goals": 1}]
        metric = next(m for m in comparison_metrics([a,b], keeper=False) if m["metric"] == "finishing_balance")
        self.assertEqual(metric["values"][0]["total"], -1.5)
        self.assertEqual(metric["values"][0]["per90"], -3)
        self.assertIsNone(metric["differences"]["per90"]["relative"])

    def test_one_player_missing_does_not_suppress_the_other(self):
        row = comparison_metrics([[{"fixture_id": 1, "minutes_played": 10, "saves": 2}],[]],keeper=True)
        metric = next(m for m in row if m["metric"] == "saves")
        self.assertEqual(metric["values"][0]["per90"], 18)
        self.assertIsNone(metric["values"][1]["per90"])

    def test_unknown_non_penalty_denominator_is_not_replaced_with_non_set_piece_shots(self):
        metrics = comparison_metrics([[{"fixture_id":1,"tracker_non_set_piece_shots":9}],[]],keeper=False)
        self.assertFalse(any("per_nonpenalty" in m["metric"] for m in metrics))

    def test_regularity_empty_single_and_population_thresholds(self):
        self.assertIsNone(regularity([])["ratingStdDev"])
        one = regularity([{"rating":7,"minutes":30}])
        self.assertEqual((one["ratingStdDev"],one["medianRating"],one["meanMinutes"]),(0,7,30))
        many = regularity([{"rating":r,"minutes":m} for r,m in [(6,90),(6.5,45),(7,None),(8,15)]])
        self.assertEqual(many["medianRating"], 6.75)
        self.assertEqual(many["ratingAtLeast7"], 50)
        self.assertEqual(many["ratingAtLeast8"], 25)
        self.assertEqual(many["ratingAtLeast9"], 0)
        self.assertEqual(regularity([{"rating": 9}, {"rating": None}])["ratingAtLeast9"], 100)
        self.assertEqual(many["ratingBelow65"], 25)
        self.assertEqual(many["meanMinutes"], 50)
        self.assertEqual(many["minutesGames"], 3)
        self.assertAlmostEqual(many["ratingStdDev"], .739509972887452)
