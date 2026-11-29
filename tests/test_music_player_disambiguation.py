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


    def test_active_hint_identifies_local_track(self):
        with (
            patch.object(elo_music, "is_playing", return_value=True),
            patch.object(elo_music, "get_active_track", return_value={"title": "Nuvens"}),
        ):
            self.assertIn("Nuvens", elo_tools.get_active_music_context_hint())

    def test_explicit_internal_player_selection_plays_locally(self):
        """Quando o usuário pede expressamente no player interno ou sua favorita, toca localmente."""
        with (
            patch("elo_music.is_playing", return_value=False),
        ):
            # Favorite track
            res_fav = elo_tools.play_music(favorite=True)
            self.assertIn("Highway to Hell", res_fav)

            # Explicit internal player phrase
            res_internal = elo_tools.play_music(song_name="no seu player")
            self.assertTrue(
                "Highway to Hell" in res_internal or "player interno" in res_internal or "Buscador" in res_internal
            )


if __name__ == "__main__":
    unittest.main()
