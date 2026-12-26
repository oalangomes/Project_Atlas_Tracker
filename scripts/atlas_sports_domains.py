"""Read-only competition, tactical and advanced projections for Sports MCP."""
from atlas import sporting_competition_reads as competition_reads
from atlas.competition_leaders import aggregate_competition_players, competition_leaders
from atlas.server_query_management import (observed_loans, observed_transfer_history, observed_youth,
                                           recorded_contract, squad_wage_coverage)

from atlas.sporting_match_queries import tactics as read_tactics
from scripts.atlas_sports_readers import QueryError, fact, snapshot


def standings(legacy, conn, cut, args, offset, size):
    return competition_reads.competition_standings(conn, cut, args, offset, size)


def competition_context(legacy, conn, cut, args, offset, size):
    if args.get("section") == "groups":
        if "competition_id" not in args:
            raise QueryError("invalid_arguments")
        return competition_reads.competition_groups(conn, cut, args, offset, size)
    return competition_reads.competition_context(conn, cut, args, offset, size)


def competition_performance(legacy, conn, cut, args, offset, size):
    return competition_reads.competition_performance(conn, cut, args, offset, size)


def rankings(legacy, conn, cut, args, offset, size):
    if args.get("section") == "full":
        return competition_reads.competition_rankings(conn, cut, args, offset, size)
    sql = """SELECT player_ea_id,represented_team_ea_id,display_name,represented_team_name,appearances,
        average_rating,goals,assists,clean_sheets FROM season_stat_states
        WHERE snapshot_id=? AND competition_object_id=? AND represented_team_ea_id>=1
        AND (? IS NULL OR represented_team_ea_id=?)
        ORDER BY player_ea_id,represented_team_ea_id LIMIT 3001"""
    rows = list(conn.execute(sql, (cut["id"], args["competition_id"], args.get("team_id"), args.get("team_id"))))
    if len(rows) > 3_000:
        raise QueryError("budget_exceeded")
    observed = aggregate_competition_players([dict(row) for row in rows])
    scorers, assists, ratings, minimum = competition_leaders(observed)
    metric = args.get("metric", "goals")
    records = {"goals": scorers, "assists": assists, "average_rating": ratings}[metric]
    items = [fact(r["player_ea_id"], {"rank": rank, "player_id": r["player_ea_id"],
                                    "display_name": r["display_name"], "metric": metric, "value": r[metric],
                                    "appearances": r.get("appearances"), "rated_appearances": r["ratedAppearances"],
                                    "represented_teams": r["representedTeams"]},
                  "competition.snapshot_leader", snapshot(cut), kind="deterministic_calculation",
                  unit="match_rating" if metric == "average_rating" else "count")
             for rank, r in enumerate(records[offset:offset + size + 1], offset + 1)]
    return items, {"observed_players": len(observed), "minimum_rated_appearances": minimum}, [
        "captured_population_only", "snapshot_counters_without_live_overlay"]


def tactics(legacy, conn, cut, args, offset, size):
    return read_tactics(conn, cut, args, offset, size)


def transfer_history(legacy, conn, cut, args, offset, size):
    return observed_transfer_history(conn, cut, args, offset, size)


def youth(legacy, conn, cut, args, offset, size):
    return observed_youth(conn, cut, args, offset, size)


def loans(legacy, conn, cut, args, offset, size):
    return observed_loans(conn, cut, args, offset, size)


def contracts(legacy, conn, cut, args, offset, size):
    return recorded_contract(conn, cut, args, offset, size)


def squad_finance(legacy, conn, cut, args, offset, size):
    return squad_wage_coverage(conn, cut, args, offset, size)
