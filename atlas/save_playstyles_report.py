"""Live, read-only save observations, explicitly outside the snapshot timeline."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .fc26_save_career_setup import _career_tables, _table
from .fc26_save_playstyles import read_saved_playstyles
from .player_playstyles import decode_playstyles
from .server_utils import as_int, parse_raw


MAX_BYTES = 64 * 1024 * 1024
SETTLE_NS = 1_000_000_000


def _name(value: str) -> str:
    return " ".join(value.split()).casefold()


def read_save_manager(data: bytes) -> dict[str, Any] | None:
    """Manager and club are a compatibility check, never a unique save GUID."""
    if not data.startswith(b"FBCHUNKS"):
        return None
    bounds = _career_tables(data).get(b"mPrV")
    if bounds is None:
        return None
    rows = _table(data, *bounds, {"HdeP": 0, "rREd": 0, "xnfZ": 0, "NTyS": 3})
    if len(rows) != 1:
        return None
    user = rows[0]
    manager = user["xnfZ"] or " ".join((user["HdeP"], user["rREd"])).strip()
    team = user["NTyS"] - 1
    if not manager or team <= 0:
        return None
    return {"managerDisplayName": manager, "managedTeamEaId": team}


class SavePlayStylesReader:
    """Bounded in-memory cache, invalidated by each file's observed signature.

    Only the selected compatible file is decoded into player masks. A newer
    compatible corrupt file never silently falls back to an older valid file.
    No file contents or derived observations are persisted in the Atlas DB.
    """

    def __init__(self, root: Path | None = None) -> None:
        local = os.environ.get("LOCALAPPDATA")
        self.root = root if root is not None else Path(local) / "EA SPORTS FC 26" / "settings" if local else None
        self._cache: dict[Path, dict[str, Any]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _signature(stat: os.stat_result) -> tuple[int, int, int]:
        return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns

    def _read(self, path: Path) -> tuple[dict[str, Any], bytes | None]:
        before = path.stat()
        if not path.is_file() or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError("unsupported_size")
        if time.time_ns() - before.st_mtime_ns < SETTLE_NS:
            raise ValueError("save_changing")
        signature = self._signature(before)
        cached = self._cache.get(path)
        if cached and cached["signature"] == signature:
            return cached, None
        with path.open("rb") as file:
            data = file.read(MAX_BYTES + 1)
        if len(data) != before.st_size or self._signature(path.stat()) != signature:
            raise ValueError("save_changing")
        entry = {"signature": signature, "identity": read_save_manager(data),
                 "sha256": hashlib.sha256(data).hexdigest(),
                 "readAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "fileModifiedAt": datetime.fromtimestamp(before.st_mtime, timezone.utc).isoformat(timespec="seconds")}
        self._cache.pop(path, None)
        self._cache[path] = entry
        while len(self._cache) > 16:
            self._cache.pop(next(iter(self._cache)))
        return entry, data

    def read(self, manager: str, team: int) -> dict[str, Any]:
        with self._lock:
            return self._read_matching(manager, team)

    def _read_matching(self, manager: str, team: int) -> dict[str, Any]:
        empty = {"state": "unavailable", "source": None, "candidateCount": 0, "skippedFiles": 0, "players": {}}
        if not manager:
            return {**empty, "reason": "identity_unavailable"}
        if self.root is None or not self.root.is_dir():
            return {**empty, "reason": "directory_unavailable"}
        try:
            paths = list(self.root.glob("CmMgr*"))
        except OSError:
            return {**empty, "reason": "directory_unavailable"}
        # Deleted files cannot remain a source just because they were cached.
        self._cache = {p: item for p, item in self._cache.items() if p in paths}
        candidates, skipped, changing = [], 0, False
        for path in paths:
            try:
                entry, data = self._read(path)
            except (OSError, ValueError) as exc:
                skipped += 1
                changing |= str(exc) == "save_changing"
                continue
            identity = entry["identity"]
            if identity and identity["managedTeamEaId"] == team and _name(identity["managerDisplayName"]) == _name(manager):
                candidates.append((path, entry))
        summary = {**empty, "candidateCount": len(candidates), "skippedFiles": skipped}
        # An in-flight write has unknown identity; wait instead of publishing
        # potentially stale data from another slot during that write.
        if changing:
            return {**summary, "reason": "save_changing"}
        if not candidates:
            return {**summary, "reason": "no_matching_save"}
        newest = max(entry["signature"][1] for _, entry in candidates)
        latest = [(path, entry) for path, entry in candidates if entry["signature"][1] == newest]
        if len(latest) != 1:
            return {**summary, "reason": "ambiguous_save"}
        path, entry = latest[0]
        if "players" not in entry:
            try:
                # Re-read the selected file without trusting the metadata cache.
                before = path.stat()
                with path.open("rb") as file:
                    data = file.read(MAX_BYTES + 1)
                if (self._signature(before) != entry["signature"]
                        or self._signature(path.stat()) != entry["signature"]
                        or hashlib.sha256(data).hexdigest() != entry["sha256"]):
                    return {**summary, "reason": "save_changing"}
                rows = read_saved_playstyles(data)
                entry["players"] = {row["player_id"]: {**row["playStyles"], "identity": row["identity"]}
                                    for row in rows} if rows is not None else None
            except OSError:
                return {**summary, "reason": "save_unreadable"}
        # Check even cache hits: a selected file can be replaced during scanning.
        try:
            if self._signature(path.stat()) != entry["signature"]:
                return {**summary, "reason": "save_changing"}
        except OSError:
            return {**summary, "reason": "save_unreadable"}
        if entry["players"] is None:
            return {**summary, "reason": "unsupported_save"}
        source = {"kind": "fc26_save_players", "fileName": path.name, "sha256": entry["sha256"],
                  "readAt": entry["readAt"], "fileModifiedAt": entry["fileModifiedAt"],
                  **entry["identity"], "identityMatch": "manager_and_managed_team_candidate",
                  "selection": "newest_compatible_file_mtime", "snapshotId": None, "careerDate": None}
        return {**summary, "state": "available", "reason": None, "source": source, "players": entry["players"]}


def snapshot_player_identity_evidence(report: dict[str, Any], conn: sqlite3.Connection) -> dict[int, dict[str, Any]]:
    """Compare only identity evidence of the person already resolved at the cut."""
    points = {(p["lastObserved"]["snapshotId"], p["playerEaId"]) for p in report["players"] if p.get("lastObserved")}
    if not points:
        return {}
    snapshots, players = sorted({sid for sid, _ in points}), sorted({pid for _, pid in points})
    rows = conn.execute(f"SELECT snapshot_id,ea_player_id,raw_json FROM player_states WHERE snapshot_id IN ({','.join('?' for _ in snapshots)}) AND ea_player_id IN ({','.join('?' for _ in players)})", (*snapshots, *players))
    return {int(row[1]): {key: parse_raw(row[2]).get(key) for key in ("birthdate_raw", "nationality_id")}
            for row in rows if (row[0], row[1]) in points}


def attach_save_playstyles(report: dict[str, Any], manager: str,
                          reader: SavePlayStylesReader | None,
                          identities: dict[int, dict[str, Any]] | None = None) -> None:
    observation = {"state": "unavailable", "reason": "reader_unavailable", "source": None,
                   "candidateCount": 0, "skippedFiles": 0, "players": {}}
    if reader is not None:
        observation = reader.read(manager, report["teamEaId"])
    players = observation["players"]
    report["savePlayStyles"] = {key: value for key, value in observation.items() if key != "players"}
    for player in report["players"]:
        values = players.get(player["playerEaId"])
        expected = (identities or {}).get(player["playerEaId"], {})
        compared = [key for key in ("birthdate_raw", "nationality_id")
                    if values and (as_int(values["identity"].get(key)) or 0) > 0 and (as_int(expected.get(key)) or 0) > 0]
        mismatch = bool(values and any(as_int(values["identity"][key]) != as_int(expected[key]) for key in compared))
        player["savePlayStyles"] = {
            "state": "identity_mismatch" if mismatch else "recorded" if values is not None else "player_absent" if observation["state"] == "available" else "unavailable",
            "identityMatch": "contradiction" if mismatch else "birthdate_and_nationality" if len(compared) == 2 else "partial_identity" if compared else "ea_id_only" if values else None,
            **({key: deepcopy(value) for key, value in values.items() if key != "identity"}
               if values is not None and not mismatch else decode_playstyles({})),
        }
