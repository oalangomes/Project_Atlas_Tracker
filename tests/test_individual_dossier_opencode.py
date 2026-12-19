import unittest

from tests.qualify_individual_dossier_opencode import SUMMARY_QUERY, _brief


class IndividualDossierBriefTests(unittest.TestCase):
    def test_brief_withholds_the_summary_required_from_mcp(self):
        facts = {
            "perfil": {"value": {"display_name": "Alex Robertson", "primary_position": "CAM",
                                 "alternate_positions": ["CM"]}},
            "evolucao": {"value": []},
            "uniao_partidas": {"value": 24},
            "elegiveis": {"value": 29},
            "exports_clube": {"value": {"complete": 27}},
        }
        for window in ("janela_anterior", "janela_recente"):
            facts[window] = {"value": {"matchstats": {"per90": {"npk_xg_per90": {"value": 0.5}}}}}

        brief = _brief(facts)

        self.assertIn(f'"snapshot_id": {SUMMARY_QUERY["snapshot_id"]}', brief)
        self.assertIn("consulte snapshot_history", brief)
        self.assertIn("consulte matchstats", brief)
        self.assertNotIn("weighted_rating_15_minutes", brief)
        self.assertNotIn("taxas_por_90", brief)
