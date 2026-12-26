"""Read-side collective projections over one snapshot-bound sporting report."""

from collections import Counter

from .commission import assess_sample
from .comparison_metrics import RATIOS, differences, metric_value, regularity
from .fc26_save_comparison import SHOOTING_DEFENDING_FALLBACK_METRICS
from .match_stats import REPORT_COMPOSITES, REPORT_RATE_FIELDS, _evidence_class
from .monthly_report_api import validate_report_period
from .player_attribute_reports import _months
from .positions import CANONICAL_POSITIONS
from .report_player_statistics import player_statistics, strength_summary
from .report_rates import RATE_GROUPS, SAVE_PASS_FIELDS, SOURCE_LABELS
from .sporting_query_facts import QueryError


PRODUCTS = ("ranking", "comparison", "dossier", "consistency", "evolution", "opposition")
UNITS = ("total", "perGame", "perMinute", "per90")
COMPARISON_UNITS = (*UNITS, "percent")
DIRECTIONS = ("asc", "desc")
WINDOW_FIELDS = {"month", "start_month", "end_month", "semester"}
EVOLUTION_FIELDS = {"left_start_month", "left_end_month", "right_start_month", "right_end_month"}
RATE_FIELDS = {"foundation", "source", "unit"}
REQUIRED = {
    "ranking": RATE_FIELDS | {"metric", "direction"},
    "comparison": RATE_FIELDS | {"player_id", "other_player_id"},
    "dossier": {"player_id"},
    "consistency": set(),
    "evolution": RATE_FIELDS | EVOLUTION_FIELDS,
    "opposition": set(),
}
OPTIONAL = {"ranking": {"position"}, "consistency": {"position", "player_id"},
            "evolution": {"player_id"}, "opposition": {"player_id"}}
COLLECTIVE_FIELDS = frozenset({"product"} | WINDOW_FIELDS | set().union(*REQUIRED.values(), *OPTIONAL.values()))
METRIC_SOURCES = {
    "matchStats": frozenset(REPORT_RATE_FIELDS) - set(SAVE_PASS_FIELDS) | REPORT_COMPOSITES.keys(),
    "careerFile": frozenset(SAVE_PASS_FIELDS) | {field for field, _, _ in SHOOTING_DEFENDING_FALLBACK_METRICS},
    "officialDeltas": {"goals_derived", "assists"},
    "goalkeeperContext": {"saves", "goals_conceded", "goalsPrevented"},
}
PERCENT_METRICS = {
    "finalizacao": ("shot_accuracy", "goal_conversion"),
    "criacao": ("cross_accuracy",),
    "passes": ("pass_accuracy", "pressure_pass_accuracy"),
    "posse": ("dribble_success",),
    "defesa": (),
    "duelos": ("offense_duel_success", "defense_duel_success", "aerial_duel_success"),
    "disciplina": (),
    "goleiro": ("save_success",),
}


def _validate_months(start, end):
    try:
        validate_report_period(start, end)
    except (ValueError, TypeError):
        raise QueryError("invalid_period") from None


def normalize_collective(args):
    """Validate a product and exactly one compatible selection of its filters."""
    product = args.get("product")
    if not isinstance(product, str) or product not in PRODUCTS:
        raise QueryError("invalid_product")
    required = REQUIRED[product]
    keys = args.keys() - {"product"}
    optional = OPTIONAL.get(product, set())
    if product != "evolution":
        optional = optional | WINDOW_FIELDS
    if not required <= keys <= required | optional:
        raise QueryError("invalid_arguments")
    for field in keys & {"player_id", "other_player_id"}:
        if type(args[field]) is not int or not 0 < args[field] <= 2**63 - 1:
            raise QueryError("invalid_arguments")
    if product == "comparison" and args["player_id"] == args["other_player_id"]:
        raise QueryError("invalid_arguments")
    if "position" in keys and (not isinstance(args["position"], str) or args["position"] not in CANONICAL_POSITIONS):
        raise QueryError("invalid_arguments")
    if "direction" in keys and args["direction"] not in DIRECTIONS:
        raise QueryError("invalid_arguments")
    if RATE_FIELDS <= required:
        foundation, source, unit = (args[key] for key in ("foundation", "source", "unit"))
        if not all(isinstance(value, str) for value in (foundation, source, unit)):
            raise QueryError("invalid_arguments")
        units = UNITS if product == "ranking" else COMPARISON_UNITS
        if foundation not in RATE_GROUPS or source not in SOURCE_LABELS or unit not in units:
            raise QueryError("invalid_arguments")
        fields = _metric_fields(foundation, source, unit)
        if not fields or ("metric" in keys and (not isinstance(args["metric"], str) or args["metric"] not in fields)):
            raise QueryError("invalid_metric_source")
    if product == "evolution":
        left = (args["left_start_month"], args["left_end_month"])
        right = (args["right_start_month"], args["right_end_month"])
        _validate_months(*left)
        _validate_months(*right)
        if left[0] <= right[1] and right[0] <= left[1]:
            raise QueryError("overlapping_periods")
        if right[1] < left[0]:
            raise QueryError("invalid_period_order")
    else:
        window = keys.intersection(WINDOW_FIELDS)
        if window == {"month"}:
            _validate_months(args["month"], args["month"])
        elif window == {"start_month", "end_month"}:
            _validate_months(args["start_month"], args["end_month"])
        elif window == {"semester"}:
            if type(args["semester"]) is not int or args["semester"] not in (1, 2):
                raise QueryError("invalid_period")
        elif window:
            raise QueryError("invalid_period")
    return dict(args)


def collective_calendar(report, first_date, cutoff):
    """Include monitored months without completed fixtures, bounded by the selected cut."""
    first_month = (first_date or cutoff)[:7]
    start = min([first_month, *(entry["month"] for entry in report["months"])])
    return _months(start, cutoff[:7])


def rank(rows, unit, direction):
    """Competition ranks use the original metric, with stable IDs for exact ties."""
    if unit not in UNITS or direction not in DIRECTIONS:
        raise ValueError("invalid_ranking")
    ordered = sorted(rows, key=lambda row: row["playerEaId"] if "playerEaId" in row else row["id"])
    ordered.sort(key=lambda row: row[unit], reverse=direction == "desc")
    result = []
    for index, row in enumerate(ordered):
        if index == 0 or row[unit] != ordered[index - 1][unit]:
            place = index + 1
        result.append({**row, "rank": place})
    return result


def period_change(initial, final, *, percentage=False, signed=False):
    return differences(final, initial, signed=percentage or signed)


def _window(report, calendar, kind, start=None, end=None, semester=None):
    if semester is not None:
        months = [value for value in calendar if (1 if value[5:] <= "06" else 2) == semester]
    else:
        months = [value for value in calendar if start is None or start <= value <= end]
    cutoff = report["snapshotCareerDate"][:7]
    selected = [entry for entry in report["months"] if entry["month"] in months]
    fixtures = [match for month in selected for match in month["matches"]]
    if len({match["fixtureId"] for match in fixtures}) != len(fixtures):
        raise QueryError("duplicate_fixture")
    window = {"kind": kind, "startMonth": start, "endMonth": end, "semester": semester,
              "months": months, "partialMonths": [cutoff] if cutoff in months else [],
              "monthsWithoutMatches": sorted(set(months) - {entry["month"] for entry in selected if entry["matches"]}),
              "fixtureCount": len(fixtures)}
    return window, selected, fixtures


def _single_window(report, calendar, selection):
    if "month" in selection:
        return _window(report, calendar, "month", selection["month"], selection["month"])
    if "start_month" in selection:
        return _window(report, calendar, "interval", selection["start_month"], selection["end_month"])
    if "semester" in selection:
        return _window(report, calendar, "semester", semester=selection["semester"])
    return _window(report, calendar, "season")


def _profiles(months, ids=None, position=None):
    profiles = {}
    for month in months:
        for row in month["players"]:
            pid = row["playerEaId"]
            if ids is not None and pid not in ids:
                continue
            profile = profiles.setdefault(pid, {"identities": {}, "games": {}, "row": row, "unlinked": False})
            games = row.get("appearances") or ()
            identity = row.get("identity") or {}
            if identity.get("key"):
                profile["row"] = row
                profile["identities"][identity["key"]] = identity
            for game in games:
                if position is not None and game.get("position") != position:
                    continue
                if not identity.get("key"):
                    profile["unlinked"] = True
                    continue
                if profile["games"].setdefault(game["fixtureId"], game) != game:
                    raise QueryError("conflicting_player_fixture")
    for profile in profiles.values():
        identities = profile.pop("identities")
        games = profile.pop("games").values()
        profile["games"] = sorted(games, key=lambda game: (game.get("date") or "", game["fixtureId"]))
        profile["ambiguous"] = len(identities) > 1
        profile["identity"] = next(iter(identities.values())) if len(identities) == 1 else None
    return profiles


def _player(profile):
    row = profile["row"]
    return {"id": str(row["playerEaId"]), "playerEaId": row["playerEaId"], "name": row.get("name"),
            "identity": profile["identity"], "registeredPosition": row.get("position")}


def _reason(profile, selection):
    if profile is None:
        return "player_absent"
    if profile["ambiguous"]:
        return "ambiguous_identity"
    if profile["unlinked"]:
        return "identity_unavailable"
    if not profile["games"]:
        return "no_observed_position" if "position" in selection else "no_appearances"
    if profile["identity"] is None:
        return "identity_unavailable"
    return None


def _population(rows, *, unit="players"):
    reasons = Counter(reason for reason in rows if reason is not None)
    return {"unit": unit, "initial": len(rows), "eligible": len(rows) - sum(reasons.values()),
            "exclusions": dict(sorted(reasons.items()))}


def _metric_fields(foundation, source, unit):
    if unit == "percent":
        return PERCENT_METRICS[foundation] if source == "matchStats" else ()
    return tuple(field for field in RATE_GROUPS[foundation] if field in METRIC_SOURCES[source])


def _rate(statistics, field, selection):
    source, unit = selection["source"], selection["unit"]
    stats = (statistics or {}).get(source) or {}
    rate = stats.get("rates", {}).get(field)
    if rate is None:
        reason = "metric_minutes_missing" if field in stats.get("values", {}) else "metric_unavailable"
        return {"state": "unavailable", "value": None, "reason": reason}
    return {"state": "available", "value": rate[unit], "rate": rate,
            "sample": assess_sample(rate["minutes"], rate["games"])}


def _percent(games, detailed, field):
    result = metric_value(detailed, field, RATIOS[field][1], "percent")
    if result["value"] is None:
        return {"state": "unavailable", "value": None, "reason": result["reason"]}
    evidence = {key: result[key] for key in ("games", "minutes", "denominator")}
    evidence["coveragePct"] = 100 * result["games"] / len(games)
    return {"state": "available", "value": result["value"], "rate": evidence,
            "sample": assess_sample(result["minutes"], result["games"])}


def _ranking(profiles, selection):
    rows, exclusions = [], []
    source, unit, field = selection["source"], selection["unit"], selection["metric"]
    for profile in profiles.values():
        reason = _reason(profile, selection)
        metric = _rate(player_statistics(profile["games"]), field, selection) if reason is None else {}
        reason = reason or metric.get("reason")
        if reason is None and not _evidence_class(metric["rate"]["games"], metric["rate"]["minutes"])[
            "minimumLeaderboardSampleMet"
        ]:
            reason = "leaderboard_small_sample"
        row = {**_player(profile), "foundation": selection["foundation"], "metric": field, "source": source, "unit": unit,
               **metric, "state": "short_sample" if reason == "leaderboard_small_sample" else
               "unavailable" if reason else "available"}
        if reason:
            exclusions.append({**row, "reason": reason})
        else:
            rows.append({**row, unit: metric["value"]})
    ranked = [{key: value for key, value in row.items() if key != unit}
              for row in rank(rows, unit, selection["direction"])]
    return ranked + exclusions, _population([None] * len(ranked) + [row["reason"] for row in exclusions])


def _consistency(profiles, selection):
    rows = []
    for profile in profiles.values():
        reason = _reason(profile, selection)
        stats = regularity(profile["games"] if reason is None else [])
        reason = reason or (None if stats["ratedGames"] else "no_rated_appearances")
        rows.append({**_player(profile), **stats, "source": "matchStats_then_match_history", "unit": "rating",
                     "state": "unavailable" if reason else "available", "reason": reason})
    return rows, _population([row["reason"] for row in rows])


def _goalkeeper(profile):
    if profile is None:
        return None
    seen = {game["position"] == "GK" for game in profile["games"] if game.get("position")}
    if len(seen) > 1:
        return "mixed"
    if seen:
        return "keeper" if seen.pop() else "outfield"
    position = profile["row"].get("position")
    return ("keeper" if position == "GK" else "outfield") if position else None


def _series(profile, selection):
    reason = _reason(profile, selection)
    if reason is None and _goalkeeper(profile) == "mixed":
        reason = "mixed_goalkeeper_and_outfield"
    if reason is None and selection["foundation"] == "goleiro" and _goalkeeper(profile) != "keeper":
        reason = "goalkeeper_eligibility_unproven"
    games = profile["games"] if reason is None else []
    percentage = selection["unit"] == "percent"
    detailed = []
    if percentage:
        detailed = [{**game["detail"], "fixture_id": game["fixtureId"]} for game in games if game.get("detail")]
    statistics = player_statistics(games) if games and not percentage else {}
    metrics = {}
    for field in _metric_fields(selection["foundation"], selection["source"], selection["unit"]):
        if reason:
            metrics[field] = {"state": "unavailable", "value": None, "reason": reason}
        elif percentage:
            metrics[field] = _percent(games, detailed, field)
        else:
            metrics[field] = _rate(statistics, field, selection)
    if reason is None and not any(metric["state"] == "available" for metric in metrics.values()):
        reason = "no_covered_metrics"
    return metrics, reason


def _paired(left, right, selection, *, player_id=None):
    left_series, left_reason = _series(left, selection)
    right_series, right_reason = _series(right, selection)
    left_player, right_player = _player(left) if left else None, _player(right) if right else None
    evolution = selection["product"] == "evolution"
    reason = None
    if left_player and right_player:
        left_identity, right_identity = left_player["identity"], right_player["identity"]
        if evolution and left_identity and right_identity and left_identity["key"] != right_identity["key"]:
            reason = "identity_changed"
        elif {_goalkeeper(left), _goalkeeper(right)} == {"keeper", "outfield"}:
            reason = "mixed_goalkeeper_and_outfield"
    rows = []
    for field, left_metric in left_series.items():
        right_metric = right_series[field]
        problem = reason or left_metric.get("reason") or right_metric.get("reason")
        values = ((None, None) if problem else (left_metric["value"], right_metric["value"]))
        percentage = selection["unit"] == "percent"
        signed = percentage or field in {"npk_finishing_delta", "possession_balance", "goalsPrevented"}
        difference = period_change(*values, signed=signed) if evolution else differences(*values, signed=signed)
        rows.append({"id": f"{player_id}:{field}" if evolution else field, "metric": field,
                     "foundation": selection["foundation"], "source": selection["source"], "unit": selection["unit"],
                     "left": {"player": left_player, **left_metric}, "right": {"player": right_player, **right_metric},
                     "difference": difference, "differenceUnit": "percentage_points" if percentage else selection["unit"],
                     "state": "unavailable" if problem else "available", "reason": problem})
    return rows, (reason or left_reason, reason or right_reason)


def _dossier(profile, selection):
    reason = _reason(profile, selection)
    if reason:
        return [{**_player(profile), "state": "unavailable", "reason": reason}], _population([reason])
    stats = player_statistics(profile["games"])
    foundations = []
    for foundation, fields in RATE_GROUPS.items():
        evidence = []
        for source in SOURCE_LABELS:
            rates = (stats.get(source) or {}).get("rates", {})
            covered = [field for field in fields if field in rates]
            if covered:
                field = max(covered, key=lambda item: rates[item]["games"])
                evidence.append({"metric": field, "source": source, "rate": rates[field], "coveredMetrics": len(covered)})
        foundations.append({"foundation": foundation, "state": "available" if evidence else "unavailable",
                            "reason": None if evidence else "no_covered_metrics", "evidence": evidence})
    games = profile["games"]
    observed_roles = []
    for position in stats["positions"]:
        observed = [game for game in games if game.get("position") == position]
        minutes = [game["minutes"] for game in observed if game.get("minutes") is not None]
        observed_roles.append({"position": position, "games": len(observed), "gamesWithMinutes": len(minutes),
                               "minutes": sum(minutes) if minutes else None})
    row = {**_player(profile), "state": "available", "appearances": stats["appearances"], "minutes": stats["minutes"],
           "matchesWithMinutes": stats["matchesWithMinutes"], "observedPositions": stats["positions"],
           "registeredRole": profile["row"].get("role"), "recordedOverall": profile["row"].get("overall"),
           "observedRoles": observed_roles, "observedRoleSource": "trusted_actual_position",
           "regularity": regularity(games), "ratingSource": "matchStats_then_match_history",
           "strength": stats["strength"], "strengthSource": "matchStats_linked_snapshot_overall",
           "foundations": foundations,
           "detail": {"report": "performance", "section": "rates", "player_id": selection["player_id"],
                      **{key: value for key, value in selection.items() if key in WINDOW_FIELDS}}}
    return [row], _population([None])


def _opposition(profile, fixtures):
    row = _player(profile) if profile is not None else {"id": "team"}
    games = [game for game in profile["games"] if (game.get("minutes") or 0) > 0] if profile is not None else fixtures
    stats = strength_summary(games)
    reason = _reason(profile, {}) if profile is not None else None
    if reason:
        stats = strength_summary([])
    reason = reason or (None if stats["games"] else "no_paired_overalls")
    reasons = [reason] * len(games) if reason else [None] * stats["games"] + [
        "no_paired_overalls"
    ] * (stats["eligible"] - stats["games"])
    result = {**row, **stats, "source": "matchStats_linked_snapshot_overall", "unit": "overall_points",
              "state": "unavailable" if reason else "available", "reason": reason}
    return [result], _population(reasons, unit="player_fixtures" if profile is not None else "team_fixtures")


def project_collective(report, selection, *, calendar=None):
    """Apply one authorized, validated collective selection to a native report."""
    selection = normalize_collective(selection)
    product = selection["product"]
    if report is None:
        return {"product": product, "teamEaId": None, "windows": [], "populations": [],
                "warnings": ["managed_team_missing"], "rowCount": 0, "rows": []}
    calendar = sorted({entry["month"] for entry in report["months"]}) if calendar is None else calendar
    pid = selection.get("player_id")
    ids = ({pid, selection["other_player_id"]} if product == "comparison" else {pid} if pid else None)
    if product == "evolution":
        left_window, left_months, _ = _window(report, calendar, "initial", selection["left_start_month"],
                                              selection["left_end_month"])
        right_window, right_months, _ = _window(report, calendar, "final", selection["right_start_month"],
                                                selection["right_end_month"])
        left = _profiles(left_months, ids)
        right = _profiles(right_months, ids)
        rows, left_reasons, right_reasons = [], [], []
        for player_id in sorted(left.keys() | right.keys()):
            pairs, (left_reason, right_reason) = _paired(left.get(player_id), right.get(player_id), selection,
                                                         player_id=player_id)
            rows.extend(pairs)
            if player_id in left:
                left_reasons.append(left_reason)
            if player_id in right:
                right_reasons.append(right_reason)
        windows = [left_window, right_window]
        populations = [_population(left_reasons), _population(right_reasons)]
    else:
        window, months, fixtures = _single_window(report, calendar, selection)
        profiles = _profiles(months, ids, selection.get("position"))
        if product == "ranking":
            rows, population = _ranking(profiles, selection)
        elif product == "consistency":
            rows, population = _consistency(profiles, selection)
        elif product == "comparison":
            rows, reasons = _paired(profiles.get(pid), profiles.get(selection["other_player_id"]), selection)
            population = _population([reason for reason in reasons if reason != "player_absent"])
        elif product == "opposition" and (pid is None or pid in profiles):
            rows, population = _opposition(profiles.get(pid), fixtures)
        elif product == "dossier" and pid in profiles:
            rows, population = _dossier(profiles[pid], selection)
        else:
            rows, population = [], _population([])
        windows, populations = [window], [population]
    warnings = []
    if any(not window["months"] for window in windows):
        warnings.append("period_outside_observed_season")
    if not any(row["state"] == "available" for row in rows):
        warnings.append("no_available_rows")
    if pid is not None and not rows:
        warnings.append("player_absent")
    return {"product": product, "teamEaId": report.get("teamEaId"), "windows": windows, "populations": populations,
            "warnings": warnings, "rowCount": len(rows), "rows": rows}
