"""Run the Phase 2B possession proofs against disposable A and H copies."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from atlas.db import Database, StaleGeneration
from atlas.fc26_possession_extraction import extract_possession_package
from atlas.fc26_save_possession import SavePossessionImporter, snapshot_save_possession
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_possession_lab import apply_possession_packages, create_possession_lab
from tests import test_fc26_save_possession as saves
from tests import test_save_hub_capture as hub


WORKER = """
import json
import os
from pathlib import Path
import sys

from atlas.fc26_save_possession import SavePossessionImporter
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_possession_lab import apply_possession_packages

root, workspace, epoch, package, action = sys.argv[1:]
if action == "legacy":
    SavePossessionImporter(Authority(Path(root)).database(), Path(package)).scan_once()
else:
    def checkpoint(stage):
        if stage == action:
            os._exit(72)
    print(json.dumps(apply_possession_packages(Path(root), workspace, epoch=int(epoch), career_id=1,
                                               packages=[Path(package)], checkpoint=checkpoint)))
"""


def seed_fixture(database, mode="snapshot"):
    fixture = SimpleNamespace(db=database)
    if mode in ("hub", "pending"):
        with database.transaction() as conn:
            conn.execute('''INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)
                            VALUES(1,'c','fp','Career','','')''')
            conn.execute('''INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                            career_date,career_date_sort,managed_team_ea_id,exported_at_utc,import_sequence,
                            content_hash,import_status,source_path,imported_at)
                            VALUES(2,1,'s','1',1,'2026-03-16',20260316,1929,'',2,'h','imported','','')''')
            conn.execute("INSERT INTO fixtures(id,career_id,fixture_key,home_team_ea_id,away_team_ea_id) "
                         "VALUES(9,1,'fixture',1929,361)")
            conn.execute('''INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,
                            is_completed,managed_team_involved,raw_json)
                            VALUES(2,9,'fixture','2026-03-17',0,1,'{}')''')
        if mode == "hub":
            hub.SaveHubCaptureTests.confirm(fixture)
        return
    saves.SavePossessionTests.add_observation(fixture)
    if mode == "ambiguous":
        saves.SavePossessionTests.add_observation(fixture, career=2, snapshot=3, fixture=10)


class PossessionImportLabTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.sources = self.root / "saves"
        self.sources.mkdir()

    def package(self, name="CmMgrA", **options):
        save = self.sources / name
        save.write_bytes(saves.make_save(**options))
        os.utime(save, (1, 1))
        return extract_possession_package(save, self.root / "extractions")

    @contextmanager
    def lab(self, representation, mode="snapshot"):
        with create_possession_lab(representation, lambda db: seed_fixture(db, mode)) as lab:
            yield lab

    def command(self, lab, package, action):
        root, workspace, generation = lab
        return [sys.executable, "-B", "-c", WORKER, str(root), workspace, str(generation.epoch),
                str(package), action]

    def run_worker(self, lab, package, action):
        return subprocess.run(self.command(lab, package, action), capture_output=True, text=True, timeout=30)

    def apply(self, lab, *packages, career=1, epoch=None):
        root, workspace, generation = lab
        return apply_possession_packages(root, workspace, epoch=generation.epoch if epoch is None else epoch,
                                         career_id=career, packages=packages)

    def state(self, lab):
        database = Authority(lab[0]).database(lab[2])
        with database.connect() as conn:
            physical = [dict(row) for row in conn.execute("SELECT * FROM fc26_save_possession ORDER BY fixture_id")]
            snapshot = dict(conn.execute("SELECT * FROM snapshots WHERE id=2").fetchone())
            logical = snapshot_save_possession(conn, snapshot)
            counter = conn.execute("SELECT epoch FROM hybrid_writes").fetchone()[0] if lab[2].format == "H" else None
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        return physical, logical, counter

    def journal(self, lab, kind):
        return list((lab[0] / "journal").glob(f"*.{kind}.json"))

    def test_crash_after_commit_reopens_and_records_verified_effect_once_in_a_and_h(self):
        package = self.package()
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation) as lab:
                initial = self.state(lab)
                stopped = self.run_worker(lab, package, "after_commit")
                self.assertEqual(stopped.returncode, 72, stopped.stderr)
                intents = self.journal(lab, "intent")
                self.assertEqual(len(intents), 1)
                self.assertEqual(self.journal(lab, "receipt"), [])
                committed = self.state(lab)
                self.assertEqual(len(committed[0]), 1)
                if representation == "H":
                    self.assertEqual(committed[2], initial[2] + 1)
                restarted = self.run_worker(lab, package, "recover")
                self.assertEqual(restarted.returncode, 0, restarted.stderr)
                receipt = json.loads(restarted.stdout)
                self.assertEqual(receipt["status"], "verified_existing_effect")
                self.assertEqual(receipt["reason"], "intent_recovered")
                self.assertEqual(receipt["plan"], json.loads(intents[0].read_bytes()))
                self.assertEqual(len(self.journal(lab, "receipt")), 1)
                self.assertEqual(self.apply(lab, package), receipt)
                self.assertEqual(self.state(lab), committed)

    def test_crash_before_commit_rolls_back_then_retry_inserts_in_a_and_h(self):
        package = self.package()
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation) as lab:
                initial = self.state(lab)
                stopped = self.run_worker(lab, package, "before_commit")
                self.assertEqual(stopped.returncode, 72, stopped.stderr)
                self.assertEqual(self.state(lab), initial)
                self.assertEqual(len(self.journal(lab, "intent")), 1)
                self.assertEqual(self.journal(lab, "receipt"), [])
                recovered = self.run_worker(lab, package, "recover")
                self.assertEqual(recovered.returncode, 0, recovered.stderr)
                self.assertEqual(json.loads(recovered.stdout)["status"], "inserted")
                self.assertEqual(len(self.state(lab)[0]), 1)

    def test_legacy_is_refused_and_concurrent_package_writers_commit_once(self):
        first = self.package()
        second = self.package()
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation) as lab:
                initial = self.state(lab)
                legacy = self.run_worker(lab, self.sources, "legacy")
                self.assertNotEqual(legacy.returncode, 0)
                self.assertIn("atlas_possession_lab_writer", legacy.stderr)
                self.assertEqual(self.state(lab), initial)
                processes = [subprocess.Popen(self.command(lab, package, "recover"),
                                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                             for package in (first, second)]
                try:
                    receipts = []
                    for process in processes:
                        stdout, stderr = process.communicate(timeout=30)
                        self.assertEqual(process.returncode, 0, stderr)
                        receipts.append(json.loads(stdout))
                finally:
                    for process in processes:
                        if process.poll() is None:
                            process.kill()
                            process.communicate()
                self.assertCountEqual([receipt["status"] for receipt in receipts],
                                      ["inserted", "verified_existing_effect"])
                physical, _, counter = self.state(lab)
                self.assertEqual(len(physical), 1)
                if representation == "H":
                    self.assertEqual(counter, initial[2] + 1)
                self.assertEqual(len(self.journal(lab, "receipt")), 2)
                # A stock connection cannot update or delete an anchor either.
                database = Authority(lab[0]).database(lab[2])
                for sql in ("UPDATE fc26_save_possession SET home_pct=50,away_pct=50",
                            "DELETE FROM fc26_save_possession"):
                    with self.assertRaisesRegex(sqlite3.OperationalError, "atlas_possession_lab_writer"):
                        with database.transaction() as conn:
                            conn.execute(sql)

    def test_link_and_conflict_parity_with_legacy_controls(self):
        package = self.package()
        disagree = self.package("CmMgrB", home_pct=60)
        score = self.package("CmMgrWrong", score=2)
        for mode, packages, status in (
            ("snapshot", [package], "inserted"),
            ("hub", [package], "inserted"),
            ("snapshot", [package, disagree], "conflict"),
            ("snapshot", [score], "pending"),
            ("snapshot", [score, package], "inserted"),
            ("pending", [package], "pending"),
            ("ambiguous", [package], "pending"),
        ):
            with self.subTest(mode=mode, packages=len(packages), status=status):
                legacy_saves = Path(self.enterContext(TemporaryDirectory()))
                for entry in packages:
                    manifest = json.loads((entry / "manifest.json").read_bytes())
                    name = manifest["source_file_name"]
                    copy = legacy_saves / name
                    copy.write_bytes((self.sources / name).read_bytes())
                    os.utime(copy, (1, 1))
                control = Database(legacy_saves / "control.sqlite3")
                seed_fixture(control, mode)
                SavePossessionImporter(control, legacy_saves).scan_once()
                with control.connect() as conn:
                    expected = [dict(row) for row in conn.execute("SELECT * FROM fc26_save_possession")]
                results = []
                for representation in ("A", "H"):
                    with self.lab(representation, mode) as lab:
                        result = self.apply(lab, *reversed(packages))
                        self.assertEqual(result["status"], status)
                        if status == "inserted":
                            self.assertEqual(result["plan"]["selected"]["proof_source"],
                                             "hub_matchstats" if mode == "hub" else "snapshot")
                        physical, logical, _ = self.state(lab)
                        self.assertEqual(physical, expected)
                        results.append((physical, logical))
                self.assertEqual(*results)

    def test_existing_conflict_preserves_anchor_and_late_proof_allows_retry(self):
        package = self.package()
        disagree = self.package("CmMgrB", home_pct=60)
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation, "pending") as lab:
                self.assertEqual(self.apply(lab, package)["status"], "pending")
                self.assertEqual(self.journal(lab, "intent"), [])
                hub.SaveHubCaptureTests.confirm(SimpleNamespace(db=Authority(lab[0]).database()))
                self.assertEqual(self.apply(lab, package)["status"], "inserted")
                committed = self.state(lab)
                result = self.apply(lab, disagree)
                self.assertEqual((result["status"], result["reason"]), ("conflict", "existing_anchor_differs"))
                self.assertEqual(self.state(lab), committed)

    def test_same_values_choose_legacy_order_and_preserve_existing_matching_anchor(self):
        first = self.package()
        second = self.package("CmMgrB", home_through=33)
        hashes = []
        for path in (first, second):
            row = json.loads((path / "possession.jsonl").read_text(encoding="utf-8").splitlines()[0])
            hashes.append(row["source_locator"]["block_sha256"])
        self.assertNotEqual(*hashes)
        control = Database(self.root / "control.sqlite3")
        seed_fixture(control)
        self.assertEqual(SavePossessionImporter(control, self.sources).scan_once(), 1)
        with control.connect() as conn:
            legacy_hash = conn.execute("SELECT mxif_sha256 FROM fc26_save_possession").fetchone()[0]
        self.assertEqual(legacy_hash, min(hashes))
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation) as lab:
                receipt = self.apply(lab, second, first)
                self.assertEqual(receipt["plan"]["selected"]["anchor"]["mxif_sha256"], legacy_hash)
            with self.subTest(representation=representation, anchored=True), self.lab(representation) as lab:
                max_hash = (first, second)[hashes.index(max(hashes))]
                self.assertEqual(self.apply(lab, max_hash)["status"], "inserted")
                before = self.state(lab)
                recovered = self.apply(lab, second, first)
                self.assertEqual(recovered["status"], "verified_existing_effect")
                self.assertEqual(recovered["plan"]["selected"]["anchor"]["mxif_sha256"], max(hashes))
                self.assertEqual(self.state(lab), before)

    def test_lab_without_anchor_gate_fails_closed(self):
        package = self.package()
        with self.lab("A") as lab:
            with Authority(lab[0]).database().transaction() as conn:
                conn.execute("DROP TRIGGER lab_possession_insert")
            with self.assertRaisesRegex(ValueError, "writer gates"):
                self.apply(lab, package)
            self.assertEqual(self.state(lab)[0], [])
            self.assertEqual(self.journal(lab, "intent"), [])

    def test_changed_proof_prevents_recovery_and_scope_is_checked(self):
        package = self.package()
        for representation in ("A", "H"):
            with self.subTest(representation=representation), self.lab(representation) as lab:
                with self.assertRaises(StaleGeneration):
                    self.apply(lab, package, epoch=lab[2].epoch + 1)
                self.assertEqual(self.apply(lab, package, career=2)["status"], "rejected")
                self.assertEqual(self.journal(lab, "intent"), [])
                stopped = self.run_worker(lab, package, "after_commit")
                self.assertEqual(stopped.returncode, 72, stopped.stderr)
                before = self.state(lab)[0]
                # The added appearance is within the save slots, so the link remains eligible.
                with Authority(lab[0]).database().transaction() as conn:
                    conn.execute('''INSERT INTO player_match_performances
                                    (snapshot_id,artificial_key,fixture_key,join_status,player_ea_id,minutes_played,raw_json)
                                    VALUES(2,'1016','fixture','joined_by_date',1016,45,'{}')''')
                rejected = self.apply(lab, package)
                self.assertEqual((rejected["status"], rejected["reason"]), ("conflict", "intent_proof_changed"))
                self.assertEqual(self.state(lab)[0], before)
                self.assertEqual(self.journal(lab, "receipt"), [])

    def test_binding_redirect_is_rejected_before_authority_opens(self):
        package = self.package()
        with self.lab("A") as lab:
            root, workspace, _ = lab
            (root / "storage-authority.json").write_text(
                json.dumps({"directory": str(self.root), "workspaceId": workspace}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "binding to this possession lab"):
                self.apply(lab, package)
            self.assertEqual(self.state(lab)[0], [])

    def test_non_lab_database_is_rejected_before_opening_sqlite(self):
        package = self.package()
        database = self.root / "outside.sqlite3"
        database.write_bytes(b"outside")
        with self.assertRaisesRegex(ValueError, "private temporary"):
            apply_possession_packages(self.root, "outside", epoch=1, career_id=1, packages=[package])
        self.assertEqual(database.read_bytes(), b"outside")
