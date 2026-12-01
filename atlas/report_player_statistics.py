"""Individual statistics from the appearances in one sporting report cut."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from .goalkeeper_metrics import summarize_keeper_matches
from .match_stats import aggregate_detailed_stats


SAVE_PASS_FIELDS = ("through_passes_completed", "lobbed_through_passes_completed",
                    "ground_passes_completed", "lobbed_passes_completed", "set_piece_passes_completed")
_DELTA_FIELDS = {"goals": "goals_derived", "assists": "assists"}

# These ratios are recalculated by the same function that serves MatchStats.
# A ratio is available only when its inputs cover the whole source sample.
_DERIVED_FIELDS = (
    "pass_accuracy_pct_derived", "pressure_pass_accuracy_pct", "cross_success_pct_derived",
    "dribble_success_pct_derived", "stand_tackle_success_pct_derived", "slide_tackle_success_pct_derived",
    "offense_duel_success_pct_derived", "defense_duel_success_pct_derived", "aerial_duel_success_pct_derived",
    "combined_duel_success_pct", "save_success_pct_derived", "shot_on_target_pct", "xg_per_shot",
    "xg_plus_xa", "xg_plus_xa_per90", "possession_balance",
)


def _source_statistics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary = aggregate_detailed_stats(rows)
    coverage = dict(summary["metricCoverage"])
    for key in _DERIVED_FIELDS:
        if summary.get(key) is not None:
            coverage[key] = summary["matches"]
    return {"matches": summary["matches"], "values": {key: summary[key] for key in coverage},
            "coverage": coverage}


def player_statistics(appearances: list[dict[str, Any]]) -> dict[str, Any]:
    # A fixture may recur in different snapshots, but contributes at most once.
    unique = {item["fixtureId"]: item for item in appearances}
    games = sorted(unique.values(), key=lambda item: (item.get("date") or "", item["fixtureId"]))
    exported = [item["detail"] for item in games if item.get("detail")]
    saved = [item["saveStats"] for item in games if item.get("saveStats")]
    deltas = [{target: item["reconstructed"][source] for source, target in _DELTA_FIELDS.items()
               if item["reconstructed"].get(source) is not None}
              for item in games if item.get("reconstructed")]
    keeper_sides = [item["goalkeeperContext"] for item in games if item.get("goalkeeperContext")]
    recorded_minutes = [item["minutes"] for item in games if item.get("minutes") is not None]
    ratings = [item["rating"] for item in games if item.get("rating") is not None]
    return {
        "appearances": len(games),
        "minutes": sum(recorded_minutes) if recorded_minutes else None,
        "matchesWithMinutes": len(recorded_minutes),
        "averageRating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "matchesWithRating": len(ratings),
        "positions": sorted({item["position"] for item in games if item.get("position")}),
        "matchStats": _source_statistics(exported), "careerFile": _source_statistics(saved),
        "officialDeltas": _source_statistics(deltas),
        "goalkeeperContext": summarize_keeper_matches(keeper_sides) if keeper_sides else None,
        "fixtures": [{key: item.get(key) for key in ("fixtureId", "date", "opponent", "competition",
                                                       "minutes", "rating", "position", "historyMinutes", "historyRating",
                                                       "observationSnapshotId")}
                     | {"hasMatchStats": bool(item.get("detail")), "hasCareerFile": bool(item.get("saveStats")),
                        "hasOfficialDelta": bool(item.get("reconstructed")),
                        "detailedMinutes": (item.get("detail") or {}).get("minutes_played"),
                        "detailedRating": (item.get("detail") or {}).get("game_rating")}
                     for item in games],
    }


def period_player_statistics(months: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Recompute statistics from fixture rows, including weighted ratios across months."""
    appearances: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for month in months:
        for player in month["players"]:
            appearances[player["playerEaId"]].extend(player.get("appearances") or [])
    return {player_id: player_statistics(games) for player_id, games in appearances.items()}
