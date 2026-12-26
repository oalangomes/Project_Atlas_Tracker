"""Connection-owned, read-only projections of the Atlas domain products."""
from collections import Counter
from datetime import date, timedelta
from itertools import chain, islice

from .capture_diagnostics import capture_diagnostics
from .commission import _briefing_facts, _commission_metrics, _weighted_rating, get_commission
from .defense_context import defense_context
from .fc26_save_career_setup import snapshot_save_career_setup, squad_save_tactics
from .goalkeeper_metrics import contexts_for_exports, summarize_keeper_matches
from .indicator_catalog import VERSION as INDICATOR_CATALOG_VERSION, indicator_catalog
from .match_stats import aggregate_detailed_stats, detailed_match_teams
from .metric_evidence import snapshot_fixture_evidence
from .monthly_reports import build_season_report
from .player_attributes import VALUE_KEYS, recorded_attributes
from .player_comparison import comparison_options
from .player_identity import compatible_player_record, player_identities
from .positions import MODEL_ID as FIT_MODEL, SQUAD_POSITION_POOLS, player_position_fit, squad_pool_profiles, trusted_actual_position
from .report_player_statistics import player_statistics, recorded_rating
from .rotation_analysis import rotation_continuity
from .server_utils import age_on_date, as_int, parse_raw
from .sporting_match_queries import MATCH_FIELDS, export_source, fixture_rows, match_export, metrics, result_item
from .sporting_query_facts import QueryError, capped, fact, numeric, page, period, require_native_history_cut, snapshot
from .team_strength import live_squad_strength
from .youth_trajectory import academy_journey


RATES = {"npk_expected_goals": "npk_xg_per90", "expected_assists": "xa_per90", "shots": "shots_per90",
         "key_passes": "key_passes_per90"}


def indicator_definitions(conn, cut, args, offset, size):
    catalog = indicator_catalog()
    families = dict(sorted(Counter(row["family"] for row in catalog["indicators"]).items()))
    family = args.get("family")
    if family is not None and family not in families:
        raise QueryError("invalid_arguments")
    rows = (row for row in catalog["indicators"] if family is None or row["family"] == family)
    source = {"kind": "atlas_indicator_catalog", "version": catalog["version"]}
    quality = {
        "families": families,
        "total_indicators": families[family] if family else len(catalog["indicators"]),
        "coverage_meaning": catalog["coverageMeaning"],
        "producer_versions": catalog["producerVersions"],
        "consumers": catalog["consumers"],
        "sources": catalog["sources"],
        "cutoffs": catalog["cutoffs"],
    }
    return page(islice(rows, offset, None), lambda row: fact(
        row["id"], row, "atlas.indicator_definition", source, kind="definition", unit=row["unit"],
    ), size), quality, []


def career_context(conn, cut, args, offset, size):
    value = dict(conn.execute("""SELECT public_id,display_name,initial_team_ea_id,initial_team_name
        FROM careers WHERE id=?""", (cut["career_id"],)).fetchone())
    value.update({key: cut[key] for key in ("career_date", "managed_team_ea_id", "managed_team_name",
                                           "managed_completed_fixture_count")})
    versions = conn.execute("SELECT schema_version,exporter_version FROM snapshots WHERE id=?", (cut["id"],)).fetchone()
    value.update(dict(versions))
    return [fact("career", value, "career.context", snapshot(cut))], {}, []


def snapshots(conn, cut, args, offset, size):
    first, last = period(args, cut)
    rows = conn.execute("""SELECT id,season_index,career_date,import_sequence,managed_team_ea_id,content_hash
        FROM snapshots WHERE career_id=? AND (import_sequence,id)<=(?,?) AND career_date BETWEEN ? AND ?
        AND season_index=coalesce(?,season_index) ORDER BY import_sequence DESC,id DESC LIMIT ? OFFSET ?""",
        (cut["career_id"], cut["import_sequence"], cut["id"], first, last, args.get("target_season"), size + 1, offset))
    return page(rows, lambda row: fact(row["id"], dict(row), "snapshot.observation", snapshot(row)), size), {}, []


def capture_quality(conn, cut, args, offset, size):
    diagnostic = capture_diagnostics(conn, cut["career_id"], cut["id"], include_operational=False)
    quality = {"completed_managed_fixtures": diagnostic["fixtureCount"], "states": diagnostic["evidenceStates"]}
    rows = diagnostic["fixtures"][offset:offset + size + 1]
    return [fact(row["fixtureId"], row, "sporting.capture_quality", {
        **snapshot(cut), "fixture_id": row["fixtureId"], "matchstats": row["source"],
    }, kind="deterministic_calculation", coverage="available" if row["state"] == "complete" else "partial")
        for row in rows], quality, []


def coverage_summary(conn, cut, args, offset, size):
    if cut["managed_team_ea_id"] is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    evidence = snapshot_fixture_evidence(conn, dict(cut), exact_cut=True)
    counts = Counter(row["evidence"]["state"] for row in evidence)
    complete = bool(evidence) and counts["complete"] == len(evidence)
    summary = {
        "version": "atlas-sporting-coverage-summary-v1",
        "catalogVersion": INDICATOR_CATALOG_VERSION,
        "fixtureCount": len(evidence),
        "evidenceStates": {key: counts[key] for key in ("complete", "partial", "unlinked", "absent")},
        "status": "available" if complete else "partial" if evidence else "empty",
        "limitations": ["Counts describe MatchStats availability across completed managed fixtures with a known date at the cut."],
    }
    denominator = {"completed_managed_fixtures": len(evidence)}
    rows = [] if offset else [fact("summary", summary, "sporting.coverage_summary", snapshot(cut),
                                   kind="deterministic_calculation", denominator=denominator,
                                   coverage="available" if complete else "partial")]
    return rows, denominator, []


def search_players(conn, cut, args, offset, size, *, visible_player=None):
    if not {"query", "team_id", "position", "minimum_potential", "player_id"} & args.keys():
        raise QueryError("filter_required")
    if "query" in args and (not isinstance(args["query"], str) or not 2 <= len(args["query"]) <= 128):
        raise QueryError("invalid_arguments")
    if "position" in args and (not isinstance(args["position"], str) or not 1 <= len(args["position"]) <= 12):
        raise QueryError("invalid_arguments")
    if "minimum_potential" in args and (type(args["minimum_potential"]) is not int
                                       or not 0 <= args["minimum_potential"] <= 99):
        raise QueryError("invalid_arguments")
    player = args.get("player_id", visible_player)
    if visible_player is not None and player != visible_player:
        raise QueryError("scope_denied")
    # Literal search keeps wildcard characters from changing the selection.
    rows = conn.execute("""SELECT ea_player_id player_id,display_name,team_ea_id team_id,primary_position,overall,potential
        FROM player_states WHERE snapshot_id=? AND instr(lower(display_name),lower(?))>0
        AND ea_player_id=coalesce(?,ea_player_id) AND team_ea_id IS coalesce(?,team_ea_id)
        AND primary_position IS coalesce(?,primary_position) AND (? IS NULL OR potential>=?)
        ORDER BY display_name COLLATE NOCASE,ea_player_id LIMIT ? OFFSET ?""",
        (cut["id"], args.get("query", ""), player, args.get("team_id"), args.get("position"),
         args.get("minimum_potential"), args.get("minimum_potential"), size + 1, offset))
    return page(rows, lambda row: fact(row["player_id"], dict(row) | {"population": "senior"},
                                      "player.search", snapshot(cut)), size), {}, ["observed_senior_registration_only"]


def comparison_facets(conn, cut, args, offset, size):
    options = comparison_options(conn, cut)
    source = snapshot(cut)
    rows = [
        *[fact(f"player:{row['player_ea_id']}", row, "comparison.option.player", source)
          for row in options["players"]],
        *[fact(f"month:{month}", month, "comparison.option.month", source) for month in options["months"]],
        *[fact(f"competition:{row['id']}", row, "comparison.option.competition", source)
          for row in options["competitions"]],
    ]
    return rows[offset:offset + size + 1], {"options": {key: len(value) for key, value in options.items()}}, []


def club_summary(conn, cut, args, offset, size):
    team_id = args["team_id"]
    team = conn.execute("""SELECT ea_team_id,team_name,league_ea_id,league_name,overall,attack,midfield,defence
        FROM team_states WHERE snapshot_id=? AND ea_team_id=?""", (cut["id"], team_id)).fetchone()
    if team is None:
        raise QueryError("entity_not_found")
    strength = live_squad_strength(conn, cut["id"], team_id)
    source = snapshot(cut)
    rows = [
        fact(team_id, dict(team), "club.snapshot", source),
        fact(f"{team_id}:strength", strength, "club.squad_strength", source,
             kind="deterministic_calculation", unit="rating_point",
             denominator={"eligible_players_with_overall": strength["count"]},
             coverage="available" if strength["count"] else "partial"),
    ]
    return rows[offset:offset + size + 1], {}, []


def squad_registrations(conn, cut, args, offset, size):
    section = args.get("section", "registrations")
    if section not in ("registrations", "composition", "depth"):
        raise QueryError("invalid_arguments")
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    base = """SELECT r.player_ea_id player_id,p.display_name,r.primary_position,
        r.teamsheet_slot_raw,r.teamsheet_slot_label,p.raw_json,p.overall
        FROM roster_states r LEFT JOIN player_states p ON p.snapshot_id=r.snapshot_id
        AND p.ea_player_id=r.player_ea_id AND p.team_ea_id=r.team_ea_id
        WHERE r.snapshot_id=? AND r.team_ea_id=? AND r.primary_position IS coalesce(?,r.primary_position)
        AND r.player_ea_id=coalesce(?,r.player_ea_id)
        ORDER BY r.player_ea_id"""
    params = (cut["id"], team, args.get("position"), args.get("player_id"))
    if section == "depth" and "position" not in args:
        raise QueryError("filter_required")
    if section == "composition":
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
        value = {key: row[key] for key in row.keys() if key != "raw_json"} | {"team_id": team}
        if "player_id" in args:
            identity = player_identities(conn, cut, [row["player_id"]]).get(row["player_id"])
            if identity is None:
                raise QueryError("entity_not_found")
            value["identity"] = identity.public()
        return fact(row["player_id"], value, "squad.registration", snapshot(cut))

    return page(rows, project, size), {}, ["slot_does_not_prove_match_usage"]


def count_deltas(first, second, fields):
    return {key: second[key] - first[key] if first[key] is not None and second[key] is not None else None
            for key in fields}


def _team_period(conn, cut, args):
    team = args.get("team_id", cut["managed_team_ea_id"])
    if team is None:
        return None
    rows = capped(fixture_rows(conn, cut, args, completed=True, team=team))
    wins = draws = losses = goals = conceded = 0
    samples = []
    sources = []
    for row in rows:
        result = result_item(conn, cut, row)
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


def team_performance(conn, cut, args, offset, size):
    result = _team_period(conn, cut, args)
    if result is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    other = args.get("other_team_id")
    if other is not None:
        if other == result["value"]["team_id"]:
            raise QueryError("invalid_arguments")
        comparison = _team_period(conn, cut, {**args, "team_id": other})
        for row in (result, comparison):
            row["item_id"] = str(row["value"]["team_id"])
        return [result, comparison][offset:offset + size + 1], _team_comparison_quality(result, comparison), [
            "scoreline_outcomes_exclude_shootout_results", "compare_only_equivalent_metrics_and_coverage"]
    if not result["denominator"]["fixtures"]:
        return [], {"eligible_fixtures": 0}, []
    return [result][offset:offset + size + 1], result["denominator"], ["scoreline_outcomes_exclude_shootout_results"]


def _team_comparison_quality(first, second):
    delta = count_deltas(first["value"], second["value"], ("goals_for", "goals_against", "wins", "draws", "losses"))
    return {"comparison_denominators": [first["denominator"], second["denominator"]],
            "observed_delta_right_minus_left": delta}


def compare_team_periods(conn, cut, args, offset, size):
    windows = [period(args, cut, prefix) for prefix in ("left_", "right_")]
    if windows[0][1] >= windows[1][0]:
        raise QueryError("overlapping_periods")
    items = []
    for index, (first, last) in enumerate(windows):
        result = _team_period(conn, cut, {**args, "from_date": first, "through_date": last})
        if result is None:
            return [], {"unavailable": True}, ["managed_team_missing"]
        result["item_id"] = str(index)
        result["value"].update(from_date=first, through_date=last)
        items.append(result)
    return items[offset:offset + size + 1], _team_comparison_quality(*items), ["compare_only_equivalent_metrics_and_coverage"]


def team_trends(conn, cut, args, offset, size):
    if not {"from_date", "through_date"} <= args.keys():
        raise QueryError("invalid_arguments")
    first, last = (date.fromisoformat(value) for value in period(args, cut))
    if (last.year - first.year) * 12 + last.month - first.month >= 12:
        raise QueryError("budget_exceeded")
    items = []
    start = first
    while start <= last:
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        end = min(last, next_month - timedelta(days=1))
        result = _team_period(conn, cut, {**args, "from_date": start.isoformat(), "through_date": end.isoformat()})
        if result is None:
            return [], {"unavailable": True}, ["managed_team_missing"]
        result["item_id"] = start.isoformat()[:7]
        result["value"].update(from_date=start.isoformat(), through_date=end.isoformat())
        items.append(result)
        if end == last:
            break
        start = next_month
    return items[offset:offset + size + 1], {"calendar_months": len(items)}, ["empty_months_retained"]


def rotation(conn, cut, args, offset, size):
    if args.get("all_seasons") and "target_season" in args:
        raise QueryError("invalid_arguments")
    filters = {native: args[key] for key, native in (
        ("competition", "competition"), ("venue", "venue"), ("opponent_tier", "opponentTier"),
        ("opponent_formation", "opponentFormation"),
    ) if key in args}
    if filters.get("venue", "") not in ("", "home", "away"):
        raise QueryError("invalid_arguments")
    if filters.get("opponentTier", "") not in ("", "stronger", "similar", "weaker", "unknown"):
        raise QueryError("invalid_arguments")
    require_native_history_cut(conn, cut)
    seasons = [row[0] for row in conn.execute("""SELECT DISTINCT season_index FROM snapshots
        WHERE career_id=? AND (import_sequence,id)<=(?,?) AND career_date<=? ORDER BY season_index""",
        (cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"]))]
    if not args.get("all_seasons"):
        selected = args.get("target_season", cut["season_index"])
        if selected not in seasons:
            raise QueryError("cut_unavailable")
        seasons = [selected]
    result = rotation_continuity(conn, cut["career_id"], cut, seasons, filters,
                                 opponent=args.get("opponent_id"), through_date=cut["career_date"])
    quality = {key: result[key] for key in ("modelId", "seasonIndices", "definition", "filters",
                                          "filterOptions", "coverage", "comparisonEligible", "comparisonStatus",
                                          "possessionShare")}
    quality["groups"] = {key: {name: value for name, value in group.items() if name != "fixtureIds"}
                         for key, group in result["groups"].items()}
    values = result["matches"][offset:offset + size + 1]
    rows = [fact(row["fixtureId"], row, "rotation.continuity",
                 {**snapshot(cut), "observation_snapshot_id": row["observationSnapshotId"],
                  "export_id": row["sourceExportId"]},
                 kind="deterministic_calculation", coverage="available" if row["rotationGroup"] else "partial")
            for row in values]
    return rows, quality, ["rotation_is_descriptive_not_causal"]


def commission_ratings(conn, cut, args, offset, size):
    if cut["managed_team_ea_id"] is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    require_native_history_cut(conn, cut)
    report = get_commission(conn, cut["career_id"], cut["id"], _persist=False)
    ids = player_identities(conn, cut, (row["player_ea_id"] for row in report["players"]))
    rows = []
    for item in report["players"]:
        player = item["player_ea_id"]
        identity = ids.get(player)
        if identity is None or identity.reused:
            continue
        value = {key: item[key] for key in ("player_ea_id", "display_name", "position", "minutes",
                                           "appearances", "valid_form_games", "season_rating", "sample",
                                           "match_position", "observed_roles")}
        rows.append(fact(player, value, "commission.weighted_rating", {
            **snapshot(cut), "metric_version": report["metric_version"], "player_identity": identity.key,
        }, kind="deterministic_calculation", unit="rating_point",
            coverage="available" if item["sample"]["usable"] else "partial"))
    quality = {"published_player_count": len(rows), "metric_version": report["metric_version"]}
    warnings = ["commission_weighted_rating_on_valid_appearances_only"]
    if len(rows) != len(report["players"]):
        warnings.append("ambiguous_identities_excluded")
    return rows[offset:offset + size + 1], quality, warnings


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


def player_profile(conn, cut, args, offset, size):
    player = args["player_id"]
    data = profile_row(conn, cut, player)
    identity = identity_for(conn, cut, player)
    if args.get("section") == "roles":
        from .server_query_entities import EntityQueryMixin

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


def player_analysis(conn, cut, args, offset, size):
    """Project native analyses without recalculating metrics or exposing the squad report."""
    player_id = args["player_id"]
    profile = profile_row(conn, cut, player_id)
    identity = identity_for(conn, cut, player_id)
    if profile["team_id"] is None or profile["team_id"] != cut["managed_team_ea_id"]:
        return [], {"unavailable": True}, ["current_managed_player_required"]
    section = args.get("section", "commission")
    source = snapshot(cut) | {"kind": "atlas_native_analysis", "player_identity": identity.public()}
    if section == "keeper":
        rows, _ = performance_rows(conn, cut, args)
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
        require_native_history_cut(conn, cut)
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
        require_native_history_cut(conn, cut)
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
        require_native_history_cut(conn, cut)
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


def player_history(conn, cut, args, offset, size):
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    first, last = period(args, cut)
    if args.get("section") == "development":
        return _development(conn, cut, player, identity, first, last, offset, size)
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


def _development(conn, cut, player, identity, first, last, offset, size):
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


def performance_rows(conn, cut, args):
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
        match = result_item(conn, cut, row)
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
        history_rating = recorded_rating(numeric(imported["rating"])) if imported else None
        detail_minutes = numeric(detail["minutes_played"]) if detail else None
        detail_rating = recorded_rating(numeric(detail["game_rating"])) if detail else None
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


def fixture_set(rows):
    return {"kind": "fixture_set", "fixture_ids": [r["fixtureId"] for r, _ in rows],
            "exports": [sources["matchstats"]["export_id"] for _, sources in rows if sources["matchstats"]]}


def performance_summary(rows, eligible, *, compact=False):
    combined = [r for r, _ in rows]
    stats = player_statistics(combined)
    value = {k: stats[k] for k in ("appearances", "minutes", "matchesWithMinutes", "averageRating",
                                    "matchesWithRating", "regularity")}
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
    rates = stats["matchStats"]["rates"]
    if compact:
        # Both sides of an unpaged comparison must fit a single MCP response.
        rates = {key: rate for key, rate in rates.items() if key in MATCH_FIELDS}
    value["matchstats"] = {"covered_participants": sum(s["matchstats"] is not None for _, s in rows),
                           "coverage": {key: count for key, count in sample_coverage.items()
                                        if key in (*MATCH_FIELDS, "pass_accuracy_pct_derived")},
                           "values": {key: val for key, val in stats["matchStats"]["values"].items()
                                      if key in (*MATCH_FIELDS, "pass_accuracy_pct_derived")},
                           "per90": per90, "rates": rates}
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


def player_performance(conn, cut, args, offset, size):
    rows, eligible = performance_rows(conn, cut, args)
    summary, denominator = performance_summary(rows, eligible)
    quality = player_fixture_quality(denominator)
    warnings = ["managed_team_observations_only", "matchstats_take_precedence_per_field",
                "observed_fixtures_counts_union_of_history_and_matchstats"]
    if not rows:
        return [], quality, warnings
    if args.get("section", "summary") == "summary":
        result = fact("summary", summary, "player.performance", fixture_set(rows), kind="deterministic_calculation",
                      denominator=denominator, coverage="partial" if len(rows) < eligible else "available")
        return [] if offset else [result], quality, warnings
    return [fact(row["fixtureId"], {k: v for k, v in row.items() if k != "detail"}
                 | {"matchstats_metrics": metrics(row["detail"] or {})}, "player.appearance", source)
            for row, source in rows[offset:offset + size + 1]], quality, warnings


def compare_player_periods(conn, cut, args, offset, size):
    windows = [period(args, cut, prefix) for prefix in ("left_", "right_")]
    if windows[0][1] >= windows[1][0]:
        raise QueryError("overlapping_periods")
    items, qualities = [], []
    for index, (first, last) in enumerate(windows):
        narrowed = {**args, "from_date": first, "through_date": last}
        rows, eligible = performance_rows(conn, cut, narrowed)
        summary, denominator = performance_summary(rows, eligible, compact=True)
        qualities.append(player_fixture_quality(denominator))
        items.append(fact(index, {"from_date": first, "through_date": last, **summary}, "player.performance",
                          fixture_set(rows), kind="deterministic_calculation", denominator=denominator,
                          coverage="partial" if len(rows) < eligible or not rows else "available"))
    delta = count_deltas(items[0]["value"], items[1]["value"], ("appearances", "minutes"))
    return items[offset:offset + size + 1], {"periods": qualities, "observed_delta_right_minus_left": delta}, [
        "compare_only_equivalent_metrics_and_coverage"]


def compare_players(conn, cut, args, offset, size):
    ids = (args["player_id"], args["other_player_id"])
    if ids[0] == ids[1]:
        raise QueryError("invalid_arguments")
    output = []
    for player in ids:
        rows, eligible = performance_rows(conn, cut, {**args, "player_id": player})
        summary, quality = performance_summary(rows, eligible, compact=True)
        output.append(fact(player, {"player_id": player, **summary}, "player.performance", fixture_set(rows),
                           kind="deterministic_calculation", denominator=quality,
                           coverage="partial" if len(rows) < eligible or not rows else "available"))
    return output[offset:offset + size + 1], {"players": {row["item_id"]: player_fixture_quality(row["denominator"]) for row in output}}, [
        "compare_only_equivalent_metrics_and_coverage"]


def compare_snapshots(conn, cut, args, offset, size):
    past = conn.execute("""SELECT id,season_index,career_date,content_hash FROM snapshots WHERE id=? AND career_id=?
        AND (import_sequence,id)<(?,?) AND career_date<=?""",
        (args["earlier_snapshot_id"], cut["career_id"], cut["import_sequence"], cut["id"], cut["career_date"])).fetchone()
    if past is None or past["season_index"] is None:
        raise QueryError("cut_unavailable")
    player = args["player_id"]
    identity = identity_for(conn, cut, player)
    if not identity.includes(past["id"]):
        raise QueryError("identity_conflict")
    first, last = [profile_row(conn, r, player) for r in (past, cut)]
    metric = args.get("metric", "overall")
    if metric not in VALUE_KEYS:
        raise QueryError("invalid_arguments")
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
    return [] if offset else [item], {}, ["no_interpolation_between_observations"]


SQUAD_CONTEXT_SECTIONS = {"commission", "team_identity", "pools", "tactics", "planning", "sectors"}


def squad_context(conn, cut, args, offset, size):
    section = args.get("section")
    if section not in SQUAD_CONTEXT_SECTIONS:
        raise QueryError("invalid_arguments")
    managed = cut["managed_team_ea_id"]
    if managed is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    if args.get("team_id", managed) != managed or {"position", "player_id"} & args.keys():
        raise QueryError("scope_denied")
    if section in {"commission", "team_identity", "sectors"}:
        require_native_history_cut(conn, cut)
    return _squad_analysis(conn, cut, section, offset, size)


def _squad_analysis(conn, cut, section, offset, size):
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
        from .server_query_analysis import AnalysisQueryMixin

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
