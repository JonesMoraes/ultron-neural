import asyncio
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from elo_checkpoints import ApprovalCheckpointStore
from elo_heartbeat import HeartbeatState, collect_snapshot, heartbeat_loop, run_heartbeat
from elo_quota_sentinel import AutonomousQuotaSentinel, ModelSpec


class _Notifier:
    def __init__(self):
        self.sent = []

    async def send_approval_request(self, checkpoint):
        self.sent.append(checkpoint)


class _Queue:
    def list(self, persona):
        return [{"id": "task-1", "query": "resumo", "status": "queued"}] if persona == "elo" else []


class HeartbeatTests(unittest.TestCase):
    def test_quiet_window_can_wrap_across_midnight(self):
        async def run():
            stop_event = asyncio.Event()
            waits = []
            async def cycle():
                stop_event.set()
            async def fake_wait(awaitable, timeout):
                waits.append(timeout)
                awaitable.close()
                raise asyncio.TimeoutError
            with patch("elo_heartbeat.asyncio.wait_for", side_effect=fake_wait):
                await heartbeat_loop(
                    stop_event, cycle, interval_minutes=15,
                    quiet_start_hour=22, quiet_end_hour=7,
                    clock=lambda: datetime.fromisoformat("2026-12-02T23:00:00"),
                )
            self.assertEqual(waits, [3600])

        asyncio.run(run())

    def test_snapshot_reads_pending_tasks_and_upcoming_events_only(self):
        current = datetime.fromisoformat("2026-12-02T10:00:00-03:00")

        def agenda_reader(persona):
            return {"reminders": [
                {"id": "soon", "title": "Reunião", "date": "2026-12-02", "time": "11:00", "completed": False},
                {"id": "done", "title": "Concluído", "date": "2026-12-02", "time": "10:30", "completed": True},
                {"id": "late", "title": "Depois", "date": "2026-12-02", "time": "13:00", "completed": False},
            ]}

        snapshot = collect_snapshot(task_queue=_Queue(), agenda_reader=agenda_reader, now=current)

        self.assertEqual([task["id"] for task in snapshot["pending_tasks"]], ["task-1"])
        self.assertEqual([event["id"] for event in snapshot["upcoming_events"]], ["soon"])

    def test_identical_snapshot_skips_all_model_calls_even_if_collection_time_changes(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                model = ModelSpec("gemini", "gemini-3.8-flash", "triage")
                quota = AutonomousQuotaSentinel(Path(directory) / "quota.db", 10000, [model])
                store = ApprovalCheckpointStore(Path(directory) / "approvals.db")
                state = HeartbeatState()
                snapshot = {"pending_tasks": [], "upcoming_events": [], "collected_at": "10:00"}
                calls = []
                async def triage(*_):
                    calls.append("triage")
                    return '{"acao_necessaria":false}', 1, 1
                async def planner(*_):
                    calls.append("plan")
                    return "{}", 1, 1
                async def execute(*_):
                    calls.append("execute")
                notifier = _Notifier()
                first = await run_heartbeat(state=state, snapshot=snapshot, quota_sentinel=quota,
                    triage_call=triage, plan_call=planner, checkpoints=store,
                    notifier=notifier, executor=execute, state_path=Path(directory) / "state.json")
                snapshot["collected_at"] = "10:15"
                second = await run_heartbeat(state=state, snapshot=snapshot, quota_sentinel=quota,
                    triage_call=triage, plan_call=planner, checkpoints=store,
                    notifier=notifier, executor=execute)

                self.assertEqual(first.status, "no_action")
                self.assertEqual(second.status, "unchanged")
                self.assertEqual(calls, ["triage"])

        asyncio.run(run())

    def test_mutating_plan_creates_checkpoint_and_notifies_without_executing(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                models = [ModelSpec("gemini", "gemini-3.8-flash", "triage"),
                          ModelSpec("gemini", "gemini-3.8-flash", "execution")]
                quota = AutonomousQuotaSentinel(Path(directory) / "quota.db", 10000, models)
                store = ApprovalCheckpointStore(Path(directory) / "approvals.db")
                notifier = _Notifier()
                executed = []
                async def triage(*_):
                    return '{"acao_necessaria":true,"resumo":"Criar arquivo"}', 3, 2
                async def planner(*_):
                    return '{"tool_name":"write_file","args":{"path":"notes.md"},"summary":"Criar nota"}', 4, 2
                async def execute(name, args):
                    executed.append((name, args))
                result = await run_heartbeat(state=HeartbeatState(), snapshot={"pending_tasks": ["x"]},
                    quota_sentinel=quota, triage_call=triage, plan_call=planner,
                    checkpoints=store, notifier=notifier, executor=execute)

                self.assertEqual(result.status, "approval_pending")
                self.assertEqual(len(notifier.sent), 1)
                self.assertEqual(notifier.sent[0].id, result.checkpoint_id)
                self.assertEqual(executed, [])

        asyncio.run(run())

    def test_destructive_plan_is_blocked_without_checkpoint_or_execution(self):
        async def run():
            with tempfile.TemporaryDirectory() as directory:
                models = [ModelSpec("gemini", "gemini-3.8-flash", "triage"),
                          ModelSpec("gemini", "gemini-3.8-flash", "execution")]
                quota = AutonomousQuotaSentinel(Path(directory) / "quota.db", 10000, models)
                store = ApprovalCheckpointStore(Path(directory) / "approvals.db")
                notifier, executed = _Notifier(), []
                async def triage(*_):
                    return '{"acao_necessaria":true,"resumo":"Remover arquivo"}', 1, 1
                async def planner(*_):
                    return '{"tool_name":"delete_file","args":{"path":"x"},"summary":"Remover"}', 1, 1
                async def execute(*args):
                    executed.append(args)
                result = await run_heartbeat(state=HeartbeatState(), snapshot={"pending_tasks": ["x"]},
                    quota_sentinel=quota, triage_call=triage, plan_call=planner,
                    checkpoints=store, notifier=notifier, executor=execute)

                self.assertEqual(result.status, "blocked")
                self.assertEqual(store.list_pending(), [])
                self.assertEqual(notifier.sent, [])
                self.assertEqual(executed, [])

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
