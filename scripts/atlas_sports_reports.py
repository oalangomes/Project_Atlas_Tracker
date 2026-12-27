"""Read native Atlas sporting reports through the scoped Evolution catalog."""
from copy import deepcopy

from atlas.collective_reports import (COLLECTIVE_FIELDS, COMPARISON_UNITS, METRIC_SOURCES, PERCENT_METRICS, PRODUCTS,
                                      UNITS, collective_calendar, normalize_collective, project_collective)
from atlas.monthly_report_api import compact_report, markdown_download
from atlas.player_attribute_markdown import attribute_markdown_download
from atlas.player_attribute_reports import SCOPES, _months
from atlas.report_player_statistics import period_player_statistics
from atlas.report_rates import GROUP_LABELS, RATE_GROUPS, SOURCE_LABELS
from atlas.semester_report import build_semester_report
from atlas.sporting_report_witness import witnessed_performance_report
from atlas.sporting_report_queries import (ATTRIBUTE_LANGUAGES, performance_interval, select_performance,
                                          semester_interval, snapshot_attributes)
from atlas.sporting_query_facts import require_native_history_cut
from scripts.atlas_sports_mcp import MAX_RESPONSE, encode, tool_result
from scripts.atlas_sports_readers import QueryError, fact, snapshot


SECTIONS = ("catalog", "summary", "months", "matches", "players", "player_months", "rates", "full", "markdown",
            "collective")
PERIOD_KEYS = {"month", "start_month", "end_month", "semester", "other_start_month", "other_end_month"}
_COLLECTIVE_CONTEXT = {"workspace", "career_id", "season_index", "snapshot_id", "report", "section"}
_LEGACY_FIELDS = PERIOD_KEYS | {"foundation", "player_id"}


def _selection(args):
    """Normalize a union before aggregation, never sum overlapping report totals."""
    section = args.get("section", "summary")
    performance = args["report"] == "performance"
    keys = PERIOD_KEYS.intersection(args)
    if section == "collective":
        if not performance:
            raise QueryError("invalid_arguments")
        return normalize_collective({key: value for key, value in args.items() if key not in _COLLECTIVE_CONTEXT})
    if (section == "catalog" and keys
            or (COLLECTIVE_FIELDS - _LEGACY_FIELDS).intersection(args)
            or "player_id" in args and section not in ("players", "player_months", "rates")
            or "foundation" in args and section != "rates"
            or section == "rates" and not performance
            or performance and ("scope" in args or "query" in args)
            or "language" in args and (performance or section != "markdown")
            or not performance and (section == "matches" or "semester" in args or "other_start_month" in args)):
        raise QueryError("invalid_arguments")
    if not keys or keys == {"semester"}:
        return None
    if keys == {"month"}:
        start = end = args["month"]
    elif keys in ({"start_month", "end_month"},
                  {"start_month", "end_month", "other_start_month", "other_end_month"}):
        start, end = args["start_month"], args["end_month"]
    else:
        raise QueryError("invalid_arguments")
    try:
        return performance_interval(start, end, other_start=args.get("other_start_month"),
                                    other_end=args.get("other_end_month"))
    except ValueError:
        raise QueryError("invalid_period") from None


def _native(conn, cut, args, period, private_fields):
    scope = (conn, cut["career_id"], cut["season_index"], cut["id"])
    return snapshot_attributes(*scope, scope=args.get("scope", "professional"), search=args.get("query", ""),
                               start_month=period[0] if period else None, end_month=period[1] if period else None,
                               private_fields=private_fields)


def _text(download):
    # Preserve every character including newlines across pages of the double-encoded transport.
    text = download["content"]
    for index, start in enumerate(range(0, len(text), 3000)):
        yield "markdown", index, {"fileName": download["fileName"], "index": index,
                                  "content": text[start:start + 3000]}, None


def _attributes(report, args, quality):
    section = args.get("section", "summary")
    player_id = args.get("player_id")
    full = section == "full"
    if section == "markdown":
        yield from _text(attribute_markdown_download(report, args.get("language", "pt-BR")))
        return
    if section == "summary" or full:
        yield "summary", "group", {k: v for k, v in report.items() if k not in ("players", "labels")}, None
    if section == "months" or full:
        for month in quality["selected_months"]:
            recorded = sum(m["state"] == "recorded" for p in report["players"] for m in p["months"]
                           if m["month"] == month)
            yield "months", month, {"month": month, "recorded": recorded,
                                    "absent": report["playerCount"] - recorded}, {"players": report["playerCount"]}
    for player in report["players"]:
        pid = player["playerEaId"]
        if player_id is not None and pid != player_id:
            continue
        if section == "players" or full:
            yield "players", pid, {k: v for k, v in player.items() if k != "months"}, None
        if section == "player_months" or full:
            for month in player["months"]:
                yield "player_months", f"{pid}:{month['month']}", {
                    "playerEaId": pid, "name": player["name"], "identity": player["identity"], **month
                }, {"comparableAttributes": month["comparison"]["comparableAttributes"]}


def _rates(months, args):
    """One bounded, independently signed group per player, foundation and source."""
    pid = args.get("player_id")
    selected = [{"players": [p for p in m["players"] if pid is None or p["playerEaId"] == pid]} for m in months]
    players = {}
    identities = {}
    for month in selected:
        for player in month["players"]:
            key = player["playerEaId"]
            players[key] = player
            if player.get("identity") and player.get("appearances"):
                identity = player["identity"]
                if identities.setdefault(key, identity)["key"] != identity["key"]:
                    raise QueryError("ambiguous_identity")
    groups = [args["foundation"]] if "foundation" in args else RATE_GROUPS
    for key, stats in sorted(period_player_statistics(selected).items()):
        for group in groups:
            for source in SOURCE_LABELS:
                rates = (stats.get(source) or {}).get("rates", {})
                fields = {k: rates[k] for k in RATE_GROUPS[group] if k in rates}
                if fields:
                    yield "rates", f"{key}:{group}:{source}", {
                        "playerEaId": key, "name": players[key]["name"], "identity": identities.get(key),
                        "foundation": group, "source": source, "rates": fields, "appearances": stats["appearances"],
                        "partial": any(r["games"] < stats["appearances"] for r in fields.values()),
                    }, {"appearances": stats["appearances"]}


def _player_rows(section, key, player, denominator):
    # Keep the consolidated rates in the parent. Page long fixture histories separately,
    # leaving space for the double-encoded receipt, cut and quality metadata.
    stats = player["statistics"]
    if not stats["fixtures"] or len(encode(tool_result(player))) <= MAX_RESPONSE - 8192:
        yield section, key, player, denominator
        return
    fixtures = stats["fixtures"]
    parts = {f"{section}:{key}:{i}": fixtures[i:i+16] for i in range(0, len(fixtures), 16)}
    summary = {k: v for k, v in stats.items() if k != "fixtures"}
    summary["fixtureParts"] = [f"fixtures:{part}" for part in parts]
    yield section, key, {**player, "statistics": summary}, denominator
    for part, games in parts.items():
        yield "fixtures", part, {"playerEaId": player["playerEaId"], "fixtures": games}, {"fixtures": len(games)}


def _performance(season, args, period):
    section = args.get("section", "summary")
    full = section == "full"
    player_id = args.get("player_id")
    semester = build_semester_report(season, args["semester"]) if "semester" in args else None
    if semester is not None:
        try:
            period = semester_interval(semester)
        except ValueError:
            raise QueryError("ambiguous_semester") from None
        if period is None:
            return
    selected = select_performance(season, *(period or ()), standalone_month="month" in args)
    if not selected["months"] and (section != "markdown" or "month" in args):
        return
    if section == "markdown":
        # A standalone month uses the native preceding baseline, unlike a one-month interval.
        yield from _text(markdown_download(season if "month" in args else selected, args.get("month")))
        return
    if section == "rates":
        yield from _rates(selected["months"], args)
        return
    view = compact_report(selected)
    if section == "summary" or full:
        summary = {k: v for k, v in view.items() if k not in ("months", "playerStatistics")}
        if semester is not None:
            summary.update({k: v for k, v in semester.items() if k != "players"})
        yield "summary", "team", summary, {"fixtures": view["fixtureCount"]}
    if section == "players" or full:
        if semester is not None:
            players = semester["players"]
        else:
            names = {p["playerEaId"]: p["name"] for m in view["months"] for p in m["players"]}
            players = ({"playerEaId": pid, "name": names[pid], "statistics": stats}
                       for pid, stats in sorted(view["playerStatistics"].items()))
        for player in players:
            if player_id is None or player_id == player["playerEaId"]:
                yield from _player_rows("players", player["playerEaId"], player, {"fixtures": view["fixtureCount"]})
    for month, native in zip(view["months"], selected["months"], strict=True):
        label = month["month"]
        if section == "months" or full:
            yield "months", label, {k: v for k, v in month.items() if k not in ("players", "matches")}, {
                "fixtures": len(month["matches"]), "results": month["resultCoverage"], "exports": month["exports"]}
        if section == "matches" or full:
            for match in month["matches"]:
                yield "matches", match["fixtureId"], match, None
        if section == "player_months" or full:
            for player, original in zip(month["players"], native["players"], strict=True):
                pid = player["playerEaId"]
                if player_id is None or player_id == pid:
                    yield from _player_rows("player_months", f"{pid}:{label}", {
                        "month": label, "identity": original.get("identity"), **player
                    }, {key: player[key] for key in ("minutes", "matchesWithRating", "matchesWithMinutes", "detailedMatches")})

def _project(report, cut, args, calendar, period, private_fields):
    performance = args["report"] == "performance"
    section = args.get("section", "summary")
    if section == "collective":
        return _collective(report, cut, period, calendar)
    last = cut["career_date"][:7]
    selected = [m for m in calendar if (not period or period[0] <= m <= period[1])
                and ("semester" not in args or (1 if m[5:] <= "06" else 2) == args["semester"])]
    quality = {"team_id": cut["managed_team_ea_id"], "selected_months": selected,
               "partial_months": [last] if last in selected else [], "cutoff": cut["career_date"]}
    warnings = []
    if performance:
        months = [m for m in report["months"] if m["month"] in selected]
        fixtures = [game["fixtureId"] for m in months for game in m["matches"]]
        if len(set(fixtures)) != len(fixtures):
            raise QueryError("duplicate_fixture")
        quality.update(competitions=sorted({name for m in months for name in m["competitions"]}),
                       competition_policy="all_completed_managed_including_friendlies",
                       fixtures=len(fixtures), fixture_key=["career_id", "fixtureId"],
                       results=sum(m["resultCoverage"] for m in months), exports=sum(m["exports"] for m in months),
                       months_without_matches=sorted(set(selected) - {m["month"] for m in months}),
                       units={"minutes": "minutes", "averageRating": "rating", "medianRating": "rating",
                              "ratingAtLeast7": "percent", "ratingAtLeast8": "percent", "ratingAtLeast9": "percent",
                              "per90": "per_90_minutes", "perMinute": "per_minute", "strength": "overall_points",
                              "perGame": "per_covered_game", "coveragePct": "percent_of_player_appearances",
                              "pointsPct": "percent", "possessionPct": "percent"})
        reader = "monthly_reports.build_season_report"
        if not fixtures:
            warnings.append("no_completed_managed_matches")
        if "semester" in args:
            quality["semester"] = args["semester"]
            reader += "+semester_report.build_semester_report"
        partial = quality["exports"] < len(fixtures) or quality["results"] < len(fixtures)
    else:
        reader = "player_attribute_reports.build_attribute_report"
        observed = {m["month"] for p in report["players"] for m in p["months"] if m["state"] == "recorded"}
        quality.update(scope=report["scope"], eligible_players=report["playerCount"],
                       months_without_observations=sorted(set(selected) - observed),
                       units={"comparison": "attribute_points", "age": "years"},
                       contracts="authorized" if private_fields else "withheld",
                       monthly_filter="detail_only", registration_date=cut["career_date"])
        warnings.extend(["season_comparison_and_registration_at_cut", "snapshot_playstyles_only",
                         "market_estimates_unavailable"])
        if not private_fields:
            warnings.append("contract_fields_withheld")
        partial = False
    source = snapshot(cut) | {"reader": reader, "team_id": cut["managed_team_ea_id"]}
    if section == "catalog":
        value = {"reports": ["performance", "attributes"], "availableMonths": calendar,
                 "sections": [s for s in SECTIONS if performance or s not in ("matches", "rates", "collective")],
                 "periods": ["season", "month", "interval"] + (["semester"] if performance else []),
                 "scopes": list(SCOPES) if not performance else [], **quality}
        if performance:
            value.update(foundations=GROUP_LABELS, rateFields=RATE_GROUPS, rateSources=SOURCE_LABELS,
                         collectiveProducts=list(PRODUCTS), collectiveUnits=list(COMPARISON_UNITS),
                         collectiveRankingUnits=list(UNITS),
                         collectiveRateFieldsBySource={source: sorted(fields) for source, fields in METRIC_SOURCES.items()},
                         collectiveMatchStatsPercentFields={group: list(fields) for group, fields in PERCENT_METRICS.items()
                                                            if fields})
        return [fact("catalog", value, "reports.catalog", source)], quality, warnings
    if not selected and performance:
        return [], quality, [*warnings, "period_outside_observed_season"]
    if not selected:
        warnings.append("period_outside_observed_season")
    items = (_performance(report, args, period) if performance else _attributes(report, args, quality))
    rows = []
    for group, key, value, denominator in items:
        incomplete = (partial or value.get("partial") or value.get("state") == "absent"
                      or value.get("currentRecorded") is False or bool(quality["partial_months"]))
        rows.append(fact(f"{group}:{key}", value, f"reports.{args['report']}.{group}", source,
                         kind="deterministic_calculation", denominator=denominator,
                         coverage="partial" if incomplete else "available"))
    return rows, quality, warnings


def _collective(report, cut, selection, calendar):
    result = project_collective(report, selection, calendar=calendar)
    items = result["rows"]
    summary = {key: value for key, value in result.items() if key != "rows"}
    quality = {"team_id": cut["managed_team_ea_id"], "cutoff": cut["career_date"],
               "windows": result["windows"], "populations": result["populations"],
               "unavailable": not any(item["state"] == "available" for item in items)}
    source = snapshot(cut) | {"reader": "collective_reports.project_collective",
                              "team_id": cut["managed_team_ea_id"]}
    product = result["product"]
    partial = any(window["partialMonths"] for window in result["windows"])
    rows = []
    for item in items:
        incomplete = partial or item["state"] != "available" or _collective_incomplete(item)
        rows.append(fact(f"collective:{item['id']}", item, f"reports.performance.collective.{product}", source,
                         kind="deterministic_calculation", unit=item.get("unit"),
                         denominator=_collective_denominator(item), coverage="partial" if incomplete else "available"))
    incomplete = quality["unavailable"] or any(row["coverage"] == "partial" for row in rows)
    header = fact("collective:summary", summary, f"reports.performance.collective.{product}.summary", source,
                  kind="deterministic_calculation", denominator={"populations": result["populations"]},
                  coverage="partial" if incomplete else "available")
    return [header, *rows], quality, result["warnings"]


def _collective_denominator(item):
    if "left" in item:
        return {side: _collective_denominator(item[side]) for side in ("left", "right")}
    evidence = item.get("rate") or item.get("regularity") or item
    denominator = {key: evidence[key] for key in ("eligible", "games", "ratedGames", "minutes", "denominator")
                   if key in evidence}
    return denominator or None


def _collective_incomplete(item):
    if "left" in item:
        return any(_collective_incomplete(item[side]) for side in ("left", "right"))
    evidence = item.get("rate") or item
    return (evidence.get("coveragePct", 100) < 100
            or "ratedGames" in item and item["ratedGames"] < item["games"]
            or "eligible" in item and (item["games"] < item["eligible"] or item["partial"] > 0)
            or any(group["state"] != "available" for group in item.get("foundations", ())))


def read_report(legacy, conn, cut, args, offset, size, *, revision, private_fields, cache):
    """One native source and one projection per session. Never keep a database connection open."""
    if legacy.player is not None:
        raise QueryError("scope_denied")
    period = _selection(args)
    if cut["managed_team_ea_id"] is None:
        cache.clear()
        if args.get("section") == "collective":
            rows, quality, warnings = _collective(None, cut, period, None)
            return rows[offset:offset + size + 1], quality, warnings
        return [], {"unavailable": True}, ["managed_team_missing"]
    if args.get("section") == "collective":
        require_native_history_cut(conn, cut)
    key = (revision, private_fields, args["report"], args.get("scope"), args.get("query"),
           period if args["report"] == "attributes" else None)
    if cache.get("key") != key:
        cache.clear()
        if args["report"] == "performance":
            native, first, witness = witnessed_performance_report(conn, cut["career_id"], cut["season_index"], cut["id"])
            calendar = collective_calendar(native, first, cut["career_date"])
            cache["source_witness"] = witness
        else:
            native = _native(conn, cut, args, period, private_fields)
            calendar = native["availableMonths"]
        cache.update(key=key, native=native, calendar=calendar)
    if cache.get("query") != args:
        result = _project(cache["native"], cut, args, cache["calendar"], period, private_fields)
        cache.update(query=dict(args), result=result)
    rows, quality, warnings = cache["result"]
    return deepcopy(rows[offset:offset + size + 1]), deepcopy(quality), warnings.copy()
