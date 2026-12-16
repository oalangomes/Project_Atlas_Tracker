"""Run native packages through an isolated Atlas producer and incremental B projection."""
from __future__ import annotations

import argparse
from contextlib import closing
from itertools import zip_longest
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from atlas.career_reset import CareerResetService
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from scripts.storage_player_state_flows import transfers
from scripts.storage_player_state_ingestion import record_import
from scripts.storage_player_states_prototype import (
    READ_CUT, RecentVersions, _peak_rss_bytes, _schema, _sizes, _source_cut, append_identity_batches,
    append_observations, state_hash,
)


class Projection:
    def __init__(self, path, *, identity_batches=False):
        self.path = path
        self.identity_batches = identity_batches
        self.scope, self.identities, self.recent = None, {}, RecentVersions()
        if not path.exists():
            with closing(sqlite3.connect(path)) as target:
                _schema(target, True, False)
                target.execute("ALTER TABLE cuts ADD COLUMN source_hash TEXT NOT NULL")
                target.execute("PRAGMA journal_mode=WAL")
                if identity_batches:
                    with target:
                        target.execute("INSERT INTO experiment VALUES ('projection','identity-batches')")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as target:
            batched = target.execute("SELECT value FROM experiment WHERE key='projection'").fetchone()
            if batched != (("identity-batches",) if identity_batches else None):
                raise ValueError("Projection lookup mode differs from the existing file")

    def apply(self, source_path, *, hold_reader=False, fail_after=None, fingerprint_of=state_hash):
        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source, \
             closing(sqlite3.connect(self.path)) as target, \
             closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as reader:
            source.execute("BEGIN")
            scope = source.execute("""SELECT id,career_id,import_sequence,content_hash FROM snapshots
                                      ORDER BY career_id,import_sequence,id""").fetchall()
            target.execute("PRAGMA foreign_keys=ON")
            target.execute("PRAGMA synchronous=FULL")
            start, cpu, io = time.perf_counter(), time.process_time(), transfers()
            target.execute("BEGIN IMMEDIATE")
            acquired = time.perf_counter()
            old = target.execute("""SELECT snapshot_id,career_id,sequence,source_hash FROM cuts
                                    ORDER BY career_id,sequence,snapshot_id""").fetchall()
            prefix = 0
            for left, right in zip(old, scope):
                if left != right:
                    break
                prefix += 1
            if hold_reader:
                reader.execute("BEGIN")
                assert reader.execute("SELECT count(*) FROM cuts").fetchone()[0] == len(old)
            recanonicalized = prefix < len(old)
            if self.scope == old and not recanonicalized and fail_after is None:
                identities, recent = self.identities, self.recent
            else:
                identities, recent = {}, RecentVersions()
                for snapshot, career, *_ in scope[:prefix]:
                    for _ in _source_cut(source, snapshot, career, identities, True):
                        pass
            self.scope = None  # An interrupted append must not reuse uncommitted versions.
            written, rows_by_cut = 0, []
            size_before = self.path.stat().st_size
            with target:
                for snapshot, *_ in old[prefix:]:
                    target.execute("DELETE FROM observations WHERE snapshot_id=?", (snapshot,))
                    target.execute("DELETE FROM cuts WHERE snapshot_id=?", (snapshot,))
                for snapshot, career, sequence, sha in scope[prefix:]:
                    target.execute("INSERT INTO cuts VALUES(?,?,?,0,?)", (snapshot, career, sequence, sha))
                    probes = dict(hashes=0, versionLookups=0, newVersions=0, unchanged=0)
                    rows = _source_cut(source, snapshot, career, identities, True)
                    if self.identity_batches:
                        count = append_identity_batches(target, rows, snapshot, career, recent, probes,
                                                        fail_after=fail_after)
                    else:
                        count = append_observations(target, rows, snapshot, career, recent, fingerprint_of, probes,
                                                    fail_after=fail_after)
                    target.execute("UPDATE cuts SET complete_rows=? WHERE snapshot_id=?", (count, snapshot))
                    rows_by_cut.append(dict(snapshot=snapshot, rows=count, **probes))
                    written += count
                if hold_reader:
                    assert reader.execute("SELECT count(*) FROM cuts").fetchone()[0] == len(old)
            committed = time.perf_counter()
            if hold_reader:
                assert reader.execute("SELECT count(*) FROM cuts").fetchone()[0] == len(old)
                reader.commit()
                assert reader.execute("SELECT count(*) FROM cuts").fetchone()[0] == len(scope)
            wal = _sizes(target, self.path)["wal"]
            checkpoint = target.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            io_end = transfers()
            self.scope, self.identities, self.recent = scope, identities, recent
            return {"scope": scope, "rows_written": written, "cuts_written": rows_by_cut,
                    "recanonicalized": recanonicalized, "old_suffix": len(old) - prefix, "reader_held": hold_reader,
                    "writer_lock_s": acquired - start, "transaction_s": committed - acquired, "wal_bytes": wal,
                    "checkpoint": checkpoint, "growth_bytes": self.path.stat().st_size - size_before,
                    "wall_s": time.perf_counter() - start, "cpu_s": time.process_time() - cpu,
                    "peak_rss_bytes": _peak_rss_bytes(), "io_bytes": [b - a for a, b in zip(io, io_end)] if io and io_end else None}

    def verify(self, source_path):
        rows = 0
        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as source, \
             closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as target:
            source.execute("BEGIN")
            target.execute("BEGIN")
            assert target.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert target.execute("PRAGMA foreign_key_check").fetchone() is None
            originals = source.execute("SELECT id,career_id,import_sequence,content_hash FROM snapshots ORDER BY id").fetchall()
            cuts = target.execute("SELECT snapshot_id,career_id,sequence,source_hash FROM cuts ORDER BY snapshot_id").fetchall()
            assert cuts == originals
            identities = {}
            for snapshot, career, *_ in sorted(cuts, key=lambda cut: (cut[1], cut[2], cut[0])):
                expected = _source_cut(source, snapshot, career, identities, True)
                rebuilt = target.execute(READ_CUT, (snapshot,))
                observed_identities = target.execute(
                    "SELECT incarnation FROM observations WHERE snapshot_id=? ORDER BY ea_player_id", (snapshot,))
                for left, right, incarnation in zip_longest(expected, rebuilt, observed_identities):
                    assert left is not None and (right, incarnation[0] if incarnation else None) == left
                    rows += 1
        return rows


def run(lab, packages, output):
    os.environ["USERPROFILE"], os.environ["LOCALAPPDATA"] = str(lab / "profile"), str(lab / "local")
    database = Database(lab / "intake.sqlite3")
    validator = SnapshotValidator(SnapshotContract(ROOT / "schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json"))
    importer = SnapshotImporter(database, validator)
    projection = Projection(lab / "players.sqlite3")
    report = {"steps": []}

    def save(name, details):
        report["steps"].append({"step": name, **details})
        output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    for position, package in enumerate(packages):
        imported = record_import(importer, package)
        assert imported["status"] == "imported"
        if position == 2:
            try:
                projection.apply(database.path, fail_after=1)
            except RuntimeError as exc:
                assert str(exc) == "Injected interruption inside a cut."
            else:
                raise AssertionError("Expected injected interruption")
            with closing(sqlite3.connect(projection.path)) as check:
                assert check.execute("SELECT count(*) FROM cuts").fetchone() == (position,)
            projection = Projection(projection.path)
            save("interruption_rolled_back", {"published_cuts": position})
        projected = projection.apply(database.path, hold_reader=position > 0)
        save("native_import", {"import": imported, "projection": projected})
    duplicate = record_import(importer, packages[0])
    assert duplicate["status"] == "duplicate"
    assert projection.apply(database.path)["rows_written"] == 0
    save("duplicate", {"native": duplicate})
    with database.connect() as conn:
        seasons = [tuple(row) for row in conn.execute(
            "SELECT career_id,season_index,count(*) FROM snapshots GROUP BY 1,2 ORDER BY 1,2")]
        assert len(seasons) >= 2
        latest, previous = conn.execute("SELECT id,career_id FROM snapshots ORDER BY import_sequence DESC LIMIT 2").fetchall()
    save("validated", {"rows": projection.verify(database.path), "real_seasons": seasons})
    reset = CareerResetService(database).reset_to_snapshot(previous["career_id"], previous["id"])
    assert reset["removedSnapshots"] == 1 and reset["rawFilesMoved"] == reset["rawFilesDeleted"] == 0
    save("native_reset", {"projection": projection.apply(database.path), "rows": projection.verify(database.path)})
    reimported = record_import(importer, packages[-1])
    assert reimported["status"] == "imported" and reimported["snapshot_id"] != ""
    save("native_retry", {"import": reimported, "projection": projection.apply(database.path),
                          "rows": projection.verify(database.path)})
    with database.connect() as conn:
        assert conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", type=Path, help="Native folders, including an older cut after newer ones")
    parser.add_argument("--lab", type=Path, required=True, help="New dedicated directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.lab.mkdir(exist_ok=False)
    run(args.lab.resolve(), [path.resolve(strict=True) for path in args.packages], args.output)
