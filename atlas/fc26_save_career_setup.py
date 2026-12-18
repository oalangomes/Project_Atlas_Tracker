"""Read custom team sheets and tactical presets from the FC 26 career database."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import sqlite3


from .positions import POSITION_BY_ID


_DB_SIGNATURE = b"DB\0\x08\0\0\0\0"

# Player and position fields refer to the same eleven saved slots. The FC 26
# values were reconciled with teamplayerlinks in the matching Atlas snapshot.
_PLAYER_SLOTS = ("MVLC", "zWHI", "SfCW", "Ncmk", "Povf", "wjrR", "RaOP", "OhyJ", "WCfU", "FJbC", "qhEx")
_POSITION_SLOTS = ("ZzVx", "CEZz", "nNch", "cGsr", "aCho", "BBlW", "ksMI", "fvcy", "TMpL", "sPtx", "FuLD")
_SHEET_SLOTS = (*_PLAYER_SLOTS, *(
    "ZaUj UTxV HYBP xckU SfAa PmFc MlJq EyUf bxkp hozK yrvw fySi gxCc iVHj xODp cHyr jMiF bXPw ocLy "
    "ILuX HQyJ WJDv FCTp LaCu EZGA VgjC GjzQ SAKJ NDOL fyAg AFka BwJM cnUF DkET CtBV Juxb VNUO uOEg mdlt deBn"
).split())
_ROLE_SLOTS = ("zNhB", "itIV", "dxGV", "kFjd", "ClfN", "DRSl", "MZIF", "VhxR", "vJyM", "mdLk", "qaaV")
_FORMATIONS = {
    4: "4-2-3-1 (2)", 13: "4-4-2 (2)", 15: "5-4-1", 19: "4-4-1-1",
    22: "3-4-2-1", 23: "3-5-2", 29: "3-1-4-2", 32: "4-1-4-1", 33: "4-2-2-2",
}
_BUILD_UP = {0: "balanced", 1: "counter", 2: "short_passing"}

# Exact role/focus combinations calibrated against FC 26 share codes. Keep
# unknown combinations empty, even when a neighbouring code looks similar.
_ROLES = {
    4161: ("goalkeeper", "defend"), 4162: ("goalkeeper", "balanced"),
    8385: ("fullback", "defend"), 8386: ("fullback", "balanced"), 8394: ("fullback", "versatile"),
    8450: ("wingback", "balanced"), 8452: ("wingback", "support"), 8580: ("attacking_wingback", "support"),
    12737: ("defender", "defend"), 12738: ("defender", "balanced"),
    12802: ("stopper", "balanced"), 12806: ("stopper", "aggressive"),
    12865: ("ball_playing_defender", "defend"), 12870: ("ball_playing_defender", "aggressive"),
    14145: ("wide_back", "defend"), 14148: ("wide_back", "support"),
    17025: ("centre_half", "defend"), 17089: ("holding", "defend"),
    17095: ("holding", "ball_winning"), 17096: ("holding", "roaming"),
    17153: ("deep_lying_playmaker", "defend"), 17155: ("deep_lying_playmaker", "build_up"),
    18306: ("box_crasher", "balanced"),
    21185: ("holding", "defend"), 21191: ("holding", "ball_winning"),
    21249: ("deep_lying_playmaker", "defend"), 21251: ("deep_lying_playmaker", "build_up"),
    21314: ("box_to_box", "balanced"), 21319: ("box_to_box", "ball_winning"),
    21384: ("playmaker", "roaming"), 25602: ("winger", "balanced"), 25605: ("winger", "attack"),
    25729: ("wide_midfielder", "defend"), 25732: ("wide_midfielder", "support"),
    25794: ("inside_forward", "balanced"), 25797: ("inside_forward", "attack"),
    29576: ("playmaker", "roaming"), 29957: ("shadow_striker", "attack"),
    38275: ("false_nine", "build_up"), 38341: ("poacher", "attack"),
    38405: ("advanced_forward", "attack"), 38410: ("advanced_forward", "versatile"),
}


@dataclass(frozen=True)
class SavedCareerSetup:
    team_id: int
    payload: str
    sha256: str
    legacy_tactics: str | None = None


def _uint(data: bytes, offset: int, size: int) -> int:
    return int.from_bytes(data[offset:offset + size], "little")


def _table(data: bytes, start: int, end: int, fields: dict[str, int], *,
           optional: dict[str, int] | None = None) -> list[dict[str, Any]]:
    """Read only the requested integer and string fields from a bounded table."""
    if start + 36 > end:
        return []
    stride = _uint(data, start + 4, 4)
    count = _uint(data, start + 18, 2)
    field_count = data[start + 24]
    records_start = start + 36 + field_count * 16
    if not stride or count > 1024 or records_start + count * stride > end:
        return []
    requested = {**fields, **(optional or {})}
    layout = {}
    for offset in range(start + 36, records_start, 16):
        kind = _uint(data, offset, 4)
        bit = _uint(data, offset + 4, 4)
        name = data[offset + 8:offset + 12].decode("latin-1")
        width = _uint(data, offset + 12, 4)
        if name not in requested:
            continue
        if (name in layout or kind != requested[name] or not width or bit + width > stride * 8
                or (kind == 3 and width > 32) or (kind == 0 and (bit % 8 or width % 8 or width > 640))):
            return _table(data, start, end, fields) if name not in fields else []
        layout[name] = (kind, bit, width)
    if not fields.keys() <= layout.keys():
        return []

    rows = []
    for start in range(records_start, records_start + count * stride, stride):
        row = {}
        for name, (kind, bit, width) in layout.items():
            offset = start + bit // 8
            if kind == 3:
                shift = bit % 8
                row[name] = (_uint(data, offset, (shift + width + 7) // 8) >> shift) & ((1 << width) - 1)
            else:
                value = data[offset:offset + width // 8].split(b"\0", 1)[0]
                try:
                    row[name] = value.decode("utf-8").strip()
                except UnicodeDecodeError:
                    row[name] = value.decode("cp1252", errors="replace").strip()
        rows.append(row)
    return rows


def _career_tables(data: bytes) -> dict[bytes, tuple[int, int]]:
    offset = data.find(_DB_SIGNATURE)
    while 0 <= offset <= len(data) - 28:
        end = offset + _uint(data, offset + 8, 4)
        count = _uint(data, offset + 16, 4)
        start = offset + 28 + count * 8
        if 0 < count <= 128 and start < end <= len(data):
            entries = [(data[i:i + 4], start + _uint(data, i + 4, 4))
                       for i in range(offset + 24, start - 4, 8)]
            if b"mPrV" in {name for name, _ in entries}:
                ordered = sorted(entries, key=lambda entry: entry[1])
                names = {name for name, _ in ordered}
                bounds = [position for _, position in ordered] + [end]
                if (len(names) == count and len(set(bounds)) == count + 1
                        and all(start <= position < end for position in bounds[:-1])):
                    return {name: (position, bounds[i + 1]) for i, (name, position) in enumerate(ordered)}
        offset = data.find(_DB_SIGNATURE, offset + len(_DB_SIGNATURE))
    return {}


def read_saved_career_setup(data: bytes, fixture_teams: tuple[int, int]) -> SavedCareerSetup | None:
    tables = _career_tables(data)

    def rows(table: bytes, *, optional: dict[str, int] | None = None, **fields: int) -> list[dict[str, Any]]:
        return _table(data, *tables[table], fields, optional=optional) if table in tables else []

    users = rows(b"mPrV", NTyS=3)
    if len(users) != 1 or users[0]["NTyS"] - 1 not in fixture_teams:
        return None
    raw_team = users[0]["NTyS"]

    sheets = rows(b"zdMM", jfDM=3, mCXg=3, TrVp=0,
                  optional=dict(lBkr=3, **dict.fromkeys(_SHEET_SLOTS, 3)))
    presets = rows(b"emmj", jfDM=3, mCXg=3, AwZu=3, KAOA=0,
                   optional=dict(nFPu=3, mIWR=3, nXaF=3, vUzn=3, **dict.fromkeys(_ROLE_SLOTS, 3)),
                   **dict.fromkeys((*_PLAYER_SLOTS, *_POSITION_SLOTS), 3))
    club_sheets = [row for row in sheets if row["mCXg"] == raw_team and row["TrVp"]]
    club_presets = [row for row in presets if row["mCXg"] == raw_team and row["KAOA"]]
    sheet_counts = Counter(row["jfDM"] for row in club_sheets)
    preset_counts = Counter((row["jfDM"], row["AwZu"]) for row in club_presets)
    tactics = []
    legacy_tactics = []
    for sheet in sorted(club_sheets, key=lambda row: row["jfDM"]):
        sheet_id = sheet["jfDM"]
        if sheet_counts[sheet_id] != 1:
            continue
        saved_presets = []
        legacy_presets = []
        for preset in sorted(club_presets, key=lambda row: row["AwZu"]):
            if preset["jfDM"] != sheet_id or preset_counts[sheet_id, preset["AwZu"]] != 1:
                continue
            player_ids = [_player_id(preset[key]) for key in _PLAYER_SLOTS]
            player_counts = Counter(player_ids)
            saved_xi = []
            legacy_xi = []
            for player_id, position_key, role_key in zip(player_ids, _POSITION_SLOTS, _ROLE_SLOTS):
                position = POSITION_BY_ID.get(preset[position_key] - 1)
                role = _ROLES.get(preset.get(role_key))
                slot = {"playerId": player_id if player_counts[player_id] == 1 else None, "position": position}
                legacy_xi.append(dict(slot))
                if role and position:
                    slot.update(role=role[0], focus=role[1])
                saved_xi.append(slot)
            complete = None not in player_counts and len(player_counts) == 11
            legacy_presets.append({"name": preset["KAOA"], "players": legacy_xi if complete else []})
            depth = preset.get("nXaF")
            saved_preset = {
                "name": preset["KAOA"], "players": saved_xi,
                "formation": _FORMATIONS.get(preset.get("nFPu")),
                "buildUp": _BUILD_UP.get(preset.get("mIWR")),
                "lineHeight": depth + 1 if depth is not None and 0 <= depth < 100 else None,
            }
            if preset.get("vUzn") in (0, 1):
                saved_preset["active"] = bool(preset["vUzn"])
            saved_presets.append(saved_preset)
        saved_sheet = {"name": sheet["TrVp"], "presets": saved_presets}
        if sheet.get("lBkr") in (1, 2):
            saved_sheet["isDefault"] = sheet["lBkr"] == 2
        if all(key in sheet for key in _SHEET_SLOTS):
            saved_sheet["playerIds"] = [_player_id(sheet[key]) for key in _SHEET_SLOTS]
        tactics.append(saved_sheet)
        legacy_tactics.append({"name": sheet["TrVp"], "presets": legacy_presets})

    if not tactics:
        return None
    payload = json.dumps({"readerRevision": 2, "tactics": tactics}, ensure_ascii=True, separators=(",", ":"))
    legacy = json.dumps(legacy_tactics, ensure_ascii=True, separators=(",", ":"))
    return SavedCareerSetup(raw_team - 1, payload, hashlib.sha256(payload.encode("ascii")).hexdigest(), legacy)


def _player_id(raw_id: int) -> int | None:
    return raw_id - 1 if 1 < raw_id < 0x7FFFF else None


def persist_save_career_setup(conn: sqlite3.Connection, snapshot_id: int, fixture_id: int,
                              source_mtime_ns: int, setup: SavedCareerSetup) -> int:
    return conn.execute(
        """INSERT INTO fc26_save_career_setup
           (snapshot_id,source_fixture_id,source_mtime_ns,payload_sha256,payload_json)
           SELECT s.id,f.id,?,?,? FROM snapshots s JOIN fixtures f ON f.career_id=s.career_id
           WHERE s.id=? AND f.id=? AND s.managed_team_ea_id=?
           ON CONFLICT(snapshot_id) DO UPDATE SET source_fixture_id=excluded.source_fixture_id,
               source_mtime_ns=excluded.source_mtime_ns,payload_sha256=excluded.payload_sha256,payload_json=excluded.payload_json
           WHERE excluded.source_mtime_ns>fc26_save_career_setup.source_mtime_ns
              OR (excluded.source_mtime_ns=fc26_save_career_setup.source_mtime_ns
                  AND excluded.source_fixture_id=fc26_save_career_setup.source_fixture_id
                  AND json_extract(fc26_save_career_setup.payload_json,'$.readerRevision') IS NULL
                  AND json_extract(fc26_save_career_setup.payload_json,'$.tactics')=json(?))""",
        (source_mtime_ns, setup.sha256, setup.payload, snapshot_id, fixture_id, setup.team_id, setup.legacy_tactics),
    ).rowcount


def snapshot_save_career_setup(conn: sqlite3.Connection, snapshot_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT setup.*,s.career_date FROM fc26_save_career_setup setup
           JOIN snapshots s ON s.id=setup.snapshot_id WHERE setup.snapshot_id=?""", (snapshot_id,),
    ).fetchone()
    if row is None:
        return None
    # Early versions stored TcEm counters alongside tactics. Expose only
    # tactics even when the selected snapshot was imported by that version.
    tactics = json.loads(row["payload_json"]).get("tactics", [])
    return {"tactics": tactics,
            "source": {"kind": "fc26_save_career_setup", "snapshotId": snapshot_id,
                       "observedCareerDate": row["career_date"], "sourceFixtureId": row["source_fixture_id"],
                       "sha256": row["payload_sha256"]}}


def squad_save_tactics(setup: dict[str, Any], players: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare the saved sheets using only the selected snapshot's roster."""
    sheets = setup["tactics"]
    defaults = [sheet for sheet in sheets if sheet.get("isDefault")]
    default = defaults[0] if len(defaults) == 1 else None
    roster_slots = {player["ea_player_id"]: player.get("teamsheet_slot_raw") for player in players}
    starter_ids = {player_id for player_id, slot in roster_slots.items() if slot in POSITION_BY_ID}
    bench_ids = {player_id for player_id, slot in roster_slots.items() if slot == 28}
    default_ids = default.get("playerIds") if default else None
    bench_size = None
    if (default_ids and len(starter_ids) == 11 and set(default_ids[:11]) == starter_ids
            and bench_ids and set(default_ids[11:11 + len(bench_ids)]) == bench_ids):
        # The export identifies the bench size of the managed club at this cut.
        # Use it on the other sheets only when the favourite confirms the boundary.
        if all(roster_slots.get(player_id) == 29 for player_id in default_ids[11 + len(bench_ids):] if player_id):
            bench_size = len(bench_ids)

    result = []
    for sheet in sheets:
        entry = {key: value for key, value in sheet.items() if key != "playerIds"}
        entry["isDefault"] = sheet is default if default else None
        ids = sheet.get("playerIds")
        if ids and any(ids):
            counts = Counter(ids)
            # Use presets that agree with the ordered XI in the sheet. Competing
            # saves may agree on the players while recording different positions.
            matches = [preset for preset in sheet["presets"]
                       if [slot["playerId"] for slot in preset["players"]] == ids[:11]]
            active = [preset for preset in sheet["presets"] if preset.get("active")]
            candidates = active if len(active) == 1 and active[0] in matches else matches
            lineup = []
            for index, player_id in enumerate(ids):
                if player_id is None or counts[player_id] != 1:
                    continue
                if index < 11:
                    positions = {preset["players"][index]["position"] for preset in candidates}
                    position = next(iter(positions)) if len(positions) == 1 else None
                    if position is None and sheet is default and player_id in starter_ids:
                        position = POSITION_BY_ID[roster_slots[player_id]]
                    lineup.append({"playerId": player_id, "group": "xi", "position": position})
                else:
                    group = "outside_xi"
                    if bench_size is not None:
                        group = "bench" if index < 11 + bench_size else "reserve"
                    elif sheet is default:
                        group = {28: "bench", 29: "reserve"}.get(roster_slots.get(player_id), group)
                    lineup.append({"playerId": player_id, "group": group})
            entry["lineup"] = lineup
        result.append(entry)
    return {"source": setup["source"], "sheets": sorted(result, key=lambda sheet: not sheet["isDefault"])}
