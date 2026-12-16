#!/usr/bin/env python3
"""Create MD/PD scouting lists from the selected Atlas snapshot and Live Editor export."""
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

MAX_OVERALL = 70
MIN_ACCELERATION = 80
MAX_LIVE_EDITOR_VALUE = 5_000_000
PLYMOUTH_TEAM_ID = 1929
POSITION_LABELS = {"RM": "MD", "RW": "PD"}
ATTRIBUTES = [
    "acceleration", "sprint_speed", "agility", "balance", "stamina", "strength", "jumping",
    "reactions", "composure", "aggression", "interceptions", "defensive_awareness",
    "standing_tackle", "sliding_tackle", "vision", "short_passing", "long_passing",
    "ball_control", "dribbling", "crossing", "positioning", "finishing", "shot_power",
    "long_shots", "heading_accuracy", "volleys", "curve", "free_kick_accuracy", "penalties",
]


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
    live_date = date.fromtimestamp(live_path.stat().st_mtime).isoformat() if live else None

    uri = base.DB.as_uri() + "?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    snap = conn.execute("select * from snapshots where id=?", (base.SNAPSHOT_ID,)).fetchone()
    if not snap or snap["career_id"] != 1:
        raise SystemExit("Snapshot is not the expected Plymouth career snapshot")
    cut = snap["career_date"][:10]
    team_rows = {r["ea_team_id"]: dict(r) for r in conn.execute(
        "select * from team_states where snapshot_id=?", (base.SNAPSHOT_ID,))}
    nations = {r["nation_id"]: r["nation_name"] for r in conn.execute(
        "select nation_id,nation_name from reference_nations")}
    loans = {}
    for loan in conn.execute("select * from loan_states where snapshot_id=?", (base.SNAPSHOT_ID,)):
        loans.setdefault(loan["player_ea_id"], []).append(dict(loan))
    contracts = {r["player_ea_id"]: dict(r) for r in conn.execute(
        "select * from contract_states where snapshot_id=?", (base.SNAPSHOT_ID,))}

    pools = {"MD": [], "PD": []}
    for row in conn.execute("select * from player_states where snapshot_id=?", (base.SNAPSHOT_ID,)):
        player = dict(row)
        raw = json.loads(player["raw_json"] or "{}")
        overall = parse_int(player.get("overall"))
        acceleration = base.n(raw, "acceleration")
        if overall is None or overall > MAX_OVERALL or acceleration is None or acceleration < MIN_ACCELERATION:
            continue
        if base.n(raw, "gender") not in (None, 0) or base.n(raw, "is_retiring") == 1:
            continue
        if player["team_ea_id"] == PLYMOUTH_TEAM_ID or any(
            loan.get("parent_team_ea_id") == PLYMOUTH_TEAM_ID for loan in loans.get(player["ea_player_id"], [])):
            continue
        positions = base.pos_list(raw)
        targets = [POSITION_LABELS[pos] for pos in POSITION_LABELS if pos in positions]
        if not targets:
            continue

        live_row = live.get(str(player["ea_player_id"]), {})
        live_value = parse_int(live_row.get("value"))
        if live_value is not None and live_value > MAX_LIVE_EDITOR_VALUE:
            continue
        contract = contracts.get(player["ea_player_id"])
        team = team_rows.get(player["team_ea_id"], {})
        style = decode_playstyles(live_row) if live_row else None
        age = base.age_on_date(raw.get("birthdate_raw"), cut)
        item = {
            "eaId": player["ea_player_id"], "name": player["display_name"],
            "nationalityId": base.n(raw, "nationality_id"),
            "nationality": nations.get(base.n(raw, "nationality_id")), "age": age,
            "currentTeamId": player["team_ea_id"], "currentClub": player["team_name"],
            "leagueId": team.get("league_ea_id"), "league": team.get("league_name"),
            "primaryPosition": player["primary_position"], "secondaryPositions": positions[1:],
            "eligiblePositions": ";".join(targets),
            "liveEditorPositions": [live_row.get(f"preferredposition{i}") for i in range(1, 5)] if live_row else None,
            "preferredFoot": {"1": "direito", "2": "esquerdo"}.get(str(raw.get("preferred_foot_id")), "N/D"),
            "overall": overall, "potential": player["potential"], "acceleration": acceleration,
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
            "sportsRankBasis": "aceleração desc; GER desc; potencial desc; EA ID asc",
            "snapshotId": base.SNAPSHOT_ID, "snapshotDate": cut,
            "playStylesSource": f"Live Editor export {live_date}" if style else None,
            "liveEditorValueSource": f"Live Editor export {live_date}" if live_value is not None else None,
        }
        item.update({key: base.n(raw, key) for key in ATTRIBUTES})
        for target in targets:
            pools[target].append(item.copy())

    for target, items in pools.items():
        items.sort(key=lambda x: (-x["acceleration"], -x["overall"], -(x["potential"] or 0), x["eaId"]))
        output = OUT / f"scouting-{target.lower()}-accel80-ranking.csv"
        if not items:
            output.write_text("", encoding="utf-8-sig")
            continue
        fields = ["sportsRank", *items[0].keys()]
        with output.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for rank, item in enumerate(items, 1):
                row = {**item, "sportsRank": rank}
                row["secondaryPositions"] = json.dumps(item["secondaryPositions"], ensure_ascii=False)
                row["liveEditorPositions"] = json.dumps(item["liveEditorPositions"], ensure_ascii=False)
                row["playStyles"] = "; ".join(item["playStyles"] or []) if item["playStyles"] is not None else ""
                row["playStylesPlus"] = "; ".join(item["playStylesPlus"] or []) if item["playStylesPlus"] is not None else ""
                writer.writerow(row)

    conn.close()
    print(json.dumps({"snapshotId": base.SNAPSHOT_ID, "snapshotDate": cut,
        "liveEditorExportDate": live_date, "maxOverall": MAX_OVERALL,
        "minAcceleration": MIN_ACCELERATION, "maxKnownLiveEditorValue": MAX_LIVE_EDITOR_VALUE,
        "counts": {key: len(value) for key, value in pools.items()},
        "missingValueCandidates": {key: sum(x["liveEditorValue"] is None for x in value) for key, value in pools.items()},
        "output": str(OUT)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
