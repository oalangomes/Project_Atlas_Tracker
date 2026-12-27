"""Guards for the Luna runner. No local Atlas, watcher or model required."""
from copy import deepcopy
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts.atlas_sports_knowledge import SportsKnowledge, TOOLS
from scripts.atlas_sports_readers import fact
from tests.qualify_intelligence_live import (
    CURRENT, SPORTS_CONVERSATION, SPORTS_QUESTIONS, SPORTS_RETROSPECTIVE,
    _assert_rows, _require_same_identity, api, check_read, compare_reports, conversation, evidence_check,
    historical_cuts, season_filters,
)


class LiveQualificationTests(TestCase):
    def compare_synthetic_reports(self, mutate=None, change_rows=None):
        scope = dict(workspace="synthetic", career_id=1, season_index=1, snapshot_id=7)
        cut = dict(period_start="2026-12-01", career_date="2026-12-10")
        identity = dict(scope="s", policy="p", contract=1, build="b", data="d")
        month, pid = "2026-12", 259677
        summary = {"fixtureCount": 2, "ranking": ["A", "B"]}
        month_summary = {"month": month, "exports": 1}
        match = {"fixtureId": 3}
        second_match = {"fixtureId": 4}
        fixture = {"fixtureId": 3, "date": month + "-01"}
        rates = {"denominator": 90, "value": 1.23}
        player = {"playerEaId": pid, "name": "A", "statistics": {"fixtures": [fixture], "rates": rates}}
        report = summary | {"months": [month_summary | {"players": [player], "matches": [match, second_match]}],
                            "playerStatistics": {str(pid): player["statistics"]}}
        player_identity = {"key": f"1:{pid}:1", "eaPlayerId": pid, "firstSnapshotId": 1,
                           "firstCareerDate": month + "-01", "reusedEaId": False,
                           "method": "observed_name_birthdate_nationality"}
        player_summary = {"playerEaId": pid, "name": "A", "identity": player_identity}
        detail = {"month": month, "comparison": {"values": {"overall": {"delta": 1}}}}
        attributes = {"playerCount": 1, "players": [player_summary | {"months": [detail]}]}
        markdown = {"fileName": "x.md", "content": "# Seção\nFim\n"}
        selected = {
            ("performance", "full"): [
                ("summary:team", summary), ("months:" + month, month_summary),
                ("matches:3", match), ("matches:4", second_match),
                (f"players:{pid}", player),
                (f"player_months:{pid}:{month}", player | {"identity": player_identity.copy(), "month": month,
                  "statistics": {"rates": rates, "fixtureParts": [f"fixtures:player_months:{pid}:{month}:0"]}}),
                (f"fixtures:player_months:{pid}:{month}:0", {"playerEaId": pid, "fixtures": [fixture]}),
            ],
            ("performance", "matches"): [("matches:3", match), ("matches:4", second_match)],
            ("attributes", "players"): [(f"players:{pid}", player_summary)],
            ("attributes", "player_months"): [(f"player_months:{pid}:{month}", player_summary | detail)],
        }
        for report_name in ("performance", "attributes"):
            selected[report_name, "markdown"] = [
                (f"markdown:{i}", {"index": i, "fileName": markdown["fileName"], "content": content})
                for i, content in enumerate(markdown["content"].splitlines(keepends=True))
            ]
        if change_rows:
            selected = change_rows(deepcopy(selected))

        page_calls = []

        class Catalog(SportsKnowledge):
            tool_names = TOOLS

            def __init__(self, legacy, **kwargs):
                self.legacy = legacy

            def close(self):
                pass

            def _query(self, conn, tool, args, witness):
                query = {k: v for k, v in args.items() if k not in {"cursor", "limit", "expected_revision"}}
                return None, query, scope | {"layout": "H", "epoch": 1, "query_parameters": query,
                                           "data_revision": "a" * 64, "read_identity": identity.copy()}

            def _check_read_identity(self, context, tool, query):
                pass

            def _read(self, tool, conn, cut, query, offset, size, revision):
                rows = selected[query["report"], query["section"]] if "report" in query else [("context", {})]
                return [fact(key, deepcopy(value), "synthetic", {}) for key, value in rows[offset:]], {}, []

            def call(self, name, args, cancelled, *, request_id=None):
                if name == "get_data_provenance":
                    page = self._verify(args, None, None)
                else:
                    page_calls.append((name, args.copy()))
                    page = self._page(name, args | {"limit": 1}, None, None, request_id=request_id)
                if mutate:
                    mutate(name, args, page)
                return page

        def native(context, route="", *, with_identity, **filters):
            self.assertEqual(filters.get("view"), "snapshot")
            result = (markdown if filters.get("format") == "markdown" else attributes if route else report)
            return deepcopy(result), identity.copy()

        log = Mock()
        service = Mock(database=Path(__file__))
        with patch("tests.qualify_intelligence_live.SportsKnowledge", Catalog), \
                patch("tests.qualify_intelligence_live.native", native):
            compare_reports(service, scope, cut, log)
        return page_calls, log

    def test_compare_reports_completes_over_real_cursor_with_split_fixtures(self):
        calls, log = self.compare_synthetic_reports()
        full = [args for name, args in calls if args.get("section") == "full"]
        self.assertEqual(len(full), 7)
        self.assertNotIn("cursor", full[0])
        self.assertEqual(len({args["cursor"] for args in full[1:]}), 6)
        log.assert_any_call("month", month="2026-12", matches=2, players=1, exports=1, markdown=True)

    def test_compare_reports_stops_before_continuing_on_identity_revision_or_receipt_error(self):
        for case in ("identity", "revision", "receipt", "remote_receipt", "repeated_cursor", "empty_page", "envelope"):
            inspected = []

            def mutate(name, args, page):
                if name == "get_data_provenance":
                    if case == "remote_receipt":
                        page["data"]["verified"] = False
                    return
                if args.get("section") != "full":
                    return
                inspected.append(args.get("cursor"))
                if case == "identity":
                    page["context"]["read_identity"]["data"] = "different"
                elif case == "revision":
                    page["context"]["data_revision"] = "b" * 64
                elif case == "receipt":
                    page["provenance"][0]["reference_id"] = "b" * 64
                elif case == "repeated_cursor" and "cursor" in args:
                    page["data"]["next_cursor"] = args["cursor"]
                elif case == "empty_page":
                    page["status"] = "empty"
                    page["data"]["items"].clear()
                    page["provenance"].clear()
                elif case == "envelope":
                    page["quality"]["large"] = "é" * 5_000

            errors = {
                "identity": "data_mismatch", "revision": "local_revision_mismatch",
                "receipt": "invalid_receipt", "remote_receipt": "invalid_receipt",
                "repeated_cursor": "invalid_report_cursor", "empty_page": "empty_page_with_continuation",
                "envelope": "mcp_read_failed",
            }
            with self.subTest(case=case), self.assertRaisesRegex(RuntimeError, errors[case]):
                self.compare_synthetic_reports(mutate=mutate)
            self.assertEqual(len(inspected), 2 if case == "repeated_cursor" else 1)

    def test_compare_reports_rejects_signed_payload_differences(self):
        cases = {
            "denominator": ("players:259677", "monthly_projection_diff"),
            "ranking": ("summary:team", "monthly_projection_diff"),
            "no_section": ("months:2026-12", "monthly_projection_diff"),
            "index": ("markdown:0", "invalid_markdown_part"),
            "markdown_section": ("markdown:0", "markdown_diff"),
        }
        for case, (item_id, error) in cases.items():
            def change_rows(rows):
                key = ("performance", "markdown" if item_id.startswith("markdown:") else "full")
                value = dict(rows[key])[item_id]
                if case == "denominator":
                    value["statistics"]["rates"]["denominator"] = 80
                elif case == "ranking":
                    value["ranking"].reverse()
                elif case == "no_section":
                    rows[key] = [(key, value) for key, value in rows[key] if key != item_id]
                elif case == "index":
                    value["index"] = True
                elif case == "markdown_section":
                    value["content"] = ""
                return rows

            with self.subTest(case=case), self.assertRaisesRegex((RuntimeError, ValueError), error):
                self.compare_synthetic_reports(change_rows=change_rows)

    def test_compare_reports_rejects_reversed_fixture_sequence(self):
        def change_rows(rows):
            rows["performance", "matches"].reverse()
            return rows

        with self.assertRaisesRegex(RuntimeError, "season_projection_diff"):
            self.compare_synthetic_reports(change_rows=change_rows)

    def test_compare_reports_validates_mcp_monthly_player_identity(self):
        for case in ("missing", "wrong_type", "wrong_player", "wrong_key"):
            def change_rows(rows):
                monthly = dict(rows["performance", "full"])["player_months:259677:2026-12"]
                if case == "missing":
                    del monthly["identity"]
                elif case == "wrong_type":
                    monthly["identity"] = []
                elif case == "wrong_player":
                    monthly["identity"]["eaPlayerId"] = 7
                elif case == "wrong_key":
                    monthly["identity"]["key"] = "2:259677:1"
                return rows

            with self.subTest(case=case), self.assertRaisesRegex(ValueError, "invalid_monthly_player_identity"):
                self.compare_synthetic_reports(change_rows=change_rows)

    def test_compare_reports_accepts_explicitly_unresolved_mcp_player_identity(self):
        def change_rows(rows):
            dict(rows["performance", "full"])["player_months:259677:2026-12"]["identity"] = None
            return rows

        self.compare_synthetic_reports(change_rows=change_rows)

    @patch("tests.qualify_intelligence_live.HTTPConnection")
    def test_http_rejects_duplicate_keys_and_nonfinite_json(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        for body in (b'{"field":1,"field":2}', b'{"field":1e999}'):
            response.read.return_value = body
            with self.subTest(body=body), self.assertRaises(ValueError):
                api("synthetic", with_identity=True)

    def test_comparator_rejects_missing_section_reversed_ranking_and_denominator_drift(self):
        identity = dict(scope="s", policy="p", contract=1, build="b", data="d")
        _require_same_identity(identity, identity.copy())
        with self.assertRaisesRegex(RuntimeError, "data_mismatch"):
            _require_same_identity(identity, identity | {"data": "other"})
        log = Mock()
        cases = [
            ([{"section": "summary", "key": "team", "value": {"n": 1}}], []),
            ([{"section": "players", "key": "ranking", "value": ["A", "B"]}],
             [{"section": "players", "key": "ranking", "value": ["B", "A"]}]),
            ([{"section": "rates", "key": "7", "value": {"value": 1.234, "denominator": 90}}],
             [{"section": "rates", "key": "7", "value": {"value": 1.234, "denominator": 80}}]),
        ]
        for expected, actual in cases:
            with self.subTest(expected=expected[0]["section"]), self.assertRaises(RuntimeError):
                _assert_rows(log, "counterexample", expected, actual)

    def test_sports_battery_keeps_natural_questions_and_historical_turn(self):
        self.assertEqual(len(SPORTS_QUESTIONS), 12)
        self.assertEqual(len(SPORTS_CONVERSATION), 4)
        self.assertEqual(SPORTS_RETROSPECTIVE[0], "retrospective")
        for question in (*SPORTS_QUESTIONS.values(), *(turn[1] for turn in SPORTS_CONVERSATION)):
            self.assertNotIn("258523", question)
            self.assertNotIn("atlas_fundamento", question)

    def test_counterexample_requires_monthly_sample_bound_to_interpretation(self):
        expected = (7, "2026-12", 367, 4)
        fact = dict(entidade=7, periodo="2026-12", metrica="minutos", valor=367, unidade="min", amostra={"jogos": 4})
        section = dict(title="Interpretação", refs=["F4"])
        record = dict(observations={"F4": {"dados": fact}}, result={"sections": [section]})
        self.assertTrue(evidence_check("discordance", record, expected))
        for change in (dict(entidade=8), dict(periodo="2026-11"), dict(valor=0), dict(amostra={"jogos": 3})):
            record["observations"]["F4"]["dados"] = fact | change
            self.assertFalse(evidence_check("discordance", record, expected))
        record["observations"]["F4"]["dados"] = fact
        section["refs"] = []
        self.assertFalse(evidence_check("discordance", record, expected))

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
