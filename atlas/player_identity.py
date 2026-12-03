"""Read-only identity boundaries for EA IDs recycled by the career engine.

An EA ID identifies a slot, not necessarily the same person across snapshots.
Keep raw observations intact and resolve the incarnation at the requested cut.
"""
from __future__ import annotations

import json
import sqlite3
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable

from .server_utils import as_int, parse_raw


def _name(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _fingerprint(player: dict, youth: dict) -> dict:
    raw = parse_raw(player.get("raw_json"))
    academy_raw = parse_raw(youth.get("raw_json"))
    values = {"name": _name(youth.get("display_name") or player.get("display_name"))}
    for field in ("birthdate_raw", "nationality_id"):
        value = as_int(raw.get(field) or player.get(field) or academy_raw.get(field))
        if value is not None and value > 0:
            values[field] = value
    return {k: v for k, v in values.items() if v not in (None, "")}


def compatible_player_record(record: Any, player: Any) -> bool:
    """Reject explicit identity contradictions in carried match/growth rows."""
    left, right = _fingerprint(dict(record), {}), _fingerprint(dict(player), {})
    return not any(right[k] != value for k, value in left.items() if k in right)


@dataclass(frozen=True)
class PlayerIdentity:
    career_id: int
    player_id: int
    start_snapshot_id: int
    start_sequence: int
    start_date: str
    snapshot_ids: frozenset[int]
    reused: bool

    @property
    def key(self) -> str:
        return f"{self.career_id}:{self.player_id}:{self.start_snapshot_id}"

    def includes(self, snapshot_id: Any) -> bool:
        return as_int(snapshot_id) in self.snapshot_ids

    def public(self) -> dict:
        return {"key": self.key, "eaPlayerId": self.player_id,
                "firstSnapshotId": self.start_snapshot_id, "firstCareerDate": self.start_date,
                "reusedEaId": self.reused, "method": "observed_name_birthdate_nationality"}


def player_identities(conn: sqlite3.Connection, snapshot: Any,
                      player_ids: Iterable[int]) -> dict[int, PlayerIdentity]:
    """Resolve in batch, within career/import cut; never split on absence or OVR.

    A contradiction in known identity fields opens a new incarnation. Missing
    fields do not erase earlier evidence, preventing an empty export from
    bridging two different birthdates. No inference is possible when all
    exported identity fields are identical; this is an explicit data limit.
    """
    ids = sorted(set(int(pid) for pid in player_ids))
    if not ids:
        return {}
    snapshots = [dict(r) for r in conn.execute(
        """SELECT id,career_id,import_sequence,career_date FROM snapshots
           WHERE career_id=? AND (import_sequence<? OR (import_sequence=? AND id<=?))
           ORDER BY import_sequence,id""",
        (snapshot["career_id"], snapshot["import_sequence"], snapshot["import_sequence"], snapshot["id"]))]
    # json_each avoids SQLite's bound-parameter limit for full season rosters.
    params = (snapshot["career_id"], json.dumps(ids), snapshot["import_sequence"],
              snapshot["import_sequence"], snapshot["id"])
    observations: dict[tuple[int, int], dict] = {}
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table, column, kind in (("player_states", "ea_player_id", "player"),
                                 ("youth_player_states", "player_ea_id", "youth")):
        if table not in tables:
            continue
        for row in conn.execute(
            f"""SELECT p.* FROM {table} p JOIN snapshots s ON s.id=p.snapshot_id
                WHERE s.career_id=? AND p.{column} IN (SELECT value FROM json_each(?))
                AND (s.import_sequence<? OR (s.import_sequence=? AND s.id<=?))""", params):
            item = dict(row)
            observations.setdefault((item["snapshot_id"], item[column]), {})[kind] = item
    result = {}
    for pid in ids:
        fingerprint: dict = {}
        segment: list[dict] = []
        reused = False
        for cut in snapshots:
            observation = observations.get((cut["id"], pid))
            if observation is None:
                continue
            current = _fingerprint(observation.get("player", {}), observation.get("youth", {}))
            if any(fingerprint[k] != v for k, v in current.items() if k in fingerprint):
                segment = []
                fingerprint = {}
                reused = True
            fingerprint.update(current)
            segment.append(cut)
        if segment:
            first = segment[0]
            result[pid] = PlayerIdentity(int(snapshot["career_id"]), pid, first["id"],
                                         first["import_sequence"], first["career_date"],
                                         frozenset(s["id"] for s in segment), reused)
    return result
