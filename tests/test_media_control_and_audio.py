"""Testes TDD para Controle Universal de Mídia e Spotify Inteligente."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import elo_tools


class TestMediaControlAndSpotify(unittest.TestCase):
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

    def test_control_media_playback_volume_spotify_isolated(self):
        """Testa controle de volume isolado do Spotify sem alterar som do Windows."""
        with patch.object(elo_tools, "_adjust_spotify_app_volume", return_value=(True, "Volume interno do Spotify Desktop aumentado em 20% (sem alterar o som do PC).")) as mock_vol:
            res = elo_tools.control_media_playback(action="volume_up_spotify")
            self.assertIn("spotify desktop aumentado", res.lower())
            mock_vol.assert_called_once_with("up")

        with patch.object(elo_tools, "_adjust_spotify_app_volume", return_value=(True, "Volume interno do Spotify Desktop reduzido em 20% (sem alterar o som do PC).")) as mock_vol:
            res = elo_tools.control_media_playback(action="volume_down", target="spotify")
            self.assertIn("spotify desktop reduzido", res.lower())
            mock_vol.assert_called_once_with("down")

    def test_control_media_playback_invalid_action(self):
        """Testa ação inválida de controle de mídia."""
        res = elo_tools.control_media_playback(action="teletransporte")
        self.assertIn("não reconhecida", res.lower())

    def test_play_spotify_desktop_target(self):
        """Testa abertura do Spotify direcionada para o aplicativo Desktop com resolução de artista/faixa."""
        with (
            patch.object(elo_tools, "open_application", return_value="Abrindo Spotify") as mock_open,
            patch.object(elo_tools, "_is_spotify_desktop_running", return_value=False),
            patch("elo_spotify_cli.is_cli_available", return_value=False),
            patch("elo_tools.threading.Thread"),
        ):
            with patch.object(elo_tools, "_resolve_spotify_query", return_value={"kind": "artist", "id": "4oa7ETNZH1ivfzFkCGVZlR", "app_uri": "spotify:artist:4oa7ETNZH1ivfzFkCGVZlR", "web_url": "https://open.spotify.com/artist/4oa7ETNZH1ivfzFkCGVZlR", "title": "Milionário & José Rico"}):
                res = elo_tools.play_spotify(query="Milionário e José Rico", target="app")
                self.assertIn("aplicativo", res.lower())
                self.assertIn("milionário", res.lower())
                mock_open.assert_called_once()

    def test_play_spotify_query_contains_app_keyword(self):
        """Testa quando o usuário fala 'no aplicativo' dentro da própria query."""
        with (
            patch.object(elo_tools, "open_application", return_value="Abrindo Spotify") as mock_open,
            patch.object(elo_tools, "_is_spotify_desktop_running", return_value=False),
            patch("elo_spotify_cli.is_cli_available", return_value=False),
            patch("elo_tools.threading.Thread"),
            patch.object(elo_tools, "_resolve_spotify_query", return_value={}),
        ):
            res = elo_tools.play_spotify(query="toca Queen no aplicativo")
            self.assertIn("aplicativo", res.lower())
            mock_open.assert_called_once()

    def test_play_spotify_web_direct_resolution(self):
        """Testa abertura direta do artista/música no Spotify Web com orientação de segurança de autoplay."""
        with patch.object(elo_tools, "open_browser_url") as mock_browser:
            with patch.object(elo_tools, "_resolve_spotify_query", return_value={"kind": "artist", "id": "4oa7ETNZH1ivfzFkCGVZlR", "app_uri": "spotify:artist:4oa7ETNZH1ivfzFkCGVZlR", "web_url": "https://open.spotify.com/artist/4oa7ETNZH1ivfzFkCGVZlR", "title": "Milionário & José Rico"}):
                res = elo_tools.play_spotify(query="Milionário e José Rico", target="browser")
                self.assertIn("google chrome", res.lower())
                self.assertIn("milionário", res.lower())
                self.assertIn("play verde", res.lower())
                mock_browser.assert_called_once_with(url="https://open.spotify.com/artist/4oa7ETNZH1ivfzFkCGVZlR", browser="chrome")

    def test_register_and_play_personal_playlist(self):
        """Testa registro de playlist pessoal e posterior reprodução direta no Spotify Desktop."""
        mock_store = {}
        with patch.object(elo_tools, "_load_user_spotify_playlists", return_value=mock_store):
            with patch.object(elo_tools, "_save_user_spotify_playlist", side_effect=lambda n, u: mock_store.update({n.lower(): u}) or True):
                # 1. Registra a playlist
                reg_res = elo_tools.register_spotify_playlist("Camilinha Neon Retro", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
                self.assertIn("salva com sucesso", reg_res.lower())
                self.assertIn("camilinha neon retro", mock_store)

                # 2. Toca a playlist registrada
                with patch.object(elo_tools, "open_application", return_value="Abrindo Spotify"):
                    with (
                        patch("elo_spotify_cli.is_cli_available", return_value=False),
                        patch("elo_tools.threading.Thread"),
                    ):
                        play_res = elo_tools.play_spotify(query="toca a playlist Camilinha Neon Retro")
                        self.assertIn("aguardo a confirmação", play_res.lower())
                        self.assertIn("camilinha neon retro", play_res.lower())

    def test_soul_has_universal_media_control(self):
        """Verifica se o ULTRON_SOUL.md possui as instruções de controle universal de mídia."""
        soul_text = (ROOT / "ULTRON_SOUL.md").read_text(encoding="utf-8")
        self.assertIn("control_media_playback", soul_text)
        self.assertIn("VK_MEDIA", soul_text)

    def test_get_current_song_info_external_spotify_web(self):
        """Testa detecção de música tocando no Spotify Web no navegador."""
        mock_ext = {"source": "Spotify Web", "status": "playing", "title": "Tension", "artist": "Kylie Minogue"}
        with patch.object(elo_tools, "_detect_external_playing_music", return_value=mock_ext):
            with patch("elo_music.is_playing", return_value=False):
                res = elo_tools.get_current_song_info()
                self.assertIn("Spotify Web", res)
                self.assertIn("Tension", res)
                self.assertIn("Kylie Minogue", res)

    def test_get_current_song_info_external_spotify_desktop(self):
        """Testa detecção de música tocando no Spotify Desktop."""
        mock_ext = {"source": "Spotify Desktop", "status": "playing", "title": "Sunset", "artist": "The Midnight"}
        with patch.object(elo_tools, "_detect_external_playing_music", return_value=mock_ext):
            with patch("elo_music.is_playing", return_value=False):
                res = elo_tools.get_current_song_info()
                self.assertIn("Spotify Desktop", res)
                self.assertIn("Sunset", res)
                self.assertIn("The Midnight", res)

    def test_get_current_song_info_paused_external(self):
        """Testa detecção quando o player externo está pausado."""
        mock_ext = {"source": "Spotify Desktop", "status": "paused", "title": "", "artist": ""}
        with patch.object(elo_tools, "_detect_external_playing_music", return_value=mock_ext):
            with patch("elo_music.is_playing", return_value=False):
                with patch("elo_music.get_active_track", return_value=None):
                    res = elo_tools.get_current_song_info()
                    self.assertIn("pausada", res.lower())


    def test_auto_discover_spotify_playlists_integration(self):
        """Testa o scanner inteligente de playlists do Spotify Desktop."""
        discovered = elo_tools._auto_discover_spotify_playlists()
        self.assertIsInstance(discovered, dict)
        # Se o Spotify estiver na máquina de desenvolvimento com a conta de Dani, Camilinha Neon Retrô deve estar presente
        if "camilinha neon retrô" in discovered:
            info = discovered["camilinha neon retrô"]
            self.assertIn("spotify:playlist:", info["uri"])

    def test_play_spotify_with_auto_discovered_playlist(self):
        """Testa acionamento direto de playlist autodescoberta sem necessidade de cadastro manual."""
        mock_discovered = {
            "camilinha neon retrô": {
                "name": "Camilinha Neon Retrô",
                "uri": "spotify:playlist:2hv4dk4xnYeNX2GTD3VZJf"
            }
        }
        with patch.object(elo_tools, "_auto_discover_spotify_playlists", return_value=mock_discovered):
            with patch.object(elo_tools, "open_application", return_value="Abrindo Spotify"):
                with (
                    patch("elo_spotify_cli.is_cli_available", return_value=False),
                    patch("elo_tools.threading.Thread"),
                ):
                    res = elo_tools.play_spotify(query="Camilinha Neon Retro")
                    self.assertIn("aguardo a confirmação", res.lower())
                    self.assertIn("camilinha neon", res.lower())

    def test_control_media_playback_mute_spotify(self):
        """Testa acionamento de modo mudo exclusivo do Spotify."""
        with patch.object(elo_tools, "_adjust_spotify_app_volume", return_value=(True, "Spotify Desktop colocado no modo mudo.")) as mock_adj:
            res = elo_tools.control_media_playback(action="mute_spotify")
            self.assertIn("mudo", res.lower())
            mock_adj.assert_called_once_with("mute")

    def test_control_media_playback_unmute_spotify(self):
        """Testa restauração de som / desmutar exclusivo do Spotify."""
        with patch.object(elo_tools, "_adjust_spotify_app_volume", return_value=(True, "Spotify Desktop desmutado com sucesso.")) as mock_adj:
            res = elo_tools.control_media_playback(action="unmute_spotify")
            self.assertIn("desmutado", res.lower())
            mock_adj.assert_called_once_with("unmute")

    def test_control_music_redirects_when_spotify_active(self):
        """Testa se control_music redireciona para control_media_playback quando o player interno não está tocando e Spotify está ativo."""
        import elo_music
        with patch.object(elo_music, "is_playing", return_value=False):
            with patch.object(elo_tools, "_is_spotify_active_context", return_value=True):
                with patch.object(elo_tools, "control_media_playback", return_value="Próxima faixa acionada no Spotify.") as mock_media:
                    res = elo_tools.control_music(action="next")
                    self.assertIn("spotify", res.lower())
                    mock_media.assert_called_once_with(action="next")

    def test_send_windows_media_key_spotify_no_fallthrough(self):
        """Testa se _send_windows_media_key para Spotify envia SendMessageW e não cai em keybd_event duplicado."""
        with patch.object(elo_tools, "_get_spotify_desktop_hwnd", return_value=12345):
            mock_u32 = MagicMock()
            with patch("ctypes.windll.user32", mock_u32, create=True):
                # Mock user32.user32
                mock_u32.user32 = mock_u32
                res = elo_tools._send_windows_media_key(0xB1, repeat=2, delay=0.01)
                self.assertTrue(res)
                self.assertEqual(mock_u32.SendMessageW.call_count, 2)
                mock_u32.keybd_event.assert_not_called()

    def test_safe_get_cursor_pos_subscriptable(self):
        """Testa se _safe_get_cursor_pos retorna tupla indexável (x, y) sem erro de subscriptable."""
        mock_u32 = MagicMock()
        pt = elo_tools._safe_get_cursor_pos(mock_u32)
        self.assertIsInstance(pt, tuple)
        self.assertEqual(len(pt), 2)
        x, y = pt[0], pt[1]
        self.assertIsInstance(x, int)
        self.assertIsInstance(y, int)

    def test_auto_discover_spotify_playlists_executes_cleanly(self):
        """Testa se _auto_discover_spotify_playlists executa sem NameError/UnboundLocalError."""
        res = elo_tools._auto_discover_spotify_playlists()
        self.assertIsInstance(res, dict)

    def test_duck_spotify_safe_execution(self):
        """Testa se duck_spotify executa sem lançar exceções."""
        self.assertTrue(hasattr(elo_tools, "duck_spotify"))
        ok_duck = elo_tools.duck_spotify(duck=True)
        self.assertIsInstance(ok_duck, bool)
        ok_unduck = elo_tools.duck_spotify(duck=False)
        self.assertIsInstance(ok_unduck, bool)

    def test_control_music_hud_visibility_actions(self):
        """Testa comandos de voz para ocultar ou exibir o mini player HUD."""
        res_hide = elo_tools.control_music(action="hide_hud")
        self.assertIn("ocult", res_hide.lower())

        res_show = elo_tools.control_music(action="show_hud")
        self.assertIn("exibi", res_show.lower())


if __name__ == "__main__":
    unittest.main()
