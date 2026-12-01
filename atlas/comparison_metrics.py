"""Metric-aligned samples for player comparisons; values are never display-rounded.

Every composite uses the intersection of its component fixtures, and per-90
uses a further intersection with positive minutes from that same MatchStats.
"""
from __future__ import annotations

import math
from statistics import mean, median, pstdev
from typing import Any

from .commission import RELIABLE_GAMES as MIN_GAMES, RELIABLE_MINUTES as MIN_MINUTES
from .match_stats import aggregate_detailed_stats

COUNT_GROUPS = {
    "attack": ("goals_derived", "npk_goals", "assists", "npk_expected_goals", "expected_assists",
               "shots", "shots_on_target", "key_passes"),
    "passing": ("passes", "passes_completed", "passes_incomplete_derived", "passes_under_pressure",
                "passes_completed_under_pressure", "crosses_attempted", "crosses_delivered"),
    "possession": ("dribbles", "dribbles_completed", "possession_lost", "possession_won"),
    "defending": ("tackles", "interceptions", "blocks", "clearances", "offense_duels_attempted",
                  "offense_duels_won", "defense_duels_attempted", "defense_duels_won",
                  "aerial_duels_attempted", "aerial_duels_won"),
    "discipline": ("fouls_committed", "fouls_won", "yellow_card_events", "red_dismissals"),
    "goalkeeping": ("saves", "goals_conceded", "penalty_saves", "dives_at_feet", "saving_crosses"),
}
RATIOS = {
    "shot_accuracy": ("attack", ("shots_on_target", "shots")),
    "pass_accuracy": ("passing", ("passes_completed", "passes")),
    "pressure_pass_accuracy": ("passing", ("passes_completed_under_pressure", "passes_under_pressure")),
    "cross_accuracy": ("passing", ("crosses_delivered", "crosses_attempted")),
    "dribble_success": ("possession", ("dribbles_completed", "dribbles")),
    "offense_duel_success": ("defending", ("offense_duels_won", "offense_duels_attempted")),
    "defense_duel_success": ("defending", ("defense_duels_won", "defense_duels_attempted")),
    "aerial_duel_success": ("defending", ("aerial_duels_won", "aerial_duels_attempted")),
    "save_success": ("goalkeeping", ("saves", "goals_conceded")),
    "goal_conversion": ("derived", ("goals_derived", "shots")),
    "xa_per_key_pass": ("derived", ("expected_assists", "key_passes")),
}
COMPOSITES = {
    "goal_involvements": ("goals_derived", "assists"),
    "npkxg_plus_xa": ("npk_expected_goals", "expected_assists"),
    "finishing_balance": ("npk_goals", "npk_expected_goals"),
    "assist_balance": ("assists", "expected_assists"),
    "minutes_per_goal": ("minutes_played", "goals_derived"),
    "minutes_per_assist": ("minutes_played", "assists"),
    "minutes_per_involvement": ("minutes_played", "goals_derived", "assists"),
    "pressure_accuracy_gap": ("passes_completed_under_pressure", "passes_under_pressure", "passes_completed", "passes"),
}


def number(value: Any) -> float | None:
    return float(value) if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def _coverage(rows: list[dict[str, Any]], components: tuple[str, ...]) -> dict[str, Any]:
    minutes = sum(number(row.get("minutes_played")) or 0 for row in rows)
    return {"games": len(rows), "minutes": minutes, "fixtures": [row["fixture_id"] for row in rows],
            "components": list(components), "source": "matchstats",
            "smallSample": bool(rows) and (len(rows) < MIN_GAMES or minutes < MIN_MINUTES)}


def _sums(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> dict[str, float]:
    # Reuse the report accumulator on the already-aligned source sample.
    values = aggregate_detailed_stats([{key: row[key] for key in fields} for row in rows], precise=True)
    return {key: float(values.get(key, 0)) for key in fields}


def metric_value(rows: list[dict[str, Any]], key: str, components: tuple[str, ...], kind: str) -> dict[str, Any]:
    covered = [row for row in rows if all(number(row.get(field)) is not None for field in components)
               and (not key.startswith("minutes_per_") or (number(row.get("minutes_played")) or 0) > 0)]
    rates = [row for row in covered if (number(row.get("minutes_played")) or 0) > 0]
    coverage = _coverage(covered, components)
    rate_coverage = _coverage(rates, components + ("minutes_played",) if "minutes_played" not in components else components)

    def compute(sample: list[dict[str, Any]]) -> tuple[float | None, float | None]:
        if not sample:
            return None, None
        sums = _sums(sample, components)
        values = [sums[field] for field in components]
        if kind == "count":
            if key in ("finishing_balance", "assist_balance"):
                return values[0] - values[1], None
            return sum(values), None
        if key == "pressure_accuracy_gap":
            return ((100 * values[0] / values[1] - 100 * values[2] / values[3]) if values[1] > 0 and values[3] > 0 else None), None
        if key == "save_success":
            denominator = sum(values)
        elif key == "minutes_per_involvement":
            denominator = sum(values[1:])
        else:
            denominator = values[1]
        numerator = values[0]
        return (numerator / denominator * (100 if kind == "percent" else 1) if denominator > 0 else None), denominator

    total, denominator = compute(covered)
    rate_total, _ = compute(rates)
    per90 = (90 * rate_total / rate_coverage["minutes"]
             if kind == "count" and rate_total is not None and rate_coverage["minutes"] > 0 else None)
    reason = "missing_components" if not covered else "zero_denominator" if total is None else None
    return {**coverage, "total": total, "per90": per90, "value": per90 if kind == "count" else total,
            "denominator": denominator, "reason": reason,
            "rateReason": "missing_minutes" if covered and not rates else reason,
            "rateCoverage": rate_coverage}


def differences(first: float | None, second: float | None, *, signed: bool = False) -> dict[str, float | None]:
    if first is None or second is None:
        return {"absolute": None, "relative": None}
    delta = first - second
    return {"absolute": delta, "relative": 100 * delta / second
            if not signed and first >= 0 and second > 0 else None}


def comparison_metrics(samples: list[list[dict[str, Any]]], *, keeper: bool) -> list[dict[str, Any]]:
    definitions = [(key, group, (key,), "count") for group, keys in COUNT_GROUPS.items()
                   if group != "goalkeeping" or keeper for key in keys]
    definitions += [(key, group, fields, "ratio" if key == "xa_per_key_pass" else "percent")
                    for key, (group, fields) in RATIOS.items() if group != "goalkeeping" or keeper]
    definitions += [(key, "derived", fields, "minutes" if key.startswith("minutes_per_") else
                     "pp" if key == "pressure_accuracy_gap" else "count") for key, fields in COMPOSITES.items()]
    result = []
    for key, group, fields, kind in definitions:
        values = [metric_value(rows, key, fields, kind) for rows in samples]
        signed = key in ("finishing_balance", "assist_balance", "pressure_accuracy_gap")
        result.append({"metric": key, "group": group, "kind": kind, "signed": signed, "values": values,
                       "differences": {mode: differences(values[0][mode], values[1][mode], signed=signed)
                                       for mode in ("total", "per90")}})
    return result


def regularity(appearances: list[dict[str, Any]]) -> dict[str, Any]:
    ratings = [row["rating"] for row in appearances if row.get("rating") is not None]
    minutes = [row["minutes"] for row in appearances if number(row.get("minutes")) is not None]
    return {"games": len(appearances), "minutes": sum(minutes) if minutes else None,
            "minutesGames": len(minutes), "meanMinutes": mean(minutes) if minutes else None,
            "ratedGames": len(ratings), "meanRating": mean(ratings) if ratings else None,
            "medianRating": median(ratings) if ratings else None, "ratingStdDev": pstdev(ratings) if ratings else None,
            "bestRating": max(ratings) if ratings else None, "worstRating": min(ratings) if ratings else None,
            **{key: 100 * sum(test(value) for value in ratings) / len(ratings) if ratings else None
               for key, test in (("ratingAtLeast7", lambda v: v >= 7), ("ratingAtLeast8", lambda v: v >= 8),
                                 ("ratingBelow65", lambda v: v < 6.5))}}
