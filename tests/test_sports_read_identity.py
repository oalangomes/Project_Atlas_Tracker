from contextlib import closing
from dataclasses import dataclass, replace
from importlib import import_module
from pathlib import Path
import py_compile
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from atlas.sports_read_identity import (
    RuntimeManifest, SourceBinding, compare_identity, public_identity, read_policy,
)


class ComparisonTests(unittest.TestCase):
    def test_same_git_head_cannot_prove_loaded_code(self):
        identity = dict(build="A", contract=1, policy="public", scope="career1/187", data="r1", git="same")
        for change, expected in (
            ({"build": "B"}, "build_mismatch"), ({"build": None}, "unverified"),
            ({"data": "r2"}, "data_mismatch"), ({"policy": "private"}, "policy_mismatch"),
            ({"scope": "career2/187"}, "scope_mismatch"), ({"contract": 2}, "contract_mismatch"),
        ):
            for left, right in ((identity, identity | change), (identity | change, identity)):
                self.assertEqual(compare_identity(left, right), expected)
        self.assertEqual(compare_identity(identity, identity.copy()), "comparable")
        self.assertEqual(compare_identity(identity, {}), "unverified")
        self.assertEqual(compare_identity(identity, identity | {"contract": True}), "unverified")
        unknown = identity | {"contract": 2}
        self.assertEqual(compare_identity(unknown, unknown), "unverified")

    def test_policy_captures_effective_access_and_rejects_unknown_presentation(self):
        local = read_policy(career=1, ceiling=7, private_fields=False, player=None, presentation="raw")
        private = read_policy(career=1, ceiling=7, private_fields=True, player=None, presentation="raw")
        denied = read_policy(career=1, ceiling=7, private_fields=False, player=None, presentation=None)
        self.assertIsNotNone(local)
        self.assertNotEqual(local, private)
        self.assertIsNone(denied)


class RuntimeManifestTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.package = self.root / "test_atlas_manifest"
        self.package.mkdir()
        (self.package / "__init__.py").write_text("", encoding="utf-8")
        self.module = self.package / "late.py"
        self.module.write_text("answer = 'original'\n", encoding="utf-8")
        self.enterContext(patch.object(sys, "path", [directory, *sys.path]))
        self.addCleanup(self.clear_package)

    def clear_package(self):
        for name in list(sys.modules):
            if name.split(".")[0] == self.package.name:
                sys.modules.pop(name, None)

    def manifest(self):
        manifest = RuntimeManifest(self.root, (self.package.name,))
        self.enterContext(patch.object(sys, "meta_path", [manifest, *sys.meta_path]))
        return manifest

    def test_missing_manifest_and_already_imported_module_are_unverified(self):
        self.assertIsNone(RuntimeManifest(self.root, ("missing_package",)).build)
        import_module(self.package.name + ".late")
        self.assertIsNone(self.manifest().build)

    def test_late_import_from_edited_source_invalidates_running_build(self):
        old = self.manifest()
        before = old.build
        self.module.write_text("answer = 'edited'\n", encoding="utf-8")
        fresh = RuntimeManifest(self.root, (self.package.name,))
        self.assertIsNotNone(before)
        self.assertNotEqual(before, fresh.build)
        self.assertEqual(import_module(self.package.name + ".late").answer, "edited")
        self.assertIsNone(old.build)

    def test_stale_pyc_never_supplies_manifest_code(self):
        py_compile.compile(str(self.module), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.module.write_text("answer = 'current'\n", encoding="utf-8")
        current = self.manifest()
        self.assertEqual(import_module(self.package.name + ".late").answer, "current")
        self.assertIsNotNone(current.build)

    def test_entrypoint_already_running_old_bytes_is_unverified(self):
        running = compile(self.module.read_bytes(), str(self.module), "exec")
        self.module.write_text("answer = 'current'\n", encoding="utf-8")
        current = RuntimeManifest(self.root, (self.package.name,))
        stale = RuntimeManifest(self.root, (self.package.name,), executing={self.module: running})
        self.assertIsNotNone(current.build)
        self.assertIsNone(stale.build)


class RuntimeBootstrapTests(unittest.TestCase):
    def test_running_package_initializer_and_manifest_module_are_verified(self):
        source = Path(__file__).resolve().parents[1] / "atlas"
        root = Path(self.enterContext(TemporaryDirectory()))
        package = root / "atlas"
        package.mkdir()
        (root / "scripts").mkdir()
        (root / "scripts" / "member.py").write_text("", encoding="utf-8")
        (root / "run.py").write_text("", encoding="utf-8")
        initializer = package / "__init__.py"
        manifest = package / "sports_read_identity.py"
        for file in (initializer, manifest):
            file.write_bytes((source / file.name).read_bytes())

        def startup(mode):
            code = ("import atlas; from atlas.sports_read_identity import start_runtime,runtime_build; "
                    "start_runtime(); print(getattr(atlas, 'stale_version', None), runtime_build())")
            return subprocess.check_output([sys.executable, "-B", "--check-hash-based-pycs", mode, "-c", code],
                                           cwd=root, text=True, timeout=10).split()

        edits = ((initializer, True), (initializer, False), (manifest, True))
        for file, keep_old_anchor in edits:
            with self.subTest(stale_file=file.name, keep_old_anchor=keep_old_anchor):
                fresh = file.read_bytes()
                old = fresh if keep_old_anchor else b"__version__ = 'old'\n"
                file.write_bytes(old + b"\nimport atlas; atlas.stale_version = 'old'\n")
                cached = Path(py_compile.compile(str(file), doraise=True,
                                                  invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH))
                file.write_bytes(fresh)
                try:
                    version, build = startup("always")
                    self.assertEqual(version, "None")
                    self.assertRegex(build, r"^[0-9a-f]{64}$")
                    self.assertEqual(startup("never"), ["old", "None"])
                finally:
                    cached.unlink()


@dataclass(frozen=True)
class Generation:
    epoch: int
    format: str
    path: Path


class Authority:
    def __init__(self, root):
        self.registry = root / "registry.sqlite3"
        self.registry.touch()
        self.generation = Generation(1, "H", root / "source.sqlite3")

    def current(self):
        return self.generation

    def workspace_id(self):
        return "synthetic"


class DataIdentityTests(unittest.TestCase):
    def setUp(self):
        self.authority = Authority(Path(self.enterContext(TemporaryDirectory())))
        self.path = self.authority.current().path
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE careers(id, public_id, display_name, initial_team_ea_id, initial_team_name);
                INSERT INTO careers VALUES(1, 'public', 'initial', 42, 'club');
                CREATE TABLE snapshots(id, career_id, managed_team_ea_id, season_index, import_sequence,
                    career_date, content_hash, managed_team_name, managed_completed_fixture_count,
                    schema_version, exporter_version);
                INSERT INTO snapshots VALUES(7, 1, 42, 0, 99, '2026-12-24', 'source-sha', 'club', 4, 's', 'e');
            """)
        self.binding = SourceBinding.capture(self.authority, self.authority.current(), self.path, "synthetic")

    def identity(self, conn, profile="career_context"):
        return public_identity(conn, binding=self.binding, career=1, season=0, snapshot=7,
                               profile=profile, policy="public", build="loaded")

    def test_same_cut_with_changed_source_preserves_existing_read_transaction(self):
        with closing(sqlite3.connect(self.path)) as first, closing(sqlite3.connect(self.path)) as next_read:
            first.execute("BEGIN")
            before = self.identity(first)
            self.assertEqual(compare_identity(before, before), "comparable")
            with next_read:
                next_read.execute("UPDATE careers SET display_name='edited' WHERE id=1")
            next_read.execute("BEGIN")
            self.assertEqual(self.identity(first), before)
            self.assertEqual(compare_identity(before, self.identity(next_read)), "data_mismatch")

    def test_missing_source_witness_or_transaction_is_unverified(self):
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertIsNone(self.identity(conn)["data"])
            conn.execute("BEGIN")
            identity = self.identity(conn, "report_with_external_save")
            self.assertIsNotNone(identity["scope"])
            self.assertEqual(compare_identity(identity, identity), "unverified")

    def test_read_after_generation_swap_has_no_scope_or_data_identity(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("BEGIN")
            before = self.identity(conn)
            self.authority.generation = replace(self.authority.current(), epoch=2)
            after = self.identity(conn)
            self.assertIsNone(after["scope"])
            self.assertIsNone(after["data"])
            self.assertEqual(compare_identity(before, after), "unverified")

    def test_connection_to_different_file_cannot_attest_the_authority(self):
        with closing(sqlite3.connect(self.path)) as original, closing(sqlite3.connect(":memory:")) as other:
            original.backup(other)
            other.execute("BEGIN")
            identity = self.identity(other)
            self.assertIsNone(identity["scope"])
            self.assertIsNone(identity["data"])
