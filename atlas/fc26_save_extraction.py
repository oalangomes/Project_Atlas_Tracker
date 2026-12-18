"""Produce versioned FC26 save evidence without access to storage."""
from __future__ import annotations

import hashlib
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .extraction_package import PackageError, publish_package
from .fc26_save_match import READER_REVISION
from .fc26_save_observations import decode_save_possession
from .fc26_save_package import (
    _ADAPTER, _CONTEXT, _DOMAIN, _DOMAINS, _MATCH_FIELDS, _VERSION,
    read_save_package as read_save_package, validate_save_records,
)
from .fc26_save_transfer_fees import extract_transfer_negotiation_evidence
from .save_file import SaveSignature, read_stable_save, stable_save_signature


def _record(domain, value, digest, *, locator=None):
    block, nature, unit = _DOMAINS[domain]
    return {"domain": domain, "schema_version": 1, "value": value, "nature": nature,
            "unit": unit, "source_locator": {"block": block, "sha256": digest, "scope": locator or "block"}}


def _records(match, mtime_ns, compare_passing, compare_shooting_defending):
    mxif = match.mxif_sha256
    yield _record("match", {
        **{key: getattr(match, key) for key in _MATCH_FIELDS},
        "home_players": sorted(match.home_players), "away_players": sorted(match.away_players),
        "mtime_ns": str(mtime_ns), "compare_passing": compare_passing,
        "compare_shooting_defending": compare_shooting_defending,
    }, mxif)
    if match.home_passes or match.away_passes:
        yield _record("team_passing", {"home": match.home_passes, "away": match.away_passes}, mxif)
    if match.player_passes:
        yield _record("player_passing", [asdict(row) for row in match.player_passes], mxif)
    if match.comparison_json:
        yield _record("comparison", match.comparison_json, mxif)
    if match.participation:
        yield _record("participation", asdict(match.participation), match.participation.block_hash)
    if match.career_feed:
        yield _record("career_feed", asdict(match.career_feed), match.career_feed.sha256, locator="payload")
    if match.career_setup:
        yield _record("career_setup", asdict(match.career_setup), match.career_setup.sha256, locator="payload")
    if match.transfer_negotiations:
        evidence = extract_transfer_negotiation_evidence(match.transfer_negotiations)
        for candidate in evidence.accepted:
            yield _record("negotiation", asdict(candidate), evidence.block_sha256, locator="block_relative_offset")


class UnsupportedSave(PackageError):
    """Stable bytes without a compatible FC26 observation."""


def extract_save_package(source: Path, output_root: Path, *, compare_passing=False,
                         compare_shooting_defending=False, signature: SaveSignature | None = None) -> Path:
    if signature is None:
        signature = stable_save_signature(source)
    if signature is None:
        raise PackageError("Expected a stable FC26 save")
    data = read_stable_save(source, signature)
    match = decode_save_possession(data, compare_passing=compare_passing,
                                   compare_shooting_defending=compare_shooting_defending)
    if match is None:
        raise UnsupportedSave("No compatible last match anchors this save")
    records = list(_records(match, signature[1], compare_passing, compare_shooting_defending))
    present = {record["domain"] for record in records}
    return publish_package(output_root, {
        "extraction_id": uuid4().hex,
        "domain": _DOMAIN, "record_schema_version": 1,
        "game": _ADAPTER[0], "adapter_id": _ADAPTER[1], "source_type": _ADAPTER[2],
        "game_version": None, "adapter_version": _VERSION, "producer_version": READER_REVISION,
        "source_file_name": source.name, "source_size_bytes": len(data),
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "source_modified_at": datetime.fromtimestamp(signature[1] / 1_000_000_000, timezone.utc)
                                     .isoformat().replace("+00:00", "Z"),
        "extracted_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        **dict.fromkeys(_CONTEXT),
        "available_fields": sorted(present), "unavailable_fields": sorted(_DOMAINS.keys() - present),
        "warnings": [],
    }, records, check_records=validate_save_records)
