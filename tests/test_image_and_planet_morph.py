import unittest
from unittest.mock import patch
import elo_tools


class ImageAndPlanetMorphTests(unittest.TestCase):
    def test_search_and_project_image_space_disambiguation(self):
        """Testa se consultas espaciais, mesmo contendo o vocativo 'Sol', retornam o astro correto."""
        queries_expected = [
            ("Sol, me mostra a Terra", ("Terra", "Earth")),
            ("me mostra a Terra, Sol", ("Terra", "Earth")),
            ("Sol, mostra Netuno", ("Netuno", "Neptune")),
            ("sistema solar", ("Sistema Solar", "Solar System")),
            ("me mostra o sistema solar, sol", ("Sistema Solar", "Solar System")),
            ("foto do Sol", ("Sol", "Sun")),
        ]
        def wiki_candidate(term, query):
            return [{"title": term, "image_url": "https://example.org/planet.jpg", "source": "Wiki"}]

        self.enterContext(patch.object(elo_tools, "_collect_canonical_wiki_summary", side_effect=wiki_candidate))
        self.enterContext(patch("urllib.request.urlopen", side_effect=OSError("offline")))
        self.enterContext(patch.object(elo_tools, "_create_ddgs_client", return_value=None))
        self.enterContext(patch.object(elo_tools, "_fetch_validated_image", side_effect=lambda candidate: candidate))
        self.enterContext(patch.object(elo_tools, "_verify_image_candidates_with_vision", return_value=None))
        for q, expected_titles in queries_expected:
            with self.subTest(query=q):
                res = elo_tools.search_and_project_image(q)
                self.assertIn("=== PROJEÇÃO HOLOGRÁFICA DE IMAGEM ===", res)
                title_line = next((l for l in res.split("\n") if l.startswith("• Título:")), "")
                self.assertTrue(
                    any(t.lower() in title_line.lower() for t in expected_titles),
                    f"Esperado assunto {expected_titles} na linha de título '{title_line}' (Retorno: {res})"
                )

    def test_project_celestial_body_morph_callback_targets(self):
        """Testa se project_celestial_body dispara o callback planet_morph com o alvo correto."""
        dispatched = []

        def morph_cb(payload):
            dispatched.append(payload)

        elo_tools.set_planet_morph_callback(morph_cb)

        cases = [
            ("Terra", "terra"),
            ("Marte", "marte"),
            ("Saturno", "saturno"),
            ("Júpiter", "jupiter"),
            ("Netuno", "netuno"),
            ("Lua", "lua"),
            ("Sol", "sol"),
            ("Sistema Solar", "sistema_solar"),
        ]

        for body, expected_planet in cases:
            with self.subTest(body=body):
                dispatched.clear()
                res = elo_tools.project_celestial_body(body)
                self.assertIn("=== PROJEÇÃO CELESTE 3D:", res)
                self.assertTrue(len(dispatched) > 0)
                self.assertEqual(dispatched[0].get("planet"), expected_planet)

    def test_project_celestial_body_reset(self):
        """Testa se comandos de restaurar voltam o orbe ao padrão."""
        res = elo_tools.project_celestial_body("voltar ao normal")
        self.assertIn("O orbe foi restaurado imediatamente", res)


if __name__ == "__main__":
    unittest.main()
