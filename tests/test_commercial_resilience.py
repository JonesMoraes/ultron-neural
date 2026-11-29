"""
Testes de resiliência comercial para Elo:
1. Manipulação do endpoint de webcam (/api/camera/toggle e eventos)
2. Uploads de arquivos malformados e corrompidos em /api/chat e process_chat_attachment
3. Estresse e desconexão limpa de sessão Live WebSocket
4. Resiliência e tratamento de erros na execução de ferramentas (tools)
"""
import asyncio
import base64
import ctypes
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import elo_config
import elo_tools
import chatbot_gemini_text
import ws_server


class WebcamResilienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()
        elo_config.save_config({
            "permissions": {
                "computer": True, "files": True, "internet": True,
                "browser": True, "terminal": True, "media": True
            }
        })
        elo_tools.set_camera_vision_active(False)
        elo_tools.set_screen_vision_active(False)

    def tearDown(self):
        elo_tools.set_camera_vision_active(False)
        elo_tools.set_screen_vision_active(False)
        self.env.stop()
        self.temp.cleanup()

    def test_camera_toggle_enables_and_disables(self):
        cb_events = []
        elo_tools.set_camera_toggle_callback(lambda active: cb_events.append(active))

        # Ativa webcam
        res_enable = elo_tools.toggle_camera_vision(True)
        self.assertTrue(elo_tools.is_camera_vision_active())
        self.assertIn("ativada", res_enable.lower())
        self.assertEqual(cb_events, [True])

        # Chamada redundante quando já ativa
        res_already = elo_tools.toggle_camera_vision(True)
        self.assertIn("já está ligada", res_already.lower())
        self.assertTrue(elo_tools.is_camera_vision_active())

        # Desativa webcam
        res_disable = elo_tools.toggle_camera_vision(False)
        self.assertFalse(elo_tools.is_camera_vision_active())
        self.assertTrue("desligada" in res_disable.lower() or "encerrado" in res_disable.lower())
        self.assertEqual(cb_events, [True, False])

    def test_camera_toggle_denied_when_computer_permission_disabled(self):
        elo_config.save_config({"permissions": {"computer": False}})
        res = elo_tools.toggle_camera_vision(True)
        self.assertIn("erro", res.lower())
        self.assertIn("computer", res.lower())
        self.assertFalse(elo_tools.is_camera_vision_active())

    def test_camera_stopped_event_resets_state_cleanly(self):
        elo_tools.set_camera_vision_active(True)
        self.assertTrue(elo_tools.is_camera_vision_active())

        # Simula recepção do evento camera_stopped vindo do cliente
        elo_tools.set_camera_vision_active(False)
        self.assertFalse(elo_tools.is_camera_vision_active())


class MalformedAttachmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()
        elo_tools.set_latest_uploaded_document(None)

    def tearDown(self):
        elo_tools.set_latest_uploaded_document(None)
        self.env.stop()
        self.temp.cleanup()

    def test_corrupt_base64_does_not_raise(self):
        malformed_att = {
            "name": "corrupt.png",
            "type": "image/png",
            "data": "not-valid-base64-data-!@#$%^&*"
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Analise esta imagem", malformed_att)
        self.assertIsNone(part)
        self.assertIn("não foi possível decodificar", prompt.lower())

    def test_missing_data_field_handled_cleanly(self):
        att_without_data = {
            "name": "empty.pdf",
            "type": "application/pdf"
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Analise este PDF", att_without_data)
        self.assertIsNone(part)
        self.assertEqual(prompt, "Analise este PDF")

    def test_non_dict_attachment_handled_cleanly(self):
        part, prompt = chatbot_gemini_text.process_chat_attachment("Mensagem", "invalid_string_attachment")
        self.assertIsNone(part)
        self.assertEqual(prompt, "Mensagem")

        part_list, prompt_list = chatbot_gemini_text.process_chat_attachment("Mensagem", [1, 2, 3])
        self.assertIsNone(part_list)
        self.assertEqual(prompt_list, "Mensagem")

    def test_missing_name_defaults_to_arquivo(self):
        valid_b64 = base64.b64encode(b"hello world").decode("utf-8")
        att_no_name = {
            "type": "text/plain",
            "data": valid_b64
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Leia:", att_no_name)
        self.assertIsNone(part)
        self.assertIn("arquivo", prompt.lower())
        self.assertIn("hello world", prompt)

    def test_malformed_mcp_json_does_not_crash(self):
        bad_json_bytes = b"{{{ invalid json content ..."
        att = {
            "name": "test_mcp.json",
            "type": "application/json",
            "data": base64.b64encode(bad_json_bytes).decode("utf-8")
        }
        # Não deve lançar json.JSONDecodeError
        part, prompt = chatbot_gemini_text.process_chat_attachment("Conecte:", att)
        self.assertIsNone(part)
        self.assertIn("invalid json content", prompt)


class ToolErrorHandlingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()
        elo_config.save_config({
            "permissions": {
                "computer": True, "files": True, "internet": True,
                "browser": True, "terminal": True, "media": True
            }
        })

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_execute_nonexistent_tool_returns_clean_error(self):
        res = elo_tools.execute_tool_by_name("ferramenta_inexistente_xyz", {})
        self.assertTrue(res.startswith("Erro"))
        self.assertIn("ferramenta_inexistente_xyz", res)

    def test_execute_tool_with_invalid_arg_types_returns_clean_error(self):
        # Passa argumentos inválidos para uma ferramenta real
        res = elo_tools.execute_tool_by_name("read_file", {"caminho_inexistente_kwarg": 123})
        self.assertTrue(res.startswith("Erro"))
        self.assertIn("read_file", res)

    def test_tool_raising_exception_is_caught_and_reported(self):
        # Simula ferramenta que lança exceção arbitrária
        with patch.dict(elo_tools.TOOL_REGISTRY, {"failing_tool": MagicMock(side_effect=RuntimeError("Falha simulada"))}):
            res = elo_tools.execute_tool_by_name("failing_tool", {})
            self.assertTrue(res.startswith("Erro"))
            self.assertIn("Falha simulada", res)

    def test_tool_permission_denied_returns_clean_string(self):
        elo_config.save_config({"permissions": {"files": False}})
        # write_file é protegida pelo grupo files
        res = elo_tools.write_file(str(Path(self.temp.name) / "test.txt"), "conteudo")
        self.assertTrue(res.startswith("Erro"))
        self.assertIn("permissão files", res.lower())

    def test_get_latest_uploaded_document_registered_in_tool_registry(self):
        """Verifica se get_latest_uploaded_document está registrada no TOOL_REGISTRY."""
        self.assertIn("get_latest_uploaded_document", elo_tools.TOOL_REGISTRY)
        res = elo_tools.execute_tool_by_name("get_latest_uploaded_document", {})
        self.assertIsInstance(res, str)


class ConfigResilienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_get_config_resilient_to_unreadable_vault(self):
        """get_config() deve tratar cofre ilegível sem lançar RuntimeError para o caller."""
        with patch("elo_config.read_secrets", side_effect=RuntimeError("O cofre local está ilegível")):
            cfg = elo_config.get_config()
            self.assertFalse(cfg["has_api_key"])
            self.assertEqual(cfg["mcp_servers"], [])

    def test_save_config_can_clear_api_key(self):
        """save_config com gemini_api_key='' deve limpar a chave existente no cofre."""
        elo_config.save_config({"gemini_api_key": "test_key_12345"})
        self.assertTrue(elo_config.get_config()["has_api_key"])

        elo_config.save_config({"gemini_api_key": ""})
        self.assertFalse(elo_config.get_config()["has_api_key"])


class LiveSessionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_missing_api_key_returns_clean_ws_error(self):
        elo_config.save_config({"gemini_api_key": ""})
        # Verifica se ws_server fecha com erro claro quando não há chave
        class MockSocket:
            def __init__(self):
                self.messages = []
                self.closed = False
                self.request = SimpleNamespace(path="/?persona=elo")

            async def send(self, data):
                self.messages.append(json.loads(data))

            async def close(self, code=1000, reason=""):
                self.closed = True

        sock = MockSocket()
        with patch("secret_store.read_secrets", return_value={"google_key": ""}):
            asyncio.run(ws_server._live_handler(sock))

        errors = [m for m in sock.messages if m.get("type") == "error"]
        self.assertGreaterEqual(len(errors), 1)
        msg_str = (errors[0].get("code", "") + " " + errors[0].get("message", "")).lower()
        self.assertTrue("chave" in msg_str or "key" in msg_str or "api" in msg_str)


class FrozenRuntimeAndStabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_desktop_app_ensures_safe_stdio_streams_when_windowed_console_is_none(self):
        import elo_desktop_app

        orig_out, orig_err = sys.stdout, sys.stderr
        try:
            sys.stdout = None
            sys.stderr = None
            log_path = elo_desktop_app.ensure_stdio_streams()
            self.assertIsNotNone(sys.stdout)
            self.assertIsNotNone(sys.stderr)
            print("linha de diagnostico segura", flush=True)
            sys.stderr.write("erro controlado de teste\n")
            sys.stderr.flush()
            self.assertTrue(Path(log_path).is_file())
            content = Path(log_path).read_text(encoding="utf-8")
            self.assertIn("linha de diagnostico segura", content)
        finally:
            for stream in (sys.stdout, sys.stderr):
                if stream not in (orig_out, orig_err, None):
                    try:
                        stream.close()
                    except Exception:
                        pass
            sys.stdout = orig_out
            sys.stderr = orig_err

    def test_desktop_app_focus_window_uses_64bit_ctypes_handles(self):
        desktop_src = (ROOT / "elo_desktop_app.py").read_text(encoding="utf-8")
        self.assertNotIn("ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)", desktop_src)
        self.assertIn("wintypes.HWND", desktop_src)
        self.assertIn("wintypes.LPARAM", desktop_src)

    def test_ws_server_retry_bind_sync_recovers_from_transient_eaddrinuse(self):
        import errno

        attempts = {"count": 0}

        def flaky_bind():
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise OSError(errno.EADDRINUSE, "Address already in use")
            return "bound-server"

        result = ws_server._retry_bind_sync(flaky_bind, attempts=5, delay=0.01)
        self.assertEqual(result, "bound-server")
        self.assertEqual(attempts["count"], 3)

    def test_memory_auto_compact_preserves_jinx_persona_scope(self):
        import elo_memory

        completed = {"done": False}
        observed_personas = []

        def fake_compact(keep_recent=elo_memory.KEEP_RECENT_TURNS, client=None):
            observed_personas.append(elo_memory.current_persona())
            completed["done"] = True
            return True

        elo_memory._is_compacting = False
        with patch.object(elo_memory, "compact_session", side_effect=fake_compact), \
             elo_memory.persona_scope("jinx"):
            elo_memory.auto_compact()
            deadline = __import__("time").monotonic() + 2.0
            while not completed["done"] and __import__("time").monotonic() < deadline:
                __import__("time").sleep(0.02)

        self.assertEqual(observed_personas, ["jinx"])

    def test_run_python_code_never_respawns_frozen_exe(self):
        elo_config.save_config({"permissions": {"terminal": True}})

        with patch.object(elo_tools.sys, "frozen", True, create=True), \
             patch.object(elo_tools.shutil, "which", return_value=None), \
             patch.object(elo_tools.subprocess, "run", side_effect=AssertionError("Frozen build must never call sys.executable")):
            out = elo_tools.run_python_code("print(6 * 7)")

        self.assertIn("42", out)
        self.assertIn("Código 0", out)

    def test_preview_and_open_local_file_handles_rgba_and_pdf_fallback_cleanly(self):
        from PIL import Image

        allowed = Path(self.temp.name) / "docs"
        allowed.mkdir()
        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(allowed)]})

        rgba_path = allowed / "selo.png"
        Image.new("RGBA", (64, 64), (255, 180, 0, 128)).save(rgba_path, format="PNG")
        events = []
        elo_tools.set_local_media_hud_callback(events.append)
        self.addCleanup(elo_tools.set_local_media_hud_callback, None)
        res_img = elo_tools.preview_and_open_local_file(str(rgba_path), open_file=False)
        self.assertIn("MINIATURA HOLOGRÁFICA LOCAL GERADA", res_img)
        self.assertTrue(events[-1]["thumbnail"].startswith("data:image/png;base64,"))

        pdf_path = allowed / "scan.pdf"
        buf = io.BytesIO()
        Image.new("RGB", (200, 150), (245, 245, 245)).save(buf, format="PDF")
        pdf_path.write_bytes(buf.getvalue())

        real_import = __import__

        def block_pymupdf(name, *args, **kwargs):
            if name in ("pymupdf", "fitz"):
                raise ImportError("pymupdf mocked missing")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=block_pymupdf):
            res_pdf = elo_tools.preview_and_open_local_file(str(pdf_path), open_file=False)
        self.assertIn("MINIATURA HOLOGRÁFICA LOCAL GERADA", res_pdf)
        self.assertTrue(events[-1]["thumbnail"].startswith("data:image/jpeg;base64,"))
        # PDF file handle must be released so deletion works cleanly on Windows
        pdf_path.unlink()

    def test_computer_use_engine_caches_desktop_handle_and_sets_64bit_signatures(self):
        import importlib.util

        engine_path = ROOT / "tools" / "computer-use" / "engine.py"
        spec = importlib.util.spec_from_file_location("cu_engine_test", engine_path)
        cu_engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cu_engine)

        self.assertEqual(cu_engine.gdi32.CreateCompatibleDC.restype, ctypes.c_void_p)
        self.assertEqual(cu_engine.user32.GetDC.restype, ctypes.c_void_p)
        if os.name == "nt":
            cu_engine._DEFAULT_DESKTOP_HANDLE = None
            with patch.object(cu_engine.user32, "OpenDesktopW", return_value=123456) as open_mock, \
                 patch.object(cu_engine.user32, "SetThreadDesktop", return_value=1):
                h1 = cu_engine.ensure_default_desktop()
                h2 = cu_engine.ensure_default_desktop()
                h3 = cu_engine.ensure_default_desktop()
            self.assertEqual(h1, 123456)
            self.assertEqual(h2, 123456)
            self.assertEqual(h3, 123456)
            self.assertEqual(open_mock.call_count, 1)


class ChatModelTimeoutAndFallbackTests(unittest.TestCase):
    def setUp(self):
        chatbot_gemini_text.reset_model_cooldowns()
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        self.env.start()
        for k in ("ELO_GOOGLE_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ELO_GEMINI_MODEL", "ELO_GEMINI_TEXT_MODEL"):
            os.environ.pop(k, None)
        elo_config.save_config({
            "app_settings": {"text_model": "gemini-3.7-flash", "live_model": "gemini-3.8-live"}
        })

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_single_key_falls_back_through_36_35_and_35_flash_lite_on_quota_or_timeout(self):
        key1 = "AIzaSySingleKeyForFallback11111"
        elo_config.add_api_key(key1, label="Principal", make_active=True, status="available")

        seen_http_opts = []
        attempted_models = []

        class FakeChats:
            def create(self, *, model=None, config=None, history=None):
                class FakeSession:
                    def send_message(self, contents):
                        attempted_models.append(model)
                        if model == "gemini-3.7-flash":
                            raise RuntimeError("429 RESOURCE_EXHAUSTED: free tier limit exceeded")
                        if model == "gemini-3.8-flash":
                            raise TimeoutError("504 Gateway Timeout")
                        if model == "gemini-3.6-flash":
                            return SimpleNamespace(text="Resposta entregue pelo 3.6-flash.")
                        raise AssertionError(f"Modelo inesperado: {model}")
                return FakeSession()

        class FakeClient:
            def __init__(self, *, api_key=None, http_options=None, **kwargs):
                seen_http_opts.append(http_options or {})
                self.chats = FakeChats()

        with patch.object(chatbot_gemini_text.genai, "Client", FakeClient):
            chat = chatbot_gemini_text.GeminiTextChat(persona="elo")
            reply = chat.ask("Tudo bem?")

        self.assertEqual(reply, "Resposta entregue pelo 3.6-flash.")
        self.assertEqual(
            attempted_models,
            ["gemini-3.7-flash", "gemini-3.8-flash", "gemini-3.6-flash"],
        )
        self.assertGreaterEqual(len(seen_http_opts), 1)
        self.assertGreater(int(seen_http_opts[0].get("timeout", 0)), 0)
        self.assertEqual((seen_http_opts[0].get("retry_options") or {}).get("attempts"), 1)

        # Não deve deixar a única chave ativa marcada como rate_limit se o fallback respondeu
        cfg = elo_config.get_config()
        self.assertEqual(cfg["api_key_bank"]["keys"][0]["status"], "available")

    def test_default_chat_model_falls_back_from_38_to_37_to_36_on_503_or_overload(self):
        elo_config.save_config({
            "app_settings": {"text_model": "gemini-3.8-flash", "live_model": "gemini-3.8-live"}
        })
        key1 = "AIzaSySingleKeyForFallback38to37to36"
        elo_config.add_api_key(key1, label="Principal", make_active=True, status="available")

        attempted_models = []

        class FakeChats:
            def create(self, *, model=None, config=None, history=None):
                class FakeSession:
                    def send_message(self, contents):
                        attempted_models.append(model)
                        if model == "gemini-3.8-flash":
                            raise RuntimeError("503 The model is overloaded. Please try again later.")
                        if model == "gemini-3.7-flash":
                            raise RuntimeError("500 Internal Server Error")
                        if model == "gemini-3.6-flash":
                            return SimpleNamespace(text="Resposta entregue pelo 3.6-flash com sucesso.")
                        raise AssertionError(f"Modelo inesperado: {model}")
                return FakeSession()

        class FakeClient:
            def __init__(self, *, api_key=None, http_options=None, **kwargs):
                self.chats = FakeChats()

        with patch.object(chatbot_gemini_text.genai, "Client", FakeClient):
            chat = chatbot_gemini_text.GeminiTextChat(persona="elo")
            reply = chat.ask("Olá!")

        self.assertEqual(reply, "Resposta entregue pelo 3.6-flash com sucesso.")
        self.assertEqual(
            attempted_models,
            ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash"],
        )

    def test_multi_key_tries_reserve_key_before_downgrading_model_then_falls_back_if_both_exhausted(self):
        k1 = "AIzaSyMultiKeyFirst111111111111"
        k2 = "AIzaSyMultiKeySecond22222222222"
        elo_config.add_api_key(k1, label="Chave 1", make_active=True, status="available")
        elo_config.add_api_key(k2, label="Chave 2", make_active=False, status="available")

        calls = []

        class FakeChats:
            def __init__(self, key):
                self.key = key

            def create(self, *, model=None, config=None, history=None):
                key = self.key
                class FakeSession:
                    def send_message(self, contents):
                        calls.append((key, model))
                        if model == "gemini-3.7-flash":
                            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
                        if model == "gemini-3.8-flash":
                            return SimpleNamespace(text="Resposta via 3.8-flash na chave reserva.")
                        raise AssertionError(f"Chamada inesperada: {(key, model)}")
                return FakeSession()

        class FakeClient:
            def __init__(self, *, api_key=None, http_options=None, **kwargs):
                self.chats = FakeChats(api_key)

        with patch.object(chatbot_gemini_text.genai, "Client", FakeClient):
            chat = chatbot_gemini_text.GeminiTextChat(persona="elo")
            reply = chat.ask("Teste multi-chave")

        self.assertEqual(reply, "Resposta via 3.8-flash na chave reserva.")
        self.assertEqual(
            calls,
            [(k1, "gemini-3.7-flash"), (k2, "gemini-3.7-flash"), (k2, "gemini-3.8-flash")],
        )


if __name__ == "__main__":
    unittest.main()
