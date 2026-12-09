from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.storage_inventory import inventory


class StorageInventoryTests(unittest.TestCase):
    def source(self, root):
        path = root / "career.sqlite3"
        conn = sqlite3.connect(path)
        self.addCleanup(conn.close)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE careers(id INTEGER PRIMARY KEY,display_name TEXT);
            CREATE TABLE snapshots(id INTEGER PRIMARY KEY,career_id INTEGER,career_date TEXT,
                                   import_sequence INTEGER,season_index INTEGER);
            INSERT INTO careers VALUES(1,'Carreira A'),(2,'Vazia');
            INSERT INTO snapshots VALUES(10,1,'2026-01-01',1,1);
        """)
        conn.execute("INSERT INTO snapshots VALUES(11,1,'2026-01-02',2,1)")
        conn.commit()
        return path, conn

    def test_committed_wal_and_empty_career_are_visible_without_source_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            path, conn = self.source(Path(temp))
            files = [path, Path(str(path) + "-wal")]
            before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
            result = inventory(path)
            self.assertEqual([c['snapshotCount'] for c in result['careers']], [2, 0])
            self.assertEqual(result['careers'][0]['lastCareerDate'], '2026-01-02')
            self.assertGreater(result['filesBefore']['walBytes'], 0)
            self.assertEqual(result['dbstat']['state'], 'not_requested')
            self.assertEqual(result['backup']['state'], 'not_supplied')
            self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in files])
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM snapshots').fetchone()[0], 2)
            conn.close()

    def test_previous_inventory_tracks_only_matching_database_and_separates_added_careers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, conn = self.source(root)
            previous = inventory(path)
            report = root / 'previous.json'
            report.write_text(json.dumps(previous))
            conn.execute("INSERT INTO snapshots VALUES(12,1,'2026-07-01',3,2)")
            conn.execute("INSERT INTO careers VALUES(3,'Nova')")
            conn.commit()
            result = inventory(path, previous_report=report)
            self.assertEqual(result['changeSincePrevious']['careerSnapshotDeltas'], {'1': 1, '2': 0})
            self.assertEqual(result['changeSincePrevious']['addedCareerIds'], ['3'])
            previous['database'] = str(root / 'other.sqlite3')
            report.write_text(json.dumps(previous))
            with self.assertRaises(ValueError):
                inventory(path, previous_report=report)
            conn.close()

    def test_recorded_backup_is_not_claimed_as_new_backup_or_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, conn = self.source(root)
            copy = root / 'backup.sqlite3'
            with closing(sqlite3.connect(copy)) as target:
                conn.backup(target)
            manifest = {'version': 'atlas-performance-copy-v1', 'source': str(path), 'database': str(copy),
                        'copySeconds': 1.25, 'sourceSizeBytes': path.stat().st_size,
                        'snapshotCount': 2, 'method': 'SQLite online backup'}
            file = root / 'manifest.json'
            file.write_text(json.dumps(manifest))
            result = inventory(path, backup_manifest=file)
            self.assertEqual(result['backup']['state'], 'recorded_manifest')
            self.assertEqual(result['backup']['copySeconds'], 1.25)
            self.assertGreater(result['backup']['copyFilesObservedNow']['mainBytes'], 0)
            manifest['source'] = str(root / 'unrelated.sqlite3')
            file.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                inventory(path, backup_manifest=file)
            conn.close()

    def test_dbstat_reports_occupied_page_slack_separately_or_explicit_unavailability(self):
        with tempfile.TemporaryDirectory() as temp:
            path, conn = self.source(Path(temp))
            result = inventory(path, dbstat=True, top=1)
            if result['dbstat']['state'] == 'available':
                self.assertEqual(len(result['dbstat']['objects']), 1)
                self.assertGreater(result['dbstat']['occupiedPageBytes'], 0)
                self.assertGreaterEqual(result['dbstat']['unusedWithinOccupiedPagesBytes'], 0)
                self.assertTrue(result['dbstat']['truncated'])
            else:
                self.assertEqual(result['dbstat']['state'], 'unavailable')
                self.assertEqual(result['dbstat']['objects'], [])
                self.assertIn('dbstat', result['dbstat']['reason'])
            self.assertEqual(result['pages']['freelistBytes'],
                             result['pages']['freelistPages'] * result['pages']['pageSize'])
            conn.close()

    def test_missing_database_is_never_created_and_top_is_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'missing.sqlite3'
            with self.assertRaises(FileNotFoundError):
                inventory(path)
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                inventory(path, top=101)

    def test_temporal_counts_and_exact_states_preserve_identity_and_null(self):
        with tempfile.TemporaryDirectory() as temp:
            path, conn = self.source(Path(temp))
            conn.executescript("""
                INSERT INTO snapshots VALUES(12,1,'2026-07-01',3,2);
                INSERT INTO snapshots VALUES(13,1,'2026-08-01',4,2);
                INSERT INTO snapshots VALUES(14,2,'2026-08-01',1,2);
                CREATE TABLE player_states(snapshot_id,entity_id,ea_player_id,display_name,team_ea_id,
                    team_name,overall,potential,primary_position,nationality_id,contract_valid_until,
                    height,weight,preferred_foot_id,raw_json,PRIMARY KEY(snapshot_id,ea_player_id));
                INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,overall,raw_json) VALUES
                    (10,1,7,NULL,'{}'), (11,1,7,0,'{}'), (12,1,7,NULL,'{}'),
                    (13,2,7,NULL,'{}'), (14,1,7,NULL,'{}');
                CREATE TABLE roster_states(snapshot_id);
                INSERT INTO roster_states VALUES(10), (12);
            """)
            result = inventory(path, observations=True, player_state_repetition=True)
            tables = result['observations']['tables']
            self.assertEqual([row['rows'] for row in tables['player_states']['seasons']], [2, 2, 1])
            self.assertEqual([row['minRowsPerSnapshot'] for row in tables['roster_states']['seasons']], [0, 0, 0])
            self.assertEqual(tables['season_stat_states']['state'], 'unavailable')
            self.assertEqual(result['playerStateRepetition']['careers'], [
                {'careerId': 1, 'observations': 4, 'uniqueStates': 3, 'rawPayloadBytes': 8, 'uniqueRawPayloadBytes': 6},
                {'careerId': 2, 'observations': 1, 'uniqueStates': 1, 'rawPayloadBytes': 2, 'uniqueRawPayloadBytes': 2},
            ])
            conn.close()


if __name__ == '__main__':
    unittest.main()
