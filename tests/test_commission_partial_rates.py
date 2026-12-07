"""Partial MatchStats never crash the Commission or form a ratio from unmatched rows."""
import json
import unittest

from atlas import commission
from atlas.indicator_catalog import indicator_catalog
from tests import test_commission_metric_publication as publication_tests


class CommissionPartialRatesTests(unittest.TestCase):
    def analyze(self,stats):
        players=[{'ea_player_id':7,'display_name':'Controlled player','primary_position':'CM'}]
        rows=[{'player_ea_id':7,'fixture_key':str(index),'minutes':90,'rating':7,'match_position':'CM',
               'position':'Meio-campo central','stats':value} for index,value in enumerate(stats)]
        return commission.analyze_players(players,[],rows)

    def test_missing_single_component_preserves_counts_and_leaves_rate_unavailable(self):
        for observed,rate in (('passes','pass_accuracy_pct'),('passes_completed','pass_accuracy_pct'),
                              ('shots','shot_accuracy_pct'),('shots_on_target','shot_accuracy_pct')):
            with self.subTest(observed=observed):
                result=self.analyze([{observed:10,'assists':0,'npk_goals':0}])
                metrics=result['players'][0]['metrics']
                self.assertEqual(metrics[observed],10);self.assertIsNone(metrics[rate])
                self.assertEqual(metrics['assists'],0);self.assertEqual(metrics['appearances'],1)
                self.assertEqual(len(result['position_comparisons']),1)
                self.assertEqual(len(result['function_comparisons']),1)

    def test_marginal_components_in_different_appearances_cannot_support_a_rate(self):
        for components,rate in ((('passes_completed','passes'),'pass_accuracy_pct'),
                                 (('shots_on_target','shots'),'shot_accuracy_pct')):
            left,right=components
            for values in ([{left:8},{right:10}], [{left:8,right:10},{right:20}],
                           [{left:8,right:10},{}], [{left:8,right:10},{left:None,right:20}]):
                with self.subTest(rate=rate,values=values):
                    metric=self.analyze(values)['players'][0]['metrics']
                    self.assertIsNone(metric[rate]);self.assertEqual(metric[left],8)
                    self.assertEqual(metric['appearances'],len(values))

    def test_complete_rates_use_sums_and_observed_zero_without_averaging_percentages(self):
        cases=[([{'passes':10,'passes_completed':8,'shots':4,'shots_on_target':2},
                 {'passes':20,'passes_completed':10,'shots':6,'shots_on_target':4}],60.0,60.0),
               ([{'passes':10,'passes_completed':0,'shots':4,'shots_on_target':0}],0.0,0.0),
               ([{'passes':0,'passes_completed':0,'shots':0,'shots_on_target':0}],None,None)]
        for rows,passing,shooting in cases:
            with self.subTest(rows=rows):
                metric=self.analyze(rows)['players'][0]['metrics']
                self.assertEqual(metric['pass_accuracy_pct'],passing);self.assertEqual(metric['shot_accuracy_pct'],shooting)
                self.assertEqual(metric['passes'],sum(row['passes'] for row in rows))

    def test_each_rate_has_its_own_complete_component_gate_and_empty_samples_stay_unavailable(self):
        for rows in ([],[{}],[{'npk_expected_goals':None,'expected_assists':0}]):
            metric=self.analyze(rows)['players'][0]['metrics']
            self.assertIsNone(metric['pass_accuracy_pct']);self.assertIsNone(metric['shot_accuracy_pct'])
        metric=self.analyze([{'passes':10,'passes_completed':8,'shots':10}])['players'][0]['metrics']
        self.assertEqual(metric['pass_accuracy_pct'],80.0);self.assertIsNone(metric['shot_accuracy_pct'])

    def test_catalog_records_the_two_commission_specific_gates(self):
        catalog=indicator_catalog();by_id={item['id']:item for item in catalog['indicators']}
        self.assertEqual(catalog['version'],'atlas-indicator-catalog-v6')
        for rate in ('pass_accuracy_pct','shot_accuracy_pct'):
            item=by_id['commission-player.'+rate]
            self.assertIn('every detailed appearance',item['formula']);self.assertIn('zero denominator',item['guard'])
            self.assertEqual(item['reference'],'atlas/commission.py:_sum_stats')

    def test_legacy_metric_cache_is_preserved_and_cannot_override_the_corrected_contract(self):
        harness=publication_tests.CommissionMetricPublicationTests();harness.setUp();self.addCleanup(harness.doCleanups)
        db=harness.db;career=harness.career;sid=harness.sid
        with db.transaction() as conn:
            _,players,performances,detailed,coverage=commission._read_data(conn,career,sid)
            source=commission._commission_metric_source_hash(players,performances,detailed,coverage)
            legacy=commission.analyze_players(players,performances,detailed,coverage)
            legacy['players'][0]['metrics']['pass_accuracy_pct']=26.7
            conn.execute("""INSERT INTO technical_commission_cache(career_id,snapshot_id,metric_version,source_hash,payload_json,generated_at)
                VALUES(?,?,5,?,?,'2000-01-01')""",(career,sid,source,json.dumps(legacy)))
            before=tuple(conn.execute('SELECT * FROM technical_commission_cache WHERE career_id=?',(career,)).fetchone())
        result=commission.get_commission_for_database(db,career,sid)
        self.assertEqual(result['metric_version'],6)
        self.assertIsNone(result['players'][0]['metrics']['pass_accuracy_pct'])
        with db.connect() as conn:
            self.assertEqual(tuple(conn.execute('SELECT * FROM technical_commission_cache WHERE career_id=? AND metric_version=5',(career,)).fetchone()),before)
            self.assertIsNotNone(conn.execute('SELECT 1 FROM technical_commission_cache WHERE career_id=? AND metric_version=6',(career,)).fetchone())
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])


if __name__=='__main__':unittest.main()
