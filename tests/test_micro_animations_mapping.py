import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class MicroAnimationsMappingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="elo-fx-map-")
        test_env = {"ELO_DATA_DIR": self.temp.name}
        if os.name == "nt" and os.environ.get("SYSTEMROOT"):
            test_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ("elo_tools", "elo_config", "commercial_paths")
        }
        import elo_tools

        self.tools = elo_tools
        self.ts_src = (APP / "frontend" / "src" / "action-effects.ts").read_text(encoding="utf-8")
        self.css_src = (APP / "frontend" / "src" / "action-effects.css").read_text(encoding="utf-8")

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def _frontend_supported_actions(self) -> set[str]:
        m = re.search(r"const SUPPORTED_ACTIONS = new Set\(\[(.*?)\]\);", self.ts_src, re.S)
        self.assertIsNotNone(m, "SUPPORTED_ACTIONS não encontrado em action-effects.ts")
        return set(re.findall(r"'([^']+)'", m.group(1)))

    def test_all_registered_tools_have_supported_micro_animation(self):
        supported = self._frontend_supported_actions()
        direct_emit_tools = {
            "create_file", "create_document", "create_folder", "move_or_rename",
            "copy_file_or_folder", "delete_file_or_folder", "delete_file", "write_file",
        }
        missing_tools = []
        unsupported_actions = []
        for tool_name in sorted(self.tools.TOOL_REGISTRY.keys()):
            if tool_name in direct_emit_tools:
                continue
            spec = self.tools._TOOL_EFFECT_ACTION_MAP.get(tool_name)
            if spec is None:
                missing_tools.append(tool_name)
                continue
            if spec[0] not in supported:
                unsupported_actions.append((tool_name, spec[0]))

        self.assertEqual(missing_tools, [], f"Ferramentas sem micro-animação: {missing_tools}")
        self.assertEqual(unsupported_actions, [], f"Ações não suportadas no frontend: {unsupported_actions}")

    def test_all_12_new_micro_animations_registered_in_frontend_and_persona_adaptive(self):
        supported = self._frontend_supported_actions()
        expected_new = {
            "music_prev",
            "music_pause",
            "music_like",
            "music_unlike",
            "music_shuffle",
            "music_repeat",
            "playlist_add",
            "memory_learn",
            "memory_recall",
            "clock_time",
            "image_generate",
            "mcp_tool",
        }
        missing = sorted(expected_new - supported)
        self.assertEqual(missing, [], f"Novas ações ausentes em SUPPORTED_ACTIONS: {missing}")

        # Todos os ícones devem se adaptar à persona ativa (Elo Dourado / Maya Rosa) via --holo-color/--holo-rgb,
        # sem forçar .cyan-theme nem --holo-cyan fixo.
        self.assertNotIn("chipEl.classList.add('cyan-theme')", self.ts_src)
        self.assertNotIn("--holo-cyan-rgb", self.ts_src)
        self.assertNotIn("#00f0ff", self.ts_src)

    def test_spotify_and_media_subactions_resolve_to_dedicated_effects(self):
        r = self.tools._resolve_tool_effect
        self.assertEqual(r("control_media_playback", (), {"action": "next"})[0], "music_next")
        self.assertEqual(r("control_media_playback", (), {"action": "previous"})[0], "music_prev")
        self.assertEqual(r("control_media_playback", (), {"action": "pause"})[0], "music_pause")
        self.assertEqual(r("control_media_playback", (), {"action": "play_pause"})[0], "music_pause")
        self.assertEqual(r("control_media_playback", (), {"action": "stop"})[0], "media_stop")
        self.assertEqual(r("control_media_playback", (), {"action": "volume_up"})[0], "music_volume")
        self.assertEqual(r("control_media_playback", (), {"action": "mute"})[0], "music_volume")

        self.assertEqual(r("skip_to_previous_song", (), {})[0], "music_prev")
        self.assertEqual(r("repeat_current_song", (), {})[0], "music_repeat")
        self.assertEqual(r("get_music_volume", (), {})[0], "music_volume")

        self.assertEqual(r("favorite_current_music", (), {"action": "like"})[0], "music_like")
        self.assertEqual(r("favorite_current_music", (), {"action": "unlike"})[0], "music_unlike")
        self.assertEqual(r("create_spotify_playlist", (), {"name": "Treino"})[0], "playlist_add")
        self.assertEqual(r("register_spotify_playlist", (), {"name": "Treino", "url_or_uri": "spotify:playlist:1"})[0], "playlist_add")

        self.assertEqual(r("spotify_cli_action", (), {"action": "shuffle", "state": "on"})[0], "music_shuffle")
        self.assertEqual(r("spotify_cli_action", (), {"action": "repeat", "state": "track"})[0], "music_repeat")
        self.assertEqual(r("spotify_cli_action", (), {"action": "add_to_queue", "uri": "spotify:track:1"})[0], "playlist_add")
        self.assertEqual(r("spotify_cli_action", (), {"action": "add_tracks", "playlist": "Treino"})[0], "playlist_add")
        self.assertEqual(r("spotify_cli_action", (), {"action": "remove_tracks", "playlist": "Treino"})[0], "delete")
        self.assertEqual(r("spotify_cli_action", (), {"action": "pause"})[0], "music_pause")
        self.assertEqual(r("spotify_cli_action", (), {"action": "next"})[0], "music_next")
        self.assertEqual(r("spotify_cli_action", (), {"action": "previous"})[0], "music_prev")
        self.assertEqual(r("spotify_cli_action", (), {"action": "volume", "volume": 65})[0], "music_volume")

    def test_pack2_and_diary_delete_bugfix_mapping(self):
        r = self.tools._resolve_tool_effect
        self.assertEqual(r("delete_diary_entry", (), {})[0], "delete")
        self.assertEqual(r("compact_memory_now", (), {})[0], "memory_learn")
        self.assertEqual(r("recall_memory", (), {})[0], "memory_recall")
        self.assertEqual(r("search_diary_notes", (), {})[0], "memory_recall")
        self.assertEqual(r("get_current_time", (), {})[0], "clock_time")
        self.assertEqual(r("generate_image", (), {})[0], "image_generate")
        self.assertEqual(r("mcp_list_tools", (), {})[0], "mcp_tool")
        self.assertEqual(r("mcp_call_tool", (), {})[0], "mcp_tool")

    def test_close_visual_projection_retracts_spotify_mini_player_without_closing_app(self):
        import chatbot_gemini_text

        events = []
        self.tools.set_close_visual_hud_callback(events.append)
        try:
            for alias in ("music_hud", "spotify_card", "spotify_hud", "player", "mini_player"):
                out = self.tools.close_visual_projection(alias)
                self.assertIn("recolhido", out.lower(), out)
                self.assertIn("segundo plano", out.lower(), out)
        finally:
            self.tools.set_close_visual_hud_callback(None)

        self.assertEqual([e.get("target") for e in events], ["music_hud"] * 5)

        main_ts = (APP / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
        self.assertIn("function hideMusicMiniHud(", main_ts)
        self.assertIn('norm === "music_hud"', main_ts)
        self.assertIn("musicHudHiddenByUser", main_ts)

        for persona in ("elo", "maya"):
            prompt = chatbot_gemini_text.load_system_prompt(persona)
            self.assertIn("close_visual_projection(target='music_hud')", prompt)

    def test_music_hud_close_micro_animation_wired_and_persona_adaptive(self):
        supported = self._frontend_supported_actions()
        self.assertIn("music_hud_close", supported)
        self.assertIn("action === 'music_hud_close'", self.ts_src)
        self.assertIn("elo-fx-hud-fold", self.css_src)

        r = self.tools._resolve_tool_effect
        self.assertEqual(r("close_visual_projection", ("music_hud",), {})[0], "music_hud_close")
        self.assertEqual(r("close_visual_projection", (), {"target": "spotify_card"})[0], "music_hud_close")
        self.assertEqual(r("close_visual_projection", (), {"target": "player"})[0], "music_hud_close")
        self.assertEqual(r("control_music", (), {"action": "hide_hud"})[0], "music_hud_close")
        self.assertEqual(r("control_music", (), {"action": "show_hud"})[0], "play_music")
        self.assertEqual(r("close_visual_projection", (), {"target": "news"})[0], "module_close")


if __name__ == "__main__":
    unittest.main()
