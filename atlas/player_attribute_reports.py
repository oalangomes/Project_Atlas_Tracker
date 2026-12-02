"""Snapshot-only player development and current contracts; no writes or simulation."""
from __future__ import annotations

import math
import re
import sqlite3
import unicodedata
from datetime import date
from typing import Any

from .monthly_report_api import validate_report_period
from .player_attribute_labels import LABELS
from .server_utils import age_on_date, as_int, parse_fc_date, parse_raw


# The same 34 fields exposed by the existing player profile. Growth-table values
# are deliberately excluded: they can represent an earlier season baseline.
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
SCOPES = ("professional", "youth", "loans", "season")
REPORT_VERSION = 1


def _number(value: Any, maximum: int | None = None) -> int | None:
    try:
        result = float(value) if value not in (None, "") and not isinstance(value, bool) else math.nan
        if math.isfinite(result) and result.is_integer() and result >= 0 and (maximum is None or result <= maximum):
            return int(result)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def _normalized(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def _point(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
    return {"snapshotId": snapshot["id"], "date": snapshot["career_date"]} if snapshot else None


def _comparison(initial: dict[str, Any] | None, current: dict[str, Any] | None) -> dict[str, Any]:
    values = {}
    for key in VALUE_KEYS:
        before = initial["values"].get(key) if initial else None
        after = current["values"].get(key) if current else None
        comparable = bool(initial and current and initial["snapshotId"] != current["snapshotId"])
        values[key] = {"initial": before, "current": after,
                       "delta": after - before if comparable and before is not None and after is not None else None}
    return {"initial": initial and {k: initial[k] for k in ("snapshotId", "date")},
            "current": current and {k: current[k] for k in ("snapshotId", "date")}, "values": values,
            "increased": sum(values[k]["delta"] is not None and values[k]["delta"] > 0 for k in ATTRIBUTE_KEYS),
            "decreased": sum(values[k]["delta"] is not None and values[k]["delta"] < 0 for k in ATTRIBUTE_KEYS),
            "comparableAttributes": sum(values[k]["delta"] is not None for k in ATTRIBUTE_KEYS)}


def _months(start: str, end: str) -> list[str]:
    year, month = map(int, start.split("-"))
    result = []
    while f"{year:04}-{month:02}" <= end:
        result.append(f"{year:04}-{month:02}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def _contract(contract: dict[str, Any] | None, player: dict[str, Any] | None,
              loans: list[dict[str, Any]], snapshot: dict[str, Any]) -> dict[str, Any]:
    raw = parse_raw(contract.get("raw_json")) if contract else {}
    expiry_raw = str((player or {}).get("contract_valid_until") or "").strip()
    expiry_date = parse_fc_date(expiry_raw)
    expiry_year = int(expiry_raw) if re.fullmatch(r"[1-9]\d{3}", expiry_raw) else None
    remaining = None
    if expiry_date:
        try:
            days = (date.fromisoformat(expiry_date) - date.fromisoformat(snapshot["career_date"][:10])).days
            remaining = {"precision": "day", "days": max(0, days), "expired": days < 0}
        except ValueError:
            expiry_date = None
    elif expiry_year:
        # A year in players.csv does not establish June 30 or any other day.
        years = expiry_year - int(snapshot["career_date"][:4])
        remaining = {"precision": "year", "years": max(0, years), "expired": years < 0}
    wage = _number(contract.get("wage")) if contract else None
    role = as_int(raw.get("player_role"))
    return {
        "state": "recorded" if contract else "partial" if expiry_date or expiry_year else "absent",
        "snapshotId": snapshot["id"], "date": snapshot["career_date"],
        "teamEaId": contract.get("team_ea_id") if contract else None,
        "teamName": raw.get("team_name") or None,
        "weeklyWage": wage, "annualWage": wage * 52 if wage is not None else None,
        "wageSource": "snapshot_contract" if wage is not None else None,
        "signedDate": parse_fc_date(raw.get("contract_date")),
        "durationMonths": _number(contract.get("duration_months")) if contract else None,
        "expires": (expiry_date or str(expiry_year)) if expiry_date or expiry_year else None,
        "remaining": remaining, "role": role if role in range(1, 6) else None,
        "signingBonus": _number(raw.get("signon_bonus")),
        "loans": [{"parentTeamId": row["parent_team_ea_id"], "loanTeamId": row["loan_team_ea_id"],
                   "parentTeamName": parse_raw(row.get("raw_json")).get("parent_team_name"),
                   "loanTeamName": parse_raw(row.get("raw_json")).get("loan_team_name"),
                   "endDate": parse_fc_date(row.get("loan_end_date")),
                   "optionToBuy": bool(row["is_loan_to_buy"]) if row.get("is_loan_to_buy") in (0, 1) else None}
                  for row in loans],
    }


def build_attribute_report(conn: sqlite3.Connection, career_id: int, season_index: int, snapshot_id: int, *,
                           scope: str = "professional", search: str = "", month: str | None = None,
                           start_month: str | None = None, end_month: str | None = None,
                           finance: Any = None) -> dict[str, Any]:
    """Build a coherent season summary; period filters affect monthly details only."""
    if scope not in SCOPES:
        raise ValueError("Unsupported player scope")
    if month is not None:
        if start_month is not None or end_month is not None:
            raise ValueError("Use month or both start_month and end_month")
        start_month = end_month = month
    if start_month is not None or end_month is not None:
        if start_month is None or end_month is None:
            raise ValueError("Both start_month and end_month are required")
        validate_report_period(start_month, end_month)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM snapshots WHERE id=? AND career_id=? AND season_index=?",
                       (snapshot_id, career_id, season_index)).fetchone()
    if row is None or row["managed_team_ea_id"] is None:
        raise ValueError("Snapshot does not belong to the selected career and season, or has no managed team")
    cut = dict(row)
    if not cut.get("import_sequence"):
        raise ValueError("Snapshot has no chronological import sequence")
    snapshots = [dict(r) for r in conn.execute(
        """SELECT * FROM snapshots WHERE career_id=? AND season_index=? AND career_date<=?
           AND (import_sequence<? OR (import_sequence=? AND id<=?)) ORDER BY import_sequence,id""",
        (career_id, season_index, cut["career_date"], cut["import_sequence"], cut["import_sequence"], snapshot_id))]
    by_id = {s["id"]: s for s in snapshots}
    marks = ",".join("?" for _ in snapshots)
    sids = list(by_id)
    team = cut["managed_team_ea_id"]
    # These scans use existing snapshot/team primary keys. No per-player history query.
    roster_rows = list(conn.execute(f"SELECT snapshot_id,player_ea_id FROM roster_states WHERE snapshot_id IN ({marks}) AND team_ea_id=?", (*sids, team)))
    youth_rows = [dict(r) for r in conn.execute(f"SELECT * FROM youth_player_states WHERE snapshot_id IN ({marks})", sids)]
    loan_rows = [dict(r) for r in conn.execute(f"SELECT * FROM loan_states WHERE snapshot_id IN ({marks}) AND (parent_team_ea_id=? OR loan_team_ea_id=?)", (*sids, team, team))]
    stat_rows = list(conn.execute(f"SELECT snapshot_id,player_ea_id FROM season_stat_states WHERE snapshot_id IN ({marks}) AND represented_team_ea_id=?", (*sids, team)))
    roster = {int(r["player_ea_id"]) for r in roster_rows if r["snapshot_id"] == snapshot_id}
    youth = {int(r["player_ea_id"]) for r in youth_rows if r["snapshot_id"] == snapshot_id}
    loaned = {int(r["player_ea_id"]) for r in loan_rows if r["snapshot_id"] == snapshot_id and r["parent_team_ea_id"] == team and r["loan_team_ea_id"] != team}
    links = {}
    for r in [*roster_rows, *youth_rows, *loan_rows, *stat_rows]:
        pid, seq = int(r["player_ea_id"]), by_id[r["snapshot_id"]]["import_sequence"]
        links[pid] = min(links.get(pid, seq), seq)
    ids = sorted({"professional": roster, "youth": youth, "loans": loaned, "season": set(links)}[scope])
    available_months = _months(snapshots[0]["career_date"][:7], cut["career_date"][:7])
    selected_months = [m for m in available_months if (start_month is None or m >= start_month) and (end_month is None or m <= end_month)]
    result = {"version": REPORT_VERSION, "careerId": career_id, "seasonIndex": season_index,
              "snapshotId": snapshot_id, "snapshotCareerDate": cut["career_date"], "teamEaId": team,
              "teamName": cut["managed_team_name"], "scope": scope, "search": search,
              "seasonStart": _point(snapshots[0]), "availableMonths": available_months,
              "period": {"startMonth": start_month or available_months[0], "endMonth": end_month or available_months[-1]},
              "groups": ATTRIBUTE_GROUPS, "labels": LABELS, "players": [], "playerCount": 0}
    if not ids:
        return result
    pmarks = ",".join("?" for _ in ids)
    states = {(r["snapshot_id"], int(r["ea_player_id"])): dict(r) for r in conn.execute(
        f"SELECT * FROM player_states WHERE snapshot_id IN ({marks}) AND ea_player_id IN ({pmarks})", (*sids, *ids))}
    academies = {(r["snapshot_id"], int(r["player_ea_id"])): r for r in youth_rows}
    contracts = {int(r["player_ea_id"]): dict(r) for r in conn.execute(
        f"SELECT * FROM contract_states WHERE snapshot_id=? AND player_ea_id IN ({pmarks})", (snapshot_id, *ids))}
    current_loans = {}
    for r in loan_rows:
        if r["snapshot_id"] == snapshot_id:
            current_loans.setdefault(int(r["player_ea_id"]), []).append(r)
    market = finance.comparison_many(conn, cut, ids) if finance is not None else {}
    for pid in ids:
        observations = []
        for s in snapshots:
            player, academy = states.get((s["id"], pid)), academies.get((s["id"], pid))
            if player is None and academy is None:
                continue
            raw = parse_raw((player or {}).get("raw_json"))
            values = {k: _number(raw.get(k), 99) for k in ATTRIBUTE_KEYS}
            basic = academy or player or {}
            values.update({k: _number(basic.get(k), 99) for k in ("overall", "potential")})
            observations.append({"snapshotId": s["id"], "date": s["career_date"], "values": values})
        player, academy = states.get((snapshot_id, pid)), academies.get((snapshot_id, pid))
        last_state = player or next((states[(s["id"], pid)] for s in reversed(snapshots) if (s["id"], pid) in states), None)
        last_youth = academy or next((academies[(s["id"], pid)] for s in reversed(snapshots) if (s["id"], pid) in academies), None)
        identity = player or academy or last_state or last_youth or {}
        name = identity.get("display_name") or f"ID {pid}"
        if _normalized(search.strip()) not in _normalized(f"{name} {pid}"):
            continue
        current = next((o for o in observations if o["snapshotId"] == snapshot_id), None)
        initial = observations[0] if observations else None
        monthly = []
        for m in selected_months:
            inside = [o for o in observations if o["date"][:7] == m]
            before = [o for o in observations if o["date"][:7] < m]
            first, last = (before[-1] if before else inside[0] if inside else None), inside[-1] if inside else None
            monthly.append({"month": m, "state": "recorded" if inside else "absent",
                            "partial": bool(inside and not before), "comparison": _comparison(first, last)})
        raw = parse_raw((player or {}).get("raw_json"))
        value = market.get(pid)
        result["players"].append({
            "playerEaId": pid, "name": name, "position": identity.get("primary_position"),
            "age": age_on_date(raw.get("birthdate_raw"), cut["career_date"]),
            "status": "professional" if pid in roster else "youth" if pid in youth else "loans" if pid in loaned else "former",
            "currentRecorded": current is not None,
            "lastObserved": {k: observations[-1][k] for k in ("snapshotId", "date")} if observations else None,
            "partialSeason": bool(initial and initial["snapshotId"] != snapshots[0]["id"]),
            "includesBeforeClub": bool(initial and by_id[initial["snapshotId"]]["import_sequence"] < links[pid]),
            "comparison": _comparison(initial, current), "months": monthly,
            "contract": _contract(contracts.get(pid), player, current_loans.get(pid, []), cut),
            "market": {"value": value.get("marketValue"), "modelId": value.get("modelId"),
                       "date": cut["career_date"], "snapshotId": snapshot_id} if value else None,
        })
    result["players"].sort(key=lambda p: (_normalized(p["name"]), p["playerEaId"]))
    result["playerCount"] = len(result["players"])
    return result
