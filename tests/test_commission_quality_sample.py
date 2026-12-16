"""IA-02 fixed samples must not drift, generate content or conflate review axes."""
from contextlib import closing
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from atlas.commission import REPORT_VERSION
from scripts.audit_commission_reports import (_json_sha256, audit_quality_sample,
                                               review_saved_claims)


class CommissionQualitySampleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'reports.sqlite3'
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('''CREATE TABLE technical_commission_report_cache(
                career_id,snapshot_id,mode,scope_key,model,source_hash,payload_json)''')
        self.payload = {'report_version': REPORT_VERSION, 'mode': 'match_player',
            'fact_catalog': [{'id': 'selected_match_player', 'value': {
                'player_ea_id': 7, 'name': 'Player', 'registered_position': 'CAM',
                'minutes': 45, 'stats': {'passes': 6, 'passes_completed': 5, 'minutes_played': 45}}}],
            'report': {'summary': {'text': 'Resumo calculado', 'model_generated': False},
                'observations': [{'text': 'O jogador completou 5 dos 6 passes em 45 minutos.',
                    'kind': 'fact', 'fact_refs': ['selected_match_player']}]}}
        self.case = self.store(self.payload)
        self.manifest = {'version': 1, 'reviewer': {'name': 'Revisão de sustentação', 'human_approved': False},
                         'cases': [self.case]}

    def store(self, payload, *, career=1, snapshot=2, model='saved-model', scope='fixture:1:player:7'):
        raw = json.dumps(payload, ensure_ascii=False)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('INSERT INTO technical_commission_report_cache VALUES(?,?,?,?,?,?,?)',
                         (career,snapshot,payload['mode'],scope,model,'source-hash',raw))
        return {'case_id': 'selected', 'career_id': career, 'snapshot_id': snapshot,
                'mode': payload['mode'], 'scope_key': scope, 'model': model,
                'source_hash': 'source-hash', 'payload_sha256': hashlib.sha256(raw.encode()).hexdigest()}

    def audit(self):
        return audit_quality_sample(self.path, self.manifest, 1)

    def test_exact_sample_keeps_validation_separate_from_qualitative_value_and_is_read_only(self):
        claim = review_saved_claims(self.payload, {})['claims'][0]
        self.case['reviews'] = {claim['sha256']: {'verdict': 'repeats_data', 'rationale': 'Already shown in the table.'}}
        before = self.path.read_bytes()
        with patch('urllib.request.urlopen', side_effect=AssertionError('No network allowed')):
            result = self.audit()
        self.assertEqual(self.path.read_bytes(), before)
        case = result['cases'][0]
        self.assertEqual(case['status'], 'reviewed')
        self.assertTrue(case['cache_eligible'])
        self.assertEqual(case['counts'], {'supported': 1, 'reviewed': 1})
        self.assertEqual(case['deterministic_items'], 1)
        self.assertTrue(case['claims'][0]['rule_validation']['accepted'])
        self.assertEqual(case['claims'][0]['qualitative_review']['verdict'], 'repeats_data')
        self.assertEqual(case['claims'][0]['references'][0]['value_sha256'],
                         _json_sha256(self.payload['fact_catalog'][0]['value']))
        self.assertEqual(result['missing_current_sample_modes'],
                         ['match','next_match','player','player_form','player_season','team_identity','youth_development'])

    def test_same_source_hash_with_changed_payload_is_not_silently_substituted(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE technical_commission_report_cache SET payload_json='{}'")
        case = self.audit()['cases'][0]
        self.assertEqual(case['status'], 'payload_changed')
        self.assertNotIn('claims', case)
        self.assertNotEqual(case['actual_payload_sha256'], case['payload_sha256'])

    def test_career_cutoff_mode_and_model_are_exact_not_latest_available(self):
        self.store(self.payload, career=2)
        self.store(self.payload, snapshot=20)
        self.store(self.payload, model='other-model')
        result = self.audit()
        self.assertEqual(result['scanned_rows'], 3)
        self.assertEqual(result['cases'][0]['snapshot_id'], 2)
        self.assertEqual(result['cases'][0]['model'], 'saved-model')
        self.case['snapshot_id'] = 3
        self.assertEqual(self.audit()['cases'][0]['status'], 'pinned_report_missing')
        self.case['snapshot_id'] = 2
        self.case['mode'] = 'player'
        self.assertEqual(self.audit()['cases'][0]['status'], 'pinned_report_missing')

    def test_missing_model_and_duplicate_matches_are_explicit(self):
        self.case['model'] = 'other'
        self.assertEqual(self.audit()['cases'][0]['status'], 'pinned_report_missing')
        self.case['model'] = 'saved-model'
        self.store(self.payload)
        self.assertEqual(self.audit()['cases'][0]['status'], 'ambiguous_pinned_report')

    def test_legacy_only_and_unreviewed_reports_do_not_satisfy_current_review(self):
        self.payload['report_version'] = REPORT_VERSION - 1
        self.case = self.store(self.payload, snapshot=3)
        self.manifest['cases'] = [self.case]
        result = self.audit()
        self.assertEqual(result['cases'][0]['status'], 'pending_review')
        self.assertFalse(result['cases'][0]['cache_eligible'])
        self.assertIn('match_player', result['missing_current_sample_modes'])
        self.assertEqual(result['inventory_by_mode']['match_player']['total'], 2)
        self.assertEqual(result['inventory_by_mode']['match_player']['current_version'], 1)

    def test_objective_rejection_is_not_overridden_by_a_positive_qualitative_review(self):
        self.payload['report']['observations'][0]['text'] = 'O jogador completou 99 passes em 45 minutos.'
        claim = review_saved_claims(self.payload, {})['claims'][0]
        result = review_saved_claims(self.payload, {claim['sha256']: {
            'verdict': 'adds_context', 'rationale': 'A reviewer could still make a mistake.'}})
        self.assertEqual(result['counts'], {'rejected': 1, 'reviewed': 1})
        self.assertFalse(result['claims'][0]['rule_validation']['accepted'])
        self.assertTrue(result['claims'][0]['rule_validation']['reasons'])

    def test_claim_hash_binds_kind_references_limits_and_location_not_only_text(self):
        original = review_saved_claims(self.payload, {})['claims'][0]['sha256']
        for key, value in (('kind','inference'),('limitations','Small sample'),('fact_refs',['unknown'])):
            changed = deepcopy(self.payload)
            changed['report']['observations'][0][key] = value
            self.assertNotEqual(review_saved_claims(changed, {})['claims'][0]['sha256'], original)
        result = review_saved_claims(self.payload, {'a'*64: {'verdict':'generic','rationale':'Old claim'}})
        self.assertEqual(result['status'], 'unmatched_review_hashes')
        self.assertEqual(result['unmatched_review_hashes'], ['a'*64])
        self.assertIsNone(result['claims'][0]['qualitative_review'])

    def test_malformed_report_and_duplicate_fact_ids_are_explicit(self):
        for key, value in (('report', []),('fact_catalog', [None])):
            payload = {**self.payload, key: value}
            self.assertEqual(review_saved_claims(payload, {})['status'], 'invalid_report_structure')
        self.payload['fact_catalog'] *= 2
        self.assertEqual(review_saved_claims(self.payload, {})['status'], 'duplicate_fact_ids')

    def test_manifest_career_duplicate_case_and_review_contract_rejected(self):
        with self.assertRaisesRegex(ValueError, 'different career'):
            audit_quality_sample(self.path, self.manifest, 99)
        self.manifest['cases'].append(deepcopy(self.case))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.audit()
        self.manifest['cases'].pop()
        self.case['reviews'] = {'a'*64: {'verdict':'automatic_score','rationale':'No subjective scoring'}}
        with self.assertRaisesRegex(ValueError, 'qualitative review'):
            self.audit()

    def test_empty_database_has_missing_cases_and_all_modes_without_creating_a_table(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('DROP TABLE technical_commission_report_cache')
        before = self.path.read_bytes()
        result = self.audit()
        self.assertEqual(result['scanned_rows'], 0)
        self.assertEqual(result['cases'][0]['status'], 'pinned_report_missing')
        self.assertEqual(len(result['missing_current_sample_modes']), 8)
        self.assertEqual(self.path.read_bytes(), before)

    def test_cli_quality_sample_preserves_complete_inventory_and_is_exclusive(self):
        manifest_path = self.path.with_suffix('.json')
        manifest_path.write_text(json.dumps(self.manifest), encoding='utf-8')
        self.store(self.payload, snapshot=3)
        command = [sys.executable, '-m', 'scripts.audit_commission_reports', '--db', str(self.path),
                   '--career-id', '1', '--quality-sample', str(manifest_path)]
        result = subprocess.run(command + ['--limit','1'], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['scanned_rows'], 2)
        encoded = subprocess.run(command, capture_output=True,
                                 env={**os.environ, 'PYTHONIOENCODING':'cp1252'})
        self.assertEqual(encoded.returncode, 0, encoded.stderr)
        self.assertEqual(json.loads(encoded.stdout)['reviewer']['name'], 'Revisão de sustentação')
        conflict = subprocess.run(command + ['--cache-eligibility'], capture_output=True, text=True)
        self.assertEqual(conflict.returncode, 2)
        self.assertIn('not allowed with argument', conflict.stderr)


if __name__ == '__main__':
    unittest.main()
