import json
import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from atlas.commission import get_commission_report
from atlas.commission_prompt_policy import FORMATION_SLOTS
from atlas.pre_match_selection import _match_approach, match_recommendation, suggest_lineup, validate_lineup


def lineup_evidence():
    positions = ("GK", "LB", "CB", "CB", "RB", "CM", "CM", "CM", "LW", "ST", "RW", "ST")
    return [{
        "player_ea_id": idx, "name": f"Player {idx}", "position": position, "overall": 70,
        "saved_group": "starter" if idx <= 11 else "bench",
        "recorded_minutes_last_team_games": 410 if idx <= 11 else 175,
        "recent_average_rating": 6.5 if idx <= 11 else 8.0,
        "recent_rated_appearances": 4, "recent_rated_minutes": 250,
        "observed_positions": [],
    } for idx, position in enumerate(positions, 1)]


def match_evidence(**changes):
    return {"phase": None, "league_calendar_order": 30, "competition": "League One",
            "opponent_league": "League One", "own_rank": 8, "opponent_rank": 10,
            "identified_knockout_cup": False, "days_since_previous_game": 4,
            "days_until_following_game": 5, **changes}


class PreMatchSelectionTests(unittest.TestCase):
    def test_ger_and_team_form_change_the_recommendation(self):
        opponent_form = {'own_points': 3, 'opponent_points': 10}
        own_form = {'own_points': 10, 'opponent_points': 3}
        close = match_evidence(own_squad_overall=69, opponent_squad_overall=71)
        self.assertEqual(_match_approach({**close, 'team_form': opponent_form}), ('continuity', 'opponent_team_form'))
        self.assertEqual(_match_approach({**close, 'team_form': own_form}), ('balanced', 'own_team_form'))
        burnley = {**close, 'opponent_squad_overall': 73.1, 'own_squad_overall': 68.6, 'own_rank': 1,
                   'opponent_rank': 2, 'days_since_previous_game': 3, 'days_until_following_game': 6}
        decision = match_recommendation({**burnley, 'team_form': own_form})
        self.assertEqual((decision['approach'], decision['opponent_overall_gap']), ('continuity', 4.5))
        congested = {**burnley, 'own_rank': 8}
        self.assertEqual(_match_approach({**congested, 'team_form': own_form}), ('balanced', 'opponent_overall'))
        self.assertEqual(_match_approach({**congested, 'team_form': opponent_form}), ('continuity', 'opponent_overall'))

    def test_final_rotation_caps_and_explains_changes_from_the_reference_xi(self):
        squad = lineup_evidence()[:11]
        for starter in squad:
            starter.update(recent_average_rating=7)
        squad.extend({**starter, 'player_ea_id': 100 + starter['player_ea_id'], 'saved_group': 'bench',
                      'recorded_minutes_last_team_games': 140, 'recent_average_rating': 6}
                     for starter in squad[1:6])
        context = match_evidence(own_rank=1, opponent_rank=2)
        baseline = suggest_lineup(squad, context)
        for before in (False, True):
            final = {'days': 3, 'side': 'before' if before else 'after', 'is_completed': int(before)}
            result = suggest_lineup(squad, {**context, 'nearby_final': final})
            self.assertEqual(result['factor'], 'final_priority')
            self.assertEqual(result['shape'], baseline['shape'])
            changes = result['rotation_changes']
            self.assertEqual(len(changes), 3)
            baseline_ids = {p['player_ea_id'] for p in baseline['players']}
            result_ids = {p['player_ea_id'] for p in result['players']}
            self.assertEqual(baseline_ids - result_ids, {change['out_id'] for change in changes})
            self.assertEqual(result_ids - baseline_ids, {change['in_id'] for change in changes})
            self.assertTrue(all(c['out_minutes'] == 410 and c['in_minutes'] == 140 for c in changes))
            self.assertEqual(result, suggest_lineup(list(reversed(squad)), {**context, 'nearby_final': final}))

        for player in squad[11:]:
            player['recorded_minutes_last_team_games'] = None
        result = suggest_lineup(squad, {**context, 'nearby_final': final})
        self.assertEqual(result['rotation_changes'], [])
        self.assertEqual([p['player_ea_id'] for p in result['players']], [p['player_ea_id'] for p in baseline['players']])

        squad[1]['recorded_final_load'] = {'minutes': 95, 'source': 'match_stats'}
        squad[11]['recorded_final_load'] = {'minutes': 20, 'source': 'match_history'}
        result = suggest_lineup(squad, {**context, 'nearby_final': final})
        change, = result['rotation_changes']
        self.assertEqual((change['out_id'], change['in_id'], change['load_window']), (2, 102, 'final'))
        self.assertEqual((change['out_minutes'], change['in_minutes']), (95, 20))
        self.assertEqual((change['out_source'], change['in_source']), ('match_stats', 'match_history'))

    def test_earns_a_start_against_a_peer_with_more_minutes(self):
        squad = lineup_evidence()
        context = match_evidence(days_until_following_game=3)
        result = suggest_lineup(squad, context)
        self.assertEqual(result, suggest_lineup(list(reversed(squad)), context))
        self.assertEqual((result["approach"], result["factor"]), ("rotation", "short_interval"))
        self.assertEqual(len({p["player_ea_id"] for p in result["players"]}), 11)
        self.assertEqual(tuple(p["slot"] for p in result["players"]), FORMATION_SLOTS[result["shape"]])
        reserve = next(p for p in result["players"] if p["player_ea_id"] == 12)
        self.assertEqual((reserve["reason"], reserve["load_reference"]["player_ea_id"]), ("recent_load", 10))

    def test_verified_phase_or_table_preserves_continuity_even_with_a_tight_calendar(self):
        self.assertEqual(_match_approach(match_evidence(phase="Semifinal", days_until_following_game=3)),
                         ("continuity", "knockout_phase"))
        self.assertEqual(_match_approach(match_evidence(own_rank=1, opponent_rank=6)), ("continuity", "top_six_match"))
        self.assertEqual(_match_approach(match_evidence(own_rank=1, opponent_rank=None)), ("balanced", "standard"))
        self.assertEqual(_match_approach(match_evidence(identified_knockout_cup=True)),
                         ("continuity", "domestic_knockout_cup"))

    def test_rejects_unknown_duplicate_or_incompatible_player_and_downgrades_short_sample(self):
        squad = lineup_evidence()
        squad[-1].update(recent_rated_appearances=2, recent_rated_minutes=70,
                         recorded_minutes_last_team_games=None)
        picks = [{"player_ea_id": index, "reason": "recent_load"} for index in range(1, 12)]
        picks[9]["player_ea_id"] = 12
        formation = {"shape": "4-3-3", "approach": "rotation", "players": picks}
        self.assertEqual(validate_lineup(formation, squad, ["4-3-3"])["players"][9]["reason"], "position")
        for invalid in (99, 2, 10):
            picks[0]["player_ea_id"] = invalid
            self.assertIsNone(validate_lineup(formation, squad, ["4-3-3"]))

    def test_ai_review_validates_ids_and_reuses_successful_response(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        self.addCleanup(conn.close)
        conn.executescript("""
            CREATE TABLE snapshots (id INTEGER PRIMARY KEY, career_id INTEGER,
                season_index INTEGER, import_sequence INTEGER);
            INSERT INTO snapshots VALUES (7,1,0,1);
        """)
        squad = lineup_evidence()
        baseline = suggest_lineup(squad, match_evidence())
        facts = [{"id": "squad", "value": squad}, {"id": "selection_context", "value": match_evidence()}]
        context = {"facts": facts, "mode": "next_match", "allowed_formations": ["4-3-3"]}
        picks = [{"player_ea_id": p["player_ea_id"], "reason": p["reason"]} for p in baseline["players"]]
        formation = {"shape": baseline["shape"], "approach": baseline["approach"], "players": picks}
        model_response = MagicMock()
        request_read = model_response.__enter__.return_value.read
        with patch("atlas.commission._briefing_facts", return_value=(context, ["squad", "selection_context"], "fixture:10")), \
             patch("atlas.commission.resolve_report_model", return_value=("ollama", "test-model", "")), \
             patch("atlas.commission.ollama_models", return_value={"available": True, "models": ["test-model"]}), \
             patch("atlas.commission.urllib.request.urlopen", return_value=model_response) as provider:
            invalid = {"formation": {**formation, "players": [{**picks[0], "player_ea_id": 1234}, *picks[1:]]}}
            request_read.return_value = json.dumps({"message": {"content": json.dumps(invalid)}}).encode()
            self.assertFalse(get_commission_report(conn, 1, 7, "next_match", fixture_id=10)["available"])
            request_read.return_value = json.dumps({"message": {"content": json.dumps({"formation": formation})}}).encode()
            generated = get_commission_report(conn, 1, 7, "next_match", fixture_id=10)
            self.assertTrue(generated["available"], generated.get("message"))
            self.assertEqual(len(generated["report"]["formation"]["players"]), 11)
            cached = get_commission_report(conn, 1, 7, "next_match", fixture_id=10)
            self.assertTrue(cached["cached"])
            self.assertEqual(provider.call_count, 2)

    def test_no_minutes_has_no_rotation_advantage_over_full_observed_load(self):
        squad = lineup_evidence()
        squad[-1].update(recent_rated_appearances=0, recent_rated_minutes=0, recent_average_rating=None,
                         recorded_minutes_last_team_games=None)
        unknown = suggest_lineup(squad, match_evidence(days_until_following_game=3))
        squad[-1]['recorded_minutes_last_team_games'] = 410
        observed = suggest_lineup(squad, match_evidence(days_until_following_game=3))
        self.assertEqual([p['player_ea_id'] for p in unknown['players']],
                         [p['player_ea_id'] for p in observed['players']])

    def test_insufficient_or_incompatible_squad_has_no_suggestion(self):
        self.assertIsNone(suggest_lineup(lineup_evidence()[:10], match_evidence()))
        squad = lineup_evidence()
        squad[0]['position'] = 'ST'
        self.assertIsNone(suggest_lineup(squad, match_evidence()))

    def test_form_threshold_and_top_six_boundary_remain_explicit(self):
        squad = lineup_evidence()
        picks = [{'player_ea_id': n, 'reason': 'recent_form'} for n in range(1, 12)]
        picks[9]['player_ea_id'] = 12
        formation = {'shape': '4-3-3', 'approach': 'balanced', 'players': picks}
        squad[-1].update(recent_rated_appearances=3, recent_rated_minutes=179)
        self.assertEqual(validate_lineup(formation, squad, ['4-3-3'])['players'][9]['reason'], 'position')
        squad[-1]['recent_rated_minutes'] = 180
        self.assertEqual(validate_lineup(formation, squad, ['4-3-3'])['players'][9]['reason'], 'recent_form')
        self.assertEqual(_match_approach(match_evidence(own_rank=6, opponent_rank=6)),
                         ('continuity', 'top_six_match'))
        self.assertEqual(_match_approach(match_evidence(own_rank=6, opponent_rank=7)), ('balanced', 'standard'))
        self.assertEqual(_match_approach(match_evidence(own_rank=1, opponent_rank=1, league_calendar_order=None)),
                         ('balanced', 'standard'))
