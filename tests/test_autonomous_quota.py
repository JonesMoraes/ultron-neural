import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from elo_quota_sentinel import AutonomousQuotaSentinel, ModelSpec, build_adaptive_models


class AutonomousQuotaTests(unittest.TestCase):
    def test_cloud_usage_persists_and_local_usage_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota.sqlite3"
            sentinel = AutonomousQuotaSentinel(path, daily_autonomous_token_cap=100)
            cloud = ModelSpec("gemini", "gemini-3.8-flash", "triage")
            local = ModelSpec("ollama", "qwen:small", "triage", is_local=True)
            sentinel.record_usage(cloud, 30, 20)
            sentinel.record_usage(local, 500, 500)

            restarted = AutonomousQuotaSentinel(path, daily_autonomous_token_cap=100)
            self.assertEqual(restarted.get_today_cloud_tokens(), 50)
            self.assertEqual(restarted.daily_summary()["remaining_pct"], 50.0)

    def test_daily_cap_removes_cloud_models_but_keeps_local_triage(self):
        with tempfile.TemporaryDirectory() as directory:
            models = [
                ModelSpec("ollama", "qwen:small", "triage", is_local=True),
                ModelSpec("gemini", "gemini-3.8-flash", "triage"),
            ]
            sentinel = AutonomousQuotaSentinel(Path(directory) / "quota.sqlite3", 1, models)
            sentinel.record_usage(models[1], 2, 0)

            self.assertEqual(sentinel.get_candidates("triage"), [models[0]])
            self.assertFalse(sentinel.can_spend("execution"))

    def test_fallback_marks_failed_model_and_tries_next(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                models = [
                    ModelSpec("gemini", "gemini-3.8-flash", "execution"),
                    ModelSpec("gemini", "gemini-3.6-flash", "execution"),
                ]
                sentinel = AutonomousQuotaSentinel(Path(directory) / "quota.sqlite3", 100000, models)
                calls = []

                async def invoke(spec):
                    calls.append(spec.model_name)
                    if len(calls) == 1:
                        raise RuntimeError("rate limit")
                    return "ok", 4, 2

                self.assertEqual(await sentinel.execute_with_fallback("execution", invoke, estimated_tokens=10), "ok")
                self.assertEqual(calls, ["gemini-3.8-flash", "gemini-3.6-flash"])

        asyncio.run(run())

    def test_model_discovery_uses_allowed_cloud_ids_when_ollama_missing(self):
        with patch("elo_quota_sentinel._detect_ollama_models", return_value=[]):
            models = build_adaptive_models()

        self.assertFalse(any(model.provider == "ollama" for model in models))
        self.assertEqual(models[0].model_name, "gemini-3.8-flash")
        self.assertTrue(all(model.model_name.startswith("gemini-3.") for model in models))

    def test_budget_reservation_blocks_call_that_would_exceed_daily_cap(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                model = ModelSpec("gemini", "gemini-3.8-flash", "execution")
                sentinel = AutonomousQuotaSentinel(Path(directory) / "quota.sqlite3", 100, [model])
                reservation = sentinel._reserve_budget(80)
                calls = []

                async def invoke(_spec):
                    calls.append(True)
                    return "unexpected", 1, 1

                with self.assertRaises(Exception):
                    await sentinel.execute_with_fallback("execution", invoke, estimated_tokens=30)
                sentinel._release_reservation(reservation)
                self.assertEqual(calls, [])

        asyncio.run(run())

    def test_ollama_discovery_selects_smallest_eligible_model_for_triage(self):
        discovered = [
            {"name": "big:latest", "size": 8 * 1024 ** 3},
            {"name": "small:latest", "size": 2 * 1024 ** 3},
        ]
        with patch("elo_quota_sentinel._detect_ollama_models", return_value=discovered):
            models = build_adaptive_models()
        self.assertEqual(models[0], ModelSpec("ollama", "small:latest", "triage", is_local=True))
        self.assertEqual(
            [item for item in models if item.provider == "ollama" and item.tier == "execution"],
            [ModelSpec("ollama", "big:latest", "execution", is_local=True)],
        )

    def test_cloud_execution_fallback_can_be_overridden_only_with_supported_id(self):
        with patch("elo_quota_sentinel._detect_ollama_models", return_value=[]), \
             patch.dict("os.environ", {"ELO_CLOUD_EXEC_MODEL": "gemini-3.8-flash",
                                       "ELO_CLOUD_EXEC_FALLBACK": "gemini-3.6-flash"}, clear=False):
            models = build_adaptive_models()
        execution = [item.model_name for item in models if item.tier == "execution"]
        self.assertEqual(execution, ["gemini-3.8-flash", "gemini-3.6-flash"])


if __name__ == "__main__":
    unittest.main()
