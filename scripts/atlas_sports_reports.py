"""Read native Atlas sporting reports through the scoped Evolution catalog."""
from copy import deepcopy

from atlas.monthly_report_api import compact_report, markdown_download, report_period, validate_report_period
from atlas.monthly_reports import build_season_report
from atlas.player_attribute_markdown import attribute_markdown_download
from atlas.player_attribute_reports import SCOPES, _months, build_attribute_report
from atlas.semester_report import build_semester_report
from scripts.atlas_sports_readers import QueryError, fact, snapshot


SECTIONS = ("catalog", "summary", "months", "matches", "players", "player_months", "full", "markdown")
PERIOD_KEYS = {"month", "start_month", "end_month", "semester", "other_start_month", "other_end_month"}


def _selection(args):
    """Normalize a union before aggregation, never sum overlapping report totals."""
    section = args.get("section", "summary")
    performance = args["report"] == "performance"
    keys = PERIOD_KEYS.intersection(args)
    if (section == "catalog" and keys
            or "player_id" in args and section not in ("players", "player_months")
            or performance and ("scope" in args or "query" in args)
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
        validate_report_period(start, end)
        if "other_start_month" in args:
            left, right = args["other_start_month"], args["other_end_month"]
            validate_report_period(left, right)
            if left > end or right < start:
                raise QueryError("invalid_period")
            start, end = min(start, left), max(end, right)
    except ValueError:
        raise QueryError("invalid_period") from None
    return start, end


def _native(conn, cut, args, period, private_fields):
    scope = (conn, cut["career_id"], cut["season_index"], cut["id"])
    if args["report"] == "performance":
        return build_season_report(*scope)
    report = build_attribute_report(*scope, scope=args.get("scope", "professional"), search=args.get("query", ""),
                                    start_month=period[0] if period else None, end_month=period[1] if period else None)
    if not private_fields:
        # Redact before caching, rendering, pagination and evidence hashing.
        for player in report["players"]:
            del player["contract"], player["market"]
    return report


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
        yield from _text(attribute_markdown_download(report))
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


def _performance(season, args, period):
    section = args.get("section", "summary")
    full = section == "full"
    player_id = args.get("player_id")
    semester = build_semester_report(season, args["semester"]) if "semester" in args else None
    if semester is not None:
        months = semester["includedMonths"]
        if not months:
            return
        # The temporal screen exports the civil half, including months without fixtures.
        year = months[0][:4]
        if months[-1][:4] != year:
            raise QueryError("ambiguous_semester")
        period = (year + "-01", year + "-06") if args["semester"] == 1 else (year + "-07", year + "-12")
    selected = (report_period(season, *period, compare_previous_month="month" in args) if period else season)
    if not selected["months"] and (section != "markdown" or "month" in args):
        return
    if section == "markdown":
        # A standalone month uses the native preceding baseline, unlike a one-month interval.
        yield from _text(markdown_download(season if "month" in args else selected, args.get("month")))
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
                yield "players", player["playerEaId"], player, {"fixtures": view["fixtureCount"]}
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
                    yield "player_months", f"{pid}:{label}", {
                        "month": label, "identity": original.get("identity"), **player
                    }, {key: player[key] for key in ("minutes", "matchesWithRating", "matchesWithMinutes", "detailedMatches")}

def _project(report, cut, args, calendar, period, private_fields):
    performance = args["report"] == "performance"
    section = args.get("section", "summary")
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
                       units={"minutes": "minutes", "averageRating": "rating", "per90": "per_90_minutes",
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
                 "sections": [s for s in SECTIONS if performance or s != "matches"],
                 "periods": ["season", "month", "interval"] + (["semester"] if performance else []),
                 "scopes": list(SCOPES) if not performance else [], **quality}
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


def read_report(legacy, conn, cut, args, offset, size, *, revision, private_fields, cache):
    """One native source and one projection per session. Never keep a database connection open."""
    if legacy.player is not None:
        raise QueryError("scope_denied")
    if cut["managed_team_ea_id"] is None:
        return [], {"unavailable": True}, ["managed_team_missing"]
    period = _selection(args)
    key = (revision, private_fields, args["report"], args.get("scope"), args.get("query"),
           period if args["report"] == "attributes" else None)
    if cache.get("key") != key:
        cache.clear()
        native = _native(conn, cut, args, period, private_fields)
        if args["report"] == "performance":
            first = conn.execute("""SELECT MIN(career_date) FROM snapshots WHERE career_id=? AND season_index=?
                AND managed_team_ea_id=? AND (import_sequence,id)<=(?,?) AND career_date<=?""",
                (cut["career_id"], cut["season_index"], cut["managed_team_ea_id"],
                 cut["import_sequence"], cut["id"], cut["career_date"])).fetchone()[0]
            start = min([first[:7], *(m["month"] for m in native["months"])])
            calendar = _months(start, cut["career_date"][:7])
        else:
            calendar = native["availableMonths"]
        cache.update(key=key, native=native, calendar=calendar)
    if cache.get("query") != args:
        result = _project(cache["native"], cut, args, cache["calendar"], period, private_fields)
        cache.update(query=dict(args), result=result)
    rows, quality, warnings = cache["result"]
    return deepcopy(rows[offset:offset + size + 1]), deepcopy(quality), warnings.copy()
