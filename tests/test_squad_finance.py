import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.competition_squads import competition_squads
from atlas.db import Database
from atlas.finance_core import FinanceCoreService
from atlas.financial import FinancialService, PROFILE_FILE
from atlas.player_dynamics import MODEL_ID as DYNAMIC_MODEL, PlayerDynamicsService
from atlas.player_finance import PlayerFinanceService
from atlas.server_queries import QueryApiMixin
from atlas.server_utils import effective_career_date
from atlas.team_strength import live_squad_strength
from atlas.world_simulation import MODEL_ID as WORLD_MODEL


class SquadFinanceTests(unittest.TestCase):
    def setUp(self, *, include_uncontracted=True):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Database(Path(folder.name) / "atlas.sqlite3")
        player_entities = [(11, "player", "11"), (22, "player", "22"), (33, "player", "33")]
        if include_uncontracted:
            player_entities.append((44, "player", "44"))
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at) "
                "VALUES(1,'career','fingerprint','Career','now','now')"
            )
            conn.executemany(
                """INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,career_date,
                       career_date_sort,managed_team_ea_id,import_sequence,exported_at_utc,content_hash,
                       import_status,source_path,imported_at)
                   VALUES(?,1,?,'1',0,?,?,100,?,'now',?,'valid','test','now')""",
                [(1, "historical", "2026-02-01", 20260201, 1, "hash-1"),
                 (2, "latest", "2026-03-01", 20260301, 2, "hash-2")],
            )
            conn.executemany(
                """INSERT INTO entities(id,career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                   VALUES(?,1,?,?,1,2)""",
                [*player_entities, (100, "team", "100"), (200, "team", "200")],
            )
            for snapshot_id in (1, 2):
                conn.executemany(
                    """INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,league_ea_id,league_name,
                           profitability,raw_json) VALUES(?,?,?,?,?,?,?,'{}')""",
                    [(snapshot_id, 100, 100, "Home", 13, "Premier League", None),
                     (snapshot_id, 200, 200, "Away", 19, "Bundesliga", 8 if include_uncontracted else None)],
                )
                players = [(snapshot_id, 11, 11, "First", 100, 62), (snapshot_id, 22, 22, "Second", 100, 68),
                           (snapshot_id, 33, 33, "Third", 200, 75)]
                managed_slots = [(29, "RES"), (None, None)] if snapshot_id == 1 else [(0, "GK"), (28, "SUB")]
                roster = [(snapshot_id, 11, 100, 11, 100, 9, *managed_slots[0]),
                          (snapshot_id, 22, 100, 22, 100, 7, *managed_slots[1]),
                          (snapshot_id, 33, 200, 33, 200, 5, 25, "ST")]
                if include_uncontracted:
                    players.append((snapshot_id, 44, 44, "Uncontracted", 200, 75))
                    roster.append((snapshot_id, 44, 200, 44, 200, 6, None, None))
                conn.executemany(
                    """INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
                           overall,potential,primary_position,contract_valid_until,raw_json)
                       VALUES(?,?,?,?,?,?,80,'CM','2027-06-30','{"birthdate_raw":"20010305"}')""",
                    players,
                )
                conn.executemany(
                    """INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,
                           team_ea_id,jersey_number,teamsheet_slot_raw,teamsheet_slot_label,raw_json)
                       VALUES(?,?,?,?,?,?,?,?,'{}')""",
                    roster,
                )
                contracts = [(snapshot_id, 11, 100, 1500)]
                if snapshot_id == 2 or not include_uncontracted:
                    contracts.append((snapshot_id, 33, 200, 2400))
                conn.executemany(
                    "INSERT INTO contract_states(snapshot_id,player_ea_id,team_ea_id,wage,raw_json) VALUES(?,?,?,?,'{}')",
                    contracts,
                )
                conn.execute(
                    "INSERT INTO atlas_world_simulation_runs(snapshot_id,model_version,created_at,updated_at) "
                    "VALUES(?,?,'now','now')", (snapshot_id, WORLD_MODEL),
                )
                conn.execute(
                    """INSERT INTO player_dynamic_states(career_id,snapshot_id,player_ea_id,base_overall,
                           potential,dynamic_overall,dynamic_delta,form_score,morale_score,fitness_score,
                           performance_source,confidence,model_version,created_at,updated_at)
                       SELECT 1,snapshot_id,ea_player_id,overall,potential,overall+1,1,60,70,80,'observed',
                              0.9,?,'now','now' FROM player_states WHERE snapshot_id=?""",
                    (DYNAMIC_MODEL, snapshot_id),
                )
            conn.execute(
                """INSERT INTO transfer_pulses(public_id,career_id,career_date,career_date_sort,
                       content_hash,source_path,imported_at)
                   VALUES('pulse-1',1,'2026-03-10',20260310,'pulse-hash','test','now')"""
            )

        profile = Path(__file__).resolve().parents[1] / "reference" / "financial" / PROFILE_FILE
        self.financial = FinancialService(self.database, profile)
        self.dynamics = PlayerDynamicsService(self.database)
        self.finance = PlayerFinanceService(self.database, self.financial,
                                            FinanceCoreService(self.database), self.dynamics)

    def test_comparison_finance_uses_exact_cutoff_and_does_not_generate_states(self):
        with self.database.connect() as conn:
            snapshot = conn.execute("SELECT * FROM snapshots WHERE id=2").fetchone()
            with patch.object(self.dynamics, "ensure_snapshot", side_effect=AssertionError("must remain read-only")), \
                 patch("atlas.player_finance.effective_career_date", side_effect=AssertionError("must retain cutoff")), \
                 patch.object(self.finance, "_analyze_player", wraps=self.finance._analyze_player) as calculate:
                result = self.finance.comparison_many(conn, snapshot, [11,22])
            self.assertEqual(calculate.call_args_list[0].args[6], "2026-03-01")
            self.assertEqual(result[11]["careerDate"], "2026-03-01")
            self.assertEqual(result[11]["weeklyWage"],1500)
            self.assertEqual(result[11]["wageSource"],"snapshot_contract")
            self.assertGreater(result[11]["marketValue"],0)
            self.assertEqual(result[22]["wageSource"],"atlas_player_finance_v4")
            self.assertEqual(self.finance.comparison_many(conn,snapshot,[999]),{})

    def test_read_only_comparison_batch_matches_individual_values(self):
        with self.database.connect() as conn:
            snapshot = conn.execute("SELECT * FROM snapshots WHERE id=2").fetchone()
            expected = {pid: self.finance.comparison_many(conn, snapshot, [pid])[pid] for pid in (11, 22)}
            with patch.object(self.dynamics, "ensure_snapshot", side_effect=AssertionError("must not generate states")):
                actual = self.finance.comparison_many(conn, snapshot, [11, 22, 11, 999])
            self.assertEqual(actual, expected)

    def test_batch_reuses_snapshot_and_club_inputs_without_merging_player_evidence(self):
        with patch.object(self.dynamics, "ensure_snapshot", wraps=self.dynamics.ensure_snapshot) as ensure, \
             patch("atlas.player_finance.effective_career_date", wraps=effective_career_date) as clock, \
             patch("atlas.player_finance.live_squad_strength", wraps=live_squad_strength) as strength:
            latest = self.finance.analyze_many(2, [11, 22, 33, 11])
            self.assertEqual(self.finance.analyze_many(999, []), {})

        ensure.assert_called_once_with(2)
        self.assertEqual(clock.call_count, 1)
        self.assertEqual([call.args[2] for call in strength.call_args_list], [100, 200])
        self.assertEqual(list(latest), [11, 22, 33])
        self.assertEqual([latest[pid]["context"]["squadAverageOverall"] for pid in latest], [65, 65, 75])
        self.assertEqual([latest[pid]["wage"]["current"] for pid in latest], [1500, None, 2400])
        self.assertEqual([latest[pid]["dynamic"]["dynamicOverall"] for pid in latest], [63, 69, 76])
        self.assertTrue(all(value["player"]["age"] == 25 for value in latest.values()))
        self.assertIsNot(latest[11]["context"]["leagueMarket"], latest[22]["context"]["leagueMarket"])
        self.assertEqual(self.finance.analyze(2, 11), latest[11])
        self.assertEqual(self.finance.analyze(1, 11)["player"]["age"], 24)
        with self.assertRaisesRegex(ValueError, "Dynamic performance value"):
            self.finance.analyze_many(2, [11, 999])

    def query(self):
        query = QueryApiMixin()
        query.state = SimpleNamespace(database=self.database, financial=self.financial,
                                      player_finance=self.finance, player_dynamics=self.dynamics,
                                      club_names=SimpleNamespace(mapping=lambda *_: {}),
                                      media=SimpleNamespace(team_identity=lambda *args, **kwargs: {},
                                                            player_media=lambda *_: {}))
        return query

    def test_squad_returns_finances_in_roster_order(self):
        query = self.query()
        with patch.object(self.dynamics, "ensure_snapshot", wraps=self.dynamics.ensure_snapshot) as ensure:
            payload = query._squad(2)
        ensure.assert_called_once_with(2)
        self.assertEqual([player["ea_player_id"] for player in payload["players"]], [22, 11])
        self.assertEqual([player["weekly_wage"] for player in payload["players"]], [None, 1500])
        self.assertEqual([player["dynamic_overall"] for player in payload["players"]], [69, 63])

    def test_squad_preview_uses_imported_data_even_if_simulation_is_pending(self):
        with self.database.transaction() as conn:
            conn.execute("DELETE FROM atlas_world_simulation_runs WHERE snapshot_id=2")
            conn.execute("DELETE FROM player_dynamic_states WHERE snapshot_id=2")
        with patch.object(self.finance, "analyze_many") as finance:
            payload = self.query()._squad(2, include_finance=False)
        finance.assert_not_called()
        self.assertEqual([player["ea_player_id"] for player in payload["players"]], [22, 11])
        self.assertEqual([player["overall"] for player in payload["players"]], [68, 62])
        for player in payload["players"]:
            self.assertNotIn("market_value", player)
            self.assertNotIn("dynamic_overall", player)

    def test_squad_exposes_saved_slots_for_the_selected_snapshot_and_club(self):
        query = self.query()
        for include_finance in (True, False):
            with self.subTest(include_finance=include_finance):
                latest = query._squad(2, include_finance=include_finance)
                self.assertEqual(
                    {p["ea_player_id"]: p["teamsheet_slot_raw"] for p in latest["players"]}, {11: 0, 22: 28},
                )
        historical = query._squad(1, include_finance=False)
        self.assertEqual(
            {p["ea_player_id"]: p["teamsheet_slot_raw"] for p in historical["players"]}, {11: 29, 22: None},
        )

    def test_club_batches_squad_finances_and_preserves_the_own_and_rival_rosters(self):
        query = self.query()
        with patch.object(self.dynamics, "ensure_snapshot", wraps=self.dynamics.ensure_snapshot) as ensure:
            managed = query._club(2, 100)
            rival = query._club(2, 200)
        self.assertEqual(ensure.call_count, 2)
        self.assertEqual([player["ea_player_id"] for player in managed["squad"]], [22, 11])
        self.assertEqual([player["weekly_wage"] for player in managed["squad"]], [None, 1500])
        self.assertEqual(managed["summary"]["wage_total"], 1500)
        self.assertEqual([player["ea_player_id"] for player in rival["squad"]], [33, 44])
        self.assertEqual(rival["squad"][0]["player_finance"]["wage"]["currentObserved"], 2400)

    def test_rival_payroll_sums_contracts_and_the_same_estimates_as_player_profiles(self):
        rival = self.query()._club(2, 200)
        players = {player["ea_player_id"]: player for player in rival["squad"]}
        profile = self.finance.analyze(2, 44)
        estimate = profile["wage"]["display"]
        self.assertIsNotNone(profile["legacy"]["weeklyWage"])
        self.assertNotEqual(profile["legacy"]["weeklyWage"], estimate)
        self.assertEqual(players[44]["weekly_wage"], estimate)
        self.assertEqual(players[44]["financial"]["weekly_wage"]["source"], profile["wage"]["operativeSource"])
        self.assertEqual(players[33]["weekly_wage"], 2400)
        self.assertEqual(players[33]["financial"]["weekly_wage"]["source"], "snapshot_contract")
        self.assertEqual(rival["summary"]["wage_total"], estimate + 2400)

    def test_pending_performance_uses_the_same_snapshot_estimate_in_club_and_player_profiles(self):
        query = self.query()
        query.state.manual = Mock(player_history=lambda *_: [], player_editor=lambda *_: {}, youth_plans=lambda *_: [])
        pending = {"state": "recovery_pending", "world": "recovery_pending"}
        with patch.object(self.finance, "analyze_many", return_value={}), \
             patch.object(self.finance, "stored_player", return_value=(pending, None)), \
             patch.object(self.dynamics, "ensure_snapshot", side_effect=AssertionError("must not generate states")):
            latest = query._club(2, 200)
            profile = query._player(2, 44, stored_only=True)
            historical = query._club(1, 200)
        estimated_wage = latest["squad"][1]["financial"]["weekly_wage"]
        self.assertEqual(estimated_wage["source"], "atlas_snapshot_wage_estimate")
        self.assertGreater(estimated_wage["value"], 0)
        self.assertEqual(profile["financial"]["weekly_wage"], estimated_wage)
        self.assertEqual(profile["player"]["weekly_wage"], estimated_wage["value"])
        self.assertIsNone(profile["playerFinance"])
        self.assertEqual(latest["squad"][0]["weekly_wage"], 2400)
        self.assertEqual(latest["summary"]["wage_total"], 2400 + estimated_wage["value"])
        self.assertTrue(all(p["financial"]["weekly_wage"]["source"] == "atlas_snapshot_wage_estimate"
                            for p in historical["squad"]))

    def test_rival_payroll_is_unavailable_when_neither_source_has_a_wage(self):
        with patch.object(self.finance, "analyze_many", return_value={}), \
             patch.object(self.finance, "estimate_weekly_wages_from_snapshot", return_value={}):
            club = self.query()._club(1, 200)
        self.assertTrue(all(not p["financial"]["weekly_wage"]["available"] for p in club["squad"]))
        self.assertIsNone(club["summary"]["wage_total"])

    def test_competition_squad_averages_use_available_players_and_full_financial_totals(self):
        query = self.query()
        expected = query._club(2, 200)
        with self.database.read_only(), self.database.connect() as conn, \
             patch.object(self.dynamics, "ensure_snapshot", side_effect=AssertionError("must not generate states")):
            selected = conn.execute("SELECT * FROM snapshots WHERE id=2").fetchone()
            result = competition_squads(conn, selected, {100: "Home", 200: "Away", 300: "No roster"},
                                        query.state, registered_league=True)
        home, away, unknown = (next(row for row in result["clubs"] if row["teamId"] == team_id)
                               for team_id in (100, 200, 300))
        self.assertEqual([row["teamId"] for row in result["clubs"]], [200, 100, 300])
        self.assertEqual(away["weeklyPayroll"], expected["summary"]["wage_total"])
        self.assertEqual(away["marketValue"], sum(row["market_value"] for row in expected["squad"]))
        self.assertEqual(away["estimatedWageCount"], 1)
        self.assertEqual(home["weeklyPayroll"], 1500)
        self.assertEqual((home["payrollCount"], home["playerCount"]), (1, 2))
        self.assertIsNone(unknown["weeklyPayroll"])
        self.assertIsNone(unknown["averageAge"])
        self.assertEqual(result["averages"]["weeklyPayroll"], {"value": away["weeklyPayroll"], "clubCount": 1})
        self.assertEqual(result["averages"]["averageOverall"], {"value": 70, "clubCount": 2})
        self.assertEqual(result["averages"]["averageAge"], {"value": 24, "clubCount": 2})

    def test_world_competition_uses_the_captured_league_registry_for_its_squad_overview(self):
        query = self.query()
        table = {"snapshotId": 2, "leagueEaId": 19, "items": [], "notice": "Table pending"}
        with self.database.read_only(), patch.object(self.dynamics.world, "league_table", return_value=table), \
             patch.object(self.dynamics, "ensure_snapshot", side_effect=AssertionError("must not generate states")):
            result = query._world_competition(2, 19)
        self.assertEqual(result["notice"], "Table pending")
        self.assertTrue(result["squadOverview"]["registeredLeague"])
        self.assertEqual([club["teamId"] for club in result["squadOverview"]["clubs"]], [200])

    def test_competition_squads_exclude_national_teams_and_free_agent_pools(self):
        with self.database.transaction() as conn:
            for team_id, league in [(500, 78), (600, 2136), (700, 382)]:
                entity = conn.execute(
                    """INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                       VALUES(1,'team',?,2,2)""", (str(team_id),),
                ).lastrowid
                conn.execute(
                    """INSERT INTO team_states(snapshot_id,entity_id,ea_team_id,team_name,league_ea_id,raw_json)
                       VALUES(2,?,?,?,?,'{}')""", (entity, team_id, str(team_id), league),
                )
        with self.database.read_only(), self.database.connect() as conn:
            selected = conn.execute("SELECT * FROM snapshots WHERE id=2").fetchone()
            result = competition_squads(conn, selected, {100: "Home", 500: "National", 600: "Women", 700: "Free"},
                                        self.query().state, registered_league=False)
        self.assertEqual([club["teamId"] for club in result["clubs"]], [100])
