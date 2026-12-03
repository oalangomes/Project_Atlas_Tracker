"""Presentation counts follow visible records without discarding source counts."""
import copy
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from atlas.server_http import ApiHandler
from atlas.settings import SettingsService


class MovementVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("CREATE TABLE snapshots(id,career_id); INSERT INTO snapshots VALUES(120,1);")
        self.conn.execute("PRAGMA query_only=ON")
        database = SimpleNamespace(connect=lambda: self.conn)
        self.settings = SettingsService(database)
        self.settings.hidden_ids = Mock(return_value={
            "players": {99}, "teams": {90}, "competitions": set(), "leagues": set()})
        self.handler = ApiHandler.__new__(ApiHandler)
        self.handler.server = SimpleNamespace(state=SimpleNamespace(database=database,
            settings=self.settings, club_names=SimpleNamespace(apply_payload=lambda p, c: p)))

    def present(self, route, payload):
        self.handler.path = f"/api/snapshots/120/{route}?season_index=1"
        return self.handler._presentation_payload(copy.deepcopy(payload))

    def test_loans_filter_on_off_keeps_source_counts_and_cutoff(self):
        incoming = {"player_ea_id": 7, "source": "snapshot"}
        hidden = {"player_ea_id": 99, "source": "snapshot"}
        unknown = {"player_ea_id": None, "source": "manual"}
        original = {"snapshot": {"id": 120, "career_id": 1}, "seasonIndex": 1,
            "all": [incoming, hidden, unknown], "incoming": [incoming, hidden], "outgoing": [],
            "summary": {"incoming": 2, "outgoing": 0, "global": 3, "imported": 2, "manual": 1}}
        visible = self.present("loans", original)
        self.assertEqual(visible["summary"], {"incoming": 1, "outgoing": 0, "global": 2, "imported": 1, "manual": 1})
        self.assertEqual(visible["all"], [incoming, unknown])
        self.assertEqual(visible["sourceSummary"], original["summary"])
        self.assertEqual(visible["summaryScope"], "visible_records")
        self.assertEqual(visible["snapshot"], original["snapshot"])
        self.assertEqual(visible["seasonIndex"], 1)
        self.settings.hidden_ids.assert_called_once_with(career_id=1, snapshot_id=120)
        self.assertEqual(self.present("loans", visible), visible)
        self.settings.hidden_ids.return_value = {k: set() for k in self.settings.hidden_ids.return_value}
        unfiltered = self.present("loans", original)
        self.assertEqual(unfiltered["summary"], original["summary"])
        self.assertEqual(unfiltered["all"], original["all"])
        self.assertEqual(unfiltered["sourceSummary"], original["summary"])

    def test_transfers_zero_fee_unknown_fee_and_observed_basis_survive_filter(self):
        items = [
            {"player_ea_id": 7, "direction": "Incoming", "source": "manual", "fee": 0},
            {"player_ea_id": 8, "direction": "Outgoing", "source": "presigned", "fee": None},
            {"player_ea_id": 99, "direction": "Incoming", "source": "manual", "fee": 100},
            {"direction": "Global", "from_team_ea_id": 90, "to_team_ea_id": 90, "source": "snapshot"},
            {"direction": "Global", "from_team_ea_id": 90, "to_team_ea_id": 10, "source": "snapshot"},
        ]
        raw = {"own": 3, "incoming": 2, "outgoing": 1, "global": 5, "manual": 2,
               "observed": 1, "hasComparisonBasis": True, "knownFees": 2, "unknownFees": 1}
        payload = {"all": items, "own": items[:3], "summary": raw}
        visible = self.present("transfers", payload)
        self.assertEqual(visible["summary"], {**raw, "own": 2, "incoming": 1, "global": 3,
                                            "manual": 1, "knownFees": 1})
        self.assertEqual(visible["sourceSummary"], raw)
        self.assertEqual(visible["own"], items[:2])
        self.assertEqual(visible["all"], items[:2] + items[4:])
        self.settings.hidden_ids.return_value = {k: set() for k in self.settings.hidden_ids.return_value}
        self.assertEqual(self.present("transfers", payload)["summary"], raw)

    def test_unrelated_route_and_error_payload_have_no_movement_metadata(self):
        payload = {"all": [], "summary": {"global": 9}}
        self.assertEqual(self.present("contracts", payload), payload)
        error = {"error": "Snapshot missing"}
        self.assertEqual(self.present("loans", error), error)


if __name__ == "__main__":
    unittest.main()
