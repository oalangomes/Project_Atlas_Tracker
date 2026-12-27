"""Read-only squad comparisons for the participants of a competition."""

import json
import sqlite3
from collections import defaultdict
from statistics import mean
from typing import Any

from .financial import external_weekly_wage
from .competition_payroll import payroll_distribution
from .server_utils import age_on_date, as_int, parse_raw


# International, International Women and Free Agents League are roster pools, not employing clubs.
NON_CLUB_LEAGUE_IDS = frozenset({78, 382, 2136})


def competition_squads(
    conn: sqlite3.Connection, snapshot: sqlite3.Row, participants: dict[int, str],
    state: Any, *, registered_league: bool,
) -> dict[str, Any]:
    snapshot_id = int(snapshot["id"])
    args = (snapshot_id, json.dumps(sorted(participants)))
    teams = {int(row["ea_team_id"]): row for row in conn.execute(
        """SELECT * FROM team_states WHERE snapshot_id=?
           AND ea_team_id IN (SELECT value FROM json_each(?))""",
        args,
    )}
    participants = {
        team_id: name for team_id, name in participants.items()
        if team_id not in teams or teams[team_id]["league_ea_id"] not in NON_CLUB_LEAGUE_IDS
    }
    args = (snapshot_id, json.dumps(sorted(participants)))
    aliases = {int(row["ea_team_id"]): row["display_name"] for row in conn.execute(
        "SELECT ea_team_id,display_name FROM team_name_overrides WHERE career_id=?",
        (snapshot["career_id"],),
    )}
    players = conn.execute(
        """SELECT p.*, r.team_ea_id roster_team_id,r.form,r.raw_json roster_raw_json,
                  c.wage,c.raw_json contract_raw_json
           FROM roster_states r JOIN player_states p
             ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id
           LEFT JOIN contract_states c ON c.snapshot_id=r.snapshot_id AND c.player_ea_id=p.ea_player_id
           WHERE r.snapshot_id=? AND r.team_ea_id IN (SELECT value FROM json_each(?))
           ORDER BY r.team_ea_id,p.ea_player_id""",
        args,
    ).fetchall()
    managed_team = as_int(snapshot["managed_team_ea_id"])
    atlases = state.player_finance.stored_squad_finances(
        conn, snapshot_id, (int(row["ea_player_id"]) for row in players),
    ) if players else {}
    snapshot_wages = state.player_finance.estimate_weekly_wages_from_snapshot(
        conn, snapshot, (int(row["ea_player_id"]) for row in players
                         if row["roster_team_id"] != managed_team and row["wage"] is None
                         and row["ea_player_id"] not in atlases),
    ) if players else {}

    by_team = defaultdict(list)
    for player in players:
        team_id, player_id = int(player["roster_team_id"]), int(player["ea_player_id"])
        atlas = atlases.get(player_id)
        legacy = None
        if atlas is None or team_id == managed_team:
            legacy = state.financial.calculate_player(
                conn, snapshot, player, roster={"form": player["form"], "raw_json": player["roster_raw_json"]},
                contract={"wage": player["wage"], "raw_json": player["contract_raw_json"]},
                team_state=teams.get(team_id) if player["team_ea_id"] == team_id else None,
            )
        if team_id == managed_team:
            wage = legacy["weekly_wage"]
        else:
            wage = external_weekly_wage(as_int(player["wage"]), atlas, snapshot_wages.get(player_id))
        market = atlas["market"] if atlas is not None else legacy["market_value"]
        age = age_on_date(parse_raw(player["raw_json"]).get("birthdate_raw"), snapshot["career_date"])
        by_team[team_id].append((wage, market.get("value"), as_int(player["overall"]), age))

    clubs = []
    for team_id, name in participants.items():
        squad = by_team[team_id]
        wages = [wage for wage, *_ in squad if wage["value"] is not None]
        market_values = [value for _, value, _, _ in squad if value is not None]
        ratings = [rating for _, _, rating, _ in squad if rating is not None and rating > 0]
        ages = [age for _, _, _, age in squad if age is not None and age > 0]
        team = teams.get(team_id)
        clubs.append({
            "teamId": team_id, "teamName": aliases.get(team_id) or (team["team_name"] if team else None) or name,
            "playerCount": len(squad),
            "weeklyPayroll": sum(wage["value"] for wage in wages) if wages else None,
            "payrollCount": len(wages), "estimatedWageCount": sum(wage["source"] != "snapshot_contract" for wage in wages),
            "marketValue": sum(market_values) if market_values else None, "marketCount": len(market_values),
            "averageOverall": mean(ratings) if ratings else None, "overallCount": len(ratings),
            "averageAge": mean(ages) if ages else None, "ageCount": len(ages),
            **payroll_distribution([wage["value"] for wage in wages]),
        })

    clubs.sort(key=lambda club: (
        club["weeklyPayroll"] is None, -(club["weeklyPayroll"] or 0), club["teamName"].casefold(), club["teamId"],
    ))
    stats = (
        ("weeklyPayroll", "payrollCount", True), ("marketValue", "marketCount", True),
        ("averageOverall", "overallCount", False), ("averageAge", "ageCount", False),
        ("averageWeeklyWage", "payrollCount", True), ("medianWeeklyWage", "payrollCount", True),
    )
    averages = {}
    for metric, count_key, require_full in stats:
        values = [club[metric] for club in clubs if club[metric] is not None and
                  (not require_full or club[count_key] == club["playerCount"])]
        averages[metric] = {"value": mean(values) if values else None, "clubCount": len(values)}
    return {"registeredLeague": registered_league, "clubs": clubs, "averages": averages}
