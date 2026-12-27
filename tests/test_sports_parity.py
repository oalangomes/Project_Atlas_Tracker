import unittest

from tests.sports_parity import (compare_report_details, diff, index_unique, recompose_fixture_parts,
                                 recompose_markdown, strict_json_loads)


class SportsParityTests(unittest.TestCase):
    def test_asymmetric_keys_and_types(self):
        for a, b in [({}, {"m": None}), ({"m": 0}, {"m": False}),
                     ({"m": 0}, {"m": None}), ({"m": []}, {"m": {}})]:
            self.assertEqual(diff(a, b), ["$.m"])
            self.assertEqual(diff(b, a), ["$.m"])
        with self.assertRaisesRegex(ValueError, "duplicate_key"):
            index_unique([{"id": 7}, {"id": 7}], lambda r: r["id"])

    def test_diff_retains_all_paths_and_order(self):
        a = {"rank": ["a", "b"], "text": "x", "n": 2.0}
        b = {"rank": ["b", "a"], "text": "y", "n": 2}
        self.assertEqual(diff(a, b), ["$.n", "$.rank[0]", "$.rank[1]", "$.text"])

    def test_report_comparison_keeps_extra_fields_and_composite_entities(self):
        left = [{"section": "players", "key": "7", "value": {"name": "A", "a.b": 1}},
                {"section": "player_months", "key": "7:2026-01", "value": {"value": 2}}]
        right = [{"section": "players", "key": "7", "value": {"name": "A", "a.b": 2}},
                 {"section": "player_months", "key": "7:2026-02", "value": {"value": 2}}]
        with self.assertRaisesRegex(ValueError, "duplicate_key"):
            compare_report_details(left + [left[0]], right)
        details = compare_report_details(left, right)
        self.assertEqual(details, [
            {"path": "$.player_months[7:2026-01]", "side": "left", "type": "dict"},
            {"path": "$.player_months[7:2026-02]", "side": "right", "type": "dict"},
            {"path": "$.players[7].<field#1>", "side": "both", "type": "int/int"},
        ])
        private = {"section": "players", "key": "private-name", "value": 7}
        self.assertNotIn("private-name", str(compare_report_details([private], [])))
        numeric = left[0] | {"key": 7}
        self.assertEqual({item["side"] for item in compare_report_details([left[0]], [numeric])}, {"left", "right"})

    def test_parser_rejects_non_finite_numbers(self):
        for raw in ("NaN", "Infinity", "-Infinity", '{"x":NaN}', '{"x":1,"x":2}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                strict_json_loads(raw)
        self.assertEqual(strict_json_loads('{"x":1}'), {"x": 1})

    def test_match_order_diagnostics_preserve_independent_entity_differences(self):
        def match(key, value):
            return {"section": "matches", "key": key, "value": {"value": value}}

        left = [match("3", 1), match("4", 2), match("5", 3)]
        right = [match("4", 7), match("3", 1), match("6", 3)]
        for a, b, left_only, right_only in ((left, right, "5", "6"), (right, left, "6", "5")):
            self.assertEqual({entry["path"]: entry["side"] for entry in compare_report_details(a, b)}, {
                "$.matches.order[0]": "both", "$.matches.order[1]": "both",
                "$.matches[4].value": "both",
                f"$.matches[{left_only}]": "left", f"$.matches[{right_only}]": "right",
            })

    def test_fixture_parts_recompose_with_composite_keys(self):
        def parent(section, key, child):
            value = {"playerEaId": 8, "statistics": {"fixtureParts": [child]}}
            if section == "player_months":
                value["month"] = "2026-01"
            return {"section": section, "key": key, "value": value}
        def child(key, fixture_id):
            return {"section": "fixtures", "key": key, "value": {"playerEaId": 8,
                    "fixtures": [{"fixtureId": fixture_id, "date": "2026-01-01"}]}}
        rows = [parent("players", "8", "fixtures:players:8:0"),
                parent("player_months", "8:2026-01", "fixtures:player_months:8:2026-01:0"),
                child("players:8:0", 3), child("player_months:8:2026-01:0", 4)]
        rebuilt = recompose_fixture_parts(rows)
        self.assertEqual(len(rebuilt), 2)
        self.assertIn("fixtureParts", rows[0]["value"]["statistics"])
        self.assertEqual(rebuilt[0]["value"]["statistics"]["fixtures"], [{"fixtureId": 3, "date": "2026-01-01"}])
        self.assertEqual(rebuilt[1]["value"]["statistics"]["fixtures"], [{"fixtureId": 4, "date": "2026-01-01"}])
        extra_field = rows[2] | {"value": rows[2]["value"] | {"extra": 1}}
        stats = rows[0]["value"]["statistics"] | {"fixtures": []}
        overwritten_parent = rows[0] | {"value": rows[0]["value"] | {"statistics": stats}}
        for invalid in (rows + [rows[2]], rows[:2] + [child("players:9:0", 3), rows[3]],
                        rows[:2] + [rows[2]], rows[:2] + [extra_field, rows[3]],
                        [overwritten_parent] + rows[1:]):
            with self.assertRaises(ValueError):
                recompose_fixture_parts(invalid)
        mismatched_player = rows[:3] + [dict(rows[3], value={"playerEaId": 9, "fixtures": [{"fixtureId": 4}]})]
        with self.assertRaisesRegex(ValueError, "fixture_part_player_mismatch"):
            recompose_fixture_parts(mismatched_player)

    def test_markdown_recomposition_requires_contiguous_indices(self):
        rows = [{"fileName": "x.md", "index": 0, "content": "A"},
                {"fileName": "x.md", "index": 1, "content": "B"}]
        self.assertEqual(recompose_markdown(rows), {"fileName": "x.md", "content": "AB"})
        for invalid in (rows + [rows[0]], [{"fileName": "x.md", "index": 1, "content": "B"}],
                        [rows[0], {"fileName": "y.md", "index": 1, "content": "B"}],
                        [{"fileName": "x.md", "index": True, "content": "A"}]):
            with self.assertRaises(ValueError):
                recompose_markdown(invalid)

    def test_fixture_part_must_match_parent_month_and_player_id(self):
        player = {"section": "player_months", "key": "8:2026-01",
                  "value": {"playerEaId": 8, "month": "2026-01",
                            "statistics": {"fixtureParts": ["fixtures:player_months:8:2026-01:0"]}}}
        part = {"section": "fixtures", "key": "player_months:8:2026-01:0",
                "value": {"playerEaId": 8, "fixtures": [{"fixtureId": 4, "date": "2026-02-01"}]}}
        with self.assertRaisesRegex(ValueError, "fixture_part_month_mismatch"):
            recompose_fixture_parts([player, part])
        with self.assertRaisesRegex(ValueError, "fixture_part_player_mismatch"):
            recompose_fixture_parts([player | {"value": player["value"] | {"playerEaId": 9}},
                                     part | {"value": part["value"] | {"playerEaId": 9}}])


if __name__ == "__main__":
    unittest.main()
