"""Saved reports must satisfy current evidence rules even within one version."""
import json
import unittest

from atlas.commission import REPORT_VERSION, _report_cache_eligible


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
