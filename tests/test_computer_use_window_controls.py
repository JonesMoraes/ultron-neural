# -*- coding: utf-8 -*-
"""Testes de unidade para Controle Avançado de Janelas, Pastas e Aplicativos no Computer Use."""

import unittest
from unittest.mock import MagicMock, patch
import os
import sys
from pathlib import Path

# Garante raiz do projeto e pasta computer-use no path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

COMPUTER_USE_DIR = os.path.join(PROJECT_ROOT, "tools", "computer-use")
if COMPUTER_USE_DIR not in sys.path:
    sys.path.insert(0, COMPUTER_USE_DIR)

import elo_tools
if sys.platform != "win32":
    raise unittest.SkipTest("Computer Use requires Win32 window APIs")

from engine import SolComputerUse, SW_MINIMIZE, SW_MAXIMIZE, SW_RESTORE


class TestComputerUseWindowControls(unittest.TestCase):
    """Testa busca inteligente de janelas, minimização, maximização e abertura de pastas no Windows."""

    def setUp(self):
        self.engine = SolComputerUse()

    def test_clean_window_query_strips_common_prefixes(self):
        """Verifica se prefixos como 'pasta', 'a pasta de', 'o aplicativo' são limpos."""
        self.assertEqual(self.engine._clean_window_query("pasta Downloads"), "downloads")
        self.assertEqual(self.engine._clean_window_query("a pasta de downloads"), "downloads")
        self.assertEqual(self.engine._clean_window_query("o aplicativo Bloco de Notas"), "bloco de notas")
        self.assertEqual(self.engine._clean_window_query("a janela do Chrome"), "chrome")
        self.assertEqual(self.engine._clean_window_query("o programa VLC"), "vlc")

    def test_find_window_with_folder_prefix(self):
        """find_window deve encontrar uma pasta aberta no Windows Explorer mesmo com prefixo 'pasta'."""
        mock_windows = [
            {"hwnd": 0x101, "hwnd_hex": "0x101", "title": "Downloads", "process_name": "explorer.exe", "pid": 111, "is_iconic": False, "is_active": False},
            {"hwnd": 0x102, "hwnd_hex": "0x102", "title": "Documentos", "process_name": "explorer.exe", "pid": 112, "is_iconic": False, "is_active": False},
        ]
        with patch.object(self.engine, "list_windows", return_value=mock_windows):
            w = self.engine.find_window("pasta Downloads")
            self.assertIsNotNone(w)
            self.assertEqual(w["hwnd"], 0x101)

            w_doc = self.engine.find_window("a pasta de documentos")
            self.assertIsNotNone(w_doc)
            self.assertEqual(w_doc["hwnd"], 0x102)

    def test_find_window_generic_pasta(self):
        """find_window('pasta') deve retornar a pasta aberta no Explorador."""
        mock_windows = [
            {"hwnd": 0x201, "hwnd_hex": "0x201", "title": "Projetos", "process_name": "explorer.exe", "pid": 222, "is_iconic": False, "is_active": False},
        ]
        with patch.object(self.engine, "list_windows", return_value=mock_windows):
            w = self.engine.find_window("pasta")
            self.assertIsNotNone(w)
            self.assertEqual(w["title"], "Projetos")

    def test_find_window_app_aliases(self):
        """find_window deve resolver aliases populares como 'bloco de notas' -> notepad.exe."""
        mock_windows = [
            {"hwnd": 0x301, "hwnd_hex": "0x301", "title": "Sem título - Bloco de Notas", "process_name": "notepad.exe", "pid": 333, "is_iconic": False, "is_active": False},
            {"hwnd": 0x302, "hwnd_hex": "0x302", "title": "Google Chrome", "process_name": "chrome.exe", "pid": 334, "is_iconic": False, "is_active": False},
        ]
        with patch.object(self.engine, "list_windows", return_value=mock_windows):
            w_np = self.engine.find_window("notepad")
            self.assertIsNotNone(w_np)
            self.assertEqual(w_np["hwnd"], 0x301)

            w_chrome = self.engine.find_window("navegador")
            self.assertIsNotNone(w_chrome)
            self.assertEqual(w_chrome["hwnd"], 0x302)

    @patch("ctypes.windll.user32.ShowWindow")
    @patch("ctypes.windll.user32.ShowWindowAsync")
    def test_engine_minimize_maximize_restore(self, mock_show_async, mock_show):
        """Verifica se minimize_window, maximize_window e restore_window chamam ShowWindow com as flags corretas."""
        mock_show.return_value = True
        mock_show_async.return_value = True

        mock_windows = [
            {"hwnd": 0x401, "hwnd_hex": "0x401", "title": "Downloads", "process_name": "explorer.exe", "pid": 444, "is_iconic": False, "is_active": False},
        ]
        with patch.object(self.engine, "list_windows", return_value=mock_windows):
            res_min = self.engine.minimize_window("Downloads")
            self.assertTrue(res_min.get("minimized"))
            self.assertEqual(res_min["hwnd"], 0x401)
            mock_show.assert_called_with(0x401, SW_MINIMIZE)

            res_max = self.engine.maximize_window("Downloads")
            self.assertTrue(res_max.get("maximized"))
            self.assertEqual(res_max["hwnd"], 0x401)
            mock_show.assert_called_with(0x401, SW_MAXIMIZE)

            res_rest = self.engine.restore_window("Downloads")
            self.assertTrue(res_rest.get("restored"))
            self.assertEqual(res_rest["hwnd"], 0x401)
            mock_show.assert_called_with(0x401, SW_RESTORE)

    @patch("engine.ensure_default_desktop")
    @patch.object(SolComputerUse, "press_key")
    def test_engine_minimize_all(self, mock_press_key, mock_ensure):
        """minimize_all deve enviar Win+D para mostrar a área de trabalho."""
        res = self.engine.minimize_all()
        self.assertTrue(res.get("minimized_all"))
        mock_press_key.assert_called_with("win+d")

    @patch("elo_tools._get_computer_engine")
    def test_elo_tools_minimize_application(self, mock_get_engine):
        """elo_tools.minimize_application deve interagir corretamente com a engine."""
        mock_eng = MagicMock()
        mock_eng.minimize_window.return_value = {"minimized": True, "hwnd": 0x501, "title": "Downloads"}
        mock_get_engine.return_value = mock_eng

        res = elo_tools.minimize_application("pasta Downloads")
        self.assertIn("Minimizei", res)
        self.assertIn("Downloads", res)
        mock_eng.minimize_window.assert_called_once_with("pasta Downloads")

    @patch("elo_tools._get_computer_engine")
    def test_elo_tools_minimize_all_windows(self, mock_get_engine):
        """elo_tools.minimize_application com 'todas as janelas' minimiza tudo."""
        mock_eng = MagicMock()
        mock_eng.minimize_all.return_value = {"minimized_all": True}
        mock_get_engine.return_value = mock_eng

        res = elo_tools.minimize_application("todas as janelas")
        self.assertIn("Área de Trabalho", res)
        mock_eng.minimize_all.assert_called_once()

    @patch("elo_tools._get_computer_engine")
    def test_elo_tools_maximize_application(self, mock_get_engine):
        """elo_tools.maximize_application maximiza a janela informada."""
        mock_eng = MagicMock()
        mock_eng.maximize_window.return_value = {"maximized": True, "hwnd": 0x601, "title": "Google Chrome"}
        mock_get_engine.return_value = mock_eng

        res = elo_tools.maximize_application("Chrome")
        self.assertIn("Maximizei", res)
        self.assertIn("Google Chrome", res)
        mock_eng.maximize_window.assert_called_once_with("Chrome")

    @patch("elo_tools._get_computer_engine")
    def test_elo_tools_restore_application(self, mock_get_engine):
        """elo_tools.restore_application restaura o tamanho padrão da janela."""
        mock_eng = MagicMock()
        mock_eng.restore_window.return_value = {"restored": True, "hwnd": 0x701, "title": "Calculadora"}
        mock_get_engine.return_value = mock_eng

        res = elo_tools.restore_application("Calculadora")
        self.assertIn("Restaurei", res)
        self.assertIn("Calculadora", res)
        mock_eng.restore_window.assert_called_once_with("Calculadora")

    @patch("elo_tools.launch_file_on_windows")
    def test_open_application_opens_known_user_folders(self, mock_launch):
        """open_application deve abrir pastas de usuário no Explorador quando chamado por nome de pasta."""
        mock_launch.return_value = (True, "Pasta aberta com sucesso.")

        res_dl = elo_tools.open_application("pasta Downloads")
        self.assertIn("Abri a pasta", res_dl)
        self.assertIn("Downloads", res_dl)
        mock_launch.assert_called()

        res_doc = elo_tools.open_application("Documentos")
        self.assertIn("Abri a pasta", res_doc)
        self.assertIn("Documentos", res_doc)


if __name__ == "__main__":
    unittest.main()
