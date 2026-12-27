"""CT-03, ARGILA H/184. Run only with Atlas stopped. No save, finance model or presentation overlays."""
import argparse
from contextlib import closing
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from atlas.db import open_logical_read
from atlas.server_http import ApiHandler
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import MAX_RESPONSE, SportsTools, encode, tool_result
from scripts.qualify_intelligence_window import ClosedAuthority, closed_file


def screen_payload(path, route="", **params):
    """Exercise the actual report handlers with a read-only connection and capture their JSON before transport."""
    handler = ApiHandler.__new__(ApiHandler)
    handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=path), player_finance=None))
    handler.path = "/api/careers/1/sporting-reports" + route
    handler._presentation_payload = lambda payload: payload
    result = []
    handler._json = lambda payload, **kwargs: result.append(payload)
    query = {"season_index": ["2"], "snapshot_id": ["184"]} | {k: [str(v)] for k, v in params.items()}
    with patch("atlas.server_http.open_logical_read", partial(open_logical_read, immutable=True)):
        handler._api_get(handler.path, query)
    return result[0]


def qualify(api):
    screen = partial(screen_payload, api.database)
    scope = dict(workspace=api.legacy.workspace, career_id=1, season_index=2, snapshot_id=184)
    tool = "get_sporting_report"
    event = Event()
    revision = api.call("get_career_context", scope, event)["context"]["data_revision"]
    checks = []

    def read(**params):
        query = scope | params | {"expected_revision": revision}
        rows = {}
        pages = 0
        while True:
            page = api.call(tool, query, event)
            assert page["status"] in ("ok", "partial", "empty"), page.get("error")
            assert page["context"]["data_revision"] == revision and len(encode(tool_result(page))) <= MAX_RESPONSE
            pages += 1
            for item, proof in zip(page["data"]["items"], page["provenance"], strict=True):
                assert item["reference_id"] == proof["reference_id"] and item["item_id"] not in rows
                rows[item["item_id"]] = item["value"]
            cursor = page["data"]["next_cursor"]
            if not cursor:
                break
            query["cursor"] = cursor
        check = {"query": params, "pages": pages, "items": len(rows), "status": page["status"]}
        if rows:
            receipt = dict(tool=tool, data_revision=revision, query_parameters=page["context"]["query_parameters"],
                           item_id=proof["item_id"], reference_id=proof["reference_id"])
            assert api.call("get_data_provenance", receipt, event)["data"]["verified"]
            check["last_verified"] = receipt["reference_id"]
        checks.append(check)
        return rows

    month = "2026-12"
    performance = dict(report="performance", month=month)
    native = screen(month=month)["months"][0]
    full = read(**performance, section="full")
    for game in native["matches"]:
        assert full[f"matches:{game['fixtureId']}"] == game
    for player in native["players"]:
        row = full[f"player_months:{player['playerEaId']}:{month}"]
        assert all(row[k] == v for k, v in player.items())
    sample = full["player_months:259677:2026-12"]
    text = "".join(row["content"] for row in read(**performance, section="markdown").values())
    assert text == screen(month=month, format="markdown")["content"]
    line = next(line for line in text.splitlines() if line.startswith("| Alex Robertson (259677)"))
    assert "402 | 7,7 (7) | 6 |" in line
    semester = screen("/semester", semester=2)
    half = read(report="performance", semester=2, section="summary")["summary:team"]
    for key in ("metrics", "coverage", "includedMonths", "excludedMonths"):
        assert half[key] == semester[key]
    union = read(report="performance", section="matches", start_month="2026-07", end_month="2026-10",
                 other_start_month="2026-09", other_end_month="2026-12")
    interval = screen(start_month="2026-07", end_month="2026-12")
    assert list(union.values()) == [game for m in interval["months"] for game in m["matches"]]
    assert len(union) == half["metrics"]["fixtures"] == interval["fixtureCount"]
    assert not read(report="performance", month="2027-01")

    attributes = dict(report="attributes", month=month, scope="season")
    group = screen("/attributes", month=month, scope="season")
    players = read(**attributes, section="players")
    assert len(players) == group["playerCount"]
    for p in group["players"]:
        row = players[f"players:{p['playerEaId']}"]
        assert "contract" not in row and "market" not in row
        assert all(p[k] == v for k, v in row.items())
    detail = read(**attributes, section="player_months", player_id=259677)["player_months:259677:2026-12"]
    current = next(p for p in group["players"] if p["playerEaId"] == 259677)
    assert detail["comparison"] == current["months"][0]["comparison"]
    assert detail["comparison"]["values"]["overall"]["delta"] == 1
    assert current["comparison"]["values"]["overall"]["delta"] == 3
    attr_text = "".join(r["content"] for r in read(**attributes, query="259677", section="markdown").values())
    original = screen("/attributes", month=month, scope="season", q="259677", format="markdown")["content"]
    start, end = original.index("### Contrato"), original.index("### ", original.index("### Contrato") + 4)
    assert attr_text == original[:start] + original[end:] and "€" not in attr_text
    return {"scope": scope, "revision": revision, "checks": checks, "fixtures": len(union),
            "performance": {"players": len(native["players"]), "matches": len(native["matches"]),
                            "exports": native["exports"], "markdown": line,
                            "markdown_sha256": sha256(text.encode()).hexdigest(),
                            "sample": {k: sample[k] for k in ("playerEaId", "minutes", "matchesWithRating",
                                                              "averageRating", "detailedMatches", "observedPositions")}},
            "attributes": {"players": len(players), "monthly": detail["comparison"]["values"]["overall"],
                           "season": current["comparison"]["values"]["overall"],
                           "markdown": [line for line in attr_text.splitlines() if line.startswith("| GER |")],
                           "markdown_sha256": sha256(attr_text.encode()).hexdigest()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authority", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions must be enabled.")
    authority = ClosedAuthority(args.authority)
    generation = authority.current()
    assert generation.format == "H"
    files = (authority.registry, generation.path)
    before = list(map(closed_file, files))
    legacy = SportsTools(generation.path, authority.workspace_id(), 1, 184, immutable=True)
    with closing(SportsKnowledge(legacy, authority=authority)) as catalog:
        result = qualify(catalog)
    assert authority.current() == generation and before == list(map(closed_file, files))
    print(json.dumps(result, indent=2, sort_keys=True))
