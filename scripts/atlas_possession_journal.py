"""Backup and restore the possession diary against its disposable SQLite generation."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from scripts.atlas_possession_lab import (
    _digest, _encode, _lab_database, _load_anchor, _write_journal, _writer_owner,
)


_MAX_BYTES = 16 * 1024 * 1024
_ENTRY = re.compile(r"([0-9a-f]{64})\.(intent|receipt)\.json\Z")


def _read_document(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular journal file")
    with path.open("rb") as file:
        encoded = file.read(_MAX_BYTES + 1)
    if len(encoded) > _MAX_BYTES:
        raise ValueError("Journal file exceeds the rehearsal size limit")
    try:
        content = json.loads(encoded.decode("utf-8"))
        if isinstance(content, dict) and _encode(content) == encoded:
            return content
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError("Invalid journal JSON") from exc
    raise ValueError("Journal file is not a canonical JSON object")


def _scope(db, workspace_id: str, conn) -> dict:
    return {"workspace_id": workspace_id, "epoch": db.generation.epoch,
            "representation": db.generation.format, "writer": _writer_owner(conn)}


def _entry_payload(entries: dict, conn, scope: dict) -> dict:
    """Validate pairs and snapshot their current anchor effects under admission."""
    intents = {}
    receipts = {}
    for filename, document in entries.items():
        match = _ENTRY.fullmatch(filename)
        if match is None or not isinstance(document, dict):
            raise ValueError("Invalid journal entry name or document")
        identity, kind = match.groups()
        entry_scope = document.get("scope")
        if (not isinstance(entry_scope, dict) or _digest(entry_scope) != identity
                or any(entry_scope.get(key) != scope[key] for key in ("workspace_id", "epoch", "representation"))
                or entry_scope.get("domain") != "possession"):
            raise ValueError("Journal entry scope does not match this lab")
        (intents if kind == "intent" else receipts)[identity] = document
    if receipts.keys() - intents.keys():
        raise ValueError("A receipt is missing its intent")

    effects = {}
    for identity, intent in intents.items():
        selected = intent.get("selected")
        anchor = selected.get("anchor") if isinstance(selected, dict) else None
        if (intent.get("status") != "planned" or not isinstance(anchor, dict)
                or type(anchor.get("fixture_id")) is not int or anchor["fixture_id"] <= 0):
            raise ValueError("Invalid possession intent")
        fixture = anchor["fixture_id"]
        effect = _load_anchor(conn, fixture)
        receipt = receipts.get(identity)
        if receipt is not None:
            if (receipt.get("scope") != intent["scope"] or receipt.get("plan") != intent
                    or receipt.get("status") not in ("inserted", "verified_existing_effect") or effect != anchor):
                raise ValueError("Receipt does not match its intent and current anchor")
        effects[str(fixture)] = effect
    return effects


def backup_possession_journal(root: Path, workspace_id: str, *, epoch: int) -> Path:
    """Seal the diary and its current canonical anchor projection under the writer slot."""
    db, journal = _lab_database(root, workspace_id, epoch)
    backups = root / "journal-backups"
    with db.write_guard(), db.connect() as conn:
        scope = _scope(db, workspace_id, conn)
        entries = {path.name: _read_document(path) for path in sorted(journal.iterdir())}
        effects = _entry_payload(entries, conn, scope)
        sealed = {
            "format_version": 1, "scope": scope, "entries": entries, "effects": effects,
            "entry_sha256": {name: _digest(document) for name, document in entries.items()},
            "backed_up_at": datetime.now(timezone.utc).isoformat(),
        }
        identity = _digest(sealed)
        bundle = {**sealed, "backup_id": identity}
        if len(_encode(bundle)) > _MAX_BYTES:
            raise ValueError("Journal backup exceeds the rehearsal size limit")
        backups.mkdir(exist_ok=True)
        if backups.resolve(strict=True) != backups or not backups.is_dir():
            raise ValueError("Unexpected journal backup directory")
        target = backups / f"{identity}.json"
        _write_journal(target, bundle)
        return target


def _validate_backup(archive: Path, conn, scope: dict) -> dict:
    bundle = _read_document(archive)
    identity = bundle.pop("backup_id", None)
    if identity != _digest(bundle):
        raise ValueError("Journal backup SHA-256 differs")
    if (bundle.keys() != {"format_version", "scope", "entries", "effects", "entry_sha256", "backed_up_at"}
            or type(bundle["format_version"]) is not int or bundle["format_version"] != 1
            or bundle["scope"] != scope or not isinstance(bundle["entries"], dict)):
        raise ValueError("Journal backup format or scope differs")
    entries = bundle["entries"]
    if {name: _digest(document) for name, document in entries.items()} != bundle["entry_sha256"]:
        raise ValueError("Journal entry SHA-256 differs")
    if _entry_payload(entries, conn, scope) != bundle["effects"]:
        raise ValueError("Journal backup and current SQLite effects differ")
    return entries


def restore_possession_journal(root: Path, workspace_id: str, *, epoch: int, archive: Path) -> int:
    """Publish a complete verified diary into an absent journal directory."""
    db, journal = _lab_database(root, workspace_id, epoch, allow_missing_journal=True)
    with db.write_guard(), db.connect() as conn:
        if os.path.lexists(journal):
            raise ValueError("A live diary already exists; restoration cannot overwrite it")
        entries = _validate_backup(archive, conn, _scope(db, workspace_id, conn))
        with TemporaryDirectory(prefix=".journal-restore-", dir=root) as staging:
            candidate = Path(staging) / "journal"
            candidate.mkdir()
            for name, document in entries.items():
                _write_journal(candidate / name, document)
            candidate.rename(journal)
            if os.name != "nt":
                descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
        return len(entries)
