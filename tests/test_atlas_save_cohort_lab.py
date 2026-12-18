"""Exercise unified save ingestion on disposable H."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from threading import Event, Thread
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

from atlas.extraction_package import PackageError, publish_package, verify_package
from atlas.fc26_save_cohort_reader import FC26SaveCohortReader
from atlas.fc26_save_extraction import extract_save_package, read_save_package
from atlas.fc26_save_reconciliation import persist_linked_save_observations
from atlas.fc26_save_transfer_fees import _negotiations, read_save_transfer_negotiations
from atlas.save_cohort_import import commit_cohort
from atlas.watcher import HotFolderWatcher
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_possession_lab import _write_journal
from scripts.atlas_save_checkpoint import capture_save_checkpoint, restore_save_checkpoint, verify_save_checkpoint
from scripts.atlas_save_cohort_lab import (
    PREFIX, _RESOURCES, _cut, _owner, apply_save_cohort, create_save_cohort_lab,
    initialize_save_cohort_lab, admit_save_cohort_writer,
)
from tests.test_atlas_possession_lab import seed_fixture
from tests.test_fc26_save_possession import make_participation_block, make_save
from tests.test_fc26_save_transfer_fees import negotiation
from tests import test_save_hub_capture as hub_proof


_CHILD = """
import json, os, sys
from pathlib import Path
from scripts.atlas_save_cohort_lab import apply_save_cohort
root, workspace, epoch, package, cut, fault = sys.argv[1:]
def checkpoint(point):
    if point == fault:
        os._exit(72)
apply_save_cohort(Path(root), workspace, epoch=int(epoch), career_id=1,
                  cut=json.loads(cut), packages=[Path(package)], checkpoint=checkpoint)
"""


def database(lab):
    return Authority(lab[0]).database(lab[2])


def resources(lab):
    with database(lab).connect() as conn:
        return {table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]
                for table in _RESOURCES}


def seed_market_movement(db):
    seed_fixture(db)
    importer = HybridImporter(db, None)
    with db.transaction() as conn:
        conn.execute("""INSERT INTO snapshots
            (id,career_id,external_snapshot_id,schema_version,season_index,career_date,career_date_sort,
             managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
            VALUES(1,1,'market-orig','1',1,'2026-03-10',20260310,1929,'',1,'market-orig','imported','','')""")
        conn.execute("INSERT INTO entities VALUES(1,1,'player','1000',1,2)")
        for snapshot, team in ((1, 555), (2, 1929)):
            row = (snapshot, 1, 1000, "Player", team, None, None, None, None, None,
                   None, None, None, None, "{}")
            importer._persist_player_states(conn, 1, snapshot, [row])

class SaveCohortLabTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / "CmMgrCohort"
        self.data = (make_save() + make_participation_block(36) + b"mcos\0CM_News_Result\0momp"
                     + b"\x04\0\0\0mfrt" + negotiation((1000, 555, 1929), 75) + b"\x04\0\0\0mcct")
        self.path.write_bytes(self.data)
        os.utime(self.path, (1, 1))
        self.package = extract_save_package(self.path, self.root / "packages", compare_passing=True)

    def lab(self):
        lab = self.enterContext(create_save_cohort_lab(seed_fixture))
        with database(lab).connect() as conn:
            cut = _cut(conn, 1)
        return lab, cut

    def admit(self, lab, **kwargs):
        admit_save_cohort_writer(lab[0], lab[1], epoch=lab[2].epoch, **kwargs)

    def apply(self, lab, cut, packages=None):
        return apply_save_cohort(lab[0], lab[1], epoch=lab[2].epoch, career_id=1, cut=cut,
                                 packages=packages or (self.package,))

    def test_reads_and_validates_domains_without_opening_sqlite(self):
        package, match, mtime, flags = read_save_package(self.package)
        self.assertEqual((mtime, flags), (10**9, (True, False)))
        self.assertEqual(package.manifest["source_sha256"], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(set(package.manifest["available_fields"]),
                         {"match", "team_passing", "player_passing", "comparison", "participation", "career_feed", "negotiation"})
        source = read_save_transfer_negotiations(self.data)
        key = (1000, 555, 1929)
        self.assertEqual(match.transfer_negotiations.for_key(key), _negotiations(source.block, key))
        code = """
import sys
from pathlib import Path
sys.modules['sqlite3'] = None
from atlas.fc26_save_extraction import extract_save_package
extract_save_package(Path(sys.argv[1]), Path(sys.argv[2]), compare_passing=True)
"""
        subprocess.run([sys.executable, "-B", "-c", code, str(self.path), str(self.root / "without-storage")],
                       check=True, timeout=30)

    def test_gate_preserves_existing_anchor_and_idempotent_receipt(self):
        lab, cut = self.lab()
        _, match, _, _ = read_save_package(self.package)
        db = database(lab)
        with db.transaction() as conn:
            conn.execute("INSERT INTO fc26_save_possession VALUES(9,2,?,46,54)", (match.mxif_sha256,))
        before = resources(lab)["fc26_save_possession"]
        self.admit(lab)
        self.admit(lab)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "belongs to the package importer"):
            with db.transaction() as conn:
                conn.execute("UPDATE fc26_save_possession SET home_pct=50")
        receipt = self.apply(lab, cut)
        self.assertEqual(receipt["changed_fixtures"], [9])
        self.assertEqual(self.apply(lab, cut), receipt)
        self.assertEqual(resources(lab)["fc26_save_possession"], before)

    def test_process_recovery_before_transaction_through_receipt(self):
        for point in ("before_transaction", "before_commit", "after_commit", "after_receipt"):
            with self.subTest(point=point):
                lab, cut = self.lab()
                self.admit(lab)
                result = subprocess.run(
                    [sys.executable, "-B", "-c", _CHILD, str(lab[0]), lab[1], str(lab[2].epoch),
                     str(self.package), json.dumps(cut), point], capture_output=True, timeout=30,
                )
                self.assertEqual(result.returncode, 72, result.stderr.decode())
                initial = resources(lab)["fc26_save_possession"]
                self.assertEqual(len(initial), int(point.startswith("after_")))
                receipt = self.apply(lab, cut)
                self.assertEqual(receipt["changed_fixtures"], [9])
                self.assertEqual(len(resources(lab)["fc26_save_possession"]), 1)
                self.assertEqual(self.apply(lab, cut), receipt)
                self.assertEqual(len(list((lab[0] / "journal").glob("*.receipt.json"))), 1)

    def test_admission_rollback_hash_and_conflict(self):
        lab, cut = self.lab()

        def fail(_):
            raise RuntimeError("injected admission interruption")

        with self.assertRaisesRegex(RuntimeError, "injected"):
            self.admit(lab, checkpoint=fail)
        with self.assertRaisesRegex(ValueError, "not admitted"):
            self.apply(lab, cut)
        self.admit(lab)
        conflict_source = self.root / "CmMgrDisagreement"
        conflict_source.write_bytes(make_save(home_pct=51))
        os.utime(conflict_source, (1, 1))
        conflict = extract_save_package(conflict_source, self.root / "packages", compare_passing=True)
        self.assertEqual(self.apply(lab, cut, [self.package, conflict])["changed_fixtures"], [])
        self.assertEqual(resources(lab)["fc26_save_possession"], [])
        artifact = self.package / "fc26_match_cohort.jsonl"
        with artifact.open("ab") as handle:
            handle.write(b"\n")
        with self.assertRaises(PackageError):
            self.apply(lab, cut)



    def test_admission_waits_for_an_active_storage_writer(self):
        started = Event()
        lab, cut = self.lab()

        def admit():
            started.set()
            self.admit(lab)

        with ThreadPoolExecutor(max_workers=1) as executor:
            with database(lab).write_guard():
                future = executor.submit(admit)
                self.assertTrue(started.wait(10))
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.25)
                with database(lab).connect() as conn:
                    self.assertEqual(_owner(conn), "unadmitted")
            future.result(timeout=10)
        receipt = self.apply(lab, cut)
        self.assertEqual(receipt["changed_fixtures"], [9])

    def test_synthetic_adapter_uses_common_envelope_and_admission(self):
        # Synthetic identities are explicitly mapped onto this seeded fixture.
        # The stand-in has no passing, participation, feed, tactics or market feed.
        fc26, _, _, _ = read_save_package(self.package)
        metadata = {key: fc26.manifest[key] for key in (
            "source_size_bytes", "source_file_name", "source_modified_at", "extracted_at",
            "workspace_id", "career_id", "epoch_id", "snapshot_id", "cut", "revision",
        )}
        metadata.update(domain="fixture_share", record_schema_version=1, extraction_id="synthetic-1",
                        game="synthetic_football", game_version="test", adapter_id="conformance",
                        adapter_version="1", producer_version="synthetic-v1", source_type="fixture",
                        available_fields=["share"], unavailable_fields=["passes"], warnings=[],
                        source_sha256=hashlib.sha256(b"synthetic football fixture").hexdigest())

        def contract(manifest, records):
            if ((manifest["game"], manifest["adapter_id"], manifest["adapter_version"],
                 manifest["domain"], manifest["record_schema_version"]) !=
                    ("synthetic_football", "conformance", "1", "fixture_share", 1)
                    or manifest["unavailable_fields"] != ["passes"]
                    or records != [{"original_id": "test/fixture", "share": [46, 54], "unit": "percent"}]):
                raise PackageError("Unsupported synthetic observation")

        synthetic = publish_package(self.root / "synthetic", metadata,
                                    [{"original_id": "test/fixture", "share": [46, 54], "unit": "percent"}],
                                    check_records=contract)

        lab, cut = self.lab()
        self.admit(lab)
        with self.assertRaises(PackageError):
            self.apply(lab, cut, [synthetic])
        registered = {("synthetic_football", "conformance", 1): contract}
        package = verify_package(synthetic, check_records=registered[("synthetic_football", "conformance", 1)])
        manifest = package.manifest

        def reconcile(conn):
            fixture = conn.execute("SELECT id FROM fixtures WHERE career_id=1 AND fixture_key='fixture'").fetchone()
            observation, = package.records
            self.assertEqual(observation["original_id"], "test/fixture")
            conn.execute("""CREATE TABLE synthetic_share(
                fixture_id INTEGER PRIMARY KEY REFERENCES fixtures(id), home_pct INTEGER, away_pct INTEGER,
                game TEXT, origin TEXT
            )""")
            conn.execute("INSERT INTO synthetic_share VALUES (?, ?, ?, ?, ?)",
                         (fixture[0], *observation["share"], manifest["game"], manifest["source_sha256"]))
            return {"changed_fixtures": [fixture[0]], "decisions": {manifest["package_id"]: {
                "source_sha256": manifest["source_sha256"], "producer_version": manifest["producer_version"],
                "game": manifest["game"], "unavailable_fields": manifest["unavailable_fields"],
            }}}

        receipt = commit_cohort(
            database(lab), lab[0] / "journal", workspace=lab[1], epoch=lab[2].epoch, career_id=1,
            cut=cut, package_ids=[manifest["package_id"]], read_owner=_owner, apply_changes=reconcile,
        )
        self.assertEqual(receipt["changed_fixtures"], [9])
        decision, = receipt["decisions"].values()
        self.assertEqual(decision["source_sha256"], metadata["source_sha256"])
        self.assertEqual(decision["producer_version"], "synthetic-v1")
        self.assertEqual(decision["game"], "synthetic_football")
        self.assertEqual(decision["unavailable_fields"], ["passes"])
        with database(lab).connect() as conn:
            row = conn.execute("SELECT * FROM synthetic_share").fetchone()
            self.assertEqual(tuple(row), (9, 46, 54, "synthetic_football", metadata["source_sha256"]))
        self.assertEqual(resources(lab)["fc26_save_possession"], [])


    def test_market_materializes_verified_fee_for_synthetic_h_movement(self):
        lab = self.enterContext(create_save_cohort_lab(seed_market_movement))
        with database(lab).connect() as conn:
            cut = _cut(conn, 1)
        self.admit(lab)
        self.assertEqual(self.apply(lab, cut)["changed_fixtures"], [9])
        actual, = resources(lab)["transfer_market_events"]
        self.assertEqual(json.loads(actual[-3])["fee"], 75)
        self.assertEqual(json.loads(actual[-3])["transfer_snapshot_id"], 2)

    def test_restores_h_checkpoint_and_journal_at_commit_boundaries(self):
        for stage in ("before_commit", "after_commit", "after_receipt"):
            with self.subTest(stage=stage):
                lab, cut = self.lab()
                self.admit(lab)

                def stop(point):
                    if point == stage:
                        raise RuntimeError("stop at checkpoint")

                with self.assertRaisesRegex(RuntimeError, "stop at checkpoint"):
                    apply_save_cohort(lab[0], lab[1], epoch=lab[2].epoch, career_id=1, cut=cut,
                                      packages=[self.package], checkpoint=stop)
                restored = Path(self.enterContext(tempfile.TemporaryDirectory(prefix=PREFIX))).resolve()
                with database(lab).write_guard():
                    copy_database(lab[2].path, restored / "generation-h.sqlite3")
                    shutil.copytree(lab[0] / "journal", restored / "journal")
                authority = Authority(restored)
                generation = authority.initialize(restored / "generation-h.sqlite3",
                                                  workspace_id=lab[1], representation="H")
                _write_journal(restored / "storage-authority.json",
                               {"directory": str(restored), "workspaceId": lab[1]})
                duplicate = (restored, lab[1], generation)
                self.assertEqual(resources(duplicate), resources(lab))
                receipt = self.apply(duplicate, cut)
                self.assertEqual(receipt["changed_fixtures"], [9])
                self.assertEqual(len(resources(duplicate)["fc26_save_possession"]), 1)
                self.assertEqual(self.apply(duplicate, cut), receipt)
                with database(duplicate).connect() as conn:
                    self.assertEqual([tuple(row) for row in conn.execute("PRAGMA quick_check")], [("ok",)])
                    self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])


    def cohort_reader(self, lab, checkpoint=lambda _: None):
        return FC26SaveCohortReader(
            database(lab), self.root, self.root / "watcher-spool", lab[0] / "journal",
            workspace=lab[1], career_id=1, read_owner=_owner, checkpoint=checkpoint,
        )

    def test_watcher_reuses_ready_package_when_hub_proves_fixture_at_same_cut(self):
        lab = self.enterContext(create_save_cohort_lab(lambda db: seed_fixture(db, "pending")))
        self.admit(lab)
        reader = self.cohort_reader(lab)
        watcher = HotFolderWatcher(SimpleNamespace(database=database(lab)), save_reader=reader)
        with patch("atlas.watcher.read_snapshot_root", return_value=None):
            watcher.scan_once()
            self.assertEqual(resources(lab)["fc26_save_possession"], [])
            hub_proof.SaveHubCaptureTests.confirm(SimpleNamespace(db=database(lab)))
            watcher.match_changed()
            watcher.scan_once()
        self.assertEqual(len(resources(lab)["fc26_save_possession"]), 1)
        self.assertEqual(len(list((reader.spool / "ready").iterdir())), 1)
        receipts = [json.loads(path.read_text()) for path in (lab[0] / "journal").glob("*.receipt.json")]
        self.assertEqual(len(receipts), 2)
        self.assertEqual(len({tuple(receipt["scope"]["cut"]) for receipt in receipts}), 1)
        self.assertEqual(len({receipt["scope"]["proof_revision"] for receipt in receipts}), 2)
        self.assertEqual(reader.scan_once(), 0)

    def test_reopens_post_admission_checkpoint_without_original_save(self):
        for boundary in ("before_transaction", "after_commit"):
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as inputs, \
                    tempfile.TemporaryDirectory(prefix=PREFIX) as destination:
                source = Path(inputs)
                save = source / self.path.name
                shutil.copy2(self.path, save)
                lab, _ = self.lab()
                self.admit(lab)
                db = database(lab)
                checkpoint_path = Path(destination).resolve() / "sealed"
                restored = checkpoint_path.with_name("restored")
                base = lab[0] / "save-ingestion"
                journal = base / "journal"
                journal.mkdir(parents=True)

                def stop(point):
                    if point == boundary:
                        raise RuntimeError("pause at coordinated checkpoint boundary")

                reader = FC26SaveCohortReader(
                    db, source, base / "packages", journal,
                    workspace=lab[1], career_id=1, read_owner=_owner, checkpoint=stop,
                )
                with self.assertRaisesRegex(RuntimeError, "coordinated checkpoint"):
                    reader.scan_once()
                self.assertTrue(reader.has_pending_selection())
                before = resources(lab)
                self.assertEqual(len(before["fc26_save_possession"]), int(boundary == "after_commit"))
                manifest = capture_save_checkpoint(lab[0], checkpoint_path)
                self.assertEqual(restore_save_checkpoint(checkpoint_path, restored), manifest)
                save.unlink()

                authority = Authority(restored)
                self.assertEqual(authority.current().epoch, lab[2].epoch)
                self.assertEqual(authority.workspace_id(), lab[1])
                reopened = authority.database()
                with reopened.connect() as conn:
                    self.assertEqual(_owner(conn), "package")
                self.assertEqual(resources((restored, lab[1], authority.current())), before)
                new_base = restored / base.name
                restarted = FC26SaveCohortReader(
                    reopened, source, new_base / "packages", new_base / "journal",
                    workspace=lab[1], career_id=1, read_owner=_owner,
                )
                watcher = HotFolderWatcher(SimpleNamespace(database=reopened), save_reader=restarted)
                with patch("atlas.watcher.read_snapshot_root", return_value=None):
                    watcher.scan_once(read_save=False, strict_save=True)
                self.assertFalse(restarted.has_pending_selection())
                self.assertEqual(restarted.scan_once(), 0)
                package, = (restarted.spool / "ready").iterdir()
                verified = verify_package(package)
                intent, = restarted.journal.glob("*.intent.json")
                receipt, = restarted.journal.glob("*.receipt.json")
                with reopened.connect() as conn:
                    witness, = conn.execute("SELECT receipt_json FROM lab_save_cohort_receipts").fetchone()
                    document = json.loads(receipt.read_text(encoding="utf-8"))
                    self.assertEqual(document, json.loads(witness))
                    self.assertEqual(document["scope"], json.loads(intent.read_text(encoding="utf-8")))
                    self.assertEqual(document["scope"]["package_ids"], [verified.manifest["package_id"]])
                    self.assertEqual(conn.execute("SELECT count(*) FROM fc26_save_possession").fetchone()[0], 1)
                    self.assertEqual([tuple(row) for row in conn.execute("PRAGMA quick_check")], [("ok",)])
                    self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                with self.assertRaisesRegex(sqlite3.IntegrityError, "belongs to the package importer"):
                    with reopened.transaction() as writer:
                        writer.execute("UPDATE fc26_save_possession SET home_pct=50")

                self.assertEqual(verify_save_checkpoint(checkpoint_path), manifest)
                tampered = restored.with_name("tampered")
                shutil.copytree(checkpoint_path, tampered)
                with next((tampered / "save-ingestion" / "journal").glob("*.intent.json")).open("ab") as stream:
                    stream.write(b" ")
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    verify_save_checkpoint(tampered)

    def test_fee_provenance_is_stable_for_corroborating_saves_with_same_mxif(self):
        alternate = self.root / "CmMgrCorroborates"
        alternate.write_bytes(self.data + b"\0")
        os.utime(alternate, (1, 1))
        package = extract_save_package(alternate, self.root / "packages", compare_passing=True)
        _, first, _, _ = read_save_package(self.package)
        _, second, _, _ = read_save_package(package)
        self.assertEqual(first.mxif_sha256, second.mxif_sha256)
        expected = min(first.transfer_negotiations.save_sha256, second.transfer_negotiations.save_sha256)
        for ordering in ((first, second), (second, first)):
            lab = self.enterContext(create_save_cohort_lab(seed_market_movement))
            with database(lab).transaction() as conn:
                persist_linked_save_observations(conn, {match: (9, 2) for match in ordering},
                                                 {match: 10**9 for match in ordering})
                facts, = conn.execute("SELECT facts_json FROM transfer_market_events").fetchone()
            self.assertEqual(json.loads(facts)["save_sha256"], expected)


    def test_failed_extraction_serialization_and_ready_never_publish_partial_cohort(self):
        from atlas import extraction_package

        cases = ("atlas.fc26_save_extraction.read_stable_save", "atlas.extraction_package._write_artifact")
        for operation in cases:
            with self.subTest(operation=operation), patch(operation, side_effect=OSError("injected fault")):
                output = self.root / ("fault-" + operation.rsplit(".", 1)[1])
                with self.assertRaises(OSError):
                    extract_save_package(self.path, output)
                self.assertEqual(list((output / "ready").glob("*")), [])

        output = self.root / "fault-ready"
        write_file = extraction_package._write_file

        def interrupt_ready(path, data):
            if path.name == "READY":
                raise OSError("before READY")
            write_file(path, data)

        with patch("atlas.extraction_package._write_file", side_effect=interrupt_ready):
            with self.assertRaisesRegex(OSError, "before READY"):
                extract_save_package(self.path, output)
        self.assertEqual(list((output / "ready").glob("*")), [])
        self.assertEqual(list(output.glob(".staging-*")), [])

    def test_package_binding_rejects_a_different_workspace(self):
        lab, cut = self.lab()
        other, _ = self.lab()
        self.admit(lab)
        with self.assertRaisesRegex(ValueError, "another storage workspace"):
            FC26SaveCohortReader(database(lab), self.root, self.root / "other-spool", lab[0] / "journal",
                                 workspace=other[1], career_id=1, read_owner=_owner)
        with self.assertRaisesRegex(ValueError, "another storage workspace"):
            commit_cohort(database(lab), lab[0] / "journal", workspace=other[1], epoch=lab[2].epoch,
                          career_id=1, cut=cut, package_ids=[self.package.name], read_owner=_owner,
                          apply_changes=lambda _: self.fail("Foreign workspace was admitted"))
        self.assertFalse(list((lab[0] / "journal").iterdir()))

    def test_runtime_requires_package_writer_admission(self):
        from run import build_cohort_save_reader

        lab, _ = self.lab()
        db = database(lab)
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}):
            with self.assertRaisesRegex(ValueError, "has not been admitted"):
                build_cohort_save_reader(db, 1, required=True)
            self.assertIsNone(build_cohort_save_reader(db))
            self.assertFalse((lab[0] / "save-ingestion").exists())
            self.admit(lab)
            with db.transaction() as conn:
                conn.execute("INSERT INTO careers(id,public_id,fingerprint_candidate,display_name,created_at,updated_at)"
                             " VALUES(2,'second','second','Second','','')")
                conn.execute("""INSERT INTO snapshots
                    (id,career_id,external_snapshot_id,schema_version,season_index,career_date,career_date_sort,
                     managed_team_ea_id,exported_at_utc,import_sequence,content_hash,import_status,source_path,imported_at)
                    SELECT 3,2,'second',schema_version,season_index,career_date,career_date_sort,
                           managed_team_ea_id,exported_at_utc,3,'second',import_status,source_path,imported_at
                    FROM snapshots WHERE id=2""")
            with self.assertRaisesRegex(ValueError, "multiple careers"):
                build_cohort_save_reader(db)
            base = lab[0] / "save-ingestion"
            base.mkdir()
            (base / "career.json").write_text('{"careerId": 1}', encoding="ascii")
            with self.assertRaisesRegex(ValueError, "conflicts"):
                build_cohort_save_reader(db, 2)
            reader = build_cohort_save_reader(db)
        self.assertEqual(reader.workspace, lab[1])
        self.assertEqual(reader.journal, lab[0] / "save-ingestion" / "journal")
        self.assertFalse(reader.root.exists())

    def test_launcher_uses_admitted_h_and_rejects_retired_writer(self):
        project = Path(__file__).resolve().parents[1]
        artifacts = project / "artifacts"
        artifacts.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=PREFIX, dir=artifacts) as directory:
            root = Path(directory).resolve()
            seed_fixture(install_database(root / "generation-h.sqlite3"))
            with patch("scripts.atlas_save_cohort_lab.gettempdir", return_value=str(artifacts)):
                workspace, generation = initialize_save_cohort_lab(root)
                self.admit((root, workspace, generation))
            lab = (root, workspace, generation)
            settings = root / "local" / "EA SPORTS FC 26" / "settings"
            settings.mkdir(parents=True)
            save = settings / self.path.name
            save.write_bytes(make_save())
            os.utime(save, (1, 1))
            command = [sys.executable, "-B", "run.py", "--authority-lab", str(root), "--scan", "--no-browser"]

            def run(*options):
                return subprocess.run(command + list(options), cwd=project, capture_output=True, text=True, timeout=45)

            retired = run("--save-reader", "legacy")
            self.assertEqual(retired.returncode, 2, retired.stdout + retired.stderr)
            self.assertIn("has been retired", retired.stderr)
            self.assertEqual(resources(lab)["fc26_save_possession"], [])

            initial = run()
            self.assertEqual(initial.returncode, 0, initial.stdout + initial.stderr)
            rows = resources(lab)["fc26_save_possession"]
            self.assertEqual(len(rows), 1)
            receipts = list((root / "save-ingestion" / "journal").glob("*.receipt.json"))
            self.assertEqual(len(receipts), 1)
            retry = run("--save-reader", "cohort", "--save-career-id", "1")
            self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
            self.assertIn("deprecated", retry.stderr)
            self.assertEqual(list((root / "save-ingestion" / "journal").glob("*.receipt.json")), receipts)

            package, = (root / "save-ingestion" / "packages" / "ready").iterdir()
            (package / "READY").write_text("invalid", encoding="ascii")
            invalid = run()
            self.assertNotEqual(invalid.returncode, 0, invalid.stdout + invalid.stderr)
            self.assertIn("PackageError", invalid.stdout)
            self.assertEqual(resources(lab)["fc26_save_possession"], rows)

    def test_normal_runtime_rearms_and_shuts_down_without_reimporting(self):
        project = Path(__file__).resolve().parents[1]
        artifacts = project / "artifacts"
        artifacts.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=PREFIX, dir=artifacts) as directory:
            root = Path(directory).resolve()
            seed_fixture(install_database(root / "generation-h.sqlite3"))
            with patch("scripts.atlas_save_cohort_lab.gettempdir", return_value=str(artifacts)):
                workspace, generation = initialize_save_cohort_lab(root)
                self.admit((root, workspace, generation))
            inputs = root / "local" / "EA SPORTS FC 26" / "settings"
            inputs.mkdir(parents=True)
            save = inputs / self.path.name
            shutil.copy2(self.path, save)
            runtime = root / "local" / "ProjectAtlasTracker" / "runtime_state.json"
            command = [sys.executable, "-B", "run.py", "--authority-lab", str(root), "--no-browser",
                       "--port", "19583"]
            log = root / "runtime.log"
            for _ in range(2):
                with log.open("ab") as output:
                    with subprocess.Popen(command, cwd=project, stdout=output, stderr=subprocess.STDOUT) as process:
                        try:
                            until = time.monotonic() + 15
                            while time.monotonic() < until and process.poll() is None:
                                try:
                                    url = json.loads(runtime.read_text(encoding="utf-8"))["url"]
                                    with urlopen(url + "api/status", timeout=1) as response:
                                        status = json.load(response)["saveIngestion"]
                                    if status["state"] == "confirmed":
                                        break
                                except (OSError, ValueError):
                                    pass
                                time.sleep(0.05)
                            else:
                                self.fail(log.read_text(encoding="utf-8", errors="replace"))
                            self.assertEqual(status["workspaceReceiptCount"], 1)
                            self.assertEqual(status["retainedPackageCount"], 1)
                            self.assertEqual(status["careerId"], 1)
                            request = Request(url + "api/shutdown", data=b"{}",
                                              headers={"Content-Type": "application/json"})
                            with urlopen(request, timeout=3) as response:
                                self.assertEqual(response.status, 200)
                            self.assertEqual(process.wait(timeout=12), 0)
                        finally:
                            if process.poll() is None:
                                process.kill()
                runtime.unlink()
            self.assertEqual(len(resources((root, workspace, generation))["fc26_save_possession"]), 1)

    def test_reader_keeps_superseded_selection_and_reuses_package_on_restart(self):
        lab = self.enterContext(create_save_cohort_lab(lambda db: seed_fixture(db, "pending")))
        self.admit(lab)

        def stop(point):
            if point == "before_transaction":
                raise RuntimeError("pause after intent")

        reader = self.cohort_reader(lab, checkpoint=stop)
        with self.assertRaisesRegex(RuntimeError, "pause after intent"):
            reader.scan_once()
        hub_proof.SaveHubCaptureTests.confirm(SimpleNamespace(db=database(lab)))
        reopened = self.cohort_reader(lab)
        self.assertEqual(reopened.scan_once(), 1)
        self.assertEqual(len(list((reader.spool / "ready").iterdir())), 1)
        superseded, = list((lab[0] / "journal").glob("*.selection.json"))
        self.assertEqual(json.loads(superseded.read_text())["status"], "superseded")
        self.assertEqual(len(resources(lab)["fc26_save_possession"]), 1)

    def test_same_workspace_serializes_imports_and_separate_workspaces_can_commit(self):
        for independent in (False, True):
            with self.subTest(independent=independent), ThreadPoolExecutor(max_workers=2) as workers:
                first, cut = self.lab()
                self.admit(first)
                second = first
                if independent:
                    second, second_cut = self.lab()
                    self.assertEqual(second_cut, cut)
                    self.admit(second)
                held, release, second_started, second_done = (Event() for _ in range(4))

                def wait_for_release(point):
                    if point == "before_commit":
                        held.set()
                        if not release.wait(15):
                            raise TimeoutError("First writer was never released")

                def admit_competitor():
                    second_started.set()
                    try:
                        return self.apply(second, cut)
                    finally:
                        second_done.set()

                active = workers.submit(
                    apply_save_cohort, first[0], first[1], epoch=first[2].epoch, career_id=1, cut=cut,
                    packages=[self.package], checkpoint=wait_for_release,
                )
                try:
                    self.assertTrue(held.wait(10))
                    competing = workers.submit(admit_competitor)
                    self.assertTrue(second_started.wait(5))
                    if independent:
                        self.assertTrue(second_done.wait(8))
                    else:
                        self.assertFalse(second_done.wait(0.2))
                finally:
                    release.set()

                initial = active.result(timeout=20)
                following = competing.result(timeout=20)
                if independent:
                    self.assertNotEqual(initial["import_id"], following["import_id"])
                else:
                    self.assertEqual(initial, following)
                self.assertEqual(len(list((first[0] / "journal").glob("*.receipt.json"))), 1)
                self.assertEqual(resources(first), resources(second))


    def test_package_gate_allows_other_market_sources_on_h(self):
        lab, _ = self.lab()
        self.admit(lab)
        db = database(lab)
        insert = (
            "INSERT INTO transfer_market_events "
            "(public_id,career_id,player_ea_id,event_type,source,detected_date,confidence,created_at) "
            "VALUES (?,1,1000,?,?,'2026-03-17','verified','2026-03-17')"
        )
        with db.transaction() as conn:
            conn.execute(insert, ("independent", "transfer", "manual"))
            conn.execute("UPDATE transfer_market_events SET confidence='observed' WHERE public_id='independent'")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "belongs to the package importer"):
            with db.transaction() as conn:
                conn.execute(insert, ("save-fee", "transfer_fee_observation", "fc26_save_transfer_fee"))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "belongs to the package importer"):
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE transfer_market_events SET event_type='transfer_fee_observation', "
                    "source='fc26_save_transfer_fee' WHERE public_id='independent'"
                )
        with db.transaction() as conn:
            self.assertEqual(conn.execute("SELECT source, confidence FROM transfer_market_events").fetchone()[:],
                             ("manual", "observed"))
            self.assertEqual(conn.execute("DELETE FROM transfer_market_events").rowcount, 1)


    def test_producer_upgrade_reextracts_stable_sources_and_rejects_unsupported_packages(self):
        lab, cut = self.lab()
        self.admit(lab)
        reader = self.cohort_reader(lab)
        self.assertEqual(reader.scan_once(), 1)
        original = resources(lab)
        with patch("atlas.fc26_save_cohort_reader.SAVE_PACKAGE_PRODUCER", ("test-version", "test-parser")):
            self.assertEqual(reader.scan_once(), 0)
        self.assertEqual(len(list((reader.spool / "ready").iterdir())), 2)
        self.assertEqual(resources(lab), original)
        self.assertEqual(len(list((lab[0] / "journal").glob("*.receipt.json"))), 2)

        verified, _, _, _ = read_save_package(self.package)
        allocated = {"package_version", "package_schema_version", "package_id", "status",
                     "record_count", "artifact_files"}
        metadata = {key: value for key, value in verified.manifest.items() if key not in allocated}
        metadata["producer_version"] = "unsupported-test-parser"
        package = publish_package(self.root / "unsupported-version", metadata, verified.records,
                                  check_records=lambda *_: None)
        with self.assertRaises(PackageError):
            self.apply(lab, cut, [package])
        self.assertEqual(resources(lab), original)
