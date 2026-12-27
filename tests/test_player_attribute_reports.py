"""Observable development, snapshot isolation and current-contract boundaries."""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from atlas.player_attribute_reports import ATTRIBUTE_KEYS, build_attribute_report
from atlas.player_attribute_markdown import attribute_markdown_download
from atlas.server_http import ApiHandler
from scripts.atlas_sports_reports import read_report


def sample_database(conn):
    conn.executescript("""
        CREATE TABLE snapshots(id INTEGER,career_id INTEGER,season_index INTEGER,career_date TEXT,
            import_sequence INTEGER,managed_team_ea_id INTEGER,managed_team_name TEXT);
        CREATE TABLE player_states(snapshot_id INTEGER,ea_player_id INTEGER,display_name TEXT,
            primary_position TEXT,overall INTEGER,potential INTEGER,contract_valid_until TEXT,raw_json TEXT);
        CREATE TABLE roster_states(snapshot_id INTEGER,player_ea_id INTEGER,team_ea_id INTEGER);
        CREATE TABLE youth_player_states(snapshot_id INTEGER,player_ea_id INTEGER,display_name TEXT,
            primary_position TEXT,overall INTEGER,potential INTEGER);
        CREATE TABLE loan_states(snapshot_id INTEGER,player_ea_id INTEGER,parent_team_ea_id INTEGER,
            loan_team_ea_id INTEGER,loan_end_date TEXT,is_loan_to_buy INTEGER,raw_json TEXT);
        CREATE TABLE season_stat_states(snapshot_id INTEGER,player_ea_id INTEGER,represented_team_ea_id INTEGER);
        CREATE TABLE contract_states(snapshot_id INTEGER,player_ea_id INTEGER,team_ea_id INTEGER,wage INTEGER,
            duration_months INTEGER,raw_json TEXT);
        INSERT INTO snapshots VALUES
            (1,1,1,'2025-07-01',1,10,'Club'),(2,1,1,'2025-08-15',2,10,'Club'),
            (3,1,1,'2025-10-10',3,10,'Club'),(4,1,1,'2025-10-10',4,10,'Club'),
            (5,2,1,'2025-08-01',1,20,'Other'),(6,1,2,'2026-07-01',5,10,'Club');
        INSERT INTO roster_states VALUES (1,7,10),(2,7,10),(3,7,10),(3,8,10),(4,9,10);
        INSERT INTO youth_player_states VALUES (1,8,'Young','GK',50,80),(2,8,'Young','GK',51,81);
        INSERT INTO loan_states VALUES (3,9,10,20,'2026-06-30',1,'{}');
        INSERT INTO season_stat_states VALUES (1,11,10);
    """)
    def player(sid, pid, name, overall, finishing, **extra):
        raw = {"finishing": finishing, "acceleration": 70, "balance": 0, "stamina": 50, **extra}
        conn.execute("INSERT INTO player_states VALUES (?,?,?,'ST',?,80,'2028',?)",
                     (sid, pid, name, overall, json.dumps(raw)))
    player(1, 7, 'Álvaro', 60, 50)
    player(2, 7, 'Álvaro', 61, 52, stamina=48)
    player(3, 7, 'Álvaro', 62, 55, stamina=None)
    player(4, 7, 'Future', 99, 99)
    player(5, 7, 'Wrong career', 99, 99)
    player(6, 7, 'Next season', 99, 99)
    player(2, 8, 'Young', 51, 30)
    player(3, 8, 'Young', 52, 31)
    player(3, 9, 'Loaned', 55, 40)
    player(1, 11, 'Departed', 50, 22)
    raw = {'contract_date': '20250630', 'signon_bonus': '-1', 'player_role': '2', 'team_name': 'Club',
           'performance_bonus_value': '-1', 'loan_wage_split': '40'}
    conn.execute("INSERT INTO contract_states VALUES (1,7,10,100,36,?)", (json.dumps(raw),))
    conn.execute("INSERT INTO contract_states VALUES (3,7,10,200,36,?)", (json.dumps(raw),))
    conn.execute("INSERT INTO contract_states VALUES (3,8,10,0,12,?)", (json.dumps({'signon_bonus': 0}),))
    conn.commit()


class AttributeReportTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        sample_database(self.conn)
        self.addCleanup(self.conn.close)

    def report(self, **kwargs):
        return build_attribute_report(self.conn, 1, 1, 3, **kwargs)

    def test_mcp_monthly_comparison_keeps_cut_registration_and_redacts_before_rendering(self):
        args = dict(report="attributes", scope="season", query="alvaro", month="2025-08")
        self.conn.row_factory = sqlite3.Row
        cut = dict(self.conn.execute("SELECT * FROM snapshots WHERE id=3").fetchone())
        cut["content_hash"] = "test"
        cache = {}

        def read(section, private=False):
            rows, quality, _ = read_report(SimpleNamespace(player=None), self.conn, cut, args | {"section": section},
                                           0, 50, revision="test", private_fields=private, cache=cache)
            self.assertEqual(quality["registration_date"], "2025-10-10")
            return [row["value"] for row in rows]

        player, = read("players")
        month, = read("player_months")
        self.assertEqual(player["comparison"]["values"]["finishing"]["delta"], 5)
        self.assertEqual(month["comparison"]["values"]["finishing"]["delta"], 2)
        self.assertEqual(month["comparison"]["current"]["snapshotId"], 2)
        self.assertNotIn("contract", player)
        self.assertNotIn("weeklyWage", str(cache))
        self.assertNotIn("€", "".join(row["content"] for row in read("markdown")))
        self.assertEqual(read("players", True)[0]["contract"]["weeklyWage"], 200)
        self.assertIn("€ 200", "".join(row["content"] for row in read("markdown", True)))
        self.assertNotIn("contract", read("players")[0])

    def test_playstyles_respect_cutoff_monthly_evidence_and_markdown(self):
        for sid, masks in ((1, (1, 0)), (2, (1, 0)), (3, (64, 1)), (4, (128, 2))):
            row = self.conn.execute('SELECT raw_json FROM player_states WHERE snapshot_id=? AND ea_player_id=7', (sid,)).fetchone()
            raw = json.loads(row[0])
            raw.update(trait1=masks[0], trait2=0, icontrait1=masks[1], icontrait2=0)
            self.conn.execute('UPDATE player_states SET raw_json=? WHERE snapshot_id=? AND ea_player_id=7', (json.dumps(raw), sid))
        self.conn.execute('PRAGMA query_only=ON')
        full = self.report()
        p = full['players'][0]
        regular, plus = (p['comparison']['playStyles'][k] for k in ('regular', 'plus'))
        self.assertEqual(regular['initial']['items'], ['Finesse Shot'])
        self.assertEqual(regular['current']['items'], ['Low Driven Shot'])
        self.assertEqual(regular['removed'], ['Finesse Shot'])
        self.assertEqual(plus['added'], ['Finesse Shot+'])
        self.assertEqual(p['months'][-1]['comparison']['playStyles']['plus']['added'], ['Finesse Shot+'])
        old = build_attribute_report(self.conn, 1, 1, 2)['players'][0]['comparison']['playStyles']
        self.assertEqual(old['plus']['current']['items'], [])
        self.assertEqual(old['regular']['current']['items'], ['Finesse Shot'])
        self.assertEqual(self.report(month='2025-08')['players'][0]['comparison']['playStyles'], p['comparison']['playStyles'])
        missing = next(x for x in self.report(scope='season')['players'] if x['playerEaId'] == 11)
        self.assertEqual(missing['comparison']['playStyles']['regular']['current']['state'], 'absent')
        markdown = attribute_markdown_download(full)['content']
        self.assertIn('Finesse Shot+', markdown)
        self.assertIn('Low Driven Shot', markdown)
        self.assertIn('Sem registro', markdown)
        self.assertEqual(markdown.count('### PlayStyles e PlayStyles+'), full['playerCount'])
        self.assertNotIn('PlayStyles dos snapshots', markdown)
        self.assertNotIn('Game Changer', markdown)

    def test_recycled_youth_id_starts_a_new_attribute_history(self):
        self.conn.execute("UPDATE player_states SET display_name='New prospect',raw_json=? WHERE snapshot_id=3 AND ea_player_id=8",
                          (json.dumps({'finishing': 70, 'birthdate_raw': 155770}),))
        self.conn.execute("INSERT INTO youth_player_states VALUES(3,8,'New prospect','CM',60,85)")
        report = self.report(scope='youth')
        player = next(p for p in report['players'] if p['playerEaId'] == 8)
        self.assertEqual(player['name'], 'New prospect')
        self.assertTrue(player['identity']['reusedEaId'])
        self.assertEqual(player['comparison']['initial']['snapshotId'], 3)
        self.assertIsNone(player['comparison']['values']['overall']['delta'])
        self.assertIsNone(player['comparison']['values']['finishing']['delta'])
        old = build_attribute_report(self.conn, 1, 1, 2, scope='youth')['players'][0]
        self.assertEqual(old['name'], 'Young')
        self.assertEqual(old['comparison']['initial']['snapshotId'], 1)

    def test_attributes_are_observed_changes_and_not_growth_or_future_values(self):
        self.conn.execute('PRAGMA query_only=ON')
        report = self.report()
        self.assertEqual(len(ATTRIBUTE_KEYS), 34)
        self.assertEqual(report['playerCount'], 2)
        p = report['players'][0]
        self.assertEqual(p['name'], 'Álvaro')
        self.assertEqual(p['comparison']['values']['finishing'], {'initial': 50, 'current': 55, 'delta': 5})
        self.assertEqual(p['comparison']['values']['balance'], {'initial': 0, 'current': 0, 'delta': 0})
        self.assertIsNone(p['comparison']['values']['stamina']['delta'])
        self.assertIsNone(p['comparison']['values']['gk_diving']['current'])
        self.assertEqual(p['comparison']['values']['overall']['delta'], 2)

    def test_months_do_not_require_fixtures_and_gaps_do_not_invent_zero_change(self):
        p = self.report()['players'][0]
        months = {m['month']: m for m in p['months']}
        self.assertEqual(list(months), ['2025-07', '2025-08', '2025-09', '2025-10'])
        self.assertTrue(months['2025-07']['partial'])
        self.assertIsNone(months['2025-07']['comparison']['values']['overall']['delta'])
        self.assertEqual(months['2025-08']['comparison']['values']['stamina']['delta'], -2)
        self.assertEqual(months['2025-09']['state'], 'absent')
        self.assertIsNone(months['2025-09']['comparison']['values']['finishing']['delta'])
        self.assertEqual(months['2025-10']['comparison']['initial']['snapshotId'], 2)
        self.assertEqual(months['2025-10']['comparison']['values']['finishing']['delta'], 3)

    def test_period_filter_keeps_season_summary_and_contract_at_cutoff(self):
        full, monthly = self.report(), self.report(month='2025-08')
        self.assertEqual(monthly['players'][0]['comparison'], full['players'][0]['comparison'])
        self.assertEqual(monthly['players'][0]['contract'], full['players'][0]['contract'])
        self.assertEqual([m['month'] for m in monthly['players'][0]['months']], ['2025-08'])
        self.assertEqual(self.report(month='2025-12')['players'][0]['months'], [])

    def test_contract_uses_recorded_wage_and_duration_is_not_time_remaining(self):
        c = self.report()['players'][0]['contract']
        self.assertEqual((c['weeklyWage'], c['annualWage']), (200, 10400))
        self.assertEqual(c['durationMonths'], 36)
        self.assertEqual(c['remaining'], {'precision': 'year', 'years': 3, 'expired': False})
        self.assertEqual(c['signedDate'], '2025-06-30')
        self.assertIsNone(c['signingBonus'])
        self.assertNotIn('loan_wage_split', c)
        self.assertIsNone(self.report()['players'][0]['market'])
        zero = self.report()['players'][1]['contract']
        self.assertEqual((zero['weeklyWage'], zero['signingBonus']), (0, 0))
        self.assertIsNone(zero['role'])

    def test_exact_expiry_uses_career_date_and_expired_is_distinct(self):
        self.conn.execute("UPDATE player_states SET contract_valid_until='2025-10-12' WHERE snapshot_id=3 AND ea_player_id=7")
        self.assertEqual(self.report()['players'][0]['contract']['remaining'], {'precision': 'day', 'days': 2, 'expired': False})
        self.conn.execute("UPDATE player_states SET contract_valid_until='2025-10-09' WHERE snapshot_id=3 AND ea_player_id=7")
        self.assertTrue(self.report()['players'][0]['contract']['remaining']['expired'])

    def test_groups_promotion_loan_and_no_carry_forward_for_departed(self):
        self.assertEqual([p['playerEaId'] for p in self.report(scope='loans')['players']], [9])
        self.assertEqual(self.report(scope='loans')['players'][0]['contract']['loans'][0]['optionToBuy'], True)
        self.assertEqual(self.report(scope='youth')['playerCount'], 0)
        history = {p['playerEaId']: p for p in self.report(scope='season')['players']}
        young = history[8]
        self.assertFalse(young['partialSeason'])
        self.assertEqual(young['comparison']['values']['overall']['initial'], 50)
        # Academy membership does not create missing detailed attributes.
        self.assertIsNone(young['comparison']['values']['finishing']['initial'])
        departed = history[11]
        self.assertFalse(departed['currentRecorded'])
        self.assertIsNone(departed['comparison']['values']['overall']['current'])
        self.assertEqual(departed['contract']['state'], 'absent')

    def test_single_observation_and_preclub_observations_have_explicit_limits(self):
        single = self.report(scope='loans')['players'][0]
        self.assertEqual(single['comparison']['comparableAttributes'], 0)
        self.conn.execute("DELETE FROM roster_states WHERE snapshot_id=1 AND player_ea_id=7")
        self.assertTrue(self.report()['players'][0]['includesBeforeClub'])

    def test_filtered_markdown_matches_json_in_each_language(self):
        report = self.report(search='ALVARO', month='2025-08')
        self.assertEqual(report['playerCount'], 1)
        for language, expected in [('pt-BR', 'Salário semanal importado'), ('en-GB', 'Imported weekly wage'), ('es-ES', 'Salario semanal importado')]:
            text = attribute_markdown_download(report, language)['content']
            self.assertIn(expected, text)
            self.assertIn('| 50 | 55 | +5 |', text)
            self.assertIn('#### 2025-08', text)
            self.assertNotIn('#### 2025-10', text)
            self.assertNotIn('## Young', text)
            self.assertNotIn('2028-06-30', text)

    def test_input_validation_and_historical_cutoff(self):
        for filters in [{'scope': 'invalid'}, {'month': '2025-13'}, {'start_month': '2025-01'},
                        {'month': '2025-08', 'start_month': '2025-08', 'end_month': '2025-09'},
                        {'start_month': '2025-09', 'end_month': '2025-08'}]:
            with self.subTest(filters=filters), self.assertRaises(ValueError):
                self.report(**filters)
        with self.assertRaises(ValueError):
            build_attribute_report(self.conn, 2, 1, 3)
        old = build_attribute_report(self.conn, 1, 1, 1)
        self.assertEqual(old['players'][0]['contract']['weeklyWage'], 100)
        self.assertEqual(old['availableMonths'], ['2025-07'])

    def test_api_is_read_only_and_export_has_the_same_filters(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.sqlite3'
            with closing(sqlite3.connect(path)) as conn:
                sample_database(conn)
            handler = ApiHandler.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=path), player_finance=None))
            handler._json = Mock()
            handler._presentation_payload = lambda report: report
            def read_only_build(conn, *args, **kwargs):
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute('CREATE TABLE forbidden(id INTEGER)')
                return build_attribute_report(conn, *args, **kwargs)
            with patch('atlas.player_attribute_reports.build_attribute_report', side_effect=read_only_build):
                handler._api_get('/api/careers/1/sporting-reports/attributes', {
                    'season_index': ['1'], 'snapshot_id': ['3'], 'q': ['alvaro'], 'month': ['2025-08']})
            payload = handler._json.call_args.args[0]
            self.assertEqual(payload['playerCount'], 1)
            handler._api_get('/api/careers/1/sporting-reports/attributes', {
                'season_index': ['1'], 'snapshot_id': ['3'], 'q': ['alvaro'], 'month': ['2025-08'], 'format': ['markdown']})
            self.assertEqual(handler._json.call_args.args[0], attribute_markdown_download(payload))

    def test_api_visibility_and_aliases_are_identical_in_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.sqlite3'
            with closing(sqlite3.connect(path)) as conn:
                sample_database(conn)
            handler = ApiHandler.__new__(ApiHandler)
            handler.server = SimpleNamespace(state=SimpleNamespace(database=SimpleNamespace(path=path), player_finance=None))
            handler._json = Mock()
            def presentation(report):
                report['players'] = [p for p in report['players'] if p['playerEaId'] != 8]
                report['teamName'] = 'Club alias'
                return report
            handler._presentation_payload = presentation
            query = {'season_index': ['1'], 'snapshot_id': ['3']}
            handler._api_get('/api/careers/1/sporting-reports/attributes', query)
            report = handler._json.call_args.args[0]
            self.assertEqual(report['playerCount'], 1)
            handler._api_get('/api/careers/1/sporting-reports/attributes', query | {'format': ['markdown']})
            content = handler._json.call_args.args[0]['content']
            self.assertIn('Club alias', content)
            self.assertNotIn('## Young', content)
