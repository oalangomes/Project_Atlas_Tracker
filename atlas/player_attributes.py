"""Recorded FC26 attributes, shared by comparison profiles and development reports."""
from __future__ import annotations

import math
from typing import Any, Mapping


ATTRIBUTE_GROUPS = {
    "pace": ("acceleration", "sprint_speed", "agility", "balance"),
    "technique": ("ball_control", "dribbling", "finishing", "shot_power", "long_shots", "volleys",
                  "penalties", "crossing", "free_kick_accuracy", "curve"),
    "buildUp": ("vision", "short_passing", "long_passing", "positioning", "reactions", "composure"),
    "defending": ("interceptions", "heading_accuracy", "defensive_awareness", "standing_tackle",
                  "sliding_tackle", "aggression"),
    "physical": ("jumping", "stamina", "strength"),
    "goalkeeping": ("gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning"),
}
ATTRIBUTE_KEYS = tuple(key for fields in ATTRIBUTE_GROUPS.values() for key in fields)
VALUE_KEYS = ("overall", "potential", *ATTRIBUTE_KEYS)


def nonnegative_integer(value: Any, maximum: int | None = None) -> int | None:
    try:
        result = float(value) if value not in (None, "") and not isinstance(value, bool) else math.nan
        if math.isfinite(result) and result.is_integer() and result >= 0 and (maximum is None or result <= maximum):
            return int(result)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def recorded_attributes(raw: Mapping[str, Any]) -> dict[str, int | None]:
    """Read one source only; zero survives and absent/invalid values stay null."""
    return {key: nonnegative_integer(raw.get(key), 99) for key in ATTRIBUTE_KEYS}
