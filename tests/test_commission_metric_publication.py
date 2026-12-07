"""Metric-cache publication across real resets; only disposable SQLite databases."""
from contextlib import contextmanager
import json
import sqlite3
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from atlas import commission
from atlas.career_reset import CareerResetService
from atlas.server_http import ApiHandler
from tests import test_commission_write_coordination as coordination


class CommissionMetricPublicationTests(unittest.TestCase):
    def setUp(self):
        self.harness=coordination.CommissionWriteCoordinationTests();self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        self.fixture=self.harness.fixture;self.db=self.harness.db
        self.career=self.fixture.a1.career_id;self.sid=self.fixture.a1.database_snapshot_id
        self.enterContext(patch('atlas.commission.urllib.request.urlopen',side_effect=AssertionError('No provider')))
        self.handler=object.__new__(ApiHandler)
        self.handler.server=SimpleNamespace(state=SimpleNamespace(database=self.db))
        self.replies=[];self.handler._json=lambda result,*args:self.replies.append(result)
        with self.db.transaction() as conn:
            commission.get_commission(conn,self.fixture.b1.career_id,self.fixture.b1.database_snapshot_id)
            self.other=[tuple(row) for row in conn.execute('SELECT * FROM technical_commission_cache')]

    def read(self,sid=None):
        return commission.get_commission_for_database(self.db,self.career,sid or self.sid)

    def add_appearance(self,conn):
        conn.execute("""INSERT INTO player_match_performances(snapshot_id,artificial_key,fixture_key,
            player_ea_id,date,rating,minutes_played,raw_json)
            VALUES(?,'arrived','controlled-match',7,'2026-01-01',8.0,90,'{"managed_team_id":"10"}')""",(self.sid,))

    def assert_preserved(self):
        with self.db.connect() as conn:
            self.assertEqual([tuple(row) for row in conn.execute(
                'SELECT * FROM technical_commission_cache WHERE career_id<>?',(self.career,))],self.other)
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_get_waits_for_reset_and_commits_its_cache_at_the_retained_cut(self):
        def operation():
            self.handler._api_get(f'/api/careers/{self.career}/commission',{'snapshot_id':[str(self.sid)]})
            return self.replies[-1]
        result=self.harness.during_reset(operation)
        self.assertEqual(result['snapshot_id'],self.sid)
        with self.db.connect() as conn:
            stored=conn.execute('SELECT payload_json FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone()
            self.assertIsNotNone(stored)
            self.assertEqual(json.loads(stored[0])['players'],result['players'])
            self.assertNotIn('team_identity',json.loads(stored[0]),'only metric analysis belongs in this cache')
        self.assert_preserved()

    def test_read_and_calculation_are_query_only_without_holding_the_writer_guard(self):
        original=commission._commission_payload
        def payload(conn,*args):
            self.assertEqual(conn.execute('PRAGMA query_only').fetchone()[0],1)
            self.assertTrue(conn.in_transaction)
            done=threading.Event();errors=[]
            def peer():
                try:
                    with self.db.transaction() as writable:
                        writable.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('unit','info','peer','unit')")
                    done.set()
                except Exception as exc:errors.append(exc)
            thread=threading.Thread(target=peer,daemon=True);thread.start()
            self.assertTrue(done.wait(3));thread.join(3)
            self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
            return original(conn,*args)
        with patch('atlas.commission._commission_payload',side_effect=payload):result=self.read()
        self.assertEqual(result['snapshot_id'],self.sid);self.assert_preserved()

    def test_changed_metrics_are_not_published_or_returned_as_current(self):
        original=commission._commission_payload
        def payload(conn,*args):
            result=original(conn,*args)
            with self.db.transaction() as writable:
                self.add_appearance(writable)
            return result
        with patch('atlas.commission._commission_payload',side_effect=payload),self.assertRaisesRegex(ValueError,'metrics changed'):
            self.read()
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone()[0],0)
        self.assert_preserved()

    def test_changed_snapshot_identity_is_not_published(self):
        original=commission._commission_payload
        def payload(conn,*args):
            result=original(conn,*args)
            with self.db.transaction() as writable:
                writable.execute("UPDATE snapshots SET content_hash='changed-identity' WHERE id=?",(self.sid,))
            return result
        with patch('atlas.commission._commission_payload',side_effect=payload),self.assertRaisesRegex(ValueError,'snapshot changed'):
            self.read()
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone()[0],0)
        self.assert_preserved()

    def test_removed_cut_is_rejected_after_the_old_read_connection_has_closed(self):
        guard=self.db.write_guard;reset=CareerResetService(self.db);once=True
        @contextmanager
        def reset_before_publication():
            nonlocal once
            if once:
                once=False;reset.reset_to_snapshot(self.career,self.sid)
            with guard():yield
        with patch.object(self.db,'write_guard',side_effect=reset_before_publication),self.assertRaisesRegex(ValueError,'Snapshot not found'):
            self.read(self.fixture.a2.database_snapshot_id)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone()[0],0)
        self.assert_preserved()

    def test_warm_cache_retains_timestamp_and_changed_input_refreshes_the_same_row(self):
        first=self.read()
        with self.db.transaction() as conn:
            conn.execute("UPDATE technical_commission_cache SET generated_at='2000-01-01' WHERE career_id=?",(self.career,))
            before=tuple(conn.execute('SELECT * FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone())
        self.assertEqual(first,self.read())
        with self.db.connect() as conn:
            self.assertEqual(tuple(conn.execute('SELECT * FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchone()),before)
        with self.db.transaction() as conn:
            self.add_appearance(conn)
        updated=self.read();self.assertEqual(updated['players'][0]['appearances'],1)
        self.assertEqual(updated['players'][0]['season_rating'],8.0)
        with self.db.connect() as conn:
            rows=conn.execute('SELECT * FROM technical_commission_cache WHERE career_id=?',(self.career,)).fetchall()
            self.assertEqual(len(rows),1);self.assertNotEqual(rows[0]['source_hash'],before[3])
            self.assertNotEqual(rows[0]['generated_at'],'2000-01-01')
        self.assert_preserved()

    def test_cold_fact_and_saved_report_reads_do_not_create_or_fill_metric_cache(self):
        with self.db.transaction() as conn:conn.execute('DROP TABLE technical_commission_cache')
        with self.db.connect() as conn:
            before=list(conn.iterdump());conn.execute('PRAGMA query_only=ON');conn.execute('BEGIN')
            statements=[];conn.set_trace_callback(statements.append)
            direct=commission.get_commission(conn,self.career,self.sid,_persist=False)
            self.assertEqual(direct['snapshot_id'],self.sid)
            with patch('atlas.commission.resolve_report_model',return_value=('ollama','unit','')):
                for mode in ('player','player_form','player_season'):
                    saved=commission.get_cached_commission_report(conn,self.career,self.sid,mode,player_ea_id=7,language='pt-BR')
                    self.assertEqual(saved['state'],'missing')
            self.assertFalse(any(sql.lstrip().upper().startswith(('INSERT','UPDATE','DELETE','CREATE','REPLACE')) for sql in statements))
            self.assertEqual(list(conn.iterdump()),before)

    def test_wrong_career_is_rejected_without_cache_or_other_database_changes(self):
        with self.db.connect() as conn:before=list(conn.iterdump())
        with self.assertRaisesRegex(ValueError,'this career'):
            commission.get_commission_for_database(self.db,self.fixture.b1.career_id,self.sid)
        with self.db.connect() as conn:self.assertEqual(list(conn.iterdump()),before)

    def test_http_reply_is_sent_only_after_metric_cache_commit_and_fallback_selection_survives(self):
        def reply(result,*args):
            with self.db.connect() as conn:
                self.assertIsNotNone(conn.execute('SELECT 1 FROM technical_commission_cache WHERE career_id=? AND snapshot_id=?',
                    (self.career,result['snapshot_id'])).fetchone())
            self.replies.append(result)
        self.handler._json=reply
        self.handler._api_get(f'/api/careers/{self.career}/commission',{})
        self.assertEqual(self.replies[-1]['snapshot_id'],self.fixture.a2.database_snapshot_id)
        self.handler._api_get(f'/api/careers/{self.career}/commission',{'season_index':['1']})
        self.assertEqual(self.replies[-1],self.replies[-2]);self.assert_preserved()

    def test_legacy_ollama_route_is_deterministic_query_only_and_keeps_its_response(self):
        with self.db.connect() as conn:
            expected=commission.get_ai_analysis(conn,self.career,self.sid,'ignored-unit')
            before=list(conn.iterdump())
        actual=commission.get_ai_analysis
        connections=[]
        def checked(conn,*args):
            self.assertEqual(conn.execute('PRAGMA query_only').fetchone()[0],1)
            self.assertTrue(conn.in_transaction)
            connections.append(conn)
            return actual(conn,*args)
        def reply(result,*args):
            with self.assertRaises(sqlite3.ProgrammingError):connections[-1].execute('SELECT 1')
            self.replies.append(result)
        self.handler._json=reply
        with patch('atlas.commission.get_ai_analysis',side_effect=checked), \
             patch('atlas.commission.get_ollama_analysis',side_effect=AssertionError('Dormant provider helper')):
            self.handler._api_post(f'/api/careers/{self.career}/commission/ollama',{'snapshot_id':self.sid,'model':'ignored-unit'})
        self.assertEqual(self.replies[-1],expected)
        with self.db.connect() as conn:self.assertEqual(list(conn.iterdump()),before)


if __name__=='__main__':unittest.main()
