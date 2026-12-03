"""Saved reports must satisfy current evidence rules even within one version."""
import json
from copy import deepcopy
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from atlas.commission import (REPORT_VERSION, _report_cache_eligible, _report_source_hash,
                              get_cached_commission_report)
from scripts.audit_commission_reports import audit_cache_eligibility


class CommissionCacheCoherenceTests(unittest.TestCase):
    def payload(self, text):
        return {"report_version": REPORT_VERSION, "mode": "match_player", "fact_catalog": [
            {"id": "selected_match_player", "value": {"player_ea_id": 7, "name": "Meia",
                "registered_position": "CAM", "minutes": 45,
                "stats": {"passes": 6, "passes_completed": 5, "minutes_played": 45}}}],
            "report": {"summary": {"text": "Resumo calculado", "model_generated": False},
                       "observations": [{"text": text, "kind": "fact", "fact_refs": ["selected_match_player"]}]}}

    def test_supported_saved_numeric_claim_remains_eligible(self):
        payload = json.dumps(self.payload("O jogador completou 5 dos 6 passes tentados em 45 minutos."))
        self.assertTrue(_report_cache_eligible(payload, False))

    def test_same_version_does_not_reuse_unsupported_pitch_zone(self):
        payload = json.dumps(self.payload("O jogador completou 5 dos 6 passes tentados em 45 minutos, atuando no terço final."))
        original = payload
        self.assertFalse(_report_cache_eligible(payload, False))
        self.assertEqual(payload, original)

    def test_same_version_does_not_reuse_a_conflicting_numeric_claim(self):
        payload = json.dumps(self.payload("O jogador completou 99 passes em 45 minutos."))
        self.assertFalse(_report_cache_eligible(payload, False))

    def test_deterministic_summary_does_not_need_model_claim_references(self):
        payload = self.payload("Resumo automático")
        payload["report"]["observations"] = []
        self.assertTrue(_report_cache_eligible(json.dumps(payload), False))

    def test_all_modes_revalidate_numeric_claims_in_three_languages(self):
        for mode in ('match', 'match_player', 'next_match', 'team_identity',
                     'player', 'player_form', 'player_season', 'youth_development'):
            for language, text in (
                ('pt-BR', 'O jogador completou 5 passes.'),
                ('en-GB', 'The player completed 5 passes.'),
                ('es-ES', 'El jugador completó 5 pases.')):
                with self.subTest(mode=mode, language=language):
                    payload = self.payload(text)
                    payload['mode'] = mode
                    payload['fact_catalog'].append({'id': 'player_summary', 'value': {
                        'player_ea_id': 7, 'registered_position': 'CAM', 'metrics': {'passes_completed': 5}}})
                    if mode in ('player', 'player_form', 'player_season', 'youth_development'):
                        payload['report']['observations'][0]['fact_refs'] = ['player_summary']
                    self.assertTrue(_report_cache_eligible(json.dumps(payload), False))
                    payload['report']['observations'][0]['text'] = text.replace('5', '99')
                    self.assertFalse(_report_cache_eligible(json.dumps(payload), False))

    def test_incomplete_or_malformed_payloads_are_ineligible_without_raising(self):
        base = self.payload('O jogador completou 5 passes.')
        cases = [None, [], 'invalid json', {'report_version': REPORT_VERSION}]
        for key in ('report', 'mode', 'fact_catalog'):
            payload = deepcopy(base)
            del payload[key]
            cases.append(payload)
        for report in ({}, {'summary': None}, {'summary': 'Legacy summary'},
                       {'summary': {'text': '', 'model_generated': False}},
                       {**base['report'], 'observations': 12},
                       {**base['report'], 'observations': ['Legacy claim']},
                       {**base['report'], 'observations': {'text': 'Legacy claim'}}):
            cases.append({**base, 'report': report})
        for facts in ([], {}, [None], [{'id': 'match'}], [{'id': [], 'value': {}}],
                      base['fact_catalog'] * 2,
                      [{'id': 'selected_match_player', 'value': {'stats': 'old format'}}]):
            cases.append({**base, 'fact_catalog': facts})
        for payload in cases:
            with self.subTest(payload=payload):
                original = deepcopy(payload)
                self.assertFalse(_report_cache_eligible(json.dumps(payload), False))
                self.assertEqual(payload, original)

    def test_player_and_team_conflicts_are_not_reused(self):
        payload = self.payload('O jogador completou 80 passes.')
        payload['fact_catalog'].append({'id': 'match_players', 'value': [
            {'player_ea_id': 7, 'name': 'Meia', 'stats': {'passes_completed': 5}},
            {'player_ea_id': 8, 'name': 'Colega', 'stats': {'passes_completed': 80}}]})
        payload['report']['observations'][0]['fact_refs'].append('match_players')
        self.assertFalse(_report_cache_eligible(json.dumps(payload), False))
        payload = self.payload('Rival deve melhorar a precisão dos passes.')
        payload['mode'] = 'match'
        payload['fact_catalog'] = [{'id': 'match', 'value': {
            'home': 'Clube', 'away': 'Rival', 'managed_team_side': 'home', 'managed_team_ea_id': 10}}]
        payload['report']['recommendations'] = [{
            'text': 'Rival deve melhorar a precisão dos passes.', 'kind': 'inference', 'fact_refs': ['match']}]
        payload['report']['observations'] = []
        self.assertFalse(_report_cache_eligible(json.dumps(payload), False))


class CommissionCacheReadTests(unittest.TestCase):
    def test_eligibility_audit_reports_limits_and_preserves_database_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cache.sqlite3'
            conn = sqlite3.connect(path)
            conn.execute('CREATE TABLE technical_commission_report_cache(career_id,snapshot_id,mode,scope_key,payload_json)')
            valid = json.dumps(CommissionCacheCoherenceTests().payload('O jogador completou 5 passes.'))
            conn.executemany('INSERT INTO technical_commission_report_cache VALUES(?,?,?,?,?)', [
                (1, 10, 'match_player', 'fixture:100:player:7', valid),
                (1, 11, 'match_player', 'fixture:100:player:7', '{invalid'),
                (2, 20, 'match_player', 'fixture:100:player:7', valid)])
            conn.commit()
            conn.close()
            original = path.read_bytes()
            full = audit_cache_eligibility(path, 1)
            self.assertEqual((full['scanned'], full['eligible'], full['ineligible']), (2, 1, 1))
            self.assertEqual(full['current_eligible'], 1)
            self.assertEqual(full['totalRowsMatched'], 2)
            self.assertFalse(full['truncated'])
            limited = audit_cache_eligibility(path, 1, limit=1)
            self.assertTrue(limited['truncated'])
            self.assertEqual(limited['scanned'], 1)
            empty = audit_cache_eligibility(path, 99)
            self.assertEqual((empty['scanned'], empty['eligible'], empty['ineligible']), (0, 0, 0))
            self.assertFalse(empty['truncated'])
            self.assertEqual(audit_cache_eligibility(path, 1)['scannedRowsSha256'], full['scannedRowsSha256'])
            self.assertEqual(path.read_bytes(), original)

    def test_read_skips_invalid_newer_rows_and_preserves_cache_without_generation(self):
        with sqlite3.connect(':memory:') as conn:
            conn.row_factory = sqlite3.Row
            conn.executescript('''CREATE TABLE snapshots(id,career_id,season_index,import_sequence);
                INSERT INTO snapshots VALUES(9,1,1,0),(10,1,1,1),(11,1,1,2),(12,1,1,3),(20,2,1,1),(30,1,2,1);
                CREATE TABLE technical_commission_report_cache(career_id,snapshot_id,mode,scope_key,
                    model,source_hash,payload_json,generated_at);''')
            payload = CommissionCacheCoherenceTests().payload('O jogador completou 5 passes.')
            context = {'mode': 'match_player', 'facts': payload['fact_catalog']}
            scope = 'fixture:100:player:7'
            source_hash = _report_source_hash(context, 1, 'match_player', scope)
            rows = [
                (1, 9, {**payload, 'report': None}, '2025-12-31', source_hash),
                (1, 10, payload, '2026-01-01', 'old-facts'),
                (1, 11, {**payload, 'report': {**payload['report'], 'observations': 12}}, '2026-01-02', source_hash),
                (1, 11, {**payload, 'mode': 'player'}, '2026-01-03', source_hash),
                (1, 12, payload, '2026-01-04', source_hash),  # future cut
                (2, 20, payload, '2026-01-05', source_hash),  # other career
                (1, 30, payload, '2026-01-06', source_hash),  # other season
            ]
            for career, snapshot, value, stamp, digest in rows:
                conn.execute('INSERT INTO technical_commission_report_cache VALUES(?,?,?,?,?,?,?,?)',
                    (career, snapshot, 'match_player', scope, f'saved-{stamp}', digest, json.dumps(value), stamp))
            conn.commit()
            conn.execute('PRAGMA query_only=ON')
            before = [tuple(row) for row in conn.execute('SELECT * FROM technical_commission_report_cache')]
            with patch('atlas.commission._briefing_facts', return_value=(context, [], scope)), \
                 patch('atlas.commission.resolve_report_model', return_value=('ollama', 'configured', '')), \
                 patch('atlas.commission._with_report_player_statistics', side_effect=lambda c, ctx, p: p), \
                 patch('atlas.commission.ollama_models', side_effect=AssertionError('No model discovery')), \
                 patch('atlas.commission._post_json', side_effect=AssertionError('No provider call')), \
                 patch('atlas.commission.get_commission_report', side_effect=AssertionError('No generation')):
                stale = get_cached_commission_report(conn, 1, 11, 'match_player', 100, 7)
                self.assertEqual(stale['state'], 'stale')
                self.assertTrue(stale['cached'])
                self.assertEqual(stale['snapshot_id'], 10)
                self.assertEqual(stale['model'], 'saved-2026-01-01')
                ready = get_cached_commission_report(conn, 1, 12, 'match_player', 100, 7)
                self.assertEqual(ready['state'], 'ready')
                self.assertEqual(ready['snapshot_id'], 12)
                invalid_only = get_cached_commission_report(conn, 1, 9, 'match_player', 100, 7)
                self.assertEqual(invalid_only['state'], 'missing')
                self.assertFalse(invalid_only['cached'])
                self.assertNotIn('result', invalid_only)
                missing = get_cached_commission_report(conn, 2, 10, 'match_player', 100, 7)
                self.assertEqual(missing['state'], 'missing')
                self.assertFalse(missing['cached'])
                self.assertNotIn('result', missing)
            self.assertEqual([tuple(row) for row in conn.execute('SELECT * FROM technical_commission_report_cache')], before)
