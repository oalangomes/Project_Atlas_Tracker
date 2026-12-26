"""Observed sporting products use the selected cut and explicit source boundaries."""
from contextlib import closing
from hashlib import sha256
import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from atlas.server_http import ApiHandler
from scripts.atlas_cycle6_hybrid import install_database
from scripts.atlas_cycle8_reconciliation import copy_database
from scripts.atlas_recovery_rehearsal import readonly
from scripts.atlas_sports_knowledge import SportsKnowledge
from scripts.atlas_sports_mcp import SportsTools
from scripts.storage_codec_prototype import copy_all, create_variant
from scripts.storage_player_state_migration import stage
from tests import test_atlas_sports_mcp as legacy
from tests import test_competition_standings as competitions
from tests import test_season_loan_events as loans
from tests import test_youth_development_report as youth


class SportsDomainsTests(unittest.TestCase):
    def test_competition_tables_stop_at_the_identified_league_phase(self):
        from atlas.sporting_competition_reads import competition_groups, competition_standings

        fixture = competitions.CompetitionStandingsApiTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with fixture.db.transaction() as conn:
            entity = conn.execute("""INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                VALUES(1,'competition','9001',30,30) RETURNING id""").fetchone()[0]
            conn.execute("INSERT INTO competition_states VALUES(30,?,9001,NULL,'Champions League','{}')", (entity,))
        for group in range(1, 4):
            fixture.observe(10 + group, 100, 200, 1, 0, group=group, competition_id=9001)
            fixture.observe(20 + group, 300, 400, 2, 0, group=group, competition_id=9001)
        fixture.observe(99, 100, 400, 10, 0, group=9, competition_id=9001)
        with fixture.db.connect() as conn:
            cut = conn.execute('SELECT * FROM snapshots WHERE id=30').fetchone()
            args = {'competition_id': 9001}
            groups, quality, _ = competition_groups(conn, cut, args, 2, 10)
            rows, standings_quality, _ = competition_standings(conn, cut, args, 0, 10)
        self.assertEqual(quality['competition_object_id'], 9001)
        self.assertEqual([(row['value']['value'], row['value']['completed']) for row in groups], [(3, 2), (9, 1)])
        self.assertEqual(standings_quality['coverage']['completedFixtures'], 6)
        self.assertEqual({row['value']['team_id']: row['value']['goals_for'] for row in rows},
                         {100: 3, 200: 0, 300: 6, 400: 0})

    def test_full_leaders_apply_native_ties_before_paging(self):
        from atlas.sporting_competition_reads import competition_rankings

        fixture = competitions.CompetitionStandingsApiTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        with fixture.db.transaction() as conn:
            conn.executemany("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,
                display_name,represented_team_ea_id,competition_object_id,goals,assists,appearances,raw_json)
                VALUES(30,?, 'Player',100,9000,1,0,3,'{}')""",
                [(player,) for player in (11, 9, 8, 7, 6, 2)])
            cut = conn.execute('SELECT * FROM snapshots WHERE id=30').fetchone()
            args = {'competition_id': 9000, 'metric': 'goals'}
            rows, quality, _ = competition_rankings(conn, cut, args, 5, 2)
        self.assertEqual(quality['observed_players'], 6)
        self.assertEqual([(row['value']['rank'], row['value']['player_id']) for row in rows], [(6, 11)])

    def test_loan_history_excludes_later_and_unattributed_observations(self):
        from atlas.server_query_management import observed_loans

        fixture = loans.SeasonLoanEventsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        conn = fixture.conn
        conn.execute("INSERT INTO snapshots VALUES(2,1,1,1,'2028-07-01')")
        conn.execute("INSERT INTO snapshots VALUES(4,1,1,2,'2025-07-03')")
        conn.execute("INSERT INTO player_states VALUES(3,1,'Observed player',60,'CM','{}')")
        conn.executemany('INSERT INTO loan_states VALUES(?,?,?,?,?,?)', [
            (3, 1, 10, 20, None, 0), (20, 1, 10, 20, '2026-06-30', 1),
            (8, 2, 10, 20, None, 0), (2, 3, 10, 20, None, 0), (4, 4, 10, 20, None, 0)])
        cut = dict(conn.execute('SELECT * FROM snapshots WHERE id=3').fetchone(), content_hash='one')
        rows, _, _ = observed_loans(conn, cut, {}, 0, 10)
        self.assertEqual([row['value']['player_ea_id'] for row in rows], [1])
        self.assertIsNone(rows[0]['value']['loan_end_date'])
        self.assertIsNone(rows[0]['value']['fee'])
        self.assertEqual(rows[0]['source']['observed_snapshot_id'], 3)
        self.assertEqual(rows[0]['source']['last_observed_snapshot_id'], 3)
        self.assertIsNone(rows[0]['source']['loan_end_date_snapshot_id'])

    def test_loan_history_does_not_merge_reused_player_ids(self):
        from atlas.server_query_management import observed_loans

        fixture = loans.SeasonLoanEventsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        conn = fixture.conn
        conn.executemany("INSERT INTO snapshots VALUES(?,1,1,?,?)", [
            (81, 6, '2025-07-03'), (82, 7, '2025-07-05'), (83, 8, '2025-07-07'),
        ])
        conn.executemany("INSERT INTO player_states VALUES(?,?,?,60,'CM','{}')", [
            (81, 7, 'Antigo'), (82, 7, 'Novo'), (81, 8, 'Mesmo'), (82, 8, 'Mesmo'),
            (83, 8, 'Mesmo'),
        ])
        conn.executemany("INSERT INTO loan_states VALUES(?,?,10,20,?,?)", [
            (81, 7, '2026-06-30', 0), (82, 7, '2027-06-30', 1),
            (81, 8, '2026-06-30', 0), (82, 8, '2027-06-30', 1), (82, 9, '2027-06-30', 0),
            (83, 8, None, 1),
        ])

        for snapshot_id, expected in ((81, ('Antigo', '2026-06-30', 81)),
                                      (82, ('Novo', '2027-06-30', 82))):
            cut = dict(conn.execute('SELECT * FROM snapshots WHERE id=?', (snapshot_id,)).fetchone(), content_hash='test')
            rows, _, _ = observed_loans(conn, cut, {}, 0, 10)
            subjects = {row['value']['player_ea_id']: row['value'] for row in rows}
            player = subjects[7]
            self.assertEqual((player['display_name'], player['loan_end_date'], player['sourceSnapshotId']), expected)
            self.assertEqual(subjects[8]['sourceSnapshotId'], 81)
            self.assertEqual(set(subjects), {7, 8})

        cut = dict(conn.execute('SELECT * FROM snapshots WHERE id=83').fetchone(), content_hash='test')
        rows, _, _ = observed_loans(conn, cut, {'player_id': 8}, 0, 10)
        row, = rows
        self.assertEqual(row['value']['last_observed_date'], '2025-07-07')
        self.assertEqual(row['value']['loan_end_date'], '2027-06-30')
        self.assertEqual(row['source']['observed_snapshot_id'], 81)
        self.assertEqual(row['source']['last_observed_snapshot_id'], 83)
        self.assertEqual(row['source']['loan_end_date_snapshot_id'], 82)

    def test_academy_registration_does_not_prove_professional_status(self):
        from atlas.server_query_management import observed_youth

        fixture = youth.YouthDevelopmentReportTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        fixture.seed_roster()
        with fixture.database.connect() as conn:
            cut = conn.execute('SELECT * FROM snapshots WHERE id=2').fetchone()
            rows, _, _ = observed_youth(conn, cut, {'section': 'development'}, 0, 10)
        self.assertEqual(len(rows), 1)
        value = rows[0]['value']
        self.assertEqual(value['player_id'], 101)
        self.assertEqual([row['overall'] for row in value['journey']['academy']], [60, 63])
        self.assertIsNone(value['journey']['transition'])
        self.assertIsNone(value['first_captured_professional_appearance'])
        self.assertFalse({'financial', 'youthPlan', 'raw_json'} & value.keys())

        with fixture.database.transaction() as conn:
            conn.execute("""INSERT INTO snapshots(id,career_id,external_snapshot_id,schema_version,season_index,
                import_sequence,career_date,career_date_sort,managed_team_ea_id,managed_team_name,exported_at_utc,
                content_hash,import_status,source_path,imported_at)
                VALUES(3,1,'three','1',0,3,'2025-10-01',20251001,10,'Home','now','three','valid','test','now')""")
            conn.execute("""INSERT INTO player_states(snapshot_id,entity_id,ea_player_id,display_name,
                overall,potential,primary_position,team_ea_id,raw_json) VALUES(3,1,101,'Prospect',65,84,'CM',10,'{}')""")
            conn.execute("""INSERT INTO roster_states(snapshot_id,player_entity_id,team_entity_id,player_ea_id,team_ea_id,raw_json)
                VALUES(3,1,2,101,10,'{}')""")
            cut = conn.execute('SELECT * FROM snapshots WHERE id=3').fetchone()
            rows, _, _ = observed_youth(conn, cut, {'section': 'development', 'player_id': 101}, 0, 10)
        journey = rows[0]['value']['journey']
        self.assertEqual(journey['state'], 'professional')
        self.assertEqual(journey['transition']['last_academy']['snapshot_id'], 2)
        self.assertEqual(journey['transition']['first_senior']['snapshot_id'], 3)
        self.assertIsNone(journey['transition']['exact_promotion_date'])


class SportsDomainsTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = cls.sample = legacy.SportsMcpTests()
        sample.setUp()
        cls.addClassCleanup(sample.doCleanups)
        cls.args = sample.args
        cls.competition = 9001
        with sample.db.transaction() as conn:
            entity = conn.execute("""INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                VALUES(?,'competition','9001',?,?) RETURNING id""", (sample.career, sample.cut, sample.cut)).fetchone()[0]
            conn.execute("INSERT INTO competition_states VALUES(?,?,9001,NULL,'Cup','{}')", (sample.cut, entity))
            second_entity = conn.execute("""INSERT INTO entities(career_id,entity_type,ea_id,first_seen_snapshot_id,last_seen_snapshot_id)
                VALUES(?,'competition','9002',?,?) RETURNING id""", (sample.career, sample.cut, sample.cut)).fetchone()[0]
            conn.execute("INSERT INTO competition_states VALUES(?,?,9002,NULL,'Shield','{}')", (sample.cut, second_entity))
            conn.executemany("INSERT INTO competition_progress_states VALUES(?,?,?,1,9001,?,?,'{}')", [
                (sample.cut, 'managed-a', 10, 17, 0), (sample.cut, 'managed-b', 10, 29, 1),
                (sample.cut, 'rival', 20, 31, 1), (sample.fixture.a1.database_snapshot_id, 'old', 10, 11, 0),
            ])
            conn.execute("UPDATE fixtures SET competition_object_id=9001 WHERE id=?", (sample.match,))
            cls.day = conn.execute("SELECT career_date FROM snapshots WHERE id=?", (sample.cut,)).fetchone()[0]
            foreign = conn.execute("""INSERT INTO fixtures(career_id,fixture_key,competition_object_id,home_team_ea_id,away_team_ea_id)
                VALUES(?,'foreign',9001,10,20) RETURNING id""", (sample.fixture.b1.career_id,)).fetchone()[0]
            conn.execute("""INSERT INTO fixture_observations(snapshot_id,fixture_id,fixture_key,date,is_completed,
                home_score,away_score,managed_team_involved,raw_json) VALUES(?,?,'foreign',?,1,2,0,1,'{}')""",
                (sample.cut, foreign, cls.day))
            conn.execute("INSERT INTO youth_player_states VALUES(?,101,'Academy',60,85,'CAM','{}')", (sample.cut,))
            conn.execute("INSERT INTO loan_states VALUES(?,7,10,20,NULL,0,'{}')", (sample.cut,))
            conn.execute("INSERT INTO contract_states VALUES(?,7,10,5000,12,1,'{}')", (sample.cut,))
            conn.executemany("""INSERT INTO team_league_states(snapshot_id,team_ea_id,league_ea_id,
                current_table_position,matches_played,points,raw_json) VALUES(?,?,13,?,3,?,'{}')""",
                [(sample.cut, 10, 1, 7), (sample.cut, 20, 2, 5)])
            conn.executemany("""INSERT INTO season_stat_states(snapshot_id,player_ea_id,represented_team_ea_id,
                competition_object_id,display_name,appearances,goals,assists,raw_json)
                VALUES(?,?,10,9001,'Player',3,?,0,'{}')""",
                [(sample.cut, player, 20 - player) for player in range(7, 13)])
            conn.executemany("""INSERT INTO transfer_market_events(public_id,career_id,player_ea_id,event_type,
                from_team_ea_id,to_team_ea_id,detected_date,effective_date,source,confidence,facts_json,created_at)
                VALUES(?,?,7,'transfer_fee_observation',10,20,?,?,?,'verified',?,'now')""",
                [(key, sample.career, date_, cls.day, source, json.dumps(facts)) for key, date_, source, facts in (
                    ('observed', cls.day, 'fc26_save_transfer_fee', {'snapshot_id': sample.cut, 'fee': 98700}),
                    ('manual', cls.day, 'manual', {'snapshot_id': sample.cut, 'notes': 'private text'}),
                    ('future', '2099-01-01', 'fc26_save_transfer_fee', {'snapshot_id': sample.cut}),
                    ('missing_source', cls.day, 'fc26_save_transfer_fee', {'snapshot_id': 99999}),
                    ('missing_movement', cls.day, 'fc26_save_transfer_fee', {'snapshot_id': sample.cut,
                                                                          'transfer_snapshot_id': 99999}),
                )])
        root = sample.fixture.root
        sealed = root / 'sealed-domains.sqlite3'
        copy_database(sample.db.path, sealed)
        static = stage(sealed, root / 'static-domains')
        packed = root / 'packed-domains.sqlite3'
        with readonly(sealed) as source, closing(create_variant(packed, True)) as target:
            copy_all(source, target, compressed=True)
        cls.db = install_database(root / 'hybrid-domains.sqlite3', source=sealed, static=static, packed=packed)

    def setUp(self):
        self.api = self.catalog()
        self.handler = ApiHandler.__new__(ApiHandler)
        self.handler.command = 'GET'
        self.handler.server = SimpleNamespace(state=SimpleNamespace(
            database=self.db, club_names=SimpleNamespace(mapping=Mock(return_value={})),
            settings=SimpleNamespace(get=Mock(return_value={'hideWomensFootball': False}))))
        self.handler._json = Mock()
        self.enterContext(patch.object(self.db, 'transaction', side_effect=AssertionError('write transaction')))
        before = sha256(self.db.path.read_bytes()).digest()
        self.addCleanup(lambda: self.assertEqual(sha256(self.db.path.read_bytes()).digest(), before))

    def catalog(self, *, private_fields=False, player=None):
        tools = SportsTools(self.db.path, 'lab', self.sample.career, self.sample.cut, immutable=True, player=player)
        return self.enterContext(closing(SportsKnowledge(tools, private_fields=private_fields)))

    def http(self, route, **query):
        cut = {key: self.args[key] for key in ('snapshot_id', 'season_index')}
        args = {key: [str(value)] for key, value in (cut | query).items()}
        path = f'/api/careers/{self.sample.career}/sporting-reports/{route}'
        self.handler._api_get(path, args)
        payload, *status = self.handler._json.call_args.args
        self.assertFalse(status, payload)
        return payload

    def parity(self, route, tool, query, tool_only=None):
        http = self.http(route, **query)
        mcp = self.api.call(tool, self.args | query | (tool_only or {}), Event())
        self.assertEqual(mcp['status'], 'ok', mcp)
        self.assertEqual(http['items'], self.mcp_items(mcp))
        for key, value in http['quality'].items():
            self.assertEqual(mcp['quality'][key], value)
        return http, mcp

    @staticmethod
    def mcp_items(response):
        sources = {row['reference_id']: row['source'] for row in response['provenance']}
        items = []
        for row in response['data']['items']:
            projected = dict(row)
            projected['source'] = sources[projected.pop('reference_id')]
            items.append(projected)
        return items

    def test_typed_observations_have_independent_values_and_sources(self):
        group, _ = self.parity('competition-groups', 'get_competition_context',
                               {'competition_id': self.competition}, {'section': 'groups'})
        self.assertEqual(group['items'][0]['value']['fixture_ids'], [self.sample.match])
        academy, _ = self.parity('youth-observations', 'get_youth_squad', {'section': 'development'})
        self.assertEqual(academy['items'][0]['value']['journey']['state'], 'academy')
        loans_, _ = self.parity('loan-observations', 'get_loan_events', {'player_id': 7})
        self.assertEqual([row['value']['loan_team_ea_id'] for row in loans_['items']], [20])
        transfers, _ = self.parity('transfer-observations', 'get_transfer_history', {'player_id': 7})
        self.assertEqual([row['item_id'] for row in transfers['items']], ['observed'])
        self.assertEqual(transfers['items'][0]['value']['detected_date'], self.day)
        self.assertNotIn('fee', transfers['items'][0]['value'])

    def test_competition_catalog_and_selected_context_keep_managed_stage_scope(self):
        route, tool = 'competition-context', 'get_competition_context'
        catalog, mcp = self.parity(route, tool, {'limit': 1})
        self.assertEqual([row['value'] for row in catalog['items']], [
            {'competition_object_id': self.competition, 'static_competition_id': None, 'competition_name': 'Cup'},
        ])
        next_page = self.http(route, limit=1, offset=catalog['next_offset'])
        mcp_next = self.api.call(tool, self.args | {'limit': 1, 'cursor': mcp['data']['next_cursor']}, Event())
        self.assertEqual(next_page['items'], self.mcp_items(mcp_next))
        self.assertEqual([row['value']['competition_name'] for row in next_page['items']], ['Shield'])
        selected, _ = self.parity(route, tool, {'competition_id': self.competition})
        stages = selected['items'][0]['value']['observed_stages']
        self.assertEqual(stages, [{'team_ea_id': 10, 'stage_id': 17, 'has_team_won': 0},
                                  {'team_ea_id': 10, 'stage_id': 29, 'has_team_won': 1}])

    def test_competition_performance_keeps_its_object_filter_and_date_ceiling(self):
        route, tool = 'competition-performance', 'get_competition_performance'
        query = {'competition_id': self.competition, 'team_id': 10, 'through_date': self.day}
        http = self.http(route, **query)
        mcp = self.api.call(tool, self.args | query, Event())
        self.assertIn(mcp['status'], {'ok', 'partial'})
        self.assertEqual(http['items'], self.mcp_items(mcp))
        row, = http['items']
        self.assertEqual(row['source']['fixture_ids'], [self.sample.match])
        self.assertEqual({key: row['value'][key] for key in ('competition_id', 'team_id', 'goals_for', 'wins')},
                         {'competition_id': self.competition, 'team_id': 10, 'goals_for': 1, 'wins': 1})
        self.assertEqual(row['denominator']['scores'], 1)
        with self.assertRaisesRegex(ValueError, 'invalid_period'):
            self.http(route, **(query | {'through_date': '2099-01-01'}))
        self.assert_denied(self.api.call(tool, self.args | query | {'through_date': '2099-01-01'}, Event()), 'invalid_period')

    def test_competition_rankings_page_order_and_original_top_five(self):
        query = {'competition_id': self.competition, 'limit': 5}
        first, mcp = self.parity('competition-rankings', 'get_competition_player_rankings', query, {'section': 'full'})
        self.assertEqual([row['value']['player_id'] for row in first['items']], [7, 8, 9, 10, 11])
        second = self.http('competition-rankings', **query, offset=first['next_offset'])
        cursor_page = self.api.call('get_competition_player_rankings', self.args | query | {
            'section': 'full', 'cursor': mcp['data']['next_cursor']}, Event())
        self.assertEqual(self.mcp_items(cursor_page), second['items'])
        self.assertEqual([row['value']['player_id'] for row in second['items']], [12])
        self.assertIsNone(second['next_offset'])
        default = self.api.call('get_competition_player_rankings', self.args | query, Event())
        self.assertEqual([row['value']['player_id'] for row in default['data']['items']], [7, 8, 9, 10, 11])
        self.assertIsNone(default['data']['next_cursor'])

    def test_captured_league_and_competition_object_are_distinct_selectors(self):
        route, tool = 'competition-standings', 'get_competition_standings'
        league, _ = self.parity(route, tool, {'league_id': 13})
        self.assertEqual([(row['value']['team_id'], row['value']['points']) for row in league['items']], [(10, 7), (20, 5)])
        cup = self.http(route, competition_id=self.competition)
        mcp = self.api.call(tool, self.args | {'competition_id': self.competition}, Event())
        self.assertEqual(mcp['status'], 'empty')
        self.assertEqual(cup['items'], self.mcp_items(mcp))
        self.assertEqual(cup['quality']['coverage']['status'], 'not_applicable')
        for query in ({}, {'league_id': 13, 'competition_id': self.competition}):
            with self.assertRaisesRegex(ValueError, 'invalid_arguments'):
                self.http(route, **query)
            self.assert_denied(self.api.call(tool, self.args | query, Event()), 'invalid_arguments')

    def test_finance_receipts_cannot_cross_host_or_player_permissions(self):
        private = self.catalog(private_fields=True)
        player = self.catalog(private_fields=True, player=7)
        products = (
            ('get_player_financial_profile', {'player_id': 7}, {'wage': 5000}),
            ('get_squad_financial_summary', {'team_id': 10}, {'observed_wages': 1, 'wage_total': None}),
        )
        for name, args, expected in products:
            query = self.args | args
            for denied_first in (True, False):
                with self.subTest(name=name, denied_first=denied_first):
                    if denied_first:
                        self.assert_denied(self.api.call(name, query, Event()), 'invalid_arguments')
                    allowed = private.call(name, query, Event())
                    self.assertIn(allowed['status'], {'ok', 'partial'}, allowed)
                    self.assertEqual({key: allowed['data']['items'][0]['value'][key] for key in expected}, expected)
                    reference, = allowed['provenance']
                    receipt = {key: reference[key] for key in ('item_id', 'reference_id')} | {
                        'tool': name, 'data_revision': allowed['context']['data_revision'],
                        'query_parameters': allowed['context']['query_parameters'],
                    }
                    self.assertTrue(private.call('get_data_provenance', receipt, Event())['data']['verified'])
                    for catalog in (self.api, player):
                        self.assertNotIn(name, catalog.tool_names)
                        self.assert_denied(catalog.call(name, query, Event()), 'invalid_arguments')
                        self.assert_denied(catalog.call('get_data_provenance', receipt, Event()), 'invalid_reference')

    def test_owner_finance_peers_preserve_recorded_values_and_unknown_total(self):
        private = self.catalog(private_fields=True)
        products = (
            ('recorded-contract', 'get_player_financial_profile', {'player_id': 7},
             {'player_id': 7, 'team_id': 10, 'wage': 5000, 'duration_months': 12, 'contract_status': 1}),
            ('wage-coverage', 'get_squad_financial_summary', {},
             {'team_id': 10, 'registered_players': 1, 'observed_wages': 1, 'wage_total': None,
              'currency': None, 'periodicity': None}),
        )
        for route, tool, args, expected in products:
            with self.subTest(route=route):
                http = self.http(route, **args)
                mcp = private.call(tool, self.args | args, Event())
                rows = self.mcp_items(mcp)
                self.assertEqual(http['items'], rows)
                row, = rows
                self.assertEqual({key: row['value'][key] for key in expected}, expected)

    def test_recorded_finance_http_refuses_remote_and_hidden_before_opening_the_cut(self):
        routes = (('recorded-contract', {'player_id': 7}), ('wage-coverage', {}))
        with patch('atlas.server_http.open_logical_read', side_effect=AssertionError('opened private sporting data')):
            for route, args in routes:
                with self.subTest(route=route):
                    with patch.object(self.handler, 'remote_request', True), \
                            self.assertRaisesRegex(ValueError, 'scope_denied'):
                        self.http(route, **args)
                    with patch.object(self.handler.state.settings, 'get', return_value={'hideWomensFootball': True}), \
                            self.assertRaisesRegex(ValueError, 'matching presentation and visibility'):
                        self.http(route, **args)

    def test_finance_missing_values_do_not_borrow_a_later_contract(self):
        private = self.catalog(private_fields=True)
        prior = self.sample.fixture.a1.database_snapshot_id
        http = self.http('recorded-contract', player_id=7, snapshot_id=prior)
        mcp = private.call('get_player_financial_profile', self.args | {'player_id': 7, 'snapshot_id': prior}, Event())
        self.assertEqual(mcp['status'], 'unavailable')
        self.assertEqual(http['items'], self.mcp_items(mcp))
        self.assertEqual(http['quality']['unavailable'], True)
        http = self.http('wage-coverage', snapshot_id=prior)
        mcp = private.call('get_squad_financial_summary', self.args | {'snapshot_id': prior}, Event())
        self.assertEqual(http['items'], self.mcp_items(mcp))
        self.assertEqual(http['quality']['observed_wages'], 0)

    def assert_denied(self, result, code):
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['error']['code'], code)
        self.assertIsNone(result['context'])
        self.assertIsNone(result['data'])
        self.assertEqual(result['provenance'], [])
        self.assertEqual(result['quality'], {})
