"""Testes TDD para controle cirúrgico de janelas no Windows:
- Maximizar, minimizar e restaurar ('deixar quadradinho') inclusive sem nome específico (janela ativa).
- Trazer janelas para frente via computer_focus_window.
- Diretrizes estritas no system prompt proibindo inspeção visual para redimensionamento.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chatbot_gemini_text
import elo_tools


class TestWindowShortcutsAndFocus(unittest.TestCase):
    def setUp(self):
        elo_tools.clear_recent_execution_guards()

    def test_maximize_application_without_app_name_targets_foreground_window(self):
        fake_engine = MagicMock()
        fake_engine.get_foreground_window_title.return_value = "Bloco de Notas"
        fake_engine.maximize_window.return_value = {"title": "Bloco de Notas", "hwnd": 12345}
        
        with patch.object(elo_tools, "_get_computer_engine", return_value=fake_engine):
            res = elo_tools.maximize_application("")
            self.assertNotIn("Erro: Informe o nome", res)
            self.assertIn("Bloco de Notas", res)
            fake_engine.maximize_window.assert_called_once()

    def test_restore_application_with_quadradinho_synonyms_restores_window(self):
        fake_engine = MagicMock()
        fake_engine.get_foreground_window_title.return_value = "Calculadora"
        fake_engine.restore_window.return_value = {"title": "Calculadora", "hwnd": 54321}
        
        with patch.object(elo_tools, "_get_computer_engine", return_value=fake_engine):
            for term in ["quadradinho", "deixar quadradinho", "tamanho normal", ""]:
                fake_engine.reset_mock()
                res = elo_tools.restore_application(term)
                self.assertNotIn("Erro: Informe o nome", res)
                self.assertIn("Calculadora", res)
                fake_engine.restore_window.assert_called_once()

    def test_minimize_application_single_foreground_when_generic(self):
        fake_engine = MagicMock()
        fake_engine.get_foreground_window_title.return_value = "Explorador de Arquivos"
        fake_engine.minimize_window.return_value = {"title": "Explorador de Arquivos", "hwnd": 67890}
        
        with patch.object(elo_tools, "_get_computer_engine", return_value=fake_engine):
            res = elo_tools.minimize_application("ela")
            self.assertIn("Explorador de Arquivos", res)
            fake_engine.minimize_window.assert_called_once()

    def test_computer_focus_window_brings_window_to_front_with_aura(self):
        fake_engine = MagicMock()
        fake_engine.find_window.return_value = {"hwnd": 0x1A2B, "title": "VLC media player"}
        
        with patch.object(elo_tools, "_get_computer_engine", return_value=fake_engine):
            res = elo_tools.computer_focus_window("VLC")
            fake_engine.focus_window.assert_called_once_with(0x1A2B, show_aura=True)
            self.assertIn("VLC media player", res)

    def test_system_prompt_has_strict_window_action_rules(self):
        prompt_elo = chatbot_gemini_text.load_system_prompt("elo")
        prompt_jinx = chatbot_gemini_text.load_system_prompt("jinx")
        
        for prompt in [prompt_elo, prompt_jinx]:
            self.assertIn("quadradinho", prompt.lower(), "Prompt deve instruir o termo 'quadradinho' para restaurar janela")
            self.assertIn("trazer para frente", prompt.lower(), "Prompt deve instruir ação de trazer janela para frente")
            self.assertIn("computer_focus_window", prompt, "Prompt deve referenciar computer_focus_window")
            self.assertIn("NUNCA tente usar computer_inspect_window", prompt, "Prompt deve proibir inspeção visual para redimensionar janela")


if __name__ == "__main__":
    unittest.main()
