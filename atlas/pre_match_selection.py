"""Evidence and validation for the Commission's suggested pre-match XI."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import Any

from .commission_prompt_policy import FORMATION_SLOTS, SLOTS, compatible_formations
from .match_competitive_context import observed_competition_phase, pre_match_competitive_context
from .match_stats import detailed_match
from .positions import trusted_actual_position
from .server_utils import as_int, parse_raw

APPROACHES = ("continuity", "balanced", "rotation")
REASONS = ("position", "recent_form", "recent_load")
FINAL_WINDOW_DAYS = 3
CLOSE_OVERALL_GAP = 2
MAX_FINAL_ROTATIONS = 3
MAX_ROTATION_OVERALL_DROP = 2


def fixture_calendar_source(conn: Any) -> str:
    """Use live result overlays when the workspace schema supplies them."""
    overlay = conn.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='current_fixture_observations'").fetchone()
    return "current_fixture_observations" if overlay else "fixture_observations"


def pre_match_results(conn: Any, snapshot: Any, fixture: Any) -> dict[str, list[dict[str, Any]]]:
    home, away = fixture["home_team_ea_id"], fixture["away_team_ea_id"]
    managed = snapshot["managed_team_ea_id"]
    team, opponent = (away, home) if managed is not None and managed == away else (home, away)
    source = fixture_calendar_source(conn)
    results = conn.execute(
        f"""SELECT fo.fixture_id,fo.date,fo.competition_name,fo.home_team_name,fo.away_team_name,
                  fo.home_score,fo.away_score,fo.home_penalties,fo.away_penalties,
                  f.home_team_ea_id,f.away_team_ea_id
             FROM {source} fo JOIN fixtures f ON f.id=fo.fixture_id
            WHERE fo.snapshot_id=? AND f.career_id=? AND fo.fixture_id IS NOT ? AND fo.is_completed=1
              AND fo.home_score>=0 AND fo.away_score>=0 AND fo.date<>'' AND fo.date<? AND fo.date<=?
              AND (f.home_team_ea_id IN (?,?) OR f.away_team_ea_id IN (?,?))
            ORDER BY fo.date DESC,fo.time DESC,fo.fixture_id DESC""",
        (snapshot["id"], snapshot["career_id"], dict(fixture).get("fixture_id"), fixture["date"],
         snapshot["career_date"], home, away, home, away),
    ).fetchall()

    def form(club_id: int | None) -> list[dict[str, Any]]:
        matches = []
        if club_id is None:
            return matches
        for row in results:
            if club_id not in (row["home_team_ea_id"], row["away_team_ea_id"]):
                continue
            difference = row["home_score"] - row["away_score"]
            if not difference and row["home_penalties"] is not None and row["away_penalties"] is not None:
                difference = row["home_penalties"] - row["away_penalties"]
            if club_id == row["away_team_ea_id"]:
                difference = -difference
            matches.append({**dict(row), "outcome": 1 if difference > 0 else -1 if difference < 0 else 0})
            if len(matches) == 5:
                break
        return matches

    pair = {home, away}
    meetings = [dict(row) for row in results if None not in pair and {row["home_team_ea_id"], row["away_team_ea_id"]} == pair]
    return {"recent": form(team), "opponentRecent": form(opponent), "meetings": meetings}


def _team_form(results: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    own, opponent = results["recent"], results["opponentRecent"]
    sample = min(len(own), len(opponent), 5)
    comparison = {"sample": sample, "own_count": len(own), "opponent_count": len(opponent),
                  "own_points": None, "opponent_points": None}
    if sample >= 3:
        points = {-1: 0, 0: 1, 1: 3}
        comparison["own_points"] = sum(points[row["outcome"]] for row in own[:sample])
        comparison["opponent_points"] = sum(points[row["outcome"]] for row in opponent[:sample])
    return comparison


def _is_final(phase: str | None) -> bool:
    return bool(re.fullmatch(r"(?:(?:grand|grande)\s+)?final", phase or "", re.IGNORECASE))


def _calendar_context(conn: Any, snapshot: Any, fixture: dict[str, Any]) -> tuple[list[Any], dict[str, Any]]:
    source = fixture_calendar_source(conn)
    rows = conn.execute(
        f"""SELECT f.id fixture_id,f.fixture_key,f.home_team_ea_id,f.away_team_ea_id,
                  fo.home_team_name,fo.away_team_name,fo.date,fo.time,fo.is_completed,fo.competition_name,fo.raw_json
             FROM {source} fo JOIN fixtures f ON f.id=fo.fixture_id
            WHERE fo.snapshot_id=? AND f.career_id=? AND fo.managed_team_involved=1 AND fo.date<>''
              AND fo.fixture_id IS NOT ? AND (fo.is_completed=0 OR fo.date<=?)
            ORDER BY fo.date DESC,fo.time DESC,f.id DESC""",
        (snapshot["id"], snapshot["career_id"], fixture.get("fixture_id"), snapshot["career_date"]),
    ).fetchall()
    day, kickoff = fixture["date"], fixture.get("time")
    def same_day(row: Any) -> bool:
        return row["date"] == day and bool(kickoff and row["time"])

    before = [row for row in rows if row["date"] < day or (same_day(row) and row["time"] < kickoff)]
    after = [row for row in reversed(rows) if row["is_completed"] == 0 and
             (row["date"] > day or (same_day(row) and row["time"] > kickoff))]

    def event(row: Any) -> dict[str, Any]:
        fields = ("fixture_id", "date", "home_team_name", "away_team_name", "competition_name", "is_completed")
        return {**{field: row[field] for field in fields}, "phase": observed_competition_phase(row["raw_json"])}

    previous, following = (event(before[0]) if before else None), (event(after[0]) if after else None)
    finals = []
    for side, candidates in (("before", before), ("after", after)):
        for row in candidates:
            days = _fixture_gap(*sorted((day, row["date"])))
            if days is None:
                continue
            if days > FINAL_WINDOW_DAYS:
                break
            info = event(row)
            if _is_final(info["phase"]):
                finals.append({**info, "days": days, "side": side, "fixture_key": row["fixture_key"]})
                break
    # A final ahead still needs preparation when one on either side is equally close.
    nearby_final = min(finals, key=lambda item: (item["days"], item["side"]), default=None)
    return before, {"previous_fixture": previous, "following_fixture": following, "nearby_final": nearby_final,
                    "days_since_previous_game": _fixture_gap(previous["date"], day) if previous else None,
                    "days_until_following_game": _fixture_gap(day, following["date"]) if following else None}


def selection_evidence(conn: Any, snapshot: Any, fixture: Any,
                       competitive: dict[str, Any] | None = None, *,
                       results: dict[str, list[dict[str, Any]]] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    snapshot_id = snapshot["id"]
    team_id = snapshot["managed_team_ea_id"]
    fixture = dict(fixture)
    calendar, schedule = _calendar_context(conn, snapshot, fixture)
    completed = [item for item in calendar if item["is_completed"] == 1]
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

    final = schedule["nearby_final"]
    final_minutes = _recorded_final_minutes(conn, snapshot, final)
    played_final_key = final["fixture_key"] if final and final["is_completed"] else None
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
        final_appearance = history.get(played_final_key)
        recorded_final = final_minutes.get(player["player_ea_id"])
        if recorded_final is None and final_appearance is not None:
            recorded_final = {"minutes": final_appearance["minutes_played"], "source": "match_history"}
        slot = player["teamsheet_slot_raw"]
        squad.append({
            "player_ea_id": player["player_ea_id"], "name": player["display_name"],
            "position": player["position"], "overall": player["overall"],
            "saved_group": {28: "bench", 29: "reserve"}.get(slot,
                "starter" if slot is not None and 0 <= slot <= 27 else None),
            "recorded_minutes_last_team_games": sum(workload) if workload else None,
            "recorded_appearances_last_team_games": len(workload),
            "recorded_final_load": recorded_final,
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
        "phase": observed_competition_phase(raw_json) or competitive.get("competition_phase"),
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
        "team_form": _team_form(results if results is not None else pre_match_results(conn, snapshot, fixture)),
        **schedule,
    }
    return squad, match


def _fixture_gap(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    try:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days
    except ValueError:
        return None


def _recorded_final_minutes(conn: Any, snapshot: Any, final: dict[str, Any] | None) -> dict[int, dict[str, Any]]:
    if not final or not final["is_completed"] or not {"import_sequence", "season_index"} <= set(snapshot.keys()):
        return {}
    detailed = detailed_match(conn, final["fixture_id"], career_id=snapshot["career_id"],
                              as_of_import_sequence=snapshot["import_sequence"], season_index=snapshot["season_index"])
    if detailed is None:
        return {}
    team_indices = {team["teamIndex"] for team in detailed["teams"]
                    if team["teamEaId"] == snapshot["managed_team_ea_id"]}
    if len(team_indices) != 1:
        return {}
    minutes = {}
    for player in detailed["players"]:
        player_id = player["playerEaId"]
        observed = as_int(player["stats"].get("minutes_played"))
        if player_id is not None and player["teamIndex"] in team_indices and observed is not None and observed >= 0:
            minutes[player_id] = {"minutes": observed, "source": "match_stats"}
    return minutes


def _overall_gap(match: dict[str, Any]) -> float | None:
    own, opponent = match.get("own_squad_overall"), match.get("opponent_squad_overall")
    return round(opponent - own, 1) if own is not None and opponent is not None else None


def _form_gap(match: dict[str, Any]) -> int | None:
    form = match.get("team_form") or {}
    own, opponent = form.get("own_points"), form.get("opponent_points")
    return opponent - own if own is not None and opponent is not None else None


def _match_approach(match: dict[str, Any], *, consider_interval: bool = True) -> tuple[str, str]:
    phase = str(match.get("phase") or "")
    if _is_final(phase):
        return "continuity", "confirmed_final"
    if re.search(r"\b(?:quarter.?finals?|semi.?finals?|semifinais|round of \d+|oitavas|quartas|octavos|cuartos)\b",
                 phase, re.IGNORECASE) and not re.search(r"\b(?:group|grupo|league|liga)\b", phase, re.IGNORECASE):
        return "continuity", "knockout_phase"
    own, opponent = match["own_rank"], match["opponent_rank"]
    if match["identified_knockout_cup"]:
        return "continuity", "domestic_knockout_cup"
    gaps = (match["days_since_previous_game"], match["days_until_following_game"])
    short_interval = consider_interval and any(gap is not None and 0 <= gap <= FINAL_WINDOW_DAYS for gap in gaps)
    overall = _overall_gap(match)
    form = _form_gap(match) or 0
    top_six = (match["league_calendar_order"] and match["competition"] == match["opponent_league"]
               and own is not None and opponent is not None and own <= 6 and opponent <= 6)
    if overall is not None and overall > CLOSE_OVERALL_GAP:
        # Opposing form can soften a congested selection, without opening the XI to general rotation.
        return ("balanced" if short_interval and form < 0 and not top_six else "continuity"), "opponent_overall"
    if top_six:
        return "continuity", "top_six_match"
    if overall is not None and overall < -CLOSE_OVERALL_GAP:
        return ("rotation" if short_interval and form <= 0 else "balanced"), "own_overall"
    if form > 0:
        return ("balanced" if short_interval else "continuity"), "opponent_team_form"
    if form < 0:
        return ("rotation" if short_interval else "balanced"), "own_team_form"
    if short_interval:
        return "rotation", "short_interval"
    return "balanced", "standard"


def match_recommendation(match: dict[str, Any]) -> dict[str, Any]:
    selective = bool(match["league_calendar_order"] and match.get("nearby_final") and not _is_final(match.get("phase")))
    reference, factor = _match_approach(match, consider_interval=not selective)
    return {"approach": "rotation" if selective else reference,
            "factor": "final_priority" if selective else factor,
            "reference_approach": reference,
            "opponent_overall_gap": _overall_gap(match),
            "team_form": match.get("team_form"),
            "priority_final": match.get("nearby_final") if selective else None}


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


def _selective_rotation(squad: list[dict[str, Any]], shape: str, ids: tuple[int, ...],
                        final: dict[str, Any]) -> tuple[tuple[int, ...], list[dict[str, Any]]]:
    by_id = {player["player_ea_id"]: player for player in squad}
    alternatives = [player for player in squad if player["player_ea_id"] not in ids and player["overall"] is not None]
    candidates = []
    for index, (slot, outgoing) in enumerate(zip(FORMATION_SLOTS[shape], ids)):
        starter = by_id[outgoing]
        if starter["overall"] is None:
            continue
        for replacement in alternatives:
            position = (replacement["position"] or "").strip().upper()
            if position not in SLOTS[slot] or starter["overall"] - replacement["overall"] > MAX_ROTATION_OVERALL_DROP:
                continue
            out_final, in_final = starter.get("recorded_final_load"), replacement.get("recorded_final_load")
            use_final = final["is_completed"] and out_final is not None and in_final is not None
            out_minutes = out_final["minutes"] if use_final else starter["recorded_minutes_last_team_games"]
            in_minutes = in_final["minutes"] if use_final else replacement["recorded_minutes_last_team_games"]
            if out_minutes is None or in_minutes is None or out_minutes <= in_minutes:
                continue
            incoming = replacement["player_ea_id"]
            priority = (-int(use_final), -out_minutes, -(out_minutes - in_minutes), -replacement["overall"], index, incoming)
            candidates.append((priority, {"slot": slot, "out_id": outgoing, "in_id": incoming,
                                          "out_name": starter["name"], "in_name": replacement["name"],
                                          "out_minutes": out_minutes, "in_minutes": in_minutes,
                                          "load_window": "final" if use_final else "recent",
                                          "out_source": out_final["source"] if use_final else "match_history",
                                          "in_source": in_final["source"] if use_final else "match_history"}))
    selected = list(ids)
    changes = []
    for priority, change in sorted(candidates, key=lambda item: item[0]):
        index = priority[-2]
        if selected[index] != change["out_id"] or change["in_id"] in selected:
            continue
        selected[index] = change["in_id"]
        changes.append(change)
        if len(changes) == MAX_FINAL_ROTATIONS:
            break
    return tuple(selected), changes


def suggest_lineup(squad: list[dict[str, Any]], match: dict[str, Any], *,
                   recommendation: dict[str, Any] | None = None) -> dict[str, Any] | None:
    decision = recommendation if recommendation is not None else match_recommendation(match)
    approach, factor = decision["approach"], decision["factor"]
    priority_final = decision["priority_final"]
    allowed = compatible_formations(squad)
    best = None
    for shape in allowed:
        assignment = _best_assignment(squad, shape, decision["reference_approach"])
        if assignment and (best is None or assignment[0] > best[0]):
            best = (*assignment, shape)
    if best is None:
        return None
    _, ids, shape = best
    changes = []
    if priority_final:
        ids, changes = _selective_rotation(squad, shape, ids, priority_final)
    reason = "recent_load" if approach == "rotation" and not priority_final else "recent_form"
    picks = {"shape": shape, "approach": approach, "players": [{"player_ea_id": pid, "reason": reason} for pid in ids]}
    result = validate_lineup(picks, squad, allowed)
    if result and priority_final:
        by_incoming = {change["in_id"]: change for change in changes}
        for player in result["players"]:
            if change := by_incoming.get(player["player_ea_id"]):
                player.update(reason="recent_load", load_reference=None, form_reference=None, rotation_change=change)
        result["rotation_changes"] = changes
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
