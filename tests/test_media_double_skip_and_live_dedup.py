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
        sig3 = ws_server._canonical_live_tool_signature("control_media_playback", {"action": "proxima"})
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

        with mock.patch.object(elo_tools, "_send_windows_media_key", side_effect=fake_send_key):
            r1 = elo_tools.control_media_playback("next")
            r2 = elo_tools.control_media_playback("next")

        self.assertEqual(len(sent_calls), 1, f"Expected single skip dispatch, got {sent_calls}")
        self.assertIn("Próxima faixa", r1)
        self.assertIn("já executada", r2.lower())


    def test_different_actions_and_volume_steps_are_not_blocked_by_cooldown(self):
        sent_calls = []

        def fake_send_key(vk_code, repeat=1):
            sent_calls.append((vk_code, repeat))
            return True

        with mock.patch.object(elo_tools, "_send_windows_media_key", side_effect=fake_send_key):
            elo_tools.control_media_playback("next")
            elo_tools.control_media_playback("previous")
            elo_tools.control_media_playback("volume_up")
            elo_tools.control_media_playback("volume_up")

        self.assertEqual(len(sent_calls), 4)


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
