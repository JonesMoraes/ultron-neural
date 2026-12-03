import asyncio
import os
import signal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from elo_checkpoints import ApprovalCheckpoint, ApprovalCheckpointStore
from elo_daemon_24h import MultiChannelNotifier, _handle_remote_decision, execute_approved_checkpoint, main
from elo_heartbeat import HeartbeatState, run_heartbeat
from elo_quota_sentinel import AutonomousQuotaSentinel, ModelSpec


class DaemonDispatchTests(unittest.TestCase):
    def test_main_rejects_missing_telegram_setup_before_constructing_services(self):
        async def run():
            with patch("elo_daemon_24h._read_settings", return_value={
                "token": "", "allowed": set(), "interval_minutes": 15,
                "daily_cap": 100, "quiet_start": 0, "quiet_end": 7,
            }), patch("elo_daemon_24h.ApprovalCheckpointStore") as store, \
                 patch("elo_daemon_24h.ApprovalTelegramGateway") as telegram:
                with self.assertRaisesRegex(RuntimeError, "Configure o bot"):
                    await main()
                store.assert_not_called()
                telegram.assert_not_called()

        asyncio.run(run())

    def test_main_shutdown_stops_heartbeat_and_telegram(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                events = []

                class FakeStore:
                    def list_pending(self):
                        return []

                class FakeQuota:
                    models = []

                class FakeTelegram:
                    def __init__(self, *args, **kwargs):
                        pass
                    async def start(self):
                        events.append("telegram-start")
                    async def stop(self):
                        events.append("telegram-stop")

                async def fake_heartbeat(stop_event, _cycle, **_kwargs):
                    events.append("heartbeat-start")
                    try:
                        await stop_event.wait()
                    finally:
                        events.append("heartbeat-stop")

                original_add = asyncio.BaseEventLoop.add_signal_handler
                def add_signal_and_stop(loop, sig, callback, *args):
                    if sig == signal.SIGTERM:
                        loop.call_later(0.01, callback, *args)
                    else:
                        return original_add(loop, sig, callback, *args)

                env = {"ELO_DATA_DIR": directory}
                with patch.dict(os.environ, env, clear=False), \
                     patch("elo_daemon_24h._read_settings", return_value={
                         "token": "fake", "allowed": {1}, "interval_minutes": 15,
                         "daily_cap": 1000, "quiet_start": 0, "quiet_end": 7,
                     }), \
                     patch("elo_config._read_config_json", return_value={"permissions": {"internet": True}}), \
                     patch("elo_daemon_24h.ApprovalCheckpointStore", return_value=FakeStore()), \
                     patch("elo_daemon_24h.AutonomousQuotaSentinel", return_value=FakeQuota()), \
                     patch("elo_daemon_24h.ApprovalTelegramGateway", FakeTelegram), \
                     patch("elo_daemon_24h.heartbeat_loop", side_effect=fake_heartbeat), \
                     patch.object(asyncio.BaseEventLoop, "add_signal_handler", add_signal_and_stop):
                    await main()

                self.assertEqual(events, ["telegram-start", "heartbeat-start", "heartbeat-stop", "telegram-stop"])

        asyncio.run(run())

    def test_heartbeat_to_approved_test_handler_smoke(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                store = ApprovalCheckpointStore(Path(directory) / "approvals.sqlite3")
                quota = AutonomousQuotaSentinel(
                    Path(directory) / "quota.sqlite3", 10000,
                    [ModelSpec("ollama", "test-local", "triage", is_local=True),
                     ModelSpec("ollama", "test-local", "execution", is_local=True)],
                )

                class FakeNotifier:
                    checkpoint = None
                    async def send_approval_request(self, checkpoint):
                        self.checkpoint = checkpoint

                notifier = FakeNotifier()
                async def triage(_model, _snapshot):
                    return '{"acao_necessaria": true, "prioridade": "media", "resumo": "Revisar"}', 4, 5
                async def plan(_model, _triage, _snapshot):
                    return '{"tool_name":"meta_send_dm","args":{"text":"rascunho"},"summary":"Enviar rascunho"}', 5, 6
                result = await run_heartbeat(
                    state=HeartbeatState(), snapshot={"pending_tasks": [{"id": "task-1"}]},
                    quota_sentinel=quota, triage_call=triage, plan_call=plan,
                    checkpoints=store, notifier=notifier, executor=lambda *_: self.fail("não executar antes de aprovar"),
                    state_path=Path(directory) / "heartbeat.json",
                )
                self.assertEqual(result.status, "approval_pending")
                self.assertIsNotNone(notifier.checkpoint)
                calls = []
                async def registered_handler(**args):
                    calls.append(args)
                    return "ok"
                with patch("elo_daemon_24h.check_tool", return_value=None):
                    outcome = await _handle_remote_decision(
                        notifier.checkpoint.id, True, store, MultiChannelNotifier([]),
                        {"meta_send_dm": registered_handler},
                    )
                self.assertEqual(outcome, "ok")
                self.assertEqual(calls, [{"text": "rascunho"}])

        asyncio.run(run())

    def test_approved_external_action_still_requires_category_permission(self):
        async def run():
            checkpoint = ApprovalCheckpoint("id", "meta_send_dm", {"text": "hi"}, "reply", "approved", 1, 2)
            called = []
            async def handler(**kwargs):
                called.append(kwargs)
            with patch("elo_daemon_24h.check_tool", return_value="internet disabled"):
                with self.assertRaises(PermissionError):
                    await execute_approved_checkpoint(checkpoint, MultiChannelNotifier([object()]),
                        {"meta_send_dm": handler})
            self.assertEqual(called, [])

        asyncio.run(run())

    def test_remote_approval_dispatches_once_and_rejects_replay(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                store = ApprovalCheckpointStore(Path(directory) / "approvals.sqlite3")
                checkpoint = store.save_pending("meta_send_dm", {"text": "hello"}, "Reply to user")
                notifier = MultiChannelNotifier([object()])
                calls = []
                async def handler(**kwargs):
                    calls.append(kwargs)
                    return "sent"
                with patch("elo_daemon_24h.check_tool", return_value=None):
                    first = await _handle_remote_decision(checkpoint.id, True, store, notifier,
                        {"meta_send_dm": handler})
                    second = await _handle_remote_decision(checkpoint.id, True, store, notifier,
                        {"meta_send_dm": handler})
                self.assertEqual(first, "sent")
                self.assertIn("já foi processado", second)
                self.assertEqual(calls, [{"text": "hello"}])

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
