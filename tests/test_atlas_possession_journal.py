"""Backup, restore and transfer checks for the disposable possession lab."""
import hashlib
import json
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from atlas.fc26_possession_extraction import extract_possession_package
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_possession_journal import backup_possession_journal, restore_possession_journal
from scripts.atlas_possession_lab import apply_possession_packages, create_possession_lab, transfer_possession_writer
from tests.test_atlas_possession_lab import seed_fixture
from tests.test_fc26_save_possession import make_save


_CHILD = """
import os
from pathlib import Path
import sys
from scripts.atlas_possession_lab import apply_possession_packages
root, workspace, epoch, package, point = sys.argv[1:]
def checkpoint(stage):
    if stage == point:
        os._exit(72)
apply_possession_packages(Path(root), workspace, epoch=int(epoch), career_id=1,
                          packages=[Path(package)], checkpoint=checkpoint)
"""


def insert_historical_anchor(db, root):
    # Minimal SQL fixture for the Phase 3 archive tests. It models the old row,
    # including conflict handling and the ordinary connection's lack of admission.
    from atlas.fc26_save_observations import decode_save_possession

    source, = root.glob("CmMgr*")
    match = decode_save_possession(source.read_bytes())
    with db.transaction() as conn:
        return conn.execute(
            "INSERT INTO fc26_save_possession VALUES(9,2,?,?,?) ON CONFLICT(fixture_id) DO NOTHING",
            (match.mxif_sha256, match.home_pct, match.away_pct),
        ).rowcount


class PossessionJournalAndHandoffTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.save = self.root / "CmMgr-paired"
        self.save.write_bytes(make_save())
        os.utime(self.save, (1, 1))
        self.package = extract_possession_package(self.save, self.root / "packages")

    def applied(self, root, workspace, epoch):
        return apply_possession_packages(root, workspace, epoch=epoch, career_id=1, packages=[self.package])

    def state(self, root):
        db = Authority(root).database()
        with db.connect() as conn:
            anchor = [tuple(row) for row in conn.execute("SELECT * FROM fc26_save_possession")]
            counter = (conn.execute("SELECT epoch FROM hybrid_writes").fetchone()[0]
                       if db.generation.format == "H" else None)
            return anchor, counter

    def crash(self, root, workspace, epoch, point):
        proc = subprocess.run(
            [sys.executable, "-B", "-c", _CHILD, str(root), workspace, str(epoch), str(self.package), point],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 72, proc.stderr)

    def test_restore_intent_and_receipt_without_mutating_a_or_h(self):
        for representation in ("A", "H"):
            with self.subTest(representation=representation), create_possession_lab(representation, seed_fixture) as lab:
                root, workspace, generation = lab
                self.crash(root, workspace, generation.epoch, "after_commit")
                before = self.state(root)
                first = backup_possession_journal(root, workspace, epoch=generation.epoch)
                self.assertEqual(len(json.loads(first.read_bytes())["entries"]), 1)
                live = root / "journal"
                live.rename(root / "held-intent")
                self.assertEqual(restore_possession_journal(root, workspace, epoch=generation.epoch, archive=first), 1)
                result = self.applied(root, workspace, generation.epoch)
                self.assertEqual(result["status"], "verified_existing_effect")
                self.assertEqual(self.state(root), before)
                finalized = backup_possession_journal(root, workspace, epoch=generation.epoch)
                original = {path.name: path.read_bytes() for path in live.iterdir()}
                self.assertEqual(len(original), 2)
                with self.assertRaisesRegex(ValueError, "live diary"):
                    restore_possession_journal(root, workspace, epoch=generation.epoch, archive=finalized)
                self.assertEqual({path.name: path.read_bytes() for path in live.iterdir()}, original)
                live.rename(root / "held-finalized")
                self.assertEqual(restore_possession_journal(root, workspace, epoch=generation.epoch, archive=finalized), 2)
                self.assertEqual({path.name: path.read_bytes() for path in live.iterdir()}, original)
                self.assertEqual(self.applied(root, workspace, generation.epoch), result)
                self.assertEqual(self.state(root), before)

    def test_restore_rejects_tamper_wrong_owner_and_mismatched_storage_effect(self):
        with create_possession_lab("A", seed_fixture) as (root, workspace, generation):
            epoch = generation.epoch
            self.crash(root, workspace, epoch, "before_commit")
            backup = backup_possession_journal(root, workspace, epoch=epoch)
            live = root / "journal"
            live.rename(root / "held")
            archive = json.loads(backup.read_bytes())
            archive["effects"] = {}
            broken = root / "tampered.json"
            broken.write_bytes((json.dumps(archive, sort_keys=True, separators=(",", ":")) + "\n").encode())
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                restore_possession_journal(root, workspace, epoch=epoch, archive=broken)
            self.assertFalse(live.exists())
            content = json.loads(backup.read_bytes())
            filename = next(iter(content["entry_sha256"]))
            content["entry_sha256"][filename] = "0" * 64
            content.pop("backup_id")
            encoded = (json.dumps(content, sort_keys=True, separators=(",", ":")) + "\n").encode()
            content["backup_id"] = hashlib.sha256(encoded).hexdigest()
            broken.write_bytes((json.dumps(content, sort_keys=True, separators=(",", ":")) + "\n").encode())
            with self.assertRaisesRegex(ValueError, "entry SHA-256"):
                restore_possession_journal(root, workspace, epoch=epoch, archive=broken)
            self.assertFalse(live.exists())
            self.assertEqual(restore_possession_journal(root, workspace, epoch=epoch, archive=backup), 1)
            transfer_possession_writer(root, workspace, epoch=epoch, expected="package", target="legacy")
            db = Authority(root).database()
            self.assertEqual(insert_historical_anchor(db, self.root), 1)
            live.rename(root / "held-new")
            with self.assertRaisesRegex(ValueError, "scope differs"):
                restore_possession_journal(root, workspace, epoch=epoch, archive=backup)
            self.assertFalse(live.exists())
            (root / "held-new").rename(live)
            transfer_possession_writer(root, workspace, epoch=epoch, expected="legacy", target="package")
            live.rename(root / "held-again")
            with self.assertRaisesRegex(ValueError, "effects differ"):
                restore_possession_journal(root, workspace, epoch=epoch, archive=backup)
            self.assertFalse(live.exists())

    def test_restore_does_not_publish_a_partial_diary_and_retries_cleanly(self):
        with create_possession_lab("A", seed_fixture) as (root, workspace, generation):
            epoch = generation.epoch
            receipt = self.applied(root, workspace, epoch)
            archive = backup_possession_journal(root, workspace, epoch=epoch)
            live = root / "journal"
            live.rename(root / "held")
            from scripts import atlas_possession_journal as journal
            write = journal._write_journal

            def fail_on_receipt(path, document):
                if path.name.endswith(".receipt.json"):
                    raise OSError("interrupted restoration")
                write(path, document)

            before = self.state(root)
            with patch.object(journal, "_write_journal", fail_on_receipt), self.assertRaisesRegex(OSError, "interrupted"):
                restore_possession_journal(root, workspace, epoch=epoch, archive=archive)
            self.assertFalse(live.exists())
            self.assertEqual(list(root.glob(".journal-restore-*")), [])
            self.assertEqual(self.state(root), before)
            self.assertEqual(restore_possession_journal(root, workspace, epoch=epoch, archive=archive), 2)
            self.assertEqual(self.applied(root, workspace, epoch), receipt)

    def test_transfer_waits_until_an_admitted_legacy_writer_releases_the_slot(self):
        worker = '''
from pathlib import Path
import sys
from scripts.atlas_possession_lab import transfer_possession_writer
root, workspace, epoch = sys.argv[1:]
Path(root, "attempt").touch()
transfer_possession_writer(Path(root), workspace, epoch=int(epoch), expected="legacy", target="package")
'''
        with create_possession_lab("A", seed_fixture) as (root, workspace, generation):
            epoch = generation.epoch
            transfer_possession_writer(root, workspace, epoch=epoch, expected="package", target="legacy")
            database = Authority(root).database()
            process = None
            try:
                with database.write_guard():
                    process = subprocess.Popen([sys.executable, "-B", "-c", worker, str(root), workspace, str(epoch)],
                                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    deadline = time.monotonic() + 10
                    while not (root / "attempt").exists() and process.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.03)
                    self.assertTrue((root / "attempt").exists())
                    with self.assertRaises(subprocess.TimeoutExpired):
                        process.wait(timeout=0.3)
                    self.assertEqual(insert_historical_anchor(database, self.root), 1)
                _, errors = process.communicate(timeout=20)
                self.assertEqual(process.returncode, 0, errors)
            finally:
                if process is not None and process.poll() is None:
                    process.kill()
                    process.communicate()
            before = self.state(root)
            with self.assertRaisesRegex(sqlite3.OperationalError, "atlas_possession_lab_writer"):
                insert_historical_anchor(database, self.root)
            self.assertEqual(self.applied(root, workspace, epoch)["status"], "verified_existing_effect")
            self.assertEqual(self.state(root), before)

    def test_writer_can_transfer_in_both_directions_without_changing_existing_anchor(self):
        for representation in ("A", "H"):
            with self.subTest(representation=representation), create_possession_lab(representation, seed_fixture) as lab:
                root, workspace, generation = lab
                epoch = generation.epoch
                self.assertEqual(transfer_possession_writer(root, workspace, epoch=epoch,
                                                           expected="package", target="legacy"), "legacy")
                db = Authority(root).database()
                self.assertEqual(insert_historical_anchor(db, self.root), 1)
                before, _ = self.state(root)
                with self.assertRaisesRegex(ValueError, "legacy writer owns"):
                    self.applied(root, workspace, epoch)
                self.assertEqual(transfer_possession_writer(root, workspace, epoch=epoch,
                                                           expected="legacy", target="package"), "package")
                with self.assertRaisesRegex(ValueError, "Unexpected current"):
                    transfer_possession_writer(root, workspace, epoch=epoch, expected="legacy", target="package")
                self.assertEqual(self.applied(root, workspace, epoch)["status"], "verified_existing_effect")
                with self.assertRaisesRegex(sqlite3.OperationalError, "atlas_possession_lab_writer"):
                    insert_historical_anchor(db, self.root)
                self.assertEqual(self.state(root)[0], before)
                self.assertEqual(transfer_possession_writer(root, workspace, epoch=epoch,
                                                           expected="package", target="legacy"), "legacy")
                self.assertEqual(insert_historical_anchor(db, self.root), 0)
                self.assertEqual(self.state(root)[0], before)
