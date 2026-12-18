"""Version 1 extraction packages, independent of the Atlas database."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Iterable


PACKAGE_VERSION = 1
PACKAGE_SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 64 * 1024
MAX_RECORD_BYTES = 1024 * 1024
MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
_DIGEST = re.compile(r"[0-9a-f]{64}")
_DOMAIN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_CONTEXT = ("workspace_id", "career_id", "epoch_id", "snapshot_id", "cut", "revision")
_TEXT_FIELDS = ("extraction_id", "game", "adapter_id", "adapter_version", "producer_version",
                "source_type", "source_file_name")
_LIST_FIELDS = ("available_fields", "unavailable_fields", "warnings")
_MANIFEST_FIELDS = {
    "package_id", "package_version", "package_schema_version", "record_schema_version", "domain", "status",
    "game_version", "source_sha256", "source_size_bytes", "source_modified_at", "extracted_at",
    "record_count", "artifact_files", *_TEXT_FIELDS, *_LIST_FIELDS, *_CONTEXT,
}
Record = dict[str, Any]
RecordValidator = Callable[[dict[str, Any], list[Record]], None]


class PackageError(ValueError):
    """An extraction source or package did not pass validation."""


@dataclass(frozen=True)
class ValidatedPackage:
    manifest: dict[str, Any]
    records: list[Record]


def _json_bytes(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                           allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise PackageError("Value cannot be serialized as package JSON") from exc


def _parse_object(data: bytes, label: str, limit: int) -> dict:
    if not data or len(data) > limit:
        raise PackageError(f"{label} exceeds its size bounds or is empty")
    try:
        value = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise PackageError(f"Malformed {label}") from exc
    # Re-encoding also rejects duplicate keys, non-finite numbers and extra framing.
    if not isinstance(value, dict) or _json_bytes(value) != data:
        raise PackageError(f"{label} must be a canonical JSON object")
    return value


def _integer(value: Any, minimum: int) -> bool:
    return type(value) is int and minimum <= value <= 2**53 - 1


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _digest(value: Any) -> bool:
    return isinstance(value, str) and _DIGEST.fullmatch(value) is not None


def _timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.endswith("Z"):
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat().replace("+00:00", "Z") == value


def _artifact_name(domain: Any) -> str:
    if not isinstance(domain, str) or _DOMAIN.fullmatch(domain) is None:
        raise PackageError("Invalid package domain")
    return f"{domain}.jsonl"


def _package_id(manifest: dict) -> str:
    body = {key: value for key, value in manifest.items() if key != "package_id"}
    return hashlib.sha256(_json_bytes(body)).hexdigest()


def _validate_manifest(manifest: dict) -> dict:
    if manifest.keys() != _MANIFEST_FIELDS:
        raise PackageError("Unexpected or missing manifest fields")
    for key, supported in (("package_version", PACKAGE_VERSION),
                           ("package_schema_version", PACKAGE_SCHEMA_VERSION)):
        if type(manifest[key]) is not int or manifest[key] != supported:
            raise PackageError(f"Unsupported {key}")
    if manifest["status"] != "complete" or not _integer(manifest["record_schema_version"], 1):
        raise PackageError("Invalid package status or record schema version")
    if any(not _text(manifest[key]) for key in _TEXT_FIELDS):
        raise PackageError("Invalid producer or source metadata")
    name = manifest["source_file_name"]
    if name in (".", "..") or PureWindowsPath(name).name != name or ":" in name:
        raise PackageError("Source file name must be a basename")
    if manifest["game_version"] is not None and not _text(manifest["game_version"]):
        raise PackageError("Invalid game version")
    if not _digest(manifest["source_sha256"]) or not _integer(manifest["source_size_bytes"], 1):
        raise PackageError("Invalid source size or SHA-256")
    modified = manifest["source_modified_at"]
    if not _timestamp(manifest["extracted_at"]) or (modified is not None and not _timestamp(modified)):
        raise PackageError("Invalid source or extraction timestamp")
    for key in _CONTEXT:
        value = manifest[key]
        if value is not None and not (_text(value) or _integer(value, 0)):
            raise PackageError(f"Invalid context field {key}")
    for key in _LIST_FIELDS:
        values = manifest[key]
        if not isinstance(values, list) or any(not _text(value) for value in values):
            raise PackageError(f"Invalid manifest list {key}")
        if len(set(values)) != len(values):
            raise PackageError(f"Duplicate entry in {key}")
    if set(manifest["available_fields"]) & set(manifest["unavailable_fields"]):
        raise PackageError("Contradictory field availability")
    if not _integer(manifest["record_count"], 1):
        raise PackageError("Invalid record count")
    artifacts = manifest["artifact_files"]
    if not isinstance(artifacts, list) or len(artifacts) != 1 or not isinstance(artifacts[0], dict):
        raise PackageError("Version 1 requires one domain artifact")
    artifact = artifacts[0]
    if artifact.keys() != {"name", "format", "format_version", "sha256", "size_bytes", "record_count"}:
        raise PackageError("Invalid artifact descriptor")
    if (artifact["name"] != _artifact_name(manifest["domain"]) or artifact["format"] != "jsonl"
            or type(artifact["format_version"]) is not int or artifact["format_version"] != 1):
        raise PackageError("Invalid artifact name or format")
    if not _digest(artifact["sha256"]) or not _integer(artifact["size_bytes"], 1):
        raise PackageError("Invalid artifact size or digest")
    if (not _integer(artifact["record_count"], 1)
            or artifact["record_count"] != manifest["record_count"]):
        raise PackageError("Manifest and artifact record counts differ")
    if manifest["package_id"] != _package_id(manifest):
        raise PackageError("Package identity does not match its manifest")
    return artifact


def _is_reparse_point(metadata: os.stat_result) -> bool:
    return bool(getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _regular_file(path: Path) -> None:
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or _is_reparse_point(metadata):
        raise PackageError(f"{path.name} must be a regular file")


def _read_limited(path: Path, limit: int) -> bytes:
    _regular_file(path)
    with path.open("rb") as file:
        return file.read(limit + 1)


def _read_artifact(path: Path, artifact: dict) -> list[Record]:
    _regular_file(path)
    digest = hashlib.sha256()
    size = 0
    records = []
    with path.open("rb") as file:
        while line := file.readline(MAX_RECORD_BYTES + 1):
            size += len(line)
            if size > min(artifact["size_bytes"], MAX_ARTIFACT_BYTES):
                raise PackageError("Artifact exceeds its declared size or package limit")
            if len(records) == artifact["record_count"]:
                raise PackageError("Artifact record count differs from manifest")
            digest.update(line)
            records.append(_parse_object(line, "JSONL record", MAX_RECORD_BYTES))
    if size != artifact["size_bytes"] or digest.hexdigest() != artifact["sha256"]:
        raise PackageError("Artifact size or SHA-256 differs from manifest")
    if len(records) != artifact["record_count"]:
        raise PackageError("Artifact record count differs from manifest")
    return records


def _verify(directory: Path, expected_marker: bool, check_records: RecordValidator | None) -> ValidatedPackage:
    metadata = directory.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or _is_reparse_point(metadata):
        raise PackageError("Expected a package directory")
    encoded = _read_limited(directory / "manifest.json", MAX_MANIFEST_BYTES)
    manifest = _parse_object(encoded, "manifest", MAX_MANIFEST_BYTES)
    artifact = _validate_manifest(manifest)
    expected_files = {"manifest.json", artifact["name"]}
    if expected_marker:
        expected_files.add("READY")
        marker = (hashlib.sha256(encoded).hexdigest() + "\n").encode("ascii")
        if directory.name != manifest["package_id"] or _read_limited(directory / "READY", len(marker)) != marker:
            raise PackageError("Package directory or READY does not match the manifest")
    if {path.name for path in directory.iterdir()} != expected_files:
        raise PackageError("Package contains unexpected or missing files")
    records = _read_artifact(directory / artifact["name"], artifact)
    if check_records is not None:
        check_records(manifest, records)
    return ValidatedPackage(manifest, records)


def verify_package(directory: Path, *, check_records: RecordValidator | None = None) -> ValidatedPackage:
    """Verify a published directory. Supply the domain validator to verify semantics."""
    try:
        return _verify(directory, True, check_records)
    except FileNotFoundError as exc:
        raise PackageError("Incomplete package") from exc


def _write_file(path: Path, data: bytes) -> None:
    with path.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def _write_artifact(path: Path, records: Iterable[Record]) -> dict:
    digest = hashlib.sha256()
    count = size = 0
    with path.open("xb") as file:
        for record in records:
            if not isinstance(record, dict):
                raise PackageError("Each record must be a JSON object")
            line = _json_bytes(record)
            size += len(line)
            if len(line) > MAX_RECORD_BYTES or size > MAX_ARTIFACT_BYTES:
                raise PackageError("Artifact or record exceeds package limits")
            file.write(line)
            digest.update(line)
            count += 1
        file.flush()
        os.fsync(file.fileno())
    return {"name": path.name, "format": "jsonl", "format_version": 1, "sha256": digest.hexdigest(),
            "size_bytes": size, "record_count": count}


def publish_package(root: Path, metadata: dict, records: Iterable[Record],
                    *, check_records: RecordValidator) -> Path:
    """Validate outside ready/, then publish the complete directory in one rename."""
    name = _artifact_name(metadata.get("domain"))
    root.mkdir(parents=True, exist_ok=True)
    ready = root / "ready"
    ready.mkdir(exist_ok=True)
    ready_stat = ready.lstat()
    if not stat.S_ISDIR(ready_stat.st_mode) or _is_reparse_point(ready_stat):
        raise PackageError("ready must be a local directory inside the output root")
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=root) as staging:
        directory = Path(staging) / "package"
        directory.mkdir()
        artifact = _write_artifact(directory / name, records)
        manifest = {**metadata, "package_version": PACKAGE_VERSION, "package_schema_version": PACKAGE_SCHEMA_VERSION,
                    "status": "complete", "record_count": artifact["record_count"], "artifact_files": [artifact]}
        manifest["package_id"] = _package_id(manifest)
        encoded = _json_bytes(manifest)
        _write_file(directory / "manifest.json", encoded)
        _verify(directory, False, check_records)
        _write_file(directory / "READY", (hashlib.sha256(encoded).hexdigest() + "\n").encode("ascii"))
        target = ready / manifest["package_id"]
        if not os.path.lexists(target):
            try:
                directory.rename(target)
                return target
            except OSError:
                if not os.path.lexists(target):
                    raise
        # An identical completed attempt is reusable. Preserve any divergent output.
        existing = verify_package(target, check_records=check_records)
        if existing.manifest != manifest:
            raise PackageError("Existing package conflicts with the attempted publication")
        return target
