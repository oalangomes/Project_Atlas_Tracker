import unittest

from atlas.individual_dossier import DossierEvidenceError
from tests.qualify_analytical_dossier import SECTIONS, _briefing, _excerpt, _native_examples, _sections, _window_excerpt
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

    def test_interpretive_sections_use_the_provided_source_catalog(self):
        result = {key: {"texto": "Interpretacao apoiada no recorte.", "fontes": ["comissao"]} for key in SECTIONS}
        self.assertEqual(_sections(result, {"comissao"}), result)
        result["hipotese"]["fontes"] = ["fonte_ausente"]
        with self.assertRaisesRegex(DossierEvidenceError, "invalid_section_source"):
            _sections(result, {"comissao"})

    def test_native_examples_keep_form_windows_and_overall_separate(self):
        packets = {
            "comissao": {"items": [{"value": {"player": {"moment": "Em alta", "season_rating": 7.85,
                                                         "appearances": 15, "minutes": 980,
                                                         "valid_form_games": 15, "recent_rating": 8.38,
                                                         "recent_appearances": 5}}}]},
            "producao": {"items": [{"value": {"matchstats": {"covered_participants": 23,
                                                             "values": {"minutes_played": 1512, "npk_goals": 8},
                                                             "coverage": {"npk_goals": 23}}}}]},
            "mensal": {"items": [{"value": {"months": [{"month": "2026-12", "partial": True,
                                                        "minutes": 198, "matchesWithRating": 3,
                                                        "superiorOpponents": []}]}}]},
            "atributos": {"items": []},
            "janelas": {"items": [{"value": {"from_date": "2026-11-01", "through_date": "2026-12-17",
                                              "appearances": 8, "averageRating": 7.76,
                                              "matchstats": {"per90": {"npk_xg_per90": {"value": 1.19,
                                                                                        "minutes": 464}}}}}]},
            "cadastro": {"items": [{"value": {"values": [{"value": 73, "snapshot_id": 174},
                                                         {"value": 74, "snapshot_id": 179}]}}]},
        }
        block = "\n".join(_native_examples(packets))
        self.assertIn("O histórico soma 15 atuações e 980 min", block)
        self.assertIn("7,85 em 15 atuações válidas e 8,38 nas 5 mais recentes", block)
        self.assertIn("23 atuações e 1512 min. 8 gols sem pênalti (23 jogos cobertos)", block)
        self.assertIn("NPK-xG/90 1,19 em 464 min", block)
        self.assertIn("2026-12 (parcial).** 198 min e 3 atuações com nota", block)
        self.assertIn("73 em H/174 e 74 em H/179", block)

    def test_interpretation_can_cite_a_number_with_its_sample(self):
        result = {key: {"texto": "Os oito gols sem pênalti pertencem às 23 atuações MatchStats.",
                        "fontes": ["producao"]} for key in SECTIONS}
        self.assertEqual(_sections(result, {"producao"}), result)

    def test_analytical_brief_carries_values_and_receipt_labels_without_technical_ids(self):
        item = {"selector": {"evidence_id": "E5"}, "metric_id": "player.performance", "coverage": "partial",
                "denominator": {"fixtures_with_matchstats": 23}, "value": {"player_id": 259677,
                "matchstats": {"covered_participants": 23, "values": {"minutes_played": 1512,
                                                                                "key_passes": 46},
                             "coverage": {"key_passes": 23},
                             "per90": {"key_passes_per90": {"value": 2.74, "minutes": 1512}}}}}
        brief = _briefing({"producao": {"status": "partial", "items": [item], "warnings": ["limitacao"]}}, [])
        for fact in ('"referencia":"E5"', '"metrica":"player.performance"', '"cobertura":"partial"', '"limitacao"',
                     '"fixtures_with_matchstats":23', '"minutos_validos":1512', '"valor":2.74', '"valor":46'):
            self.assertIn(fact, brief)
        self.assertNotIn("259677", brief)
        self.assertNotIn("player_id", brief)

    def test_window_and_attribute_excerpts_preserve_magnitudes(self):
        self.assertEqual(_excerpt("atributos", {"attributes": {"vision": 76, "short_passing": 77}})["atributos"],
                         {"vision": 76, "short_passing": 77})
        row = {"from_date": "2026-11-01", "through_date": "2026-12-17", "averageRating": 7.76, "appearances": 8,
               "minutes": 535, "matchstats": {"covered_participants": 7, "values": {"minutes_played": 464},
                                             "per90": {"npk_xg_per90": {"value": 1.19, "minutes": 464}}}}
        result = _window_excerpt(row)
        self.assertEqual(result["periodo"], ["2026-11-01", "2026-12-17"])
        self.assertEqual(result["uniao_por_partida"], {"media_aritmetica_de_nota": 7.76, "atuacoes": 8, "minutos": 535})
        self.assertEqual(result["matchstats"]["taxas_por_90_min"]["NPK-xG"], {"valor": 1.19, "minutos_validos": 464})
