"""Reconcile accepted club negotiations in a save with an independent history export."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from struct import pack, unpack_from
from typing import Any

from .media_utils import season_start_from_date


SOURCE = "fc26_save_transfer_fee"
EVENT_TYPE = "transfer_fee_observation"
READER_REVISION = "fc26-club-negotiation-v1"
MAX_REFERENCE_BYTES = 4 * 1024 * 1024
_BLOCK_START = b"\x04\x00\x00\x00mfrt"
_BLOCK_END = b"\x04\x00\x00\x00mcct"
_OFFER_SIZE = 41
_REQUEST_SIZE = 38
_ACTION_SIZE = 10
_MAX_ITEMS = 128
_CSV_FIELDS = (
    "type", "date", "playerid", "exchangeplayerid", "teamfromid", "teamtoid",
    "playername", "exchangeplayername", "teamfromname", "teamtoname", "fee", "total_deal_value",
)

TransferKey = tuple[int, int, int]


@dataclass(frozen=True)
class AcceptedNegotiation:
    day: str
    cash: int
    exchange_player: int | None


@dataclass(frozen=True)
class VerifiedTransferFee:
    key: TransferKey
    agreement_day: str
    club_acceptance_day: str
    cash: int


@dataclass(frozen=True)
class VerifiedTransferFees:
    save_sha256: str
    reference_sha256: str
    fees: tuple[VerifiedTransferFee, ...]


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
    return data[start + len(_BLOCK_START):end]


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


def _negotiations(block: bytes, key: TransferKey) -> list[AcceptedNegotiation]:
    player_id, seller, buyer = key
    prefix = pack("<III", player_id, buyer, seller)
    negotiations = []
    offset = block.find(prefix)
    while offset >= 0:
        if offset > 0 and block[offset - 1] == 1:
            try:
                accepted = _accepted_negotiation(block, offset)
            except ValueError:
                accepted = None
            if accepted is not None:
                negotiations.append(accepted)
        offset = block.find(prefix, offset + len(prefix))
    return negotiations


def _reference_rows(reference: bytes, fixture_teams: tuple[int, int]) -> dict[TransferKey, set[tuple[str, int, int | None, bool]]]:
    rows: dict[TransferKey, set[tuple[str, int, int | None, bool]]] = defaultdict(set)
    try:
        # Names are not used to match rows. Replacement keeps a non-UTF-8 name
        # from discarding otherwise valid numeric fields in a legacy export.
        reader = csv.reader(io.StringIO(reference.decode("utf-8-sig", errors="replace")), strict=True)
        header = tuple(next(reader, ()))
        has_confirmation = header == (*_CSV_FIELDS, "fee_confirmed")
        if header != _CSV_FIELDS and not has_confirmation:
            return {}
        for row in reader:
            # The stock writer does not quote names containing commas. The
            # first six and the final monetary columns are independent of names.
            if len(row) < len(header) or row[0].strip().lower() != "transfer":
                continue
            try:
                key = (int(row[2]), int(row[4]), int(row[5]))
                exchange = int(row[3].strip() or "0")
                cash, total = map(int, row[-3:-1] if has_confirmation else row[-2:])
                day = _day(row[1].strip())
            except ValueError:
                continue
            if (not all(0 < value < 2**31 for value in key) or key[1] == key[2]
                    or (key[1] not in fixture_teams and key[2] not in fixture_teams) or exchange < 0
                    or not 0 <= cash <= total < 2**31):
                continue
            # The stock export can substitute zero for a missing club record.
            zero_confirmed = has_confirmation and row[-1].strip().lower() == "true"
            rows[key].add((day, cash, exchange or None, zero_confirmed))
    except csv.Error:
        return {}
    return rows


def verify_save_transfer_fees(data: bytes, reference: bytes, fixture_teams: tuple[int, int]) -> VerifiedTransferFees | None:
    block = _block(data)
    if block is None or not 0 < len(reference) <= MAX_REFERENCE_BYTES:
        return None
    verified = []
    for key, reference_rows in sorted(_reference_rows(reference, fixture_teams).items()):
        if len(reference_rows) != 1:
            continue
        agreed, cash, exchange, zero_confirmed = next(iter(reference_rows))
        accepted = [item for item in _negotiations(block, key) if item.day <= agreed]
        if len(accepted) != 1 or (cash == 0 and not zero_confirmed):
            continue
        offer = accepted[0]
        if (offer.cash, offer.exchange_player) == (cash, exchange):
            verified.append(VerifiedTransferFee(key, agreed, offer.day, cash))
    if not verified:
        return None
    return VerifiedTransferFees(hashlib.sha256(data).hexdigest(), hashlib.sha256(reference).hexdigest(),
                                tuple(verified))


def persist_transfer_fees(conn: sqlite3.Connection, snapshot_id: int, fixture_id: int, match_day: str,
                          verified: VerifiedTransferFees) -> int:
    snapshot = conn.execute(
        """SELECT s.career_id,s.season_index,s.career_date,s.managed_team_ea_id
           FROM snapshots s JOIN fixtures f ON f.career_id=s.career_id
           WHERE s.id=? AND f.id=?""",
        (snapshot_id, fixture_id),
    ).fetchone()
    if snapshot is None:
        return 0
    career_id, season, observed, team = snapshot
    season_year = season_start_from_date(observed)
    if season_year is None or observed < match_day:
        return 0
    season_start = date(season_year, 7, 1).isoformat()
    recorded_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    saved = 0
    for fee in verified.fees:
        player, seller, buyer = fee.key
        if team not in (seller, buyer) or not season_start <= fee.club_acceptance_day <= fee.agreement_day <= observed:
            continue
        facts = {
            "snapshot_id": snapshot_id, "fixture_id": fixture_id, "fee": fee.cash, "currency": "EUR",
            "club_acceptance_date": fee.club_acceptance_day, "save_sha256": verified.save_sha256,
            "reference_sha256": verified.reference_sha256, "reader_revision": READER_REVISION,
        }
        identity = (career_id, snapshot_id, player, seller, buyer, fee.agreement_day, fee.cash)
        public_id = f"{SOURCE}:" + hashlib.sha256(json.dumps(identity).encode("ascii")).hexdigest()
        saved += conn.execute(
            """INSERT INTO transfer_market_events
               (public_id,career_id,player_ea_id,event_type,from_team_ea_id,to_team_ea_id,
                detected_date,effective_date,season_index,source,confidence,facts_json,created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(public_id) DO NOTHING""",
            (public_id, career_id, player, EVENT_TYPE, seller, buyer, observed, fee.agreement_day, season,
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
    matches: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
    for player, seller, buyer, agreed, raw, sequence, snapshot_id in rows:
        candidates = [item for item in by_key.get((player, seller, buyer), ())
                      if agreed <= item["date"] and sequences.get(item["toSnapshotId"], sequence + 1) <= sequence]
        if len(candidates) == 1:
            facts = json.loads(raw)
            fee = facts.get("fee")
            if type(fee) is int and fee >= 0 and facts.get("currency") == "EUR":
                matches[candidates[0]["eventKey"]].append((fee, snapshot_id, agreed))
    for item in derived:
        observations = matches.get(item["eventKey"])
        if not observations:
            continue
        amounts = {fee for fee, _, _ in observations}
        if len(amounts) != 1 or (item["fee"] is not None and item["fee"] not in amounts):
            item["fee"] = None
            item.pop("feeProvenance", None)
            continue
        item["fee"], snapshot_id, agreed = observations[0]
        item["feeProvenance"] = {"kind": SOURCE, "snapshotId": snapshot_id, "agreementDate": agreed}
