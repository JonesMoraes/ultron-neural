import inspect
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import elo_agenda_tools as agenda
import elo_browser_tools as browser
import elo_diary_tools as diary
import elo_file_tools as files
import elo_integration_tools as integrations
import elo_map_tools as maps
import elo_mcp_tools as mcp
import elo_media_tools as media
import elo_tools
import elo_window_tools as windows


class ToolModuleTests(unittest.TestCase):
    def test_registry_keeps_public_functions_and_hides_dependencies(self):
        catalog = {tool.__name__: tool for tool in elo_tools.get_all_tools()}
        cases = {
            "create_folder": ["folder_path"],
            "move_or_rename": ["source_path", "destination_path", "overwrite"],
            "copy_file_or_folder": ["source_path", "destination_path"],
            "delete_file_or_folder": ["path"],
            "read_file": ["file_path", "start_line", "end_line"],
            "replace_in_file": ["file_path", "target_text", "replacement_text"],
            "list_directory": ["directory_path", "max_depth"],
            "open_browser_url": ["url", "query", "browser"],
            "search_app_store": ["app_name", "store"],
            "minimize_application": ["app_name"],
            "maximize_application": ["app_name"],
            "restore_application": ["app_name"],
            "run_command": ["command", "timeout_seconds"],
            "run_powershell": ["command", "timeout_seconds"],
            "run_python_code": ["code", "timeout_seconds"],
            "search_web": ["query", "max_results", "deep_search"],
            "get_weather_and_project": ["location", "state", "day"],
            "get_current_song_info": [],
            "list_available_songs": ["folder_hint"],
            "load_music_folder": ["folder_name_or_path", "copy_to_library"],
            "control_media_playback": ["action", "target", "volume_percent"],
            "create_document": ["title", "content", "format", "file_name", "theme", "open_after"],
            "search_and_project_image": ["query", "caption"],
            "generate_image": ["prompt", "aspect_ratio", "file_name", "caption", "open_after"],
            "project_planetary_map": ["location", "mode"],
            "schedule_agenda_reminder": ["title", "date", "time", "theme", "notes"],
            "manage_agenda_reminder": ["action", "reminder_id", "title", "date", "time", "completed"],
            "manage_agenda_tasks": ["action", "title", "priority", "due_date", "notes", "task_id", "completed"],
            "list_agenda_overview": ["date"],
            "manage_user_list": ["action", "list_name", "items", "item_text", "item_index", "category"],
            "open_agenda_panel": ["open_drawer", "tab"],
            "consult_external_reasoning": ["task"],
            "configure_telegram": ["token", "allowed_user_ids"],
            "start_telegram_gateway": [],
            "stop_telegram_gateway": [],
            "get_telegram_gateway_status": [],
            "recall_memory": ["query"],
            "mcp_list_tools": [],
            "mcp_call_tool": ["name", "arguments_json"],
            "get_memory_status": [],
            "compact_memory_now": [],
            "record_diary_entry": ["title", "content", "category", "tags"],
            "search_diary_notes": ["query"],
            "toggle_diary_drawer": ["open_drawer", "category", "search_query"],
            "delete_diary_entry": ["filename", "title"],
        }
        for name, params in cases.items():
            with self.subTest(name=name):
                tool = elo_tools.TOOL_REGISTRY[name]
                self.assertIs(tool, getattr(elo_tools, name))
                self.assertIs(catalog[name], tool)
                self.assertEqual(list(inspect.signature(tool).parameters), params)
                self.assertTrue(inspect.getdoc(tool))

    def test_mcp_invalid_arguments_do_not_start_a_process(self):
        with patch("mcp_runtime.MCPRuntime") as runtime:
            self.assertIn("objeto JSON", mcp.mcp_call_tool(elo_tools, "test::tool", "[]"))
            runtime.assert_not_called()

    def test_mcp_always_closes_runtime_on_failure(self):
        for method in ("list_tools", "call_tool"):
            with self.subTest(method=method), patch("mcp_runtime.MCPRuntime") as runtime:
                getattr(runtime.return_value, method).side_effect = RuntimeError("offline")
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    if method == "list_tools":
                        mcp.mcp_list_tools()
                    else:
                        mcp.mcp_call_tool(Mock(_on_mcp_hud=None), "test::tool")
                runtime.return_value.close.assert_called_once_with()

    def test_diary_aliases_share_the_public_drawer_hook(self):
        for alias in ("navigate_diary", "open_diary_drawer"):
            self.assertIs(elo_tools.TOOL_REGISTRY[alias], elo_tools.toggle_diary_drawer)

    def test_diary_deletion_only_notifies_for_deleted_entries(self):
        notify = Mock()
        with patch("elo_diary.delete_diary_note") as delete:
            delete.return_value = {"status": "not_found"}
            diary.delete_diary_entry(title="Teste", on_hud=notify)
            notify.assert_not_called()
            deleted = {"status": "deleted", "filename": "teste.md"}
            delete.return_value = deleted
            diary.delete_diary_entry(filename="teste.md", on_hud=notify)
            delete.assert_called_with(filename="teste.md", title="")
            notify.assert_called_once_with({"type": "diary_hud", "action": "deleted", "entry": deleted})

    def test_compaction_keeps_recent_turns_without_cloud_credentials(self):
        import elo_memory

        with patch.object(elo_memory, "_resolve_active_gemini_key", return_value=""), \
                patch.object(elo_memory, "compact_session", return_value={"reason": "sem turnos"}) as compact:
            self.assertIn("sem turnos", diary.compact_memory_now())
            compact.assert_called_once_with(keep_recent=elo_memory.KEEP_RECENT_TURNS, client=None)

    def test_document_heading_escapes_plain_text(self):
        result = elo_tools._markdown_to_document_html("# A & B")
        self.assertIn("<h1>A &amp; B</h1>", result)

    def test_image_filter_checks_extension_before_query_string(self):
        self.assertTrue(elo_tools._is_bad_image_url("https://example.org/icon.SVG?v=1"))
        self.assertFalse(elo_tools._is_bad_image_url("https://example.org/photo.jpg?v=1"))

    def test_reminder_notifies_only_after_creation(self):
        notify = Mock()
        reminder = {"title": "Revisar"}
        with patch("elo_agenda.add_reminder") as add:
            add.return_value = {"status": "error"}
            agenda.schedule_agenda_reminder("Revisar", notify=notify)
            notify.assert_not_called()
            add.return_value = {"status": "created", "reminder": reminder}
            agenda.schedule_agenda_reminder("Revisar", notify=notify)
            notify.assert_called_once_with("reminder_created", {"reminder": reminder})

    def test_map_zoom_keeps_last_location(self):
        result = maps.detect_planetary_map_intent("aproximar", last_location="Recife")
        self.assertEqual(result, {"action": "zoom_in", "location": "Recife"})

    def test_telegram_requires_internet_permission_before_configuration(self):
        with patch("elo_config._read_config_json", return_value={"permissions": {"internet": False}}), \
                patch("elo_telegram_bot.configure") as configure:
            self.assertIn("internet", integrations.configure_telegram("test", "123"))
            configure.assert_not_called()

    def test_media_aliases_share_cooldown_only_for_the_same_sender(self):
        first, second = Mock(return_value=True), Mock(return_value=True)
        media._reset_media_transport_cooldown()
        self.addCleanup(media._reset_media_transport_cooldown)
        for action, sender in (("next", first), ("pular", first), ("next", second)):
            media.control_media_playback(action, send_key=sender, on_hud=None, get_volume=Mock())
        first.assert_called_once()
        second.assert_called_once()

    def test_file_denial_precedes_search_and_preview(self):
        denied = Mock(side_effect=PermissionError("bloqueado"))
        search, preview = Mock(), Mock()
        result = files.read_file("sample", resolve_path=denied, find_file=search, preview_file=preview)
        self.assertIn("bloqueado", result)
        search.assert_not_called()
        preview.assert_not_called()

    def test_browser_maps_and_fallback_selection_without_launching(self):
        target = browser.browser_target("mapas", "", location="São Paulo", shortcuts={}, authorize_path=Mock())
        self.assertIn("S%C3%A3o%20Paulo", target)
        with tempfile.TemporaryDirectory() as directory:
            edge = Path(directory) / "test browser.exe"
            edge.touch()
            command, label, hints = browser.browser_command(target, "chrome", None, str(edge))
            self.assertEqual(command, f'"{edge}" "{target}"')
            self.assertEqual((label, hints), ("Microsoft Edge", ("msedge.exe",)))

    def test_protected_foreground_is_never_resolved_as_generic_target(self):
        engine = Mock()
        engine.get_foreground_window_title.return_value = "ULTRON"
        engine.find_window.return_value = {"title": "ULTRON", "hwnd": 12}
        engine.is_protected_window.return_value = True
        self.assertEqual(windows.resolve_target_window_name("", get_engine=lambda: engine), "")
        engine.is_protected_window.assert_called_with(12)
