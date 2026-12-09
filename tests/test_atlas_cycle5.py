"""Exercise failure boundaries at the laboratory coordinator and stored Profile GET."""
from contextlib import closing
import json
import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.importer import SnapshotImporter
from atlas.settings import SettingsService
from scripts.atlas_cycle5_publication import Publication, SourceChanged
from scripts.storage_player_state_flows import worker
from scripts.storage_player_state_incremental import Projection
from tests import test_commission_report_publication as commission_fixture
from tests import test_operational_recovery as samples
from tests import test_visibility_derivatives as model_fixture


def coordinator(fixture):
    lab = fixture.root / "cycle5"
    lab.mkdir()
    with fixture.db.connect() as source, closing(sqlite3.connect(lab / "intake.sqlite3")) as target:
        source.backup(target)
    return Publication(lab)


class Cycle5Tests(unittest.TestCase):
    def setUp(self):
        fixture = samples.OperationalRecoveryTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fixture = fixture
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(fixture.root / "local")}))
        self.pub = coordinator(fixture)
        self.db = self.pub.database

    def test_batched_lookup_can_reuse_exact_older_version_after_reopen(self):
        path = self.fixture.root / "projection.sqlite3"
        Projection(path, identity_batches=True).apply(self.db.path)
        with self.assertRaisesRegex(ValueError, "lookup mode"):
            Projection(path)
        reopened = Projection(path, identity_batches=True)
        self.assertEqual(reopened.apply(self.db.path)["rows_written"], 0)
        package = self.fixture.package("a", 3)
        (package.path / "players.csv").write_bytes((self.fixture.root / "packages/a-1/players.csv").read_bytes())
        result = SnapshotImporter(self.db, None).import_validated(package, root=None, move_after=False)
        self.assertEqual(result.status, "imported")
        self.assertEqual(reopened.apply(self.db.path)["cuts_written"][0]["newVersions"], 0)
        self.assertEqual(reopened.verify(self.db.path), 4)

    def test_withdraw_before_or_after_manifest_fails_closed(self):
        def interrupt(point):
            def checkpoint(step):
                if point == step:
                    raise RuntimeError(step)
            return checkpoint

        for point in ("before_manifest", "after_manifest"):
            with self.subTest(point=point), self.assertRaisesRegex(RuntimeError, point):
                self.pub.publish(checkpoint=interrupt(point))
            self.assertEqual(self.pub.reader() is self.db, point == "before_manifest")
        reopened = Publication(self.pub.directory)
        self.assertEqual(reopened.record["state"], "reverted")
        self.assertIs(reopened.reader(), reopened.database)

    def test_reader_compatibility_failure_blocks_manifest(self):
        with self.assertRaisesRegex(ValueError, "compatibility gate"):
            self.pub.publish(verify_readers=lambda _candidate: {"profile": False})
        self.assertIs(self.pub.reader(), self.db)
        self.assertEqual(self.pub.record["state"], "recoverable_failure")

    def test_manual_withdrawal_cannot_be_overwritten_by_late_stage(self):
        with self.assertRaisesRegex(SourceChanged, "withdrawn"):
            self.pub.publish(checkpoint=lambda step: self.pub.rollback() if step == "migrating" else None)
        self.assertIs(self.pub.reader(), self.db)
        self.assertEqual(self.pub.record["state"], "reverted")

    def test_process_exit_recovers_with_authoritative_data(self):
        for point, expected in (("migrating", "recoverable_failure"), ("after_manifest", "reverted")):
            command = ('import os,sys; from pathlib import Path; '
                       'from scripts.atlas_cycle5_publication import Publication; '
                       'Publication(Path(sys.argv[1])).publish(checkpoint=lambda point: '
                       'os._exit(71) if point==sys.argv[2] else None)')
            process = subprocess.run([sys.executable, "-c", command, str(self.pub.directory), point],
                                     capture_output=True, text=True, timeout=30)
            self.assertEqual(process.returncode, 71, process.stderr)
            reopened = Publication(self.pub.directory)
            self.assertEqual(reopened.record["state"], expected)
            with reopened.reader().connect() as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM snapshots").fetchone()[0], 3)

    def test_reset_config_and_external_sqlite_commit_invalidate_preparation(self):
        def config():
            with self.db.write_guard():
                SettingsService(self.db).save({"language": "es-ES"})

        def external():
            with closing(sqlite3.connect(self.db.path)) as peer, peer:
                peer.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('now','info','external','unit')")

        def reset():
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id, self.fixture.a1.database_snapshot_id)

        for mutation in (config, external, reset):
            with self.subTest(mutation=mutation.__name__), self.assertRaises(SourceChanged):
                self.pub.publish(checkpoint=lambda step: mutation() if step == "migrating" else None)
            self.assertIs(self.pub.reader(), self.db)
        self.assertEqual(SettingsService(self.db).get()["language"], "es-ES")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM snapshots").fetchone()[0], 2)

    def test_pinned_reader_and_committed_import_survive_withdrawal(self):
        pinned = self.pub.publish()
        new = SnapshotImporter(self.db, None).import_validated(self.fixture.package("a", 3), root=None, move_after=False)
        self.assertEqual(new.status, "imported")
        self.pub.rollback()
        self.assertIs(self.pub.reader(), self.db)
        with pinned.connect() as old, self.db.connect() as current:
            for conn, count in ((old, 3), (current, 4)):
                self.assertEqual(conn.execute("SELECT count(*) FROM snapshots").fetchone()[0], count)

    def test_stored_profile_get_cannot_generate_or_migrate_settings(self):
        cut = self.fixture.a1.database_snapshot_id
        with self.db.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('application_settings',?)",
                         (json.dumps({"language": "en-GB"}),))
        handler, _, state, _ = worker(self.db, cut, 7, 7)
        instance = object.__new__(handler)
        instance.server = SimpleNamespace(state=state)
        result = []
        instance._json = result.append
        with self.db.connect() as conn:
            before = list(conn.iterdump())
        with patch.object(state.player_dynamics, "ensure_snapshot", side_effect=AssertionError("generation")), \
                patch.object(SettingsService, "_write_global_payload", side_effect=AssertionError("settings write")):
            instance._api_get(f"/api/snapshots/{cut}/players/7", {"derived": ["stored"]})
        self.assertEqual(result[0]["storedDerivatives"]["state"], "missing")
        self.assertIsNone(result[0]["playerFinance"])
        self.assertIsNone(result[0]["totals"]["goals"])
        self.assertIsNone(result[0]["analysis"]["performance"]["goals"])
        with self.db.connect() as conn:
            self.assertEqual(list(conn.iterdump()), before)

    def test_stored_model_uses_only_compatible_rows_and_current_world(self):
        fixture = model_fixture.VisibilityDerivativeTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        service = fixture.b
        with service.database.connect() as conn:
            status, model = service.stored_player(conn, 2, 1001)
        self.assertEqual(status["state"], "ready")
        self.assertEqual(model["modelId"], status["requiredModel"])
        service.world.settings.save({"hideWomensFootball": False})
        with service.database.connect() as conn:
            status, model = service.stored_player(conn, 2, 1001)
        self.assertEqual(status["state"], "stale")
        self.assertIsNone(model)
        with service.database.transaction() as conn:
            conn.execute("UPDATE player_dynamic_states SET model_version='v12' WHERE snapshot_id=2")
        with service.database.connect() as conn:
            status, model = service.stored_player(conn, 2, 1001)
        self.assertEqual(status["state"], "incompatible")
        self.assertIsNone(model)

    def test_read_scope_is_nested_and_restores_write_access(self):
        with self.db.read_only():
            with self.db.read_only(), self.db.connect() as conn:
                self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("CREATE TABLE forbidden(id)")
            with self.db.connect() as conn:
                self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 0)

    def test_queued_report_and_metric_publications_join_the_writer_barrier(self):
        from atlas.commission import get_commission_for_database

        report = commission_fixture.CommissionReportPublicationTests()
        self.addCleanup(report.doCleanups)
        report.setUp()
        pub = coordinator(report.fixture)
        report.harness.db = report.db = pub.database
        report.prepare_replay()

        def provider(*_args, **_kwargs):
            # The native replay worker reaches its provider after committing running metadata.
            self.assertIsNotNone(pub.publish())
            get_commission_for_database(report.db, report.fixture.a1.career_id,
                                        report.fixture.a1.database_snapshot_id)
            self.assertEqual(pub.record["state"], "reverted")
            return report.response()

        report.provider.side_effect = provider
        report.run_replay()
        self.assertGreater(report.provider.call_count, 0)
        with report.db.connect() as conn:
            self.assertGreater(conn.execute("SELECT count(*) FROM technical_commission_report_cache").fetchone()[0], 0)
            self.assertGreater(conn.execute("SELECT count(*) FROM technical_commission_cache").fetchone()[0], 0)
