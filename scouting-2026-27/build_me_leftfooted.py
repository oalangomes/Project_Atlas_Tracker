#!/usr/bin/env python3
"""Build a ranked shortlist of left-footed, natural left midfielders (ME)."""
from __future__ import annotations

import csv
import json
import os
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
DB = Path(os.environ.get("ATLAS_DB", Path(os.environ.get("LOCALAPPDATA", "")) /
                         "ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3"))
SNAPSHOT_ID = int(os.environ.get("ATLAS_SNAPSHOT_ID", "127"))
LIVE_EXPORT = OUT / "liveeditor_players.csv"
OUTPUT = OUT / "scouting-me-canoto-que-joga-me.csv"
MAX_OVERALL = 70
PREFERRED_LEFT_FOOT = 2
PREFERRED_POSITION_LABEL = "LM"

import sys
sys.path.insert(0, str(ROOT))
from atlas.player_playstyles import decode_playstyles  # noqa: E402
from atlas.server_utils import age_on_date  # noqa: E402

FIT_WEIGHTS = {
    "acceleration": .15, "sprint_speed": .15, "agility": .10, "balance": .05,
    "dribbling": .15, "ball_control": .10, "crossing": .10,
    "short_passing": .08, "vision": .05, "stamina": .05, "positioning": .02,
}


def number(raw: dict, key: str):
    try:
        return int(raw[key]) if raw.get(key) not in (None, "") else None
    except (TypeError, ValueError):
        return None


def main() -> None:
    with LIVE_EXPORT.open(encoding="utf-8-sig", newline="") as stream:
        live_rows = {row["playerid"]: row for row in csv.DictReader(stream)}

    conn = sqlite3.connect(DB.as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    snapshot = conn.execute("select * from snapshots where id=?", (SNAPSHOT_ID,)).fetchone()
    if snapshot is None or snapshot["career_id"] != 1:
        raise SystemExit("Snapshot does not belong to the known Plymouth career")
    cut = snapshot["career_date"][:10]
    all_rows = [dict(row) for row in conn.execute(
        "select * from player_states where snapshot_id=?", (SNAPSHOT_ID,))]
    team_rows = {row["ea_team_id"]: dict(row) for row in conn.execute(
        "select * from team_states where snapshot_id=?", (SNAPSHOT_ID,))}
    nations = {row["nation_id"]: row["nation_name"] for row in conn.execute(
        "select nation_id,nation_name from reference_nations")}
    contracts = {row["player_ea_id"]: dict(row) for row in conn.execute(
        "select * from contract_states where snapshot_id=?", (SNAPSHOT_ID,))}

    # Resolve the current Live Editor position ID from IDs shared with snapshot LM players.
    lm_codes = Counter(
        live_rows[str(row["ea_player_id"])].get("preferredposition1")
        for row in all_rows
        if row["primary_position"] == PREFERRED_POSITION_LABEL
        and str(row["ea_player_id"]) in live_rows
    )
    lm_code = lm_codes.most_common(1)[0][0] if lm_codes else None
    if not lm_code:
        raise SystemExit("Could not map ME/LM to a Live Editor primary-position ID")

    live_export_date = date.fromtimestamp(LIVE_EXPORT.stat().st_mtime).isoformat()
    candidates = []
    for row in all_rows:
        player_id = str(row["ea_player_id"])
        raw = json.loads(row["raw_json"] or "{}")
        live = live_rows.get(player_id)
        if live is None or live.get("preferredposition1") != lm_code:
            continue
        if row["overall"] is None or row["overall"] > MAX_OVERALL:
            continue
        if number(raw, "preferred_foot_id") != PREFERRED_LEFT_FOOT:
            continue
        if number(raw, "gender") not in (None, 0) or number(raw, "is_retiring") == 1:
            continue
        if row["team_ea_id"] == 1929:
            continue

        styles = decode_playstyles(live)
        score_parts = [(number(raw, key), weight) for key, weight in FIT_WEIGHTS.items()]
        score_parts = [(value, weight) for value, weight in score_parts if value is not None]
        fit_score = (sum(value * weight for value, weight in score_parts) /
                     sum(weight for _, weight in score_parts)) if score_parts else None
        team = team_rows.get(row["team_ea_id"], {})
        contract = contracts.get(row["ea_player_id"])
        item = {
            "eaId": row["ea_player_id"], "name": row["display_name"],
            "nationality": nations.get(number(raw, "nationality_id")),
            "ageAtSnapshot": age_on_date(raw.get("birthdate_raw"), cut),
            "currentTeamIdAtSnapshot": row["team_ea_id"], "currentClubAtSnapshot": row["team_name"],
            "leagueAtSnapshot": team.get("league_name"), "positionAtSnapshot": row["primary_position"],
            "liveEditorPrimaryPosition": "ME (LM)", "liveEditorPrimaryPositionId": lm_code,
            "preferredFootAtSnapshot": "canhoto",
            "overallAtSnapshot": row["overall"], "potentialAtSnapshot": row["potential"],
            "meFitScore": round(fit_score, 3) if fit_score is not None else None,
            "playStyles": "; ".join(styles["regular"]["items"]),
            "playStylesPlus": "; ".join(styles["plus"]["items"]),
            "playStylesState": styles["regular"]["state"],
            "playStylesPlusState": styles["plus"]["state"],
            "playStylesSource": f"Live Editor players export ({live_export_date})",
            "wageAtSnapshot": contract.get("wage") if contract else None,
            "contractExpiryAtSnapshot": row.get("contract_valid_until"),
            "snapshotId": SNAPSHOT_ID, "snapshotDate": cut,
        }
        item.update({key: number(raw, key) for key in FIT_WEIGHTS})
        candidates.append(item)

    candidates.sort(key=lambda item: (
        item["meFitScore"] is None,
        -(item["meFitScore"] or 0), -(item["overallAtSnapshot"] or 0), item["eaId"]))
    fields = ["sportsRank"] + (list(candidates[0]) if candidates else [])
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for rank, item in enumerate(candidates, 1):
            writer.writerow({"sportsRank": rank, **item})
    print(json.dumps({
        "snapshotId": SNAPSHOT_ID, "snapshotDate": cut, "liveEditorExportDate": live_export_date,
        "liveEditorPrimaryPositionIdForME": lm_code, "matchedPositionCodes": dict(lm_codes),
        "maxOverall": MAX_OVERALL, "candidateCount": len(candidates),
        "withPlayStyles": sum(bool(item["playStyles"]) for item in candidates),
        "withPlayStylesPlus": sum(bool(item["playStylesPlus"]) for item in candidates),
        "out": str(OUTPUT),
    }, ensure_ascii=False, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
