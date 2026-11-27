"""Testes unitários para validação do Gemini 3.8 Live e Extended Thinking."""
import unittest
from unittest.mock import MagicMock
from elo_config import SUPPORTED_LIVE_MODELS, _probe_live_model
from elo_tools import get_all_tools, TOOL_REGISTRY


class TestLiveExtendedThinking(unittest.TestCase):
    def test_supported_live_models_match_voice_endpoint(self):
        self.assertEqual(SUPPORTED_LIVE_MODELS, ("gemini-3.8-live",))

    def test_probe_live_model_signature_and_fallback(self):
        # Mock client without live.connect
        fake_client = MagicMock()
        fake_client.aio.live.connect = None
        ok, exc = _probe_live_model(fake_client, "gemini-3.8-live-extended-thinking")
        self.assertFalse(ok)
        self.assertIsNone(exc)

    def test_tools_registry_no_duplicates_in_get_all_tools(self):
        tools = get_all_tools()
        names = [fn.__name__ for fn in tools]
        unique_names = set(names)
        self.assertEqual(
            len(names),
            len(unique_names),
            f"Funções duplicadas encontradas: {[n for n in names if names.count(n) > 1]}"
        )


if __name__ == "__main__":
    unittest.main()
