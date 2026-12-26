import unittest

from atlas.collective_reports import collective_calendar, normalize_collective, period_change, project_collective


def player(pid, appearances=(), *, key=None, position="CM"):
    return {"playerEaId": pid, "name": f"Player {pid}", "position": position,
            "identity": {"key": key or f"1:{pid}:1"}, "appearances": list(appearances)}


def appearance(fixture_id, passes=None, minutes=90, rating=None, *, position="CM"):
    detail = {} if passes is None else {"passes": passes, "minutes_played": minutes}
    return {"fixtureId": fixture_id, "detail": detail, "minutes": minutes, "rating": rating,
            "position": position, "date": "2027-01-05"}


def month(label, *players, matches=()):
    return {"month": label, "players": players, "matches": list(matches)}


def report(*months):
    return {"teamEaId": 10, "snapshotCareerDate": "2027-02-05", "months": list(months)}


class CollectiveReportsTests(unittest.TestCase):
    def select(self, product, **options):
        return normalize_collective({"product": product, **options})

    def test_exposure_changes_leader_and_thresholds_do_not_round(self):
        native = report(month("2027-01",
                              player(7, (appearance(i, 2, 90) for i in range(5))),
                              player(8, (appearance(i, 1.6, 60) for i in range(5))),
                              player(9, (appearance(i, 2, 59.99) for i in range(5))),
                              player(10, (appearance(i, 2, 90) for i in range(4))),
                              player(11, (appearance(i, 0, 90) for i in range(5)))))
        args = dict(foundation="passes", metric="passes", source="matchStats", direction="desc")
        total = project_collective(native, self.select("ranking", unit="total", **args))
        rates = project_collective(native, self.select("ranking", unit="per90", **args))
        self.assertEqual([row["playerEaId"] for row in total["rows"] if "rank" in row], [7, 8, 11])
        self.assertEqual([row["playerEaId"] for row in rates["rows"] if "rank" in row], [8, 7, 11])
        self.assertEqual([row["value"] for row in rates["rows"] if "rank" in row], [2.4, 2., 0.])
        self.assertEqual(rates["populations"][0]["exclusions"], {"leaderboard_small_sample": 2})
        self.assertFalse(rates["rows"][0]["sample"]["reliable"])
        self.assertTrue(rates["rows"][1]["sample"]["reliable"])

    def test_exact_tie_and_position_filters_use_appearance_role(self):
        native = report(month("2027-01", *[
            player(pid, [appearance(i, count, position="CM") for i in range(5)]
                   + [appearance(6, 100, position="ST")], position="ST")
            for pid, count in ((9, 4), (7, 2), (8, 2))
        ]))
        result = project_collective(native, self.select("ranking", foundation="passes", metric="passes",
                                                       source="matchStats", unit="total", direction="asc", position="CM"))
        self.assertEqual([(row["playerEaId"], row["rank"], row["value"]) for row in result["rows"]],
                         [(7, 1, 10), (8, 1, 10), (9, 3, 20)])

    def test_rank_reliability_and_empty_position_are_separate_from_eligibility(self):
        native = report(month("2027-01", player(7, [appearance(i, 2, 89.8) for i in range(5)]),
                              player(8, [appearance(i, 1, 90) for i in range(5)])))
        selection = self.select("ranking", foundation="passes", metric="passes", source="matchStats",
                                unit="total", direction="desc")
        valid = project_collective(native, selection)
        self.assertEqual([(row["rank"], row["rate"]["minutes"], row["sample"]["reliable"]) for row in valid["rows"]],
                         [(1, 449., False), (2, 450., True)])
        empty = project_collective(native, selection | {"position": "ST"})
        self.assertEqual(empty["populations"], [{"unit": "players", "initial": 2, "eligible": 0,
                                                "exclusions": {"no_observed_position": 2}}])

    def test_constancy_uses_unique_raw_grades_and_no_ranking_threshold(self):
        played = [appearance(i, rating=note) for i, note in enumerate((6.999, 7, 8, 9), 1)]
        native = report(month("2027-01", player(7, [*played, played[0]]), player(8, [appearance(1, rating=0)])))
        result = project_collective(native, self.select("consistency"))
        first, second = result["rows"]
        self.assertEqual((first["ratedGames"], first["medianRating"], first["ratingAtLeast7"],
                          first["ratingAtLeast8"], first["ratingAtLeast9"]), (4, 7.5, 75, 50, 25))
        self.assertAlmostEqual(first["meanRating"], (6.999 + 7 + 8 + 9) / 4)
        self.assertIsNone(second["medianRating"])
        self.assertEqual(second["reason"], "no_rated_appearances")

    def test_comparison_and_evolution_preserve_signed_orientation_and_exposure(self):
        native = report(month("2026-12", player(7, [appearance(1, 0)]), player(8, [appearance(1, 3)])),
                        month("2027-01", player(7, [appearance(2, 3)])))
        metrics = dict(foundation="passes", source="matchStats", unit="total")
        comparison = project_collective(native, self.select("comparison", player_id=7, other_player_id=8,
                                                            month="2026-12", **metrics))
        row = next(row for row in comparison["rows"] if row["metric"] == "passes")
        self.assertEqual(row["difference"], {"absolute": -3., "relative": -100.})
        evolution = self.select("evolution", player_id=7, left_start_month="2026-12", left_end_month="2026-12",
                                right_start_month="2027-01", right_end_month="2027-01", **metrics)
        result = project_collective(native, evolution)
        row = next(row for row in result["rows"] if row["metric"] == "passes")
        self.assertEqual(row["difference"], {"absolute": 3., "relative": None})
        self.assertEqual(len(result["populations"]), 2)
        self.assertEqual(period_change(40, 60, percentage=True), {"absolute": 20, "relative": None})

    def test_evolution_keeps_missing_window_and_defends_reused_player_id(self):
        args = self.select("evolution", player_id=7, left_start_month="2026-12", left_end_month="2026-12",
                           right_start_month="2027-01", right_end_month="2027-01",
                           foundation="passes", source="matchStats", unit="total")
        december = month("2026-12", player(7, [appearance(1, 2)], key="old"))
        empty = project_collective(report(december, month("2027-01")), args)
        row = next(row for row in empty["rows"] if row["metric"] == "passes")
        self.assertEqual((row["left"]["value"], row["right"]["reason"], row["difference"]["absolute"]),
                         (2., "player_absent", None))
        january = month("2027-01", player(7, [appearance(2, 7)], key="new"))
        reused = project_collective(report(december, january), args)
        self.assertTrue(all(row["reason"] == "identity_changed" for row in reused["rows"]))

    def test_unlinked_appearances_and_incompatible_pairs_do_not_count_as_eligible(self):
        unknown = player(7, [appearance(1, rating=1)]) | {"identity": None}
        native = report(month("2026-12", unknown), month("2027-01", player(7, [appearance(2, rating=9)])))
        result = project_collective(native, self.select("consistency", player_id=7))
        self.assertEqual(result["rows"][0]["reason"], "identity_unavailable")
        self.assertIsNone(result["rows"][0]["meanRating"])
        keeper = player(7, [appearance(2, 4, position="GK")], position="GK")
        outfield = player(8, [appearance(2, 3)])
        native = report(month("2027-01", keeper, outfield))
        comparison = self.select("comparison", player_id=7, other_player_id=8, foundation="passes",
                                 source="matchStats", unit="per90")
        result = project_collective(native, comparison)
        self.assertEqual(result["populations"][0], {"unit": "players", "initial": 2, "eligible": 0,
                                                  "exclusions": {"mixed_goalkeeper_and_outfield": 2}})

    def test_percentage_evolution_uses_aligned_denominators_and_percentage_points(self):
        def passing(fid, total, completed):
            return {**appearance(fid), "detail": {"passes": total, "passes_completed": completed, "minutes_played": 90}}

        native = report(month("2026-12", player(7, [passing(1, 4, 2), passing(2, 1000, None)])),
                        month("2027-01", player(7, [passing(3, 3, 3), passing(4, 2, 1)])))
        result = project_collective(native, self.select("evolution", player_id=7,
                                                         left_start_month="2026-12", left_end_month="2026-12",
                                                         right_start_month="2027-01", right_end_month="2027-01",
                                                         foundation="passes", source="matchStats", unit="percent"))
        row = next(row for row in result["rows"] if row["metric"] == "pass_accuracy")
        self.assertEqual((row["left"]["value"], row["right"]["value"]), (50, 80))
        self.assertEqual((row["left"]["rate"]["denominator"], row["right"]["rate"]["denominator"]), (4, 5))
        self.assertEqual(row["difference"], {"absolute": 30, "relative": None})
        self.assertEqual(row["differenceUnit"], "percentage_points")

    def test_conflicting_duplicate_appearance_does_not_select_an_arbitrary_grade(self):
        native = report(month("2027-01", player(7, [appearance(1, rating=6), appearance(1, rating=9)])))
        with self.assertRaisesRegex(ValueError, "conflicting_player_fixture"):
            project_collective(native, self.select("consistency"))

    def test_known_identity_survives_missing_profile_and_reuse_is_excluded(self):
        old_a = player(7, [appearance(1, rating=7)], key="a")
        old_b = player(8, [appearance(1, rating=6)], key="b")
        unknown = {**player(7), "identity": None}
        reused = player(8, [appearance(2, rating=9)], key="b-new")
        native = report(month("2026-12", old_a, old_b), month("2027-01", unknown, reused))
        rows = project_collective(native, self.select("consistency"))["rows"]
        self.assertEqual((rows[0]["identity"]["key"], rows[0]["medianRating"]), ("a", 7))
        self.assertEqual((rows[1]["identity"], rows[1]["reason"]), (None, "ambiguous_identity"))

    def test_opposition_uses_paired_fixture_means_and_player_exposure(self):
        def paired(own, opponent, known=11):
            return {"own": {"average": own, "played": 11, "known": known},
                    "opponent": {"average": opponent, "played": 15, "known": 15}}

        matches = [{"fixtureId": i, "strength": paired(a, b, k)}
                   for i, (a, b, k) in enumerate(((70, 76, 11), (72, 80, 8), (65, None, 11)), 1)]
        native = report(month("2027-01", player(7, [{**appearance(1), "strength": matches[0]["strength"]}]),
                              matches=matches))
        collective = project_collective(native, self.select("opposition"))["rows"][0]
        self.assertEqual((collective["games"], collective["eligible"], collective["gap"], collective["partial"]),
                         (2, 3, 7, 1))
        individual = project_collective(native, self.select("opposition", player_id=7))["rows"][0]
        self.assertEqual((individual["games"], individual["eligible"], individual["gap"]), (1, 1, 6))

    def test_dossier_uses_individual_foundations_and_trustworthy_role_provenance(self):
        native = report(month("2027-01", player(7, [appearance(1, 7, rating=8)], position="ST")))
        rows = project_collective(native, self.select("dossier", player_id=7))["rows"]
        row, = rows
        self.assertEqual(row["registeredPosition"], "ST")
        self.assertEqual(row["observedPositions"], ["CM"])
        self.assertEqual(row["regularity"]["medianRating"], 8)
        self.assertEqual(len(row["foundations"]), 8)
        info = next(item for item in row["foundations"] if item["foundation"] == "passes")
        self.assertEqual(info["evidence"][0]["rate"]["total"], 7.)
        self.assertEqual(row["detail"], {"report": "performance", "section": "rates", "player_id": 7})

    def test_calendar_selection_and_rejection_of_invalid_combinations(self):
        native = report(month("2026-12"), month("2027-02"))
        calendar = collective_calendar(native, "2026-12-01", "2027-02-05")
        result = project_collective(native, self.select("consistency", semester=1), calendar=calendar)
        self.assertEqual(result["windows"][0]["months"], ["2027-01", "2027-02"])
        with self.assertRaisesRegex(ValueError, "overlapping_periods"):
            self.select("evolution", left_start_month="2026-12", left_end_month="2027-01",
                        right_start_month="2027-01", right_end_month="2027-02",
                        foundation="passes", source="matchStats", unit="perGame")
        with self.assertRaisesRegex(ValueError, "invalid_metric_source"):
            self.select("ranking", foundation="passes", source="goalkeeperContext", metric="passes",
                        unit="per90", direction="desc")
        with self.assertRaisesRegex(ValueError, "invalid_arguments"):
            self.select("dossier", player_id=7, position="CM")
