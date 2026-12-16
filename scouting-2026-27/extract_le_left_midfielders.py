#!/usr/bin/env python3
"""Extract left-footed LM players whose current Live Editor positions include LB."""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scouting-le-ranking.csv"
LIVE_EDITOR = ROOT / "liveeditor_players.csv"
OUTPUT = ROOT / "scouting-le-me-canhoto-que-joga-le.csv"

# Live Editor position IDs confirmed against the provided filters and export.
LM_POSITION_ID = "16"
LB_POSITION_ID = "7"


def main() -> None:
    with LIVE_EDITOR.open(encoding="utf-8-sig", newline="") as stream:
        live_positions = {row["playerid"]: row for row in csv.DictReader(stream)}

    with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        selected = []
        for row in reader:
            live = live_positions.get(row.get("eaId", ""))
            if not live or live.get("preferredposition1") != LM_POSITION_ID:
                continue
            if LB_POSITION_ID not in {live.get(f"preferredposition{i}") for i in range(2, 5)}:
                continue
            # Foot is taken from the dated Atlas snapshot; it was not in the
            # Live Editor export that was successfully captured this session.
            if row.get("preferredFoot") != "esquerdo":
                continue
            selected.append(row)

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected)
    print(f"Wrote {len(selected)} left-footed LM/LB candidates to {OUTPUT}")


if __name__ == "__main__":
    main()
