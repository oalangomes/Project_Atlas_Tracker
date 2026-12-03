"""Opt-in, read-only research of saved xG against eligible MatchStats.

The MXIF float slots are observation candidates, not aliases of NPK-xG or a
replacement formula. Reuse structural/fixture validation before reading them.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import math
from struct import unpack_from

from .fc26_save_match import (
    _FACTS_HEADER, _TEAM_START, _TEAM_RECORD_SIZE, _PLAYER_COUNT_OFFSET,
    _PLAYER_START, _PLAYER_RECORD_SIZE, read_saved_match,
)
from .match_stats import detailed_match

VERSION = "atlas-save-xg-reconciliation-v1"
# Source: Sheffield fc26_match_facts.py TEAM_FIELDS[0], PLAYER_FIELDS[0x74].
# Already observed without penalties; semantics with penalties remain gated.
TEAM_XG_OFFSET = 0
PLAYER_XG_OFFSET = 0x74


def _finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def saved_xg_observation(data: bytes):
    fixture = read_saved_match(data)
    if fixture is None:
        return None
    start = data.find(_FACTS_HEADER)
    count = unpack_from("<I", data, start + _PLAYER_COUNT_OFFSET)[0] // 2
    result = {"date": fixture.day.isoformat(), "mxifSha256": fixture.facts_sha256, "sides": []}
    for index, side in enumerate((fixture.home, fixture.away)):
        team_xg = unpack_from("<f", data, start + _TEAM_START + index * _TEAM_RECORD_SIZE + TEAM_XG_OFFSET)[0]
        players = []
        for slot in range(count):
            offset = start + _PLAYER_START + (index * count + slot) * _PLAYER_RECORD_SIZE
            pid = unpack_from("<I", data, offset)[0]
            if pid in (0, 0xFFFFFFFF):
                continue
            xg = unpack_from("<f", data, offset + PLAYER_XG_OFFSET)[0]
            players.append({"playerEaId": pid, "savedDirectXg": xg if _finite(xg) else None})
        result["sides"].append({"teamEaId": side.team_id, "goals": side.goals,
                                "savedDirectXg": team_xg if _finite(team_xg) else None, "players": players})
    return result


def reconcile_saved_xg(conn, career_id: int, snapshot_id: int, data: bytes) -> dict:
    snapshot = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=?", (snapshot_id, career_id)).fetchone()
    if snapshot is None:
        raise ValueError("Snapshot does not belong to selected career")
    result = {"version": VERSION, "careerId": career_id, "snapshotId": snapshot_id,
              "seasonIndex": snapshot["season_index"], "careerDate": snapshot["career_date"],
              "importSequence": snapshot["import_sequence"], "saveSha256": hashlib.sha256(data).hexdigest(),
              "status": "unavailable", "reason": None, "seriesRemainSeparate": True}
    saved = saved_xg_observation(data)
    if saved is None:
        return {**result, "reason": "unsupported_or_unreconciled_save_structure"}
    result["savedObservation"] = saved
    home, away = saved["sides"]
    rows = conn.execute(
        """SELECT f.id FROM fixtures f JOIN fixture_observations fo ON fo.fixture_id=f.id
           WHERE f.career_id=? AND fo.snapshot_id=? AND fo.date=? AND fo.is_completed=1
             AND fo.managed_team_involved=1 AND f.home_team_ea_id=? AND f.away_team_ea_id=?
             AND fo.home_score=? AND fo.away_score=?""",
        (career_id, snapshot_id, saved["date"], home["teamEaId"], away["teamEaId"], home["goals"], away["goals"])).fetchall()
    result["fixtureCandidates"] = [row[0] for row in rows]
    if len(rows) != 1:
        return {**result, "reason": "ambiguous_fixture" if rows else "no_matching_fixture_at_cutoff"}
    fixture_id = rows[0][0]
    result["fixtureId"] = fixture_id
    detail = detailed_match(conn, fixture_id, career_id=career_id, season_index=snapshot["season_index"],
                            as_of_import_sequence=snapshot["import_sequence"])
    if not detail:
        return {**result, "reason": "no_eligible_matchstats"}
    result["source"] = {"exportId": detail["exportId"], "snapshotId": detail["snapshotId"], "mxifSha256": saved["mxifSha256"]}
    team_ids = [side["teamEaId"] for side in saved["sides"]]
    team_index = {row["teamIndex"]: row["teamEaId"] for row in detail["teams"]}
    saved_ids = [p["playerEaId"] for side in saved["sides"] for p in side["players"]]
    if len(saved_ids) != len(set(saved_ids)) or set(team_index.values()) != set(team_ids):
        return {**result, "reason": "conflicting_team_or_player_identity"}
    sides = []
    for side in saved["sides"]:
        team = next(row for row in detail["teams"] if row["teamEaId"] == side["teamEaId"])
        participants = [p for p in detail["players"] if team_index.get(p["teamIndex"]) == side["teamEaId"]]
        saved_players = {p["playerEaId"]: p for p in side["players"]}
        if len(participants) < 11 or not {p["playerEaId"] for p in participants} <= saved_players.keys():
            return {**result, "reason": "participant_identity_not_reconciled"}
        direct = side["savedDirectXg"]
        stats = team["stats"]
        npk, derived = stats.get("npk_expected_goals"), stats.get("expected_goals_derived")
        players = [{"playerEaId": p["playerEaId"], "savedDirectXg": saved_players[p["playerEaId"]]["savedDirectXg"],
                    "npkExpectedGoals": p["stats"].get("npk_expected_goals"),
                    "pkGoals": p["stats"].get("pk_goals"), "ownGoals": p["stats"].get("own_goals")}
                   for p in participants]
        values = [p["savedDirectXg"] for p in players]
        reconciled_sum = (_finite(direct) and all(_finite(value) for value in values)
                          and math.isclose(direct, sum(values), abs_tol=1e-4, rel_tol=1e-5))
        sides.append({"teamEaId": side["teamEaId"], "savedDirectXg": direct,
                      "npkExpectedGoals": npk, "atlasDerivedExpectedGoals": derived,
                      "savedMinusNpk": direct - npk if _finite(direct) and _finite(npk) else None,
                      "savedMinusDerived": direct - derived if _finite(direct) and _finite(derived) else None,
                      "penaltiesCommitted": stats.get("penalties_committed"),
                      "pkGoals": stats.get("pk_goals"), "ownGoals": stats.get("own_goals"),
                      "participants": players, "savedTeamPlayerSumAgrees": bool(reconciled_sum)})
    result["sides"] = sides
    penalties = [row["penaltiesCommitted"] for row in sides]
    own_goals = [p["ownGoals"] for row in sides for p in row["participants"]]
    result["cases"] = {
        "penalty": (any(value > 0 for value in penalties) if all(_finite(v) for v in penalties) else None),
        "ownGoal": (any(value > 0 for value in own_goals) if all(_finite(v) for v in own_goals) else None),
        "venue": "home" if snapshot["managed_team_ea_id"] == home["teamEaId"] else "away"
                 if snapshot["managed_team_ea_id"] == away["teamEaId"] else "unknown"}
    complete = all(row["savedTeamPlayerSumAgrees"] and _finite(row["npkExpectedGoals"])
                   and _finite(row["atlasDerivedExpectedGoals"]) for row in sides)
    return {**result, "status": "comparable" if complete else "partial", "reason": None if complete else "field_or_sum_not_reconciled"}


def reconciliation_matrix(observations: list[dict]) -> dict:
    required = [(case, venue) for case in ("without_penalty", "with_penalty", "with_own_goal") for venue in ("home", "away")]
    cells = {pair: [] for pair in required}
    seen = set()
    for item in observations:
        if item["status"] != "comparable":
            continue
        identity = (item["careerId"], item["fixtureId"], item["source"]["mxifSha256"])
        if identity in seen:
            continue
        seen.add(identity)
        cases = item["cases"]
        for case, present in (("without_penalty", cases["penalty"] is False),
                              ("with_penalty", cases["penalty"] is True), ("with_own_goal", cases["ownGoal"] is True)):
            if present and (case, cases["venue"]) in cells:
                cells[(case, cases["venue"])].append({"careerId": item["careerId"], "fixtureId": item["fixtureId"],
                                                       "snapshotId": item["snapshotId"]})
    return {"version": VERSION, "cells": [{"case": case, "venue": venue, "fixtures": cells[(case, venue)]}
                                           for case, venue in required],
            "missingCases": [{"case": case, "venue": venue} for case, venue in required if not cells[(case, venue)]],
            "allCasesObserved": all(cells.values()), "formulaEquivalenceEstablished": False,
            "states": dict(Counter(row["status"] for row in observations)),
            "note": "Case coverage supports research review; even full coverage does not by itself establish formula equivalence."}
