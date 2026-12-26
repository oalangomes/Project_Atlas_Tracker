"""Individual statistics from the appearances in one sporting report cut."""
from __future__ import annotations

from collections import defaultdict
from statistics import mean, median
from typing import Any

from .goalkeeper_metrics import summarize_keeper_matches
from .match_stats import aggregate_detailed_stats
from .report_rates import SAVE_PASS_FIELDS as SAVE_PASS_FIELDS


_DELTA_FIELDS = {"goals": "goals_derived", "assists": "assists"}
RATING_THRESHOLDS = (7, 8, 9)


def recorded_rating(value: Any) -> float | None:
    return value if type(value) in (int, float) and 0 < value <= 10 else None


def rating_distribution(ratings: list[float]) -> dict[str, Any]:
    """One valid grade per appearance. A 9 contributes to all three cumulative thresholds."""
    hits = {f"ratingAtLeast{cut}": sum(value >= cut for value in ratings) for cut in RATING_THRESHOLDS}
    return {"medianRating": median(ratings) if ratings else None, "counts": hits,
            **{key: 100 * count / len(ratings) if ratings else None for key, count in hits.items()}}


def fixture_strength(detail, team, opponent):
    """Use the sides that played, with OVR from the linked export snapshot only."""
    if not detail or not detail.get("snapshotId") or not team or not opponent or team == opponent:
        return None
    sides = {row["teamIndex"]: row["teamEaId"] for row in detail["teams"]}
    if len(sides) != 2 or set(sides.values()) != {team, opponent}:
        return None
    participants = {team: {}, opponent: {}}
    for row in detail["players"]:
        minutes = row["stats"].get("minutes_played")
        if type(minutes) not in (int, float) or not 0 < minutes < float("inf"):
            continue
        side, pid = sides.get(row["teamIndex"]), row["playerEaId"]
        if side is None or pid in participants[team] or pid in participants[opponent]:
            return None
        participants[side][pid] = row.get("overall")
    result = {"snapshotId": detail["snapshotId"]}
    for label, club in (("own", team), ("opponent", opponent)):
        values = participants[club].values()
        valid = [v for v in values if type(v) in (int, float) and 0 < v <= 99]
        result[label] = {"average": mean(valid) if valid else None, "known": len(valid), "played": len(values)}
    return result if all(participants.values()) else None


def strength_summary(games):
    """Each fixture weighs once; use the same games on both sides of the comparison."""
    pairs = [s for game in games if (s := game.get("strength"))
             and all(s[k]["average"] is not None for k in ("own", "opponent"))]
    own = mean(s["own"]["average"] for s in pairs) if pairs else None
    rival = mean(s["opponent"]["average"] for s in pairs) if pairs else None
    return {"own": own, "opponent": rival, "gap": rival - own if pairs else None,
            "games": len(pairs), "eligible": len(games),
            "partial": sum(any(s[k]["known"] < s[k]["played"] for k in ("own", "opponent")) for s in pairs)}

# These ratios are recalculated by the same function that serves MatchStats.
# A ratio is available only when its inputs cover the whole source sample.
_DERIVED_FIELDS = (
    "pass_accuracy_pct_derived", "pressure_pass_accuracy_pct", "cross_success_pct_derived",
    "dribble_success_pct_derived", "stand_tackle_success_pct_derived", "slide_tackle_success_pct_derived",
    "offense_duel_success_pct_derived", "defense_duel_success_pct_derived", "aerial_duel_success_pct_derived",
    "combined_duel_success_pct", "save_success_pct_derived", "shot_on_target_pct", "xg_per_shot",
    "xg_plus_xa", "xg_plus_xa_per90", "possession_balance", "npk_finishing_delta",
)


def _source_statistics(rows: list[dict[str, Any]], appearances: int | None = None, *, linked=False) -> dict[str, Any]:
    summary = aggregate_detailed_stats(rows, include_rates=True, report_appearances=appearances)
    coverage = dict(summary["metricCoverage"])
    if linked:
        # Time belongs to the appearance, not to the save counters or the snapshot delta.
        coverage.pop("minutes_played", None)
    for key in _DERIVED_FIELDS:
        if summary.get(key) is not None:
            coverage[key] = summary["matches"]
    return {"matches": summary["matches"], "values": {key: summary[key] for key in coverage},
            "coverage": coverage, "rates": summary["rates"]}


def _linked_row(item, counters):
    minutes = (item.get("detail") or {}).get("minutes_played")
    if minutes is None:
        minutes = item.get("minutes")
    if minutes is None:
        minutes = item.get("historyMinutes")
    return {**counters, "minutes_played": minutes}


def player_statistics(appearances: list[dict[str, Any]]) -> dict[str, Any]:
    # A fixture may recur in different snapshots, but contributes at most once.
    unique = {item["fixtureId"]: item for item in appearances}
    games = sorted(unique.values(), key=lambda item: (item.get("date") or "", item["fixtureId"]))
    exported = [item["detail"] for item in games if item.get("detail")]
    saved = [_linked_row(item, item["saveStats"]) for item in games if item.get("saveStats")]
    deltas = []
    for item in games:
        delta = item.get("reconstructed") or {}
        counts = {target: delta[key] for key, target in _DELTA_FIELDS.items() if delta.get(key) is not None}
        if counts:
            deltas.append(_linked_row(item, counts))
    keeper_sides = [item["goalkeeperContext"] for item in games if item.get("goalkeeperContext")]
    keeper = summarize_keeper_matches(keeper_sides, report_appearances=len(games)) if keeper_sides else None
    recorded_minutes = [item["minutes"] for item in games if item.get("minutes") is not None]
    ratings = [value for item in games if (value := recorded_rating(item.get("rating"))) is not None]
    return {
        "appearances": len(games),
        "minutes": sum(recorded_minutes) if recorded_minutes else None,
        "matchesWithMinutes": len(recorded_minutes),
        "averageRating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "matchesWithRating": len(ratings),
        "regularity": rating_distribution(ratings),
        "strength": strength_summary([g for g in games if (g.get("minutes") or 0) > 0]),
        "positions": sorted({item["position"] for item in games if item.get("position")}),
        "matchStats": _source_statistics(exported, len(games)),
        "careerFile": _source_statistics(saved, len(games), linked=True),
        "officialDeltas": _source_statistics(deltas, len(games), linked=True),
        "goalkeeperContext": keeper,
        "fixtures": [{key: item.get(key) for key in ("fixtureId", "date", "opponent", "competition",
                                                       "minutes", "rating", "position", "historyMinutes", "historyRating",
                                                       "observationSnapshotId", "strength")}
                     | {"hasMatchStats": bool(item.get("detail")), "hasCareerFile": bool(item.get("saveStats")),
                        "hasOfficialDelta": bool(item.get("reconstructed")),
                        "detailedMinutes": (item.get("detail") or {}).get("minutes_played"),
                        "detailedRating": recorded_rating((item.get("detail") or {}).get("game_rating"))}
                     for item in games],
    }


def period_player_statistics(months: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Recompute statistics from fixture rows, including weighted ratios across months."""
    appearances: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for month in months:
        for player in month["players"]:
            appearances[player["playerEaId"]].extend(player.get("appearances") or [])
    return {player_id: player_statistics(games) for player_id, games in appearances.items()}
