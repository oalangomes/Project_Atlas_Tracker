"""Measure Sports MCP v2 through a neutral stdio client on ARGILA H/179."""
import argparse
from contextlib import closing, contextmanager
from hashlib import file_digest
import json
from pathlib import Path
from queue import Queue
from statistics import median, quantiles
import sqlite3
import subprocess
import sys
from threading import Thread
from time import perf_counter

from atlas import commission
from atlas.db import open_logical_read
from scripts.atlas_sports_mcp import DEFAULT_TOOLS, MAX_RESPONSE, encode

SCOPE = {"workspace": "argila", "career_id": 1, "season_index": 2, "snapshot_id": 179}
PLAYER = 259677
PERIODS = {"left_from_date": "2026-08-01", "left_through_date": "2026-10-31",
           "right_from_date": "2026-11-01", "right_through_date": "2026-12-17"}
FIXTURE = 573819
RUNS = (
    ("active", "get_career_context", {"workspace": "argila", "career_id": 1}),
    ("snapshots", "list_available_snapshots", {"limit": 2}),
    ("calendar", "list_matches", {"team_id": 1929, "from_date": "2026-12-14", "through_date": "2026-12-17"}),
    ("future", "list_matches", {"team_id": 1929, "from_date": "2026-12-18", "limit": 3}),
    ("result", "get_match_details", {"fixture_id": FIXTURE}),
    ("teams", "get_match_statistics", {"fixture_id": FIXTURE}),
    ("participants", "get_match_statistics", {"fixture_id": FIXTURE, "section": "participants", "limit": 50}),
    ("search", "search_players", {"query": "Robertson", "team_id": 1929}),
    ("profile", "get_player_profile", {"player_id": PLAYER}),
    ("attributes", "get_player_profile", {"player_id": PLAYER, "section": "attributes"}),
    ("history", "get_player_history", {"player_id": PLAYER, "section": "attributes", "limit": 50}),
    ("development", "get_player_history", {"player_id": 460020, "section": "development", "limit": 5}),
    ("performance", "get_player_performance", {"player_id": PLAYER}),
    ("appearances", "get_player_performance", {"player_id": PLAYER, "section": "appearances", "limit": 50}),
    ("player_periods", "compare_player_periods", {"player_id": PLAYER, **PERIODS}),
    ("coverage", "get_data_quality_report", {}),
    ("players", "compare_players", {"player_id": PLAYER, "other_player_id": 242289}),
    ("snapshot_delta", "compare_snapshots", {"player_id": PLAYER, "earlier_snapshot_id": 174}),
    ("matches", "compare_matches", {"fixture_id": FIXTURE, "other_fixture_id": 468394}),
    ("squad", "get_current_squad", {"section": "composition"}),
    ("depth", "get_current_squad", {"section": "depth", "position": "CAM"}),
    ("team", "get_team_performance", {}),
    ("compare_teams", "get_team_performance", {"team_id": 1929, "other_team_id": 14, "competition_id": 630}),
    ("team_periods", "compare_team_periods", PERIODS),
    ("team_trends", "get_team_trends", {"from_date": "2026-08-01", "through_date": "2026-12-17"}),
    ("competition", "get_competition_context", {"competition_id": 630}),
    ("standings", "get_competition_standings", {"league_id": 14, "limit": 3}),
    ("competition_team", "get_competition_performance", {"competition_id": 630}),
    ("leaders", "get_competition_player_rankings", {"competition_id": 824}),
    ("possession", "get_tactical_metrics", {}),
    ("scouting", "search_transfer_targets", {"position": "CAM", "minimum_potential": 75, "team_id": 1929}),
    ("transfers", "get_transfer_history", {"player_id": 76223}),
    ("academy", "get_youth_squad", {"section": "attributes", "limit": 3}),
    ("private_contract", "get_player_financial_profile", {"player_id": PLAYER}),
    ("private_wages", "get_squad_financial_summary", {}),
)


def checksum(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


@contextmanager
def session(database, *options):
    pid = 0
    with subprocess.Popen([sys.executable, "-I", "-B", str(Path("scripts/atlas_sports_mcp.py").resolve()),
                           "--database", str(database), "--workspace", "argila", "--career-id", "1",
                           "--through-snapshot", "179", "--immutable", *options],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        queue = Queue()

        def read():
            for line in proc.stdout:
                queue.put(line)
            queue.put(None)

        Thread(target=read, daemon=True).start()

        def ask(method, params=None):
            nonlocal pid
            pid += 1
            message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
            if not method.startswith("notifications/"):
                message["id"] = pid
            proc.stdin.write(encode(message) + b"\n")
            proc.stdin.flush()
            if "id" not in message:
                return None
            raw = queue.get(timeout=25)
            if raw is None:
                raise RuntimeError("MCP ended before the response")
            reply = json.loads(raw)
            assert reply["id"] == pid, reply
            return reply

        try:
            ask("initialize", {"protocolVersion": "2025-11-25"})
            ask("notifications/initialized")
            yield ask
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)


def measure(ask, name, arguments, repetitions):
    times = []
    result = None
    for _ in range(repetitions):
        started = perf_counter()
        result = ask("tools/call", {"name": name, "arguments": arguments})["result"]
        times.append((perf_counter() - started) * 1000)
    size = len(encode(result))
    assert size <= MAX_RESPONSE, (name, size)
    return result["structuredContent"], {"mcp_bytes": size, "content_bytes": len(result["content"][0]["text"].encode()),
                                         "p50_ms": round(median(times), 2), "max_ms": round(max(times), 2),
                                         "p95_ms": round(quantiles(times, n=20, method="inclusive")[-1], 2)}


def native(database):
    with closing(open_logical_read(database, immutable=True)) as conn:
        conn.row_factory = sqlite3.Row
        _, players, appearances, details, coverage = commission._read_data(conn, 1, 179)
        rows = commission.analyze_players(players, appearances, details, coverage)["players"]
    return {str(row["player_ea_id"]): {k: row[k] for k in ("appearances", "valid_form_games", "minutes", "season_rating")}
            for row in rows if row["player_ea_id"] in (PLAYER, 242289)}


def qualify_coverage(database):
    """Recheck only the changed contract on the sealed cut used in the full qualification."""
    before = database.stat()
    with session(database, "--catalog", "evolution", "--private-fields") as ask:
        catalog = {item["name"] for item in ask("tools/list")["result"]["tools"]}
        assert catalog == set(DEFAULT_TOOLS) | {name for _, name, _ in RUNS} | {
            "get_data_provenance", "get_player_analysis", "get_sporting_report"}
        player, player_timing = measure(ask, "get_player_performance", SCOPE | {"player_id": PLAYER}, 2)
        club, club_timing = measure(ask, "get_data_quality_report", SCOPE, 2)
        player_counts = player["quality"]["player_fixture_counts"]
        assert player_counts == {"eligible_managed_fixtures_in_query": 29,
                                 "player_fixtures_in_history_or_complete_matchstats": 24,
                                 "player_fixtures_in_snapshot_history": 15,
                                 "player_fixtures_in_complete_matchstats": 23}, player_counts
        assert tuple(player["quality"][k] for k in ("eligible_fixtures", "observed_fixtures",
                                                   "fixtures_with_history", "fixtures_with_matchstats")) == (29, 24, 15, 23)
        managed = club["quality"]["managed_fixture_matchstats_coverage"]
        assert managed == {"completed_managed_fixtures_at_cut": 29,
                           "fixtures_by_matchstats_state": {"absent": 1, "complete": 27, "partial": 1}}, managed
        item = player["data"]["items"][0]
        history = item["value"]["snapshot_history"]
        assert (history["recorded_fixtures"], history["minutes"], history["weighted_rating_15_minutes"]) == (15, 980, 7.85)
        assert item["denominator"] == {key: val for key, val in player["quality"].items() if key != "player_fixture_counts"}
        assert player["context"]["data_revision"] == club["context"]["data_revision"]
        args = SCOPE | {"player_id": PLAYER, "section": "appearances", "limit": 50}
        cursor, fixture_ids, page_sizes = None, set(), []
        while True:
            page, stats = measure(ask, "get_player_performance", args | ({"cursor": cursor} if cursor else {}), 2)
            ids = {row["item_id"] for row in page["data"]["items"]}
            assert not fixture_ids & ids and page["quality"]["player_fixture_counts"] == player_counts
            assert page["context"]["data_revision"] == player["context"]["data_revision"]
            fixture_ids.update(ids)
            page_sizes.append(stats["mcp_bytes"])
            cursor = page["data"]["next_cursor"]
            if cursor is None:
                break
        assert len(fixture_ids) == player_counts["player_fixtures_in_history_or_complete_matchstats"]
        periods, _ = measure(ask, "compare_player_periods", SCOPE | {"player_id": PLAYER} | PERIODS, 2)
        period_counts = [row["player_fixture_counts"] for row in periods["quality"]["periods"]]
        assert [counts["player_fixtures_in_history_or_complete_matchstats"] for counts in period_counts] == [15, 8]
        receipts = {}
        for tool, reply in (("get_player_performance", player), ("get_data_quality_report", club)):
            ref = reply["provenance"][0]
            context = reply["context"]
            proof, _ = measure(ask, "get_data_provenance", {"tool": tool, "item_id": ref["item_id"],
                                "reference_id": ref["reference_id"], "data_revision": context["data_revision"],
                                "query_parameters": context["query_parameters"]}, 2)
            assert proof["data"]["verified"] is True
            receipts[tool] = {"item_id": ref["item_id"], "verified": True}
    after = database.stat()
    assert all(getattr(before, field) == getattr(after, field)
               for field in ("st_dev", "st_ino", "st_size", "st_mtime_ns"))
    return {"scope": SCOPE, "player_id": PLAYER, "file_identity_unchanged": True,
            "discovered_catalog": sorted(catalog), "player_fixture_counts": player_counts,
            "snapshot_history": history, "managed_fixture_matchstats_coverage": managed, "revalidated": receipts,
            "appearance_pages": {"unique_fixtures": len(fixture_ids), "mcp_bytes_per_page": page_sizes},
            "period_player_fixture_counts": period_counts,
            "player_stdio": player_timing, "club_stdio": club_timing}


def qualify(database, repetitions):
    before = checksum(database)
    report = {"source": {"bytes": database.stat().st_size, "sha256_before": before, "scope": SCOPE},
              "repetitions": repetitions, "cases": {}}
    raw = {}
    with session(database, "--catalog", "evolution", "--private-fields") as ask:
        report["catalog"] = [item["name"] for item in ask("tools/list")["result"]["tools"]]
        for label, name, filters in RUNS:
            args = filters if label == "active" else SCOPE | filters
            reply, metrics = measure(ask, name, args, repetitions)
            assert reply["status"] != "error", (label, reply)
            items = reply["data"]["items"]
            report["cases"][label] = metrics | {"tool": name, "status": reply["status"], "items": len(items),
                                                "quality": reply["quality"],
                                                "has_next_page": reply["data"]["next_cursor"] is not None}
            raw[label] = reply
        for label in ("participants", "history", "appearances"):
            reply = raw[label]
            _, name, filters = next(row for row in RUNS if row[0] == label)
            ids = {item["item_id"] for item in reply["data"]["items"]}
            while cursor := reply["data"]["next_cursor"]:
                reply, _ = measure(ask, name, SCOPE | filters | {"cursor": cursor}, 2)
                item_ids = {item["item_id"] for item in reply["data"]["items"]}
                assert not ids & item_ids and reply["context"]["data_revision"] == raw[label]["context"]["data_revision"]
                ids.update(item_ids)
            report["cases"][label]["total_items_across_pages"] = len(ids)
        report["v2_tools"] = len({name for _, name, _ in RUNS}) + 1
        for label, tool, item_id, benchmark in (("coverage", "get_data_quality_report", "coverage", "provenance"),
                                                ("development", "get_player_history", "transition", "development_proof")):
            reply = raw[label]
            receipt = next(item for item in reply["provenance"] if item["item_id"] == item_id)
            proof = {key: receipt[key] for key in ("item_id", "reference_id")} | {
                "tool": tool, "data_revision": reply["context"]["data_revision"],
                "query_parameters": reply["context"]["query_parameters"],
            }
            verified, metrics = measure(ask, "get_data_provenance", proof, repetitions)
            assert verified["data"]["verified"] is True, (tool, item_id)
            report["cases"][benchmark] = metrics | {"verified": True}
        denied = ask("tools/call", {"name": "get_player_profile", "arguments": SCOPE | {"career_id": 2, "player_id": PLAYER}})
        assert denied["result"]["isError"] and denied["result"]["structuredContent"]["error"]["code"] == "scope_denied"
    with session(database, "--player-id", str(PLAYER), "--assessment") as ask:
        dossier, report["v1_dossier"] = measure(ask, "player_dossier", SCOPE | {"player_id": PLAYER}, repetitions)
        report["v1_dossier"]["matches"] = sum(row["item_id"].startswith("match:") for row in dossier["items"])
    report["native_commission"] = native(database)
    history = raw["performance"]["data"]["items"][0]["value"]
    report["robertson"] = {k: history[k] for k in ("appearances", "minutes", "averageRating", "snapshot_history", "matchstats")}
    native_row = report["native_commission"][str(PLAYER)]
    assert (native_row["appearances"], native_row["minutes"], native_row["season_rating"]) == tuple(
        history["snapshot_history"][k] for k in ("recorded_fixtures", "minutes", "weighted_rating_15_minutes"))
    report["postmatch"] = {"result": raw["result"]["data"]["items"][0]["value"],
                           "participants": report["cases"]["participants"]["total_items_across_pages"],
                           "teams": [item["value"] for item in raw["teams"]["data"]["items"]]}
    report["possession"] = raw["possession"]["data"]["items"][0]["value"]
    report["transfer_observations"] = report["cases"]["transfers"]["items"]
    assert report["postmatch"]["result"]["home_score"] == 2 and report["postmatch"]["result"]["away_score"] == 5
    assert {row["team_id"] for row in report["postmatch"]["teams"]} == {14, 1929}
    assert report["cases"]["appearances"]["total_items_across_pages"] == history["appearances"]
    report["source"]["sha256_after"] = checksum(database)
    assert report["source"]["sha256_after"] == before
    return report


def qualify_department(database):
    """Exercise additive Evolution sections, verifying one canonical reference per query."""
    cases = (
        ("get_player_profile", {"player_id": 225748, "section": "roles"}),
        ("get_player_profile", {"player_id": 70419, "section": "fit"}),
        ("get_player_analysis", {"player_id": 70419, "section": "defense"}),
        ("get_player_analysis", {"player_id": 242289, "section": "keeper"}),
        ("get_player_analysis", {"player_id": PLAYER, "section": "monthly_summary"}),
        ("get_match_statistics", {"fixture_id": FIXTURE, "section": "report"}),
        *(("get_current_squad", {"section": section, "limit": 50}) for section in
          ("planning", "team_identity", "commission", "pools", "tactics", "sectors")),
    )
    before = checksum(database)
    checks = {}
    with session(database, "--catalog", "evolution") as ask:
        def invoke(tool, arguments):
            result = ask("tools/call", {"name": tool, "arguments": arguments})["result"]["structuredContent"]
            assert result["status"] in {"ok", "partial"}, (tool, result.get("error"))
            return result

        for tool, filters in cases:
            page = invoke(tool, SCOPE | filters)
            ref = page["provenance"][0]
            query = page["context"]["query_parameters"]
            proof = {"tool": tool, "item_id": ref["item_id"], "reference_id": ref["reference_id"],
                     "query_parameters": query, "data_revision": page["context"]["data_revision"]}
            verified = invoke("get_data_provenance", proof)
            assert verified["data"]["verified"] and verified["provenance"] == [ref]
            checks[filters["section"]] = {"first_page_items": len(page["data"]["items"]), "proof": proof,
                                          "verified": True}
    after = checksum(database)
    assert before == after
    return {"scope": SCOPE, "sha256_before": before, "sha256_after": after, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", default=5, type=int, choices=range(2, 21))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--coverage-only", action="store_true", help="Recheck the player and club coverage contracts.")
    modes.add_argument("--department-only", action="store_true", help="Verify the native department sections.")
    args = parser.parse_args()
    database = args.database.resolve(strict=True)
    if args.department_only:
        metrics = qualify_department(database)
    else:
        metrics = qualify_coverage(database) if args.coverage_only else qualify(database, args.repetitions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
