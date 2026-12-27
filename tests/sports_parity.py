"""Strict, symmetric primitives for independent sports product comparisons."""
from datetime import date
import json
import math
import re


def index_unique(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            raise ValueError("duplicate_key")
        result[identity] = row
    return result


_MISSING = object()


def _differences(left, right, path=()):
    if type(left) is not type(right):
        yield path, left, right
        return
    if isinstance(left, dict):
        for index, key in enumerate(sorted(left.keys() | right.keys()), 1):
            child = path + ((key, index),)
            yield from _differences(left.get(key, _MISSING), right.get(key, _MISSING), child)
    elif isinstance(left, list):
        if len(left) != len(right):
            yield path, left, right
        for index, (a, b) in enumerate(zip(left, right)):
            yield from _differences(a, b, path + (index,))
    elif left != right:
        yield path, left, right


def _path(segments, *, safe=False):
    return "".join(f"[{segment}]" if isinstance(segment, int)
                   else f".{segment[0]}" if not safe or segment[0] in _SAFE_FIELDS
                   else f".<field#{segment[1]}>" for segment in segments)


def diff(left, right, path="$"):
    return [path + _path(segments) for segments, _, _ in _differences(left, right)]


_SAFE_FIELDS = {
    "appearance", "appearances", "averageRating", "comparison", "competition", "content",
    "coverage", "date", "denominator", "detailedMatches", "exports", "fileName", "fixtureCount",
    "fixtureId", "fixtures", "games", "minutes", "month", "partial", "playerCount", "pointsPct",
    "rank", "ranking", "rates", "statistics", "strength", "teamStats", "value", "values",
}
_SAFE_ENTITIES = {
    "summary": r"team|group", "players": r"[0-9]{1,12}", "matches": r"[0-9]{1,12}",
    "months": r"[0-9]{4}-[0-9]{2}", "player_months": r"[0-9]{1,12}:[0-9]{4}-[0-9]{2}",
    "markdown": r"download", "rates": r"[0-9]{1,12}",
}


def compare_report_details(left_rows, right_rows):
    """Return safe path/side/type diagnostics without including compared values."""
    def entity(row):
        return row["section"], type(row["key"]).__name__, row["key"]

    left, right = index_unique(left_rows, entity), index_unique(right_rows, entity)
    details = []
    shared = left.keys() & right.keys()
    # Compare relative order among shared fixtures. Missing fixtures are reported by entity below.
    left_matches = (key for key in left if key[0] == "matches" and key in shared)
    right_matches = (key for key in right if key[0] == "matches" and key in shared)
    for index, (a, b) in enumerate(zip(left_matches, right_matches, strict=True)):
        if a != b:
            details.append({"path": f"$.matches.order[{index}]", "side": "both", "type": f"{a[1]}/{b[1]}"})
    for index, key in enumerate(sorted(left.keys() | right.keys(), key=str), 1):
        section, kind, identity = key
        label = f"$.<entity#{index}>"
        if section in _SAFE_ENTITIES:
            display = (str(identity) if kind in ("int", "str")
                       and re.fullmatch(_SAFE_ENTITIES[section], str(identity)) else f"<key#{index}>")
            label = f"$.{section}[{display}]"
        av = left[key]["value"] if key in left else _MISSING
        bv = right[key]["value"] if key in right else _MISSING
        for segments, av, bv in _differences(av, bv):
            side = "both" if av is not _MISSING and bv is not _MISSING else "left" if av is not _MISSING else "right"
            details.append({"path": label + _path(segments, safe=True), "side": side,
                            "type": f"{type(av).__name__}/{type(bv).__name__}" if side == "both"
                            else type(av if side == "left" else bv).__name__})
    return details


def strict_json_loads(text):
    def reject(value):
        raise ValueError("non_finite_json_number")
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_json_key")
            result[key] = value
        return result
    value = json.loads(text, parse_constant=reject, object_pairs_hook=object_pairs)
    def validate(item):
        if isinstance(item, float) and not math.isfinite(item):
            raise ValueError("non_finite_json_number")
        if isinstance(item, dict):
            for child in item.values():
                validate(child)
        elif isinstance(item, list):
            for child in item:
                validate(child)
    validate(value)
    return value


def recompose_fixture_parts(rows):
    """Join the native fixture parts, retaining every other report row."""
    parents = index_unique(
        (row for row in rows if row["section"] in ("players", "player_months")),
        lambda row: f"{row['section']}:{row['key']}",
    )
    children = {}
    parts = index_unique((row for row in rows if row["section"] == "fixtures"), lambda row: row["key"])
    for key, row in parts.items():
        parent_key, sep, offset = key.rpartition(":")
        if not sep or not offset.isascii() or not offset.isdecimal() or str(int(offset)) != offset:
            raise ValueError("invalid_fixture_part_key")
        if parent_key not in parents:
            raise ValueError("orphan_fixture_part")
        value = row["value"]
        if value.keys() != {"playerEaId", "fixtures"}:
            raise ValueError("invalid_fixture_part_fields")
        parent = parents[parent_key]
        athlete = parent["value"].get("playerEaId")
        if type(athlete) is not int or type(value["playerEaId"]) is not int or value["playerEaId"] != athlete:
            raise ValueError("fixture_part_player_mismatch")
        children.setdefault(parent_key, []).append((int(offset), f"fixtures:{key}", value["fixtures"]))
    rebuilt = {}
    for parent_key, row in parents.items():
        statistics = row["value"].get("statistics", {})
        actual = sorted(children.get(parent_key, []))
        if "fixtureParts" not in statistics and not actual:
            continue
        if (not actual or "fixtures" in statistics
                or statistics.get("fixtureParts") != [child_id for _, child_id, _ in actual]):
            raise ValueError("fixture_part_mismatch")
        athlete = row["value"]["playerEaId"]
        month = row["value"].get("month") if row["section"] == "player_months" else None
        if row["section"] == "player_months":
            if type(month) is not str or re.fullmatch(_SAFE_ENTITIES["months"], month) is None:
                raise ValueError("fixture_part_month_mismatch")
            expected_parent = f"{athlete}:{month}"
        else:
            expected_parent = str(athlete)
        if row["key"] != expected_parent:
            raise ValueError("fixture_part_player_mismatch")
        fixtures = []
        fixture_ids = set()
        for offset, _, part_fixtures in actual:
            if offset != len(fixtures):
                raise ValueError("fixture_part_order")
            if not isinstance(part_fixtures, list) or not part_fixtures:
                raise ValueError("empty_fixture_part")
            for fixture in part_fixtures:
                fixture_id = fixture.get("fixtureId")
                if fixture_id is None or fixture_id in fixture_ids:
                    raise ValueError("fixture_id_mismatch")
                if month is not None:
                    day = fixture.get("date")
                    try:
                        canonical_day = date.fromisoformat(day).isoformat()
                    except (TypeError, ValueError):
                        raise ValueError("fixture_part_month_mismatch") from None
                    if day != canonical_day or day[:7] != month:
                        raise ValueError("fixture_part_month_mismatch")
                fixture_ids.add(fixture_id)
                fixtures.append(fixture)
        stats = {key: value for key, value in statistics.items() if key != "fixtureParts"}
        rebuilt[parent_key] = row | {"value": row["value"] | {"statistics": stats | {"fixtures": fixtures}}}
    return [rebuilt.get(f"{row['section']}:{row['key']}", row) for row in rows if row["section"] != "fixtures"]


def recompose_markdown(rows):
    """Rebuild exact download while checking stable fileName and integer indices."""
    def markdown_index(row):
        value = row["index"]
        if type(value) is not int:
            raise ValueError("invalid_markdown_index")
        return value
    indexed = index_unique(rows, markdown_index)
    if set(indexed) != set(range(len(indexed))):
        raise ValueError("markdown_index_gap")
    names = {row["fileName"] for row in rows}
    if len(names) != 1:
        raise ValueError("markdown_filename_mismatch")
    return {"fileName": names.pop(), "content": "".join(indexed[i]["content"] for i in range(len(indexed)))}
