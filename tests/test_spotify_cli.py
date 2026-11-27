import unittest
from unittest.mock import patch, MagicMock
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import elo_spotify_cli


class TestSpotifyCLI(unittest.TestCase):

    def test_cli_available_detection(self):
        with patch("shutil.which", return_value="C:\\Fake\\spotify_cli.exe"):
            with patch("os.path.isfile", return_value=True):
                self.assertTrue(elo_spotify_cli.is_cli_available())
                self.assertEqual(elo_spotify_cli.get_spotify_cli_path(), "C:\\Fake\\spotify_cli.exe")

    def test_cli_missing_detection(self):
        with patch("shutil.which", return_value=None):
            with patch("os.path.isfile", return_value=False):
                self.assertFalse(elo_spotify_cli.is_cli_available())

    def test_get_status_success(self):
        mock_output = '{"running": true, "logged_in": true}'
        mock_proc = MagicMock(returncode=0, stdout=mock_output, stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                status = elo_spotify_cli.get_status()
                self.assertTrue(status.get("running"))
                self.assertTrue(status.get("logged_in"))

    def test_get_now_playing_parsing(self):
        mock_output = (
            '{"currently_playing": {"description": "Highway to Hell — AC/DC", '
            '"uri": "spotify:track:2zYzyRzz6pRmhPzyfMEC8s", "is_playing": true}}'
        )
        mock_proc = MagicMock(returncode=0, stdout=mock_output, stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                np = elo_spotify_cli.get_now_playing()
                self.assertIsNotNone(np)
                self.assertEqual(np["title"], "Highway to Hell")
                self.assertEqual(np["artist"], "AC/DC")
                self.assertEqual(np["uri"], "spotify:track:2zYzyRzz6pRmhPzyfMEC8s")
                self.assertTrue(np["is_playing"])

    def test_playback_controls(self):
        mock_proc = MagicMock(returncode=0, stdout="{}", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                ok, _ = elo_spotify_cli.play_uri("spotify:track:123")
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.pause()
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.resume()
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.next_track()
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.previous_track()
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.seek(15000, relative=True)
                self.assertTrue(ok)
                ok, _ = elo_spotify_cli.set_volume(0.8)
                self.assertTrue(ok)

    def test_like_track(self):
        uri = "spotify:track:123"
        with patch.object(elo_spotify_cli, "run_cli_command", side_effect=[
            (0, "", {"contains": {uri: False}}),
            (0, "Added 1 item(s)", None),
            (0, "", {"contains": {uri: True}}),
        ]) as run:
            ok, _ = elo_spotify_cli.like_track(uri)
            self.assertTrue(ok)
            self.assertEqual(run.call_args_list[1].args, (["library", "add", uri],))

    def test_is_track_liked(self):
        mock_proc = MagicMock(returncode=0, stdout="[true]", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                liked = elo_spotify_cli.is_track_liked("spotify:track:123")
                self.assertTrue(liked)

    def test_search_catalog(self):
        mock_output = '{"tracks": {"items": [{"name": "Thunderstruck", "uri": "spotify:track:abc"}]}}'
        mock_proc = MagicMock(returncode=0, stdout=mock_output, stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                items = elo_spotify_cli.search_catalog("Thunderstruck", type_="track", limit=1)
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]["name"], "Thunderstruck")

    def test_list_user_playlists(self):
        mock_output = '{"items": [{"name": "Louvores Pentecostais", "uri": "spotify:playlist:123"}]}'
        mock_proc = MagicMock(returncode=0, stdout=mock_output, stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                playlists = elo_spotify_cli.list_user_playlists()
                self.assertEqual(len(playlists), 1)
                self.assertEqual(playlists[0]["name"], "Louvores Pentecostais")

    def test_favorite_current_music_tool_like(self):
        import elo_tools
        with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
            with patch.object(elo_spotify_cli, "like_track", return_value=(True, "")) as mock_like:
                res = elo_tools.favorite_current_music(action="like")
                self.assertIn("favoritada", res.lower())
                mock_like.assert_called_once()

    def test_favorite_current_music_tool_unlike(self):
        import elo_tools
        with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
            with patch.object(elo_spotify_cli, "unlike_track", return_value=(True, "")) as mock_unlike:
                res = elo_tools.favorite_current_music(action="unlike")
                self.assertIn("removida", res.lower())
                mock_unlike.assert_called_once()

    def test_favorite_current_music_tool_status(self):
        import elo_tools
        mock_np = {
            "title": "Thunderstruck",
            "artist": "AC/DC",
            "description": "Thunderstruck — AC/DC",
            "uri": "spotify:track:57bgtoPSgt236HzfBOd8kj",
            "is_playing": True,
        }
        with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
            with patch.object(elo_spotify_cli, "get_now_playing", return_value=mock_np):
                with patch.object(elo_spotify_cli, "is_track_liked", return_value=True):
                    res = elo_tools.favorite_current_music(action="status")
                    self.assertIn("já está favoritada", res.lower())

    def test_control_media_playback_curtir(self):
        import elo_tools
        with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
            with patch.object(elo_spotify_cli, "like_track", return_value=(True, "")) as mock_like:
                res = elo_tools.control_media_playback(action="curtir")
                self.assertIn("favoritada", res.lower())
                mock_like.assert_called_once()

    def test_tool_policy_authorizes_favorite_current_music(self):
        import tool_policy
        self.assertIn("favorite_current_music", tool_policy.GROUPS["media"])

    def test_play_spotify_uses_cli_search_directly(self):
        import elo_tools
        mock_items = [{"name": "Thunderstruck Especial", "title": "Thunderstruck Especial", "uri": "spotify:track:57bgtoPSgt236HzfBOd8kj", "type": "track"}]
        with patch.object(elo_tools, "_load_user_spotify_playlists", return_value={}):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                with patch.object(elo_spotify_cli, "search_catalog", return_value=mock_items):
                    with patch.object(elo_spotify_cli, "play_uri", return_value=(True, "OK")) as mock_play:
                        with (
                            patch.object(elo_tools, "_is_spotify_desktop_running", return_value=True),
                            patch.object(elo_spotify_cli, "get_now_playing", return_value={
                                "title": "Thunderstruck Especial", "uri": mock_items[0]["uri"], "is_playing": True,
                            }),
                        ):
                            res = elo_tools.play_spotify(query="Thunderstruck Especial")
                            self.assertTrue("reproduzindo" in res.lower() or "tocando" in res.lower())
                            mock_play.assert_called_once_with("spotify:track:57bgtoPSgt236HzfBOd8kj")

    def test_get_current_volume_success(self):
        mock_dev = {
            "devices": [
                {"name": "PC", "volume": 73, "is_active": True}
            ]
        }
        with patch.object(elo_spotify_cli, "run_cli_command", return_value=(0, "ok", mock_dev)):
            vol = elo_spotify_cli.get_current_volume()
            self.assertEqual(vol, 73)

    def test_get_music_volume_tool(self):
        import elo_tools
        with patch.object(elo_tools, "_is_spotify_active_context", return_value=True):
            with patch.object(elo_spotify_cli, "is_cli_available", return_value=True):
                with patch.object(elo_spotify_cli, "get_current_volume", return_value=82):
                    res = elo_tools.get_music_volume(target="spotify")
                    self.assertIn("82%", res)

    def test_control_media_playback_volume_query(self):
        import elo_tools
        with patch.object(elo_tools, "get_music_volume", return_value="O volume do Spotify está atualmente em 65%.") as mock_gv:
            res = elo_tools.control_media_playback(action="get_volume", target="spotify")
            self.assertIn("65%", res)
            mock_gv.assert_called_once()

    def test_play_spotify_fuzzy_matches_caminhaozinho_retro(self):
        import elo_tools
        mock_pls = {
            "camilinha neon retro": "spotify:playlist:2hv4dk4xnYeNX2GTD3VZJf"
        }
        with patch.object(elo_tools, "_load_user_spotify_playlists", return_value=mock_pls):
            with patch.object(elo_tools, "open_application", return_value="Abrindo Spotify"):
                with patch.object(elo_tools, "_is_spotify_desktop_running", return_value=True):
                    with (
                        patch.object(elo_spotify_cli, "is_cli_available", return_value=True),
                        patch.object(elo_spotify_cli, "get_playlist", return_value={"name": "Camilinha Neon Retrô"}),
                        patch.object(elo_spotify_cli, "get_now_playing", return_value={
                            "title": "Teste", "uri": "spotify:track:123", "is_playing": True,
                            "context": "Camilinha Neon Retrô",
                        }),
                    ):
                        with patch.object(elo_spotify_cli, "play_uri", return_value=(True, "OK")) as mock_play:
                            res = elo_tools.play_spotify(query="Toca Caminhãozinho Retrô")
                            self.assertIn("tocando a playlist", res.lower())
                            mock_play.assert_called_once_with("spotify:playlist:2hv4dk4xnYeNX2GTD3VZJf")

    def test_tool_policy_authorizes_get_music_volume(self):
        import tool_policy
        self.assertIn("get_music_volume", tool_policy.GROUPS["media"])


if __name__ == "__main__":
    unittest.main()
