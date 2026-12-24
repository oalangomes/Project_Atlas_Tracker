"""Guards for the Luna runner. No local Atlas, watcher or model required."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tests.qualify_intelligence_live import CURRENT, check_read, conversation, historical_cuts, season_filters


class LiveQualificationTests(TestCase):
    def test_season_crosses_calendar_year(self):
        cut = dict(period_start="2026-07-05", career_date="2027-01-10", club=1929)
        self.assertEqual(season_filters(cut), dict(team_id=1929, from_date="2026-07-05", through_date="2027-01-10"))
        for start in (None, "2027-07-01"):
            with self.assertRaisesRegex(ValueError, "invalid_season"):
                season_filters(cut | dict(period_start=start))

    def test_partial_requires_rows_and_keeps_coverage(self):
        packet = Mock(evidence={"report": {"status": "partial"}})
        packet.read.return_value = [{"coverage": "partial"}]
        self.assertEqual(check_read(packet, "report", "get_sporting_report"), packet.read.return_value)
        self.assertEqual(packet.evidence["report"]["status"], "partial")
        for status in ("empty", "unavailable", "partial", "ok"):
            packet.evidence["report"]["status"] = status
            packet.read.return_value = []
            with self.assertRaisesRegex(RuntimeError, "no_evidence"):
                check_read(packet, "report", "get_sporting_report")

    def test_history_checks_club_and_temporal_order_before_using_outcome(self):
        prior = dict(club=1929, season_index=2, import_sequence=136, career_date="2026-08-30")
        later = prior | dict(import_sequence=183, career_date="2027-01-01")
        cut = later | dict(import_sequence=186, career_date="2027-01-10")
        service = Mock()
        service._cut.side_effect = [prior, later]
        self.assertEqual(historical_cuts(service, cut), (prior, later))
        for override in (dict(club=2), dict(season_index=3), dict(import_sequence=136),
                         dict(career_date="2027-01-11"), dict(import_sequence=187)):
            service._cut.side_effect = [prior, later | override]
            with self.assertRaisesRegex(RuntimeError, "history_mismatch"):
                historical_cuts(service, cut)

    @patch("tests.qualify_intelligence_live.complete")
    def test_failure_stops_chain_without_manufacturing_a_turn(self, complete):
        complete.return_value = dict(id="1", status="failed", error="revision_changed")
        log = Mock()
        self.assertFalse(conversation(Mock(), 187, "current", CURRENT, "model", log))
        complete.assert_called_once()
        body = complete.call_args.args[1]
        self.assertEqual(body["turn_kind"], "question")
        self.assertNotIn("previous_id", body)
        self.assertEqual(log.call_args_list[0].kwargs["error"], "revision_changed")
        log.assert_called_with("blocked", session="current", remaining=3, failed_id="1")
