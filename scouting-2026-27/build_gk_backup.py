#!/usr/bin/env python3
"""Rank experienced goalkeeper backup options from the current scouting snapshot."""
from __future__ import annotations

import csv
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
sys.path.insert(0, str(ROOT))
import build_scouting as base  # noqa: E402
from atlas.player_playstyles import decode_playstyles  # noqa: E402

MIN_AGE = 30
MAX_OVERALL = 68
MAX_LIVE_EDITOR_VALUE = 5_000_000
PLYMOUTH_TEAM_ID = 1929
GK_ATTRIBUTES = ("gk_diving", "gk_handling", "gk_kicking", "gk_reflexes", "gk_positioning")
OTHER_ATTRIBUTES = (
    "acceleration", "sprint_speed", "agility", "balance", "stamina", "strength", "jumping",
    "reactions", "composure", "aggression", "interceptions", "defensive_awareness",
    "standing_tackle", "sliding_tackle", "vision", "short_passing", "long_passing",
    "ball_control", "dribbling", "crossing", "positioning", "finishing", "shot_power",
    "long_shots", "heading_accuracy", "volleys", "curve", "free_kick_accuracy", "penalties",
)


def parse_int(value):
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def main() -> None:
    live_path = OUT / "liveeditor_players.csv"
    live = {}
    if live_path.exists():
        with live_path.open(encoding="utf-8-sig", newline="") as stream:
            live = {row["playerid"]: row for row in csv.DictReader(stream)}
    export_date = date.fromtimestamp(live_path.stat().st_mtime) if live else date.today()

    conn = sqlite3.connect(base.DB.as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    snap = conn.execute("select * from snapshots where id=?", (base.SNAPSHOT_ID,)).fetchone()
    if not snap or snap["career_id"] != 1:
        raise SystemExit("Snapshot is not the expected Plymouth career snapshot")
    snapshot_date = snap["career_date"][:10]
    team_rows = {r["ea_team_id"]: dict(r) for r in conn.execute(
        "select * from team_states where snapshot_id=?", (base.SNAPSHOT_ID,))}
    nations = {r["nation_id"]: r["nation_name"] for r in conn.execute(
        "select nation_id,nation_name from reference_nations")}
    contracts = {r["player_ea_id"]: dict(r) for r in conn.execute(
        "select * from contract_states where snapshot_id=?", (base.SNAPSHOT_ID,))}
    loans = {}
    for loan in conn.execute("select * from loan_states where snapshot_id=?", (base.SNAPSHOT_ID,)):
        loans.setdefault(loan["player_ea_id"], []).append(dict(loan))

    candidates = []
    for dbrow in conn.execute("select * from player_states where snapshot_id=?", (base.SNAPSHOT_ID,)):
        player = dict(dbrow)
        raw = json.loads(player["raw_json"] or "{}")
        positions = base.pos_list(raw)
        overall = parse_int(player.get("overall"))
        if "GK" not in positions or overall is None or overall > MAX_OVERALL:
            continue
        if base.n(raw, "gender") not in (None, 0) or base.n(raw, "is_retiring") == 1:
            continue
        if player["team_ea_id"] == PLYMOUTH_TEAM_ID or any(
            loan.get("parent_team_ea_id") == PLYMOUTH_TEAM_ID for loan in loans.get(player["ea_player_id"], [])):
            continue
        age = base.age_on_date(raw.get("birthdate_raw"), export_date.isoformat())
        if age is None or age < MIN_AGE:
            continue

        live_row = live.get(str(player["ea_player_id"]), {})
        live_value = parse_int(live_row.get("value"))
        if live_value is not None and live_value > MAX_LIVE_EDITOR_VALUE:
            continue
        gk_values = {key: base.n(raw, key) for key in GK_ATTRIBUTES}
        observed = [value for value in gk_values.values() if value is not None]
        if not observed:
            continue
        style = decode_playstyles(live_row) if live_row else None
        team = team_rows.get(player["team_ea_id"], {})
        contract = contracts.get(player["ea_player_id"])
        item = {
            "sportsRank": None, "eaId": player["ea_player_id"], "name": player["display_name"],
            "nationalityId": base.n(raw, "nationality_id"),
            "nationality": nations.get(base.n(raw, "nationality_id")), "age": age,
            "currentTeamId": player["team_ea_id"], "currentClub": player["team_name"],
            "leagueId": team.get("league_ea_id"), "league": team.get("league_name"),
            "primaryPosition": player["primary_position"], "secondaryPositions": positions[1:],
            "preferredFoot": {"1": "direito", "2": "esquerdo"}.get(str(raw.get("preferred_foot_id")), "N/D"),
            "overall": overall, "potential": player["potential"],
            "gkScore": round(sum(observed) / len(observed), 2), **gk_values,
            "playStyles": style["regular"]["items"] if style else None,
            "playStylesPlus": style["plus"]["items"] if style else None,
            "playStylesState": style["regular"]["state"] if style else "unmatched",
            "playStylesPlusState": style["plus"]["state"] if style else "unmatched",
            "liveEditorValue": live_value,
            "liveEditorValueCapStatus": "sem valor registrado" if live_value is None else "até 5M",
            "liveEditorWage": parse_int(live_row.get("wage")) if live_row else None,
            "snapshotWage": contract.get("wage") if contract else None,
            "contractExpiry": player.get("contract_valid_until"),
            "contractStatusCode": contract.get("contract_status") if contract else None,
            "snapshotId": base.SNAPSHOT_ID, "snapshotDate": snapshot_date,
            "ageAsOf": export_date.isoformat(),
            "playStylesSource": f"Live Editor export {export_date.isoformat()}" if style else None,
            "liveEditorValueSource": f"Live Editor export {export_date.isoformat()}" if live_value is not None else None,
            **{key: base.n(raw, key) for key in OTHER_ATTRIBUTES},
        }
        candidates.append(item)

    candidates.sort(key=lambda x: (-x["gkScore"], -x["overall"], -x["age"], x["eaId"]))
    output = OUT / "scouting-gk-experienced-backup-ranking.csv"
    fields = list(candidates[0]) if candidates else []
    with output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        if fields:
            writer.writeheader()
        for rank, item in enumerate(candidates, 1):
            row = {**item, "sportsRank": rank,
                "secondaryPositions": json.dumps(item["secondaryPositions"], ensure_ascii=False),
                "playStyles": "; ".join(item["playStyles"] or []) if item["playStyles"] is not None else "",
                "playStylesPlus": "; ".join(item["playStylesPlus"] or []) if item["playStylesPlus"] is not None else ""}
            writer.writerow(row)

    conn.close()
    print(json.dumps({"snapshotId": base.SNAPSHOT_ID, "snapshotDate": snapshot_date,
        "liveEditorExportDate": export_date.isoformat(), "ageMin": MIN_AGE,
        "maxOverall": MAX_OVERALL, "maxKnownLiveEditorValue": MAX_LIVE_EDITOR_VALUE,
        "candidates": len(candidates),
        "missingLiveEditorValue": sum(x["liveEditorValue"] is None for x in candidates),
        "output": str(output)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
