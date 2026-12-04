from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from atlas.management_inventory import management_inventory, management_inventory_markdown, saved_management_layout


def sample_database(conn):
    conn.executescript("""
        CREATE TABLE snapshots(id INTEGER PRIMARY KEY,career_id INTEGER,season_index INTEGER,
            career_date TEXT,import_sequence INTEGER,managed_team_ea_id INTEGER);
        INSERT INTO snapshots VALUES(40,1,1,'2025-07-01',1,100),(3,1,2,'2026-07-01',2,100),
            (20,2,1,'2025-07-01',1,200);
        CREATE TABLE roster_states(snapshot_id INTEGER,player_ea_id INTEGER,team_ea_id INTEGER,injury INTEGER);
        INSERT INTO roster_states VALUES(40,1,100,NULL),(40,2,100,0),(40,3,100,7),
            (40,4,200,9),(3,1,100,99),(20,1,200,88);
        CREATE TABLE youth_player_states(snapshot_id INTEGER,player_ea_id INTEGER,overall INTEGER,potential INTEGER);
        INSERT INTO youth_player_states VALUES(40,9,0,NULL),(40,10,60,80),(3,9,65,85),(20,11,70,90);
        CREATE TABLE fc26_save_career_setup(snapshot_id INTEGER,source_fixture_id INTEGER,payload_sha256 TEXT,payload_json TEXT);
        INSERT INTO fc26_save_career_setup VALUES(40,1,'hash','{"tactics":[{"name":"A","presets":[]}]}');
        CREATE TABLE fc26_save_career_feed(snapshot_id INTEGER,source_fixture_id INTEGER,feed_sha256 TEXT,records_json TEXT);
        INSERT INTO fc26_save_career_feed VALUES(40,1,'feed','[{"category":"news","key":"CM_News_x","count":2}]'),
            (3,2,'future','[{"category":"chat","key":"CM_Chat_x","count":9}]');
    """)


def save_bytes(*, duplicate_field=False, invalid_width=False, count=1):
    def table(fields, records):
        body = bytearray(36 + len(fields) * 16 + 4 * records)
        body[4:8] = (4).to_bytes(4, 'little')
        body[18:20] = records.to_bytes(2, 'little')
        body[24] = len(fields)
        for index, (name, bit, width) in enumerate(fields):
            offset = 36 + index * 16
            body[offset:offset + 4] = (3).to_bytes(4, 'little')
            body[offset + 4:offset + 8] = bit.to_bytes(4, 'little')
            body[offset + 8:offset + 12] = name
            body[offset + 12:offset + 16] = width.to_bytes(4, 'little')
        return body
    fields = [(b'ykFq', 0, 33 if invalid_width else 19)]
    if duplicate_field:
        fields.append((b'ykFq', 19, 1))
    tables = [(b'mPrV', table([(b'NTyS', 0, 18)], 1)),
              (b'fvtG', table([(b'ykFq', 0, 19)], 0)),
              (b'zgrE', table(fields, count)), (b'gllz', table([(b'ykFq', 0, 19)], 0))]
    start = 28 + 8 * len(tables)
    data = bytearray(start)
    data[:8] = b'DB\0\x08\0\0\0\0'
    data[16:20] = len(tables).to_bytes(4, 'little')
    for index, (name, body) in enumerate(tables):
        offset = 24 + index * 8
        data[offset:offset + 4] = name
        data[offset + 4:offset + 8] = (len(data) - start).to_bytes(4, 'little')
        data.extend(body)
    data[8:12] = len(data).to_bytes(4, 'little')
    return b'FBCHUNKS' + bytes(data)


class ManagementInventoryTests(unittest.TestCase):
    def test_exact_snapshot_roster_scope_and_null_zero_remain_distinct(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            before = conn.total_changes
            result = management_inventory(conn, 1, 40)
            self.assertEqual(result['blocks']['injuries']['codeDistribution'], [
                {'rawCode': None, 'rows': 1}, {'rawCode': 0, 'rows': 1}, {'rawCode': 7, 'rows': 1}])
            self.assertEqual(result['blocks']['injuries']['observedRosterRows'], 3)
            self.assertEqual(result['blocks']['academy']['registeredRows'], 2)
            self.assertEqual(result['blocks']['academy']['withOverall'], 2)
            self.assertEqual(result['blocks']['academy']['withPotential'], 1)
            self.assertEqual(result['blocks']['managerHistory']['state'], 'not_imported')
            self.assertEqual(result['blocks']['precontracts']['state'], 'not_imported')
            self.assertEqual(conn.total_changes, before)
            self.assertIsNone(conn.row_factory)
            self.assertFalse(conn.in_transaction)

    def test_tactics_exact_cut_and_feed_as_of_policy_are_reused(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            early = management_inventory(conn, 1, 40)['blocks']
            self.assertEqual(early['tactics']['source']['snapshotId'], 40)
            self.assertEqual(early['feed']['countsByCategory'], {'news': 2})
            # Snapshot ID order differs from import_sequence and crosses a season.
            conn.execute('DELETE FROM fc26_save_career_feed WHERE snapshot_id=3')
            later = management_inventory(conn, 1, 3)['blocks']
            self.assertEqual(later['tactics']['state'], 'no_rows')
            self.assertEqual(later['feed']['source']['observedSnapshotId'], 40)
            self.assertEqual(management_inventory(conn, 2, 20)['blocks']['feed']['state'], 'no_rows')

    def test_caller_transaction_factory_and_errors_preserve_state(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            conn.row_factory = sqlite3.Row
            conn.execute("UPDATE snapshots SET career_date='2025-07-02' WHERE id=40")
            before = conn.total_changes
            with self.assertRaisesRegex(ValueError, 'selected career'):
                management_inventory(conn, 2, 40)
            self.assertIs(conn.row_factory, sqlite3.Row)
            self.assertTrue(conn.in_transaction)
            self.assertEqual(conn.total_changes, before)
            self.assertEqual(conn.execute('SELECT career_date FROM snapshots WHERE id=40').fetchone()['career_date'], '2025-07-02')
            conn.rollback()
            self.assertEqual(conn.execute('SELECT career_date FROM snapshots WHERE id=40').fetchone()['career_date'], '2025-07-01')

    def test_missing_schema_empty_rows_and_invalid_payload_have_different_states(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            conn.execute("UPDATE fc26_save_career_setup SET payload_json='[]'")
            conn.execute("UPDATE fc26_save_career_feed SET records_json='null'")
            blocks = management_inventory(conn, 1, 40)['blocks']
            self.assertEqual(blocks['tactics']['state'], 'invalid_persisted_payload')
            self.assertEqual(blocks['feed']['state'], 'invalid_persisted_payload')
            conn.execute('DROP TABLE roster_states')
            conn.execute('DELETE FROM youth_player_states')
            blocks = management_inventory(conn, 1, 40)['blocks']
            self.assertEqual(blocks['injuries']['state'], 'missing_schema')
            self.assertEqual(blocks['academy']['state'], 'no_rows')

    def test_raw_layout_is_unbound_and_zero_records_are_not_missing_tables(self):
        result = saved_management_layout(save_bytes(count=2000))
        self.assertEqual(result['state'], 'inspected')
        self.assertIsNone(result['snapshotId'])
        self.assertEqual(result['temporalBinding'], 'unverified')
        self.assertEqual(result['blocks']['managerHistory'][0]['recordCount'], 2000)
        self.assertEqual(result['blocks']['precontracts'][0]['state'], 'empty_table')
        self.assertEqual(result['blocks']['academy'][0]['state'], 'missing_table')
        for field in result['blocks']['managerHistory'][0]['fields']:
            self.assertEqual(field['semanticState'], 'unmapped')
            self.assertIsNone(field['unit'])
            self.assertIsNone(field['identityTransform'])

    def test_invalid_and_ambiguous_layouts_do_not_publish_partial_fields(self):
        for data in (save_bytes(duplicate_field=True), save_bytes(invalid_width=True)):
            table = saved_management_layout(data)['blocks']['managerHistory'][0]
            self.assertEqual(table['state'], 'invalid_layout')
            self.assertEqual(table['fields'], [])
        data = save_bytes()
        self.assertEqual(saved_management_layout(data + data)['state'], 'ambiguous_career_directory')
        self.assertEqual(saved_management_layout(data[:-1])['state'], 'missing_or_invalid_career_directory')
        self.assertEqual(saved_management_layout(b'other')['state'], 'unsupported_save')

    def test_cli_read_only_json_markdown_and_output_protection(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/inventory_management.py'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / 'atlas.sqlite3'
            with closing(sqlite3.connect(database)) as conn:
                sample_database(conn)
            source = root / 'save'
            source.write_bytes(save_bytes())
            before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (database, source)}
            command = [sys.executable, str(script), '--database', str(database), '--career-id', '1',
                       '--snapshot-id', '40', '--save', str(source), '--output']
            output, markdown = root / 'report.json', root / 'report.md'
            run = subprocess.run(command + [str(output), '--markdown', str(markdown)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(output.read_text(encoding='utf-8'))
            self.assertEqual(report['saves'][0]['sha256'], before[source])
            self.assertEqual(markdown.read_text(encoding='utf-8'), management_inventory_markdown(report))
            for target in (database, source, Path(str(database) + '-wal')):
                rejected = subprocess.run(command + [str(target)], capture_output=True, text=True)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn('must not overwrite', rejected.stderr)
            self.assertEqual(before, {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before})


if __name__ == '__main__':
    unittest.main()
