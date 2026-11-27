import unittest
from unittest import mock

import elo_config
import elo_tools


class TestHardwareTelemetryHud(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_cb = elo_tools._on_server_telemetry_hud
        elo_config.save_config({"permissions": {"computer": True}})

    def tearDown(self) -> None:
        elo_tools.set_server_telemetry_hud_callback(self._orig_cb)

    def test_detect_os_info_normalizes_windows_11_build(self):
        info = elo_tools._detect_os_info(
            product_name="Windows 10 Pro",
            display_version="24H2",
            build_number="26100",
            architecture="AMD64",
        )
        self.assertEqual(info["os_name"], "Windows 11 Pro")
        self.assertIn("24H2", info["os_version"])
        self.assertIn("26100", info["os_version"])
        self.assertIn("64-bit", info["os_version"])

    def test_get_pc_hardware_telemetry_includes_os_and_rich_hardware_fields(self):
        fake_pc = {
            "cpu_name": "Intel(R) Core(TM) i7-9700 CPU @ 3.00GHz",
            "cores_physical": 8,
            "cores_logical": 8,
            "cpu_percent": 23.8,
            "cpu_temp_c": 46.5,
            "ram_total_gb": 31.9,
            "ram_used_gb": 10.4,
            "ram_free_gb": 21.5,
            "ram_percent": 32.6,
            "ram_total_mb": 32665,
            "ram_used_mb": 10650,
            "ram_free_mb": 22015,
            "gpu": {
                "name": "NVIDIA GeForce RTX 3060",
                "temp_c": 50.0,
                "utilization_pct": 42.0,
                "vram_used_mb": 2867.2,
                "vram_total_mb": 12288.0,
                "vram_used_gb": 2.8,
                "vram_total_gb": 12.0,
            },
            "disks": [
                {"drive": "C:\\", "mount": "C:\\", "total_gb": 930.0, "used_gb": 512.0, "free_gb": 418.0, "percent": 55.1}
            ],
            "uptime_formatted": "22h 1min",
            "uptime_seconds": 79260,
            "os_name": "Windows 11 Pro",
            "os_version": "24H2 • Build 26100 • 64-bit",
            "hostname": "MOREIRA-PC",
        }
        events = []
        elo_tools.set_server_telemetry_hud_callback(events.append)

        with mock.patch.object(elo_tools, "_collect_pc_hardware_data", return_value=fake_pc):
            report = elo_tools.get_pc_hardware_telemetry()

        self.assertIn("Sistema Operacional: Windows 11 Pro", report)
        self.assertIn("24H2", report)
        self.assertEqual(len(events), 1)
        payload = events[0]
        self.assertEqual(payload["type"], "server_telemetry_hud")
        self.assertEqual(len(payload["servers"]), 1)
        srv = payload["servers"][0]
        self.assertEqual(srv["os_name"], "Windows 11 Pro")
        self.assertEqual(srv["os_version"], "24H2 • Build 26100 • 64-bit")
        self.assertEqual(srv["cpu_model"], "Intel(R) Core(TM) i7-9700 CPU @ 3.00GHz")
        self.assertEqual(srv["cpu_cores"], "8 núcleos / 8 threads")
        self.assertEqual(srv["gpu_name"], "NVIDIA GeForce RTX 3060")
        self.assertEqual(srv["gpu_vram_total_gb"], 12.0)
        self.assertEqual(srv["disk_primary"]["drive"], "C:\\")

    def test_run_elo_doctor_redirects_to_hardware_telemetry_when_context_mentions_pc(self):
        fake_pc = {
            "cpu_name": "Intel(R) Core(TM) i7-9700 CPU @ 3.00GHz",
            "cores_physical": 8,
            "cores_logical": 8,
            "cpu_percent": 15.0,
            "ram_total_gb": 32.0,
            "ram_used_gb": 8.0,
            "ram_free_gb": 24.0,
            "ram_percent": 25.0,
            "disks": [{"drive": "C:\\", "mount": "C:\\", "total_gb": 500.0, "used_gb": 200.0, "free_gb": 300.0, "percent": 40.0}],
            "uptime_formatted": "10h",
            "uptime_seconds": 36000,
            "os_name": "Windows 11 Pro",
            "os_version": "24H2",
            "hostname": "TEST-PC",
        }
        with mock.patch.object(elo_tools, "_collect_pc_hardware_data", return_value=fake_pc):
            # Test direct redirection via error_context
            report = elo_tools.run_elo_doctor(error_context="diagnosticar esse pc")
            self.assertIn("TELEMETRIA DE HARDWARE", report)
            self.assertIn("Processador", report)

            # Test direct redirection via error_context with "diagnostico do pc"
            report2 = elo_tools.run_elo_doctor(error_context="fazer diagnóstico do computador")
            self.assertIn("TELEMETRIA DE HARDWARE", report2)


if __name__ == "__main__":
    unittest.main()
