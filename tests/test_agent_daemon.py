import os
import tempfile
import unittest
from unittest.mock import patch

import elo_agent_daemon
import elo_agent_runtime
import ws_server


class AgentDaemonTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="elo-agent-daemon-")
        self.data_dir = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp_dir.name})
        self.data_dir.start()
        elo_agent_runtime.reset_for_testing()

    def tearDown(self):
        elo_agent_runtime.reset_for_testing()
        self.data_dir.stop()
        self.temp_dir.cleanup()

    def test_maintenance_heartbeat_expires_old_approvals(self):
        proposal = elo_agent_runtime.propose_reply("meta", "old-mid", "account-7", "rascunho", ttl_seconds=60)
        with patch.object(elo_agent_runtime, "_now", return_value=proposal["expires_at"] + 1):
            result = elo_agent_daemon.run_once()
        self.assertEqual(result["expired"], 1)
        self.assertIsNotNone(elo_agent_runtime.heartbeat_status()["last_heartbeat"])
        self.assertEqual(elo_agent_runtime.get_checkpoint(proposal["id"])["status"], "expired")

    def test_service_lock_rejects_a_second_instance(self):
        with elo_agent_daemon._process_lock() as first:
            self.assertTrue(first)
            with elo_agent_daemon._process_lock() as second:
                self.assertFalse(second)

    def test_embedded_service_starts_and_stops_cleanly(self):
        self.assertTrue(elo_agent_daemon.start_service())
        self.assertTrue(elo_agent_daemon.start_service())
        self.assertTrue(elo_agent_daemon.stop_service(timeout=2))

    def test_embedded_service_respects_process_lock(self):
        with elo_agent_daemon._process_lock() as acquired:
            self.assertTrue(acquired)
            self.assertFalse(elo_agent_daemon.start_service())

    def test_websocket_startup_registers_cron_and_agent_services_for_shutdown(self):
        with patch("elo_cron.start_scheduler", return_value=True) as cron_start, \
             patch("elo_cron.stop_scheduler") as cron_stop, \
             patch("elo_agent_daemon.start_service", return_value=True) as agent_start, \
             patch("elo_agent_daemon.stop_service") as agent_stop, \
             patch("elo_process_watchdog.register_background_service") as register, \
             patch("atexit.register") as at_exit:
            started = ws_server._start_24h_services()
        self.assertEqual(started, ["cron-scheduler", "agent-24h-maintenance"])
        cron_start.assert_called_once()
        agent_start.assert_called_once()
        self.assertEqual(register.call_count, 2)
        self.assertTrue(at_exit.called)

    def test_standalone_runtime_owns_cron_scheduler_lifecycle(self):
        with patch("elo_cron.start_scheduler", return_value=True) as start_cron, \
             patch("elo_cron.stop_scheduler") as stop_cron, \
             patch.object(elo_agent_daemon, "run_forever") as loop:
            elo_agent_daemon.run_service()
        start_cron.assert_called_once()
        loop.assert_called_once()
        stop_cron.assert_called_once()


if __name__ == "__main__":
    unittest.main()
