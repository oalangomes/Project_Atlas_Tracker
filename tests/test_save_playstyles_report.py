"""Automatic save selection and report provenance, independent of snapshot time."""
import copy
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from struct import pack_into
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_player_attribute_reports import sample_database
from test_player_playstyles import binary_save
from atlas.player_attribute_reports import build_attribute_report
from atlas.player_attribute_markdown import attribute_markdown_download
from atlas.fc26_save_playstyles import read_saved_playstyles
from atlas.save_playstyles_report import SavePlayStylesReader, attach_save_playstyles, read_save_manager, snapshot_player_identity_evidence
from atlas.server_http import ApiHandler


def manager_save(*, manager='Coach One', team=10, trait=1, plus=64, birthdate=None, nationality=None):
    table = bytearray(36 + 4 * 16 + 51)
    pack_into('<I', table, 4, 51)
    pack_into('<H', table, 18, 1)
    table[24] = 4
    for i, (key, kind, bit, width) in enumerate((('HdeP', 0, 0, 128), ('rREd', 0, 128, 128),
                                               ('xnfZ', 0, 256, 128), ('NTyS', 3, 384, 18))):
        pack_into('<II4sI', table, 36 + i * 16, kind, bit, key.encode(), width)
    first, surname = manager.split(' ', 1)
    record = 36 + 4 * 16
    table[record:record + len(first.encode())] = first.encode()
    table[record + 16:record + 16 + len(surname.encode())] = surname.encode()
    table[record + 48:record + 51] = (team + 1).to_bytes(3, 'little')
    db = bytearray(36) + table
    db[:8] = b'DB\0\x08\0\0\0\0'
    pack_into('<I', db, 8, len(db))
    pack_into('<I', db, 16, 1)
    db[24:28] = b'mPrV'
    player = {'player_id': 7, 'trait1': trait, 'icontrait1': plus,
              'birthdate_raw': birthdate or 0, 'nationality_id': nationality or 0}
    return binary_save([player], include_identity=birthdate is not None or nationality is not None) + bytes(db)


class SavePlayStylesReportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.reader = SavePlayStylesReader(self.root)
        self.base_ns = time.time_ns() - 60_000_000_000

    def save(self, name='CmMgr-1', data=None, advance=0):
        path = self.root / name
        path.write_bytes(manager_save() if data is None else data)
        os.utime(path, ns=(self.base_ns + advance, self.base_ns + advance))
        return path

    def test_newest_compatible_file_ignores_other_managers_and_clubs(self):
        self.save()
        self.save('CmMgr-new', manager_save(trait=2), 1000)
        self.save('CmMgr-other-manager', manager_save(manager='Other Coach'), 2000)
        self.save('CmMgr-other-club', manager_save(team=20), 3000)
        result = self.reader.read(' COACH   One ', 10)
        self.assertEqual(result['state'], 'available')
        self.assertEqual(result['candidateCount'], 2)
        self.assertEqual(result['source']['fileName'], 'CmMgr-new')
        self.assertEqual(result['source']['identityMatch'], 'manager_and_managed_team_candidate')
        self.assertIsNone(result['source']['snapshotId'])
        self.assertIsNone(result['source']['careerDate'])
        self.assertEqual(result['players'][7]['regular']['items'], ['Chip Shot'])
        self.assertEqual(result['players'][7]['plus']['items'], ['Low Driven Shot+'])
        self.assertEqual(len(result['source']['sha256']), 64)

    def test_cache_reuses_unchanged_bytes_and_refreshes_replaced_file(self):
        path = self.save()
        with patch('atlas.save_playstyles_report.read_saved_playstyles', wraps=read_saved_playstyles) as decoder:
            first = self.reader.read('Coach One', 10)
            second = self.reader.read('Coach One', 10)
            self.assertEqual(decoder.call_count, 1)
            self.assertEqual(first['source'], second['source'])
            self.save(data=manager_save(trait=2), advance=1000)
            third = self.reader.read('Coach One', 10)
            self.assertEqual(decoder.call_count, 2)
            self.assertNotEqual(first['source']['sha256'], third['source']['sha256'])
            self.assertEqual(third['players'][7]['regular']['items'], ['Chip Shot'])
        path.unlink()
        self.assertEqual(self.reader.read('Coach One', 10)['reason'], 'no_matching_save')

    def test_ambiguous_newest_corrupt_and_inflight_files_do_not_fall_back(self):
        self.save()
        newest = self.save('CmMgr-new', manager_save().replace(b'juxV', b'bad!'), 1000)
        self.assertEqual(self.reader.read('Coach One', 10)['reason'], 'unsupported_save')
        self.save('CmMgr-tie', manager_save(), 1000)
        self.assertEqual(self.reader.read('Coach One', 10)['reason'], 'ambiguous_save')
        os.utime(newest, ns=(time.time_ns(), time.time_ns()))
        self.assertEqual(self.reader.read('Coach One', 10)['reason'], 'save_changing')

    def test_missing_identity_directory_and_incompatible_save_are_explicit(self):
        self.assertEqual(self.reader.read('', 10)['reason'], 'identity_unavailable')
        self.assertEqual(SavePlayStylesReader(self.root / 'missing').read('Coach One', 10)['reason'], 'directory_unavailable')
        self.save(data=manager_save(team=20))
        self.assertEqual(self.reader.read('Coach One', 10)['reason'], 'no_matching_save')
        self.assertIsNone(read_save_manager(b'garbage'))

    def test_save_changed_while_reading_is_not_used(self):
        path = self.save()
        real_open = Path.open
        def changed_open(file_path, *args, **kwargs):
            opened = real_open(file_path, *args, **kwargs)
            if file_path == path:
                os.utime(path, ns=(self.base_ns + 1000, self.base_ns + 1000))
            return opened
        with patch.object(Path, 'open', changed_open):
            result = self.reader.read('Coach One', 10)
        self.assertEqual(result['reason'], 'save_changing')
        self.assertEqual(result['players'], {})

    def test_save_observation_is_present_on_old_cutoffs_without_altering_history(self):
        self.save()
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            conn.execute('PRAGMA query_only=ON')
            for cutoff in (1, 3):
                report = build_attribute_report(conn, 1, 1, cutoff)
                historical = copy.deepcopy([(p['comparison'], p['months'], p['contract']) for p in report['players']])
                attach_save_playstyles(report, 'Coach One', self.reader)
                self.assertEqual(historical, [(p['comparison'], p['months'], p['contract']) for p in report['players']])
                p = next(p for p in report['players'] if p['playerEaId'] == 7)
                self.assertEqual(p['comparison']['playStyles']['regular']['current']['state'], 'absent')
                self.assertEqual(p['savePlayStyles']['regular']['items'], ['Finesse Shot'])
                if cutoff == 3:
                    missing = next(p for p in report['players'] if p['playerEaId'] == 8)
                    self.assertEqual(missing['savePlayStyles']['state'], 'player_absent')
                markdown = attribute_markdown_download(report)['content']
                self.assertIn('Low Driven Shot+', markdown)
                self.assertEqual(markdown.count('### PlayStyles e PlayStyles+'), report['playerCount'])
                for technical in ('sem vínculo temporal', 'Não capturado neste snapshot', 'CmMgr-1', 'SHA-256', 'leitura automática', 'PlayStyles dos snapshots'):
                    self.assertNotIn(technical, markdown)
                for language, title in (('pt-BR', 'PlayStyles e PlayStyles+'), ('en-GB', 'PlayStyles and PlayStyles+'), ('es-ES', 'PlayStyles y PlayStyles+')):
                    self.assertEqual(attribute_markdown_download(report, language)['content'].count('### ' + title), report['playerCount'])

    def test_http_json_and_markdown_share_save_source_and_visibility(self):
        self.save()
        database = self.root / 'report.sqlite3'
        with closing(sqlite3.connect(database)) as conn:
            sample_database(conn)
            conn.execute('CREATE TABLE careers(id INTEGER, manager_name TEXT)')
            conn.execute("INSERT INTO careers VALUES (1,'Coach One')")
            conn.commit()
        handler = ApiHandler.__new__(ApiHandler)
        handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=database),
            player_finance=None, save_playstyles_reader=self.reader))
        handler._json = Mock()
        def presentation(report):
            report['players'] = [p for p in report['players'] if p['playerEaId'] == 7]
            return report
        handler._presentation_payload = presentation
        query = {'season_index': ['1'], 'snapshot_id': ['3']}
        handler._api_get('/api/careers/1/sporting-reports/attributes', query)
        report = handler._json.call_args.args[0]
        self.assertEqual(report['savePlayStyles']['state'], 'available')
        self.assertEqual(report['playerCount'], 1)
        self.assertNotIn('players', report['savePlayStyles'])
        handler._api_get('/api/careers/1/sporting-reports/attributes', query | {'format': ['markdown']})
        download = handler._json.call_args.args[0]
        self.assertEqual(download, attribute_markdown_download(report))
        self.assertNotIn('## Young', download['content'])

    def test_recycled_slot_with_contradictory_birthdate_or_nationality_is_not_assigned(self):
        self.save(data=manager_save(birthdate=150000, nationality=54))
        with closing(sqlite3.connect(':memory:')) as conn:
            sample_database(conn)
            conn.execute("UPDATE player_states SET raw_json=json_set(raw_json,'$.birthdate_raw',140000,'$.nationality_id',54) WHERE ea_player_id=7 AND snapshot_id=3")
            report = build_attribute_report(conn, 1, 1, 3)
            identities = snapshot_player_identity_evidence(report, conn)
        attach_save_playstyles(report, 'Coach One', self.reader, identities)
        player = next(p for p in report['players'] if p['playerEaId'] == 7)
        self.assertEqual(player['savePlayStyles']['state'], 'identity_mismatch')
        self.assertEqual(player['savePlayStyles']['regular']['state'], 'absent')
        self.assertEqual(player['savePlayStyles']['regular']['items'], [])
        self.assertIn('- PlayStyles: Sem registro', attribute_markdown_download(report)['content'])
        self.assertNotIn('Finesse Shot', attribute_markdown_download(report)['content'])
        player['comparison']['playStyles']['regular']['current'] = {'state':'recorded','items':['Block']}
        self.assertIn('- PlayStyles: Block', attribute_markdown_download(report)['content'])
        for fields, expected in (({'birthdate_raw':150000,'nationality_id':54}, 'birthdate_and_nationality'),
                                 ({'birthdate_raw':150000}, 'partial_identity'), ({}, 'ea_id_only')):
            attach_save_playstyles(report, 'Coach One', self.reader, {7:fields})
            self.assertEqual(player['savePlayStyles']['identityMatch'], expected)
            self.assertEqual(player['savePlayStyles']['regular']['items'], ['Finesse Shot'])
            markdown = attribute_markdown_download(report)['content']
            self.assertIn('- PlayStyles: Finesse Shot', markdown)
            self.assertNotIn('- PlayStyles: Block', markdown)
        player['savePlayStyles']['regular']['items'].append('tampered')
        attach_save_playstyles(report, 'Coach One', self.reader, {7:{'nationality_id':55}})
        self.assertEqual(player['savePlayStyles']['state'], 'identity_mismatch')
        attach_save_playstyles(report, 'Coach One', self.reader)
        self.assertEqual(player['savePlayStyles']['regular']['items'], ['Finesse Shot'])


if __name__ == '__main__':
    unittest.main()
