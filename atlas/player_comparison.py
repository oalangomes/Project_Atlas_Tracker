"""Two professional players in the same career, club, cutoff and calendar period."""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any

from .commission import RELIABLE_GAMES, RELIABLE_MINUTES
from .match_stats import detailed_player_matches
from .positions import trusted_actual_position
from .pre_match_selection import fixture_calendar_source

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
    qualified = len(covered) >= RELIABLE_GAMES and minutes >= RELIABLE_MINUTES
    return {"games": len(covered), "minutes": minutes,
            "value": round(90 * sum(row[metric] for row in covered) / minutes, 2) if qualified else None}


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
        f"""SELECT f.id fixture_id,f.fixture_key,f.competition_object_id,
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


def compare_players(conn: Any, snapshot: Any, first: int, second: int,
                    month: str = "", position: str = "", competition: int | None = None) -> dict[str, Any]:
    if first == second or min(first, second) <= 0:
        raise ValueError("Selecione dois jogadores diferentes.")
    cutoff_date = str(snapshot["career_date"])
    if month and (not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])", month) or month > cutoff_date[:7]):
        raise ValueError("Selecione um mês até a data do corte.")
    career = int(snapshot["career_id"])
    season = int(snapshot["season_index"])
    sequence = int(snapshot["import_sequence"])
    team = snapshot["managed_team_ea_id"]
    selected_ids = (first, second)
    roster = {row["player_ea_id"]: row for row in _roster(conn, snapshot, selected_ids)}
    if len(roster) != 2:
        raise ValueError("Selecione dois jogadores do elenco profissional deste corte.")

    fixtures = {row["fixture_id"]: row for row in _fixtures(conn, snapshot, month, competition)}
    eligible_keys = {row["fixture_key"]: fid for fid, row in fixtures.items()}
    histories: dict[int, dict[int, dict[str, Any]]] = defaultdict(dict)
    positions_at_match: dict[tuple[int, int], str] = {}
    for row in conn.execute(
        """SELECT p.player_ea_id,p.fixture_key,p.minutes_played,p.rating,p.actual_position,p.actual_position_source
             FROM snapshots s CROSS JOIN player_match_performances p ON p.snapshot_id=s.id
            WHERE s.career_id=? AND s.season_index=? AND s.import_sequence<=?
              AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
              AND p.player_ea_id IN (?,?) AND p.minutes_played>0
            ORDER BY s.import_sequence DESC,s.id DESC,p.minutes_played DESC,p.artificial_key""",
        (career, season, sequence, team, *selected_ids),
    ):
        fid = eligible_keys.get(row["fixture_key"])
        if fid is not None:
            pid = row["player_ea_id"]
            histories[pid].setdefault(fid, dict(row))
            role = trusted_actual_position(row["actual_position"], row["actual_position_source"])
            if role:
                positions_at_match.setdefault((pid, fid), role)

    players = []
    detail_by_player = {}
    for pid in selected_ids:
        all_details = detailed_player_matches(conn, career, pid, season_indices=[season], as_of_import_sequence=sequence)
        details = {}
        for row in all_details:
            if row["fixtureKey"] not in eligible_keys or row["fixtureId"] in details:
                continue
            side = conn.execute(
                "SELECT team_ea_id FROM match_team_detailed_stats WHERE export_id=? AND team_index=?",
                (row["exportId"], row["teamIndex"]),
            ).fetchone()
            if side and side[0] == team and _number(row["stats"].get("minutes_played")):
                details[row["fixtureId"]] = row["stats"]
        detail_by_player[pid] = details
        history = histories[pid]
        appearances = []
        observed: dict[str, dict[str, Any]] = {}
        for fid in fixtures:
            p, stats = history.get(fid, {}), details.get(fid, {})
            if not p and not stats:
                continue
            role = positions_at_match.get((pid, fid))
            minutes = p.get("minutes_played") if p else stats.get("minutes_played")
            rating = _recorded_rating(p.get("rating")) or _recorded_rating(stats.get("game_rating"))
            appearances.append({**fixtures[fid], "position": role, "minutes": minutes,
                                "rating": rating, "minutesSource": "career" if p else "matchstats"})
            if role:
                entry = observed.setdefault(role, {"position": role, "games": 0, "minutes": 0})
                entry["games"] += 1
                entry["minutes"] += minutes or 0
        rated = [row["rating"] for row in appearances if row["rating"] is not None]
        players.append({**roster[pid], "appearances": appearances,
                        "minutes": sum(row["minutes"] for row in appearances) if appearances else None,
                        "ratedGames": len(rated), "meanRating": round(sum(rated) / len(rated), 2) if rated else None,
                        "detailGames": len(details),
                        "production": _production(details, roster[pid]["registered_position"] == "GK"),
                        "observed": sorted(observed.values(), key=lambda item: (-item["minutes"], item["position"]))})

    first_roles, second_roles = ({role["position"]: role["minutes"] for role in player["observed"]} for player in players)
    positions = sorted(first_roles.keys() & second_roles.keys(),
                       key=lambda role: (-min(first_roles[role], second_roles[role]), role))
    selected = position if position in positions else (positions[0] if positions else None)
    metrics = []
    if selected:
        samples = [
            [detail_by_player[pid][row["fixture_id"]] for row in player["appearances"]
             if row["position"] == selected and row["fixture_id"] in detail_by_player[pid]]
            for pid, player in zip(selected_ids, players)
        ]
        for metric in KEEPER_METRICS if selected == "GK" else OUTFIELD_METRICS:
            values = [_rates(rows, metric) for rows in samples]
            if any(value["value"] is None for value in values):
                values = [{**value, "value": None} for value in values]
            metrics.append({"metric": metric, "values": values})
    shared = set(row["fixture_id"] for row in players[0]["appearances"]) & set(row["fixture_id"] for row in players[1]["appearances"])
    return {"players": players, "positions": positions, "position": selected, "metrics": metrics,
            "fixtureCount": len(fixtures), "sharedFixtures": sorted(shared),
            "month": month, "competition": competition, "careerDate": cutoff_date,
            "minGames": RELIABLE_GAMES, "minMinutes": RELIABLE_MINUTES}
