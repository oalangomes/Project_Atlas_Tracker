"""FC26 bit masks shared by snapshot reports and the read-only save audit.

The Live Editor v26.3.5 playstyles_enum.lua defines banks 1/2 for trait and
icontrait. Bank 2 bits >= 6 are hidden/CPU traits, not goalkeeper PlayStyles.
Names retain the source spelling rather than inventing game translations.
"""
from __future__ import annotations

import re
from typing import Any


NAMES = (
    ("Finesse Shot", "Chip Shot", "Power Shot", "Dead Ball", "Precision Header",
     "Acrobatic", "Low Driven Shot", "Game Changer", "Incisive Pass", "Pinged Pass",
     "Long Ball Pass", "Tiki Taka", "Whipped Pass", "Inventive", "Jockey", "Block",
     "Intercept", "Anticipate", "Slide Tackle", "Aerial Fortress", "Technical",
     "Rapid", "First Touch", "Trickster", "Press Proven", "Quick Step", "Relentless",
     "Long Throw", "Bruiser", "Enforcer"),
    ("GK Far Throw", "GK Footwork", "GK Cross Claimer", "GK Rush Out", "GK Far Reach", "GK Deflector"),
)


def _mask(value: Any, width: int) -> int | None:
    # No float conversion: masks must remain exact, non-negative integers.
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    if not re.fullmatch(r"[0-9]{1,10}", str(value).strip()):
        return None
    result = int(value)
    return result if result < 1 << width else None


def decode_playstyles(raw: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for level, prefix in (("regular", "trait"), ("plus", "icontrait")):
        masks = [_mask(raw.get(f"{prefix}{bank}"), width) for bank, width in ((1, 30), (2, 17))]
        known = sum(mask is not None for mask in masks)
        result[level] = {
            "state": "recorded" if known == 2 else "partial" if known else "absent",
            "items": [name + ("+" if level == "plus" else "")
                      for names, mask in zip(NAMES, masks) if mask is not None
                      for bit, name in enumerate(names) if mask & (1 << bit)],
            "raw": {f"{prefix}{bank}": mask for bank, mask in enumerate(masks, 1)},
            "excludedBits": (masks[1] & ~63) if masks[1] is not None else None,
        }
    return result


def compare_playstyles(initial: dict[str, Any] | None, current: dict[str, Any] | None,
                       comparable: bool) -> dict[str, Any]:
    before = decode_playstyles(initial or {})
    after = decode_playstyles(current or {})
    return {level: {"initial": before[level], "current": after[level],
                    "added": [x for x in after[level]["items"] if x not in before[level]["items"]]
                    if comparable and before[level]["state"] == after[level]["state"] == "recorded" else None,
                    "removed": [x for x in before[level]["items"] if x not in after[level]["items"]]
                    if comparable and before[level]["state"] == after[level]["state"] == "recorded" else None}
            for level in ("regular", "plus")}
