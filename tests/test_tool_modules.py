import inspect
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import elo_browser_tools as browser
import elo_file_tools as files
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
        }
        for name, params in cases.items():
            with self.subTest(name=name):
                tool = elo_tools.TOOL_REGISTRY[name]
                self.assertIs(tool, getattr(elo_tools, name))
                self.assertIs(catalog[name], tool)
                self.assertEqual(list(inspect.signature(tool).parameters), params)
                self.assertTrue(inspect.getdoc(tool))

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
