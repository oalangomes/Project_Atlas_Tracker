"""Publish with real Atlas receipts, import the next native cut, and check the restart gate."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from atlas.db import Database
from atlas.importer import SnapshotImporter
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.player_dynamics import PlayerDynamicsService
from atlas.settings import SettingsService
from scripts.atlas_cycle6_hybrid import DirectPublication, HybridImporter
from scripts.atlas_cycle6_write import verify
from scripts.atlas_recovery_rehearsal import CONTRACT
from scripts.storage_player_state_flows import run_trial


def run(lab, source, package):
    lab.mkdir(parents=True, exist_ok=False)
    os.environ.update(LOCALAPPDATA=str(lab / "local"), USERPROFILE=str(lab / "user"))
    private = lab / package.name
    shutil.copytree(package, private)
    validator = SnapshotValidator(SnapshotContract(CONTRACT))
    pub = DirectPublication(lab)
    reference_path = lab / "reference.sqlite3"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as resolved:
        for path in (pub.database.path, reference_path):
            with closing(sqlite3.connect(path)) as target:
                resolved.backup(target)
    independent_a = Database(reference_path)
    report = {}

    def record(key, value):
        report[key] = value
        (lab / "publication-evidence.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(key, flush=True)

    hybrid = pub.publish()
    record("published", {"original_receipts": pub.record["receipt_outputs"],
                         "initial_static_rows_verified": verify(independent_a, hybrid)})
    generated_ids = []
    for label, importer in (("hybrid", HybridImporter(hybrid, validator)),
                            ("reference", SnapshotImporter(independent_a, validator))):
        with patch("atlas.importer.utc_now", return_value="2026-12-09T12:00:00Z"):
            result = importer.import_folder(private)
        assert result.status == "imported", result
        db = importer.database
        dynamics = PlayerDynamicsService(db)
        dynamics.world.settings = SettingsService(db)
        started = time.perf_counter()
        dynamics.ensure_snapshot(result.database_snapshot_id)
        elapsed = time.perf_counter() - started
        with db.connect() as conn:
            count = pub._verify_receipts(conn, dynamics.world.settings._read_global_payload(migrate=False))
            hashes = [tuple(row) for row in conn.execute(
                "SELECT snapshot_id,kind,model_version,receipt_sha256 FROM derived_generation_receipts ORDER BY 1,2")]
        record(label, {"new_cut": result.database_snapshot_id, "dynamic_generation_s": elapsed,
                       "verified_receipts": count, "generation_hashes": hashes})
        generated_ids.append(result.database_snapshot_id)
    assert generated_ids[0] == generated_ids[1]
    cut = generated_ids[0]
    assert report["hybrid"]["generation_hashes"] == report["reference"]["generation_hashes"]
    with hybrid.connect() as conn:
        players = [row[0] for row in conn.execute("""SELECT ea_player_id FROM player_states p JOIN snapshots s
            ON p.snapshot_id=s.id AND p.team_ea_id=s.managed_team_ea_id
            WHERE snapshot_id=? ORDER BY p.overall DESC,ea_player_id LIMIT 2""", (cut,))]
    reopened = DirectPublication(lab)
    try:
        reopened.rollback()
    except RuntimeError as exc:
        assert "reconciliation" in str(exc)
        record("rollback_refused", {"reason": str(exc), "static_rows_retained": verify(independent_a, reopened.reader())})
    else:
        raise AssertionError("Rollback accepted despite committed hybrid writes")
    trials = {name: run_trial(db, cut, *players, 2, 120, set(), stored_profile=True, competitions=True)
              for name, db in (("A", independent_a), ("H", reopened.reader()))}
    record("readers", trials)
    parity = {name: trial.get("sha256") is not None and trial["sha256"] == trials["H"]["routes"][name].get("sha256")
              for name, trial in trials["A"]["routes"].items()}
    record("parity", parity)
    assert parity and all(parity.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("lab", "source", "package"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    run(args.lab.resolve(), args.source.resolve(strict=True), args.package.resolve(strict=True))
