"""UX-02: record the responder, preserve legacy cache, never infer from a model."""
from contextlib import ExitStack
from copy import deepcopy
import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from atlas.commission import get_cached_commission_report, get_commission_report


class CommissionProviderProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript('''
            CREATE TABLE snapshots(id INTEGER PRIMARY KEY,career_id INTEGER,season_index INTEGER,import_sequence INTEGER);
            INSERT INTO snapshots VALUES(1,1,1,1);
        ''')
        self.context = {'mode':'match','language':'pt-BR','facts':[
            {'id':'match','label':'Partida','value':{'home':'Own','away':'Rival'}}]}
        self.report = {'summary':{'text':'Registro da partida.','kind':'fact','fact_refs':['match']},
                       'observations':[],'recommendations':[],'strengths':[],'development_areas':[],
                       'training_suggestions':[],'information_requests':[],'formation':None}
        stack = self.enterContext(ExitStack())
        stack.enter_context(patch('atlas.commission._briefing_facts',return_value=(self.context,['match'],'fixture:20')))
        stack.enter_context(patch('atlas.commission._with_report_player_statistics',side_effect=lambda conn,context,result:result))

    def generate_cloud(self, *, failover=False):
        def respond(provider,*args,**kwargs):
            if failover and provider=='gemini':
                raise ValueError('unit quota')
            return deepcopy(self.report),'returned-model'
        config = {'provider':'gemini','model':'','keys':{'gemini':'unit-key','groq':'unit-backup'},
                  'cloud_consent':True,'cloud_failover_consent':failover}
        with patch('atlas.commission.resolve_report_model',return_value=('gemini','requested-model','unit-key')), \
             patch('atlas.commission.read_llm_config',return_value=config), \
             patch('atlas.commission._cloud_report_payload',side_effect=respond) as call:
            result = get_commission_report(self.conn,1,1,'match',fixture_id=20)
        self.assertTrue(result['available'],result)
        self.assertEqual([args.args[0] for args in call.call_args_list],['gemini','groq'] if failover else ['gemini'])
        return result

    def test_primary_cloud_responder_and_returned_model_are_persisted(self):
        result = self.generate_cloud()
        self.assertEqual((result['provider'],result['model']),('gemini','returned-model'))
        saved = self.conn.execute('SELECT model,payload_json FROM technical_commission_report_cache').fetchone()
        self.assertEqual(saved['model'],'returned-model')
        self.assertEqual(json.loads(saved['payload_json'])['provider'],'gemini')

    def test_authorized_failover_provider_survives_configuration_switch_and_read_only_cache_lookup(self):
        generated = self.generate_cloud(failover=True)
        self.assertEqual(generated['provider'],'groq')
        self.assertIn('Groq',generated['provider_note'])
        before = [tuple(row) for row in self.conn.execute('SELECT * FROM technical_commission_report_cache')]
        self.conn.commit();self.conn.execute('PRAGMA query_only=ON')
        with patch('atlas.commission.resolve_report_model',return_value=('ollama','different-model','')), \
             patch('atlas.commission._cloud_report_payload',side_effect=AssertionError('No provider call')), \
             patch('atlas.commission.ollama_models',side_effect=AssertionError('No model discovery')):
            cached = get_cached_commission_report(self.conn,1,1,'match',fixture_id=20)
        self.assertEqual(cached['state'],'ready')
        self.assertEqual((cached['result']['provider'],cached['model']),('groq','returned-model'))
        self.assertEqual(before,[tuple(row) for row in self.conn.execute('SELECT * FROM technical_commission_report_cache')])

    def test_legacy_report_remains_eligible_without_inventing_provider(self):
        self.generate_cloud()
        row = self.conn.execute('SELECT payload_json FROM technical_commission_report_cache').fetchone()
        legacy = json.loads(row['payload_json']);del legacy['provider']
        self.conn.execute('UPDATE technical_commission_report_cache SET payload_json=?',(json.dumps(legacy),))
        self.conn.commit();self.conn.execute('PRAGMA query_only=ON')
        before = self.conn.execute('SELECT payload_json FROM technical_commission_report_cache').fetchone()[0]
        with patch('atlas.commission.resolve_report_model',return_value=('groq','configured-model','unit')):
            cached = get_cached_commission_report(self.conn,1,1,'match',fixture_id=20)
        self.assertEqual(cached['state'],'ready')
        self.assertNotIn('provider',cached['result'])
        self.assertEqual(before,self.conn.execute('SELECT payload_json FROM technical_commission_report_cache').fetchone()[0])

    def test_local_response_and_deterministic_fallback_have_distinct_origins(self):
        with patch('atlas.commission.resolve_report_model',return_value=('ollama','local-model','')), \
             patch('atlas.commission.ollama_models',return_value={'available':True,'models':['local-model']}), \
             patch('atlas.commission.urllib.request.urlopen',return_value=io.BytesIO(json.dumps(
                 {'message':{'content':json.dumps(self.report)}}).encode())):
            local = get_commission_report(self.conn,1,1,'match',fixture_id=20)
        self.assertTrue(local['available'],local)
        self.assertEqual(local['provider'],'ollama')
        with patch('atlas.commission.resolve_report_model',return_value=('ollama','local-model','')), \
             patch('atlas.commission.ollama_models',return_value={'available':False}), \
             patch('atlas.commission._deterministic_report_summary',return_value={'text':'Dados observados.'}):
            offline = get_commission_report(self.conn,1,1,'match',fixture_id=20,force_refresh=True)
        self.assertFalse(offline['available'])
        self.assertEqual(offline['deterministic']['provider'],'atlas')


if __name__=='__main__':
    unittest.main()
