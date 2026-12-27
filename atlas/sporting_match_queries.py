"""Snapshot-scoped read models for the desktop and Sports MCP match queries."""
from .commission import _briefing_facts, _prepare_fixture_briefing
from .fc26_save_possession import snapshot_save_possession
from .match_stats import detailed_match_teams, linked_match_export
from .metric_evidence import possession_summary, saved_possession_pct
from .rotation_analysis import initial_starters
from .server_utils import parse_raw
from .sporting_query_facts import QueryError, capped, fact, numeric, page, period, snapshot


FIXTURES = """SELECT f.id fixture_id,f.home_team_ea_id,f.away_team_ea_id,f.competition_object_id,
    o.date,o.time,o.competition_name,o.home_team_name,o.away_team_name,o.is_completed,o.managed_team_involved
    FROM fixture_observations o JOIN fixtures f ON f.id=o.fixture_id AND f.career_id=?
    WHERE o.snapshot_id=?"""


RESULT_FIELDS = """o.fixture_id,o.date,o.is_completed,o.home_score,o.away_score,o.home_penalties,
    o.away_penalties,o.result_source,o.home_team_name,o.away_team_name,
    h.capture_id hub_capture_id,h.home_penalties hub_home_penalties,h.away_penalties hub_away_penalties"""
RESULT_SCOPE = """FROM current_fixture_observations o
    JOIN fixtures f ON f.id=o.fixture_id AND f.career_id=?
    LEFT JOIN hub_match_results h USING(snapshot_id,fixture_id) WHERE o.snapshot_id=?"""
FIXTURE_STATES = ("completed", "scheduled", "unknown")


def fixture_results(conn, cut, fixture_id=None):
    query = f"SELECT {RESULT_FIELDS} {RESULT_SCOPE}"
    params = (cut["career_id"], cut["id"])
    if fixture_id is not None:
        return conn.execute(query + " AND o.fixture_id=?", (*params, fixture_id))
    return conn.execute(query + """ AND o.managed_team_involved=1 AND o.is_completed=1
                                  AND o.date>'' AND o.date<=?
                                  ORDER BY o.date DESC,o.time DESC,o.fixture_id DESC""",
                        (*params, cut["career_date"]))


def observed_result(cut, observation):
    score = dict(observation)
    fixture_id = score.pop("fixture_id")
    capture = score.pop("hub_capture_id")
    from_hub = score.pop("result_source") == "fc26_hub"
    # Keep penalties from the same provenance as the score. The calendar
    # view can coalesce missing Hub shootout scores from the snapshot.
    penalties = score.pop("hub_home_penalties"), score.pop("hub_away_penalties")
    source = snapshot(cut)
    if from_hub:
        score["home_penalties"], score["away_penalties"] = penalties
        source = {"kind": "hub_result", "snapshot_id": cut["id"], "fixture_id": fixture_id, "capture_id": capture}
    complete = score["is_completed"] == 1 and score["home_score"] is not None and score["away_score"] is not None
    if not complete:
        for field in ("home_score", "away_score", "home_penalties", "away_penalties"):
            score[field] = None
    return score, source, complete


def fixture_rows(conn, cut, args, *, completed=False, team=None):
    first, ceiling = period(args, cut)
    return conn.execute(FIXTURES + """ AND o.date BETWEEN ? AND ?
        AND (? IS NULL OR ? IN (f.home_team_ea_id,f.away_team_ea_id))
        AND f.competition_object_id IS coalesce(?,f.competition_object_id)
        AND (NOT ? OR o.is_completed=1)
        ORDER BY o.date,o.time,f.id""",
        (cut["career_id"], cut["id"], first, ceiling, team, team, args.get("competition_id"), completed))


def result_item(conn, cut, row):
    data = row if "hub_capture_id" in row.keys() else fixture_results(conn, cut, row["fixture_id"]).fetchone()
    score, source, complete = observed_result(cut, data)
    value = {field: row[field] for field in ("fixture_id", "home_team_ea_id", "away_team_ea_id",
             "competition_object_id", "date", "time", "competition_name", "home_team_name",
             "away_team_name", "is_completed", "managed_team_involved")}
    value.update(score)
    value["fixture_state"] = ("completed" if value["is_completed"] == 1 else "scheduled"
                              if value["is_completed"] == 0 else "unknown")
    if not value["date"] or value["date"] > cut["career_date"]:
        for key in ("home_score", "away_score", "home_penalties", "away_penalties", "is_completed"):
            value[key] = None
        source, complete = snapshot(cut), False
        value["fixture_state"] = "scheduled" if value["date"] else "unknown"
    return fact(row["fixture_id"], value, "fixture.result", source,
                unit="goal", coverage="available" if complete else "absent", denominator={"fixtures": 1})


def matches(conn, cut, args, offset, size):
    team = args.get("team_id")
    state = args.get("fixture_state")
    first, last = period({"through_date": "9999-12-31", **args}, cut, schedule=True)
    include_undated = not {"from_date", "through_date"}.intersection(args)
    rows = conn.execute(f"""SELECT {RESULT_FIELDS}, f.home_team_ea_id,f.away_team_ea_id,
        f.competition_object_id,o.time,o.competition_name,o.managed_team_involved {RESULT_SCOPE}
        AND ((? AND nullif(o.date,'') IS NULL) OR nullif(o.date,'') BETWEEN ? AND ?)
        AND (? IS NULL OR ? IN (f.home_team_ea_id,f.away_team_ea_id))
        AND f.competition_object_id IS coalesce(?,f.competition_object_id)
        AND (? IS NULL OR ? = CASE WHEN nullif(o.date,'') IS NULL THEN 'unknown'
            WHEN o.date>? THEN 'scheduled' WHEN o.is_completed=1 THEN 'completed'
            WHEN o.is_completed=0 THEN 'scheduled' ELSE 'unknown' END)
        ORDER BY o.date,o.time,f.id LIMIT ? OFFSET ?""",
        (cut["career_id"], cut["id"], include_undated, first, last, team, team, args.get("competition_id"),
         state, state, cut["career_date"], size + 1, offset))
    return page(rows, lambda row: result_item(conn, cut, row), size), {}, []


def fixture(conn, cut, fixture_id):
    row = conn.execute(FIXTURES + " AND f.id=?", (cut["career_id"], cut["id"], fixture_id)).fetchone()
    if row is None:
        raise QueryError("entity_not_found")
    return row


def match_details(conn, cut, args, offset, size):
    row = fixture(conn, cut, args["fixture_id"])
    result = result_item(conn, cut, row)
    export = match_export(conn, cut, result)
    return [result], {"statistics_status": ("unavailable" if export is None else
                                            "partial" if export["export_status"] == "partial_save_recovery"
                                            else "available")}, []


def match_export(conn, cut, row, *, include_partial=True):
    if row["coverage"] != "available" or not row["value"]["date"] or row["value"]["date"] > cut["career_date"]:
        return None
    source = row["source"]
    from_hub = source["kind"] == "hub_result"
    return linked_match_export(
        conn, row["value"]["fixture_id"], career_id=cut["career_id"],
        season_index=cut["season_index"], as_of_import_sequence=cut["import_sequence"],
        include_partial_recovery=include_partial, confirmed_only=not from_hub,
        hub_capture_id=source.get("capture_id") if from_hub else None,
        snapshot_cut=(cut["id"], cut["career_date"]),
    )


def export_source(export):
    return {"kind": "match_export", "export_id": export["id"], "snapshot_id": export["snapshot_id"],
            "content_sha256": export["content_hash"], "linkage_method": export["linkage_method"]}


MATCH_FIELDS = ("minutes_played", "game_rating", "goals", "npk_goals", "pk_goals", "assists", "shots",
                "passes", "passes_completed", "npk_expected_goals", "expected_assists", "xg", "shots_on_target",
                "key_passes", "tackles", "interceptions", "own_goals", "yellow_card_events", "red_dismissals",
                "blocks", "clearances", "defense_duels_won", "defense_duels_attempted", "possession_won",
                "possession_lost", "saves", "shots_against", "goals_conceded")


def metrics(stats, *, partial=False, participant=True):
    fields = ("shots", "passes", "xg") if partial else tuple(field for field in MATCH_FIELDS if field != "xg")
    if not participant:
        fields = tuple(field for field in fields if field not in {"minutes_played", "game_rating"})
    return {field: number for field in fields if (number := numeric(stats.get(field))) is not None}


def match_statistics(conn, cut, args, offset, size):
    row = fixture(conn, cut, args["fixture_id"])
    if args.get("section") == "report":
        if "player_id" in args:
            raise QueryError("invalid_arguments")
        if not row["managed_team_involved"]:
            raise QueryError("scope_denied")
        result = result_item(conn, cut, row)
        export = match_export(conn, cut, result, include_partial=False)
        if export is None:
            return [], {"unavailable": True}, ["no_complete_managed_matchstats"]
        return match_report(conn, cut, export, args["fixture_id"], offset, size)
    export = match_export(conn, cut, result_item(conn, cut, row))
    if export is None:
        return [], {"unavailable": True}, ["no_eligible_matchstats"]
    partial = export["export_status"] == "partial_save_recovery"
    source = export_source(export)
    coverage = "partial" if partial else "available"
    if args.get("section", "teams") == "teams":
        teams = detailed_match_teams(conn, export["id"], partial_recovery=partial)
        items = [fact(t["teamIndex"], {"team_id": t["teamEaId"],
                      "metrics": metrics(t["stats"], partial=partial, participant=False)},
                      "team.matchstats", source, coverage=coverage) for t in teams]
        return items[offset:offset + size + 1], {"unavailable": not items, "teams": len(items)}, []
    if partial:
        return [], {"unavailable": True}, ["partial_export_has_no_complete_participant_population"]
    rows = conn.execute("""SELECT player_ea_id,team_index,minutes_played,game_rating,stats_json
        FROM match_player_detailed_stats WHERE export_id=? AND player_ea_id=coalesce(?,player_ea_id)
        ORDER BY team_index,player_ea_id LIMIT ? OFFSET ?""",
        (export["id"], args.get("player_id"), size + 1, offset))

    def participant(row):
        overrides = {key: row[key] for key in ("minutes_played", "game_rating") if row[key] is not None}
        stats = metrics(parse_raw(row["stats_json"]) | overrides)
        return fact(f'{row["team_index"]}:{row["player_ea_id"]}',
                    {"player_id": row["player_ea_id"], "team_index": row["team_index"], "metrics": stats},
                    "player.matchstats", source)

    return page(rows, participant, size), {}, []


def match_report(conn, cut, export, fixture_id, offset, size):
    briefing = _prepare_fixture_briefing(conn, cut, fixture_id, completed_match=True, scoped_export=export)
    context, _, _ = _briefing_facts(conn, cut["career_id"], cut["id"], "match", fixture_id, None,
                                   "pt-BR", prepared_fixture=briefing)
    facts = {entry["id"]: entry for entry in context["facts"]}
    if facts.get("match_evidence", {}).get("value", {}).get("source", {}).get("exportId") != export["id"]:
        raise QueryError("revision_changed")
    lineups = {}
    for side in (0, 1):
        lineups[side] = initial_starters(conn.execute(
            "SELECT player_ea_id,stats_json FROM match_player_detailed_stats WHERE export_id=? AND team_index=?",
            (export["id"], side)))
    rows = []
    for key in ("pre_match_competitive_context", "opponent_history", "matchstats", "goalkeeper_evidence",
                "match_comparisons", "match_players"):
        if key not in facts:
            continue
        entry = facts[key]
        value = entry["value"]
        if key == "match_players":
            players = []
            for player in value:
                starters = lineups.get(player["team_index"])
                stats = {k: v for k, v in player["stats"].items() if k in (
                    "goals_derived", "assists", "shots", "key_passes", "interceptions", "tackles", "saves")}
                players.append({k: player[k] for k in ("player_ea_id", "name", "team_side", "registered_position",
                                                       "observed_position", "observed_position_source", "minutes",
                                                       "rating")} | stats | {
                    "starter": player["player_ea_id"] in starters if starters else None})
            value = players
        source = snapshot(cut) | {"reader": "commission._briefing_facts", "report_version": context["report_version"],
                                  "export": export_source(export), "basis": entry["source"]}
        rows.append(fact(key, value, "match.report." + key, source, kind="deterministic_calculation"))
    return rows[offset:offset + size + 1], {}, ["no_event_timing_or_spatial_inference"]


def compare_matches(conn, cut, args, offset, size):
    if args["fixture_id"] == args["other_fixture_id"]:
        raise QueryError("invalid_arguments")
    output = []
    for key in ("fixture_id", "other_fixture_id"):
        row = fixture(conn, cut, args[key])
        if not row["date"] or row["date"] > cut["career_date"]:
            raise QueryError("cut_unavailable")
        score = result_item(conn, cut, row)
        export = match_export(conn, cut, score, include_partial=False)
        teams = [] if export is None else detailed_match_teams(conn, export["id"])
        output.append(fact(row["fixture_id"], {"fixture": score["value"],
                           "teams": [{"team_id": team["teamEaId"], "metrics": metrics(team["stats"], participant=False)}
                                     for team in teams]},
                           "fixture.comparable_observations",
                           {"kind": "fixture_sources", "result": score["source"],
                            "matchstats": export_source(export) if export else None},
                           coverage="available" if teams else "partial"))
    return output, {}, ["align_team_side_metric_and_denominator_before_comparing"]


def tactics(conn, cut, args, offset, size):
    subject = args.get("team_id", cut["managed_team_ea_id"])
    if subject is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    if args.get("fixture_id") is not None:
        first, last = period(args, cut)
        row = fixture(conn, cut, args["fixture_id"])
        competition = args.get("competition_id")
        eligible = (row["date"] and first <= row["date"] <= last and row["is_completed"] == 1
                    and subject in (row["home_team_ea_id"], row["away_team_ea_id"])
                    and (competition is None or competition == row["competition_object_id"]))
        fixtures = [row] if eligible else []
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
