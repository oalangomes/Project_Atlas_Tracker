"""Evidence and validation for the Commission's suggested pre-match XI."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import Any

from .commission_prompt_policy import FORMATION_SLOTS, SLOTS, compatible_formations
from .match_competitive_context import pre_match_competitive_context
from .positions import trusted_actual_position
from .server_utils import parse_raw

APPROACHES = ("continuity", "balanced", "rotation")
REASONS = ("position", "recent_form", "recent_load")


def fixture_calendar_source(conn: Any) -> str:
    """Use live result overlays when the workspace schema supplies them."""
    overlay = conn.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='current_fixture_observations'").fetchone()
    return "current_fixture_observations" if overlay else "fixture_observations"


def selection_evidence(conn: Any, snapshot: Any, fixture: Any,
                       competitive: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    snapshot_id = snapshot["id"]
    team_id = snapshot["managed_team_ea_id"]
    calendar_source = fixture_calendar_source(conn)
    calendar = conn.execute(
        f"""SELECT f.id fixture_id,f.fixture_key,f.home_team_ea_id,f.away_team_ea_id,fo.home_team_name,fo.away_team_name,
                  fo.date,fo.is_completed,fo.competition_name
             FROM {calendar_source} fo JOIN fixtures f ON f.id=fo.fixture_id
            WHERE fo.snapshot_id=? AND f.career_id=? AND fo.managed_team_involved=1
              AND fo.date<>'' AND fo.date<?
            ORDER BY fo.date DESC,fo.time DESC,f.id DESC""",
        (snapshot_id, snapshot["career_id"], fixture["date"]),
    ).fetchall()
    completed = [item for item in calendar if item["is_completed"] == 1 and item["date"] <= snapshot["career_date"]]
    recent_keys = {item["fixture_key"] for item in completed[:5]}
    eligible = {item["fixture_key"] for item in completed}
    appearances: dict[int, dict[str, Any]] = defaultdict(dict)
    for item in conn.execute(
        """SELECT p.* FROM player_match_performances p
            WHERE p.snapshot_id=? AND p.minutes_played>0
              AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
            ORDER BY p.date DESC,p.fixture_key DESC,p.artificial_key""", (snapshot_id, team_id),
    ):
        if item["fixture_key"] in eligible:
            appearances[item["player_ea_id"]].setdefault(item["fixture_key"], item)

    squad = []
    for player in conn.execute(
        """SELECT r.player_ea_id,p.display_name,COALESCE(p.primary_position,r.primary_position) position,
                  p.overall,r.teamsheet_slot_raw
             FROM roster_states r LEFT JOIN player_states p
               ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id
            WHERE r.snapshot_id=? AND r.team_ea_id=? ORDER BY r.player_ea_id""", (snapshot_id, team_id),
    ):
        history = appearances[player["player_ea_id"]]
        recent = list(history.values())[:5]
        rated = [item for item in recent if item["rating"] is not None and 0 < item["rating"] <= 10]
        rated_minutes = sum(item["minutes_played"] for item in rated)
        workload = [item["minutes_played"] for key, item in history.items() if key in recent_keys]
        slot = player["teamsheet_slot_raw"]
        squad.append({
            "player_ea_id": player["player_ea_id"], "name": player["display_name"],
            "position": player["position"], "overall": player["overall"],
            "saved_group": {28: "bench", 29: "reserve"}.get(slot,
                "starter" if slot is not None and 0 <= slot <= 27 else None),
            "recorded_minutes_last_team_games": sum(workload) if workload else None,
            "recorded_appearances_last_team_games": len(workload),
            "recent_average_rating": round(sum(item["rating"] * item["minutes_played"] for item in rated) / rated_minutes, 2) if rated_minutes else None,
            "recent_rated_appearances": len(rated), "recent_rated_minutes": rated_minutes,
            "observed_positions": sorted({pos for item in recent if (pos := trusted_actual_position(
                item["actual_position"], item["actual_position_source"]))}),
        })

    raw_json = fixture["raw_json"] if "raw_json" in fixture.keys() else None
    raw = parse_raw(raw_json)
    if competitive is None:
        opponent_id = fixture["away_team_ea_id"] if fixture["home_team_ea_id"] == team_id else fixture["home_team_ea_id"]
        competitive = pre_match_competitive_context(conn, snapshot["career_id"], snapshot, fixture["date"],
                                                    team_id, opponent_id, raw_json,
                                                    allow_earlier_table=True) if opponent_id and fixture["date"] else {}
    official_round = next((str(raw[key]).strip() for key in ("round_name", "matchday", "round_number", "round")
                           if raw.get(key) and not isinstance(raw[key], bool)
                           and (str(raw[key]).strip().isdigit() or key == "round_name")), None)
    own = competitive.get("managed_team") or {}
    league = own.get("league_name")
    opponent = competitive.get("opponent") or {}
    own_table, opponent_table = own.get("league_table") or {}, opponent.get("league_table") or {}
    competition = fixture["competition_name"]
    identified_knockout_cup = bool(re.search(r"\b(?:fa cup|carabao cup)\b", competition or "", re.IGNORECASE))
    league_order = (1 + sum(item["competition_name"] == competition for item in calendar)
                    if league and competition == league else None)
    clubs = {fixture["home_team_ea_id"], fixture["away_team_ea_id"]}
    match = {
        "competition": competition, "official_round": official_round,
        "identified_knockout_cup": identified_knockout_cup,
        "phase": competitive.get("competition_phase"),
        "league_calendar_order": league_order,
        "opponent_name": opponent.get("team_name"),
        "own_league": league,
        "opponent_league": opponent.get("league_name"),
        "opponent_rank": competitive.get("opponent_table_position"),
        "own_rank": own_table.get("position"),
        "own_table": own_table or None,
        "opponent_table": opponent_table or None,
        "rank_as_of": opponent_table.get("as_of_career_date"),
        "own_squad_overall": own.get("squad_average_overall"),
        "opponent_squad_overall": opponent.get("squad_average_overall"),
        "squad_as_of": competitive.get("as_of_career_date"),
        "registered_rivalry": None,
        "previous_meetings": sum({item["home_team_ea_id"], item["away_team_ea_id"]} == clubs for item in completed),
        "recent_team_game_count": len(recent_keys),
    }
    following = conn.execute(
        f"""SELECT fo.fixture_id,fo.date,fo.home_team_name,fo.away_team_name,fo.competition_name,fo.is_completed
             FROM {calendar_source} fo
            WHERE fo.snapshot_id=? AND fo.managed_team_involved=1 AND fo.is_completed=0 AND fo.date>?
            ORDER BY fo.date,fo.time,fo.fixture_id LIMIT 1""",
        (snapshot_id, fixture["date"]),
    ).fetchone()
    # A later preview can have scheduled games between the cut and its fixture.
    # They constrain the calendar, but never supply projected minutes or ratings.
    previous = next((item for item in calendar if item["is_completed"] == 0
                     or (item["is_completed"] == 1 and item["date"] <= snapshot["career_date"])), None)
    for key, row in (("previous_fixture", previous), ("following_fixture", following)):
        match[key] = ({field: row[field] for field in ("fixture_id", "date", "home_team_name", "away_team_name", "competition_name", "is_completed")}
                      if row else None)
    match["days_since_previous_game"] = _fixture_gap(previous["date"], fixture["date"]) if previous else None
    match["days_until_following_game"] = _fixture_gap(fixture["date"], following["date"]) if following else None
    return squad, match


def _fixture_gap(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    try:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days
    except ValueError:
        return None


def _match_approach(match: dict[str, Any]) -> tuple[str, str]:
    phase = str(match["phase"] or "")
    if re.search(r"\b(?:quarter.?final|semi.?final|final|round of \d+|oitavas|quartas|octavos|cuartos)\b",
                 phase, re.IGNORECASE) and not re.search(r"\b(?:group|grupo|league|liga)\b", phase, re.IGNORECASE):
        return "continuity", "knockout_phase"
    own, opponent = match["own_rank"], match["opponent_rank"]
    if (match["league_calendar_order"] and match["competition"] == match["opponent_league"]
            and own is not None and opponent is not None and own <= 6 and opponent <= 6):
        return "continuity", "top_six_match"
    if match["identified_knockout_cup"]:
        return "continuity", "domestic_knockout_cup"
    gaps = (match["days_since_previous_game"], match["days_until_following_game"])
    if any(gap is not None and gap <= 3 for gap in gaps):
        return "rotation", "short_interval"
    return "balanced", "standard"


def _usable_form(player: dict[str, Any]) -> bool:
    return (player["recent_rated_appearances"] >= 3 and player["recent_rated_minutes"] >= 180
            and player["recent_average_rating"] is not None)


def _best_assignment(squad: list[dict[str, Any]], shape: str, approach: str) -> tuple[float, tuple[int, ...]] | None:
    """Maximize the XI's score over distinct player IDs and legal position slots."""
    slots = FORMATION_SLOTS[shape]
    states = {0: (0.0, (0,) * len(slots))}
    starter_bonus = {"continuity": 5, "balanced": 2, "rotation": 1}[approach]
    ratings = [player["overall"] for player in squad if player["overall"] is not None]
    roster_mean = sum(ratings) / len(ratings) if ratings else 0
    observed_loads = [player["recorded_minutes_last_team_games"] for player in squad
                      if player["recorded_minutes_last_team_games"] is not None]
    unverified_load_penalty = min(max(observed_loads, default=0) / 90, 5)
    for player in sorted(squad, key=lambda candidate: candidate["player_ea_id"]):
        position = str(player["position"] or "").strip().upper()
        eligible = [i for i, slot in enumerate(slots) if position in SLOTS[slot]]
        if not eligible:
            continue
        score = player["overall"] - roster_mean if player["overall"] is not None else 0.0
        if _usable_form(player):
            score += 5 * (player["recent_average_rating"] - 6)
        if player["saved_group"] == "starter":
            score += starter_bonus
        load = player["recorded_minutes_last_team_games"]
        if approach == "rotation":
            score -= min(load / 90, 5) if load is not None else unverified_load_penalty
        for mask, (value, ids) in tuple(states.items()):
            for i in eligible:
                bit = 1 << i
                if mask & bit:
                    continue
                total = value + score + (2 if position == slots[i] else 0)
                if slots[i] in player["observed_positions"]:
                    total += 1
                next_mask = mask | bit
                if next_mask not in states or total > states[next_mask][0]:
                    states[next_mask] = (total, ids[:i] + (player["player_ea_id"],) + ids[i + 1:])
    return states.get((1 << len(slots)) - 1)


def suggest_lineup(squad: list[dict[str, Any]], match: dict[str, Any]) -> dict[str, Any] | None:
    approach, factor = _match_approach(match)
    allowed = compatible_formations(squad)
    best = None
    for shape in allowed:
        assignment = _best_assignment(squad, shape, approach)
        if assignment and (best is None or assignment[0] > best[0]):
            best = (*assignment, shape)
    if best is None:
        return None
    _, ids, shape = best
    reason = "recent_load" if approach == "rotation" else "recent_form"
    picks = {"shape": shape, "approach": approach, "players": [{"player_ea_id": pid, "reason": reason} for pid in ids]}
    result = validate_lineup(picks, squad, allowed)
    return {**result, "factor": factor} if result else None


def validate_lineup(formation: Any, squad: list[dict[str, Any]], allowed: list[str]) -> dict[str, Any] | None:
    if not isinstance(formation, dict) or formation.get("shape") not in allowed:
        return None
    shape = formation["shape"]
    approach = formation.get("approach")
    picks = formation.get("players")
    slots = FORMATION_SLOTS[shape]
    if approach not in APPROACHES or not isinstance(picks, list) or len(picks) != len(slots):
        return None
    by_id = {player["player_ea_id"]: player for player in squad}
    starters = [player for player in squad if player["saved_group"] == "starter"]
    used = set()
    players = []
    for slot, pick in zip(slots, picks):
        if not isinstance(pick, dict) or type(pick.get("player_ea_id")) is not int:
            return None
        number = pick["player_ea_id"]
        player = by_id.get(number)
        if number in used or not player or (player["position"] or "").strip().upper() not in SLOTS[slot]:
            return None
        used.add(number)
        reason = pick.get("reason")
        load = player["recorded_minutes_last_team_games"]
        peers = [p for p in starters if p["player_ea_id"] != number
                 and (p["position"] or "").strip().upper() in SLOTS[slot]
                 and p["recorded_minutes_last_team_games"] is not None]
        reference = max(peers, key=lambda p: p["recorded_minutes_last_team_games"], default=None)
        form_peers = [p for p in starters if str(p["position"] or "").strip().upper() == player["position"].strip().upper()
                      and p["player_ea_id"] != number and _usable_form(p)]
        form_reference = max(form_peers, key=lambda p: p["recent_average_rating"], default=None)
        if reason == "recent_form" and (not _usable_form(player)
                or (form_reference and player["recent_average_rating"] <= form_reference["recent_average_rating"])):
            reason = "position"
        if reason == "recent_load" and (load is None or not reference or reference["recorded_minutes_last_team_games"] <= load):
            reason = ("recent_form" if _usable_form(player) and (not form_reference
                      or player["recent_average_rating"] > form_reference["recent_average_rating"]) else "position")
        players.append({**player, "slot": slot, "reason": reason if reason in REASONS else "position",
                        "load_reference": reference if reason == "recent_load" else None,
                        "form_reference": form_reference if reason == "recent_form" else None})
    return {"shape": shape, "approach": approach, "players": players,
            "fact_refs": ["match", "selection_context", "squad", "formation_options"]}
