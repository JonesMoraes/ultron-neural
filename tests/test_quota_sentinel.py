import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


class QuotaSentinelTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-quota-test-")
        self.env_patch = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.env_patch.start()
        import elo_quota_sentinel
        self.sentinel = elo_quota_sentinel
        self.sentinel.reset_for_testing()

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_record_and_get_rpm_tpm(self):
        """Verifica se o sentinela registra requisições e calcula RPM e TPM na janela rolante."""
        self.sentinel.record_request("gemini-3.8-flash", input_tokens=100, output_tokens=50, latency_ms=250.0)
        self.sentinel.record_request("gemini-3.8-flash", input_tokens=200, output_tokens=100, latency_ms=300.0)

        metrics = self.sentinel.get_rolling_metrics(window_seconds=60)
        self.assertEqual(metrics["rpm"], 2)
        self.assertEqual(metrics["tpm"], 450)
        self.assertEqual(metrics["total_input_tokens"], 300)
        self.assertEqual(metrics["total_output_tokens"], 150)

    def test_daily_usage_accumulation_and_persistence(self):
        """Verifica se o sentinela acumula métricas diárias e persiste em disco."""
        self.sentinel.record_request("gemini-3.8-flash", input_tokens=500, output_tokens=200)
        self.sentinel.record_request("gemini-3.7-flash", input_tokens=300, output_tokens=100)

        daily = self.sentinel.get_daily_usage()
        self.assertEqual(daily["total_requests"], 2)
        self.assertEqual(daily["total_tokens"], 1100)
        self.assertIn("gemini-3.8-flash", daily["by_model"])
        self.assertIn("gemini-3.7-flash", daily["by_model"])

        # Testa recarga do disco
        self.sentinel.reset_for_testing(clear_disk=False)
        reloaded = self.sentinel.get_daily_usage()
        self.assertEqual(reloaded["total_requests"], 2)
        self.assertEqual(reloaded["total_tokens"], 1100)

    def test_quota_health_status(self):
        """Testa o status de saúde de cota (healthy, warning, critical)."""
        # Limite padrão simulado: 15 RPM
        health = self.sentinel.get_quota_health(simulated_rpm_limit=15)
        self.assertEqual(health["status"], "healthy")

        # Injeta 13 requisições para chegar a >80% do limite
        for _ in range(13):
            self.sentinel.record_request("gemini-3.8-flash", input_tokens=10, output_tokens=10)

        health_warn = self.sentinel.get_quota_health(simulated_rpm_limit=15)
        self.assertIn(health_warn["status"], ("warning", "critical"))
        self.assertTrue(health_warn["rpm_percent"] >= 80.0)

    def test_human_formatted_report_ptbr(self):
        """Verifica o relatório em português brasileiro para resposta vocal do Elo."""
        self.sentinel.record_request("gemini-3.8-flash", input_tokens=150, output_tokens=50)
        report = self.sentinel.format_quota_report()
        self.assertIn("Telemetria de Consumo de IA", report)
        self.assertIn("gemini-3.8-flash", report)
        self.assertIn("Total hoje:", report)

    def test_get_telemetry_summary_with_cost_and_rates(self):
        """Verifica o resumo de telemetria completo com cálculo de custos estimados."""
        self.sentinel.record_request("gemini-3.8-flash", input_tokens=10000, output_tokens=2000, latency_ms=450.0)
        summary = self.sentinel.get_telemetry_summary()
        self.assertIn("health", summary)
        self.assertIn("rolling", summary)
        self.assertIn("daily", summary)
        self.assertIn("cost_usd", summary)
        self.assertIn("cost_brl", summary)
        self.assertGreater(summary["cost_usd"], 0)
        self.assertGreater(summary["cost_brl"], 0)
        self.assertEqual(summary["avg_latency_ms"], 450.0)
        self.assertEqual(summary["daily"]["total_tokens"], 12000)

    def test_recent_latency_separates_routes_and_excludes_missing_failed_and_stale(self):
        with patch.object(self.sentinel.time, 'time', return_value=time.time() - 301):
            self.sentinel.record_request("gemini-3.8-flash", latency_ms=8000)
        for source, ms in [('text', 300), ('text', 500), ('voice', 0),
                           ('voice', 250), ('live_text', 100)]:
            self.sentinel.record_request("test", latency_source=source, latency_ms=ms)
        self.sentinel.record_request("test", latency_ms=9500, success=False)
        summary = self.sentinel.get_telemetry_summary()
        self.assertEqual(summary['latency_by_source_ms'], {'text': 400, 'voice': 250, 'live_text': 100})
        self.assertEqual(summary['avg_latency_ms'], 287.5)

    def test_tool_registration_and_aliases(self):
        """Verifica se as ferramentas de telemetria e projeção estão no registro oficial do Elo."""
        import elo_tools
        tool_names = [fn.__name__ for fn in elo_tools.get_all_tools()]
        self.assertIn("get_api_quota_telemetry", tool_names)
        self.assertIn("project_quota_telemetry", tool_names)
        self.assertIn("show_quota_telemetry_hud", tool_names)

        events = []
        elo_tools.set_quota_telemetry_hud_callback(lambda d: events.append(d))
        res = elo_tools.project_quota_telemetry()
        self.assertTrue(len(events) >= 1)
        self.assertIn("Telemetria de Consumo de IA", res)


if __name__ == "__main__":
    unittest.main()
