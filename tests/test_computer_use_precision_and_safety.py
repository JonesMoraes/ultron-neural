"""Testes TDD para Fases 1, 2 e 4 do Plano de Fechamento do Computer Use."""

import ctypes
import json
import os
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CU_DIR = ROOT / "tools" / "computer-use"
if str(CU_DIR) not in sys.path:
    sys.path.insert(0, str(CU_DIR))

import elo_config
import elo_tools
import tool_policy
if sys.platform != "win32":
    raise unittest.SkipTest("Computer Use requires Win32 input APIs")

import engine as cu_engine
import overlay as cu_overlay
from engine import SolComputerUse


class TestComputerUsePrecisionAndSafety(unittest.TestCase):
    def setUp(self):
        elo_tools.clear_recent_execution_guards()
        self.engine = SolComputerUse(enable_visual_aura=False)

    def test_monitor_info_pointer_signature_is_shared_across_modules(self):
        runner = cu_overlay._load_overlay_runner()
        self.assertIs(cu_engine.user32.GetMonitorInfoW.argtypes[1], ctypes.c_void_p)
        self.assertIs(runner.user32.GetMonitorInfoW.argtypes[1], ctypes.c_void_p)

    def test_computer_use_border_stays_active_until_last_call_finishes(self):
        entered = threading.Event()
        observed_stop = []

        class Runner:
            @staticmethod
            def show_smooth_smoky_aura(**kwargs):
                stop_event = kwargs["stop_event"]
                entered.set()
                stop_event.wait(timeout=1.0)
                observed_stop.append(stop_event.is_set())

        with patch.object(cu_overlay, "_load_overlay_runner", return_value=Runner):
            cu_overlay.set_computer_control_border(True)
            self.assertTrue(entered.wait(timeout=0.5))
            cu_overlay.set_computer_control_border(True)
            cu_overlay.set_computer_control_border(False, release_delay=0.01)
            time.sleep(0.04)
            self.assertTrue(cu_overlay._CONTROL_BORDER_THREAD.is_alive())
            cu_overlay.set_computer_control_border(False, release_delay=0.01)
            time.sleep(0.04)

        self.assertEqual(observed_stop, [True])

    # ── Fase 1: Precisão, Invalidação de Cache e Detecção UIPI/UAC ──────────

    def test_screenshot_cache_invalidated_after_click_and_type(self):
        mock_eng = MagicMock()
        mock_eng.find_window.return_value = {"hwnd": 0x1234, "title": "Bloco de Notas"}
        mock_eng.click_window.return_value = True
        mock_eng.click.return_value = True
        mock_eng.type_text.return_value = True
        mock_eng.get_foreground_window_title.return_value = "Bloco de Notas"

        with patch.object(elo_tools, "_get_computer_engine", return_value=mock_eng):
            elo_tools._last_screenshot_timestamp = time.time()
            elo_tools.computer_click(100, 120, window="Bloco de Notas")
            self.assertEqual(
                elo_tools._last_screenshot_timestamp,
                0.0,
                "computer_click deve invalidar o cooldown de screenshot para permitir verificação imediata",
            )

            elo_tools._last_screenshot_timestamp = time.time()
            elo_tools.computer_type_text("oi")
            self.assertEqual(
                elo_tools._last_screenshot_timestamp,
                0.0,
                "computer_type_text deve invalidar o cooldown de screenshot",
            )

    def test_click_window_does_not_double_scale_when_screen_capture_was_scaled(self):
        # Simula captura de tela inteira redimensionada (scale_x=2.0) seguida de click_window em janela real
        self.engine.last_capture_info = {
            "hwnd": 0,
            "win_w": 3840,
            "win_h": 2160,
            "img_w": 1920,
            "img_h": 1080,
            "scale_x": 2.0,
            "scale_y": 2.0,
            "timestamp": time.time(),
        }
        recorded_coords = []

        def fake_get_rect(hwnd, rect_ptr):
            rect_ptr._obj.left = 100
            rect_ptr._obj.top = 50
            rect_ptr._obj.right = 900
            rect_ptr._obj.bottom = 650
            return 1

        def fake_glide(x, y, **kw):
            recorded_coords.append((x, y))

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(cu_engine.user32, "GetWindowRect", side_effect=fake_get_rect),
            patch.object(cu_engine.user32, "SendInput", return_value=1),
            patch.object(self.engine, "focus_window", return_value=True),
            patch.object(self.engine, "glide_mouse", side_effect=fake_glide),
        ):
            self.engine.click_window(0x5555, 200, 150, focus_first=True, glide=True)

        # Esperado: rect.left(100) + 200 = 300, rect.top(50) + 150 = 200 (NÃO 600, 400!)
        self.assertEqual(recorded_coords, [(300, 200)])

    def test_send_input_zero_raises_permission_error_for_uac_or_admin_window(self):
        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(cu_engine.user32, "SetCursorPos", return_value=1),
            patch.object(cu_engine.user32, "SendInput", return_value=0),
        ):
            with self.assertRaises(PermissionError) as ctx:
                self.engine.click(100, 100, glide=False, show_pulse=False)
            self.assertIn("administrador", str(ctx.exception).lower())

    def test_click_reports_post_action_foreground_window(self):
        mock_eng = MagicMock()
        mock_eng.click.return_value = True
        mock_eng.get_foreground_window_title.return_value = "Salvar Como"
        with patch.object(elo_tools, "_get_computer_engine", return_value=mock_eng):
            out = elo_tools.computer_click(250, 300)
        self.assertIn("Salvar Como", out)

    # ── Fase 2: Drag, Hover, Batch, Teclas e \n ────────────────────────────

    def test_engine_drag_moves_from_start_to_end_and_releases(self):
        self.assertTrue(hasattr(self.engine, "drag"), "SolComputerUse precisa implementar drag()")
        flags_sent = []

        def fake_send_input(count, p_inputs, size):
            inp = p_inputs._obj
            flags_sent.append(inp.u.mi.dwFlags)
            return 1

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(cu_engine.user32, "SetCursorPos", return_value=1),
            patch.object(cu_engine.user32, "SendInput", side_effect=fake_send_input),
            patch.object(self.engine, "_check_kill_switch", return_value=False),
            patch.object(self.engine, "glide_mouse"),
            patch("time.sleep"),
        ):
            res = self.engine.drag(100, 100, 350, 250, duration=0.05)

        self.assertTrue(res)
        self.assertIn(cu_engine.MOUSEEVENTF_LEFTDOWN, flags_sent)
        self.assertIn(cu_engine.MOUSEEVENTF_LEFTUP, flags_sent)

    def test_engine_hover_moves_without_clicking(self):
        self.assertTrue(hasattr(self.engine, "hover"), "SolComputerUse precisa implementar hover()")
        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(self.engine, "glide_mouse") as mock_glide,
            patch.object(cu_engine.user32, "SendInput") as mock_send,
        ):
            self.engine.hover(420, 180)
        mock_glide.assert_called_once()
        mock_send.assert_not_called()

    def test_press_key_supports_extended_keys(self):
        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(cu_engine.user32, "GetForegroundWindow", return_value=0),
            patch.object(cu_engine.user32, "SendInput", return_value=1),
            patch("time.sleep"),
        ):
            for key_combo in ("f1", "f12", "home", "end", "pageup", "pagedown", "insert", "printscreen", "ctrl+shift+t"):
                self.assertTrue(self.engine.press_key(key_combo), f"Falhou para tecla {key_combo}")

    def test_type_text_converts_newline_to_vk_return_and_tab_to_vk_tab(self):
        sent_events = []

        def fake_send_input(count, p_inputs, size):
            ki = p_inputs._obj.u.ki
            sent_events.append((ki.wVk, ki.wScan, ki.dwFlags))
            return 1

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(cu_engine.user32, "SendInput", side_effect=fake_send_input),
            patch("time.sleep"),
        ):
            self.engine.type_text("A\nB\tC", delay=0)

        vks = [vk for vk, scan, flags in sent_events if vk != 0]
        self.assertIn(0x0D, vks, "\\n deve enviar VK_RETURN (0x0D)")
        self.assertIn(0x09, vks, "\\t deve enviar VK_TAB (0x09)")

    def test_computer_drag_hover_batch_registered_in_elo_tools(self):
        all_names = {fn.__name__ for fn in elo_tools.get_all_tools()}
        for expected in ("computer_drag", "computer_hover", "computer_batch"):
            self.assertIn(expected, elo_tools.TOOL_REGISTRY)
            self.assertIn(expected, all_names)

    def test_batch_aborts_immediately_on_kill_switch_escape(self):
        with (
            patch.object(self.engine, "find_window", return_value={"hwnd": 0x777, "title": "Bloco de Notas"}),
            patch.object(self.engine, "focus_window", return_value=True),
            patch.object(self.engine, "is_foreground_window", return_value=True),
            patch.object(self.engine, "_check_kill_switch", side_effect=[False, True]),
            patch.object(self.engine, "type_text") as mock_type,
        ):
            res = self.engine.execute_batch("Bloco de Notas", [
                {"type": "passo1"},
                {"type": "passo2"},
                {"type": "passo3"},
            ])
        self.assertTrue(res.get("aborted"))
        mock_type.assert_called_once_with("passo1", delay=0.005, target_hwnd=0x777)

    # ── Fase 4: Permissões e authorize_path ────────────────────────────────

    def test_window_control_tools_respect_computer_permission_disabled(self):
        with tempfile.TemporaryDirectory(prefix="elo-policy-") as td:
            data = Path(td)
            old_cfg = elo_config.CONFIG_PATH
            elo_config.CONFIG_PATH = data / "config.json"
            try:
                elo_config.save_config({"permissions": {"computer": False}})
                for tool_name in (
                    "close_application",
                    "minimize_application",
                    "maximize_application",
                    "restore_application",
                    "computer_minimize_window",
                    "computer_maximize_window",
                    "computer_restore_window",
                    "computer_drag",
                    "computer_hover",
                    "computer_batch",
                    "computer_inspect_window",
                    "computer_click_ui",
                ):
                    err = tool_policy.check_tool(tool_name)
                    self.assertIsNotNone(err, f"{tool_name} deveria ser bloqueada quando permissions.computer=False")
                    self.assertIn("computer", err.lower())
            finally:
                elo_config.CONFIG_PATH = old_cfg

    def test_computer_screenshot_validates_custom_output_path(self):
        with tempfile.TemporaryDirectory(prefix="elo-shot-auth-") as td:
            allowed_dir = Path(td) / "allowed"
            forbidden_dir = Path(td) / "forbidden"
            allowed_dir.mkdir()
            forbidden_dir.mkdir()
            old_cfg = elo_config.CONFIG_PATH
            elo_config.CONFIG_PATH = Path(td) / "config.json"
            try:
                elo_config.save_config({
                    "permissions": {"files": True, "computer": True},
                    "allowed_paths": [str(allowed_dir)],
                })
                mock_eng = MagicMock()
                mock_eng.find_window.return_value = {"hwnd": 0x111, "title": "Teste"}
                with patch.object(elo_tools, "_get_computer_engine", return_value=mock_eng):
                    res = elo_tools.computer_screenshot(
                        window="Teste",
                        output_path=str(forbidden_dir / "escape.jpg"),
                    )
                self.assertIn("erro", res.lower())
                mock_eng.capture_window.assert_not_called()
            finally:
                elo_config.CONFIG_PATH = old_cfg


if __name__ == "__main__":
    unittest.main()
