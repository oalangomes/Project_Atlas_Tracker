"""Create and reopen an offline checkpoint of admitted H and its save evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from atlas.fc26_save_package import read_save_package
from atlas.fc26_save_writer import read_save_writer
from atlas.ingestion_journal import digest_journal, read_journal, write_journal
from atlas.save_cohort_import import RECEIPTS
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority


_MANIFEST = "save-checkpoint.json"
_REVISION = 1
_DIGEST = re.compile(r"[0-9a-f]{64}")


def _files(root):
    def walk_error(error):
        raise error

    files = {}
    for directory, children, names in os.walk(root, onerror=walk_error, followlinks=False):
        parent = Path(directory)
        for name in children + names:
            path = parent / name
            if path.is_symlink() or path.resolve(strict=True) != path:
                raise ValueError(f"Checkpoint path redirects: {path}")
        for name in names:
            path = parent / name
            if not path.is_file():
                raise ValueError(f"Invalid checkpoint entry: {path}")
            with path.open("rb") as stream:
                files[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def _summary(authority, *, validate):
    db = authority.database()
    if db.generation.format != "H":
        raise ValueError("Checkpoint requires a Storage V2 H generation.")
    base = authority.directory / "save-ingestion"
    journal = base / "journal"
    spool = base / "packages"
    if not journal.is_dir() or not spool.is_dir():
        raise ValueError("Checkpoint requires the save journal and package spool.")
    with db.connect() as conn:
        if read_save_writer(conn) != "package":
            raise ValueError("Checkpoint requires the admitted H package writer.")
        if validate:
            if [tuple(row) for row in conn.execute("PRAGMA quick_check")] != [("ok",)]:
                raise ValueError("Checkpoint failed quick_check.")
            if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("Checkpoint has foreign key violations.")
        cuts = {str(row[0]): list(row[1:]) for row in conn.execute(
            """SELECT s.career_id,s.id,s.import_sequence,s.content_hash FROM snapshots s
               WHERE s.id=(SELECT id FROM snapshots WHERE career_id=s.career_id
                           ORDER BY import_sequence DESC,id DESC LIMIT 1) ORDER BY s.career_id""",
        )}
        witnesses = {row[0]: json.loads(row[1]) for row in conn.execute(f"SELECT * FROM {RECEIPTS}")}
    if validate:
        _validate_journal(journal, spool, witnesses)
    return {"workspace": authority.workspace_id(), "epoch": db.generation.epoch,
            "generation": db.path.relative_to(authority.directory).as_posix(),
            "careerCuts": cuts, "witnessCount": len(witnesses)}


def _validate_journal(journal, spool, witnesses):
    for file in journal.glob("*.receipt.json"):
        import_id = file.name.removesuffix(".receipt.json")
        if import_id not in witnesses or witnesses[import_id] != read_journal(file):
            raise ValueError(f"Receipt does not match its SQL witness: {file.name}")
    for file in journal.glob("*.intent.json"):
        intent = read_journal(file)
        import_id = file.name.removesuffix(".intent.json")
        if digest_journal(intent) != import_id:
            raise ValueError(f"Invalid intent identity: {file.name}")
        witness = witnesses.get(import_id)
        if witness is not None and witness["scope"] != intent:
            raise ValueError(f"Intent does not match its SQL witness: {file.name}")
    for file in journal.glob("scan-*.json"):
        plan = read_journal(file)
        for identity in plan["package_ids"]:
            if not _DIGEST.fullmatch(identity):
                raise ValueError(f"Invalid package reference: {file.name}")
            read_save_package(spool / "ready" / identity)


def verify_save_checkpoint(source: Path) -> dict:
    root = source.resolve(strict=True)
    manifest = read_journal(root / _MANIFEST)
    if not manifest or manifest.get("version") != _REVISION or not isinstance(manifest.get("files"), dict):
        raise ValueError("Missing or unsupported save checkpoint manifest.")
    files = _files(root)
    files.pop(_MANIFEST)
    if files != manifest["files"]:
        raise ValueError("Checkpoint files do not match their SHA-256 inventory.")
    if _summary(Authority(root), validate=True) != manifest["boundary"]:
        raise ValueError("Checkpoint authority or cut differs from the recorded boundary.")
    return manifest


def capture_save_checkpoint(source: Path, destination: Path) -> dict:
    authority = Authority(source)
    db = authority.database()
    target = destination.resolve()
    if target.exists() or target.is_relative_to(authority.directory):
        raise ValueError("Use an absent checkpoint path outside the authority directory.")
    with TemporaryDirectory(prefix=".atlas-save-checkpoint-", dir=target.parent) as temporary:
        stage = Path(temporary).resolve() / "checkpoint"
        stage.mkdir()
        with db.write_guard():
            boundary = _summary(authority, validate=False)
            generation = stage / boundary["generation"]
            generation.parent.mkdir(parents=True, exist_ok=True)
            copy_database(db.path, generation)
            copy_database(authority.registry, stage / authority.registry.name)
            _files(authority.directory / "save-ingestion")
            shutil.copytree(authority.directory / "save-ingestion", stage / "save-ingestion")
        # The archive is self-contained and can be inspected without WAL sidecars.
        for path in (generation, stage / authority.registry.name):
            _journal_mode(path, "DELETE")
        manifest = {"version": _REVISION, "boundary": boundary, "files": _files(stage)}
        write_journal(stage / _MANIFEST, manifest)
        verify_save_checkpoint(stage)
        if target.exists():
            raise FileExistsError(target)
        stage.rename(target)
    return manifest


def _journal_mode(path, mode):
    with closing(sqlite3.connect(path)) as conn:
        result = conn.execute(f"PRAGMA journal_mode={mode}").fetchone()[0]
        if result.casefold() != mode.casefold():
            raise ValueError(f"Could not set {path.name} journal mode to {mode}.")


def restore_save_checkpoint(source: Path, destination: Path) -> dict:
    root = source.resolve(strict=True)
    target = destination.resolve()
    if target.exists() or target.is_relative_to(root):
        raise ValueError("Use an absent restore path outside the checkpoint.")
    manifest = verify_save_checkpoint(root)
    with TemporaryDirectory(prefix=".atlas-save-restore-", dir=target.parent) as temporary:
        stage = Path(temporary).resolve() / "restored"
        shutil.copytree(root, stage)
        verify_save_checkpoint(stage)
        authority = Authority(stage)
        for path in (authority.current().path, authority.registry):
            _journal_mode(path, "WAL")
        if target.exists():
            raise FileExistsError(target)
        stage.rename(target)
    return manifest



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture", help="Capture a stopped runtime into a new directory")
    capture.add_argument("authority", type=Path)
    capture.add_argument("destination", type=Path)
    verify = commands.add_parser("verify", help="Verify an untouched checkpoint or a disposable copy")
    verify.add_argument("checkpoint", type=Path)
    restore = commands.add_parser("restore", help="Restore to a new isolated authority directory")
    restore.add_argument("checkpoint", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        result = capture_save_checkpoint(args.authority, args.destination)
    elif args.command == "restore":
        result = restore_save_checkpoint(args.checkpoint, args.destination)
    else:
        result = verify_save_checkpoint(args.checkpoint)
    print(json.dumps(result["boundary"], ensure_ascii=True, sort_keys=True))


if __name__ == "__main__":
    main()
