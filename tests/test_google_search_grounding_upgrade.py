import types as _pytypes
import unittest
from unittest import mock

import elo_config
import elo_tools


class TestGoogleSearchGroundingUpgrade(unittest.TestCase):
    def setUp(self) -> None:
        elo_config.save_config({"permissions": {"internet": True}})
        if hasattr(elo_tools, "_reset_grounding_cooldown"):
            elo_tools._reset_grounding_cooldown()

    def tearDown(self) -> None:
        if hasattr(elo_tools, "_reset_grounding_cooldown"):
            elo_tools._reset_grounding_cooldown()

    def test_search_web_invokes_google_grounding_even_without_recency_keywords(self):
        grounding_payload = {
            "summary": "A energia solar fotovoltaica converte luz solar em eletricidade usando células de silício.",
            "sources": [
                {
                    "title": "Portal Solar — Como funciona",
                    "link": "https://www.portalsolar.com.br/como-funciona",
                    "snippet": "Guia completo sobre painéis solares.",
                    "domain": "portalsolar.com.br",
                    "source_type": "google_grounding",
                    "published_ts": 0.0,
                    "date": "20/11/2026",
                }
            ],
        }
        ddg_rows = [
            {
                "title": "Resultado genérico DDG",
                "link": "https://example.org/generic",
                "snippet": "Texto curto",
                "domain": "example.org",
                "source_type": "ddgs_text",
                "published_ts": 0.0,
            }
        ]

        with mock.patch.object(elo_tools, "_create_ddgs_client", return_value=object()), \
             mock.patch.object(elo_tools, "_ddgs_text_safe", return_value=ddg_rows), \
             mock.patch.object(elo_tools, "_google_search_grounding", return_value=grounding_payload) as mock_g:
            report = elo_tools.search_web("como funciona energia solar", max_results=3)

        self.assertTrue(mock_g.called, "Expected _google_search_grounding to run for general queries too")
        self.assertIn("[Síntese Google Search Grounding]:", report)
        # Grounding source should outrank generic DDG result
        self.assertLess(
            report.find("Portal Solar — Como funciona"),
            report.find("Resultado genérico DDG"),
        )

    def test_grounding_falls_back_to_next_model_and_backup_api_key_on_429(self):
        calls = []

        class _FakeModels:
            def __init__(self, key):
                self._key = key

            def generate_content(self, model, contents, config):
                calls.append((self._key, model))
                if self._key == "AIzaKey1":
                    raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")
                chunk = _pytypes.SimpleNamespace(
                    web=_pytypes.SimpleNamespace(
                        uri="https://www.bcb.gov.br/estabilidadefinanceira/fechamentodolar",
                        title="bcb.gov.br",
                    )
                )
                cand = _pytypes.SimpleNamespace(
                    grounding_metadata=_pytypes.SimpleNamespace(grounding_chunks=[chunk])
                )
                return _pytypes.SimpleNamespace(
                    text="O dólar comercial fechou cotado em R$ 5,80 segundo o Banco Central.",
                    candidates=[cand],
                )

        class _FakeClient:
            def __init__(self, http_options=None, api_key=None):
                self.models = _FakeModels(api_key)

        with mock.patch.object(elo_config, "get_active_api_key", return_value=("k1", "AIzaKey1")), \
             mock.patch.object(
                 elo_config,
                 "failover_to_next_api_key",
                 side_effect=lambda failed_key, reason_code="rate_limit": (
                     {"id": "k2", "key": "AIzaKey2"} if failed_key == "AIzaKey1" else None
                 ),
             ) as mock_failover, \
             mock.patch("google.genai.Client", _FakeClient):
            res = elo_tools._google_search_grounding("cotação dólar hoje")

        self.assertIsNotNone(res)
        self.assertIn("5,80", res["summary"])
        self.assertEqual(res["sources"][0]["domain"], "bcb.gov.br")
        self.assertTrue(mock_failover.called, "Expected API key failover after 429 on key 1")
        models_tried_key1 = [m for k, m in calls if k == "AIzaKey1"]
        self.assertGreaterEqual(len(models_tried_key1), 2, f"Expected fallback model attempt on key 1, got {calls}")

    def test_grounding_enters_short_cooldown_when_all_keys_exhausted(self):
        attempts = {"n": 0}

        class _Always429Models:
            def generate_content(self, model, contents, config):
                attempts["n"] += 1
                raise RuntimeError("429 RESOURCE_EXHAUSTED")

        class _FakeClient:
            def __init__(self, http_options=None, api_key=None):
                self.models = _Always429Models()

        with mock.patch.object(elo_config, "get_active_api_key", return_value=("k1", "AIzaKey1")), \
             mock.patch.object(elo_config, "failover_to_next_api_key", return_value=None), \
             mock.patch("google.genai.Client", _FakeClient):
            r1 = elo_tools._google_search_grounding("teste cota")
            count_after_first = attempts["n"]
            r2 = elo_tools._google_search_grounding("teste cota 2")
            count_after_second = attempts["n"]

        self.assertIsNone(r1)
        self.assertIsNone(r2)
        self.assertGreater(count_after_first, 0)
        self.assertEqual(
            count_after_second,
            count_after_first,
            "Second immediate call should skip API during 429 cooldown",
        )


if __name__ == "__main__":
    unittest.main()
