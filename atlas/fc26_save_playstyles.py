"""Bounded, read-only FC26 player PlayStyle extraction, without snapshot binding.

These fields store unsigned masks directly (unlike the career team ID, which
is offset by one). Field widths and boundaries come from the embedded DB.
Do not use file mtime or last fixture to date the current player state.
"""
from __future__ import annotations

from typing import Any

from .player_playstyles import decode_playstyles


FIELDS = {"ykFq": ("player_id", 19), "juxV": ("trait1", 30),
          "inAr": ("trait2", 17), "OjQY": ("icontrait1", 30), "PqtG": ("icontrait2", 17)}
IDENTITY_FIELDS = {"WVIU": ("birthdate_raw", 20), "enmm": ("nationality_id", 12)}
SIGNATURE = b"DB\0\x08\0\0\0\0"


def read_saved_playstyles(data: bytes) -> list[dict[str, Any]] | None:
    if not data.startswith(b"FBCHUNKS") or len(data) > 64 * 1024 * 1024:
        return None
    def uint(offset: int, size: int = 4) -> int:
        return int.from_bytes(data[offset:offset + size], "little")
    candidates = []
    offset = data.find(SIGNATURE)
    while 0 <= offset <= len(data) - 28:
        end, count = offset + uint(offset + 8), uint(offset + 16)
        start = offset + 28 + count * 8
        if 0 < count <= 128 and start < end <= len(data):
            entries = [(data[o:o + 4], start + uint(o + 4)) for o in range(offset + 24, start - 4, 8)]
            ordered = sorted(entries, key=lambda entry: entry[1])
            bounds = [position for _, position in ordered] + [end]
            if (len({name for name, _ in ordered}) == count and len(set(bounds)) == count + 1
                    and all(start <= p < end for p in bounds[:-1])):
                candidates += [(p, bounds[i + 1]) for i, (name, p) in enumerate(ordered) if name == b"CZUM"]
        offset = data.find(SIGNATURE, offset + len(SIGNATURE))
    if len(candidates) != 1:
        return None
    start, end = candidates[0]
    if start + 36 > end:
        return None
    stride, count, fields = uint(start + 4), uint(start + 18, 2), data[start + 24]
    records = start + 36 + fields * 16
    if not stride or not count or records + stride * count > end:
        return None
    layout = {}
    definitions = FIELDS | IDENTITY_FIELDS
    for offset in range(start + 36, records, 16):
        name = data[offset + 8:offset + 12].decode("latin-1")
        if name not in definitions:
            continue
        kind, bit, width = uint(offset), uint(offset + 4), uint(offset + 12)
        if kind != 3 or width != definitions[name][1] or bit + width > stride * 8 or name in layout:
            return None
        layout[name] = (bit, width)
    if not FIELDS.keys() <= layout.keys():
        return None
    rows, ids = [], set()
    for offset in range(records, records + count * stride, stride):
        row = {}
        for name, (bit, width) in layout.items():
            value = (uint(offset + bit // 8, (bit % 8 + width + 7) // 8) >> (bit % 8)) & ((1 << width) - 1)
            row[definitions[name][0]] = value
        pid = row["player_id"]
        if not 0 < pid < (1 << 19) - 1 or pid in ids:
            return None
        ids.add(pid)
        rows.append({**row, "playStyles": decode_playstyles(row),
                     "identity": {key: row.get(key) for key in ("birthdate_raw", "nationality_id")}})
    return rows
