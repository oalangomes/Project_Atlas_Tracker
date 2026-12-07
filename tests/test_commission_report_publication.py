"""Real reset/cache transactions; facts and provider responses are controlled."""
from contextlib import contextmanager
from copy import deepcopy
import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from atlas.career_reset import CareerResetService
from atlas.server_http import ApiHandler
from atlas.commission import (get_commission_report_for_database, get_retroactive_commission_report_job,
                              run_retroactive_commission_reports, start_retroactive_commission_reports)
from tests import test_commission_write_coordination as coordination


class CommissionReportPublicationTests(unittest.TestCase):
    def setUp(self):
        self.harness=coordination.CommissionWriteCoordinationTests();self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        self.db=self.harness.db;self.fixture=self.harness.fixture
        self.language='pt-BR'
        self.report={'summary':{'text':'Registro da partida.','kind':'fact','fact_refs':['match']},
                     'observations':[],'recommendations':[],'strengths':[],'development_areas':[],
                     'training_suggestions':[],'information_requests':[],'formation':None}
        self.enterContext(patch('atlas.commission._briefing_facts',side_effect=self.facts))
        self.enterContext(patch('atlas.commission.resolve_report_model',return_value=('gemini','configured-unit','synthetic')))
        self.enterContext(patch('atlas.commission.read_llm_config',return_value={
            'provider':'gemini','keys':{'gemini':'synthetic'},'cloud_consent':True,'cloud_failover_consent':False}))
        self.provider=self.enterContext(patch('atlas.commission._cloud_report_payload',side_effect=self.response))
        self.enterContext(patch('atlas.commission.urllib.request.urlopen',side_effect=AssertionError('No external calls')))

    def facts(self,conn,career_id,snapshot_id,*args):
        name=conn.execute('SELECT display_name FROM careers WHERE id=?',(career_id,)).fetchone()[0]
        context={'mode':'match','snapshot_id':snapshot_id,'season_index':1,'language':self.language,'facts':[
            {'id':'match','label':'Partida','value':{'home':'Own','away':'Rival','fixture_id':self.harness.match_id}},
            {'id':'source_canary','label':'Source canary','value':name}]}
        return context,['match','source_canary'],f'fixture:{self.harness.match_id}'

    def response(self,*args,**kwargs):return deepcopy(self.report),'returned-unit'

    def generate(self,snapshot_id=None):
        return get_commission_report_for_database(self.db,self.fixture.a1.career_id,
            snapshot_id or self.fixture.a1.database_snapshot_id,'match',self.harness.match_id)

    def test_provider_runs_without_guard_or_sqlite_writer_and_keeps_actual_responder_on_reuse(self):
        def responding(*args,**kwargs):
            completed=threading.Event();errors=[]
            def peer_writer():
                try:
                    with self.db.transaction() as conn:
                        conn.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('unit','info','peer','unit')")
                    completed.set()
                except Exception as exc:errors.append(exc)
            peer=threading.Thread(target=peer_writer,daemon=True);peer.start()
            self.assertTrue(completed.wait(3));peer.join(3)
            self.assertFalse(peer.is_alive());self.assertEqual(errors,[])
            return self.response()
        self.provider.side_effect=responding
        first=self.generate();self.assertTrue(first['available'],first)
        self.assertNotIn('synthetic',json.dumps(first))
        self.assertEqual((first['provider'],first['model']),('gemini','returned-unit'))
        with self.db.transaction() as conn:
            conn.execute("UPDATE technical_commission_report_cache SET generated_at='2000-01-01'")
        with patch('atlas.commission.resolve_report_model',return_value=('groq','new-config','synthetic')):
            reused=self.generate()
        self.assertTrue(reused['cached']);self.assertEqual(reused['model'],'returned-unit')
        self.assertEqual(self.provider.call_count,1)
        with self.db.connect() as conn:
            rows=conn.execute('SELECT model,generated_at FROM technical_commission_report_cache').fetchall()
            self.assertEqual([tuple(row) for row in rows],[('returned-unit','2000-01-01')])

    def test_removed_snapshot_report_is_not_published_or_returned_as_available(self):
        def responding(*args,**kwargs):
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            return self.response()
        self.provider.side_effect=responding
        result=self.generate(self.fixture.a2.database_snapshot_id)
        self.assertFalse(result['available']);self.assertEqual(result['reason'],'source_changed')
        self.assertNotIn('report',result)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_report_cache').fetchone()[0],0)

    def test_source_change_during_generation_does_not_publish_old_facts(self):
        for language,message in (('pt-BR','Os dados do relatório mudaram'),('en-GB','Report data changed'),('es-ES','Los datos del informe cambiaron')):
            with self.subTest(language=language):
                self.language=language
                def responding(*args,**kwargs):
                    with self.db.transaction() as conn:
                        conn.execute("UPDATE careers SET display_name=? WHERE id=?",('changed-'+language,self.fixture.a1.career_id))
                    return self.response()
                self.provider.side_effect=responding
                result=self.generate()
                self.assertFalse(result['available']);self.assertEqual(result['reason'],'source_changed')
                self.assertIn(message,result['message'])
                with self.db.connect() as conn:
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_report_cache').fetchone()[0],0)

    def test_publication_waits_for_reset_and_survives_on_retained_snapshot(self):
        entered,respond,returned,publishing,completed=(threading.Event() for _ in range(5))
        copied,release_reset=threading.Event(),threading.Event()
        errors,results=[],[]
        reset=CareerResetService(self.db);mutate,guard=reset._mutate_copy,self.db.write_guard
        def responding(*args,**kwargs):
            entered.set()
            if not respond.wait(10):raise TimeoutError('provider barrier')
            returned.set();return self.response()
        def hold(*args,**kwargs):
            copied.set()
            if not release_reset.wait(10):raise TimeoutError('reset barrier')
            return mutate(*args,**kwargs)
        @contextmanager
        def observed_guard():
            if threading.current_thread().name=='report' and returned.is_set():publishing.set()
            with guard():yield
        def generate():
            try:results.append(self.generate());completed.set()
            except Exception as exc:errors.append(exc)
        def resetting():
            try:reset.reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            except Exception as exc:errors.append(exc)
        self.provider.side_effect=responding
        with patch.object(reset,'_mutate_copy',side_effect=hold),patch.object(self.db,'write_guard',side_effect=observed_guard):
            report_thread=threading.Thread(target=generate,name='report',daemon=True)
            reset_thread=threading.Thread(target=resetting,daemon=True)
            report_thread.start()
            try:
                self.assertTrue(entered.wait(10));reset_thread.start();self.assertTrue(copied.wait(10))
                respond.set();self.assertTrue(publishing.wait(10));self.assertFalse(completed.is_set())
            finally:
                respond.set();release_reset.set();report_thread.join(10)
                if reset_thread.ident is not None:reset_thread.join(10)
            self.assertFalse(report_thread.is_alive());self.assertFalse(reset_thread.is_alive())
        self.assertEqual(errors,[]);self.assertTrue(results[0]['available'],results)
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('SELECT snapshot_id FROM technical_commission_report_cache').fetchone()[0],self.fixture.a1.database_snapshot_id)
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_wrong_career_is_rejected_before_generation_without_changing_the_database(self):
        with self.db.connect() as conn:before=list(conn.iterdump())
        with self.assertRaisesRegex(ValueError,'this career'):
            get_commission_report_for_database(self.db,self.fixture.b1.career_id,
                self.fixture.a1.database_snapshot_id,'match',self.harness.match_id)
        self.provider.assert_not_called()
        with self.db.connect() as conn:self.assertEqual(list(conn.iterdump()),before)

    def prepare_replay(self):
        self.harness.seed_retained_run()
        with patch('atlas.commission._REPORT_EXECUTOR.submit'):
            queued=start_retroactive_commission_reports(self.db,self.fixture.a1.career_id,1,'unit-model','pt-BR')
        self.assertEqual(queued['job_id'],'retained')

    def run_replay(self):
        return run_retroactive_commission_reports(self.db,self.fixture.a1.career_id,'retained','pt-BR','unit-model')

    def test_replay_commits_running_metadata_before_generation_and_publishes_current_result(self):
        self.prepare_replay()
        def responding(*args,**kwargs):
            completed=threading.Event();errors=[]
            def peer_writer():
                try:
                    with self.db.transaction() as conn:
                        conn.execute("INSERT INTO import_events(occurred_at,level,code,message) VALUES('unit','info','peer-replay','unit')")
                    completed.set()
                except Exception as exc:errors.append(exc)
            peer=threading.Thread(target=peer_writer,daemon=True);peer.start()
            self.assertTrue(completed.wait(3));peer.join(3)
            self.assertFalse(peer.is_alive());self.assertEqual(errors,[])
            with self.db.connect() as conn:
                self.assertEqual(conn.execute("SELECT status FROM technical_commission_replay_tasks WHERE job_id='retained'").fetchone()[0],'running')
            return self.response()
        self.provider.side_effect=responding;self.run_replay()
        job=get_retroactive_commission_report_job(self.db,self.fixture.a1.career_id,'retained')
        self.assertEqual((job['status'],job['generated'],job['completed_tasks']),('complete',1,1))
        with self.db.connect() as conn:
            task=conn.execute("SELECT status,report_json FROM technical_commission_replay_tasks WHERE job_id='retained'").fetchone()
            self.assertEqual(task['status'],'completed')
            self.assertEqual(json.loads(task['report_json'])['model'],'returned-unit')

    def test_reset_removes_in_flight_replay_scope_without_resurrecting_job_or_cache(self):
        self.prepare_replay()
        with self.db.transaction() as conn:
            conn.execute("UPDATE technical_commission_replay_runs SET snapshot_id=? WHERE job_id='retained'",(self.fixture.a2.database_snapshot_id,))
            conn.execute("UPDATE technical_commission_replay_tasks SET snapshot_id=?,import_sequence=2 WHERE job_id='retained'",(self.fixture.a2.database_snapshot_id,))
        def responding(*args,**kwargs):
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            return self.response()
        self.provider.side_effect=responding;self.run_replay()
        self.assertEqual(self.provider.call_count,1)
        with self.db.connect() as conn:
            for table in ('technical_commission_replay_runs','technical_commission_replay_tasks','technical_commission_report_cache'):
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_changed_source_pauses_replay_without_counting_or_automatically_retrying_result(self):
        self.prepare_replay()
        def responding(*args,**kwargs):
            with self.db.transaction() as conn:
                conn.execute("UPDATE careers SET display_name='changed' WHERE id=?",(self.fixture.a1.career_id,))
            return self.response()
        self.provider.side_effect=responding;self.run_replay()
        self.assertEqual(self.provider.call_count,1)
        job=get_retroactive_commission_report_job(self.db,self.fixture.a1.career_id,'retained')
        self.assertEqual((job['status'],job['generated'],job['completed_tasks']),('paused',0,0))
        with self.db.connect() as conn:
            self.assertEqual(tuple(conn.execute("SELECT status,attempts,report_json FROM technical_commission_replay_tasks WHERE job_id='retained'").fetchone()),('pending',0,None))

    def test_reused_result_is_revalidated_before_incrementing_progress(self):
        saved=self.generate();self.provider.reset_mock();self.prepare_replay()
        def cached(conn,*args,**kwargs):
            conn.execute("UPDATE careers SET display_name='changed' WHERE id=?",(self.fixture.a1.career_id,))
            return {'state':'ready','result':saved}
        with patch('atlas.commission.get_cached_commission_report',side_effect=cached):self.run_replay()
        self.provider.assert_not_called()
        job=get_retroactive_commission_report_job(self.db,self.fixture.a1.career_id,'retained')
        self.assertEqual((job['status'],job['reused'],job['completed_tasks']),('paused',0,0))

    def test_handlers_use_managed_publication_and_async_work_keeps_its_database(self):
        handler=object.__new__(ApiHandler);handler.server=SimpleNamespace(state=SimpleNamespace(database=self.db))
        replies=[];work=[];handler._json=lambda value,*args:replies.append(value)
        def enqueue(career_id,callback,dedupe):
            work.append(callback);return {'job_id':'controlled','status':'queued'}
        payload={'snapshot_id':self.fixture.a1.database_snapshot_id,'mode':'match','fixture_id':self.harness.match_id}
        with patch('atlas.commission.get_commission_report_for_database',return_value={'available':True}) as managed, \
             patch('atlas.commission.start_commission_report_job',side_effect=enqueue):
            handler._api_post(f'/api/careers/{self.fixture.a1.career_id}/commission/report',payload)
            self.assertIs(managed.call_args.args[0],self.db)
            handler._api_post(f'/api/careers/{self.fixture.a1.career_id}/commission/report-jobs',payload)
            handler.server.state.database=object()
            self.assertEqual(work[0](),{'available':True})
            self.assertIs(managed.call_args.args[0],self.db)
        self.assertEqual(replies[-1]['status'],'queued')

    def test_scope_removed_before_generation_does_not_probe_or_retry_provider(self):
        self.prepare_replay()
        with self.db.transaction() as conn:
            conn.execute("UPDATE technical_commission_replay_runs SET snapshot_id=? WHERE job_id='retained'",(self.fixture.a2.database_snapshot_id,))
            conn.execute("UPDATE technical_commission_replay_tasks SET snapshot_id=?,import_sequence=2 WHERE job_id='retained'",(self.fixture.a2.database_snapshot_id,))
        def removed(*args,**kwargs):
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            raise ValueError('Snapshot not found for this career.')
        with patch('atlas.commission.get_commission_report_for_database',side_effect=removed) as generate, \
             patch('atlas.commission.ollama_models',side_effect=AssertionError('No provider discovery for a removed scope')):
            self.run_replay()
        self.assertEqual(generate.call_count,1);self.provider.assert_not_called()
        with self.db.connect() as conn:self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_replay_runs').fetchone()[0],0)

    def test_generation_exception_after_snapshot_removal_is_reported_as_changed_source(self):
        with patch('atlas.commission.get_commission_report',side_effect=TypeError('unchanged source')):
            with self.assertRaisesRegex(TypeError,'unchanged source'):self.generate()
        def removed(*args,**kwargs):
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            raise TypeError('snapshot disappeared during fallback enrichment')
        with patch('atlas.commission.get_commission_report',side_effect=removed):
            result=self.generate(self.fixture.a2.database_snapshot_id)
        self.assertFalse(result['available']);self.assertEqual(result['reason'],'source_changed')
        self.assertNotIn('report',result);self.provider.assert_not_called()

    def test_removed_replay_job_cannot_publish_even_when_its_historical_snapshot_is_retained(self):
        self.prepare_replay()
        with self.db.transaction() as conn:
            conn.execute("UPDATE technical_commission_replay_runs SET snapshot_id=? WHERE job_id='retained'",(self.fixture.a2.database_snapshot_id,))
        def responding(*args,**kwargs):
            CareerResetService(self.db).reset_to_snapshot(self.fixture.a1.career_id,self.fixture.a1.database_snapshot_id)
            return self.response()
        self.provider.side_effect=responding;self.run_replay()
        with self.db.connect() as conn:
            self.assertIsNotNone(conn.execute('SELECT 1 FROM snapshots WHERE id=?',(self.fixture.a1.database_snapshot_id,)).fetchone())
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_replay_runs').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM technical_commission_report_cache').fetchone()[0],0)
