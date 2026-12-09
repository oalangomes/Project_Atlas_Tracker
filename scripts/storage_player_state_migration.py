"""Stage and publish validated variant B sidecars for disposable readers."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import NamedTemporaryFile
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_recovery_rehearsal import digest
from scripts.storage_player_states_prototype import run, sample_signature


PROTOCOL = 1
VALIDATED = "published.json"


def atomic_json(path, value):
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
        scratch = Path(stream.name)
        stream.write(json.dumps(value, indent=2, sort_keys=True).encode())
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(scratch, path)
    if os.name != "nt":
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def identify(source):
    signature = sample_signature(source)
    checksum = digest(source)
    if sample_signature(source) != signature:
        raise ValueError("Source changed during fingerprinting")
    return {"path": str(source), "bytes": signature[0], "sha256": checksum}


def published_sidecar(directory, source):
    marker = directory / VALIDATED
    if not marker.is_file():
        return None
    publication = json.loads(marker.read_text(encoding="utf-8"))
    target = directory / "stage" / "players.sqlite3"
    if (publication.get("protocol") != PROTOCOL or publication.get("state") != "validated"
            or publication.get("source") != identify(source.resolve(strict=True))
            or publication.get("sidecar") != identify(target)):
        raise ValueError("Invalid publication or source changed")
    return target


def resume_stage(directory):
    if not directory.exists():
        return False
    file = directory / "players.sqlite3"
    if directory.is_symlink() or file.is_symlink():
        raise ValueError("Keep stage files inside the laboratory")
    if file.is_file():
        with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as conn:
            if (conn.execute("SELECT 1 FROM sqlite_schema WHERE name='experiment' AND type='table'").fetchone()
                    and conn.execute("SELECT 1 FROM experiment WHERE key='config'").fetchone()):
                return True
    # An interruption may occur before the initial checkpoint is committed.
    # Preserve the partial files for inspection and rebuild a fresh stage.
    directory.rename(directory.with_name(f"incomplete-{uuid4().hex}"))
    return False


def stage(source, directory, *, fail_at=None):
    source, directory = source.resolve(strict=True), directory.resolve()
    if directory in source.parents or directory == source:
        raise ValueError("Choose an independent laboratory directory")
    directory.mkdir(exist_ok=True)
    with closing(sqlite3.connect(directory / "migration-lock.sqlite3", timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        if existing := published_sidecar(directory, source):
            return existing
        identity = identify(source)
        plan = {"protocol": PROTOCOL, "source": identity, "variant": "B"}
        manifest = directory / "manifest.json"
        if manifest.exists():
            if json.loads(manifest.read_text(encoding="utf-8")) != plan:
                raise ValueError("Manifest or source changed")
        else:
            if (directory / "stage").exists():
                raise ValueError("Existing stage has no manifest")
            atomic_json(manifest, plan)
        if fail_at == "before":
            raise RuntimeError("Injected before staging")
        work = directory / "stage"
        report = run(source, work, "B", incremental=True, resume=resume_stage(work),
                     fail_after=1 if fail_at == "during" else None)
        if fail_at == "validation":
            raise RuntimeError("Injected before publication")
        if identify(source) != identity:
            raise ValueError("Source changed before publication")
        target = work / "players.sqlite3"
        atomic_json(directory / VALIDATED, {**plan, "state": "validated", "sidecar": identify(target),
                                          "verified_rows": report["rows"], "cuts": report["snapshots"]})
        if fail_at == "after":
            raise RuntimeError("Injected after publication")
        return target


def rollback(directory):
    directory = directory.resolve(strict=True)
    with closing(sqlite3.connect(directory / "migration-lock.sqlite3", timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        marker = directory / VALIDATED
        if marker.is_file():
            os.replace(marker, directory / "withdrawn.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--rollback", action="store_true")
    args = parser.parse_args()
    if args.rollback:
        rollback(args.directory)
    elif args.source:
        print(stage(args.source, args.directory))
    else:
        parser.error("--source is required when staging")
