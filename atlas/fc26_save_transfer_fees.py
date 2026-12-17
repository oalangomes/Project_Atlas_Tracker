"""Reconcile accepted club negotiations in a save with completed roster movements."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from struct import pack, unpack_from
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import sqlite3


from .media_utils import season_start_from_date


SOURCE = "fc26_save_transfer_fee"
EVENT_TYPE = "transfer_fee_observation"
READER_REVISION = "fc26-club-negotiation-v2"
_MAX_NEGOTIATION_BYTES = 4 * 1024 * 1024
_BLOCK_START = b"\x04\x00\x00\x00mfrt"
_BLOCK_END = b"\x04\x00\x00\x00mcct"
_OFFER_SIZE = 41
_REQUEST_SIZE = 38
_ACTION_SIZE = 10
_MAX_ITEMS = 128
TransferKey = tuple[int, int, int]


@dataclass(frozen=True)
class AcceptedNegotiation:
    day: str
    cash: int
    exchange_player: int | None


@dataclass(frozen=True)
class SavedTransferNegotiations:
    save_sha256: str
    block: bytes


@dataclass(frozen=True)
class LocatedNegotiation:
    key: TransferKey
    byte_offset: int
    accepted: AcceptedNegotiation


@dataclass(frozen=True)
class TransferNegotiationEvidence:
    save_sha256: str
    block_sha256: str
    accepted: tuple[LocatedNegotiation, ...]

    def for_key(self, key: TransferKey) -> list[AcceptedNegotiation]:
        return [row.accepted for row in self.accepted if row.key == key]


@dataclass(frozen=True)
class TransferFee:
    key: TransferKey
    negotiation: AcceptedNegotiation
    movement_snapshot_id: int


@dataclass(frozen=True)
class TransferFeeBatch:
    career_id: int
    season_index: int
    observed_date: str
    fees: tuple[TransferFee, ...]


def _day(value: str | int) -> str:
    text = str(value)
    if len(text) == 8 and text.isascii() and text.isdecimal():
        text = f"{text[:4]}-{text[4:6]}-{text[6:]}"
    day = date.fromisoformat(text)
    if not 2024 <= day.year <= 2100:
        raise ValueError("Date outside the FC 26 career calendar")
    return day.isoformat()


def _block(data: bytes) -> bytes | None:
    start = data.find(_BLOCK_START)
    end = data.find(_BLOCK_END, start + len(_BLOCK_START)) if start >= 0 else -1
    if end < 0 or data.find(_BLOCK_START, start + len(_BLOCK_START)) >= 0:
        return None
    if data.find(_BLOCK_END) != end or data.find(_BLOCK_END, end + len(_BLOCK_END)) >= 0:
        return None
    start += len(_BLOCK_START)
    return data[start:end] if 0 < end - start <= _MAX_NEGOTIATION_BYTES else None


def read_save_transfer_negotiations(data: bytes) -> SavedTransferNegotiations | None:
    block = _block(data)
    if block is None:
        return None
    return SavedTransferNegotiations(hashlib.sha256(data).hexdigest(), block)


def _vector(block: bytes, offset: int, width: int) -> range:
    if offset + 5 > len(block) or block[offset] != 1:
        raise ValueError("Unsupported vector header")
    count = unpack_from("<I", block, offset + 1)[0]
    start = offset + 5
    end = start + count * width
    if count > _MAX_ITEMS or end > len(block):
        raise ValueError("Invalid vector size")
    return range(start, end, width)


def _accepted_negotiation(block: bytes, offset: int) -> AcceptedNegotiation | None:
    # These are serialized save records, whose lengths differ from the live
    # objects read by the Live Editor. The last club action selects the cash field.
    offers = _vector(block, offset + 12, _OFFER_SIZE)
    requests = _vector(block, offers.stop, _REQUEST_SIZE)
    actions = _vector(block, requests.stop, _ACTION_SIZE)
    if not actions:
        return None
    if any(block[item] != 1 or block[item + 5] != 1 for item in (*offers, *requests)):
        return None
    action_days = []
    for item in actions:
        if block[item:item + 3] != b"\x01\x01\x01" or block[item + 7:item + 9] != b"\x01\x00":
            return None
        action_days.append(_day(unpack_from("<I", block, item + 3)[0]))
    if action_days != sorted(action_days):
        return None
    last_action = block[actions[-1] + 9]
    if last_action == 0 and offers:
        record, fee_offset = offers[-1], 14
    elif last_action == 4 and requests:
        record, fee_offset = requests[-1], 11
    else:
        return None
    cash = unpack_from("<i", block, record + fee_offset)[0]
    exchange = unpack_from("<i", block, record + 1)[0]
    if cash < 0 or exchange < -1:
        return None
    return AcceptedNegotiation(action_days[-1], cash, exchange if exchange > 0 else None)


def _located_negotiations(block: bytes, key: TransferKey):
    player_id, seller, buyer = key
    prefix = pack("<III", player_id, buyer, seller)
    offset = block.find(prefix)
    while offset >= 0:
        if offset > 0 and block[offset - 1] == 1:
            try:
                accepted = _accepted_negotiation(block, offset)
            except ValueError:
                accepted = None
            if accepted is not None:
                yield offset, accepted
        offset = block.find(prefix, offset + len(prefix))


def _negotiations(block: bytes, key: TransferKey) -> list[AcceptedNegotiation]:
    return [accepted for _, accepted in _located_negotiations(block, key)]


def extract_transfer_negotiation_evidence(source: SavedTransferNegotiations) -> TransferNegotiationEvidence:
    """Discover candidate keys from the save, then apply legacy per-key framing.

    A candidate remains an observation until an eligible roster movement confirms it.
    The marker and first vector header only narrow candidates for the existing parser.
    """
    block = source.block
    keys = set()
    offset = block.find(b"\x01")
    while 0 <= offset < len(block) - 17:
        start = offset + 1
        if block[start + 12] == 1:
            player, buyer, seller = unpack_from("<III", block, start)
            if all(0 < value < 2**31 for value in (player, buyer, seller)):
                try:
                    accepted = _accepted_negotiation(block, start)
                except ValueError:
                    accepted = None
                if accepted is not None:
                    keys.add((player, seller, buyer))
        offset = block.find(b"\x01", start)
    rows = tuple(LocatedNegotiation(key, offset, accepted)
                 for key in sorted(keys) for offset, accepted in _located_negotiations(block, key))
    return TransferNegotiationEvidence(source.save_sha256, hashlib.sha256(block).hexdigest(), rows)


def resolve_transfer_fees(conn: sqlite3.Connection, snapshot_id: int, fixture_id: int, match_day: str,
                          source: SavedTransferNegotiations | TransferNegotiationEvidence) -> TransferFeeBatch | None:
    # Import at the point of use so the save reader and the queries can share
    # the established movement rules, including loan and identity exclusions.
    from .server_query_analysis import AnalysisQueryMixin

    snapshot = conn.execute(
        """SELECT s.career_id,s.season_index,s.career_date,s.managed_team_ea_id,s.import_sequence
           FROM snapshots s JOIN fixtures f ON f.career_id=s.career_id
           WHERE s.id=? AND f.id=?""",
        (snapshot_id, fixture_id),
    ).fetchone()
    if snapshot is None:
        return None
    career_id, season, observed, team, sequence = snapshot
    season_year = season_start_from_date(observed)
    if season_year is None or observed < match_day or not team:
        return None
    season_start = date(season_year, 7, 1).isoformat()
    events = AnalysisQueryMixin()._snapshot_transfer_events(
        conn, career_id, season, team_id=team, as_of_sequence=sequence,
    )
    by_key: dict[TransferKey, list[dict[str, Any]]] = defaultdict(list)
    for item in events:
        key = (item["player_ea_id"], item["from_team_ea_id"], item["to_team_ea_id"])
        if all(type(value) is int and 0 < value < 2**31 for value in key):
            by_key[key].append(item)
    fees = []
    for key, movements in by_key.items():
        observations = (source.for_key(key) if isinstance(source, TransferNegotiationEvidence)
                        else _negotiations(source.block, key))
        accepted = [entry for entry in observations if season_start <= entry.day <= observed]
        if len(accepted) != 1:
            continue
        negotiation = accepted[0]
        # A serialized zero alone does not distinguish a free transfer from
        # unsupported financial terms. Keep existing confirmed zeros readable.
        if negotiation.cash == 0:
            continue
        candidates = [movement for movement in movements if negotiation.day <= movement["date"]]
        if len(candidates) == 1:
            fees.append(TransferFee(key, negotiation, candidates[0]["toSnapshotId"]))
    return TransferFeeBatch(career_id, season, observed, tuple(fees))


def persist_transfer_fees(conn: sqlite3.Connection, snapshot_id: int, fixture_id: int, match_day: str,
                          source: SavedTransferNegotiations | TransferNegotiationEvidence) -> int:
    batch = resolve_transfer_fees(conn, snapshot_id, fixture_id, match_day, source)
    if batch is None:
        return 0
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    saved = 0
    for fee in batch.fees:
        player, seller, buyer = fee.key
        negotiation = fee.negotiation
        facts = {
            "snapshot_id": snapshot_id, "fixture_id": fixture_id, "fee": negotiation.cash, "currency": "EUR",
            "club_acceptance_date": negotiation.day, "save_sha256": source.save_sha256,
            "reader_revision": READER_REVISION, "transfer_snapshot_id": fee.movement_snapshot_id,
        }
        if negotiation.exchange_player is not None:
            facts["exchange_player_id"] = negotiation.exchange_player
        identity = (batch.career_id, snapshot_id, player, seller, buyer, negotiation.day, negotiation.cash)
        public_id = f"{SOURCE}:" + hashlib.sha256(json.dumps(identity).encode("ascii")).hexdigest()
        saved += conn.execute(
            """INSERT INTO transfer_market_events
               (public_id,career_id,player_ea_id,event_type,from_team_ea_id,to_team_ea_id,
                detected_date,effective_date,season_index,source,confidence,facts_json,created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(public_id) DO NOTHING""",
            (public_id, batch.career_id, player, EVENT_TYPE, seller, buyer, batch.observed_date, negotiation.day,
             batch.season_index,
             SOURCE, "verified", json.dumps(facts, separators=(",", ":")), recorded_at),
        ).rowcount
    return saved


def attach_transfer_fees(conn: sqlite3.Connection, career_id: int, season: int, as_of_sequence: int | None,
                         derived: list[dict[str, Any]]) -> None:
    if not derived:
        return
    rows = conn.execute(
        """SELECT t.player_ea_id,t.from_team_ea_id,t.to_team_ea_id,t.effective_date,t.facts_json,
                  s.import_sequence,s.id
           FROM transfer_market_events t
           JOIN snapshots s ON s.id=json_extract(CASE WHEN json_valid(t.facts_json) THEN t.facts_json END,'$.snapshot_id')
             AND s.career_id=t.career_id AND s.season_index=t.season_index
           WHERE t.career_id=? AND t.season_index=? AND t.event_type=? AND t.source=? AND t.confidence='verified'
             AND (? IS NULL OR s.import_sequence<=?)
           ORDER BY s.import_sequence,s.id,t.id""",
        (career_id, season, EVENT_TYPE, SOURCE, as_of_sequence, as_of_sequence),
    ).fetchall()
    if not rows:
        return
    sequences = dict(conn.execute(
        "SELECT id,import_sequence FROM snapshots WHERE career_id=? AND season_index=?", (career_id, season),
    ).fetchall())
    by_key: dict[TransferKey, list[dict[str, Any]]] = defaultdict(list)
    for item in derived:
        key = (item["player_ea_id"], item["from_team_ea_id"], item["to_team_ea_id"])
        by_key[key].append(item)
    matches: dict[str, list[tuple[int, int, str, bool]]] = defaultdict(list)
    for player, seller, buyer, agreed, raw, sequence, snapshot_id in rows:
        facts = json.loads(raw)
        movement_snapshot = facts.get("transfer_snapshot_id")
        candidates = [item for item in by_key.get((player, seller, buyer), ())
                      if agreed <= item["date"] and sequences.get(item["toSnapshotId"], sequence + 1) <= sequence
                      and (movement_snapshot is None or movement_snapshot == item["toSnapshotId"])]
        if len(candidates) == 1:
            fee = facts.get("fee")
            if type(fee) is int and fee >= 0 and facts.get("currency") == "EUR":
                matches[candidates[0]["eventKey"]].append((fee, snapshot_id, agreed, movement_snapshot is not None))
    for item in derived:
        observations = matches.get(item["eventKey"])
        if not observations:
            continue
        amounts = {fee for fee, _, _, _ in observations}
        if len(amounts) != 1 or (item["fee"] is not None and item["fee"] not in amounts):
            item["fee"] = None
            item.pop("feeProvenance", None)
            continue
        item["fee"], snapshot_id, agreed, from_save = observations[0]
        date_field = "clubAcceptanceDate" if from_save else "agreementDate"
        item["feeProvenance"] = {"kind": SOURCE, "snapshotId": snapshot_id, date_field: agreed}
