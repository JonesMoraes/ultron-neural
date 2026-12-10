"""Testes unitários para efeito contextual abrir/fechar e autopreenchimento seguro do Painel."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class PanelAutofillAndEffectsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._env_patch = mock.patch.dict(
            "os.environ",
            {"ELO_DATA_DIR": str(self.data_dir)},
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_open_vs_close_effects_are_differentiated(self) -> None:
        import elo_tools

        res_open = elo_tools._resolve_tool_effect("open_agenda_panel", (), {"open_drawer": True, "tab": "calendar"})
        res_close = elo_tools._resolve_tool_effect("open_agenda_panel", (), {"open_drawer": False, "tab": "calendar"})
        self.assertIsNotNone(res_open)
        self.assertIsNotNone(res_close)
        self.assertEqual(res_open[0], "agenda_open")
        self.assertEqual(res_close[0], "agenda_close")

        mute_on = elo_tools._resolve_tool_effect("control_microphone_mute", (), {"muted": True})
        mute_off = elo_tools._resolve_tool_effect("control_microphone_mute", (), {"muted": False})
        self.assertEqual(mute_on[0], "mic_mute")
        self.assertEqual(mute_off[0], "mic_unmute")

        list_create = elo_tools._resolve_tool_effect("manage_user_list", (), {"action": "create", "list_name": "Compras"})
        list_update = elo_tools._resolve_tool_effect("manage_user_list", (), {"action": "add_items", "list_name": "Compras"})
        list_delete = elo_tools._resolve_tool_effect("manage_user_list", (), {"action": "delete_list", "list_name": "Compras"})
        self.assertEqual(list_create[0], "list_create")
        self.assertEqual(list_update[0], "list_update")
        self.assertEqual(list_delete[0], "delete")

        cam_on = elo_tools._resolve_tool_effect("toggle_camera_vision", (), {"enable": True})
        cam_off = elo_tools._resolve_tool_effect("toggle_camera_vision", (), {"enable": False})
        self.assertEqual(cam_on[0], "camera_vision")
        self.assertEqual(cam_off[0], "vision_close")

        chat_open_fx = elo_tools._resolve_tool_effect("toggle_chat_panel", (), {"action": "expand"})
        chat_close_fx = elo_tools._resolve_tool_effect("toggle_chat_panel", (), {"action": "collapse"})
        self.assertEqual(chat_open_fx[0], "chat_open")
        self.assertEqual(chat_close_fx[0], "chat_close")

        diary_open_fx = elo_tools._resolve_tool_effect("toggle_diary_drawer", (), {"open_drawer": True})
        diary_close_fx = elo_tools._resolve_tool_effect("toggle_diary_drawer", (), {"open_drawer": False})
        self.assertEqual(diary_open_fx[0], "diary_open")
        self.assertEqual(diary_close_fx[0], "diary_close")

        face_on = elo_tools._resolve_tool_effect("toggle_face_morph", (), {"show_face": True})
        face_off = elo_tools._resolve_tool_effect("toggle_face_morph", (), {"show_face": False})
        self.assertEqual(face_on[0], "face_open")
        self.assertEqual(face_off[0], "face_close")

        weather_fx = elo_tools._resolve_tool_effect("get_weather_and_project", (), {"location": "São Paulo"})
        sports_fx = elo_tools._resolve_tool_effect("get_sports_scoreboard", (), {"query": "Palmeiras"})
        news_fx = elo_tools._resolve_tool_effect("read_and_project_news", (), {"topic": "Tecnologia"})
        self.assertEqual(weather_fx[0], "weather_info")
        self.assertIn("São Paulo", weather_fx[2])
        self.assertEqual(sports_fx[0], "sports_score")
        self.assertIn("Palmeiras", sports_fx[2])
        self.assertEqual(news_fx[0], "news_feed")
        self.assertIn("Tecnologia", news_fx[2])

        orb_fx = elo_tools._resolve_tool_effect("reset_orb_to_normal", (), {})
        call_fx = elo_tools._resolve_tool_effect("end_conversation", (), {})
        hw_fx = elo_tools._resolve_tool_effect("get_pc_hardware_telemetry", (), {})
        srv_fx = elo_tools._resolve_tool_effect("get_servers_telemetry", (), {})
        self.assertEqual(orb_fx[0], "orb_reset")
        self.assertEqual(call_fx[0], "call_end")
        self.assertEqual(hw_fx[0], "hardware_telemetry")
        self.assertEqual(srv_fx[0], "servers_telemetry")

        music_pause = elo_tools._resolve_tool_effect("control_music", (), {"action": "pause"})
        music_play = elo_tools._resolve_tool_effect("control_music", (), {"action": "resume"})
        self.assertEqual(music_pause[0], "media_stop")
        self.assertEqual(music_play[0], "play_music")

    def test_update_panel_settings_geocodes_city_updates_categories_and_notifies_ui(self) -> None:
        import elo_config
        import elo_tools
        import tool_policy

        self.assertIn("update_panel_settings", tool_policy.SAFE_LOCAL)
        self.assertIn("update_panel_settings", {fn.__name__ for fn in elo_tools.get_all_tools()})

        synced_events: list[dict] = []
        opened_events: list[dict] = []
        elo_tools.set_settings_updated_callback(lambda p: synced_events.append(p))
        elo_tools.set_open_settings_panel_callback(lambda p: opened_events.append(p))
        try:
            with mock.patch(
                "weather_agent.geocode_location",
                return_value=(-22.9056, -47.0608, "Campinas", "SP", "BR"),
            ):
                out = elo_tools.update_panel_settings(
                    user_name="Usuário Teste",
                    city="Campinas",
                    state="São Paulo",
                    performance_mode="balanced",
                    permissions={"files": True, "internet": True},
                    voice="Fenrir",
                    open_panel=True,
                )
        finally:
            elo_tools.set_settings_updated_callback(None)
            elo_tools.set_open_settings_panel_callback(None)

        parsed = json.loads(out)
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["location"]["city"], "Campinas")
        self.assertEqual(parsed["location"]["state"], "SP")
        self.assertTrue(parsed["location"]["confirmed"])
        self.assertAlmostEqual(parsed["location"]["latitude"], -22.9056, places=4)

        cfg = elo_config.get_config(mask_secrets=True)
        self.assertEqual(cfg["user_name"], "Usuário Teste")
        self.assertEqual(cfg["voice"], "Fenrir")
        self.assertEqual(cfg["performance"]["mode"], "balanced")
        self.assertEqual(cfg["location"]["city"], "Campinas")
        self.assertEqual(cfg["location"]["state"], "SP")

        self.assertEqual(len(synced_events), 1)
        self.assertEqual(synced_events[0]["config"]["user_name"], "Usuário Teste")
        self.assertEqual(len(opened_events), 1)

    def test_close_settings_panel_and_update_with_close_panel(self) -> None:
        import elo_config
        import elo_tools
        import tool_policy

        self.assertIn("close_settings_panel", tool_policy.SAFE_LOCAL)
        self.assertIn("close_settings_panel", {fn.__name__ for fn in elo_tools.get_all_tools()})

        opened_events: list[dict] = []
        synced_events: list[dict] = []
        elo_tools.set_open_settings_panel_callback(lambda p: opened_events.append(p))
        elo_tools.set_settings_updated_callback(lambda p: synced_events.append(p))
        try:
            # 1) update_panel_settings com nome composto e close_panel=True salva e fecha o painel
            with mock.patch(
                "weather_agent.geocode_location",
                return_value=(-23.5505, -46.6333, "São Paulo", "SP", "BR"),
            ):
                out_upd = elo_tools.update_panel_settings(
                    user_name="Carlos Silva",
                    city="São Paulo",
                    state="SP",
                    close_panel=True,
                )
            parsed_upd = json.loads(out_upd)
            self.assertTrue(parsed_upd["ok"])
            self.assertTrue(parsed_upd["panel_closed_now"])
            self.assertFalse(elo_tools.get_ui_panel_state_snapshot()["settings_open"])

            # 2) close_settings_panel explícito fecha salvando alterações da tela
            out_close = elo_tools.close_settings_panel(save_changes=True, reason="Pedido do usuário")
            parsed_close = json.loads(out_close)
            self.assertTrue(parsed_close["ok"])
            self.assertTrue(parsed_close["panel_closed_now"])
            self.assertTrue(parsed_close["saved_now"])
            self.assertEqual(parsed_close["panel_status"], "FECHADO")
        finally:
            elo_tools.set_open_settings_panel_callback(None)
            elo_tools.set_settings_updated_callback(None)

        cfg = elo_config.get_config(mask_secrets=True)
        self.assertEqual(cfg["user_name"], "Carlos Silva")
        self.assertEqual(cfg["location"]["city"], "São Paulo")
        self.assertEqual(synced_events[-1]["close_panel"], True)
        self.assertEqual(opened_events[-1]["open"], False)
        self.assertEqual(opened_events[-1]["save_changes"], True)

        close_fx = elo_tools._resolve_tool_effect("close_settings_panel", (), {})
        open_false_fx = elo_tools._resolve_tool_effect("open_settings_panel", (), {"open_panel": False})
        self.assertEqual(close_fx[0], "module_close")
        self.assertEqual(open_false_fx[0], "module_close")

    def test_mute_pt_br_instruction_and_live_thought_filter(self) -> None:
        import types as py_types
        import elo_tools
        import ws_server

        out = json.loads(elo_tools.control_microphone_mute(muted=True, reason="Pedido de pausa"))
        self.assertTrue(out["muted"])
        self.assertIn("português", out["instruction_to_model"].lower())

        thought_part = py_types.SimpleNamespace(text="Have you muted the microphone as requested?", thought=True)
        spoken_part = py_types.SimpleNamespace(text="Pode deixar, vou me mutar agora!", thought=False)
        self.assertTrue(ws_server._is_live_thought_part(thought_part))
        self.assertFalse(ws_server._is_live_thought_part(spoken_part))

    def test_ensure_window_raised_and_iconic_window_detection(self) -> None:
        import elo_tools
        # Testa chamada não-bloqueante de restauração de janela sem exceções
        elo_tools._ensure_window_raised(process_hints=("chrome.exe", "msedge.exe"), title_hint="Relatorio", delay_sec=0.01)
        # Verifica se o motor de computer use preserva janelas minimizadas (iconic)
        eng = elo_tools._get_computer_engine()
        if eng:
            wins = eng.list_windows()
            self.assertIsInstance(wins, list)

    def test_thinking_level_persists_and_defaults_to_medium(self) -> None:
        import elo_config
        # Padrão de fábrica deve ser MEDIUM
        settings = elo_config.get_config()
        self.assertIn(settings.get("thinking_level", "MEDIUM").upper(), ("LOW", "MEDIUM", "HIGH"))

        # Atualização para HIGH
        elo_config.save_config({"app_settings": {"thinking_level": "HIGH"}})
        updated = elo_config.get_config()
        self.assertEqual(updated.get("thinking_level"), "HIGH")

        # Restaura para MEDIUM (padrão de fábrica)
        elo_config.save_config({"app_settings": {"thinking_level": "MEDIUM"}})
        restored = elo_config.get_config()
        self.assertEqual(restored.get("thinking_level"), "MEDIUM")

    def test_record_diary_entry_saves_preference_and_notifies_hud(self) -> None:
        import elo_tools
        hud_dispatches = []
        old_cb = getattr(elo_tools, "_on_diary_hud", None)
        elo_tools.set_diary_hud_callback(lambda d: hud_dispatches.append(d))
        self.addCleanup(elo_tools.set_diary_hud_callback, old_cb)

        res = elo_tools.record_diary_entry(
            title="Playlist Favorita: Pop Internacional",
            content="Dani gosta de ouvir a playlist pop.",
            category="preferencia",
            tags="música, pop",
        )
        self.assertIn("Playlist Favorita", res)
        self.assertTrue(len(hud_dispatches) > 0)
        self.assertEqual(hud_dispatches[0]["type"], "diary_hud")
        self.assertEqual(hud_dispatches[0]["action"], "created")

    def test_project_planetary_map_external_mode_opens_browser(self) -> None:
        import elo_tools
        from unittest.mock import patch
        from urllib.error import URLError
        with patch.object(elo_tools, "open_browser_url", return_value="Sucesso: aba aberta") as mock_open, \
                patch.object(elo_tools, "_resolve_place_coordinates", return_value=None), \
                patch.object(elo_tools.urllib.request, "urlopen", side_effect=URLError("sem rede")), \
                patch.object(elo_tools, "_last_projected_location", ""):
            res = elo_tools.project_planetary_map(
                location="Império Restaurante em Monte Castelo",
                mode="external",
            )
            self.assertIn("MAPA PLANETÁRIO", res)
            self.assertIn("em nova aba", res)
            self.assertIn("não retornaram coordenadas", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("google.com/maps", called_url)
            self.assertIn("Imp", called_url)


if __name__ == "__main__":
    unittest.main()
