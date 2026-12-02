import unittest
from unittest.mock import patch

import elo_tools
import tool_policy


class WindowsBrightnessToolTests(unittest.TestCase):
    def test_action_and_level_are_validated_before_accessing_hardware(self):
        self.assertIn("Ação inválida", elo_tools.control_windows_brightness("shutdown"))
        self.assertIn("entre 0 e 100", elo_tools.control_windows_brightness("set", 101))
        self.assertIn("entre 1 e 100", elo_tools.control_windows_brightness("increase", 0))

    def test_reports_platform_limit_outside_windows(self):
        with patch("elo_tools.sys.platform", "linux"):
            result = elo_tools.control_windows_brightness("status")
        self.assertIn("apenas no Windows", result)

    def test_adjusts_brightness_through_supported_windows_provider(self):
        with patch("elo_tools.sys.platform", "win32"), patch.object(
            elo_tools, "_windows_brightness_wmi", return_value={"average": 42, "displays": 1}
        ) as wmi:
            result = elo_tools.control_windows_brightness("set", 42)
        wmi.assert_called_once_with("set", 42)
        self.assertEqual(result, "Brilho ajustado: 42% em 1 tela(s).")

    def test_falls_back_to_ddc_ci_for_external_monitors(self):
        with patch("elo_tools.sys.platform", "win32"), patch.object(
            elo_tools, "_windows_brightness_wmi", side_effect=RuntimeError("WMI unavailable")
        ), patch.object(elo_tools, "_windows_brightness_ddc", return_value={"average": 60, "displays": 2}) as ddc:
            result = elo_tools.control_windows_brightness("increase")
        ddc.assert_called_once_with("increase", 10)
        self.assertEqual(result, "Brilho ajustado: 60% em 2 tela(s).")

    def test_brightness_tool_uses_the_computer_permission(self):
        with patch("elo_config._read_config_json", return_value={"permissions": {"computer": True}}):
            self.assertIsNone(tool_policy.check_tool("control_windows_brightness"))
        with patch("elo_config._read_config_json", return_value={"permissions": {"computer": False}}):
            self.assertIn("permissão computer", tool_policy.check_tool("control_windows_brightness"))

    def test_tool_is_registered_for_chat(self):
        tools = {tool.__name__: tool for tool in elo_tools.get_all_tools()}
        self.assertIn("control_windows_brightness", tools)


if __name__ == "__main__":
    unittest.main()
