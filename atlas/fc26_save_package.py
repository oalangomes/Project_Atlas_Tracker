"""FC26 normalized save records and the v1 package contract."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .extraction_package import PackageError, verify_package
from .fc26_save_career_setup import SavedCareerSetup
from .fc26_save_feed import SavedCareerFeed
from .fc26_save_match import READER_REVISION
from .fc26_save_observations import PASS_METRICS, PLAYER_PASS_KEYS, SavedMatchPossession, SavedPlayerPassing
from .fc26_save_participation import PlayerParticipation, SavedParticipation
from .fc26_save_transfer_fees import AcceptedNegotiation, LocatedNegotiation, TransferNegotiationEvidence


_DOMAIN = "fc26_match_cohort"
_ADAPTER = ("ea_fc_26", "fc26-match-cohort", "career_save")
_VERSION = "1.0.0"
SAVE_PACKAGE_PRODUCER = (_VERSION, READER_REVISION)
_CONTEXT = ("workspace_id", "career_id", "epoch_id", "snapshot_id", "cut", "revision")
_DOMAINS = {
    "match": ("MXIF", "observed", "mixed"),
    "team_passing": ("MXIF", "extracted", "count"),
    "player_passing": ("MXIF", "extracted", "count"),
    "comparison": ("MXIF", "extracted", "mixed"),
    "participation": ("MFLP", "observed", "mixed"),
    "career_feed": ("mcos/mvlp", "derived", "count"),
    "career_setup": ("mPrV/zdMM/emmj", "extracted", "mixed"),
    "negotiation": ("mfrt", "extracted", "EUR"),
}
_MATCH_FIELDS = ("match_date", "home_id", "away_id", "home_score", "away_score", "home_pct", "away_pct")
_PLAYER_STATS = frozenset((*PLAYER_PASS_KEYS, "ground_passes_completed"))
_TEAM_STATS = frozenset(key for key, _ in PASS_METRICS)
_SHA256 = re.compile("[0-9a-f]{64}")


def _require(condition):
    if not condition:
        raise PackageError("Invalid FC26 evidence record")


def _integer(value, minimum=0, maximum=0xFFFFFFFF):
    return type(value) is int and minimum <= value <= maximum


def _hash(value):
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _payload(text, digest, expected_type):
    _require(isinstance(text, str) and hashlib.sha256(text.encode("ascii")).hexdigest() == digest)
    data = json.loads(text)
    _require(isinstance(data, expected_type))
    return data


def _stat_pairs(values, allowed):
    _require(isinstance(values, list) and all(isinstance(pair, list) and len(pair) == 2
             and isinstance(pair[0], str) and pair[0] in allowed and _integer(pair[1]) for pair in values))
    _require(len(dict(values)) == len(values))
    return tuple(map(tuple, values))


def _day(value):
    return date.fromisoformat(value).isoformat() == value


def _decode(manifest, records):
    _require((manifest["game"], manifest["adapter_id"], manifest["source_type"]) == _ADAPTER
             and manifest["domain"] == _DOMAIN and manifest["record_schema_version"] == 1
             and manifest["adapter_version"] == _VERSION and manifest["producer_version"] == READER_REVISION
             and all(manifest[key] is None for key in _CONTEXT) and not manifest["warnings"])
    groups = {}
    for record in records:
        _require(record.keys() == {"domain", "schema_version", "value", "source_locator", "nature", "unit"})
        domain = record["domain"]
        block, nature, unit = _DOMAINS[domain]
        locator = record["source_locator"]
        expected_scope = {"career_feed": "payload", "career_setup": "payload",
                          "negotiation": "block_relative_offset"}.get(domain, "block")
        _require(type(record["schema_version"]) is int and record["schema_version"] == 1
                 and (record["nature"], record["unit"]) == (nature, unit)
                 and locator.keys() == {"block", "sha256", "scope"} and _hash(locator["sha256"])
                 and (locator["block"], locator["scope"]) == (block, expected_scope))
        groups.setdefault(domain, []).append((record["value"], locator["sha256"]))
    _require(manifest["available_fields"] == sorted(groups)
             and manifest["unavailable_fields"] == sorted(_DOMAINS.keys() - groups.keys()))
    _require(all(len(group) == 1 for name, group in groups.items() if name != "negotiation"))
    basic, mxif = groups["match"][0]
    _require(basic.keys() == {*_MATCH_FIELDS, "home_players", "away_players", "mtime_ns",
                              "compare_passing", "compare_shooting_defending"})
    fields = {key: basic[key] for key in _MATCH_FIELDS}
    _require(_day(fields["match_date"]) and fields["home_id"] != fields["away_id"]
             and all(_integer(fields[f"{side}_id"], 1, 0xFFFFFFFE) and _integer(fields[f"{side}_score"])
                     and _integer(fields[f"{side}_pct"], 0, 100) for side in ("home", "away"))
             and fields["home_pct"] + fields["away_pct"] == 100)
    roster = {}
    for side in ("home", "away"):
        slots = basic[f"{side}_players"]
        _require(isinstance(slots, list) and all(_integer(player, 1, 0xFFFFFFFE) for player in slots)
                 and slots == sorted(set(slots)))
        fields[f"{side}_players"] = frozenset(slots)
        roster[fields[f"{side}_id"]] = fields[f"{side}_players"]
    mtime = basic["mtime_ns"]
    _require(isinstance(mtime, str) and len(mtime) <= 19 and mtime == str(int(mtime)) and
             0 <= int(mtime) <= 2**63 - 1)
    _require(manifest["source_modified_at"] == datetime.fromtimestamp(int(mtime) / 1_000_000_000, timezone.utc)
             .isoformat().replace("+00:00", "Z"))
    flags = (basic["compare_passing"], basic["compare_shooting_defending"])
    _require(all(type(flag) is bool for flag in flags))
    fields["mxif_sha256"] = mxif

    for domain in ("team_passing", "player_passing", "comparison"):
        if domain in groups:
            _require(groups[domain][0][1] == mxif)
    if "team_passing" in groups:
        value, _ = groups["team_passing"][0]
        _require(value.keys() == {"home", "away"})
        fields["home_passes"] = _stat_pairs(value["home"], _TEAM_STATS)
        fields["away_passes"] = _stat_pairs(value["away"], _TEAM_STATS)
    if "player_passing" in groups:
        value, _ = groups["player_passing"][0]
        players = []
        for row in value:
            _require(row.keys() == {"player_id", "team_id", "stats"} and _integer(row["team_id"], 1)
                     and _integer(row["player_id"], 1) and row["player_id"] in roster[row["team_id"]])
            players.append(SavedPlayerPassing(row["player_id"], row["team_id"], _stat_pairs(row["stats"], _PLAYER_STATS)))
        _require(len({row.player_id for row in players}) == len(players))
        fields["player_passes"] = tuple(players)
    if "comparison" in groups:
        value, _ = groups["comparison"][0]
        comparison = json.loads(value)
        expected = ({"home", "away"} if flags[0] else set()) | ({"shootingAndDefending"} if flags[1] else set())
        _require(isinstance(comparison, dict) and comparison and comparison.keys() <= expected)
        fields["comparison_json"] = value
    if "participation" in groups:
        value, digest = groups["participation"][0]
        _require(value.keys() == {"team_id", "players", "block_hash"} and value["block_hash"] == digest
                 and _integer(value["team_id"], 1) and value["team_id"] in roster)
        players = tuple(PlayerParticipation(**row) for row in value["players"])
        _require(all(_integer(row.player_id, 1) and row.player_id in roster[value["team_id"]]
                     and _integer(row.status) and row.status in (0, 8, 12, 16)
                     and _integer(row.minutes, 1, 254) and _integer(row.entry_minute, 0, 254)
                     and (row.entry_minute > 0) == (row.status == 16)
                     and _integer(row.position_code) for row in players)
                 and len({row.player_id for row in players}) == len(players)
                 and sum(row.status != 16 for row in players) == 11)
        fields["participation"] = SavedParticipation(value["team_id"], players, digest)
    if "career_feed" in groups:
        value, digest = groups["career_feed"][0]
        _require(value.keys() == {"sha256", "records_json"} and value["sha256"] == digest)
        feed = _payload(value["records_json"], digest, list)
        _require(all(row.keys() == {"category", "key", "count"} and row["category"] in ("news", "social", "chat")
                     and isinstance(row["key"], str) and _integer(row["count"], 1) for row in feed))
        fields["career_feed"] = SavedCareerFeed(**value)
    if "career_setup" in groups:
        value, digest = groups["career_setup"][0]
        _require(value.keys() == {"team_id", "payload", "sha256", "legacy_tactics"} and value["sha256"] == digest
                 and _integer(value["team_id"], 1) and value["team_id"] in roster)
        setup = _payload(value["payload"], digest, dict)
        _require(setup.keys() == {"readerRevision", "tactics"} and setup["readerRevision"] == 2
                 and isinstance(setup["tactics"], list) and isinstance(json.loads(value["legacy_tactics"]), list))
        fields["career_setup"] = SavedCareerSetup(**value)
    if "negotiation" in groups:
        accepted = []
        block_hashes = set()
        for value, digest in groups["negotiation"]:
            _require(value.keys() == {"key", "byte_offset", "accepted"} and len(value["key"]) == 3
                     and all(_integer(key, 1, 2**31 - 1) for key in value["key"])
                     and _integer(value["byte_offset"], 1, min(manifest["source_size_bytes"] - 1, 4 * 1024 * 1024 - 1)))
            candidate = AcceptedNegotiation(**value["accepted"])
            _require(_day(candidate.day) and _integer(candidate.cash, 0, 2**31 - 1)
                     and (candidate.exchange_player is None or _integer(candidate.exchange_player, 1, 2**31 - 1)))
            accepted.append(LocatedNegotiation(tuple(value["key"]), value["byte_offset"], candidate))
            block_hashes.add(digest)
        _require(len(block_hashes) == 1 and len({row.byte_offset for row in accepted}) == len(accepted))
        fields["transfer_negotiations"] = TransferNegotiationEvidence(
            manifest["source_sha256"], block_hashes.pop(), tuple(accepted))
    return SavedMatchPossession(**fields), int(mtime), flags


def validate_save_records(manifest, records):
    try:
        _decode(manifest, records)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        if isinstance(exc, PackageError):
            raise
        raise PackageError("Malformed FC26 evidence records") from exc


def read_save_package(directory: Path):
    package = verify_package(directory, check_records=validate_save_records)
    return package, *_decode(package.manifest, package.records)
