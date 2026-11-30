"""Testes TDD para cadeia de fallback Gemini (Texto + Live) e auto-reconexão Live."""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chatbot_gemini_text
import elo_config
import ws_server


class TestFallbackAndLiveResilience(unittest.TestCase):
    def setUp(self):
        chatbot_gemini_text.reset_model_cooldowns()

    def test_text_model_chain_uses_only_supported_models(self):
        expected = ["gemini-3.7-flash", "gemini-3.8-flash", "gemini-3.6-flash"]
        for primary in (None, "gemini-3.5-flash", "gemini-3.8-live"):
            self.assertEqual(chatbot_gemini_text._build_text_model_chain(primary), expected)
        self.assertEqual(list(elo_config.SUPPORTED_TEXT_MODELS), expected)

    def test_gemini_text_chat_uses_last_fallback_after_quota_errors(self):
        with tempfile.TemporaryDirectory(prefix="elo-fallback-") as tmp:
            data = Path(tmp)
            env_patch = {"ELO_DATA_DIR": str(data)}
            if os.name == "nt" and os.environ.get("SYSTEMROOT"):
                env_patch["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
            with patch.dict(os.environ, env_patch, clear=True):
                old_cfg = elo_config.CONFIG_PATH
                old_env = elo_config.ENV_PATH
                old_soul = elo_config.SOUL_PATH
                elo_config.CONFIG_PATH = data / "config.json"
                elo_config.ENV_PATH = data / ".env.local"
                elo_config.SOUL_PATH = data / "ELO_SOUL.md"
                try:
                    elo_config.add_api_key("AIzaSySingleKeyFallback1111", label="Única", make_active=True, status="available")
                    tried_models = []

                    class FakeChats:
                        def create(self, *, model=None, **kwargs):
                            class FakeSession:
                                def send_message(self_s, contents):
                                    tried_models.append(model)
                                    if model in ("gemini-3.7-flash", "gemini-3.8-flash"):
                                        raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
                                    return SimpleNamespace(text="Resposta via 3.6 Flash!")
                            return FakeSession()

                    class FakeClient:
                        def __init__(self, **kwargs):
                            self.chats = FakeChats()

                    with patch.object(chatbot_gemini_text.genai, "Client", FakeClient):
                        chat = chatbot_gemini_text.GeminiTextChat(persona="elo")
                        reply = chat.ask("Teste de fallback")

                    self.assertEqual(reply, "Resposta via 3.6 Flash!")
                    self.assertEqual(
                        tried_models,
                        ["gemini-3.7-flash", "gemini-3.8-flash", "gemini-3.6-flash"],
                    )
                    self.assertEqual(chat.text_model, "gemini-3.6-flash")
                finally:
                    elo_config.CONFIG_PATH = old_cfg
                    elo_config.ENV_PATH = old_env
                    elo_config.SOUL_PATH = old_soul

    def test_live_model_chain_normalizes_legacy_settings(self):
        for primary in ("gemini-3.8-live", "gemini-3.1-flash-live-preview", None):
            self.assertEqual(ws_server._build_live_model_chain(primary), ["gemini-3.8-live"])

    def test_live_handler_stays_on_supported_model_on_rate_limit(self):
        with tempfile.TemporaryDirectory(prefix="elo-live-fb-") as tmp:
            data = Path(tmp)
            env_patch = {"ELO_DATA_DIR": str(data), "ELO_GOOGLE_API_KEY": "AIzaSyLiveFallbackKey1111"}
            if os.name == "nt" and os.environ.get("SYSTEMROOT"):
                env_patch["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
            with patch.dict(os.environ, env_patch, clear=True):
                tried_live_models = []

                async def fake_run_once(ws, client, model, config, persona, voice, **kwargs):
                    tried_live_models.append(model)
                    if model == "gemini-3.8-live":
                        raise RuntimeError("429 RESOURCE_EXHAUSTED: live quota exceeded")
                    return "browser_closed"

                ws_msgs = []
                fake_ws = SimpleNamespace(
                    path="/",
                    send=lambda txt: ws_msgs.append(json.loads(txt)) or asyncio.sleep(0),
                )
                import google.genai as real_genai
                with patch.object(real_genai, "Client", lambda **kw: SimpleNamespace()), \
                     patch.object(ws_server, "_run_live_session_once", side_effect=fake_run_once), \
                     patch.object(elo_config, "failover_to_next_api_key", return_value=None), \
                     patch("chatbot_gemini_text.load_env_file", lambda: None), \
                     patch("chatbot_gemini_text.load_system_prompt", lambda p: "Neutral"), \
                     patch("elo_tools.get_all_tools", return_value=[]):
                    with self.assertRaisesRegex(RuntimeError, "RESOURCE_EXHAUSTED"):
                        asyncio.run(ws_server._live_handler_scoped(fake_ws))

                self.assertEqual(tried_live_models, ["gemini-3.8-live"])

    def test_live_retries_503_twice_before_reporting_it(self):
        ws = SimpleNamespace(path="/", send=AsyncMock())
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, {"ELO_DATA_DIR": tmp, "ELO_GOOGLE_API_KEY": "test-key"}), \
             patch("google.genai.Client"), \
             patch("chatbot_gemini_text.load_env_file"), \
             patch("chatbot_gemini_text.load_system_prompt", return_value="Neutral"), \
             patch.object(ws_server, "_get_cached_persona_tools", return_value=[]), \
             patch.object(ws_server, "_run_live_session_once", side_effect=RuntimeError("503 UNAVAILABLE")) as run, \
             patch("asyncio.sleep", new_callable=AsyncMock) as delay:
            with self.assertRaisesRegex(RuntimeError, "503"):
                asyncio.run(ws_server._live_handler_scoped(ws))
        self.assertEqual(run.await_count, 3)
        self.assertEqual([c.args[0] for c in delay.await_args_list], [1, 2])

    def test_live_handler_reconnects_silently_when_upstream_gemini_drops(self):
        with tempfile.TemporaryDirectory(prefix="elo-live-reconn-") as tmp:
            data = Path(tmp)
            env_patch = {"ELO_DATA_DIR": str(data), "ELO_GOOGLE_API_KEY": "AIzaSyLiveReconnKey1111"}
            if os.name == "nt" and os.environ.get("SYSTEMROOT"):
                env_patch["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
            with patch.dict(os.environ, env_patch, clear=True):
                calls = []

                async def fake_run_once(ws, client, model, config, persona, voice, **kwargs):
                    calls.append((model, kwargs.get("is_reconnect", False)))
                    if len(calls) == 1:
                        return "upstream_closed"
                    return "browser_closed"

                ws_msgs = []
                fake_ws = SimpleNamespace(
                    path="/",
                    send=lambda txt: ws_msgs.append(json.loads(txt)) or asyncio.sleep(0),
                )
                import google.genai as real_genai
                with patch.object(real_genai, "Client", lambda **kw: SimpleNamespace()), \
                     patch.object(ws_server, "_run_live_session_once", side_effect=fake_run_once), \
                     patch("chatbot_gemini_text.load_env_file", lambda: None), \
                     patch("chatbot_gemini_text.load_system_prompt", lambda p: "Neutral"), \
                     patch("elo_tools.get_all_tools", return_value=[]):
                    asyncio.run(ws_server._live_handler_scoped(fake_ws))

                self.assertEqual(len(calls), 2)
                self.assertFalse(calls[0][1])
                self.assertTrue(calls[1][1])
                self.assertTrue(any(m.get("type") == "live_reconnecting" for m in ws_msgs))


if __name__ == "__main__":
    unittest.main()
