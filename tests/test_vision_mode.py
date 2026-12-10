import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import elo_tools
import elo_config


class VisionModeTests(unittest.TestCase):
    def setUp(self):
        elo_config.save_config({"permissions": {"computer": True, "files": True, "internet": True, "browser": True, "terminal": True, "media": True}})
        elo_tools.set_screen_vision_active(False)
        elo_tools.set_camera_vision_active(False)
        elo_tools.set_latest_uploaded_document(None)

    def test_screen_vision_activation_toggle_states(self):
        # When inactive, starting requests monitor/window selection
        msg_start = elo_tools.toggle_screen_vision(True)
        self.assertIn("seletor", msg_start.lower())
        self.assertTrue(elo_tools.is_screen_vision_active())

        # When already active, calling toggle_screen_vision(True) acknowledges active stream
        msg_already = elo_tools.toggle_screen_vision(True)
        self.assertIn("já está ativo", msg_already.lower())

        # Disabling screen vision stops it cleanly
        msg_stop = elo_tools.toggle_screen_vision(False)
        self.assertIn("encerrado", msg_stop.lower())
        self.assertFalse(elo_tools.is_screen_vision_active())

    def test_camera_vision_toggle_states_and_callbacks(self):
        cb_events = []
        elo_tools.set_camera_toggle_callback(lambda enable: cb_events.append(enable))

        # Activating webcam
        msg_start = elo_tools.toggle_camera_vision(True)
        self.assertIn("ativada", msg_start.lower())
        self.assertTrue(elo_tools.is_camera_vision_active())
        self.assertEqual(cb_events, [True])

        # Calling while active acknowledges webcam is already projected in the corner
        msg_already = elo_tools.toggle_camera_vision(True)
        self.assertIn("já está ligada", msg_already.lower())

        # Deactivating webcam
        msg_stop = elo_tools.toggle_camera_vision(False)
        self.assertIn("desligada", msg_stop.lower())
        self.assertFalse(elo_tools.is_camera_vision_active())
        self.assertEqual(cb_events, [True, False])

    def test_latest_uploaded_document_tool_and_retrieval(self):
        # When empty
        msg_empty = elo_tools.get_latest_uploaded_document()
        self.assertIn("nenhum documento", msg_empty.lower())

        # When populated via chatbot processing
        import chatbot_gemini_text
        fake_pdf = b"%PDF-1.4 sample content"
        import base64
        att = {
            "name": "relatorio_financeiro.pdf",
            "type": "application/pdf",
            "size": len(fake_pdf),
            "data": "data:application/pdf;base64," + base64.b64encode(fake_pdf).decode('utf-8')
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Analise o balanço", att)
        self.assertIsNotNone(part)

        # Elo can inspect the latest uploaded document via tool
        doc_info = elo_tools.get_latest_uploaded_document()
        self.assertIn("relatorio_financeiro.pdf", doc_info)
        self.assertIn("application/pdf", doc_info)
        self.assertIn("Analise o balanço", doc_info)

    def test_live_session_bridge_threadsafe(self):
        import asyncio
        import ws_server
        from google.genai import types

        received_turns = []
        class FakeLiveSession:
            async def send_client_content(self, turns, turn_complete):
                received_turns.extend(turns)

        loop = asyncio.new_event_loop()
        try:
            bridge = ws_server._ActiveLiveSession(FakeLiveSession(), loop)
            ws_server._register_live_session(bridge)

            c = types.Content(role="user", parts=[types.Part.from_text(text="Teste de turno")])
            
            # Executa broadcast e roda o loop para processar a corrotina
            ws_server.broadcast_live_turns_threadsafe([c])
            loop.run_until_complete(asyncio.sleep(0.05))

            self.assertEqual(len(received_turns), 1)
            self.assertEqual(received_turns[0].parts[0].text, "Teste de turno")

            ws_server._unregister_live_session(bridge)
        finally:
            loop.close()

    def test_computer_screenshot_captures_bytes_and_meta(self):
        from PIL import Image

        image = Image.new("RGB", (64, 32), "blue")
        engine = Mock()
        engine.find_window.return_value = {"hwnd": 987654, "title": "Janela de teste"}

        def capture(hwnd, *, output_path, **options):
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path)
            return image

        engine.capture_window.side_effect = PermissionError("cache de teste indisponível")
        elo_tools.clear_last_computer_screenshot()
        self.addCleanup(elo_tools.clear_last_computer_screenshot)
        with tempfile.TemporaryDirectory() as data_dir, \
                patch.dict(os.environ, {"ELO_DATA_DIR": data_dir}), \
                patch.object(elo_tools, "_get_computer_engine", return_value=engine), \
                patch.object(elo_tools, "_on_image_hud", None):
            self.assertIn("erro", elo_tools.computer_screenshot().lower())
            engine.capture_window.side_effect = capture
            self.assertIn("sucesso", elo_tools.computer_screenshot().lower())
            shot_bytes, meta = elo_tools.get_last_computer_screenshot()
            self.assertGreater(len(shot_bytes), 100)
            self.assertEqual((meta["width"], meta["height"]), (64, 32))
            self.assertEqual(Path(meta["path"]).parent, Path(data_dir).resolve() / "cache" / "sol_vision")
            elo_tools.clear_last_computer_screenshot()
        shot_cleared, _ = elo_tools.get_last_computer_screenshot()
        self.assertIsNone(shot_cleared)

    def test_vision_content_part_serialization(self):
        from google.genai import types
        fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        part = types.Part.from_bytes(data=fake_jpeg, mime_type="image/jpeg")
        self.assertIsNotNone(part.inline_data)
        self.assertEqual(part.inline_data.mime_type, "image/jpeg")
        c = types.Content(
            role="user",
            parts=[
                part,
                types.Part.from_text(text="[Captura de tela]"),
            ]
        )
        self.assertEqual(len(c.parts), 2)


if __name__ == "__main__":
    unittest.main()
