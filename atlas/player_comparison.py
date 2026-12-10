"""Two professional players in the same career, club, cutoff and calendar period."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from .comparison_metrics import MIN_GAMES as RELIABLE_GAMES, MIN_MINUTES as RELIABLE_MINUTES, comparison_metrics, number, regularity
from .fc26_save_participation import fixture_save_participation
from .match_competitive_context import pre_match_division_context
from .match_stats import detailed_player_matches
from .positions import CANONICAL_POSITIONS, detailed_position_group, trusted_actual_position
from .pre_match_selection import fixture_calendar_source
from .player_attributes import recorded_attributes
from .player_identity import compatible_player_record, player_identities
from .server_utils import age_on_date, as_int, parse_raw

OUTFIELD_METRICS = ("goals_derived", "assists", "npk_expected_goals", "expected_assists",
                    "shots", "shots_on_target", "key_passes", "tackles", "interceptions", "possession_won")
KEEPER_METRICS = ("saves", "goals_conceded")


def _number(value: Any) -> float | None:
    if type(value) in (int, float) and 0 <= value < float("inf"):
        return float(value)
    return None


def _rates(rows: list[dict[str, Any]], metric: str) -> dict[str, Any]:
    covered = [row for row in rows if _number(row.get("minutes_played")) and _number(row.get(metric)) is not None]
    minutes = sum(row["minutes_played"] for row in covered)
    return {"games": len(covered), "minutes": minutes,
            "value": 90 * sum(row[metric] for row in covered) / minutes if minutes else None}


def _roster(conn: Any, snapshot: Any, ids: tuple[int, int] | None = None) -> list[dict[str, Any]]:
    player_filter = " AND r.player_ea_id IN (?,?)" if ids else ""
    return [dict(row) for row in conn.execute(
        f"""SELECT r.player_ea_id, p.display_name, p.overall, p.potential,
                   COALESCE(p.primary_position,r.primary_position) registered_position
              FROM roster_states r LEFT JOIN player_states p
                ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id
             WHERE r.snapshot_id=? AND r.team_ea_id=? {player_filter}
             ORDER BY p.display_name, r.player_ea_id""",
        (snapshot["id"], snapshot["managed_team_ea_id"], *(ids or ())),
    )]


def _fixtures(conn: Any, snapshot: Any, month: str = "", competition: int | None = None) -> list[dict[str, Any]]:
    calendar = fixture_calendar_source(conn)
    team = snapshot["managed_team_ea_id"]
    return [dict(row) for row in conn.execute(
        f"""SELECT f.id fixture_id,f.fixture_key,f.competition_object_id,f.home_team_ea_id,f.away_team_ea_id,
                   fo.date,fo.home_team_name,fo.away_team_name,fo.competition_name
              FROM {calendar} fo JOIN fixtures f ON f.id=fo.fixture_id
             WHERE fo.snapshot_id=? AND f.career_id=? AND fo.is_completed=1
               AND (f.home_team_ea_id=? OR f.away_team_ea_id=?) AND fo.date<>'' AND fo.date<=?
               AND (?='' OR substr(fo.date,1,7)=?) AND (? IS NULL OR f.competition_object_id=?)
             ORDER BY fo.date DESC,f.id DESC""",
        (snapshot["id"], snapshot["career_id"], team, team, snapshot["career_date"], month, month, competition, competition),
    )]


def comparison_options(conn: Any, snapshot: Any) -> dict[str, Any]:
    fixtures = _fixtures(conn, snapshot)
    months = sorted({row["date"][:7] for row in fixtures}, reverse=True)
    competitions = {row["competition_object_id"]: row["competition_name"] for row in fixtures
                    if row["competition_object_id"] is not None and row["competition_name"]}
    return {"players": _roster(conn, snapshot), "months": months,
            "competitions": [{"id": key, "name": value} for key, value in sorted(competitions.items(), key=lambda item: item[1])]}


def _recorded_rating(value: Any) -> float | None:
    rating = _number(value)
    return rating if rating and rating <= 10 else None


def _production(stats_by_fixture: dict[int, dict[str, Any]], keeper: bool) -> dict[str, Any]:
    fields = KEEPER_METRICS if keeper else ("goals_derived", "assists", "shots_on_target", "key_passes")
    production = {}
    for key in fields:
        measured = [value for stats in stats_by_fixture.values() if (value := _number(stats.get(key))) is not None]
        if measured:
            production[key] = {"total": sum(measured), "games": len(measured)}
    return production


def _tables(conn: Any) -> set[str]:
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _profile(conn: Any, snapshot: Any, pid: int, month: str, tables: set[str], finance: dict[str, Any],
             identity: Any = None) -> dict[str, Any]:
    row = dict(conn.execute("SELECT * FROM player_states WHERE snapshot_id=? AND ea_player_id=?",
                            (snapshot["id"], pid)).fetchone() or {})
    identity = identity or player_identities(conn, snapshot, [pid]).get(pid)
    raw = parse_raw(row.get("raw_json"))
    growth = conn.execute("SELECT raw_json FROM player_growth_states WHERE snapshot_id=? AND player_ea_id=?",
                          (snapshot["id"], pid)).fetchone() if "player_growth_states" in tables else None
    # A growth row is a separate reference, not evidence of the current value.
    # Its selected snapshot dates the record, not the unknown attribute baseline.
    attributes = recorded_attributes(raw)
    growth_attributes = recorded_attributes(parse_raw(growth[0])) if growth else None
    groups = {
        "pace": ("acceleration", "sprint_speed"),
        "shooting": ("finishing", "shot_power", "long_shots", "volleys", "penalties", "positioning"),
        "passing": ("vision", "crossing", "free_kick_accuracy", "short_passing", "long_passing", "curve"),
        "dribbling": ("agility", "balance", "reactions", "ball_control", "dribbling", "composure"),
        "defending": ("interceptions", "heading_accuracy", "defensive_awareness", "standing_tackle", "sliding_tackle"),
        "physical": ("jumping", "stamina", "strength", "aggression"),
        "goalkeeping": ("gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning"),
    }
    history = [dict(value) for value in conn.execute(
        """SELECT s.id snapshotId,s.career_date date,p.overall,p.potential
             FROM player_states p JOIN snapshots s ON s.id=p.snapshot_id
            WHERE s.career_id=? AND s.season_index=? AND s.import_sequence<=? AND s.career_date<=?
              AND p.ea_player_id=? AND (?='' OR substr(s.career_date,1,7)=?)
            ORDER BY s.career_date,s.import_sequence,s.id""",
        (snapshot["career_id"], snapshot["season_index"], snapshot["import_sequence"], snapshot["career_date"], pid, month, month))]
    if identity:
        history = [point for point in history if identity.includes(point["snapshotId"])]
    evolution = {"observations": len(history), "first": history[0] if history else None,
                 "last": history[-1] if history else None}
    for field in ("overall", "potential"):
        evolution[field + "Delta"] = (history[-1][field] - history[0][field]
            if len(history) > 1 and history[0][field] is not None and history[-1][field] is not None else None)
    contract = dict(conn.execute("SELECT * FROM contract_states WHERE snapshot_id=? AND player_ea_id=?",
                                (snapshot["id"], pid)).fetchone() or {}) if "contract_states" in tables else {}
    financial = {"marketValue": None, "weeklyWage": as_int(contract.get("wage")),
                 "wageSource": "snapshot_contract" if as_int(contract.get("wage")) is not None else None,
                 "reason": "model_state_unavailable", **finance}
    return {"snapshotId": snapshot["id"], "careerDate": snapshot["career_date"],
            "identity": identity.public() if identity else None,
            "age": age_on_date(raw.get("birthdate_raw"), snapshot["career_date"]),
            "positions": list(dict.fromkeys(value for key in ("primary_position", "position_2", "position_3", "position_4")
                                             if (value := raw.get(key) or (row.get("primary_position") if key == "primary_position" else None)) in CANONICAL_POSITIONS)),
            "height": row.get("height"), "weight": row.get("weight"), "preferredFoot": row.get("preferred_foot_id"),
            "weakFoot": as_int(raw.get("weak_foot")), "skillMoves": as_int(raw.get("skill_moves")),
            "contractUntil": row.get("contract_valid_until"), "finance": financial, "evolution": evolution,
            "attributes": {group: {key: attributes[key] for key in keys} for group, keys in groups.items()},
            "growthAttributes": ({group: {key: growth_attributes[key] for key in keys}
                                  for group, keys in groups.items()} if growth_attributes is not None else None),
            "attributeProvenance": {
                "current": {"source": "player_states.raw_json", "snapshotId": snapshot["id"],
                            "careerDate": snapshot["career_date"]},
                "growth": {"source": "player_growth_states.raw_json", "recordedSnapshotId": snapshot["id"],
                           "recordedCareerDate": snapshot["career_date"], "baselineDate": None,
                           "baselineDateReason": "not_recorded"} if growth else None,
            }}


def _usage(conn: Any, snapshot: Any, pid: int, fid: int, detail: dict[str, Any] | None,
           tables: set[str], cache: dict[Any, Any]) -> tuple[str | None, str | None]:
    team = snapshot["managed_team_ea_id"]
    saved_role = None
    if {"fc26_save_participation", "fc26_save_possession"} <= tables:
        key = ("saved", fid)
        if key not in cache:
            cache[key] = fixture_save_participation(conn, snapshot, fid)
        saved = cache[key]
        if saved and saved["teamEaId"] == team:
            saved_role = (saved["players"].get(str(pid)) or {}).get("role")
    saved_usage = "starter" if saved_role in ("starter_finished", "starter_substituted") else "substitute" if saved_role == "substitute_entered" else None
    export_usage = None
    if detail and "match_player_detailed_stats" in tables:
        key = ("xi", detail["exportId"], detail["teamIndex"])
        if key not in cache:
            rows = conn.execute("SELECT player_ea_id,stats_json FROM match_player_detailed_stats WHERE export_id=? AND team_index=?",
                                (detail["exportId"], detail["teamIndex"])).fetchall()
            indexed = [(row["player_ea_id"], as_int(parse_raw(row["stats_json"]).get("array_index"))) for row in rows]
            slots = [slot for _, slot in indexed if slot is not None and 0 <= slot < 11]
            starters = {player for player, slot in indexed if slot is not None and 0 <= slot < 11}
            cache[key] = ({player: "starter" if player in starters else "substitute" for player, slot in indexed
                           if slot is not None and slot >= 0} if sorted(slots) == list(range(11)) and len(starters) == 11 else {})
        export_usage = cache[key].get(pid)
    if saved_usage and export_usage and saved_usage != export_usage:
        return None, "conflicting_usage"
    return (saved_usage or export_usage), ("fc26_save_mflp" if saved_usage else "matchstats_initial_xi" if export_usage else None)


def _filtered(rows: list[dict[str, Any]], position: str, utilization: str, division: str) -> list[dict[str, Any]]:
    return [row for row in rows if (not position or row["position"] == position)
            and (not utilization or row["utilization"] == utilization)
            and (not division or row["opponentDivision"] == division)]


def compare_players(conn: Any, snapshot: Any, first: int, second: int,
                    month: str = "", position: str = "", competition: int | None = None,
                    utilization: str = "", opponent_division: str = "", *,
                    finances: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    if first == second or min(first, second) <= 0:
        raise ValueError("Selecione dois jogadores diferentes.")
    cutoff_date = str(snapshot["career_date"])
    if month and (not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", month) or month > cutoff_date[:7]):
        raise ValueError("Selecione um mês até a data do corte.")
    if position and position not in CANONICAL_POSITIONS:
        raise ValueError("Posição inválida.")
    if utilization not in ("", "starter", "substitute") or opponent_division not in ("", "higher", "same", "lower"):
        raise ValueError("Filtro de utilização ou divisão inválido.")
    career, season, sequence = (int(snapshot[key]) for key in ("career_id", "season_index", "import_sequence"))
    team = snapshot["managed_team_ea_id"]
    selected_ids = (first, second)
    roster = {row["player_ea_id"]: row for row in _roster(conn, snapshot, selected_ids)}
    if len(roster) != 2:
        raise ValueError("Selecione dois jogadores do elenco profissional deste corte.")
    tables = _tables(conn)
    identities = player_identities(conn, snapshot, selected_ids)
    current_records = {row["ea_player_id"]: dict(row) for row in conn.execute(
        "SELECT * FROM player_states WHERE snapshot_id=? AND ea_player_id IN (?,?)",
        (snapshot["id"], *selected_ids))}
    fixtures = {row["fixture_id"]: row for row in _fixtures(conn, snapshot, month, competition)}
    eligible_keys = {row["fixture_key"]: fid for fid, row in fixtures.items()}
    histories: dict[int, dict[int, dict[str, Any]]] = defaultdict(dict)
    position_records: dict[tuple[int, int], set[str]] = defaultdict(set)
    for row in conn.execute(
        """SELECT p.*,
                  s.id source_snapshot_id
             FROM snapshots s CROSS JOIN player_match_performances p ON p.snapshot_id=s.id
            WHERE s.career_id=? AND s.season_index=? AND s.import_sequence<=? AND s.career_date<=?
              AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
              AND p.player_ea_id IN (?,?) AND p.minutes_played>0
            ORDER BY s.import_sequence DESC,s.id DESC,p.minutes_played DESC,p.artificial_key""",
        (career, season, sequence, cutoff_date, team, *selected_ids)):
        fid = eligible_keys.get(row["fixture_key"])
        if fid is not None:
            pid = row["player_ea_id"]
            identity = identities.get(pid)
            if identity and identity.reused and (
                    not identity.includes(row["source_snapshot_id"])
                    or fixtures[fid]["date"] < identity.start_date
                    or not compatible_player_record(dict(row), current_records.get(pid, {}))):
                continue
            histories[pid].setdefault(fid, dict(row))
            role = trusted_actual_position(row["actual_position"], row["actual_position_source"])
            if role:
                position_records[(pid, fid)].add(role)

    division_context = {}
    for fid, fixture in fixtures.items():
        rival = fixture["away_team_ea_id"] if fixture["home_team_ea_id"] == team else fixture["home_team_ea_id"]
        division_context[fid] = (pre_match_division_context(conn, snapshot, fixture["date"], team, rival)
                                 if {"team_states", "league_states"} <= tables else {"division": None, "reason": "missing_division_tables"})
    players, samples, usage_cache = [], [], {}
    for pid in selected_ids:
        identity = identities.get(pid)
        all_details = detailed_player_matches(conn, career, pid, season_indices=[season],
                                              as_of_import_sequence=sequence, identity=identity)
        details = {}
        for row in all_details:
            fid = row["fixtureId"]
            if eligible_keys.get(row["fixtureKey"]) != fid or fid in details:
                continue
            side = conn.execute("SELECT team_ea_id FROM match_team_detailed_stats WHERE export_id=? AND team_index=?",
                                (row["exportId"], row["teamIndex"])).fetchone()
            # Totals may use a recorded field without minutes, but an appearance
            # still needs positive participation evidence from either source.
            detail_minutes = number(row["stats"].get("minutes_played"))
            if side and side[0] == team and ((detail_minutes or 0) > 0
                                            or (detail_minutes is None and fid in histories[pid])):
                details[fid] = row
        appearances, observed = [], {}
        for fid, fixture in fixtures.items():
            history, detail = histories[pid].get(fid, {}), details.get(fid)
            if not history and not detail:
                continue
            stats = detail["stats"] if detail else {}
            roles = position_records.get((pid, fid), set())
            role = next(iter(roles)) if len(roles) == 1 else None
            history_minutes, detail_minutes = number(history.get("minutes_played")), number(stats.get("minutes_played"))
            history_rating, detail_rating = _recorded_rating(history.get("rating")), _recorded_rating(stats.get("game_rating"))
            minutes = detail_minutes if detail_minutes is not None else history_minutes
            rating = detail_rating if detail_rating is not None else history_rating
            usage, usage_source = _usage(conn, snapshot, pid, fid, detail, tables, usage_cache)
            appearances.append({**fixture, "position": role,
                                "positionFamily": detailed_position_group(role, default="unknown"),
                                "positionSource": "career_observed" if role else "conflicting_positions" if roles else None,
                                "minutes": minutes, "rating": rating,
                                "historyMinutes": history_minutes, "detailedMinutes": detail_minutes,
                                "historyRating": history_rating, "detailedRating": detail_rating,
                                "minutesSource": "matchstats" if detail_minutes is not None else "career" if history_minutes is not None else None,
                                "ratingSource": "matchstats" if detail_rating is not None else "career" if history_rating is not None else None,
                                "observationSnapshotId": history.get("source_snapshot_id") or (detail or {}).get("snapshotId"),
                                "utilization": usage, "usageSource": usage_source,
                                "opponentDivision": division_context[fid]["division"], "divisionContext": division_context[fid],
                                "hasMatchStats": bool(detail)})
            if role:
                item = observed.setdefault(role, {"position": role, "positionFamily": detailed_position_group(role, default="unknown"), "games": 0, "minutes": 0})
                item["games"] += 1
                item["minutes"] += minutes or 0
        filtered = _filtered(appearances, position, utilization, opponent_division)
        sample = [{**details[row["fixture_id"]]["stats"], "fixture_id": row["fixture_id"],
                   "exportId": details[row["fixture_id"]]["exportId"]} for row in filtered if row["fixture_id"] in details]
        samples.append(sample)
        summary = regularity(appearances)
        filtered_summary = regularity(filtered)
        filtered_summary["detailGames"] = len(sample)
        filtered_summary["detailMinutes"] = sum(number(row.get("minutes_played")) or 0 for row in sample)
        players.append({**roster[pid], **summary,
                        "positionFamily": detailed_position_group(roster[pid]["registered_position"], default="unknown"),
                        "appearances": appearances, "filteredAppearances": filtered,
                        "detailGames": len(details), "generalSummary": {**summary, "detailGames": len(details)},
                        "filteredSummary": filtered_summary,
                        "unknownCounts": {"position": sum(row["position"] is None for row in appearances),
                                          "utilization": sum(row["utilization"] is None for row in appearances),
                                          "opponentDivision": sum(row["opponentDivision"] is None for row in appearances)},
                        "production": _production({fid: value["stats"] for fid, value in details.items()}, roster[pid]["registered_position"] == "GK"),
                        "observed": sorted(observed.values(), key=lambda item: (-item["minutes"], item["position"])),
                        "profile": _profile(conn, snapshot, pid, month, tables, (finances or {}).get(pid, {}), identity)})
    positions = sorted({item["position"] for player in players for item in player["observed"]})
    metrics = comparison_metrics(samples, keeper=any(player["registered_position"] == "GK" for player in players) or position == "GK")
    # Preserve the legacy array of shared fixtures for the unfiltered summary.
    shared = set(row["fixture_id"] for row in players[0]["appearances"]) & set(row["fixture_id"] for row in players[1]["appearances"])
    shared_filtered = set(row["fixture_id"] for row in players[0]["filteredAppearances"]) & set(row["fixture_id"] for row in players[1]["filteredAppearances"])
    return {"players": players, "positions": positions, "position": position, "metrics": metrics,
            "fixtureCount": len(fixtures), "sharedFixtures": sorted(shared), "sharedFilteredFixtures": sorted(shared_filtered),
            "month": month, "competition": competition, "careerDate": cutoff_date, "snapshotId": snapshot["id"],
            "utilization": utilization, "opponentDivision": opponent_division,
            "minGames": RELIABLE_GAMES, "minMinutes": RELIABLE_MINUTES,
            "limitations": ["playstyles_unavailable", "tactical_familiarity_unavailable", "distance_unavailable", "nonpenalty_shots_unavailable"]}
