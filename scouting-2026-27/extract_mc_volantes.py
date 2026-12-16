#!/usr/bin/env python3
"""Extract ranked central midfielders with a listed defensive-midfield position."""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "scouting-vol-ranking.csv"
LIVE_EDITOR = ROOT / "liveeditor_players.csv"
OUTPUT = ROOT / "scouting-vol-mc-que-tambem-jogam-vol.csv"
# Live Editor player-position IDs: CM=14 and VOL/CDM=10.
MC_POSITION_ID = "14"
VOL_POSITION_ID = "10"


def main() -> None:
    with LIVE_EDITOR.open(encoding="utf-8-sig", newline="") as stream:
        live_reader = csv.DictReader(stream)
        live_positions = {row["playerid"]: row for row in live_reader}

    with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        selected = []
        for row in reader:
            live = live_positions.get(row.get("eaId", ""))
            if not live or live.get("preferredposition1") != MC_POSITION_ID:
                continue
            if VOL_POSITION_ID in {live.get(f"preferredposition{i}") for i in range(2, 5)}:
                selected.append(row)

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected)
    print(f"Wrote {len(selected)} MC players with a listed VOL position to {OUTPUT}")


if __name__ == "__main__":
    main()
