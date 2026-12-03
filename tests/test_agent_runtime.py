import os
import tempfile
import unittest
from unittest.mock import patch

import elo_agent_runtime
import elo_tools
import elo_telegram_bot
import tool_policy


class AgentRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-agent-runtime-")
        self.data_dir = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.data_dir.start()
        elo_agent_runtime.reset_for_testing()

    def tearDown(self):
        elo_agent_runtime.reset_for_testing()
        self.data_dir.stop()
        self.temp_dir.cleanup()

    def test_event_id_deduplicates_incoming_proposals(self):
        first = elo_agent_runtime.propose_reply("meta", "mid-1", "user-7", "Olá")
        duplicate = elo_agent_runtime.propose_reply("meta", "mid-1", "user-7", "Olá")
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(duplicate["status"], "pending")

    def test_approval_is_single_use_and_expiration_is_atomic(self):
        checkpoint = elo_agent_runtime.propose_reply("whatsapp", "evt-1", "5511999999999", "Oi", ttl_seconds=60)
        approved = elo_agent_runtime.approve_checkpoint(checkpoint["id"], "telegram:42")
        self.assertEqual(approved["status"], "approved")
        claimed = elo_agent_runtime.claim_approved(checkpoint["id"])
        self.assertEqual(claimed["status"], "executing")
        self.assertIsNone(elo_agent_runtime.claim_approved(checkpoint["id"]))
        self.assertTrue(elo_agent_runtime.finish_checkpoint(checkpoint["id"], True, "sent"))
        self.assertFalse(elo_agent_runtime.finish_checkpoint(checkpoint["id"], True, "sent twice"))

    def test_expired_checkpoint_cannot_be_approved(self):
        checkpoint = elo_agent_runtime.propose_reply("meta", "mid-expired", "user-7", "Olá", ttl_seconds=60)
        with patch.object(elo_agent_runtime, "_now", return_value=elo_agent_runtime._now() + 61):
            with self.assertRaises(elo_agent_runtime.ExpiredCheckpoint):
                elo_agent_runtime.approve_checkpoint(checkpoint["id"], "telegram:42")

    def test_paused_runtime_does_not_claim_approved_work(self):
        checkpoint = elo_agent_runtime.propose_reply("meta", "mid-2", "user-7", "Olá")
        elo_agent_runtime.approve_checkpoint(checkpoint["id"], "telegram:42")
        elo_agent_runtime.pause("telegram:42")
        self.assertIsNone(elo_agent_runtime.claim_approved(checkpoint["id"]))

    def test_claim_sweeps_expired_approval_into_the_audit_log(self):
        checkpoint = elo_agent_runtime.propose_reply("meta", "mid-late", "user-7", "Olá", ttl_seconds=60)
        elo_agent_runtime.approve_checkpoint(checkpoint["id"], "telegram:42")
        with patch.object(elo_agent_runtime, "_now", return_value=checkpoint["expires_at"] + 1):
            self.assertIsNone(elo_agent_runtime.claim_approved(checkpoint["id"]))
        self.assertEqual(elo_agent_runtime.get_checkpoint(checkpoint["id"])["status"], "expired")
        self.assertIn("expired", [entry["action"] for entry in elo_agent_runtime.read_audit_log()])
        self.assertTrue(elo_agent_runtime.verify_audit_log())

    def test_dry_run_completes_without_claiming_external_delivery(self):
        checkpoint = elo_agent_runtime.propose_reply("meta", "mid-3", "user-7", "Olá")
        elo_agent_runtime.approve_checkpoint(checkpoint["id"], "telegram:42")
        with patch.dict(os.environ, {"ELO_DRY_RUN": "1"}):
            result = elo_agent_runtime.claim_approved(checkpoint["id"])
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(result["result"], "ELO_DRY_RUN: nenhuma mensagem foi enviada.")

    def test_audit_log_is_hash_chained_without_raw_message_content(self):
        elo_agent_runtime.propose_reply("meta", "mid-4", "user-7", "texto privado")
        entries = elo_agent_runtime.read_audit_log()
        self.assertGreaterEqual(len(entries), 1)
        self.assertEqual(entries[0]["previous_hash"], "0" * 64)
        self.assertNotIn("texto privado", str(entries))
        self.assertTrue(elo_agent_runtime.verify_audit_log())

    def test_telegram_control_commands_require_allowlist_and_can_pause_agent(self):
        with self.assertRaises(PermissionError):
            elo_telegram_bot.handle_agent_control_command("/pause", 7, {42})
        self.assertIn("pausado", elo_telegram_bot.handle_agent_control_command("/pause manutenção", 42, {42}).lower())
        self.assertTrue(elo_agent_runtime.status()["paused"])
        self.assertIn("retomado", elo_telegram_bot.handle_agent_control_command("/resume", 42, {42}).lower())
        self.assertFalse(elo_agent_runtime.status()["paused"])

    def test_telegram_pending_view_includes_recipient_and_exact_draft(self):
        elo_agent_runtime.propose_reply("meta", "mid-control", "account-9", "Resposta integral para revisão")
        output = elo_telegram_bot.handle_agent_control_command("/pending", 42, {42})
        self.assertIn("account-9", output)
        self.assertIn("Resposta integral para revisão", output)

    def test_telegram_can_cancel_pending_checkpoint(self):
        proposal = elo_agent_runtime.propose_reply("meta", "mid-cancel", "account-9", "rascunho")
        output = elo_telegram_bot.handle_agent_control_command(f"/cancel {proposal['id']}", 42, {42})
        self.assertIn("cancelado", output.lower())
        self.assertEqual(elo_agent_runtime.get_checkpoint(proposal["id"])["status"], "cancelled")

    def test_autonomous_policy_blocks_shell_and_only_allows_read_only_tools(self):
        self.assertEqual(tool_policy.evaluate_tool("run_powershell", autonomous=True)["decision"], "blocked")
        self.assertEqual(tool_policy.evaluate_tool("read_file", autonomous=True)["decision"], "blocked")
        self.assertEqual(tool_policy.evaluate_tool("get_current_time", autonomous=True)["decision"], "allowed")

    def test_autonomous_tool_entry_point_never_runs_powershell(self):
        with patch.object(elo_tools, "_run_powershell_impl") as run_powershell:
            result = elo_tools.execute_autonomous_tool_by_name("run_powershell", {"command": "Write-Output unsafe"})
        self.assertIn("modo autônomo", result)
        run_powershell.assert_not_called()


if __name__ == "__main__":
    unittest.main()
