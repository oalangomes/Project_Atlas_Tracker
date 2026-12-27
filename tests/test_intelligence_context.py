"""CT-01 and CT-02 at the edition and source boundary."""
from dataclasses import replace
import unittest

from atlas.intelligence_context import Cut, EditionContext


class EditionContextTests(unittest.TestCase):
    def setUp(self):
        self.august = Cut("lab", 1, 17, 2, 137, "2026-08-30", 136, "aug", "2026-12-08T15:00:00Z", "r137")
        self.january = replace(self.august, snapshot_id=184, career_date="2027-01-01", import_sequence=183,
                               source_hash="jan", imported_at="2026-12-23T14:00:00Z", data_revision="r184")
        self.context = EditionContext(self.august, "2026-08-01", "2026-08-30", ("1:5:2", "fixture:40"),
                                      "historical", "2026-08-30", "2026-12-08T16:00:00Z",
                                      cut_evidence="controlled decision receipt")

    def test_ct01_refuses_other_scope_and_identity(self):
        fields = dict(kind="profile", event_date="2026-08-01", available_at=self.august.imported_at)
        for delta in ({"workspace": "other"}, {"career_id": 2}, {"club": 22}, {"season_index": 3}):
            with self.subTest(delta=delta):
                self.assertEqual(self.context.refusal(replace(self.august, **delta), **fields), "scope_mismatch")
        self.assertIsNone(self.context.refusal(self.august, entity="1:5:2", **fields))
        self.assertEqual(self.context.refusal(self.august, entity="1:5:138", **fields), "scope_mismatch")
        self.assertEqual(self.context.refusal(replace(self.august, data_revision="changed"), **fields),
                         "revision_mismatch")

    def test_ct02_refuses_source_later_than_decision_even_with_august_filter(self):
        self.assertEqual(self.context.refusal(self.january, kind="report", event_date="2026-08-01",
                                              available_at=self.january.imported_at), "later_source_cut")
        self.assertEqual(self.context.refusal(self.august, kind="memory", event_date="2026-08-01",
                                              available_at="2026-12-09T00:00:00Z"), "later_availability")
        self.assertEqual(self.context.refusal(self.august, kind="memory", event_date="2026-08-01",
                                              available_at=None), "availability_unproven")
        same_day_later = replace(self.august, snapshot_id=138)
        self.assertEqual(self.context.refusal(same_day_later, kind="report", event_date="2026-08-30",
                                              available_at=self.august.imported_at), "later_source_cut")

    def test_ct02_allows_known_calendar_and_keeps_retrospective_cuts_distinct(self):
        query = dict(event_date="2026-09-16", entity="fixture:40")
        self.assertIsNone(self.context.refusal(self.august, kind="schedule", available_at=self.august.imported_at,
                                              **query))
        self.assertEqual(self.context.refusal(self.august, kind="result", available_at=self.august.imported_at,
                                              **query), "later_event")
        ctx = replace(self.context, mode="retrospective", outcome=self.january)
        self.assertEqual(ctx.refusal(self.january, kind="result", available_at=self.january.imported_at, **query),
                         "retrospective_side_required")
        self.assertEqual(ctx.refusal(self.january, kind="result", available_at=self.january.imported_at,
                                     side="original", **query), "later_source_cut")
        self.assertIsNone(ctx.refusal(self.january, kind="result", available_at=self.january.imported_at,
                                      side="outcome", **query))

    def test_unproven_original_and_invalid_comparison_are_blocked(self):
        with self.assertRaisesRegex(ValueError, "original_cut_unproven"):
            replace(self.context, cut_evidence=None)
        with self.assertRaisesRegex(ValueError, "original_cut_unproven"):
            replace(self.context, cut=self.january)
        with self.assertRaisesRegex(ValueError, "invalid_outcome_cut"):
            replace(self.context, mode="retrospective", outcome=replace(self.january, club=99))
