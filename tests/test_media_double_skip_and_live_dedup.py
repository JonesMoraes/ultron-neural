import unittest
from unittest import mock

import elo_config
import elo_tools
import ws_server


class TestMediaDoubleSkipAndLiveDedup(unittest.TestCase):
    def setUp(self) -> None:
        elo_config.save_config({"permissions": {"computer": True}})
        if hasattr(elo_tools, "_reset_media_transport_cooldown"):
            elo_tools._reset_media_transport_cooldown()

    def tearDown(self) -> None:
        if hasattr(elo_tools, "_reset_media_transport_cooldown"):
            elo_tools._reset_media_transport_cooldown()

    def test_canonical_live_tool_signature_unifies_music_and_media_skip_aliases(self):
        sig1 = ws_server._canonical_live_tool_signature("control_music", {"action": "pular"})
        sig2 = ws_server._canonical_live_tool_signature("control_media_playback", {"action": "next"})
        sig3 = ws_server._canonical_live_tool_signature("control_media_playback", {"action": "proxima", "target": "spotify"})
        self.assertEqual(sig1, sig2)
        self.assertEqual(sig2, sig3)

        prev1 = ws_server._canonical_live_tool_signature("control_music", {"action": "retroceder"})
        prev2 = ws_server._canonical_live_tool_signature("control_media_playback", {"action": "previous"})
        self.assertEqual(prev1, prev2)
        self.assertNotEqual(sig1, prev1)

    def test_control_media_playback_deduplicates_rapid_double_next_skip(self):
        sent_calls = []

        def fake_send_key(vk_code, repeat=1):
            sent_calls.append((vk_code, repeat))
            return True

        with mock.patch.object(elo_tools, "_control_spotify_transport", return_value=None), \
             mock.patch.object(elo_tools, "_send_windows_media_key", side_effect=fake_send_key), \
             mock.patch.object(elo_tools, "_is_spotify_active_context", return_value=False):
            r1 = elo_tools.control_media_playback("next")
            r2 = elo_tools.control_media_playback("next")

        self.assertEqual(len(sent_calls), 1, f"Expected single skip dispatch, got {sent_calls}")
        self.assertIn("Próxima faixa", r1)
        self.assertIn("já executada", r2.lower())

    def test_control_spotify_transport_deduplicates_rapid_double_previous(self):
        import elo_spotify_cli

        dispatch_count = {"prev": 0}
        now_playing_seq = [
            {"uri": "spotify:track:2", "title": "Song B", "artist": "Art B", "is_playing": True},
            {"uri": "spotify:track:1", "title": "Song A", "artist": "Art A", "is_playing": True},
        ]

        def fake_prev():
            dispatch_count["prev"] += 1
            return True, "ok"

        with mock.patch.object(elo_tools, "_is_spotify_active_context", return_value=True), \
             mock.patch.object(elo_spotify_cli, "is_cli_available", return_value=True), \
             mock.patch.object(elo_spotify_cli, "get_now_playing", return_value=now_playing_seq[0]), \
             mock.patch.object(elo_spotify_cli, "previous_track", side_effect=fake_prev), \
             mock.patch.object(elo_spotify_cli, "wait_for_playback", return_value=now_playing_seq[1]):
            r1 = elo_tools.control_media_playback("previous")
            r2 = elo_tools.control_media_playback("voltar")

        self.assertEqual(dispatch_count["prev"], 1, f"Expected single previous dispatch, got {dispatch_count}")
        self.assertIn("Song A", r1)
        self.assertIn("Song A", r2)

    def test_different_actions_and_volume_steps_are_not_blocked_by_cooldown(self):
        sent_calls = []

        def fake_send_key(vk_code, repeat=1):
            sent_calls.append((vk_code, repeat))
            return True

        with mock.patch.object(elo_tools, "_control_spotify_transport", return_value=None), \
             mock.patch.object(elo_tools, "_send_windows_media_key", side_effect=fake_send_key), \
             mock.patch.object(elo_tools, "_is_spotify_active_context", return_value=False):
            elo_tools.control_media_playback("next")
            elo_tools.control_media_playback("previous")
            elo_tools.control_media_playback("volume_up")
            elo_tools.control_media_playback("volume_up")

        self.assertEqual(len(sent_calls), 4)

    def test_control_spotify_previous_retries_second_tap_when_first_only_restarts_track(self):
        import elo_spotify_cli

        dispatch_count = {"prev": 0}
        before = {"uri": "spotify:track:2", "title": "Song B", "artist": "Art B", "is_playing": True}
        prev_song = {"uri": "spotify:track:1", "title": "Song A", "artist": "Art A", "is_playing": True}

        def fake_prev():
            dispatch_count["prev"] += 1
            return True, "ok"

        # First tap only restarts current song (wait_for_playback -> None);
        # second tap actually goes to previous track (wait_for_playback -> prev_song).
        wait_results = [None, prev_song]

        with mock.patch.object(elo_tools, "_is_spotify_active_context", return_value=True), \
             mock.patch.object(elo_spotify_cli, "is_cli_available", return_value=True), \
             mock.patch.object(elo_spotify_cli, "get_now_playing", return_value=before), \
             mock.patch.object(elo_spotify_cli, "previous_track", side_effect=fake_prev), \
             mock.patch.object(elo_spotify_cli, "wait_for_playback", side_effect=wait_results):
            r1 = elo_tools.control_media_playback("previous")
            r2 = elo_tools.control_media_playback("previous")

        self.assertEqual(dispatch_count["prev"], 2, f"Expected smart 2-tap previous, got {dispatch_count}")
        self.assertIn("Song A", r1)
        self.assertIn("já executada", r2.lower())

    def test_manual_includes_conatus_topic_and_voice_phrase(self):
        import elo_manual

        entry = elo_manual.get_manual_entry("conatus")
        self.assertEqual(entry["topic"], "conatus")
        self.assertEqual(entry["tab"], "conatus")
        self.assertEqual(entry["highlight"], "conatus-settings-stage")
        joined = entry["summary"] + " " + " ".join(entry.get("steps", []))
        self.assertIn("Como você está se sentindo?", joined)


if __name__ == "__main__":
    unittest.main()
