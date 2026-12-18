"""Provision H workspaces and convert an archived native profile once."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from itertools import chain
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from atlas.ingestion_journal import read_journal, write_journal
from atlas.instance_lock import SingleInstanceLock
from atlas.paths import app_data_dir
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority


_H_DIRECTORY = "storage-v2"
_H_DATABASE = "atlas_storage_v2.sqlite3"
_NATIVE_DATABASE = "atlas_tracker.sqlite3"


def _bound_h(directory: Path, workspace: str) -> Authority:
    authority = Authority(directory)
    generation = authority.current()
    if (authority.directory != directory or authority.workspace_id() != workspace
            or generation.format != "H" or generation.path != directory / _H_DATABASE):
        raise ValueError("The prepared H directory does not match this workspace.")
    return authority


def _verify_h(authority):
    with authority.database().connect() as conn:
        if [tuple(row) for row in conn.execute("PRAGMA quick_check")] != [("ok",)]:
            raise ValueError("The candidate H failed quick_check.")
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("The candidate H has foreign key violations.")
        return [tuple(row) for row in conn.execute(
            "SELECT id,career_id,import_sequence,content_hash FROM snapshots ORDER BY id")]


def _copy_h_workspace(authority: Authority, target: Path):
    db = authority.database()
    if db.generation.format != "H":
        raise ValueError("The branch source must be an admitted H generation.")
    target.parent.mkdir()
    with db.write_guard():
        base = authority.directory / "save-ingestion"
        if base.exists() or base.is_symlink():
            for path in chain((base,), base.rglob("*")):
                if path.is_symlink() or path.resolve(strict=True) != path:
                    raise ValueError("Save ingestion files cannot redirect outside the authority.")
            for state in (base / "journal").glob("scan-*.json"):
                if read_journal(state)["status"] == "pending":
                    raise ValueError("Wait for the pending save selection before branching the workspace.")
            shutil.copytree(base, target.parent / base.name)
        copy_database(db.path, target)


def publish_workspace_h(profile: Path, workspace: str, *, source: Path | None = None,
                        source_authority: Authority | None = None, validate=None) -> Authority:
    """Publish a fresh, converted, or explicitly branched H workspace."""
    if source is not None and source_authority is not None:
        raise ValueError("Choose a native conversion or an H branch, not both.")
    profile = profile.resolve(strict=True)
    current = Authority.for_workspace(profile, workspace)
    if current is not None:
        if current.current().format != "H":
            raise ValueError("An existing Layout A authority must be migrated by its admitted writer.")
        return current

    target = profile / _H_DIRECTORY
    if source is None and (profile / _NATIVE_DATABASE).exists():
        raise ValueError("A native Atlas database already exists in this workspace.")
    if target.exists() or target.is_symlink():
        authority = _bound_h(target, workspace)
        cuts = _verify_h(authority)
        if validate:
            validate(cuts)
    else:
        with TemporaryDirectory(prefix=".atlas-h-setup-", dir=profile) as directory:
            staging = Path(directory).resolve() / _H_DIRECTORY
            candidate = staging / _H_DATABASE
            if source_authority is None:
                install_database(candidate, source=source)
            else:
                _copy_h_workspace(source_authority, candidate)
            prepared = Authority(staging)
            prepared.initialize(candidate, workspace_id=workspace, representation="H")
            cuts = _verify_h(prepared)
            if validate:
                validate(cuts)
            if target.exists() or target.is_symlink():
                raise FileExistsError(target)
            staging.rename(target)
        authority = _bound_h(target, workspace)

    write_journal(profile / "storage-authority.json", {"workspaceId": workspace, "directory": str(target)})
    return authority


def _profile(app_root: Path, workspace: str, *, archived_only: bool) -> Path:
    document = read_journal(app_root / "workspaces.json")
    if not isinstance(document, dict):
        raise ValueError("The Atlas workspace registry is absent or invalid.")
    if archived_only and document.get("activeWorkspaceId") == workspace:
        raise ValueError("Conversion requires an archived workspace outside the active career.")
    record = next((item for item in document["workspaces"] if item["id"] == workspace), None)
    if record is None:
        raise ValueError("Workspace not found in the Atlas installation.")
    if archived_only and not record.get("archived"):
        raise ValueError("Conversion requires an archived workspace.")
    profile = app_root / record["dataDir"]
    resolved = profile.resolve(strict=True)
    if resolved != profile or not resolved.is_relative_to(app_root):
        raise ValueError("The archived profile may not redirect outside the installation.")
    return resolved


def _native_state(source: Path):
    # A retired SQLite file can still have a WAL. Refuse a live or redirected source.
    for name in ("-wal", "-journal"):
        sidecar = source.with_name(source.name + name)
        if sidecar.is_symlink() or (sidecar.is_file() and sidecar.stat().st_size):
            raise ValueError("The archive needs a closed, checkpointed native database.")
    meta = source.stat()
    if source.resolve(strict=True) != source or meta.st_nlink != 1:
        raise ValueError("The native archive must be a distinct local file.")
    uri = source.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        if conn.execute("SELECT 1 FROM sqlite_schema WHERE name='hybrid_writes'").fetchone():
            raise ValueError("The source is already H.")
        cuts = conn.execute("SELECT id,career_id,import_sequence,content_hash FROM snapshots ORDER BY id").fetchall()
        careers = conn.execute("SELECT count(*) FROM careers").fetchone()[0]
    return meta.st_size, meta.st_mtime_ns, cuts, careers


def migrate_archived_workspace(app_root: Path, workspace: str):
    """Convert one archive without selecting it or touching another generation."""
    return _migrate_workspace(app_root, workspace, archived_only=True)


def _migrate_workspace(app_root: Path, workspace: str, *, archived_only: bool):
    app_root = app_root.resolve(strict=True)
    profile = _profile(app_root, workspace, archived_only=archived_only)
    existing = Authority.for_workspace(profile, workspace)
    if existing is not None and existing.current().format == "H":
        cuts = _verify_h(existing)
        return {"workspace": workspace, "format": "H", "epoch": existing.current().epoch,
                "snapshots": len(cuts), "path": str(existing.current().path), "converted": False}
    if existing is not None:
        raise ValueError("Migrate the existing A authority with the Storage V2 publication tools.")
    source = profile / _NATIVE_DATABASE
    before = _native_state(source)

    def validate(cuts):
        if _profile(app_root, workspace, archived_only=archived_only) != profile or _native_state(source) != before:
            raise ValueError("The archived workspace or its source changed during conversion.")
        if cuts != before[2]:
            raise ValueError("The H checkpoint does not preserve the original snapshot identities.")

    authority = publish_workspace_h(profile, workspace, source=source, validate=validate)
    return {"workspace": workspace, "format": "H", "epoch": authority.current().epoch,
            "careers": before[3], "snapshots": len(before[2]), "path": str(authority.current().path),
            "converted": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--offline", action="store_true", help="Allow migrating a selected workspace while Atlas is stopped")
    args = parser.parse_args()
    if args.offline:
        with SingleInstanceLock():
            result = _migrate_workspace(app_data_dir(), args.workspace, archived_only=False)
    else:
        result = migrate_archived_workspace(app_data_dir(), args.workspace)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
