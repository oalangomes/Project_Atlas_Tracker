"""Automatic recovery regression. Private fixtures are read only with explicit paths."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas.fc26_recovery_facts import InsufficientEvidence, extract_blocks
from atlas.fc26_save_cohort_reader import FC26SaveCohortReader
from atlas.fc26_save_writer import admit_save_writer, read_save_writer
from atlas.manifest import SnapshotContract, SnapshotValidator
from atlas.match_recovery import _derived, _rating, _roles
from atlas.ingestion_journal import digest_journal, encode_journal
from atlas.match_recovery_import import _import_archive, _publish_matchstats, _read_archive, recovery_document
from atlas.match_stats import (
    MATCHSTATS_PLAYER_COLUMNS, MATCHSTATS_TEAM_COLUMNS, detailed_match, detailed_player_matches,
    normalize_recovered_stats,
)
from atlas.match_stats_importer import MatchStatsImporter
from atlas.watcher import HotFolderWatcher
from scripts.atlas_cycle6_hybrid import HybridImporter, install_database
from scripts.atlas_cycle9_authority import Authority


class RecoveryRules(unittest.TestCase):
    def test_legacy_values_normalize_without_overriding_matchstats(self):
        stats = dict(passes_total=99, passes=0, game_rating_inferred=6.7,
                     crosses_completed=3, expected_assists=0, expected_assists_inferred=True,
                     dribbles_total=6, shots_off_target=2, xg=1.5, tackles_won=2,
                     inferred_fields=["expected_assists"])
        normalize_recovered_stats(stats)
        self.assertEqual(stats["passes"], 0)
        self.assertEqual(stats["crosses_delivered"], 3)
        self.assertEqual(stats["dribbles"], 6)
        self.assertEqual(stats["shots_off_target_derived"], 2)
        self.assertEqual(stats["game_rating"], 6.7)
        self.assertCountEqual(stats["inferred_fields"], ["game_rating", "expected_assists"])
        for key in ("game_rating_inferred", "passes_total", "crosses_completed", "dribbles_total",
                    "npk_expected_goals", "stand_tackles_won", "slide_tackles_won"):
            self.assertNotIn(key, stats)

    def test_direct_rating_beats_a_conflicting_legacy_estimate(self):
        stats = dict(game_rating=7.4, game_rating_inferred=7.1)
        normalize_recovered_stats(stats)
        self.assertEqual(stats, dict(game_rating=7.4, inferred_fields=[]))

    def test_offside_receiver_can_have_perfect_passing_and_xa_needs_explicit_zero(self):
        base = dict(passes_total=6, passes_completed=6, passes_intercepted=0, shots_total=0, offsides=1)
        for extra, expected, inferred in (
            (dict(player_id=1, key_passes=0), 0.0, True),
            (dict(player_id=1, key_passes=1), None, False),
            (dict(player_id=1), None, False),
            (dict(key_passes=0), None, False),
            (dict(player_id=1, key_passes=0, expected_assists=0.4), 0.4, False),
        ):
            stats = dict(base, inferred_fields=[], **extra)
            _derived(stats)
            self.assertEqual(stats["passes_other"], 0)
            self.assertNotIn("offside_passes", stats)
            self.assertEqual(stats.get("expected_assists"), expected)
            self.assertEqual("expected_assists" in stats["inferred_fields"], inferred)
            self.assertNotIn("expected_assists_inferred", stats)

    def test_ratings_use_decimal_and_prefer_direct(self):
        before = {"appearances": 4, "average_rating": 5.97}
        after = {"appearances": 5, "average_rating": 6.1, "competition_object_id": 824,
                 "represented_team_ea_id": 1951}
        for direct, expected in ((None, 6.62), (6.5, 6.5)):
            stats = {"inferred_fields": []}
            _rating(stats, direct, before, after, [182, 183])
            self.assertEqual(stats["game_rating"], expected)
            self.assertNotIn("game_rating_inferred", stats)
            self.assertEqual("game_rating" in stats["inferred_fields"], direct is None)
        for old in ({}, {"average_rating": 9.9}):
            stats = {}
            _rating(stats, None, old, after, [1, 2])
            self.assertIsNone(stats["game_rating"])
        stats = {}
        _rating(stats, None, {}, dict(after, appearances=1), [1, 2])
        self.assertEqual(stats["game_rating"], 6.1)
        self.assertNotIn("game_rating", stats.get("inferred_fields", []))

    def test_different_positions_do_not_invent_substitution_pair(self):
        players = [dict(player_id=i, mxif_slot_index=i, player_fact_raw=10 if i == 11 else 0,
                        minutes_played=90 if i < 10 else 46, actual_position="ST" if i == 10 else "LW",
                        inferred_fields=[]) for i in range(12)]
        _roles(players, False)
        self.assertIn("role", players[-1]["inferred_fields"])
        self.assertNotIn("replaced_player_id", players[-1])

    def test_portable_document_checks_blocks_and_marks_inferences_without_private_data(self):
        blocks = {k: k.encode() for k in ("mxif", "mflp", "mham")}
        match = SimpleNamespace(mxif_sha256=sha256(blocks["mxif"]).hexdigest(),
                                participation=SimpleNamespace(block_hash=sha256(blocks["mflp"]).hexdigest()))
        hashes = ["a" * 64, "b" * 64]
        payload = dict(fixtureKey="fixture", snapshotHashes=hashes, participants=[
            dict(inferred_fields=["game_rating", "expected_assists"]),
            dict(inferred_fields=[])])
        document = recovery_document(payload, match, blocks, "c" * 64)
        self.assertEqual(document["validation"]["ratingsInferred"], 1)
        self.assertEqual(document["validation"]["expectedAssistsInferred"], 1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "FC26_Recovery_test.json"
            path.write_bytes(encode_journal(document))
            self.assertEqual(_read_archive(path), (blocks, "c" * 64, ("fixture", hashes), document))
            document.pop("checksum")
            document["rawBlocksHex"]["fc26-mxif-v1"] = "01"
            document["checksum"] = digest_journal(document)
            path.write_bytes(encode_journal(document))
            with self.assertRaisesRegex(InsufficientEvidence, "source integrity"):
                _read_archive(path)

    def test_wide_files_use_matchstats_columns_and_distinguish_missing_from_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "FC26_MatchStats_test_partial"
            _publish_matchstats(target, {
                "participants": [dict(player_id=10, team_index=0, game_rating=7.5, expected_assists=0,
                                      inferred_fields=["game_rating", "expected_assists", "role"])],
                "teams": [dict(team_index=0, interceptions=11), dict(team_index=1, interceptions=13)],
            })
            self.assertFalse((target / "MATCH_READY").exists())
            with (target / "16_match_participants_wide.csv").open(encoding="utf-8-sig") as stream:
                row, = csv.DictReader(stream)
                self.assertEqual(row["game_rating"], "7.5")
                self.assertEqual(row["expected_assists"], "0")
                self.assertEqual(row["inferred_fields"], "game_rating|expected_assists")
                self.assertEqual(row["passes_under_pressure"], "")
                self.assertNotIn("game_rating_inferred", row)
            with (target / "18_match_teams_wide.csv").open(encoding="utf-8-sig") as stream:
                self.assertEqual([t["interceptions"] for t in csv.DictReader(stream)], ["11", "13"])
            with (target / "20_match_export_summary.csv").open(encoding="utf-8-sig") as stream:
                summary, = csv.DictReader(stream)
                self.assertEqual(summary["status"], "partial_save_recovery")

    def test_corrupt_archive_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "FC26_Recovery_bad.json"
            path.write_text(json.dumps(dict(complete=False, format="atlas_match_recovery_v1",
                                            status="partial_save_recovery", checksum="wrong")))
            with self.assertRaises(InsufficientEvidence):
                _read_archive(path)
        with self.assertRaises(InsufficientEvidence):
            extract_blocks(b"FBCHUNKS")


def _complete_control(ready, players):
    """Synthetic complete capture with deliberately different ratings."""
    folder = ready / "FC26_MatchStats_control"
    folder.mkdir(parents=True)
    files = {
        "16_match_participants_wide.csv": [
            dict(player_id=p["playerEaId"], team_index=p["teamIndex"], minutes_played=p["stats"]["minutes_played"],
                 game_rating=8.5) for p in players],
        "18_match_teams_wide.csv": [dict(team_index=i, goals_derived=g) for i, g in enumerate((2, 0))],
        "20_match_export_summary.csv": [dict(status="complete_participant_export", participants=len(players), teams=2)],
    }
    for name, rows in files.items():
        with (folder / name).open("w", newline="", encoding="utf8") as dest:
            writer = csv.DictWriter(dest, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (folder / "MATCH_READY").touch()


@unittest.skipUnless(os.environ.get("ATLAS_OXFORD_EXPORT_ROOT"), "Private Oxford exports not supplied")
class OxfordRecovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lab = Path(temp.name).resolve()
        self.root = Path(os.environ["ATLAS_OXFORD_EXPORT_ROOT"])
        self.snapshots = self.root / "Snapshots" / "imported" / "1"
        self.archive = next((self.root / "MatchStats" / "imported").glob("*468431_partial"))
        sources = next(self.snapshots.glob("*468431_partial")) / "snapshot_sources.json"
        self.sources = json.loads(sources.read_bytes())
        original = json.loads((self.archive / "atlas_export_104.json").read_bytes())
        self.stats = {r["player_ea_id"]: r["stats_json"] for r in original["match_player_detailed_stats"]}

    def _workspace(self, name, live=False):
        base = self.lab / name
        base.mkdir()
        db_path = base / "test.sqlite3"
        install_database(db_path)
        authority = Authority(base)
        authority.initialize(db_path, representation="H", workspace_id=name)
        db = authority.database()
        admit_save_writer(db)
        contract = Path(__file__).resolve().parents[1] / "schemas" / "FC26_CareerTracker_Snapshot_Contract_v1.2.0.json"
        importer = HybridImporter(db, SnapshotValidator(SnapshotContract(contract)))
        for source in self.sources["sourceSnapshots"]:
            result = importer.import_folder(self.snapshots / source["folder"], move_after=False)
            self.assertEqual(result.status, "imported")
        for path in ("saves", "packages", "journal"):
            (base / path).mkdir()
        if live:
            save = Path(os.environ["ATLAS_OXFORD_SAVE"])
            shutil.copy2(save, base / "saves" / save.name)
        reader = FC26SaveCohortReader(db, base / "saves", base / "packages", base / "journal",
                                      workspace=name, career_id=1, read_owner=read_save_writer)
        return HotFolderWatcher(importer, scan_guard=db.write_guard, save_reader=reader,
                                match_stats_importer=MatchStatsImporter(db))

    def _scan(self, watcher):
        root = watcher.save_reader.root.parent / "Snapshots"
        with patch("atlas.watcher.read_snapshot_root", return_value=root), \
                patch("atlas.match_stats_importer.read_snapshot_root", return_value=root):
            watcher.scan_once(strict_save=True)

    def _verify(self, watcher):
        with watcher.importer.database.connect() as conn:
            self.assertIsNone(conn.execute("PRAGMA foreign_key_check").fetchone())
            export, = conn.execute("SELECT * FROM match_stat_exports").fetchall()
            fixture, snapshot = export["fixture_id"], export["snapshot_id"]
            self.assertIsNone(detailed_match(conn, fixture, career_id=1))
            detail = detailed_match(conn, fixture, career_id=1, include_partial_recovery=True)
            self.assertTrue(detail["partialRecovery"])
            self.assertEqual(len(detail["players"]), 28)
            for table in ("match_player_detailed_stats", "match_team_detailed_stats"):
                for row in conn.execute("SELECT * FROM " + table):
                    stored = json.loads(row["stats_json"])
                    columns = MATCHSTATS_PLAYER_COLUMNS if "player_id" in stored else MATCHSTATS_TEAM_COLUMNS
                    self.assertFalse(set(columns) - stored.keys())
                    self.assertIsNone(stored["possession_lost"])
                    self.assertIsNone(stored["passes_under_pressure"])
                    self.assertFalse({"stats", "derived", "passes_total", "shots_total", "game_rating_inferred",
                                      "dribbles_total", "rating_is_inferred"} & stored.keys())
                    self.assertFalse(any(k.endswith("_inferred") for k in stored))
                    self.assertTrue(all(stored[k] is not None for k in stored["inferred_fields"]))
                    self.assertEqual(stored["passes"], stored["passes_completed"] + stored["passes_incomplete_derived"])
                    if "player_id" in stored:
                        self.assertEqual(row["expected_assists"], stored.get("expected_assists"))
                        self.assertEqual(row["game_rating"], stored["game_rating"])
            self.assertEqual(sum("game_rating" in p["stats"]["inferred_fields"] for p in detail["players"]), 11)
            self.assertEqual([t["stats"]["interceptions"] for t in detail["teams"]], [11, 13])
            self.assertEqual([t["stats"]["dribbles_completed"] for t in detail["teams"]], [142, 88])
            for key, expected in (("offsides", [0, 0]), ("offsides_caused", [0, 0]),
                                  ("shots_against", [3, 8]), ("tackles_won", [3, 4]),
                                  ("beaten_by_opponent", [15, 2])):
                self.assertEqual([t["stats"][key] for t in detail["teams"]], expected)
            self.assertTrue(all(t["stats"].get("expected_assists") is None for t in detail["teams"]))
            self.assertEqual([tuple(r) for r in conn.execute(
                "SELECT team_index,count(*),count(expected_assists),sum(expected_assists) "
                "FROM match_player_detailed_stats GROUP BY team_index ORDER BY team_index")],
                [(0, 16, 12, 0.0), (1, 12, 9, 0.0)])
            for p in detail["players"]:
                pid, stats = p["playerEaId"], p["stats"]
                history, = [m for m in detailed_player_matches(conn, 1, pid, profile_snapshot_id=snapshot)
                            if m["fixtureId"] == fixture]
                self.assertTrue(history["partialRecovery"])
                for key in ("game_rating", "minutes_played", "shots", "passes",
                            "actual_position", "dribbles_completed", "passes_intercepted", "saves", "role", "xg"):
                    self.assertEqual(stats.get(key), self.stats[pid].get(key), (pid, key))
                    self.assertEqual(history["stats"].get(key), stats.get(key))
                for key in ("offsides", "beaten_by_opponent", "expected_assists",
                            "expected_assists_provenance", "shots_against", "inferred_fields"):
                    self.assertEqual(history["stats"].get(key), stats.get(key))
                for key in ("passes_offside", "offside_passes", "duels_lost", "possession_lost", "passes_under_pressure"):
                    self.assertIsNone(stats.get(key))
                if stats["key_passes"] == 0:
                    self.assertEqual(stats["expected_assists"], 0.0)
                    self.assertNotIn("expected_assists_inferred", stats)
                    self.assertEqual(stats["expected_assists_provenance"], "inferred_zero_from_zero_key_passes")
                    self.assertIn("expected_assists", stats["inferred_fields"])
                else:
                    self.assertIsNone(stats.get("expected_assists"))
                    self.assertNotIn("expected_assists", stats["inferred_fields"])
                if stats["actual_position"] == "GK":
                    self.assertEqual(stats["shots_against"], [3, 8][p["teamIndex"]])
                    self.assertIn("shots_against", stats["inferred_fields"])
                self.assertIsNone(stats.get("interceptions"))
                self.assertIsNone(stats.get("interceptions_per90"))
                if "game_rating" in stats["inferred_fields"]:
                    self.assertTrue(stats["game_rating_inference"]["estimated"])
                    self.assertIn("game_rating", stats["inferred_fields"])
            return fixture, detail

    @unittest.skipUnless(os.environ.get("ATLAS_OXFORD_SAVE"), "Original Oxford save not supplied")
    def test_live_replay_and_late_complete(self):
        live = self._workspace("live", live=True)
        with patch("atlas.match_recovery_import._import_archive", side_effect=OSError("interrupted after export")):
            self._scan(live)
        ready_live = self.lab / "live/MatchStats/ready"
        staged, = ready_live.glob("FC26_MatchStats_*_partial")
        self.assertFalse((staged / "MATCH_READY").exists())
        players_csv = staged / "16_match_participants_wide.csv"
        original_csv = players_csv.read_bytes()
        players_csv.write_bytes(original_csv.replace(b"game_rating", b"invalid_rating", 1))
        self._scan(live)
        with live.importer.database.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM match_stat_exports").fetchone()[0], 0)
        self.assertTrue(staged.is_dir())
        players_csv.write_bytes(original_csv)
        # The next scan can import the queued package without the original save.
        for save in live.save_reader.root.glob("CmMgr*"):
            save.unlink()
        self._scan(live)
        self._scan(live)
        self.assertFalse(staged.exists())
        fixture, detail = self._verify(live)
        with live.importer.database.connect() as conn:
            path, = conn.execute("SELECT source_path FROM match_stat_exports").fetchone()
        self.assertEqual(Path(path), staged / "source_recovery.json")
        archive, = (self.lab / "live/MatchStats/imported").glob("FC26_Recovery_*.json")
        replay = self._workspace("replay")
        ready = self.lab / "replay/MatchStats/ready"
        ready.mkdir(parents=True)
        _, _, _, modified = _read_archive(archive)
        modified["snapshotHashes"].reverse()
        del modified["checksum"]
        modified["checksum"] = digest_journal(modified)
        wrong = self.lab / "wrong.json"
        wrong.write_bytes(encode_journal(modified))
        with self.assertRaisesRegex(InsufficientEvidence, "wrong career or snapshots"):
            _import_archive(replay.save_reader, wrong)
        _, _, _, modified = _read_archive(archive)
        changed = next(p for p in modified["participants"] if "game_rating" in p["inferred_fields"])
        changed["game_rating"] += 0.1
        del modified["checksum"]
        modified["checksum"] = digest_journal(modified)
        wrong.write_bytes(encode_journal(modified))
        with self.assertRaisesRegex(InsufficientEvidence, "fields disagree"):
            _import_archive(replay.save_reader, wrong)
        with replay.importer.database.connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM fc26_save_possession").fetchone()[0], 0)
        folder, = archive.parent.glob("FC26_MatchStats_*_partial")
        self.assertEqual(archive.read_bytes(), (folder / "source_recovery.json").read_bytes())
        with (folder / "16_match_participants_wide.csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 28)
            self.assertEqual(sum("game_rating" in r["inferred_fields"] for r in rows), 11)
            self.assertTrue(all(r["player_name"] and r["snapshot_id"] for r in rows))
            by_id = {p["playerEaId"]: p["stats"] for p in detail["players"]}
            for row in rows:
                stats = by_id[int(row["player_id"])]
                for key in filter(None, row["inferred_fields"].split("|")):
                    self.assertEqual(float(row[key]), stats[key])
            self.assertEqual(sum(r["expected_assists"] == "0.0" for r in rows), 21)
            self.assertEqual(sum(r["expected_assists"] == "" for r in rows), 7)
        shutil.copytree(folder, ready / folder.name)
        self._scan(replay)
        _, restored = self._verify(replay)
        self.assertEqual(restored["players"], detail["players"])
        self.assertEqual(restored["teams"], detail["teams"])
        _complete_control(self.lab / "live/MatchStats/ready", detail["players"])
        self._scan(live)
        self._scan(live)
        with live.importer.database.connect() as conn:
            active = detailed_match(conn, fixture, career_id=1, include_partial_recovery=True)
            self.assertFalse(active["partialRecovery"])
            self.assertEqual(active["players"][0]["stats"]["game_rating"], 8.5)
            records = conn.execute("SELECT id,superseded_by_export_id FROM match_stat_exports ORDER BY id").fetchall()
            self.assertEqual([tuple(r) for r in records], [(detail["exportId"], active["exportId"]),
                                                          (active["exportId"], None)])

    def test_portable_archive_without_save(self):
        watcher = self._workspace("portable")
        manifest = json.loads((self.archive / "archive_manifest.json").read_bytes())
        filename = manifest["recoveryDetails"]["portableArchive"]
        self.assertEqual(Path(filename).name, filename)
        archive = self.archive.parent / filename
        self.assertEqual(filename, "FC26_Recovery_" + sha256(archive.read_bytes()).hexdigest() + ".json")
        ready = self.lab / "portable/MatchStats/ready"
        ready.mkdir(parents=True)
        shutil.copy2(archive, ready / filename)
        self.assertFalse(list(watcher.save_reader.root.iterdir()))
        self._scan(watcher)
        self._scan(watcher)
        _, detail = self._verify(watcher)
        expected = {p["player_id"]: p for p in json.loads(archive.read_bytes())["participants"]}
        self.assertEqual(len(expected), 28)
        for player in detail["players"]:
            saved = expected[player["playerEaId"]]
            stats = player["stats"]
            self.assertCountEqual(stats["inferred_fields"], saved["inferred_fields"])
            for key in saved["inferred_fields"]:
                self.assertEqual(stats[key], saved[key], (player["playerEaId"], key))

    def test_legacy_archive(self):
        watcher = self._workspace("legacy")
        shutil.copytree(self.archive, self.lab / "legacy/MatchStats/ready" / self.archive.name)
        self._scan(watcher)
        self._verify(watcher)

    @unittest.skipUnless(os.environ.get("ATLAS_OXFORD_SAVE"), "Original Oxford save not supplied")
    def test_complete_arrives_with_save_and_archive(self):
        watcher = self._workspace("complete", live=True)
        ready = self.lab / "complete/MatchStats/ready"
        with patch("atlas.match_recovery_import._import_archive", side_effect=OSError("awaiting complete capture")):
            self._scan(watcher)
        queued, = ready.glob("FC26_MatchStats_*_partial")
        players = [{"playerEaId": pid, "teamIndex": stats["team_index"], "stats": stats}
                   for pid, stats in self.stats.items()]
        _complete_control(ready, players)
        shutil.copytree(self.archive, ready / self.archive.name)
        self._scan(watcher)
        self._scan(watcher)
        with watcher.importer.database.connect() as conn:
            export, = conn.execute("SELECT * FROM match_stat_exports").fetchall()
            self.assertEqual(export["export_status"], "complete_participant_export")
            self.assertEqual(export["linkage_status"], "linked")
            self.assertFalse(list((ready.parent / "imported").glob("FC26_Recovery_*.json")))
        self.assertFalse(queued.exists())
        self.assertTrue((ready.parent / "imported/replayed" / queued.name).is_dir())
