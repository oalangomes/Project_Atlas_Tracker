import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from struct import pack_into, unpack_from
from unittest.mock import patch

from atlas import extraction_package as contract
from atlas import fc26_possession_extraction as pilot
from atlas.fc26_save_possession import decode_save_possession
from tests.test_fc26_save_possession import make_save


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


class PossessionExtractionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "CmMgr-fixture"
        self.output = self.root / "artifacts" / "save-extractions"
        self.data = make_save()
        self.write_save(self.data)

    def write_save(self, data):
        self.source.write_bytes(data)
        os.utime(self.source, ns=(1_000_000_000, 1_000_000_000))

    def extract(self):
        return pilot.extract_possession_package(self.source, self.output)

    def assert_semantic_parity(self, data):
        self.write_save(data)
        legacy = decode_save_possession(data)
        verified = pilot.verify_possession_package(self.extract())
        manifest = verified.manifest
        home, away = verified.records
        self.assertEqual(manifest["record_count"], 2)
        self.assertEqual(manifest["source_file_name"], self.source.name)
        self.assertEqual(manifest["source_sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(manifest["source_size_bytes"], len(data))
        self.assertEqual(manifest["source_modified_at"], "1970-01-01T00:00:01Z")
        for field in ("workspace_id", "career_id", "epoch_id", "snapshot_id", "cut", "revision", "game_version"):
            self.assertIsNone(manifest[field])
        for side, record in (("home", home), ("away", away)):
            self.assertEqual(record["match"], {
                "date": legacy.match_date, "home_team_id": legacy.home_id, "away_team_id": legacy.away_id,
                "home_score": legacy.home_score, "away_score": legacy.away_score,
            })
            self.assertEqual(record["side"], side)
            self.assertEqual(record["original_id"], getattr(legacy, f"{side}_id"))
            self.assertEqual(set(record["player_slots"]), getattr(legacy, f"{side}_players"))
            self.assertEqual(record["value"], getattr(legacy, f"{side}_pct"))
            self.assertEqual((record["unit"], record["nature"]), ("percent", "observed"))
            locator = record["source_locator"]
            self.assertEqual(locator["block_sha256"], legacy.mxif_sha256)
            self.assertEqual(unpack_from("<I", data, locator["byte_offset"])[0], record["value"])
            self.assertEqual(record["unavailable_fields"], ["actual_participants", "atlas_fixture_id"])
        return verified

    def test_semantic_parity_for_existing_layouts_and_observed_zero(self):
        for slots, percent in ((34, 46), (36, 0), (40, 100), (42, 57)):
            with self.subTest(slots=slots, percent=percent):
                result = self.assert_semantic_parity(make_save(slots=slots, home_pct=percent, score=3))
                self.assertEqual(result.manifest["warnings"], [])

    def test_player_slots_are_preserved_with_repeat_warning(self):
        data = bytearray(make_save())
        pack_into("<I", data, 8 + 0x198 + 0x92, 1000)
        result = self.assert_semantic_parity(bytes(data))
        self.assertEqual(result.records[0]["player_slots"][:2], [1000, 1000])
        self.assertEqual(result.manifest["warnings"], ["duplicate_player_slots"])

    def test_rejects_same_invalid_sources_as_legacy(self):
        invalid_sum = bytearray(self.data)
        pack_into("<I", invalid_sum, 8 + 0x1D, 47)
        for data in (self.data[:-4], make_save(repeated_day=20260318), bytes(invalid_sum)):
            with self.subTest():
                self.write_save(data)
                self.assertIsNone(decode_save_possession(data))
                with self.assertRaisesRegex(contract.PackageError, "compatible last match"):
                    self.extract()
        self.assertFalse(self.output.exists())

    def test_recent_and_changed_file_are_rejected_before_publication(self):
        os.utime(self.source)
        with self.assertRaisesRegex(contract.PackageError, "stable"):
            self.extract()
        self.write_save(self.data)
        original_open = Path.open

        def change_on_open(path, *args, **kwargs):
            file = original_open(path, *args, **kwargs)
            if path == self.source:
                os.utime(path, ns=(2_000_000_000, 2_000_000_000))
            return file

        with patch.object(Path, "open", change_on_open), self.assertRaisesRegex(OSError, "changed"):
            self.extract()
        self.assertFalse(self.output.exists())

    def test_each_extraction_has_identity_and_retry_of_same_attempt_is_idempotent(self):
        first_path = self.extract()
        first = pilot.verify_possession_package(first_path)
        second = pilot.verify_possession_package(self.extract())
        self.assertNotEqual(first.manifest["extraction_id"], second.manifest["extraction_id"])
        self.assertNotEqual(first.manifest["package_id"], second.manifest["package_id"])
        self.assertEqual(first.manifest["source_sha256"], second.manifest["source_sha256"])
        self.assertEqual(first.manifest["artifact_files"], second.manifest["artifact_files"])
        self.assertEqual(first.records, second.records)
        self.assertEqual(self.republish(first), first_path)

    def republish(self, package, records=None):
        allocated = {"package_version", "package_schema_version", "package_id", "status", "record_count", "artifact_files"}
        metadata = {key: value for key, value in package.manifest.items() if key not in allocated}
        return contract.publish_package(self.output, metadata, package.records if records is None else records,
                                        check_records=pilot._validate_possession)

    def test_serialization_and_ready_failures_leave_no_visible_result_and_allow_retry(self):
        first = pilot.verify_possession_package(self.extract())
        ready = self.output / "ready"
        before = set(ready.iterdir())
        original_write = contract._write_file

        def fail_ready(path, payload):
            if path.name == "READY":
                self.assertEqual(set(ready.iterdir()), before)
                self.assertEqual({item.name for item in path.parent.iterdir()}, {"manifest.json", "possession.jsonl"})
                raise OSError("READY write failed")
            original_write(path, payload)

        with self.assertRaisesRegex(contract.PackageError, "serialized"):
            self.republish(first, [first.records[0], {"value": object()}])
        with patch.object(contract, "_write_file", fail_ready), self.assertRaisesRegex(OSError, "READY write failed"):
            self.extract()
        self.assertEqual(set(ready.iterdir()), before)
        self.assertEqual(list(self.output.glob(".staging-*")), [])
        self.assertTrue((self.extract() / "READY").is_file())

    def tamper(self, package, *, fields=None, artifact_bytes=None, artifact_digest=None):
        manifest = json.loads((package / "manifest.json").read_bytes())
        if artifact_bytes is not None:
            (package / "possession.jsonl").write_bytes(artifact_bytes)
            manifest["artifact_files"][0].update(size_bytes=len(artifact_bytes), sha256=hashlib.sha256(artifact_bytes).hexdigest())
        if artifact_digest is not None:
            manifest["artifact_files"][0]["sha256"] = artifact_digest
        if fields is not None:
            fields(manifest)
        manifest.pop("package_id", None)
        identity = hashlib.sha256(encode(manifest)).hexdigest()
        manifest["package_id"] = identity
        content = encode(manifest)
        (package / "manifest.json").write_bytes(content)
        (package / "READY").write_bytes((hashlib.sha256(content).hexdigest() + "\n").encode("ascii"))
        return package.rename(package.parent / identity) if package.name != identity else package

    def test_manifest_and_marker_are_required(self):
        package = self.extract()
        (package / "READY").unlink()
        with self.assertRaisesRegex(contract.PackageError, "Incomplete"):
            pilot.verify_possession_package(package)
        malformed = self.extract()
        (malformed / "manifest.json").write_bytes(b"{broken")
        with self.assertRaisesRegex(contract.PackageError, "Malformed manifest"):
            pilot.verify_possession_package(malformed)
        invalid = self.extract()
        (invalid / "READY").write_bytes(b"0" * 64 + b"\n")
        with self.assertRaisesRegex(contract.PackageError, "READY"):
            pilot.verify_possession_package(invalid)

    def test_rejects_missing_fields_unsupported_versions_and_unsafe_names(self):
        for mutation, expected in (
            (lambda m: m.pop("source_sha256"), "missing manifest"),
            (lambda m: m.update(package_schema_version=2), "Unsupported package_schema_version"),
            (lambda m: m.update(record_schema_version=2), "Unsupported possession record schema"),
            (lambda m: m["artifact_files"][0].update(name="../outside.jsonl"), "artifact name"),
        ):
            with self.subTest(expected=expected):
                package = self.tamper(self.extract(), fields=mutation)
                with self.assertRaisesRegex(contract.PackageError, expected):
                    pilot.verify_possession_package(package)

    def test_rejects_invalid_hash_malformed_jsonl_wrong_count_and_semantic_damage(self):
        package = self.tamper(self.extract(), artifact_digest="0" * 64)
        with self.assertRaisesRegex(contract.PackageError, "SHA-256"):
            pilot.verify_possession_package(package)
        malformed = self.tamper(self.extract(), artifact_bytes=b'{"invalid":\n')
        with self.assertRaisesRegex(contract.PackageError, "Malformed JSONL"):
            pilot.verify_possession_package(malformed)
        package = self.extract()
        only_one = (package / "possession.jsonl").read_bytes().splitlines(keepends=True)[0]
        with self.assertRaisesRegex(contract.PackageError, "record count"):
            pilot.verify_possession_package(self.tamper(package, artifact_bytes=only_one))
        semantic = self.extract()
        records = pilot.verify_possession_package(semantic).records
        records[0]["value"] += 3
        with self.assertRaisesRegex(contract.PackageError, "total"):
            pilot.verify_possession_package(self.tamper(semantic, artifact_bytes=b"".join(map(encode, records))))

    def test_cli_extract_and_verify_run_without_sqlite_or_atlas_database(self):
        repo = Path(__file__).resolve().parents[1]
        script = repo / "scripts" / "extract_fc26_possession.py"

        def run(*args):
            # A fresh interpreter rejects even importing the legacy persistence stack.
            gate = """
import runpy, sys
from importlib.abc import MetaPathFinder
class DenyDatabase(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in ('sqlite3', '_sqlite3', 'atlas.db', 'atlas.fc26_save_possession', 'atlas.watcher'):
            raise AssertionError(f'Forbidden import: {fullname}')
sys.meta_path.insert(0, DenyDatabase())
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
            return subprocess.run([sys.executable, "-c", gate, str(script), *map(str, args)],
                                  cwd=self.root, capture_output=True, text=True, check=True)

        output = json.loads(run("extract", self.source, "--output-root", self.output).stdout)
        self.assertEqual(json.loads(run("verify", output["path"]).stdout), output)
        self.assertEqual(set(self.root.rglob("*.*")), {
            Path(output["path"]) / "manifest.json", Path(output["path"]) / "possession.jsonl",
        })
        self.assertEqual(self.source.read_bytes(), self.data)
