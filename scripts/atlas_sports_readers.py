"""Bounded projections of the Atlas logical readers for Sports MCP v2."""
from collections import Counter
from datetime import date, timedelta
from itertools import chain, islice
from math import isfinite

from atlas.commission import _briefing_facts, _commission_metrics, _weighted_rating
from atlas.defense_context import defense_context
from atlas.fc26_save_career_setup import snapshot_save_career_setup, squad_save_tactics
from atlas.goalkeeper_metrics import contexts_for_exports, summarize_keeper_matches
from atlas.match_stats import aggregate_detailed_stats, detailed_match_teams, linked_match_export
from atlas.monthly_reports import build_season_report
from atlas.player_attributes import recorded_attributes
from atlas.player_identity import compatible_player_record, player_identities
from atlas.positions import (MODEL_ID as FIT_MODEL, SQUAD_POSITION_POOLS, player_position_fit, squad_pool_profiles,
                             trusted_actual_position)
from atlas.report_player_statistics import player_statistics
from atlas.rotation_analysis import initial_starters
from atlas.server_utils import age_on_date, as_int, parse_raw
from atlas.youth_trajectory import academy_journey


MAX_SAMPLE = 500


class QueryError(ValueError):
    pass


def period(args, cut, prefix="", *, schedule=False):
    first, last = args.get(prefix + "from_date"), args.get(prefix + "through_date", cut["career_date"])
    try:
        for value in (first, last):
            if value is not None and date.fromisoformat(value).isoformat() != value:
                raise ValueError
    except ValueError:
        raise QueryError("invalid_period") from None
    if (not schedule and last > cut["career_date"]) or (first and first > last):
        raise QueryError("invalid_period")
    return first or "", last


def capped(cursor):
    rows = list(islice(cursor, MAX_SAMPLE + 1))
    if len(rows) > MAX_SAMPLE:
        raise QueryError("budget_exceeded")
    return rows


def fact(key, value, metric, source, *, kind="observed", unit=None, coverage="available", denominator=None):
    return {"item_id": str(key), "value": value, "metric_id": metric, "metric_version": 1,
            "value_kind": kind, "unit": unit, "coverage": coverage, "denominator": denominator, "source": source}


def snapshot(cut):
    return {"kind": "snapshot", "snapshot_id": cut["id"], "content_sha256": cut["content_hash"]}


def page(rows, project, size):
    return [project(row) for row in islice(rows, size + 1)]


def career_context(legacy, conn, cut, args, offset, size):
    value = dict(conn.execute("SELECT public_id,display_name,initial_team_ea_id,initial_team_name FROM careers "
                              "WHERE id=?", (cut["career_id"],)).fetchone())
    value.update({k: cut[k] for k in ("career_date", "managed_team_ea_id", "managed_team_name",
                                     "managed_completed_fixture_count")})
    versions = conn.execute("SELECT schema_version,exporter_version FROM snapshots WHERE id=?", (cut["id"],)).fetchone()
    value.update(dict(versions))
    return [fact("career", value, "career.context", snapshot(cut))], {}, []


def snapshots(legacy, conn, cut, args, offset, size):
    first, last = period(args, cut)
    rows = conn.execute("""SELECT id, season_index, career_date, import_sequence, managed_team_ea_id, content_hash
        FROM snapshots WHERE career_id=? AND (import_sequence,id)<=(?,?) AND career_date BETWEEN ? AND ?
        AND season_index=coalesce(?,season_index) ORDER BY import_sequence DESC,id DESC LIMIT ? OFFSET ?""",
        (cut["career_id"], cut["import_sequence"], cut["id"], first, last, args.get("target_season"), size + 1, offset))
    return page(rows, lambda r: fact(r["id"], dict(r), "snapshot.observation", snapshot(r)), size), {}, []


FIXTURES = """SELECT f.id fixture_id,f.home_team_ea_id,f.away_team_ea_id,f.competition_object_id,
    o.date,o.time,o.competition_name,o.home_team_name,o.away_team_name,o.is_completed,o.managed_team_involved
    FROM fixture_observations o JOIN fixtures f ON f.id=o.fixture_id AND f.career_id=?
    WHERE o.snapshot_id=?"""


def fixture_rows(conn, cut, args, *, completed=False, team=None, schedule=False, bound="", extra=()):
    dates = {"through_date": "9999-12-31", **args} if schedule else args
    first, ceiling = period(dates, cut, schedule=schedule)
    return conn.execute(FIXTURES + """ AND o.date BETWEEN ? AND ?
        AND (? IS NULL OR ? IN (f.home_team_ea_id,f.away_team_ea_id))
        AND f.competition_object_id IS coalesce(?,f.competition_object_id)
        AND (NOT ? OR o.is_completed=1)
        ORDER BY o.date,o.time,f.id""" + bound,
        (cut["career_id"], cut["id"], first, ceiling, team, team, args.get("competition_id"), completed, *extra))


def result_item(legacy, conn, cut, row):
    data = legacy._fixture_results(conn, cut, row["fixture_id"]).fetchone()
    result = legacy._result_item(cut, data, item_id=str(row["fixture_id"]))
    value = dict(row) | result["value"]
    value["fixture_state"] = ("completed" if value["is_completed"] == 1 else "scheduled"
                              if value["is_completed"] == 0 else "unknown")
    if not value["date"] or value["date"] > cut["career_date"]:
        for key in ("home_score", "away_score", "home_penalties", "away_penalties", "is_completed"):
            value[key] = None
        result.update(source=snapshot(cut), coverage="absent")
        value["fixture_state"] = "scheduled" if value["date"] else "unknown"
    return fact(row["fixture_id"], value, "fixture.result", result["source"],
                unit="goal", coverage=result["coverage"], denominator={"fixtures": 1})


def matches(legacy, conn, cut, args, offset, size):
    rows = fixture_rows(conn, cut, args, team=args.get("team_id"), schedule=True, bound=" LIMIT ? OFFSET ?",
                        extra=(size + 1, offset))
    return page(rows, lambda row: result_item(legacy, conn, cut, row), size), {}, []


def fixture(conn, cut, fixture_id):
    row = conn.execute(FIXTURES + " AND f.id=?", (cut["career_id"], cut["id"], fixture_id)).fetchone()
    if row is None:
        raise QueryError("entity_not_found")
    return row


def match_details(legacy, conn, cut, args, offset, size):
    row = fixture(conn, cut, args["fixture_id"])
    result = result_item(legacy, conn, cut, row)
    export = match_export(conn, cut, result)
    return [result], {"statistics_status": ("unavailable" if export is None else
                                            "partial" if export["export_status"] == "partial_save_recovery"
                                            else "available")}, []


def match_export(conn, cut, row, *, include_partial=True):
    if row["coverage"] != "available" or not row["value"]["date"] or row["value"]["date"] > cut["career_date"]:
        return None
    source = row["source"]
    from_hub = source["kind"] == "hub_result"
    export = linked_match_export(conn, row["value"]["fixture_id"], career_id=cut["career_id"],
                                 season_index=cut["season_index"], as_of_import_sequence=cut["import_sequence"],
                                 include_partial_recovery=include_partial, confirmed_only=not from_hub,
                                 hub_capture_id=source.get("capture_id") if from_hub else None)
    if export is None:
        return None
    return export if conn.execute("""SELECT 1 FROM snapshots WHERE id=? AND career_id=?
        AND (import_sequence,id)<=(?,?) AND career_date<=?""",
        (export["snapshot_id"], cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"])).fetchone() else None


def export_source(export):
    return {"kind": "match_export", "export_id": export["id"], "snapshot_id": export["snapshot_id"],
            "content_sha256": export["content_hash"], "linkage_method": export["linkage_method"]}


MATCH_FIELDS = ("minutes_played", "game_rating", "goals", "npk_goals", "pk_goals", "assists", "shots",
                "passes", "passes_completed", "npk_expected_goals", "expected_assists", "xg", "shots_on_target",
                "key_passes", "tackles", "interceptions", "own_goals", "yellow_card_events", "red_dismissals",
                "blocks", "clearances", "defense_duels_won", "defense_duels_attempted", "possession_won",
                "possession_lost", "saves", "shots_against", "goals_conceded")
RATES = {"npk_expected_goals": "npk_xg_per90", "expected_assists": "xa_per90", "shots": "shots_per90",
         "key_passes": "key_passes_per90"}


def numeric(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def metrics(stats, *, partial=False, participant=True):
    fields = ("shots", "passes", "xg") if partial else tuple(field for field in MATCH_FIELDS if field != "xg")
    if not participant:
        fields = tuple(field for field in fields if field not in {"minutes_played", "game_rating"})
    return {field: number for field in fields if (number := numeric(stats.get(field))) is not None}


def match_statistics(legacy, conn, cut, args, offset, size):
    row = fixture(conn, cut, args["fixture_id"])
    if args.get("section") == "report":
        if "player_id" in args:
            raise QueryError("invalid_arguments")
        if not row["managed_team_involved"]:
            raise QueryError("scope_denied")
        result = result_item(legacy, conn, cut, row)
        export = match_export(conn, cut, result, include_partial=False)
        if export is None:
            return [], {"unavailable": True}, ["no_complete_managed_matchstats"]
        return match_report(conn, cut, export, args["fixture_id"], offset, size)
    export = match_export(conn, cut, result_item(legacy, conn, cut, row))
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
    context, _, _ = _briefing_facts(conn, cut["career_id"], cut["id"], "match", fixture_id, None,
                                   "pt-BR", confirmed_matchstats=True)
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


def search_players(legacy, conn, cut, args, offset, size):
    # instr performs literal matching rather than interpreting user wildcards.
    if not {"query", "team_id", "position", "minimum_potential"} & args.keys():
        raise QueryError("filter_required")
    rows = conn.execute("""SELECT ea_player_id player_id,display_name,team_ea_id team_id,primary_position,overall,potential
        FROM player_states WHERE snapshot_id=? AND instr(lower(display_name),lower(?))>0
        AND ea_player_id=coalesce(?,ea_player_id) AND team_ea_id IS coalesce(?,team_ea_id)
        AND primary_position IS coalesce(?,primary_position) AND (? IS NULL OR potential>=?)
        ORDER BY display_name COLLATE NOCASE,ea_player_id LIMIT ? OFFSET ?""",
        (cut["id"], args.get("query", ""), legacy.player, args.get("team_id"), args.get("position"),
         args.get("minimum_potential"), args.get("minimum_potential"), size + 1, offset))
    return page(rows, lambda row: fact(row["player_id"], dict(row) | {"population": "senior"},
                                      "player.search", snapshot(cut)), size), {}, ["observed_senior_registration_only"]


def profile_row(conn, cut, player):
    row = conn.execute("""SELECT ea_player_id player_id,display_name,team_ea_id team_id,team_name,
        primary_position,nationality_id,height,weight,preferred_foot_id,overall,potential,raw_json
        FROM player_states WHERE snapshot_id=? AND ea_player_id=?""", (cut["id"], player)).fetchone()
    if row is None:
        raise QueryError("entity_not_found")
    return dict(row)


def identity_for(conn, cut, player):
    identity = player_identities(conn, cut, [player]).get(player)
    if identity is None:
        raise QueryError("entity_not_found")
    return identity


def profile(legacy, conn, cut, args, offset, size):
    player = args["player_id"]
    data = profile_row(conn, cut, player)
    identity = identity_for(conn, cut, player)
    if args.get("section") == "roles":
        from atlas.server_query_entities import EntityQueryMixin

        growth = conn.execute("SELECT raw_json FROM player_growth_states WHERE snapshot_id=? AND player_ea_id=?",
                              (cut["id"], player)).fetchone()
        data.update(ea_player_id=player, team_ea_id=data["team_id"], raw=parse_raw(data.pop("raw_json")))
        analysis = EntityQueryMixin()._player_analysis(conn, cut, data, growth, {}, preserve_missing=True)
        value = {key: analysis[key] for key in ("roles", "strengths", "developmentAreas", "dataQuality")}
        value["position"] = analysis["comparisons"]["club"]["position"]
        source = snapshot(cut) | {"reader": "EntityQueryMixin._player_analysis", "player_identity": identity.key}
        quality = value["dataQuality"]
        return [fact("roles", value, "player.roles", source, kind="deterministic_calculation",
                     coverage="available" if quality["coverage"] == 100 else "partial")], {
                         "unavailable": not quality["available_attributes"]}, ["role_scores_are_attribute_based"]
    if args.get("section") == "fit":
        pools = {}
        for name, pool in SQUAD_POSITION_POOLS.items():
            fit = player_position_fit(data, pool["positions"])
            pools[name] = {key: fit[key] for key in ("tier", "targetPosition", "evidence", "inPosition")}
        source = snapshot(cut) | {"reader": "positions.player_position_fit", "model": FIT_MODEL,
                                  "player_identity": identity.key}
        return [fact("fit", pools, "player.position_fit", source, kind="deterministic_calculation")], {}, [
            "fit_is_not_observed_performance"]
    raw = parse_raw(data.pop("raw_json"))
    if args.get("section") == "feet":
        # Same imported fields as player_comparison. Never derive a side from a rating.
        value = {"player_id": player, "display_name": data.get("display_name"),
                 "identity": identity.public(), "preferred_foot_id": data["preferred_foot_id"],
                 "weak_foot": as_int(raw.get("weak_foot"))}
        known = sum(value[k] is not None for k in ("preferred_foot_id", "weak_foot"))
        return [fact("feet", value, "player.feet", snapshot(cut),
                     coverage="available" if known == 2 else "partial")], {
                         "observed_fields": known, "unavailable": not known}, ["weak_foot_is_not_preferred_side"]
    if args.get("section") == "attributes":
        attributes = recorded_attributes(raw)
        data = {"player_id": player, "attributes": attributes}
        quality = {"eligible_fields": len(attributes), "observed_fields": sum(v is not None for v in attributes.values())}
        if not quality["observed_fields"]:
            quality["unavailable"] = True
    else:
        quality = {}
        data["age"] = age_on_date(raw.get("birthdate_raw"), cut["career_date"])
        data["alternate_positions"] = [raw[key] for key in ("position_2", "position_3", "position_4") if raw.get(key)]
    data["identity"] = identity.public()
    return [fact("profile", data, "player.profile", snapshot(cut),
                 coverage="partial" if quality and quality["eligible_fields"] != quality["observed_fields"]
                 else "available")], quality, ["nominal_positions_do_not_prove_observed_role"]


def player_analysis(legacy, conn, cut, args, offset, size):
    """Project native analyses without recalculating metrics or exposing the squad report."""
    player_id = args["player_id"]
    profile = profile_row(conn, cut, player_id)
    identity = identity_for(conn, cut, player_id)
    if profile["team_id"] is None or profile["team_id"] != cut["managed_team_ea_id"]:
        return [], {"unavailable": True}, ["current_managed_player_required"]
    section = args.get("section", "commission")
    source = snapshot(cut) | {"kind": "atlas_native_analysis", "player_identity": identity.public()}
    if section == "keeper":
        rows, _ = performance_rows(legacy, conn, cut, args)
        exports = fixture_set(rows)["exports"]
        contexts = contexts_for_exports(conn, exports, as_of_import_sequence=cut["import_sequence"])
        sides = [side for context in contexts.values() for side in context["sides"]
                 if side["eligibleKeeperId"] == player_id or (side["eligibleKeeperId"] is None
                     and any(k["playerEaId"] == player_id for k in side["keepers"]))]
        if not sides:
            return [], {"unavailable": True}, ["no_eligible_keeper_context"]
        value = summarize_keeper_matches(sides, include_denominators=True)
        source.update(reader="goalkeeper_metrics.summarize_keeper_matches", exports=exports)
        denominator = value["sample"]
        warnings = ["opponent_xg_not_post_shot_xg_or_individual_responsibility"]
        coverage = ("available" if all(value["sample"].get(key) == len(exports) for key in
                    ("saveRate", "savesPer90", "goalsConceded", "goalsPrevented")) else "partial")
    elif section == "defense":
        if identity.reused:
            return [], {"unavailable": True}, ["native_defense_identity_reused"]
        report = defense_context(conn, cut["career_id"], [cut["season_index"]], cut["managed_team_ea_id"],
                                 as_of_import_sequence=cut["import_sequence"])
        value = next((r for r in report["players"] if r["playerEaId"] == player_id), None)
        if not value or not value["observedSectors"]:
            return [], {"unavailable": True}, ["no_observed_defensive_position"]
        source.update(reader="defense_context.defense_context", model=report["modelId"])
        denominator = value["estimatedContext"]["sample"]
        warnings = [report["interpretationLimit"]]
        coverage = "partial"
    elif section == "commission":
        # The Commission's season aggregation is keyed by EA ID. Abstain when
        # it cannot guarantee the current incarnation is the only contributor.
        if identity.reused:
            return [], {"unavailable": True}, ["native_commission_identity_reused"]
        _, report, _ = _commission_metrics(conn, cut["career_id"], cut["id"], persist=False)
        player = next((entry for entry in report["players"] if entry["player_ea_id"] == player_id), None)
        if player is None:
            return [], {"unavailable": True}, ["native_commission_player_unavailable"]
        value = {"player": player, "native_metric_version": report["metric_version"],
                 "coverage": report["coverage"]}
        source["reader"] = "commission._commission_metrics"
        denominator = {key: player[key] for key in ("appearances", "valid_form_games", "minutes", "recent_appearances")}
        warnings = ["commission_rating_is_minutes_weighted", "observed_position_does_not_prove_tactical_instruction"]
        coverage = "available" if player["sample"]["usable"] else "partial"
    else:
        report = build_season_report(conn, cut["career_id"], cut["season_index"], cut["id"])
        months = []
        fields = ("positionFamily", "overall", "matchesWithRating", "matchesWithMinutes", "minutes",
                  "averageRating", "detailedMatches", "detailedStats", "detailedCoverage", "per90", "sampleCode",
                  "observedPositions", "comparison", "best", "worst")
        if section == "monthly_summary":
            fields = ("matchesWithRating", "matchesWithMinutes", "minutes", "averageRating", "sampleCode",
                      "observedPositions")
        opponent_fields = ("fixtureId", "date", "opponent", "competition", "rating", "minutes", "position")
        for month in report["months"]:
            player = next((entry for entry in month["players"] if entry["playerEaId"] == player_id), None)
            if player is None or (player.get("identity") or {}).get("key") != identity.key:
                continue
            months.append({"month": month["month"], "partial": month["partial"],
                           **{key: player[key] for key in fields},
                           "superiorOpponents": [{key: row.get(key) for key in opponent_fields}
                                                 for row in player["superiorOpponents"]]})
        if not months:
            return [], {"unavailable": True}, ["native_monthly_player_unavailable"]
        value = {"player_id": player_id, "months": months}
        source["reader"] = "monthly_reports.build_season_report"
        denominator = {"months": len(months), "completed_managed_fixtures": report["fixtureCount"]}
        warnings = ["superior_means_higher_division_at_report_cut_not_squad_strength",
                    "monthly_rating_is_arithmetic_and_uses_monthly_source_precedence"]
        coverage = "partial" if months[-1]["partial"] else "available"
    source["methodology"] = list(warnings)
    return [fact(section, value, f"player.analysis.{section}", source, kind="deterministic_calculation",
                 coverage=coverage, denominator=denominator)], {}, warnings


def history(legacy, conn, cut, args, offset, size):
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    first, last = period(args, cut)
    if args.get("section") == "development":
        return development(conn, cut, player, identity, first, last, offset, size)
    rows = capped(conn.execute("""SELECT s.id,s.career_date,s.season_index,s.content_hash,
        p.overall,p.potential,p.team_ea_id,p.team_name,p.primary_position,p.raw_json
        FROM snapshots s JOIN player_states p ON p.snapshot_id=s.id AND p.ea_player_id=?
        WHERE s.career_id=? AND (s.import_sequence,s.id)<=(?,?) AND s.career_date BETWEEN ? AND ?
        ORDER BY s.import_sequence DESC,s.id DESC""",
        (player, cut["career_id"], cut["import_sequence"], cut["id"], first, last)))
    eligible = [r for r in rows if identity.includes(r["id"])]

    def observation(row):
        data = {field: row[field] for field in ("career_date", "season_index", "overall", "potential",
                                                "team_ea_id", "team_name", "primary_position")}
        if args.get("section") == "attributes":
            data["attributes"] = recorded_attributes(parse_raw(row["raw_json"]))
        data["identity"] = identity.public()
        return fact(row["id"], data, "player.history", snapshot(row))

    return page(iter(eligible[offset:]), observation, size), {"observations": len(eligible)}, []


def development(conn, cut, player, identity, first, last, offset, size):
    snapshots = capped(conn.execute("""SELECT id,content_hash FROM snapshots
        WHERE career_id=? AND (import_sequence,id)<=(?,?) AND career_date<=?""",
        (cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"])))
    proofs = {row["id"]: snapshot(row) for row in snapshots}
    record = conn.execute("""SELECT ea_player_id,display_name,raw_json FROM player_states
        WHERE snapshot_id=? AND ea_player_id=? UNION ALL
        SELECT player_ea_id,display_name,raw_json FROM youth_player_states
        WHERE snapshot_id=? AND player_ea_id=? LIMIT 1""", (cut["id"], player, cut["id"], player)).fetchone()
    if record is None:
        raise QueryError("entity_not_found")
    journey = academy_journey(conn, cut, record, identity)
    if journey is None:
        return [], {}, ["no_compatible_academy_observation"]
    entries = sorted((row for row in journey["academy"] + journey["professional"] if first <= row["career_date"] <= last),
                     key=lambda row: (row["career_date"], row["snapshot_id"]), reverse=True)
    quality = {"academy_observations": sum(row["stage"] == "academy" for row in entries),
               "professional_observations": sum(row["stage"] == "professional" for row in entries)}
    transition = journey["transition"]

    def project(row):
        values = {key: val for key, val in row.items() if key != "delta"}
        return fact(f'{row["stage"]}:{row["snapshot_id"]}', values | {"player_id": player, "identity": identity.public()},
                    "player.development_observation", proofs[row["snapshot_id"]])

    events = map(project, entries)
    if transition:
        points = (transition["last_academy"], transition["first_senior"])
        if all(first <= point["date"] <= last for point in points):
            quality["observed_transition"] = transition
            evidence = fact("transition", transition | {"player_id": player, "identity": identity.public()},
                            "player.observed_stage_transition",
                            {"kind": "snapshots", "cuts": [proofs[point["snapshot_id"]] for point in points]},
                            kind="deterministic_calculation")
            events = chain((evidence,), events)
    return list(islice(events, offset, offset + size + 1)), quality, ["first_observed_stage_does_not_date_promotion"]


def performance_rows(legacy, conn, cut, args):
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    current = profile_row(conn, cut, player)
    first, last = period(args, cut)
    team = cut["managed_team_ea_id"]
    fixtures = capped(fixture_rows(conn, cut, args, completed=True, team=team)) if team is not None else []
    fixtures = {r["fixture_id"]: r for r in fixtures}
    if not fixtures:
        return [], 0
    history = {}
    # The Commission reads this exact snapshot's imported appearances.
    ordered = capped(conn.execute("""SELECT p.*,f.id fixture_id
        FROM player_match_performances p JOIN fixtures f ON f.career_id=? AND f.fixture_key=p.fixture_key
        WHERE p.snapshot_id=? AND p.player_ea_id=? AND p.date BETWEEN ? AND ?
        AND CAST(json_extract(p.raw_json,'$.managed_team_id') AS INTEGER)=?
        ORDER BY p.minutes_played DESC,p.artificial_key""",
        (cut["career_id"], cut["id"], player, first, last, team)))
    for row in ordered:
        if (row["fixture_id"] in fixtures and row["date"] == fixtures[row["fixture_id"]]["date"]
                and (not identity.reused or row["date"] >= identity.start_date)
                and compatible_player_record(dict(row), current)):
            history.setdefault(row["fixture_id"], row)
    # Batch the eligible participant lookup. Exact export precedence is then
    # evaluated only for fixtures with this participant, not the whole calendar.
    candidates = capped(conn.execute("""SELECT DISTINCT e.fixture_id FROM match_player_detailed_stats d
        JOIN match_stat_exports e ON e.id=d.export_id JOIN snapshots s ON s.id=e.snapshot_id
        WHERE d.player_ea_id=? AND e.career_id=? AND s.career_id=? AND s.season_index=?
        AND (s.import_sequence,s.id)<=(?,?) AND s.career_date<=? AND e.linkage_status='linked'""",
        (player, cut["career_id"], cut["career_id"], cut["season_index"], cut["import_sequence"], cut["id"],
         cut["career_date"])))
    output = []
    for fixture_id in set(history) | ({r[0] for r in candidates} & fixtures.keys()):
        row = fixtures[fixture_id]
        imported = history.get(fixture_id)
        source = snapshot(cut) if imported else None
        match = result_item(legacy, conn, cut, row)
        export = match_export(conn, cut, match, include_partial=False)
        detail = None
        if (export is not None and identity.includes(export["snapshot_id"])
                and (not identity.reused or row["date"] >= identity.start_date)):
            side = 0 if row["home_team_ea_id"] == team else 1
            detail = conn.execute("""SELECT minutes_played,game_rating,stats_json FROM match_player_detailed_stats
                WHERE export_id=? AND team_index=? AND player_ea_id=?""", (export["id"], side, player)).fetchone()
        if imported is None and detail is None:
            continue
        history_minutes = numeric(imported["minutes_played"]) if imported else None
        history_rating = numeric(imported["rating"]) if imported else None
        detail_minutes = numeric(detail["minutes_played"]) if detail else None
        detail_rating = numeric(detail["game_rating"]) if detail else None
        output.append(({"fixtureId": fixture_id, "date": row["date"], "competition": row["competition_name"],
                        "minutes": detail_minutes if detail_minutes is not None else history_minutes,
                        "rating": detail_rating if detail_rating is not None else history_rating,
                        "historyMinutes": history_minutes, "historyRating": history_rating,
                        "position": trusted_actual_position(imported["actual_position"], imported["actual_position_source"])
                        if imported else None, "detail": parse_raw(detail["stats_json"]) if detail else None,
                        "observationSnapshotId": cut["id"] if imported else None,
                        "detailedMinutes": detail_minutes, "detailedRating": detail_rating},
                       {"kind": "participation_sources", "history": source,
                        "matchstats": export_source(export) if detail else None}))
    return sorted(output, key=lambda pair: (pair[0]["date"], pair[0]["fixtureId"]), reverse=True), len(fixtures)


def performance_summary(rows, eligible):
    combined = [r for r, _ in rows]
    stats = player_statistics(combined)
    value = {k: stats[k] for k in ("appearances", "minutes", "matchesWithMinutes", "averageRating", "matchesWithRating")}
    history = [r for r, source in rows if source["history"] is not None]
    rated = [{"rating": r["historyRating"], "minutes_played": r["historyMinutes"]}
             for r in history if (r["historyMinutes"] or 0) >= 15]
    known_minutes = [r["historyMinutes"] for r in history if r["historyMinutes"] is not None]
    detailed = [row["detail"] for row in combined if row["detail"]]
    precise = aggregate_detailed_stats(detailed, precise=True, include_denominators=True)
    sample_coverage = stats["matchStats"]["coverage"]
    per90 = {}
    for source, metric in RATES.items():
        if precise.get(metric) is not None:
            per90[metric] = {"value": precise[metric], "minutes": precise["pairedMinutes"][source]}
    # Commission rounds the weighted mean to two decimals. The base count here
    # excludes its additional criterion for recorded goals or assists.
    value["snapshot_history"] = {"recorded_fixtures": len(history), "appearances_15_minutes": len(rated),
                                 "minutes": sum(known_minutes) if known_minutes else None,
                                 "weighted_rating_15_minutes": _weighted_rating(rated)}
    value["matchstats"] = {"covered_participants": sum(s["matchstats"] is not None for _, s in rows),
                           "coverage": {key: count for key, count in sample_coverage.items()
                                        if key in (*MATCH_FIELDS, "pass_accuracy_pct_derived")},
                           "values": {key: val for key, val in stats["matchStats"]["values"].items()
                                      if key in (*MATCH_FIELDS, "pass_accuracy_pct_derived")},
                           "per90": per90}
    return value, {"eligible_fixtures": eligible, "observed_fixtures": len(rows),
                   "fixtures_with_history": len(history), "fixtures_with_matchstats": value["matchstats"]["covered_participants"]}


def player_fixture_quality(denominator):
    # The names below describe the same counts already signed in the item denominator.
    return denominator | {"player_fixture_counts": {
        "eligible_managed_fixtures_in_query": denominator["eligible_fixtures"],
        "player_fixtures_in_history_or_complete_matchstats": denominator["observed_fixtures"],
        "player_fixtures_in_snapshot_history": denominator["fixtures_with_history"],
        "player_fixtures_in_complete_matchstats": denominator["fixtures_with_matchstats"],
    }}


def performance(legacy, conn, cut, args, offset, size):
    rows, eligible = performance_rows(legacy, conn, cut, args)
    summary, denominator = performance_summary(rows, eligible)
    quality = player_fixture_quality(denominator)
    warnings = ["managed_team_observations_only", "matchstats_take_precedence_per_field",
                "observed_fixtures_counts_union_of_history_and_matchstats"]
    if not rows:
        return [], quality, warnings
    if args.get("section", "summary") == "summary":
        result = fact("summary", summary, "player.performance", fixture_set(rows), kind="deterministic_calculation",
                      denominator=denominator, coverage="partial" if len(rows) < eligible else "available")
        return [result], quality, warnings
    return [fact(row["fixtureId"], {k: v for k, v in row.items() if k != "detail"}
                 | {"matchstats_metrics": metrics(row["detail"] or {})}, "player.appearance", source)
            for row, source in rows[offset:offset + size + 1]], quality, warnings


def fixture_set(rows):
    return {"kind": "fixture_set", "fixture_ids": [r["fixtureId"] for r, _ in rows],
            "exports": [sources["matchstats"]["export_id"] for _, sources in rows if sources["matchstats"]]}


def count_deltas(first, second, fields):
    return {key: second[key] - first[key] if first[key] is not None and second[key] is not None else None
            for key in fields}


def compare_periods(legacy, conn, cut, args, offset, size):
    windows = [period(args, cut, prefix) for prefix in ("left_", "right_")]
    if windows[0][1] >= windows[1][0]:
        raise QueryError("overlapping_periods")
    items, qualities = [], []
    for index, (first, last) in enumerate(windows):
        narrowed = {**args, "from_date": first, "through_date": last}
        rows, eligible = performance_rows(legacy, conn, cut, narrowed)
        summary, denominator = performance_summary(rows, eligible)
        qualities.append(player_fixture_quality(denominator))
        items.append(fact(index, {"from_date": first, "through_date": last, **summary}, "player.performance",
                          fixture_set(rows), kind="deterministic_calculation", denominator=denominator,
                          coverage="partial" if len(rows) < eligible or not rows else "available"))
    delta = count_deltas(items[0]["value"], items[1]["value"], ("appearances", "minutes"))
    return items, {"periods": qualities, "observed_delta_right_minus_left": delta}, [
        "compare_only_equivalent_metrics_and_coverage"]


def quality_report(legacy, conn, cut, args, offset, size):
    rows, warnings = legacy._coverage(conn, cut)
    counts = dict(Counter(r["coverage"] for r in rows))
    counts_by_source = {
        key: conn.execute(sql, (cut["id"],)).fetchone()[0] for key, sql in (
            ("player_profiles", "SELECT count(*) FROM player_states WHERE snapshot_id=?"),
            ("roster_registrations", "SELECT count(*) FROM roster_states WHERE snapshot_id=?"),
            ("individual_history_rows", "SELECT count(*) FROM player_match_performances WHERE snapshot_id=?"),
            ("observed_competitions", "SELECT count(*) FROM competition_states WHERE snapshot_id=?"),
        )
    }
    result = fact("coverage", {"matchstats": counts, **counts_by_source}, "sporting.coverage", snapshot(cut),
                  kind="deterministic_calculation", denominator={"completed_managed_fixtures": len(rows)},
                  coverage="partial" if any(k != "complete" for k in counts) else "available")
    return [result], {"managed_fixture_matchstats_coverage": {"completed_managed_fixtures_at_cut": len(rows),
                                                               "fixtures_by_matchstats_state": counts},
                      "eligible_fixtures": len(rows), "states": counts}, warnings


def compare_players(legacy, conn, cut, args, offset, size):
    ids = (args["player_id"], args["other_player_id"])
    if ids[0] == ids[1]:
        raise QueryError("invalid_arguments")
    output = []
    for player in ids:
        rows, eligible = performance_rows(legacy, conn, cut, {**args, "player_id": player})
        summary, quality = performance_summary(rows, eligible)
        output.append(fact(player, {"player_id": player, **summary}, "player.performance", fixture_set(rows),
                           kind="deterministic_calculation", denominator=quality,
                           coverage="partial" if len(rows) < eligible or not rows else "available"))
    return output, {"players": {row["item_id"]: player_fixture_quality(row["denominator"]) for row in output}}, [
        "compare_only_equivalent_metrics_and_coverage"]


def compare_snapshots(legacy, conn, cut, args, offset, size):
    earlier = conn.execute("""SELECT season_index FROM snapshots WHERE id=? AND career_id=?
        AND (import_sequence,id)<(?,?) AND career_date<=?""",
        (args["earlier_snapshot_id"], cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"])).fetchone()
    if earlier is None:
        raise QueryError("cut_unavailable")
    past = legacy._scope(conn, {**args, "season_index": earlier[0], "snapshot_id": args["earlier_snapshot_id"]})
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    if not identity.includes(past["id"]):
        raise QueryError("identity_conflict")
    first, last = [profile_row(conn, r, player) for r in (past, cut)]
    metric = args.get("metric", "overall")
    values = ([r[metric] for r in (first, last)] if metric in {"overall", "potential"} else
              [recorded_attributes(parse_raw(r["raw_json"]))[metric] for r in (first, last)])
    available = all(v is not None for v in values)
    item = fact("comparison", {"player_id": player, "identity": identity.public(), "metric": metric,
                               "values": [{"snapshot_id": r["id"], "season_index": r["season_index"],
                                           "career_date": r["career_date"], "value": value}
                                          for r, value in zip((past, cut), values, strict=True)],
                               "delta": values[1] - values[0] if available else None},
                "player.snapshot_delta", {"kind": "snapshots", "cuts": [snapshot(past), snapshot(cut)]},
                kind="deterministic_calculation", unit="rating_point", coverage="available" if available else "partial")
    return [item], {}, ["no_interpolation_between_observations"]


def compare_matches(legacy, conn, cut, args, offset, size):
    if args["fixture_id"] == args["other_fixture_id"]:
        raise QueryError("invalid_arguments")
    output = []
    for key in ("fixture_id", "other_fixture_id"):
        row = fixture(conn, cut, args[key])
        if not row["date"] or row["date"] > cut["career_date"]:
            raise QueryError("cut_unavailable")
        score = result_item(legacy, conn, cut, row)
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


def squad(legacy, conn, cut, args, offset, size):
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    if args.get("section") in ("commission", "team_identity", "pools", "planning", "tactics", "sectors"):
        if team != cut["managed_team_ea_id"] or {"position", "player_id"} & args.keys():
            raise QueryError("scope_denied")
        return squad_analysis(conn, cut, args["section"], offset, size)
    base = """SELECT r.player_ea_id player_id,p.display_name,r.primary_position,
        r.teamsheet_slot_raw,r.teamsheet_slot_label,p.raw_json,p.overall
        FROM roster_states r LEFT JOIN player_states p ON p.snapshot_id=r.snapshot_id
        AND p.ea_player_id=r.player_ea_id AND p.team_ea_id=r.team_ea_id
        WHERE r.snapshot_id=? AND r.team_ea_id=? AND r.primary_position IS coalesce(?,r.primary_position)
        AND r.player_ea_id=coalesce(?,r.player_ea_id)
        ORDER BY r.player_ea_id"""
    params = (cut["id"], team, args.get("position"), args.get("player_id"))
    if args.get("section") == "depth" and "position" not in args:
        raise QueryError("filter_required")
    if args.get("section") == "composition":
        rows = capped(conn.execute(base, params))
        ages = [age_on_date(parse_raw(row["raw_json"]).get("birthdate_raw"), cut["career_date"]) for row in rows]
        positions = Counter(row["primary_position"] or "unavailable" for row in rows)
        observed_ages = Counter(str(age) for age in ages if age is not None)
        values = {"team_id": team, "registrations": len(rows), "positions": dict(positions),
                  "ages": dict(observed_ages), "age_coverage": sum(observed_ages.values())}
        return ([fact("squad", values, "squad.composition", snapshot(cut), kind="deterministic_calculation")]
                if rows else []), {}, ["slot_does_not_prove_match_usage"]
    rows = conn.execute(base + " LIMIT ? OFFSET ?", (*params, size + 1, offset))

    def project(row):
        value = {k: row[k] for k in row.keys() if k != "raw_json"} | {"team_id": team}
        if "player_id" in args:
            value["identity"] = identity_for(conn, cut, row["player_id"]).public()
        return fact(row["player_id"], value, "squad.registration", snapshot(cut))

    return page(rows, project, size), {}, ["slot_does_not_prove_match_usage"]


def squad_analysis(conn, cut, section, offset, size):
    source = snapshot(cut) | {"kind": "atlas_native_analysis"}
    rows, warnings = [], []
    if section == "team_identity":
        context, _, _ = _briefing_facts(conn, cut["career_id"], cut["id"], "team_identity", None, None, "pt-BR")
        for entry in context["facts"]:
            rows.append(fact(entry["id"], entry["value"], "team." + entry["id"],
                             source | {"reader": "commission._briefing_facts", "basis": entry["source"],
                                       "report_version": context["report_version"]}, kind="deterministic_calculation"))
        warnings.append("rotation_is_descriptive_not_causal")
    elif section == "sectors":
        report = defense_context(conn, cut["career_id"], [cut["season_index"]], cut["managed_team_ea_id"],
                                 as_of_import_sequence=cut["import_sequence"])
        source.update(reader="defense_context.defense_context", model=report["modelId"])
        for sector in report["sectors"]:
            rows.append(fact(sector["sector"], sector, "squad.defensive_context", source,
                             kind="deterministic_calculation", coverage="available" if sector["qualified"] else "partial"))
        warnings.append(report["interpretationLimit"])
    elif section == "planning":
        from atlas.server_query_analysis import AnalysisQueryMixin

        snapshots = capped(conn.execute("""SELECT * FROM snapshots WHERE career_id=? AND season_index=?
            AND (import_sequence,id)<=(?,?) AND career_date<=? AND managed_team_ea_id=?
            ORDER BY import_sequence,id""", (cut["career_id"], cut["season_index"], cut["import_sequence"],
                                             cut["id"], cut["career_date"], cut["managed_team_ea_id"])))
        report = AnalysisQueryMixin()._deep_squad_analysis(conn, cut["career_id"], snapshots, [cut])
        if report["snapshotId"] != cut["id"]:
            raise QueryError("cut_unavailable")
        source.update(reader="AnalysisQueryMixin._deep_squad_analysis")
        value = {k: report[k] for k in ("summary", "positionBalance", "ageStructure", "appearanceDistribution",
                                        "usageDefinition")}
        rows.append(fact("planning", value, "squad.structure", source, kind="deterministic_calculation"))
        ids = player_identities(conn, cut, (p["player_ea_id"] for p in report["performancePlayers"]))
        for player in report["performancePlayers"]:
            pid = player["player_ea_id"]
            if pid not in ids or ids[pid].reused or player["source"] != "imported":
                continue
            value = {k: player[k] for k in ("display_name", "age", "primary_position", "appearances",
                                             "usage_category", "appearance_share", "development")}
            rows.append(fact(pid, value, "squad.usage", source | {"player_identity": ids[pid].key},
                             kind="deterministic_calculation", unit="appearances",
                             denominator={"max_appearances": report["summary"]["max_appearances"]}))
        warnings.append("imported_season_appearances_only_usage_does_not_prove_contract_role")
    elif section == "tactics":
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='fc26_save_career_setup'").fetchone():
            return [], {"unavailable": True}, ["save_tactics_unavailable"]
        setup = snapshot_save_career_setup(conn, cut["id"])
        if not setup or not setup["tactics"]:
            return [], {"unavailable": True}, ["save_tactics_unavailable"]
        roster = [dict(r) for r in capped(conn.execute("""SELECT p.ea_player_id,p.display_name,r.teamsheet_slot_raw
            FROM roster_states r JOIN player_states p ON p.snapshot_id=r.snapshot_id
            AND p.ea_player_id=r.player_ea_id AND p.team_ea_id=r.team_ea_id WHERE r.snapshot_id=? AND r.team_ea_id=?""",
            (cut["id"], cut["managed_team_ea_id"])))]
        names = {p["ea_player_id"]: p["display_name"] for p in roster}
        tactics = squad_save_tactics(setup, roster)
        source.update(reader="fc26_save_career_setup.squad_save_tactics", save=tactics["source"])
        for i, sheet in enumerate(tactics["sheets"]):
            for j, preset in enumerate(sheet["presets"]):
                value = {k: preset.get(k) for k in ("name", "formation", "active", "buildUp", "lineHeight")}
                value.update(sheet=sheet["name"], defaultSheet=sheet["isDefault"],
                             players=[{"name": names.get(p["playerId"]), "playerId": p["playerId"],
                                       "position": p.get("position"), "role": p.get("role"), "focus": p.get("focus")}
                                      for p in preset["players"]])
                rows.append(fact(f"{i}:{j}", value, "squad.tactics", source))
        warnings.append("saved_preset_does_not_prove_match_instructions")
    elif section == "pools":
        players = [dict(r) for r in capped(conn.execute("""SELECT p.ea_player_id,p.overall,p.display_name,
            p.primary_position,p.raw_json FROM player_states p JOIN roster_states r
            ON p.snapshot_id=r.snapshot_id AND p.ea_player_id=r.player_ea_id AND p.team_ea_id=r.team_ea_id
            WHERE p.snapshot_id=? AND p.team_ea_id=? ORDER BY p.ea_player_id""",
            (cut["id"], cut["managed_team_ea_id"])))]
        if not players:
            return [], {"unavailable": True}, ["no_registered_squad"]
        source.update(reader="positions.squad_pool_profiles", model=FIT_MODEL)
        for pool, profile in squad_pool_profiles(players).items():
            value = {key: profile[key] for key in ("positions", "desiredDepth", "count", "naturalCount",
                                                   "coverageUnits", "starterSlots")}
            if profile["count"]:
                value.update({key: profile[key] for key in ("starterAvg", "rotationFloor")})
            value["options"] = [{"name": option["player"]["display_name"], "tier": option["fit"]["tier"]}
                                for option in profile["players"][:profile["desiredDepth"]]]
            rows.append(fact(pool, value, "squad.pool", source, kind="deterministic_calculation"))
        warnings.append("automatic_fit_only_overlapping_pools_options_limited_to_desired_depth")
    else:
        _, report, _ = _commission_metrics(conn, cut["career_id"], cut["id"], persist=False)
        source.update(reader="commission._commission_metrics", model=report["metric_version"])
        ids = player_identities(conn, cut, (p["player_ea_id"] for p in report["players"]))
        for player in report["players"]:
            pid = player["player_ea_id"]
            if pid not in ids or ids[pid].reused:
                if "ambiguous_identities_excluded" not in warnings:
                    warnings.append("ambiguous_identities_excluded")
                continue
            value = {key: player[key] for key in ("display_name", "position", "minutes", "appearances",
                                                  "valid_form_games", "season_rating", "moment", "match_position")}
            value["sample"] = player["sample"]["label"]
            rows.append(fact(pid, value, "squad.commission", source | {"player_identity": ids[pid].key},
                             kind="deterministic_calculation", coverage="available" if player["sample"]["usable"]
                             else "partial"))
        warnings.append("commission_weighted_rating_on_valid_appearances_only")
    return rows[offset:offset + size + 1], {}, warnings


def team_period(legacy, conn, cut, args):
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return None
    rows = capped(fixture_rows(conn, cut, args, completed=True, team=team))
    wins = draws = losses = goals = conceded = 0
    samples = []
    sources = []
    for row in rows:
        result = result_item(legacy, conn, cut, row)
        if result["coverage"] != "available":
            continue
        own, other = result["value"]["home_score"], result["value"]["away_score"]
        side = 0 if row["home_team_ea_id"] == team else 1
        if side:
            own, other = other, own
        goals += own
        conceded += other
        wins += own > other
        draws += own == other
        losses += own < other
        export = match_export(conn, cut, result, include_partial=False)
        if export:
            match_team = next((t for t in detailed_match_teams(conn, export["id"])
                               if t["teamIndex"] == side and t["teamEaId"] == team), None)
            if match_team:
                samples.append(match_team["stats"])
                sources.append(export["id"])
    known = wins + draws + losses
    stats = aggregate_detailed_stats(samples)
    coverage = {field: count for field, count in stats["metricCoverage"].items()
                if field in ("shots", "passes", "passes_completed", "npk_expected_goals")}
    values = {"team_id": team, "goals_for": goals if known else None, "goals_against": conceded if known else None,
              "wins": wins if known else None, "draws": draws if known else None, "losses": losses if known else None,
              "matchstats": {key: stats[key] for key in coverage},
              "metric_coverage": coverage}
    return fact("team", values, "team.performance", {"kind": "fixture_set",
                "fixture_ids": [row["fixture_id"] for row in rows], "exports": sources},
                kind="deterministic_calculation", coverage="available" if rows and len(samples) == len(rows)
                else "partial", denominator={"fixtures": len(rows), "scores": known, "matchstats": len(samples)})


def team_performance(legacy, conn, cut, args, offset, size):
    result = team_period(legacy, conn, cut, args)
    if result is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    other = args.get("other_team_id")
    if other is not None:
        if other == result["value"]["team_id"]:
            raise QueryError("invalid_arguments")
        comparison = team_period(legacy, conn, cut, {**args, "team_id": other})
        for row in (result, comparison):
            row["item_id"] = str(row["value"]["team_id"])
        return [result, comparison], team_comparison_quality(result, comparison), [
            "scoreline_outcomes_exclude_shootout_results", "compare_only_equivalent_metrics_and_coverage"]
    if not result["denominator"]["fixtures"]:
        return [], {"eligible_fixtures": 0}, []
    return [result], result["denominator"], ["scoreline_outcomes_exclude_shootout_results"]


def team_comparison_quality(first, second):
    delta = count_deltas(first["value"], second["value"], ("goals_for", "goals_against", "wins", "draws", "losses"))
    return {"comparison_denominators": [first["denominator"], second["denominator"]],
            "observed_delta_right_minus_left": delta}


def compare_team_periods(legacy, conn, cut, args, offset, size):
    windows = [period(args, cut, prefix) for prefix in ("left_", "right_")]
    if windows[0][1] >= windows[1][0]:
        raise QueryError("overlapping_periods")
    items = []
    for index, (first, last) in enumerate(windows):
        result = team_period(legacy, conn, cut, {**args, "from_date": first, "through_date": last})
        if result is None:
            return [], {"unavailable": True}, ["managed_team_missing"]
        result["item_id"] = str(index)
        result["value"].update(from_date=first, through_date=last)
        items.append(result)
    return items, team_comparison_quality(*items), ["compare_only_equivalent_metrics_and_coverage"]


def team_trends(legacy, conn, cut, args, offset, size):
    first, last = (date.fromisoformat(value) for value in period(args, cut))
    if (last.year - first.year) * 12 + last.month - first.month >= 12:
        raise QueryError("budget_exceeded")
    items = []
    start = first
    while start <= last:
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        end = min(last, next_month - timedelta(days=1))
        result = team_period(legacy, conn, cut, {**args, "from_date": start.isoformat(), "through_date": end.isoformat()})
        if result is None:
            return [], {"unavailable": True}, ["managed_team_missing"]
        result["item_id"] = start.isoformat()[:7]
        result["value"].update(from_date=start.isoformat(), through_date=end.isoformat())
        items.append(result)
        if end == last:
            break
        start = next_month
    return items[offset:offset + size + 1], {"calendar_months": len(items)}, ["empty_months_retained"]
