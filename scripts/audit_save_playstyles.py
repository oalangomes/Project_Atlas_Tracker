"""Read a save into an auditable JSON artifact; never import it into a snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.fc26_save_playstyles import read_saved_playstyles


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = args.save.stat()
    if not 0 < before.st_size <= 64 * 1024 * 1024:
        parser.error("Save size is outside the supported bounds")
    with args.save.open("rb") as file:
        data = file.read(64 * 1024 * 1024 + 1)
    after = args.save.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        parser.error("Save changed during the read")
    players = read_saved_playstyles(data)
    if players is None:
        parser.error("Save layout is unsupported, ambiguous or invalid")
    summary = {"playerCount": len(players),
               "withPlayStyles": sum(bool(p["playStyles"]["regular"]["items"]) for p in players),
               "withPlayStylesPlus": sum(bool(p["playStyles"]["plus"]["items"]) for p in players)}
    payload = {"source": {"kind": "fc26_save_players", "fileName": args.save.name,
                          "sha256": hashlib.sha256(data).hexdigest(), "snapshotId": None,
                          "note": "No verified temporal binding to an Atlas snapshot; not historical report data."},
               "summary": summary, "players": players}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
