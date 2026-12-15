# -*- coding: utf-8 -*-
"""Testes de unidade para Trava de Auto-Preservação do Elo, Busca nas Lojas."""

import unittest
from unittest.mock import MagicMock, patch
import os
import sys

# Garante raiz do projeto e pasta computer-use no path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

COMPUTER_USE_DIR = os.path.join(PROJECT_ROOT, "tools", "computer-use")
if COMPUTER_USE_DIR not in sys.path:
    sys.path.insert(0, COMPUTER_USE_DIR)

import elo_tools


class TestAutoPreservationAndAppStore(unittest.TestCase):
    """Verifica a auto-preservação do Elo, busca na Google Play/Microsoft Store e trava de fechamento acidental."""

    def test_close_application_blocks_elo_and_jinx(self):
        """Elo e Jinx nunca podem ser encerrados via close_application."""
        for target in ["Elo", "elo", "Elo Neural", "Jinx", "jinx", "Jinx Neural", elo_tools._PROJECT_ALIAS, "Sol 2.0"]:
            res = elo_tools.close_application(target)
            self.assertIn("Aviso de proteção", res)
            self.assertIn("ULTRON Neural não pode encerrar a si mesmo", res)
            self.assertIn("100% ativa", res)

    @patch("subprocess.run")
    def test_close_application_external_store(self, mock_run):
        """Ao pedir para fechar a loja/Microsoft Store, fecha o processo WinStore.App.exe."""
        mock_run.return_value = MagicMock(returncode=0)
        res = elo_tools.close_application("Microsoft Store")
        self.assertIn("Fechei a janela da Microsoft Store", res)
        self.assertIn("100% ativa", res)
        mock_run.assert_called_with(["taskkill", "/F", "/IM", "WinStore.App.exe"], capture_output=True, check=False)

    @patch("elo_tools.open_browser_url")
    def test_search_app_store_google(self, mock_browser):
        """Busca na loja do Google deve direcionar para Google Play Store no navegador."""
        mock_browser.return_value = True
        res = elo_tools.search_app_store("WhatsApp", store="google")
        self.assertIn("Google Play Store", res)
        mock_browser.assert_called_once()
        args, kwargs = mock_browser.call_args
        self.assertIn("play.google.com/store/search?q=WhatsApp&c=apps", args[0])

    @patch("os.startfile", create=True)
    def test_search_app_store_microsoft(self, mock_startfile):
        """Busca na Microsoft Store deve invocar o protocolo ms-windows-store."""
        mock_startfile.return_value = None
        res = elo_tools.search_app_store("Telegram", store="microsoft")
        self.assertIn("Microsoft Store", res)
        mock_startfile.assert_called_once_with("ms-windows-store://search/?query=Telegram")

    def test_search_app_store_empty(self):
        """Busca vazia deve solicitar o nome do app."""
        res = elo_tools.search_app_store("")
        self.assertIn("Por favor, indique qual aplicativo", res)

    def test_end_conversation_rejects_empty_reason(self):
        """end_conversation sem motivo ou sem despedida expressa deve rejeitar o encerramento."""
        mock_cb = MagicMock()
        with patch.object(elo_tools, "_on_end_call", mock_cb):
            res_empty = elo_tools.end_conversation("")
            self.assertIn("A conversa continua 100% ativa", res_empty)
            mock_cb.assert_not_called()

            res_unrelated = elo_tools.end_conversation("vamos continuar trabalhando")
            self.assertIn("A conversa continua 100% ativa", res_unrelated)
            mock_cb.assert_not_called()

    @patch("elo_tools.close_application")
    def test_end_conversation_redirects_store_closing(self, mock_close_app):
        """Quando o usuário diz para fechar a loja/app via end_conversation, redireciona para close_application."""
        mock_close_app.return_value = "Fechei a janela da Microsoft Store para você! 💙"
        mock_cb = MagicMock()
        with patch.object(elo_tools, "_on_end_call", mock_cb):
            res = elo_tools.end_conversation("fecha a loja")
            self.assertIn("Microsoft Store", res)
            mock_close_app.assert_called_once_with("Microsoft Store")
            mock_cb.assert_not_called()

    def test_end_conversation_valid_farewell_executes(self):
        """Despedida expressa legítima deve encerrar a chamada."""
        mock_cb = MagicMock()
        with patch.object(elo_tools, "_on_end_call", mock_cb):
            res = elo_tools.end_conversation("pode desligar a chamada, tchau")
            self.assertIn("Conversa encerrada com sucesso", res)
            mock_cb.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Win32 window handles")
    def test_engine_close_window_raises_permission_error_on_elo(self):
        """A engine de computer-use não permite fechar a janela do Elo."""
        from engine import SolComputerUse
        engine = SolComputerUse()
        with patch.object(engine, "is_protected_window", return_value=True), self.assertRaises(PermissionError):
            engine.close_window(0x1234)

    @patch("elo_tools._is_protected_elo_window", return_value=True)
    def test_computer_press_key_blocks_alt_f4_when_elo_active(self, mock_prot):
        """computer_press_key bloqueia alt+f4 quando a janela em foco é do Elo."""
        with patch("ctypes.windll", create=True) as dll, patch.object(elo_tools, "_get_computer_engine") as engine:
            dll.user32.GetForegroundWindow.return_value = 123
            res = elo_tools.computer_press_key("alt+f4")
            mock_prot.assert_called_once_with(123)
            engine.return_value.press_key.assert_not_called()
        self.assertIn("auto-preservação", res)

    @patch("elo_tools._get_computer_engine")
    def test_computer_press_key_handles_permission_error(self, mock_get_engine):
        """computer_press_key repassa aviso quando o motor bloqueia tecla por auto-preservação."""
        mock_engine = MagicMock()
        mock_engine.press_key.side_effect = PermissionError("Janela protegida.")
        mock_get_engine.return_value = mock_engine

        res = elo_tools.computer_press_key("enter")
        self.assertIn("Aviso de proteção", res)


if __name__ == "__main__":
    unittest.main()
