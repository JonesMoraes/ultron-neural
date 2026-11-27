import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))

import elo_tools
import elo_music


class TestMusicPlayerDisambiguation(unittest.TestCase):
    def setUp(self):
        elo_tools.set_music_hud_callback(None)

    def test_vague_music_request_prompts_user_to_choose_player_when_idle(self):
        """Quando o usuário pede de forma vaga sem players ativos, deve oferecer a escolha."""
        with (
            patch("elo_music.is_playing", return_value=False),
            patch.object(elo_tools, "_is_spotify_active_context", return_value=False),
        ):
            # Test empty song_name
            res1 = elo_tools.play_music(song_name="", favorite=False)
            self.assertEqual(res1, "Você quer que eu toque no meu player ou no seu Spotify?")

            # Test vague song_name: "uma música"
            res2 = elo_tools.play_music(song_name="uma música", favorite=False)
            self.assertEqual(res2, "Você quer que eu toque no meu player ou no seu Spotify?")

            # Test vague song_name: "um som"
            res3 = elo_tools.play_music(song_name="um som", favorite=False)
            self.assertEqual(res3, "Você quer que eu toque no meu player ou no seu Spotify?")

    def test_spotify_mention_in_play_music_redirects_to_play_spotify(self):
        """Quando o usuário menciona Spotify em play_music, deve redirecionar para play_spotify."""
        with patch.object(elo_tools, "play_spotify", return_value="[REDIRECTED_TO_SPOTIFY]") as mock_sp:
            # 1. Menção direta no song_name
            res = elo_tools.play_music(song_name="rock no Spotify")
            self.assertEqual(res, "[REDIRECTED_TO_SPOTIFY]")
            mock_sp.assert_called_with(query="rock", target="app")

            # 2. Menção a playlist no Spotify
            res2 = elo_tools.play_music(song_name="toca minha playlist pop no Spotify")
            self.assertEqual(res2, "[REDIRECTED_TO_SPOTIFY]")
            self.assertIn("pop", mock_sp.call_args[1]["query"].lower())

            # 3. Menção a Spotify no last_turn_text de elo_memory
            fake_turn = [{"role": "user", "content": "toca um jazz no Spotify"}]
            with patch("elo_memory.get_current_session_turns", return_value=fake_turn):
                res3 = elo_tools.play_music(song_name="jazz")
                self.assertEqual(res3, "[REDIRECTED_TO_SPOTIFY]")

    def test_explicit_internal_player_selection_plays_locally(self):
        """Quando o usuário pede expressamente no player interno ou sua favorita, toca localmente."""
        with (
            patch("elo_music.is_playing", return_value=False),
            patch.object(elo_tools, "_is_spotify_active_context", return_value=False),
        ):
            # Favorite track
            res_fav = elo_tools.play_music(favorite=True)
            self.assertIn("Highway to Hell", res_fav)

            # Explicit internal player phrase
            res_internal = elo_tools.play_music(song_name="no seu player")
            self.assertTrue(
                "Highway to Hell" in res_internal or "player interno" in res_internal or "Buscador" in res_internal
            )

    def test_active_music_context_hint_guides_model_when_idle(self):
        """O contexto ativo informa as regras de desambiguação quando nenhum player estiver tocando."""
        with (
            patch("elo_music.is_playing", return_value=False),
            patch.object(elo_tools, "_is_spotify_active_context", return_value=False),
        ):
            hint = elo_tools.get_active_music_context_hint()
            self.assertIn("Nenhum player tocando no momento", hint)
            self.assertIn("Você quer que eu toque no meu player ou no seu Spotify?", hint)
            self.assertIn("play_spotify", hint)


if __name__ == "__main__":
    unittest.main()
