import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock


class _FakeCodexRuntime:
    """Runtime MCP falso que simula a ponte Codex concluindo a tarefa."""

    def __init__(self, *args, **kwargs):
        self.closed = False

    def list_tools(self):
        return [
            {"name": "codex::codex_run_task"},
            {"name": "codex::codex_check_task"},
        ]

    def call_tool(self, name, arguments):
        if name.endswith("::codex_run_task"):
            return {"ok": True, "status": "completed", "task_id": "abc123", "output": "Tarefa concluída pelo Codex."}
        return {"ok": True, "status": "completed", "output": "Tarefa concluída pelo Codex."}

    def close(self):
        self.closed = True


class SubagentEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-subagent-test-")
        self.env_patch = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.env_patch.start()
        import elo_subagent_engine
        self.engine = elo_subagent_engine
        self.engine.reset_for_testing()

    def tearDown(self):
        self.env_patch.stop()
        self.temp_dir.cleanup()

    def test_prepare_structured_plan(self):
        """Verifica se o motor de subagentes gera um plano estruturado com checkboxes."""
        plan = self.engine.prepare_task_plan(
            goal="Criar landing page de vendas com Vite",
            project_dir=self.temp_dir.name,
        )
        self.assertIn("plan_id", plan)
        self.assertTrue(Path(plan["plan_path"]).exists())
        self.assertTrue(len(plan["tasks"]) >= 3)
        self.assertTrue(all(not t["completed"] for t in plan["tasks"]))

        # Verifica se o arquivo tem checkboxes Markdown
        content = Path(plan["plan_path"]).read_text(encoding="utf-8")
        self.assertIn("- [ ]", content)
        self.assertIn("Criar landing page de vendas", content)

    def test_dispatch_and_track_subagent_task(self):
        """Verifica o despacho em background e atualização de progresso do subagente."""
        # Mock do executor do codex para simular avanço rápido
        mock_worker = MagicMock()

        task = self.engine.dispatch_subagent_task(
            prompt="Construir formulário de contato",
            project_dir=self.temp_dir.name,
            agent_type="codex",
            _worker_fn=lambda t_id, plan: self.engine.advance_task_progress(t_id, step_index=0),
        )
        task_id = task["task_id"]
        status = self.engine.get_subagent_task_status(task_id)

        self.assertEqual(status["task_id"], task_id)
        self.assertEqual(status["agent_type"], "codex")
        self.assertTrue(status["total_tasks"] > 0)
        self.assertEqual(status["completed_tasks"], 1)

    def test_format_subagent_status_report(self):
        """Verifica relatório textual formatado para fala e chat do Elo."""
        task = self.engine.dispatch_subagent_task(
            prompt="Adicionar botão de pagamento",
            project_dir=self.temp_dir.name,
        )
        report = self.engine.format_subagent_report(task["task_id"])
        self.assertIn("Orquestrador de Subagentes", report)
        self.assertIn("Codex", report)
        self.assertIn("Progresso:", report)

    def test_subagent_hud_callback(self):
        """Verifica se o callback HUD recebe as atualizações em tempo real."""
        import time
        events = []
        self.engine.set_subagent_hud_callback(lambda payload: events.append(payload))

        task = self.engine.dispatch_subagent_task(
            prompt="Criar componente de telemetria",
            project_dir=self.temp_dir.name,
            _worker_fn=lambda t_id, plan: self.engine.advance_task_progress(t_id, step_index=0),
        )
        t_id = task["task_id"]
        for _ in range(20):
            if len(events) >= 2:
                break
            time.sleep(0.05)

        self.assertTrue(len(events) >= 2)
        self.assertEqual(events[0]["type"], "subagent_hud")
        self.assertEqual(events[0]["task_id"], t_id)
        self.assertEqual(events[-1]["completed_tasks"], 1)

        active = self.engine.get_active_subagent_task()
        self.assertIsNotNone(active)
        self.assertEqual(active["task_id"], t_id)

    def _wait_for_status(self, task_id, terminal=("completed", "failed"), tries=60):
        import time
        status = {}
        for _ in range(tries):
            status = self.engine.get_subagent_task_status(task_id)
            if status.get("status") in terminal:
                break
            time.sleep(0.05)
        return status

    def test_default_worker_fails_honestly_without_codex(self):
        """Sem ponte Codex MCP ativa, o worker marca failed (nunca simula sucesso)."""
        task = self.engine.dispatch_subagent_task(
            prompt="Delegar sem Codex configurado",
            project_dir=self.temp_dir.name,
        )
        status = self._wait_for_status(task["task_id"])
        self.assertEqual(status["status"], "failed")
        self.assertEqual(status["completed_tasks"], 0)
        self.assertIn("ponte codex", status["output_tail"].lower())

    def test_default_worker_completes_with_real_codex(self):
        """Com a ponte Codex MCP disponível, o worker conclui e marca todas as fases."""
        with patch("mcp_runtime.MCPRuntime", _FakeCodexRuntime):
            task = self.engine.dispatch_subagent_task(
                prompt="Delegar tarefa real ao Codex",
                project_dir=self.temp_dir.name,
            )
            status = self._wait_for_status(task["task_id"])
        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["completed_tasks"], status["total_tasks"])
        self.assertIn("codex", status["output_tail"].lower())
        content = Path(status["plan_path"]).read_text(encoding="utf-8")
        self.assertIn("[x]", content)
        self.assertNotIn("[ ]", content)


if __name__ == "__main__":
    unittest.main()
