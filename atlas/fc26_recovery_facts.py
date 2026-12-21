"""Validated last-match evidence for partial recovery. No storage access."""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from math import isfinite
from struct import unpack_from

from .fc26_save_match import (
    _FACTS_HEADER, _TEAM_START, _TEAM_RECORD_SIZE, _PLAYER_START, _PLAYER_COUNT_OFFSET,
    _PLAYER_RECORD_SIZE, _FACTS_TAIL_SIZE, _HISTORY_RECORDS_START, _HISTORY_RECORD_SIZE,
    _HISTORY_TAIL_SIZE, _HISTORY_COUNT_OFFSET,
)
from .fc26_save_observations import decode_save_possession
from .fc26_save_participation import _HEADER_SIZE, _RECORD_SIZE, _TRAILER_SIZE

# FC26 MXIF v1. Reserved counters remain absent. A pass intercepted by the
# opponent belongs to the passer, never to that player's defensive totals.
_PLAYER = """player_id goals shots_total possessions_won fouls_committed passes_total
pass_accuracy_pct offsides dribbles_total dribble_success_pct tackles_total tackles_won
tackle_success_pct goalkeeper_save_rate_pct passes_intercepted passes_completed crosses_attempted
crosses_completed cross_accuracy_pct through_passes_completed lobbed_through_passes_completed
key_passes lobbed_passes_completed ground_passes_completed set_piece_passes_completed
shots_total_detail shots_on_target shot_accuracy_pct shots_off_target xg blocks clearances
aerial_duels_total aerial_duels_won aerial_duel_success_pct beaten_by_opponent""".split()
_TEAM = """xg shot_accuracy_pct shots_total possession_pct passes_total pass_accuracy_pct
tackles_total mxif_slot_7 interceptions passes_completed crosses_attempted crosses_completed
cross_accuracy_pct through_passes_attempted through_passes_completed through_pass_accuracy_pct
lobbed_through_passes_attempted lobbed_through_passes_completed lobbed_through_pass_accuracy_pct
wing_passes - - line_breaking_passes - - mxif_slot_25 - - one_two_attempted one_two_completed
one_two_success_pct lobbed_passes_attempted lobbed_passes_completed lobbed_pass_accuracy_pct
- - - set_piece_passes_attempted set_piece_passes_completed set_piece_pass_accuracy_pct
shots_on_target - - blocks clearances aerial_duels_won beaten_by_opponent saves""".split()


class InsufficientEvidence(ValueError):
    """Do not publish a partial when the evidence cannot identify one game."""


def require(ok, reason):
    if not ok:
        raise InsufficientEvidence(reason)


def _block(data, marker, count_offset, header, width, tail, boundary):
    start = data.find(marker)
    require(start >= 0 and start + header <= len(data), "missing last-match block")
    count = unpack_from("<I", data, start + count_offset)[0]
    end = start + header + count * width + tail
    require(0 < count and end - start <= 131072 and data.startswith(boundary, end), "invalid block length")
    return data[start:end]


def extract_blocks(data):
    return {
        "mxif": _block(data, _FACTS_HEADER, _PLAYER_COUNT_OFFSET, _PLAYER_START,
                       _PLAYER_RECORD_SIZE, _FACTS_TAIL_SIZE, b"mrni"),
        "mham": _block(data, b"mham", _HISTORY_COUNT_OFFSET, _HISTORY_RECORDS_START,
                       _HISTORY_RECORD_SIZE, _HISTORY_TAIL_SIZE, b"mssm"),
        "mflp": _block(data, b"mflp\x01\x01", 21, _HEADER_SIZE, _RECORD_SIZE, _TRAILER_SIZE, b"mglp"),
    }


def decode_blocks(blocks):
    # Reuse the save parser's date copies, score, roster and MFLP checks.
    data = (b"FBCHUNKS" + blocks["mxif"] + b"mrni" + blocks["mham"] + b"mssm"
            + blocks["mflp"] + b"mglp")
    require(extract_blocks(data) == blocks, "ambiguous block boundaries")
    match = decode_save_possession(data)
    require(match and match.participation and match.mxif_sha256 == sha256(blocks["mxif"]).hexdigest()
            and match.participation.block_hash == sha256(blocks["mflp"]).hexdigest(), "invalid participation")
    return replace(match, career_feed=None, career_setup=None, transfer_negotiations=None)


def _fields(block, start, names):
    result = {}
    for slot, name in enumerate(names):
        if name == "-":
            continue
        offset = start + 4 * slot
        if name == "xg":
            value = unpack_from("<f", block, offset)[0]
            if isfinite(value) and 0 <= value <= 100:
                result[name] = round(value, 6)
        else:
            value = unpack_from("<I", block, offset)[0]
            if value <= (100 if name.endswith("_pct") else 10000) or name == "player_id":
                result[name] = value
    return result


def read_side(block, side):
    count = unpack_from("<I", block, _PLAYER_COUNT_OFFSET)[0] // 2
    team = _fields(block, _TEAM_START + side * _TEAM_RECORD_SIZE, _TEAM)
    players = {}
    for slot in range(count):
        player = _fields(block, _PLAYER_START + (side * count + slot) * _PLAYER_RECORD_SIZE, _PLAYER)
        pid = player["player_id"]
        if pid not in (0, 0xFFFFFFFF):
            require(pid not in players, "duplicate MXIF player")
            players[pid] = dict(player, mxif_slot_index=slot)
    return team, players


def read_ratings(block):
    # Last float of the ten-rating window, only for validated participants.
    ratings = {}
    for offset in range(_HEADER_SIZE, len(block) - _TRAILER_SIZE, _RECORD_SIZE):
        pid = unpack_from("<I", block, offset)[0]
        value = unpack_from("<f", block, offset + 49)[0]
        if block[offset + 88] != 255 and 0 < value <= 10 and abs(value - round(value, 1)) < 1e-5:
            ratings[pid] = round(value, 1)
    return ratings
