import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class HighPriorityAndSharedAgendaTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._env = mock.patch.dict(os.environ, {"ELO_DATA_DIR": self._tmp.name})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_agenda_reminders_tasks_and_lists_are_shared_between_elo_and_jinx(self) -> None:
        import elo_agenda
        import elo_memory

        now = datetime.datetime(2026, 11, 15, 14, 0, 0)
        with elo_memory.persona_scope("elo"):
            rem = elo_agenda.add_reminder(
                title="Reunião de Lançamento Elo",
                date="2026-11-15",
                time="20:00",
                theme="Lançamento",
                notes="Compartilhado com a Jinx",
                now=now,
            )
            self.assertEqual(rem["status"], "created")
            tsk = elo_agenda.manage_task(
                action="create",
                title="Conferir instalador final",
                priority="alta",
                due_date="2026-11-15",
                now=now,
            )
            self.assertEqual(tsk["status"], "created")
            lst = elo_agenda.manage_list(
                action="create",
                list_name="Compras da Semana",
                items=["Café", "Pão de queijo"],
                now=now,
            )
            self.assertEqual(lst["status"], "created")

        with elo_memory.persona_scope("jinx"):
            jinx_overview = elo_agenda.get_agenda_overview(now=now)
            self.assertEqual(len(jinx_overview["reminders"]), 1)
            self.assertEqual(jinx_overview["reminders"][0]["title"], "Reunião de Lançamento Elo")
            self.assertEqual(len(jinx_overview["tasks"]), 1)
            self.assertEqual(jinx_overview["tasks"][0]["title"], "Conferir instalador final")
            self.assertEqual(len(jinx_overview["lists"]), 1)
            self.assertEqual(jinx_overview["lists"][0]["name"], "Compras da Semana")

            # Jinx can delete or complete the reminder created with Elo
            del_res = elo_agenda.delete_reminder(title="Reunião de Lançamento Elo", now=now)
            self.assertEqual(del_res["status"], "deleted")

        with elo_memory.persona_scope("elo"):
            elo_overview = elo_agenda.get_agenda_overview(now=now)
            self.assertEqual(elo_overview["reminders"], [])

    def test_diary_supports_delete_by_filename_and_title_and_registers_safe_tool(self) -> None:
        import elo_diary
        import elo_memory
        import elo_tools
        import tool_policy

        self.assertIn("delete_diary_entry", elo_tools.TOOL_REGISTRY)
        self.assertIn("delete_diary_entry", tool_policy.SAFE_LOCAL)

        with elo_memory.persona_scope("elo"):
            created = elo_diary.create_diary_entry(
                title="Nota Temporária de Teste",
                content="Conteúdo para testar exclusão.",
                category="memoria",
                tags="teste",
            )
            self.assertTrue(created["filename"].endswith(".md"))
            self.assertEqual(len(elo_diary.list_diary_entries()), 1)

            raw_del = elo_tools.delete_diary_entry(title="Nota Temporária de Teste")
            parsed_del = json.loads(raw_del)
            self.assertEqual(parsed_del["status"], "deleted")
            self.assertEqual(len(elo_diary.list_diary_entries()), 0)

    def test_run_elo_doctor_projects_own_hud_by_default_without_opening_manual_panel(self) -> None:
        import elo_tools

        doctor_events = []
        panel_events = []
        elo_tools.set_doctor_report_callback(doctor_events.append)
        elo_tools.set_open_settings_panel_callback(panel_events.append)

        raw = elo_tools.run_elo_doctor(include_network=False)
        parsed = json.loads(raw)
        self.assertTrue(parsed["ok"])
        self.assertFalse(parsed["panel_opened_now"])
        self.assertEqual(len(panel_events), 0)
        self.assertEqual(len(doctor_events), 1)
        self.assertTrue(doctor_events[0].get("project_hud"))
        self.assertFalse(doctor_events[0].get("open_panel"))

    def test_ws_server_registers_all_default_callbacks_and_handles_generate_image_tuple_key(self) -> None:
        import elo_tools
        import ws_server

        ws_server._register_default_elo_tool_callbacks()
        self.assertIsNotNone(elo_tools._on_weather_hud)
        self.assertIsNotNone(elo_tools._on_music_hud)
        self.assertIsNotNone(elo_tools._on_close_visual_hud)
        self.assertIsNotNone(elo_tools._on_camera_toggle)
        self.assertIsNotNone(elo_tools._on_screen_vision_toggle)
        self.assertIsNotNone(elo_tools._on_planet_morph)

        elo_src = Path(elo_tools.__file__).read_text(encoding="utf-8")
        self.assertNotIn("(elo_config.get_active_api_key() or \"\").strip()", elo_src)

    def test_medium_priority_music_close_browser_dedup_and_local_telemetry(self) -> None:
        import elo_tools

        # 1. _DEDUP_ACTION_TOOLS includes preview_and_open_local_file and delete_diary_entry
        self.assertIn("preview_and_open_local_file", elo_tools._DEDUP_ACTION_TOOLS)
        self.assertIn("delete_diary_entry", elo_tools._DEDUP_ACTION_TOOLS)
        self.assertNotIn("open_local_media", elo_tools._DEDUP_ACTION_TOOLS)

        # 2. control_music(action="close_browser") emits close_browser without clearing current track
        music_events = []
        elo_tools.set_music_hud_callback(music_events.append)
        res = elo_tools.control_music(action="close_browser")
        self.assertIn("lista", res.lower())
        self.assertEqual(len(music_events), 1)
        self.assertEqual(music_events[0].get("action"), "close_browser")

        # 3. get_pc_hardware_telemetry(include_servers=True) stays strictly local in commercial edition
        with mock.patch.object(elo_tools, "_query_remote_server_telemetry", side_effect=AssertionError("Should not query SSH servers")):
            telemetry_events = []
            elo_tools.set_server_telemetry_hud_callback(telemetry_events.append)
            tel_out = elo_tools.get_pc_hardware_telemetry(include_servers=True, server_target="all")
            self.assertIn("TELEMETRIA DE HARDWARE", tel_out)
            self.assertEqual(len(telemetry_events), 1)
            self.assertEqual(len(telemetry_events[0]["servers"]), 1)


if __name__ == "__main__":
    unittest.main()
