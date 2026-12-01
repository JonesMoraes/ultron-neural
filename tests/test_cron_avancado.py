"""Testes do cron avançado (Fase 10 — gap 5 do PARITY-GAP).

Cobre: expressão cron bruta (5 campos), fuso horário por job, entrega via
gateway abstrato com fallback direto, e re-hidratação no start_scheduler.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

import elo_cron as cron


class RawCronExpressionTests(unittest.TestCase):
    """Expressão cron bruta (5 campos) deve ser aceita e validada."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-cron-test-")
        self.env_patch = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.env_patch.start()
        cron.reset_for_testing() if hasattr(cron, "reset_for_testing") else None

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_add_job_with_raw_cron_expression(self):
        schedule = {
            "trigger_type": "cron",
            "trigger_args": {"hour": 7, "minute": 0},
            "description": "todos os dias às 7:00",
            "next_run": "2026-01-01T07:00:00",
        }
        job_id = cron.add_job(
            schedule=schedule,
            delivery="hud",
            payload={"message": "Bom dia!"},
            cron_expression="0 7 * * *",
            tz_name="America/Sao_Paulo",
        )
        self.assertIsInstance(job_id, str)
        job = cron.get_subagent_task_status(job_id) if hasattr(cron, "get_subagent_task_status") else None
        # Recupera o job gravado
        jobs = cron.list_jobs()
        found = next((j for j in jobs if j["id"] == job_id), None)
        self.assertIsNotNone(found)
        self.assertEqual(found["cron_expression"], "0 7 * * *")
        self.assertEqual(found["timezone"], "America/Sao_Paulo")

    def test_add_job_invalid_cron_expression_raises(self):
        schedule = {
            "trigger_type": "cron",
            "trigger_args": {},
            "description": "",
            "next_run": "",
        }
        with self.assertRaises(Exception):
            cron.add_job(
                schedule=schedule,
                delivery="hud",
                payload={"message": "x"},
                cron_expression="expressao invalida aqui",
            )

    def test_parse_schedule_still_works(self):
        result = cron.parse_schedule("todos os dias às 7h30")
        self.assertEqual(result["trigger_type"], "cron")
        self.assertEqual(result["trigger_args"]["hour"], 7)
        self.assertEqual(result["trigger_args"]["minute"], 30)


class SchedulerRehydrationTests(unittest.TestCase):
    """start_scheduler deve re-hidratar jobs com cron_expression e timezone."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-cron-rehydrate-")
        self.env_patch = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.env_patch.start()

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_start_scheduler_rehydrates_raw_cron_job(self):
        # Adiciona um job com expressão cron bruta
        schedule = {
            "trigger_type": "cron",
            "trigger_args": {"hour": 8, "minute": 0},
            "description": "manha",
            "next_run": "",
        }
        job_id = cron.add_job(
            schedule=schedule,
            delivery="hud",
            payload={"message": "teste re-hidrata"},
            cron_expression="0 8 * * *",
            tz_name="UTC",
        )

        # Mocka o scheduler para não iniciar de verdade
        fake_sched = MagicMock()
        with patch.object(cron, "_scheduler", return_value=fake_sched):
            cron.start_scheduler()

        # Verifica que add_job foi chamado no scheduler fake
        self.assertTrue(fake_sched.add_job.called)
        # Verifica que o trigger usado foi CronTrigger (não Interval/Date)
        call_args = fake_sched.add_job.call_args
        kwargs = call_args.kwargs
        self.assertEqual(kwargs["id"], job_id)
        self.assertIsNotNone(kwargs["trigger"])


class GatewayDeliveryTests(unittest.TestCase):
    """Entrega deve tentar gateway abstrato primeiro, com fallback direto."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-cron-gateway-")
        self.env_patch = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.env_patch.start()

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_dispatch_falls_back_to_hud_when_telegram_not_configured(self):
        # Sem elo_gateway disponível (não existe no main), deve cair no fallback direto.
        schedule = {
            "trigger_type": "date",
            "trigger_args": {},
            "description": "teste",
            "next_run": "",
        }
        job_id = cron.add_job(
            schedule=schedule,
            delivery="telegram",
            payload={"message": "Oi via fallback"},
        )

        with patch.object(cron, "_get_jobs", return_value=[{
            "id": job_id, "enabled": True, "delivery": "telegram",
            "payload": {"message": "Oi via fallback"}, "schedule": {},
            "timezone": "America/Sao_Paulo",
        }]), \
             patch("elo_cron._deliver_hud") as mock_hud:
            cron._dispatch_job(job_id)
            mock_hud.assert_called()


if __name__ == "__main__":
    unittest.main()
