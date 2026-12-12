"""Regressões das correções da auditoria (R3-01, R3-08, T3-40)."""
import inspect
import json
import unittest

import elo_subagent_engine
import elo_tools
import ws_server


def _envelope(data):
    return {"ok": True, "content": [{"type": "text", "text": json.dumps(data)}]}


class CorrecoesAuditoriaTests(unittest.TestCase):
    def test_envelope_mcp_preserva_status_interno(self):
        result = elo_subagent_engine._decode_codex_result(
            _envelope({"ok": True, "status": "in_progress", "task_id": "abc"}))
        self.assertEqual(result["status"], "in_progress")
        self.assertEqual(result["task_id"], "abc")

    def test_envelope_sem_status_nao_vira_conclusao(self):
        result = elo_subagent_engine._decode_codex_result(
            {"ok": True, "content": [{"type": "text", "text": "texto solto"}]})
        self.assertFalse(result["ok"])

    def test_timeout_interrompe_script_python_interno(self):
        output = elo_tools._run_python_inprocess("while True:\n    pass", 1)
        self.assertIn("foi interrompido", output)
        self.assertTrue(elo_tools._INPROCESS_PYTHON_LOCK.acquire(timeout=1))
        elo_tools._INPROCESS_PYTHON_LOCK.release()

    def test_rotas_notion_importam_elo_config(self):
        for name in ("connect", "pull", "sync"):
            source = inspect.getsource(getattr(ws_server, f"_handle_api_second_brain_{name}"))
            self.assertIn("import elo_config", source)


if __name__ == "__main__":
    unittest.main()
