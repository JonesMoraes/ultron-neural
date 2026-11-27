"""Testes TDD para Fase 3 (UI Automation nativa Windows) e Fase 5 (Roteamento Browser vs Desktop)."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CU_DIR = ROOT / "tools" / "computer-use"
if str(CU_DIR) not in sys.path:
    sys.path.insert(0, str(CU_DIR))

import chatbot_gemini_text
import elo_tools


class TestComputerUseUIA(unittest.TestCase):
    def setUp(self):
        elo_tools.clear_recent_execution_guards()

    def test_uia_inspector_module_exists_and_matches_by_ref_and_name(self):
        import uia_inspector

        sample_controls = [
            {"ref": "u1", "control_type": "Button", "name": "Salvar", "automation_id": "btnSave", "x": 420, "y": 580, "width": 80, "height": 32},
            {"ref": "u2", "control_type": "MenuItem", "name": "Configurações", "automation_id": "menuCfg", "x": 120, "y": 40, "width": 100, "height": 28},
            {"ref": "u3", "control_type": "Edit", "name": "Pesquisar arquivos", "automation_id": "searchBox", "x": 600, "y": 90, "width": 220, "height": 30},
        ]

        formatted = uia_inspector.format_ui_tree("Bloco de Notas", 0x100, sample_controls)
        self.assertIn("[ref=u1]", formatted)
        self.assertIn("Salvar", formatted)
        self.assertIn("(420, 580)", formatted)

        # Match por ref (com e sem colchetes), nome exato e parcial sem acento
        self.assertEqual(uia_inspector.find_ui_target(sample_controls, "u1")["name"], "Salvar")
        self.assertEqual(uia_inspector.find_ui_target(sample_controls, "[ref=u2]")["name"], "Configurações")
        self.assertEqual(uia_inspector.find_ui_target(sample_controls, "configuracoes")["ref"], "u2")
        self.assertEqual(uia_inspector.find_ui_target(sample_controls, "Pesquisar")["ref"], "u3")

    def test_computer_inspect_window_and_click_ui_registered_and_work(self):
        all_names = {fn.__name__ for fn in elo_tools.get_all_tools()}
        self.assertIn("computer_inspect_window", elo_tools.TOOL_REGISTRY)
        self.assertIn("computer_click_ui", elo_tools.TOOL_REGISTRY)
        self.assertIn("computer_inspect_window", all_names)
        self.assertIn("computer_click_ui", all_names)

        mock_eng = MagicMock()
        mock_eng.find_window.return_value = {"hwnd": 0x222, "title": "Bloco de Notas"}
        mock_eng.focus_window.return_value = True
        mock_eng.click.return_value = True
        mock_eng.get_foreground_window_title.return_value = "Bloco de Notas"

        sample_controls = [
            {"ref": "u1", "control_type": "Button", "name": "Salvar", "automation_id": "btnSave", "x": 420, "y": 580, "width": 80, "height": 32},
        ]
        mock_eng.inspect_window_ui.return_value = sample_controls

        with patch.object(elo_tools, "_get_computer_engine", return_value=mock_eng):
            inspected = elo_tools.computer_inspect_window("Bloco de Notas")
            self.assertIn("[ref=u1]", inspected)
            self.assertIn("Salvar", inspected)

            clicked = elo_tools.computer_click_ui("Bloco de Notas", "Salvar")
            self.assertIn("Salvar", clicked)
            mock_eng.click.assert_called_once_with(420, 580, button="left", clicks=1, glide=True, _already_scaled=True)

    def test_computer_inspect_window_graceful_fallback_when_no_controls(self):
        mock_eng = MagicMock()
        mock_eng.find_window.return_value = {"hwnd": 0x333, "title": "Jogo Canvas"}
        mock_eng.inspect_window_ui.return_value = []

        with patch.object(elo_tools, "_get_computer_engine", return_value=mock_eng):
            res = elo_tools.computer_inspect_window("Jogo Canvas")
        self.assertIn("computer_screenshot", res)

    def test_system_prompt_routes_chrome_to_browser_agent_and_windows_apps_to_uia(self):
        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("computer_inspect_window", prompt)
        self.assertIn("computer_click_ui", prompt)
        self.assertIn("computer_batch", prompt)


if __name__ == "__main__":
    unittest.main()
