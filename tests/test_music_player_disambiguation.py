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

    def test_generic_internal_player_request_opens_track_browser_without_choosing_a_favorite(self):
        """Sem título de faixa, abre o buscador em vez de selecionar uma favorita implícita."""
        with (
            patch("elo_music.is_playing", return_value=False),
            patch("elo_music.seed_bundled_tracks", return_value=[]),
            patch("elo_music.list_tracks", return_value=[]),
            patch("elo_music._load_library_config", return_value={"external_folders": []}),
        ):
            res_internal = elo_tools.play_music(song_name="no seu player")
            self.assertIn("Buscador", res_internal)


if __name__ == "__main__":
    unittest.main()
