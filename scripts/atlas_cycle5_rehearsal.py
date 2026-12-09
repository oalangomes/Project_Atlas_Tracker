"""Exercise the read-generation coordinator on private copies of native packages."""
from __future__ import annotations

import argparse
import cProfile
from contextlib import closing
import json
import os
from pathlib import Path
import pstats
import shutil
import sqlite3
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.paths import write_snapshot_root
from atlas.player_dynamics import PlayerDynamicsService
from atlas.settings import SettingsService
from atlas.watcher import HotFolderWatcher
from scripts.atlas_cycle5_publication import Publication, SourceChanged
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_state_flows import run_trial
from scripts.storage_player_state_incremental import Projection
from scripts.storage_player_states_prototype import READ_CUT, _schema


def rewrite_plain(path, live):
    """A control uses the same affected suffix, with direct observation rows."""
    with closing(sqlite3.connect(path)) as target, closing(sqlite3.connect(live.as_uri() + "?mode=ro", uri=True)) as source:
        if not target.execute("SELECT 1 FROM sqlite_schema WHERE name='cuts'").fetchone():
            _schema(target, False, False)
            target.execute("PRAGMA journal_mode=WAL")
        source.execute("BEGIN")
        scope = source.execute("SELECT id,career_id,import_sequence FROM snapshots ORDER BY career_id,import_sequence,id").fetchall()
        old = target.execute("SELECT snapshot_id,career_id,sequence FROM cuts ORDER BY career_id,sequence,snapshot_id").fetchall()
        prefix = next((i for i, (a, b) in enumerate(zip(old, scope)) if a != b), min(len(old), len(scope)))
        start = time.perf_counter()
        target.execute("BEGIN IMMEDIATE")
        with target:
            for cut, *_ in old[prefix:]:
                target.execute("DELETE FROM player_states WHERE snapshot_id=?", (cut,))
                target.execute("DELETE FROM cuts WHERE snapshot_id=?", (cut,))
            for cut, career, seq in scope[prefix:]:
                cursor = target.executemany("INSERT INTO player_states VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                            source.execute(READ_CUT, (cut,)))
                target.execute("INSERT INTO cuts VALUES(?,?,?,?)", (cut, career, seq, cursor.rowcount))
        transaction_s = time.perf_counter() - start
        wal = Path(f"{path}-wal").stat().st_size
        target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for cut, *_ in scope:
            assert source.execute(READ_CUT, (cut,)).fetchall() == target.execute(READ_CUT, (cut,)).fetchall()
        return {"transaction_s": transaction_s, "wal_bytes": wal, "rebuilt_cuts": len(scope) - prefix}


def run(lab, packages, *, resume=False):
    if not resume:
        lab.mkdir(exist_ok=False)
    os.environ.update(LOCALAPPDATA=str(lab / "local"), USERPROFILE=str(lab / "user"))
    export = write_snapshot_root(lab / "snapshots")
    publication = Publication(lab)
    db = publication.database
    watcher = HotFolderWatcher(SnapshotImporter(db, SnapshotValidator(SnapshotContract(CONTRACT))))
    # Native archive import uses no live save. All moves are inside the lab.
    watcher.save_possession.root = None
    report = json.loads((lab / "evidence.json").read_text(encoding="utf-8")) if resume else {}

    def save(name, value):
        report[name] = value
        (lab / "evidence.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(name, flush=True)

    def scan(package):
        shutil.copytree(package, export / "ready" / package.name)
        with patch.object(watcher.save_possession, "scan_once", return_value=[]):
            result, = watcher.scan_once(read_save=False)
        assert result.status == "imported", result
        return result.database_snapshot_id

    if resume:
        selected = report["authorized_generation"]["snapshot"]
    else:
        selected = prepare(lab, packages, publication, scan, save)
    with db.connect() as conn:
        players = [row[0] for row in conn.execute("""SELECT ea_player_id FROM player_states p JOIN snapshots s
            ON p.snapshot_id=s.id AND p.team_ea_id=s.managed_team_ea_id
            WHERE snapshot_id=? ORDER BY p.overall DESC,ea_player_id LIMIT 2""", (selected,))]
    assert len(players) == 2
    def verify_readers(candidate):
        for label, reader in (("A", db), ("hybrid", candidate)):
            save(label, run_trial(reader, selected, *players, 2, 120, set(), stored_profile=True, competitions=True))
        routes = report["A"]["routes"]
        assert routes.keys() == report["hybrid"]["routes"].keys()
        parity = {name: trial.get("sha256") is not None and trial["sha256"] == report["hybrid"]["routes"][name].get("sha256")
                  for name, trial in routes.items()}
        save("parity", parity)
        return parity

    hybrid = publication.publish(verify_readers=verify_readers)
    save("published", publication.record)
    # The request obtains a single Database object before dispatch. Old readers
    # can finish on the sealed files even after the writer switches admission to A.
    pinned = publication.reader()
    assert pinned is hybrid
    fourth = scan(packages[3])
    assert publication.reader() is db and publication.record["state"] == "reverted"
    publication.rollback()
    with pinned.connect() as old, db.connect() as current:
        assert old.execute("SELECT 1 FROM snapshots WHERE id=?", (fourth,)).fetchone() is None
        assert current.execute("SELECT 1 FROM snapshots WHERE id=?", (fourth,)).fetchone() is not None
        assert current.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert current.execute("PRAGMA foreign_key_check").fetchone() is None
    save("rollback_after_write", {"retained_new_snapshot": fourth, "prior_reader_stable": True, "journal": publication.record})


def prepare(lab, packages, publication, scan, save):
    db = publication.database
    scan(packages[0])
    selected = scan(packages[1])
    plain = lab / "history-a.sqlite3"
    projections = {key: Projection(lab / f"history-{key}.sqlite3", identity_batches=key == "X") for key in "BX"}
    rewrite_plain(plain, db.path)
    for projection in projections.values():
        projection.apply(db.path)

    def change_origin(state):
        if state == "preparing_source":
            assert publication.reader() is db
        if state == "migrating":
            scan(packages[2])

    try:
        publication.publish(checkpoint=change_origin)
    except SourceChanged:
        assert publication.reader() is db
        save("historical_import_during_migration", publication.record)
    else:
        raise AssertionError("Publication ignored a concurrent import")

    history = {"A": rewrite_plain(plain, db.path)}
    for key, projection in projections.items():
        profiler = cProfile.Profile()
        history[key] = profiler.runcall(projection.apply, db.path, hold_reader=True)
        history[key]["verified_rows"] = projection.verify(db.path)
        with (lab / f"history-{key}.txt").open("w", encoding="utf-8") as stream:
            pstats.Stats(profiler, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(65)
    save("out_of_order", history)

    dynamics = PlayerDynamicsService(db)
    dynamics.world.settings = SettingsService(db)
    start = time.perf_counter()
    dynamics.ensure_snapshot(selected)
    save("authorized_generation", {"snapshot": selected, "seconds": time.perf_counter() - start})
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="Resume validation after authorized generation")
    parser.add_argument("packages", type=Path, nargs=4)
    args = parser.parse_args()
    run(args.lab.resolve(), [path.resolve(strict=True) for path in args.packages], resume=args.resume)
