"""Rollback and temporal correctness for the disposable writable generation."""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from atlas.importer import SnapshotImporter
from atlas.db import Database
from atlas.player_dynamics import PlayerDynamicsService
from atlas.settings import SettingsService
from scripts.atlas_cycle5_publication import Publication
from scripts.atlas_cycle6_hybrid import DirectPublication, HybridImporter, install_database
from scripts.atlas_cycle6_write import verify
from scripts.atlas_cycle9_authority import Authority
from scripts.atlas_layout_a_retirement import migrate_archived_workspace
from tests import test_operational_recovery as samples


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.fixture = samples.OperationalRecoveryTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.root = self.fixture.root
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "local")}))

    @staticmethod
    def load(importer, package):
        return importer.import_validated(package, root=None, move_after=False)

    def test_migrates_archived_native_workspace_without_opening_it(self):
        profile = self.root / "archived"
        source = Database(profile / "atlas_tracker.sqlite3")
        importer = SnapshotImporter(source, None)
        for day in (1, 2):
            self.assertEqual(self.load(importer, self.fixture.package("archive", day)).status, "imported")
        PlayerDynamicsService(source).ensure_snapshot(2)
        with source.transaction() as conn:
            conn.execute("UPDATE app_meta SET value='1' WHERE key='schema_version'")
        workspace_registry = profile / "workspaces.json"
        document = {"activeWorkspaceId": "active", "workspaces": [
            {"id": "main", "archived": True, "dataDir": "."},
            {"id": "active", "archived": False, "dataDir": "workspaces/active"},
        ]}
        workspace_registry.write_text(json.dumps(document), encoding="utf-8")

        proof = migrate_archived_workspace(profile, "main")
        self.assertTrue(proof["converted"])
        self.assertEqual((proof["format"], proof["careers"], proof["snapshots"]), ("H", 1, 2))
        self.assertFalse(migrate_archived_workspace(profile, "main")["converted"])
        self.assertEqual(json.loads(workspace_registry.read_text(encoding="utf-8")), document)
        with source.connect() as before, Authority.for_workspace(profile, "main").database().connect() as after:
            self.assertEqual(before.execute("SELECT value FROM app_meta WHERE key='schema_version'").fetchone()[0], "1")
            for table, order in (("player_states", "snapshot_id,ea_player_id"),
                                 ("player_dynamic_states", "id"),
                                 ("derived_generation_receipts", "snapshot_id,kind")):
                query = f"SELECT * FROM {table} ORDER BY {order}"
                self.assertEqual(before.execute(query).fetchall(), after.execute(query).fetchall())
        self.assertEqual(list(profile.rglob("atlas_manual_*.sqlite3")), [])
        with self.assertRaisesRegex(ValueError, "outside the active career"):
            migrate_archived_workspace(profile, "active")

    def test_historical_reuse_duplicate_and_rollback(self):
        db = install_database(self.root / "hybrid.sqlite3")
        importer = HybridImporter(db, None)
        packages = [self.fixture.package("control", day) for day in (1, 3, 2, 4)]
        (packages[1].path / "players.csv").write_text(
            "player_id,display_name,team_id,overall\n7,Other Player,10,73\n", encoding="utf-8")
        packages[-1].manifest["ordering"]["seasonIndex"] = 2
        # Both branches have independent files. Use a fresh A for matching ids.
        reference = SnapshotImporter(Database(self.root / "plain.sqlite3"), None)
        for index, package in enumerate(packages):
            if index == 1:
                from scripts import atlas_cycle6_hybrid as writer
                original = writer.append_identity_batches

                def interrupted(*args, **kwargs):
                    return original(*args, **kwargs, fail_after=1)

                with patch.object(writer, "append_identity_batches", interrupted):
                    with self.assertRaisesRegex(RuntimeError, "Injected interruption"):
                        self.load(importer, package)
                self.assertEqual(verify(reference.database, db), 1)
            if index == 2:
                with patch.object(SnapshotImporter, "_resequence", side_effect=RuntimeError("before cut commit")):
                    with self.assertRaisesRegex(RuntimeError, "before cut commit"):
                        self.load(importer, package)
                self.assertEqual(verify(reference.database, db), 2)
                importer = HybridImporter(type(db)(db.path), None)
            self.assertEqual(self.load(reference, package).status, "imported")
            self.assertEqual(self.load(importer, package).status, "imported")
            self.assertEqual(verify(reference.database, db), index + 1)
        self.assertEqual(self.load(importer, packages[0]).status, "duplicate")
        with db.connect() as conn:
            self.assertGreater(conn.execute("SELECT count(DISTINCT incarnation) FROM observations").fetchone()[0], 1)

    def test_authority_survives_crash_and_refuses_lossy_reversal(self):
        lab = self.root / "direct"
        lab.mkdir()
        pub = DirectPublication(lab)
        reference = SnapshotImporter(pub.database, None)
        first, second = [self.fixture.package("direct", day) for day in (1, 2)]
        with (second.path / "players.csv").open("a", encoding="utf-8") as players:
            players.write("8,Second Player,10,61\n")
        self.load(reference, first)
        source_dynamics = PlayerDynamicsService(pub.database)
        source_dynamics.ensure_snapshot(1)
        pub.publish()
        retired = pub.reader()
        pub.rollback()
        with self.assertRaisesRegex(RuntimeError, "no longer accepts"):
            self.load(HybridImporter(retired, None), second)
        with pub.reader().connect() as before:
            before.execute("BEGIN")
            self.assertEqual(before.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
            db = pub.publish()
            with closing_reader(db) as pinned:
                self.assertEqual(pinned.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
                cut = self.load(HybridImporter(db, None), second).database_snapshot_id
                self.assertEqual(pinned.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
                self.assertEqual(before.execute("SELECT count(*) FROM snapshots").fetchone()[0], 1)
            self.assertEqual(cut, 2)
        with self.assertRaisesRegex(RuntimeError, "Source A is retired"):
            self.load(reference, self.fixture.package("direct", 3))
        with self.assertRaisesRegex(RuntimeError, "direct coordinator"):
            Publication(lab)
        model = PlayerDynamicsService(db)
        encode = db.encode_dynamic_payload
        payloads = 0

        def fail_after_first_row(value):
            nonlocal payloads
            payloads += 1
            if payloads == 3:
                raise RuntimeError("codec interruption")
            return encode(value)

        with patch.object(db, "encode_dynamic_payload", side_effect=fail_after_first_row):
            with self.assertRaisesRegex(RuntimeError, "codec interruption"):
                model.ensure_snapshot(cut)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM player_dynamic_states WHERE snapshot_id=2").fetchone()[0], 0)
        command = (
            "import os,sys; from pathlib import Path; "
            "from scripts.atlas_cycle6_hybrid import DirectPublication; "
            "from atlas.player_dynamics import PlayerDynamicsService; "
            "p=DirectPublication(Path(sys.argv[1])); "
            "PlayerDynamicsService(p.reader()).ensure_snapshot(2); os._exit(71)"
        )
        observed = subprocess.run([sys.executable, "-c", command, str(lab)], capture_output=True, text=True, timeout=60)
        self.assertEqual(observed.returncode, 71, observed.stderr)
        restarted = DirectPublication(lab)
        with self.assertRaisesRegex(RuntimeError, "requires reconciliation"):
            restarted.rollback()
        db = restarted.reader()
        settings = SettingsService(db)._read_global_payload(migrate=False)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM snapshots").fetchone()[0], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM main.player_dynamic_states WHERE typeof(stats_json)='blob'").fetchone()[0], 3)
            self.assertEqual(Publication._verify_receipts(conn, settings), 4)
            receipt = conn.execute("SELECT payload_json FROM derived_generation_receipts WHERE snapshot_id=2 AND kind='dynamics'").fetchone()[0]
            self.assertIn('"snapshotId":1', json.dumps(json.loads(receipt), separators=(",", ":")))
        self.assertEqual({item["playerEaId"] for item in PlayerDynamicsService(db).scouting_board(2)["items"]}, {7, 8})


def closing_reader(db):
    conn = db.connect()
    conn.execute("BEGIN")
    return conn
