"""Testes TDD para Controle Universal de Mídia."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import elo_tools


class TestMediaControl(unittest.TestCase):
    def setUp(self):
        mock_mode = patch.object(elo_tools, "_mock_mode", True, create=True)
        mock_mode.start()
        self.addCleanup(mock_mode.stop)

    def test_control_media_playback_next(self):
        """Testa envio de tecla de próxima música."""
        with patch.object(elo_tools, "_send_windows_media_key", return_value=True) as mock_key:
            res = elo_tools.control_media_playback(action="next")
            self.assertIn("próxima", res.lower())
            mock_key.assert_called_once_with(0xB0, repeat=1)

    def test_control_media_playback_previous_double_tap(self):
        """Testa envio de tecla de voltar música com duplo toque inteligente para pular para a anterior."""
        with patch.object(elo_tools, "_send_windows_media_key", return_value=True) as mock_key:
            res = elo_tools.control_media_playback(action="previous")
            self.assertIn("anterior", res.lower())
            mock_key.assert_called_once_with(0xB1, repeat=2)

    def test_control_media_playback_restart(self):
        """Testa reinício da faixa atual com toque único."""
        with patch.object(elo_tools, "_send_windows_media_key", return_value=True) as mock_key:
            res = elo_tools.control_media_playback(action="restart")
            self.assertIn("reiniciada", res.lower())
            mock_key.assert_called_once_with(0xB1, repeat=1)

    def test_control_media_playback_play_pause(self):
        """Testa envio de tecla de pausar/despausar música."""
        with patch.object(elo_tools, "_send_windows_media_key", return_value=True) as mock_key:
            res = elo_tools.control_media_playback(action="play_pause")
            self.assertTrue("reprodução" in res.lower() or "pausa" in res.lower())
            mock_key.assert_called_once_with(0xB3, repeat=1)

    def test_control_media_playback_volume_system(self):
        """Testa controle de volume mestre do sistema."""
        with patch.object(elo_tools, "_send_windows_media_key", return_value=True) as mock_key:
            res_up = elo_tools.control_media_playback(action="volume_up")
            self.assertIn("aumentado", res_up.lower())
            mock_key.assert_called_with(0xAF, repeat=1)

            res_down = elo_tools.control_media_playback(action="volume_down")
            self.assertIn("reduzido", res_down.lower())
            mock_key.assert_called_with(0xAE, repeat=1)

    def test_windows_volume_uses_endpoint_and_reads_back_the_result(self):
        endpoint = Mock()
        endpoint.GetMasterVolumeLevelScalar.side_effect = [0.8, 1.0]
        endpoint.GetMute.return_value = True
        audio = Mock()
        audio.GetSpeakers.return_value.EndpointVolume = endpoint
        com = Mock()
        with patch.dict(sys.modules, {
            "pythoncom": com,
            "pycaw.pycaw": SimpleNamespace(AudioUtilities=audio),
        }):
            reply = elo_tools.control_media_playback("volume_increase", volume_percent=50)

        self.assertIn("100%", reply)
        self.assertIn("silenciado", reply)
        endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(1.0, None)
        com.CoInitialize.assert_called_once_with()
        com.CoUninitialize.assert_called_once_with()

    def test_chat_routes_volume_commands_locally(self):
        import ws_server

        cases = [
            ("aumente o volume em 50\u202f%", "volume_increase", 50),
            ("coloque o volume do Windows em 35%", "volume_set", 35),
            ("reduza o volume em 25 por cento.", "volume_decrease", 25),
            ("suba o volume para 100%", "volume_set", 100),
            ("aumente o volume", "volume_increase", 10),
            ("abaixe o volume do PC", "volume_decrease", 10),
            ("volume máximo", "volume_max", -1),
            ("qual é o volume do Windows?", "volume_status", -1),
        ]
        for phrase, action, percent in cases:
            with (
                self.subTest(phrase=phrase),
                patch.object(ws_server, "_read_json_body", return_value={
                    "message": phrase, "persona": "jinx", "live_active": True,
                }),
                patch.object(ws_server, "_observe_memory_fact"),
                patch.object(ws_server, "has_active_live_session", return_value=False),
                patch.object(ws_server, "_get_gemini_chat") as gemini,
                patch.object(ws_server, "_json_response") as response,
                patch.object(elo_tools, "control_media_playback", return_value="Volume ajustado.") as media,
            ):
                handler = Mock()
                ws_server._handle_api_chat(handler)
                media.assert_called_once_with(action, volume_percent=percent)
                gemini.assert_not_called()
                response.assert_called_once_with(
                    handler, 200, {"reply": "Volume ajustado.", "routed": "text"},
                )

    def test_chat_routes_clock_locally_and_leaves_contextual_requests_to_provider(self):
        import ws_server

        with patch.object(elo_tools, "get_current_time", return_value="Agora são 10h.") as clock:
            self.assertEqual(ws_server._local_chat_reply("Que horas são?"), "Agora são 10h.")
            clock.assert_called_once_with()

        for text in (
            "Substitua o volume",
            "Aumente o volume da música em 30%",
            "Que horas são em Tóquio?",
            "Qual é o volume e como posso ajustar?",
        ):
            with self.subTest(text=text):
                self.assertIsNone(ws_server._local_chat_reply(text))

    def test_control_media_playback_invalid_action(self):
        """Testa ação inválida de controle de mídia."""
        res = elo_tools.control_media_playback(action="teletransporte")
        self.assertIn("não reconhecida", res.lower())

    def test_soul_has_universal_media_control(self):
        """Verifica se o ULTRON_SOUL.md possui as instruções de controle universal de mídia."""
        soul_text = (ROOT / "ULTRON_SOUL.md").read_text(encoding="utf-8")
        self.assertIn("control_media_playback", soul_text)
        self.assertIn("get_current_song_info", soul_text)

    def test_current_song_info_from_browser(self):
        media = {"source": "YouTube", "status": "playing", "title": "Sunset", "artist": "The Midnight"}
        with (
            patch.object(elo_tools, "_detect_external_playing_music", return_value=media),
            patch("elo_music.is_playing", return_value=False),
        ):
            response = elo_tools.get_current_song_info()
        self.assertIn("Sunset", response)
        self.assertIn("The Midnight", response)

    def test_control_music_hud_visibility_actions(self):
        """Testa comandos de voz para ocultar ou exibir o mini player HUD."""
        res_hide = elo_tools.control_music(action="hide_hud")
        self.assertIn("ocult", res_hide.lower())

        res_show = elo_tools.control_music(action="show_hud")
        self.assertIn("exibi", res_show.lower())


if __name__ == "__main__":
    unittest.main()
