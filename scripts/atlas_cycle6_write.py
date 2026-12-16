"""Measure complete native imports into independent A and directly written hybrid databases."""
import argparse
from contextlib import closing, contextmanager
from itertools import zip_longest
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_states_prototype import READ_CUT, _source_cut


def verify(plain, hybrid):
    with plain.connect() as a, hybrid.connect() as b:
        scope = "SELECT id,career_id,season_index,import_sequence,content_hash FROM snapshots ORDER BY career_id,import_sequence"
        cuts = [tuple(row) for row in a.execute(scope)]
        assert cuts == [tuple(row) for row in b.execute(scope)]
        assert b.execute("SELECT count(*) FROM main.player_states").fetchone()[0] == 0
        assert b.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert b.execute("PRAGMA foreign_key_check").fetchone() is None
        identities, verified = {}, 0
        for cut, career, _, sequence, _ in cuts:
            expected = _source_cut(a, cut, career, identities, True)
            rebuilt = b.execute(READ_CUT, (cut,))
            observed = b.execute("SELECT incarnation FROM observations WHERE snapshot_id=? ORDER BY ea_player_id", (cut,))
            for original, row, identity in zip_longest(expected, rebuilt, observed):
                assert row is not None and identity is not None and original == (tuple(row), identity[0])
                verified += 1
            assert b.execute("SELECT sequence FROM cuts WHERE snapshot_id=?", (cut,)).fetchone()[0] == sequence
        return verified


def run(lab, packages, rounds):
    lab.mkdir(parents=True, exist_ok=False)
    os.environ.update(LOCALAPPDATA=str(lab / "local"), USERPROFILE=str(lab / "user"))
    validator = SnapshotValidator(SnapshotContract(CONTRACT))
    report = {"packages": [], "rounds": []}
    paths = []
    for source in packages:
        private = lab / "packages" / source.name
        shutil.copytree(source, private)
        item = validator.validate(private)
        paths.append(private)
        report["packages"].append({"id": item.snapshot_id, "hash": item.content_hash, "ordering": item.manifest["ordering"]})

    for trial in range(rounds):
        plain = Database(lab / f"A-{trial}.sqlite3")
        hybrid = install_database(lab / f"H-{trial}.sqlite3")
        importers = {"A": SnapshotImporter(plain, validator), "H": HybridImporter(hybrid, validator)}
        observed = {"trial": trial, "steps": []}
        for index, path in enumerate(paths):
            step = {}
            for label in ("AH" if (index + trial) % 2 == 0 else "HA"):
                importer = importers[label]
                db = importer.database
                transaction, static = [], []
                original_transaction, original_static = db.transaction, importer._persist_player_states

                @contextmanager
                def timed_transaction():
                    start = time.perf_counter()
                    with original_transaction() as conn:
                        yield conn
                    transaction.append(time.perf_counter() - start)

                def timed_static(*args):
                    started = time.perf_counter()
                    original_static(*args)
                    static.append(time.perf_counter() - started)

                with closing(db.connect()) as conn:
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    start = time.perf_counter()
                    with patch.object(db, "transaction", timed_transaction), patch.object(importer, "_persist_player_states", timed_static):
                        result = importer.import_folder(path)
                    elapsed = time.perf_counter() - start
                    assert result.status == "imported", result
                    wal = Path(str(db.path) + "-wal").stat().st_size
                step[label] = {"snapshot": result.database_snapshot_id, "wall_s": elapsed,
                               "transaction_s": transaction[0], "static_s": static[0], "wal_bytes": wal}
                if label == "H":
                    step[label]["dedup"] = importer.last_write
            observed["steps"].append(step)
            print("round", trial, "cut", index, round(step["A"]["wall_s"], 3), round(step["H"]["wall_s"], 3), flush=True)
        observed["verified_static_observations"] = verify(plain, hybrid)
        report["rounds"].append(observed)
        (lab / "write.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["median"] = []
    for index in range(len(paths)):
        metrics = {}
        for label in ("A", "H"):
            metrics[label] = {key: statistics.median(trial["steps"][index][label][key] for trial in report["rounds"])
                              for key in ("wall_s", "transaction_s", "static_s", "wal_bytes")}
        metrics["ratio"] = {key: metrics["H"][key] / metrics["A"][key] for key in metrics["H"]}
        report["median"].append(metrics)
    (lab / "write.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("packages", type=Path, nargs="+")
    args = parser.parse_args()
    run(args.lab.resolve(), [path.resolve(strict=True) for path in args.packages], args.rounds)
