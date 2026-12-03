import csv
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.exporter_inventory import EXPORTERS, inventory


ROOT = Path(__file__).resolve().parents[1]


class ExporterInventoryTests(unittest.TestCase):
    def test_repository_headers_constants_and_embedded_engines_agree(self):
        result = inventory(ROOT)
        self.assertTrue(result["sourceMetadataConsistent"])
        self.assertEqual(result["runtime"]["validation"], "not_validated")
        for item in result["exporters"].values():
            self.assertIsNone(item["installedBytesMatch"])

    def test_detects_byte_drift_missing_copy_and_preserves_files(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            for name, _ in EXPORTERS.values():
                shutil.copyfile(ROOT / "exporter" / name, target / name)
            self.assertTrue(all(e["installedBytesMatch"] for e in inventory(ROOT, target)["exporters"].values()))
            auto = target / EXPORTERS["autoCapture"][0]
            auto.write_bytes(auto.read_bytes() + b"\nerror('inventory must not execute this file')\n")
            (target / EXPORTERS["snapshot"][0]).unlink()
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in target.iterdir()}
            result = inventory(ROOT, target)
            self.assertFalse(result["exporters"]["autoCapture"]["installedBytesMatch"])
            self.assertTrue(result["exporters"]["autoCapture"]["installed"]["metadataConsistent"])
            self.assertFalse(result["exporters"]["snapshot"]["installed"]["exists"])
            self.assertFalse(result["exporters"]["snapshot"]["installedBytesMatch"])
            self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in target.iterdir()})

    def test_logs_are_historical_even_when_versions_match(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "monitor.csv"
            with log.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["real_timestamp", "event", "details"])
                writer.writerow(["2026-12-01 10:44:43", "monitor_started",
                                 "handler_id=6; version=1.1.9; embedded_exporter=1.1.0; embedded_matchstats=1.1.2"])
                writer.writerow(["2026-12-02 12:00:00", "matchstats_armed", "version=ignore"])
            result = inventory(ROOT, monitor_log=log)
            self.assertEqual(result["runtime"]["lastMonitorStart"], {
                "timestamp": "2026-12-01 10:44:43", "versions": {
                    "version": "1.1.9", "embedded_exporter": "1.1.0", "embedded_matchstats": "1.1.2"},
                "scope": "historical_log_only"})
            self.assertEqual(result["runtime"]["validation"], "not_validated")

    def test_legacy_log_bytes_are_reported_without_preventing_version_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "mixed.csv"
            log.write_bytes(b'real_timestamp,event,details\r\n'
                            b'2026-12-01,unrelated,legacy_\x90\r\n'
                            b'2026-12-02,monitor_started,version=1.1.10; embedded_exporter=1.1.1; embedded_matchstats=1.1.2\r\n')
            before = log.read_bytes()
            result = inventory(ROOT, monitor_log=log)
            self.assertEqual(result["runtime"]["logReplacementCharacters"], 1)
            self.assertEqual(result["runtime"]["lastMonitorStart"]["versions"]["version"], "1.1.10")
            self.assertEqual(result["runtime"]["validation"], "not_validated")
            self.assertEqual(log.read_bytes(), before)

    def test_missing_install_directory_is_not_reported_as_valid(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                inventory(ROOT, Path(temp) / "missing")


if __name__ == "__main__":
    unittest.main()
