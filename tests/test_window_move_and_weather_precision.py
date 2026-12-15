import os
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CU_DIR = ROOT / "tools" / "computer-use"
if str(CU_DIR) not in sys.path:
    sys.path.insert(0, str(CU_DIR))

os.environ["ELO_TEST_MODE"] = "1"

import chatbot_gemini_text
import elo_tools
if sys.platform == "win32":
    import engine as cu_engine
import weather_agent


@unittest.skipUnless(sys.platform == "win32", "Win32 window placement")
class TestWindowMoveAndDragPrecision(unittest.TestCase):
    def test_engine_move_window_centers_mathematically_in_monitor_work_area(self):
        eng = cu_engine.SolComputerUse()
        self.assertTrue(hasattr(eng, "move_window"), "SolComputerUse deve expor move_window()")

        fake_rect = cu_engine.RECT(10, 20, 810, 620)  # 800x600
        set_pos_calls = []

        def fake_get_rect(hwnd, rect_ptr):
            r = rect_ptr._obj
            r.left, r.top, r.right, r.bottom = fake_rect.left, fake_rect.top, fake_rect.right, fake_rect.bottom
            return 1

        def fake_set_pos(hwnd, insert_after, x, y, cx, cy, flags):
            set_pos_calls.append((hwnd, x, y, cx, cy, flags))
            return 1

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(eng, "get_monitor_work_area", return_value={"left": 0, "top": 0, "right": 1920, "bottom": 1040, "width": 1920, "height": 1040}),
            patch.object(cu_engine.user32, "IsZoomed", return_value=0),
            patch.object(cu_engine.user32, "IsIconic", return_value=0),
            patch.object(cu_engine.user32, "GetWindowRect", side_effect=fake_get_rect),
            patch.object(cu_engine.user32, "SetWindowPos", side_effect=fake_set_pos),
            patch.object(eng, "_get_window_title", return_value="VLC media player"),
        ):
            res = eng.move_window(12345, position="center", smooth=False)

        # (1920 - 800) // 2 = 560 ; (1040 - 600) // 2 = 220
        self.assertEqual(res["x"], 560)
        self.assertEqual(res["y"], 220)
        self.assertEqual(res["width"], 800)
        self.assertEqual(res["height"], 600)
        self.assertEqual(set_pos_calls[-1][1:5], (560, 220, 800, 600))

    def test_engine_move_window_restores_maximized_window_before_moving(self):
        eng = cu_engine.SolComputerUse()
        show_calls = []

        def fake_get_rect(hwnd, rect_ptr):
            r = rect_ptr._obj
            r.left, r.top, r.right, r.bottom = 0, 0, 1000, 700
            return 1

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(eng, "get_monitor_work_area", return_value={"left": 0, "top": 0, "right": 1920, "bottom": 1040, "width": 1920, "height": 1040}),
            patch.object(cu_engine.user32, "IsZoomed", return_value=1),
            patch.object(cu_engine.user32, "IsIconic", return_value=0),
            patch.object(cu_engine.user32, "ShowWindow", side_effect=lambda h, cmd: show_calls.append((h, cmd)) or 1),
            patch.object(cu_engine.user32, "GetWindowRect", side_effect=fake_get_rect),
            patch.object(cu_engine.user32, "SetWindowPos", return_value=1),
            patch.object(eng, "_get_window_title", return_value="Bloco de Notas"),
            patch("time.sleep"),
        ):
            res = eng.move_window(555, position="center", smooth=False)

        self.assertTrue(any(cmd == cu_engine.SW_RESTORE for _, cmd in show_calls))
        self.assertEqual(res["x"], 460)
        self.assertEqual(res["y"], 170)

    def test_engine_move_window_supports_halves_corners_and_clamping(self):
        eng = cu_engine.SolComputerUse()

        def fake_get_rect(hwnd, rect_ptr):
            r = rect_ptr._obj
            r.left, r.top, r.right, r.bottom = 100, 100, 900, 700  # 800x600
            return 1

        work = {"left": 0, "top": 0, "right": 1920, "bottom": 1040, "width": 1920, "height": 1040}
        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(eng, "get_monitor_work_area", return_value=work),
            patch.object(cu_engine.user32, "IsZoomed", return_value=0),
            patch.object(cu_engine.user32, "IsIconic", return_value=0),
            patch.object(cu_engine.user32, "GetWindowRect", side_effect=fake_get_rect),
            patch.object(cu_engine.user32, "SetWindowPos", return_value=1),
            patch.object(eng, "_get_window_title", return_value="Chrome"),
        ):
            r_left = eng.move_window(10, position="left_half", smooth=False)
            r_right = eng.move_window(10, position="right_half", smooth=False)
            r_corner = eng.move_window(10, position="top_right", smooth=False)

        self.assertEqual((r_left["x"], r_left["y"], r_left["width"], r_left["height"]), (0, 0, 960, 1040))
        self.assertEqual((r_right["x"], r_right["y"], r_right["width"], r_right["height"]), (960, 0, 960, 1040))
        self.assertEqual((r_corner["x"], r_corner["y"], r_corner["width"], r_corner["height"]), (1120, 0, 800, 600))

    def test_engine_drag_uses_sendinput_absolute_virtualdesk(self):
        eng = cu_engine.SolComputerUse()
        sent_flags = []

        def fake_send_checked(inp, label):
            sent_flags.append((label, inp.u.mi.dwFlags))
            return 1

        with (
            patch.object(cu_engine, "ensure_default_desktop"),
            patch.object(eng, "glide_mouse"),
            patch.object(eng, "_check_kill_switch", return_value=False),
            patch.object(eng, "_send_input_checked", side_effect=fake_send_checked),
            patch.object(cu_engine.user32, "SendInput", return_value=1),
            patch("time.sleep"),
        ):
            ok = eng.drag(100, 100, 400, 300, duration=0.05, _already_scaled=True)

        self.assertTrue(ok)
        move_flags = [f for lbl, f in sent_flags if lbl == "drag_move"]
        self.assertTrue(move_flags, "drag() deve emitir eventos SendInput absolutos de movimento")
        expected_bits = cu_engine.MOUSEEVENTF_MOVE | cu_engine.MOUSEEVENTF_ABSOLUTE | cu_engine.MOUSEEVENTF_VIRTUALDESK
        self.assertTrue(all((f & expected_bits) == expected_bits for f in move_flags))

class TestWindowRouting(unittest.TestCase):
    def test_computer_move_window_tool_registered_and_prompt_routed(self):
        self.assertIn("computer_move_window", elo_tools.TOOL_REGISTRY)
        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("computer_move_window", prompt)


class TestWeatherPrecisionAndDualSource(unittest.TestCase):
    def test_resolve_target_days_handles_today_tomorrow_weekday_explicit_date_and_multi_day(self):
        tz_br = timezone(timedelta(hours=-3))
        # Sábado, 21/11/2026 19:45 BRT
        now_dt = datetime(2026, 11, 21, 19, 45, tzinfo=tz_br)

        r_today = weather_agent.resolve_target_days("hoje", now_dt)
        self.assertEqual(r_today["mode"], "today")
        self.assertEqual(r_today["dates"], ["2026-11-21"])

        r_tomorrow = weather_agent.resolve_target_days("amanhã", now_dt)
        self.assertEqual(r_tomorrow["mode"], "single_day")
        self.assertEqual(r_tomorrow["dates"], ["2026-11-22"])

        r_sunday = weather_agent.resolve_target_days("domingo", now_dt)
        self.assertEqual(r_sunday["mode"], "single_day")
        self.assertEqual(r_sunday["dates"], ["2026-11-22"])

        r_monday = weather_agent.resolve_target_days("segunda-feira", now_dt)
        self.assertEqual(r_monday["mode"], "single_day")
        self.assertEqual(r_monday["dates"], ["2026-11-23"])

        r_explicit = weather_agent.resolve_target_days("dia 25", now_dt)
        self.assertEqual(r_explicit["mode"], "single_day")
        self.assertEqual(r_explicit["dates"], ["2026-11-25"])

        r_multi = weather_agent.resolve_target_days("próximos 3 dias", now_dt)
        self.assertEqual(r_multi["mode"], "multi_day")
        self.assertEqual(r_multi["dates"], ["2026-11-21", "2026-11-22", "2026-11-23"])

    def test_weather_extracts_exact_rain_windows_and_sunday_forecast_with_dual_source(self):
        tz_br = timezone(timedelta(hours=-3))
        now_dt = datetime(2026, 11, 21, 19, 0, tzinfo=tz_br)

        # Synthetic MET Norway timeseries covering Saturday 21/11 and Sunday 22/11 (UTC = BRT + 3)
        met_timeseries = [
            {
                "time": "2026-11-21T22:00:00Z",  # 19:00 BRT Sábado
                "data": {
                    "instant": {"details": {"air_temperature": 24.0, "relative_humidity": 65, "wind_speed": 3.0}},
                    "next_1_hours": {"summary": {"symbol_code": "partlycloudy_night"}, "details": {"precipitation_amount": 0.0}},
                },
            },
            {
                "time": "2026-11-22T12:00:00Z",  # 09:00 BRT Domingo
                "data": {
                    "instant": {"details": {"air_temperature": 21.0, "relative_humidity": 70, "wind_speed": 2.5}},
                    "next_1_hours": {"summary": {"symbol_code": "fair_day"}, "details": {"precipitation_amount": 0.0}},
                },
            },
            {
                "time": "2026-11-22T18:00:00Z",  # 15:00 BRT Domingo (início da chuva)
                "data": {
                    "instant": {"details": {"air_temperature": 28.0, "relative_humidity": 78, "wind_speed": 4.0}},
                    "next_1_hours": {"summary": {"symbol_code": "rainshowers_day"}, "details": {"precipitation_amount": 1.8}},
                },
            },
            {
                "time": "2026-11-22T19:00:00Z",  # 16:00 BRT Domingo (pico da chuva)
                "data": {
                    "instant": {"details": {"air_temperature": 26.0, "relative_humidity": 85, "wind_speed": 5.0}},
                    "next_1_hours": {"summary": {"symbol_code": "heavyrain"}, "details": {"precipitation_amount": 4.5}},
                },
            },
            {
                "time": "2026-11-22T21:00:00Z",  # 18:00 BRT Domingo (parou de chover)
                "data": {
                    "instant": {"details": {"air_temperature": 22.0, "relative_humidity": 80, "wind_speed": 2.0}},
                    "next_1_hours": {"summary": {"symbol_code": "cloudy"}, "details": {"precipitation_amount": 0.0}},
                },
            },
        ]
        raw_met = {
            "properties": {
                "meta": {
                    "updated_at": "2026-11-21T21:00:00Z",
                    "units": {"air_temperature": "celsius", "wind_speed": "m/s", "relative_humidity": "%", "precipitation_amount": "mm"},
                },
                "timeseries": met_timeseries,
            }
        }
        open_meteo_data = {
            "hourly": {
                "time": [
                    "2026-11-22T09:00",
                    "2026-11-22T15:00",
                    "2026-11-22T16:00",
                    "2026-11-22T18:00",
                ],
                "temperature_2m": [21.0, 28.0, 26.0, 22.0],
                "precipitation_probability": [10, 65, 85, 20],
                "precipitation": [0.0, 1.8, 4.5, 0.0],
                "weather_code": [1, 80, 65, 3],
                "relative_humidity_2m": [70, 78, 85, 80],
                "wind_speed_10m": [9.0, 14.4, 18.0, 7.2],
            },
            "daily": {
                "time": ["2026-11-21", "2026-11-22"],
                "temperature_2m_min": [18.0, 19.5],
                "temperature_2m_max": [27.0, 29.0],
                "precipitation_sum": [0.0, 6.3],
                "precipitation_probability_max": [15, 85],
                "weather_code": [2, 65],
            },
        }

        fake_client = MagicMock()
        fake_client.get.return_value = {
            "temp_c": 24.0,
            "wind_kmh": 10.8,
            "humidity": 65,
            "rain_mm": 0.0,
            "symbol_code": "partlycloudy_night",
            "feels_like_c": None,
            "rain_prob": None,
            "temp_min": None,
            "temp_max": None,
            "source": "MET Norway",
            "source_url": "https://www.met.no/",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "data_kind": "forecast",
            "forecast_at": "2026-11-21T22:00:00Z",
            "updated_at": "2026-11-21T21:00:00Z",
        }
        import met_weather
        url = met_weather.forecast_url(-23.55, -46.63)
        fake_client._cache = {url: {"raw": raw_met}}

        hud_payloads = []
        fake_cfg = {
            "location": {"city": "São Paulo", "state": "SP", "country": "Brasil", "latitude": -23.55, "longitude": -46.63, "confirmed": True},
            "weather_user_agent": "EloTest/1 https://example.org",
        }

        with (
            patch("elo_config.get_config", return_value=fake_cfg),
            patch.object(weather_agent, "_client", fake_client),
            patch.object(weather_agent, "_identity", fake_cfg["weather_user_agent"]),
            patch.object(weather_agent, "_local_now", return_value=now_dt),
            patch.object(weather_agent, "_fetch_open_meteo_forecast", return_value=open_meteo_data),
            patch.object(weather_agent, "_fetch_google_weather_via_gemini", return_value="Google Weather: Domingo 22/11 em São Paulo com pancadas de chuva à tarde (15h–18h), mín 20°C / máx 29°C, 80% de chance de chuva."),
        ):
            report = weather_agent.forecast_for_config("aqui", "", hud_payloads.append, day="domingo")

        self.assertIn("22/11", report)
        self.assertIn("15:00", report)
        self.assertIn("85%", report)
        self.assertIn("MET Norway", report)
        self.assertIn("Google", report)
        self.assertEqual(len(hud_payloads), 1)
        self.assertEqual(hud_payloads[0]["rain_prob"], 85)
        self.assertGreaterEqual(hud_payloads[0]["rain_mm"], 6.0)

    def test_get_weather_and_project_accepts_day_parameter(self):
        import inspect
        sig = inspect.signature(elo_tools.get_weather_and_project)
        self.assertIn("day", sig.parameters)


if __name__ == "__main__":
    unittest.main()
