"""Snapshot-scoped competition projections for HTTP and Sports MCP."""

from .competition_leaders import aggregate_competition_players, competition_leaders
from .competition_population import captured_league_population
from .media_utils import competition_name_key
from .server_utils import as_int, competition_format_info, fixture_group_info, parse_raw, reconstruct_standings
from .sporting_domain_reads import team_performance
from .sporting_query_facts import QueryError, capped, fact, page, snapshot


def fixture_groups(fixtures):
    groups = {}
    for fixture in fixtures:
        info = fixture_group_info(fixture)
        group = groups.setdefault(info["key"], {**info, "fixtures": [], "completed": 0, "upcoming": 0})
        if group["source"] != info["source"]:
            group["source"] = "mixed"
            group["label"] = f"Calendar group {group['value']}"
        group["fixtures"].append(fixture)
        group["completed" if fixture.get("is_completed") else "upcoming"] += 1
    return sorted(groups.values(), key=lambda group: (group["order"], group["label"]))


def phase_standings(fixtures, format_info, population):
    has_table = format_info.get("hasTable")
    if not has_table:
        result = reconstruct_standings([])
        result["coverage"]["status"] = "not_applicable"
        return result
    if format_info["type"] == "hybrid" and format_info.get("leaguePhaseGroups"):
        phase = set(format_info["leaguePhaseGroups"])
        fixtures = [fixture for fixture in fixtures if as_int(fixture.get("match_group_id")) in phase]
    return reconstruct_standings(fixtures, participant_population=population)


def _competition(conn, cut, competition_id):
    value = conn.execute("""SELECT competition_object_id,static_competition_id,competition_name
        FROM competition_states WHERE snapshot_id=? AND competition_object_id=?""",
        (cut["id"], competition_id)).fetchone()
    if value is None:
        raise QueryError("competition_unavailable")
    return dict(value)


def _competition_fixtures(conn, cut, competition_id):
    rows = conn.execute("""SELECT o.fixture_id,o.date,o.is_completed,o.home_team_name,o.away_team_name,
        o.home_score,o.away_score,o.result_source,o.raw_json,f.home_team_ea_id,f.away_team_ea_id
        FROM current_fixture_observations o JOIN fixtures f ON f.id=o.fixture_id AND f.career_id=?
        WHERE o.snapshot_id=? AND f.competition_object_id=? ORDER BY o.date,o.time,o.fixture_key,f.id""",
        (cut["career_id"], cut["id"], competition_id))
    fixtures = list(map(dict, rows))
    for fixture in fixtures:
        raw = parse_raw(fixture["raw_json"])
        fixture["match_group_id"] = as_int(raw.get("match_group_id")) if isinstance(raw, dict) else None
        if fixture.get("is_completed") and (not fixture.get("date") or fixture["date"] > cut["career_date"]):
            fixture.update(is_completed=None, home_score=None, away_score=None, result_source=None)
    return fixtures


def _recorded_league_id(conn, competition):
    name = competition_name_key(competition["competition_name"] or "")
    matches = [row["ea_league_id"] for row in conn.execute("SELECT ea_league_id,league_name FROM reference_leagues")
               if name and competition_name_key(row["league_name"]) == name]
    if len(matches) == 1:
        return matches[0]
    # A reused static ID does not establish the population of a renamed event.
    return None


def competition_context(conn, cut, args, offset, size):
    competition_id = args.get("competition_id")
    rows = conn.execute("""SELECT competition_object_id,static_competition_id,competition_name
        FROM competition_states WHERE snapshot_id=?
        AND competition_object_id=coalesce(?,competition_object_id)
        ORDER BY competition_object_id LIMIT ? OFFSET ?""", (cut["id"], competition_id, size + 1, offset))

    def project(row):
        value = dict(row)
        if competition_id is not None:
            stages = conn.execute("""SELECT team_ea_id,stage_id,has_team_won FROM competition_progress_states
                WHERE snapshot_id=? AND competition_object_id=? AND team_ea_id=?
                ORDER BY stage_id,artificial_key""", (cut["id"], competition_id, cut["managed_team_ea_id"]))
            value["observed_stages"] = [dict(stage) for stage in capped(stages)]
        return fact(row["competition_object_id"], value, "competition.context", snapshot(cut))

    return page(rows, project, size), {}, ["stage_observations_for_managed_team_only"]


def competition_performance(conn, cut, args, offset, size):
    competition_id = args.get("competition_id")
    if competition_id is None:
        raise QueryError("invalid_arguments")
    items, quality, warnings = team_performance(conn, cut, args, offset, size)
    if items:
        items[0]["value"]["competition_id"] = competition_id
    return items, quality, warnings


def competition_standings(conn, cut, args, offset, size):
    league_id, competition_id = args.get("league_id"), args.get("competition_id")
    if (league_id is None) == (competition_id is None):
        raise QueryError("invalid_arguments")
    if league_id is not None:
        rows = conn.execute("""SELECT l.team_ea_id team_id,t.team_name,l.current_table_position position,
            l.points,l.matches_played,l.home_wins,l.away_wins,l.home_draws,l.away_draws,l.home_losses,l.away_losses
            FROM team_league_states l LEFT JOIN team_states t
            ON t.snapshot_id=l.snapshot_id AND t.ea_team_id=l.team_ea_id
            WHERE l.snapshot_id=? AND l.league_ea_id=? AND l.current_table_position>0
            ORDER BY l.current_table_position,l.team_ea_id LIMIT ? OFFSET ?""", (cut["id"], league_id, size + 1, offset))
        items = page(rows, lambda row: fact(row["team_id"], dict(row), "league.recorded_standings", snapshot(cut)), size)
        return items, {}, ["captured_population_only", "league_id_is_not_competition_object_id"]
    competition = _competition(conn, cut, args["competition_id"])
    fixtures = _competition_fixtures(conn, cut, args["competition_id"])
    league_id = _recorded_league_id(conn, competition)
    format_info = competition_format_info(fixtures, name=competition["competition_name"] or "",
                                          static_is_league=league_id is not None)
    population = captured_league_population(conn, cut["id"], league_id if format_info["type"] == "league" else None)
    result = phase_standings(fixtures, format_info, population)
    items = page(iter(result["rows"][offset:]), lambda row: fact(row["team_id"], row,
        "competition.reconstructed_standings", snapshot(cut), kind="deterministic_calculation"), size)
    quality = {**competition, "league_id": league_id, "format": format_info, "coverage": result["coverage"]}
    return items, quality, ["standings_reconstructed_from_cut_fixture_results"]


def competition_groups(conn, cut, args, offset, size):
    competition = _competition(conn, cut, args["competition_id"])
    groups = fixture_groups(_competition_fixtures(conn, cut, args["competition_id"]))

    def project(group):
        fixtures = group["fixtures"]
        value = {key: group[key] for key in ("key", "label", "order", "source", "value")}
        value["completed"] = sum(fixture.get("is_completed") == 1 for fixture in fixtures)
        value["upcoming"] = sum(fixture.get("is_completed") == 0 for fixture in fixtures)
        value["unknown"] = len(fixtures) - value["completed"] - value["upcoming"]
        value["fixture_ids"] = [fixture["fixture_id"] for fixture in fixtures]
        return fact(group["key"], value, "competition.calendar_group", snapshot(cut), kind="deterministic_calculation")

    return page(iter(groups[offset:]), project, size), {**competition, "groups": len(groups)}, []


def competition_rankings(conn, cut, args, offset, size):
    competition = _competition(conn, cut, args["competition_id"])
    metric, team = args.get("metric", "goals"), args.get("team_id")
    if metric not in {"goals", "assists", "average_rating"}:
        raise QueryError("invalid_arguments")
    rows = list(conn.execute("""SELECT player_ea_id,represented_team_ea_id,display_name,represented_team_name,
        appearances,average_rating,goals,assists,clean_sheets,stats_origin FROM current_season_stat_states
        WHERE snapshot_id=? AND competition_object_id=? AND represented_team_ea_id>=1
        AND (? IS NULL OR represented_team_ea_id=?)
        ORDER BY player_ea_id,represented_team_ea_id LIMIT 3001""",
        (cut["id"], args["competition_id"], team, team)))
    if len(rows) > 3_000:
        raise QueryError("budget_exceeded")
    observed = aggregate_competition_players(map(dict, rows))
    hub = any(row["stats_origin"] == "fc26_hub" for row in rows)
    scorers, assists, ratings, minimum = competition_leaders(observed, hub_overlay=hub, limit=None)
    records = {"goals": scorers, "assists": assists, "average_rating": ratings}[metric]

    def project(entry):
        rank, row = entry
        value = {"rank": rank, "player_id": row["player_ea_id"], "display_name": row["display_name"],
                 "metric": metric, "value": row[metric], "appearances": row["appearances"],
                 "rated_appearances": row["ratedAppearances"], "represented_teams": row["representedTeams"]}
        source = snapshot(cut) | {"kind": "current_season_statistics"} if hub else snapshot(cut)
        return fact(row["player_ea_id"], value, "competition.snapshot_leader", source,
                    kind="deterministic_calculation", unit="match_rating" if metric == "average_rating" else "count")

    quality = {**competition, "observed_players": len(observed), "ranked_players": len(records),
               "minimum_rated_appearances": minimum}
    return page(enumerate(records[offset:], offset + 1), project, size), quality, ["captured_population_only"]
