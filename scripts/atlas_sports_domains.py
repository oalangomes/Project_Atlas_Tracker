"""Read-only competition, tactical and advanced projections for Sports MCP."""
from atlas.competition_leaders import aggregate_competition_players, competition_leaders
from atlas.fc26_save_possession import snapshot_save_possession
from atlas.metric_evidence import possession_summary, saved_possession_pct
from atlas.player_attributes import recorded_attributes
from atlas.server_utils import age_on_date, parse_raw

from scripts.atlas_sports_readers import (QueryError, capped, fact, fixture, fixture_rows, identity_for,
                                        page, period, profile_row, snapshot, team_performance)


def standings(legacy, conn, cut, args, offset, size):
    rows = conn.execute("""SELECT l.team_ea_id team_id,t.team_name,l.current_table_position position,
        l.points,l.matches_played,l.home_wins,l.away_wins,l.home_draws,l.away_draws,l.home_losses,l.away_losses
        FROM team_league_states l LEFT JOIN team_states t
        ON t.snapshot_id=l.snapshot_id AND t.ea_team_id=l.team_ea_id
        WHERE l.snapshot_id=? AND l.league_ea_id=? AND l.current_table_position>0
        ORDER BY l.current_table_position,l.team_ea_id LIMIT ? OFFSET ?""",
        (cut["id"], args["league_id"], size + 1, offset))
    items = page(rows, lambda row: fact(row["team_id"], dict(row), "league.recorded_standings", snapshot(cut)), size)
    return items, {}, ["captured_population_only", "league_id_is_not_competition_object_id"]


def competition_context(legacy, conn, cut, args, offset, size):
    rows = conn.execute("""SELECT competition_object_id,static_competition_id,competition_name
        FROM competition_states WHERE snapshot_id=?
        AND competition_object_id=coalesce(?,competition_object_id)
        ORDER BY competition_object_id LIMIT ? OFFSET ?""",
        (cut["id"], args.get("competition_id"), size + 1, offset))

    def project(row):
        value = dict(row)
        if args.get("competition_id") is not None:
            value["observed_stages"] = [dict(stage) for stage in capped(conn.execute("""
                SELECT team_ea_id,stage_id,has_team_won FROM competition_progress_states
                WHERE snapshot_id=? AND competition_object_id=? AND team_ea_id=?
                ORDER BY stage_id,artificial_key""",
                (cut["id"], row["competition_object_id"], cut["managed_team_ea_id"])))]
        return fact(row["competition_object_id"], value, "competition.context", snapshot(cut))

    return page(rows, project, size), {}, ["stage_observations_for_managed_team_only"]


def competition_performance(legacy, conn, cut, args, offset, size):
    items, quality, warnings = team_performance(legacy, conn, cut, args, offset, size)
    if items:
        items[0]["value"]["competition_id"] = args["competition_id"]
    return items, quality, warnings


def rankings(legacy, conn, cut, args, offset, size):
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
             for rank, r in enumerate(records, 1)]
    return items, {"observed_players": len(observed), "minimum_rated_appearances": minimum}, [
        "captured_population_only", "snapshot_counters_without_live_overlay"]


def tactics(legacy, conn, cut, args, offset, size):
    subject = args.get("team_id", cut["managed_team_ea_id"])
    if subject is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    if args.get("fixture_id") is not None:
        r = fixture(conn, cut, args["fixture_id"])
        fixtures = [r] if r["date"] and r["date"] <= cut["career_date"] and r["is_completed"] == 1 else []
    else:
        fixtures = capped(fixture_rows(conn, cut, args, completed=True, team=subject))
    if not fixtures:
        return [], {"eligible_fixtures": 0}, []
    possession = snapshot_save_possession(conn, cut, args.get("fixture_id"))
    allowed = {row[0] for row in conn.execute("""SELECT id FROM snapshots WHERE career_id=? AND season_index=?
        AND (import_sequence,id)<=(?,?) AND career_date<=?""",
        (cut["career_id"], cut["season_index"], cut["import_sequence"], cut["id"], cut["career_date"]))}
    possession = {key: value for key, value in possession.items() if value["sourceSnapshotId"] in allowed}
    measures = [saved_possession_pct(possession.get(row["fixture_id"]), subject) for row in fixtures]
    detail = possession_summary(measures)
    sources = []
    for row, value in zip(fixtures, measures, strict=True):
        if value is not None:
            record = possession[row["fixture_id"]]
            sources.append({"fixture_id": row["fixture_id"], "snapshot_id": record["sourceSnapshotId"],
                            "content_sha256": record["mxifSha256"]})
    quality = {"eligible_fixtures": len(fixtures), "observed_fixtures": detail["coveredMatches"]}
    item = fact("possession", {"team_id": subject, **detail}, "team.possession_mean",
                {"kind": "career_file_observations", "sources": sources}, kind="deterministic_calculation",
                unit="percent", denominator=quality,
                coverage="available" if len(sources) == len(fixtures) else "partial")
    return [item], quality | {"unavailable": not sources}, ["possession_does_not_measure_pressing_or_shape"]


def transfer_history(legacy, conn, cut, args, offset, size):
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    first, last = period(args, cut)
    raw = capped(conn.execute("""SELECT e.public_id,e.event_type,e.from_team_ea_id,e.to_team_ea_id,
        e.detected_date,e.effective_date,e.effective_date_earliest,e.effective_date_latest,e.source,e.confidence,
        s.id source_snapshot_id,s.content_hash
        FROM transfer_market_events e JOIN snapshots s ON s.id=CAST(coalesce(
            json_extract(e.facts_json,'$.snapshot_id'),json_extract(e.facts_json,'$.transfer_snapshot_id')) AS INTEGER)
        LEFT JOIN snapshots t ON t.id=CAST(json_extract(e.facts_json,'$.transfer_snapshot_id') AS INTEGER)
        WHERE e.player_ea_id=? AND e.career_id=? AND s.career_id=e.career_id
        AND (t.id IS NULL OR (t.career_id=e.career_id AND (t.import_sequence,t.id)<=(s.import_sequence,s.id)))
        AND (s.import_sequence,s.id)<=(?,?) AND s.career_date<=? AND e.detected_date BETWEEN ? AND ?
        AND (e.effective_date IS NULL OR e.effective_date<=?)
        ORDER BY e.detected_date DESC,e.id DESC""",
        (player, cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"], first, last, last)))
    rows = [r for r in raw if identity.includes(r["source_snapshot_id"])]

    def event(row):
        values = {k: row[k] for k in row.keys() if k not in {"source_snapshot_id", "content_hash"}}
        return fact(row["public_id"], values | {"player_id": player, "identity": identity.public()},
                    "player.transfer_event",
                    {"kind": "transfer_event", "public_id": row["public_id"], "snapshot_id": row["source_snapshot_id"],
                     "content_sha256": row["content_hash"]},
                    kind="observed" if row["source"] == "fc26_save_transfer_fee" else "inference")

    return page(iter(rows[offset:]), event, size), {"dated_events_with_snapshot": len(rows)}, [
        "events_without_a_verifiable_source_snapshot_are_excluded", "fee_fields_not_included"]


def youth(legacy, conn, cut, args, offset, size):
    rows = conn.execute("""SELECT player_ea_id player_id,display_name,overall,potential,primary_position,raw_json
        FROM youth_player_states WHERE snapshot_id=? AND player_ea_id=coalesce(?,player_ea_id)
        ORDER BY player_ea_id LIMIT ? OFFSET ?""", (cut["id"], args.get("player_id"), size + 1, offset))

    def project(row):
        value = dict(row)
        raw = parse_raw(value.pop("raw_json"))
        value["age"] = age_on_date(raw.get("birthdate_raw"), cut["career_date"])
        if args.get("section") == "attributes":
            value["attributes"] = recorded_attributes(raw)
        if "player_id" in args:
            value["identity"] = identity_for(conn, cut, row["player_id"]).public()
        return fact(row["player_id"], value, "academy.registration", snapshot(cut))

    return page(rows, project, size), {}, ["academy_observation_does_not_prove_promotion_or_future_quality"]


def contracts(legacy, conn, cut, args, offset, size):
    player = args["player_id"]
    profile = profile_row(conn, cut, player)
    identity = identity_for(conn, cut, player)
    contract = conn.execute("""SELECT c.team_ea_id team_id,c.wage,c.duration_months,c.contract_status,p.contract_valid_until
        FROM contract_states c JOIN player_states p ON p.snapshot_id=c.snapshot_id AND p.ea_player_id=c.player_ea_id
        AND p.team_ea_id=c.team_ea_id WHERE c.snapshot_id=? AND c.player_ea_id=?""", (cut["id"], player)).fetchone()
    if contract is None:
        return [], {"unavailable": True}, ["contract_observation_unavailable"]
    values = dict(contract) | {"player_id": player, "display_name": profile["display_name"], "identity": identity.public()}
    return [fact(player, values, "player.recorded_contract", snapshot(cut))], {}, [
        "wage_is_the_recorded_field_currency_and_periodicity_not_asserted", "market_value_not_inferred"]


def squad_finance(legacy, conn, cut, args, offset, size):
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    row = conn.execute("""SELECT count(*) eligible,count(c.wage) known
        FROM roster_states r LEFT JOIN contract_states c ON r.snapshot_id=c.snapshot_id
        AND r.player_ea_id=c.player_ea_id AND r.team_ea_id=c.team_ea_id
        WHERE r.snapshot_id=? AND r.team_ea_id=?""", (cut["id"], team)).fetchone()
    quality = {"registered_players": row["eligible"], "observed_wages": row["known"]}
    if not row["eligible"]:
        return [], quality, []
    return [fact(team, {"team_id": team, "wage_total": None, "currency": None, "periodicity": None, **quality},
                 "squad.wage_coverage", snapshot(cut), kind="deterministic_calculation", denominator=quality,
                 coverage="partial")], quality, ["currency_and_periodicity_not_verified_for_aggregation"]
