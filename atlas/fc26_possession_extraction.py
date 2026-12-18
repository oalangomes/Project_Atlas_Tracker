"""Explicit, database-free extraction of the last FC26 match's possession."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from .extraction_package import PackageError, ValidatedPackage, publish_package, verify_package
from .fc26_save_match import READER_REVISION, SavedMatch, read_saved_possession_match
from .save_file import read_stable_save, stable_save_signature


ADAPTER_VERSION = "1.0.0"
RECORD_SCHEMA_VERSION = 1
_UNAVAILABLE = ("actual_participants", "atlas_fixture_id")
_AVAILABLE = ("match", "original_id", "player_slots", "possession_pct", "source_locator")


def _records(match: SavedMatch) -> list[dict]:
    fixture = {"date": match.day.isoformat(), "home_team_id": match.home.team_id, "away_team_id": match.away.team_id,
               "home_score": match.home.goals, "away_score": match.away.goals}
    records = []
    for side, team in (("home", match.home), ("away", match.away)):
        records.append({
            "original_id": team.team_id,
            "original_id_namespace": "ea_fc_26.team",
            "side": side,
            "match": fixture,
            "player_slots": [player["player_id"] for player in team.players],
            "value": team.fields["possession_pct"],
            "unit": "percent",
            "nature": "observed",
            "source_locator": {"block": "MXIF", "block_sha256": match.facts_sha256,
                               "byte_offset": team.possession_offset, "byte_length": 4},
            "unavailable_fields": list(_UNAVAILABLE),
            "warnings": [],
        })
    all_players = [player_id for record in records for player_id in record["player_slots"]]
    if len(set(all_players)) != len(all_players):
        for record in records:
            record["warnings"].append("duplicate_player_slots")
    return records


def _uint32(value, minimum=0):
    return type(value) is int and minimum <= value < 0xFFFFFFFF


def _record_warnings(records: list[dict]) -> list[str]:
    return sorted({warning for record in records for warning in record["warnings"]})


def _validate_possession(manifest: dict, records: list[dict]) -> None:
    if manifest["domain"] != "possession" or manifest["record_schema_version"] != RECORD_SCHEMA_VERSION:
        raise PackageError("Unsupported possession record schema")
    if (manifest["game"], manifest["adapter_id"], manifest["source_type"]) != (
            "ea_fc_26", "fc26-possession", "career_save"):
        raise PackageError("Unexpected possession producer or source type")
    if (manifest["available_fields"] != list(_AVAILABLE)
            or manifest["unavailable_fields"] != list(_UNAVAILABLE)):
        raise PackageError("Unexpected possession coverage")
    if len(records) != 2:
        raise PackageError("Possession requires one record per side")

    for record, side in zip(records, ("home", "away")):
        if record.keys() != {"original_id", "original_id_namespace", "side", "match", "player_slots",
                             "value", "unit", "nature", "source_locator", "unavailable_fields", "warnings"}:
            raise PackageError("Unexpected possession record fields")
        fixture = record["match"]
        if not isinstance(fixture, dict) or fixture.keys() != {
                "date", "home_team_id", "away_team_id", "home_score", "away_score"}:
            raise PackageError("Invalid save fixture identity")
        try:
            day = date.fromisoformat(fixture["date"])
        except (TypeError, ValueError) as exc:
            raise PackageError("Invalid save fixture date") from exc
        if day.isoformat() != fixture["date"]:
            raise PackageError("Invalid save fixture date")
        if (not all(_uint32(fixture[f"{end}_team_id"], 1) and _uint32(fixture[f"{end}_score"])
                    for end in ("home", "away")) or fixture["home_team_id"] == fixture["away_team_id"]):
            raise PackageError("Invalid save fixture teams or score")
        if (record["side"] != side or not _uint32(record["original_id"], 1)
                or record["original_id"] != fixture[f"{side}_team_id"]
                or record["original_id_namespace"] != "ea_fc_26.team"):
            raise PackageError("Possession record does not identify the expected side")
        players = record["player_slots"]
        if not isinstance(players, list) or any(not _uint32(player, 1) for player in players):
            raise PackageError("Invalid saved player slots")
        if (not _uint32(record["value"]) or record["value"] > 100
                or record["unit"] != "percent" or record["nature"] != "observed"):
            raise PackageError("Invalid observed percentage")
        locator = record["source_locator"]
        if (not isinstance(locator, dict)
                or locator.keys() != {"block", "block_sha256", "byte_offset", "byte_length"}
                or locator["block"] != "MXIF" or not isinstance(locator["block_sha256"], str)
                or len(locator["block_sha256"]) != 64
                or any(char not in "0123456789abcdef" for char in locator["block_sha256"])
                or not _uint32(locator["byte_offset"], 1) or type(locator["byte_length"]) is not int
                or locator["byte_length"] != 4
                or locator["byte_offset"] + locator["byte_length"] > manifest["source_size_bytes"]):
            raise PackageError("Invalid possession source locator")
        if record["unavailable_fields"] != list(_UNAVAILABLE):
            raise PackageError("Unexpected possession record coverage")

    home, away = records
    if (home["match"] != away["match"] or home["value"] + away["value"] != 100
            or home["source_locator"]["block_sha256"] != away["source_locator"]["block_sha256"]
            or home["source_locator"]["byte_offset"] >= away["source_locator"]["byte_offset"]):
        raise PackageError("Possession sides disagree on fixture, location or total")
    player_ids = home["player_slots"] + away["player_slots"]
    warnings = [] if len(set(player_ids)) == len(player_ids) else ["duplicate_player_slots"]
    if manifest["warnings"] != warnings or any(record["warnings"] != warnings for record in records):
        raise PackageError("Possession warnings do not match the saved player slots")


def verify_possession_package(directory: Path) -> ValidatedPackage:
    return verify_package(directory, check_records=_validate_possession)


def extract_possession_package(source: Path, output_root: Path) -> Path:
    signature = stable_save_signature(source)
    if signature is None:
        raise PackageError("Source must be a stable, non-empty save of at most 64 MiB")
    data = read_stable_save(source, signature)
    match = read_saved_possession_match(data)
    if match is None:
        raise PackageError("Source did not contain a compatible last match with valid possession")
    records = _records(match)
    modified_at = datetime.fromtimestamp(signature[1] / 1_000_000_000, timezone.utc)
    metadata = {
        "extraction_id": uuid4().hex,
        "domain": "possession",
        "record_schema_version": RECORD_SCHEMA_VERSION,
        "game": "ea_fc_26",
        "game_version": None,
        "adapter_id": "fc26-possession",
        "adapter_version": ADAPTER_VERSION,
        "producer_version": READER_REVISION,
        "source_type": "career_save",
        "source_file_name": source.name,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "source_size_bytes": len(data),
        "source_modified_at": modified_at.isoformat().replace("+00:00", "Z"),
        "extracted_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "workspace_id": None, "career_id": None, "epoch_id": None, "snapshot_id": None, "cut": None, "revision": None,
        "available_fields": list(_AVAILABLE),
        "unavailable_fields": list(_UNAVAILABLE),
        "warnings": _record_warnings(records),
    }
    return publish_package(output_root, metadata, records, check_records=_validate_possession)
