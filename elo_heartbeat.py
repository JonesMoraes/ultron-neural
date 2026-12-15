"""Read-only heartbeat collection, deduplication, triage, and approval routing."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable
from zoneinfo import ZoneInfo

from commercial_paths import get_data_dir
from elo_checkpoints import ApprovalCheckpointStore
from elo_quota_sentinel import AutonomousQuotaSentinel, ModelSpec, QuotaExceededError
from tool_policy import RiskLevel, evaluate_autonomous_tool

_LOG = logging.getLogger('elo_heartbeat')
_BRASILIA = ZoneInfo('America/Sao_Paulo')
_MAX_SNAPSHOT_ITEMS = 100


@dataclass
class HeartbeatState:
    last_snapshot_hash: str = ''

    @classmethod
    def load(cls, path: str | Path | None = None) -> 'HeartbeatState':
        state_path = Path(path) if path else get_data_dir() / 'autonomy' / 'heartbeat-state.json'
        try:
            raw = json.loads(state_path.read_text(encoding='utf-8'))
            digest = str(raw.get('last_snapshot_hash') or '')
            return cls(digest if len(digest) == 64 else '')
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: str | Path | None = None) -> None:
        state_path = Path(path) if path else get_data_dir() / 'autonomy' / 'heartbeat-state.json'
        state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({'last_snapshot_hash': self.last_snapshot_hash}, separators=(',', ':'))
        fd, temporary = tempfile.mkstemp(prefix='.heartbeat-', dir=state_path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(payload)
            if os.name != 'nt':
                os.chmod(temporary, 0o600)
            os.replace(temporary, state_path)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


@dataclass(frozen=True)
class HeartbeatResult:
    status: str
    snapshot_hash: str
    checkpoint_id: str = ''
    detail: str = ''


def _snapshot_hash(snapshot: dict[str, Any]) -> str:
    stable = {key: value for key, value in snapshot.items() if key != 'collected_at'}
    raw = json.dumps(stable, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def collect_snapshot(
    *,
    task_queue: Any = None,
    agenda_reader: Callable[..., dict[str, Any]] | None = None,
    now: datetime | None = None,
    hours: int = 2,
) -> dict[str, Any]:
    """Read pending queue work and agenda events; never invokes a tool or writes state."""
    current = now or datetime.now(_BRASILIA)
    if current.tzinfo is None:
        current = current.replace(tzinfo=_BRASILIA)
    cutoff = current + timedelta(hours=max(0, min(int(hours), 24)))
    if task_queue is None:
        from elo_task_queue import get_task_queue
        task_queue = get_task_queue()
    if agenda_reader is None:
        from elo_agenda import get_agenda_overview
        agenda_reader = get_agenda_overview

    pending_tasks = []
    for persona in ('elo', 'jinx'):
        for row in task_queue.list(persona):
            if row.get('status') in {'queued', 'running'}:
                pending_tasks.append({
                    'id': str(row.get('id') or ''), 'persona': persona,
                    'query': str(row.get('query') or '')[:200], 'status': str(row.get('status') or ''),
                })
    pending_tasks = sorted(pending_tasks, key=lambda item: (item['persona'], item['id']))[:_MAX_SNAPSHOT_ITEMS]

    agenda = agenda_reader(persona='elo') or {}
    upcoming = []
    for reminder in agenda.get('reminders', [])[:_MAX_SNAPSHOT_ITEMS]:
        if reminder.get('completed'):
            continue
        try:
            event_time = datetime.fromisoformat(f"{reminder['date']}T{reminder['time']}").replace(tzinfo=_BRASILIA)
        except (KeyError, TypeError, ValueError):
            continue
        if current <= event_time <= cutoff:
            upcoming.append({
                'id': str(reminder.get('id') or ''),
                'title': str(reminder.get('title') or reminder.get('text') or '')[:200],
                'date': event_time.date().isoformat(), 'time': event_time.strftime('%H:%M'),
            })
    upcoming.sort(key=lambda item: (item['date'], item['time'], item['id']))
    return {
        'pending_tasks': pending_tasks,
        'upcoming_events': upcoming,
        'collected_at': current.replace(second=0, microsecond=0).isoformat(),
    }


def parse_json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    text = str(value or '').strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[-1].rsplit('```', 1)[0].strip()
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError('A resposta do modelo precisa ser um objeto JSON.')
    return parsed


async def run_heartbeat(
    *,
    state: HeartbeatState,
    snapshot: dict[str, Any],
    quota_sentinel: AutonomousQuotaSentinel,
    triage_call: Callable[[ModelSpec, dict[str, Any]], Awaitable[tuple[Any, int, int]]],
    plan_call: Callable[[ModelSpec, dict[str, Any], dict[str, Any]], Awaitable[tuple[Any, int, int]]],
    checkpoints: ApprovalCheckpointStore,
    notifier: Any,
    executor: Callable[[str, dict[str, Any]], Awaitable[Any]],
    state_path: str | Path | None = None,
) -> HeartbeatResult:
    """Skip unchanged snapshots, triage changes, and gate each side effect behind approval."""
    digest = _snapshot_hash(snapshot)
    if digest == state.last_snapshot_hash:
        return HeartbeatResult('unchanged', digest)

    if not quota_sentinel.can_spend('triage'):
        return HeartbeatResult('quota_exhausted', digest, detail='triage')

    triage_raw = await quota_sentinel.execute_with_fallback(
        'triage', lambda spec: triage_call(spec, snapshot),
        estimated_tokens=len(json.dumps(snapshot, ensure_ascii=False).encode('utf-8')) + 1600,
    )
    triage = parse_json_object(triage_raw)
    if not isinstance(triage.get('acao_necessaria'), bool):
        raise ValueError('A triagem precisa informar acao_necessaria como booleano.')
    if not triage['acao_necessaria']:
        state.last_snapshot_hash = digest
        state.save(state_path)
        return HeartbeatResult('no_action', digest, detail=str(triage.get('resumo') or '')[:500])

    if not quota_sentinel.can_spend('execution'):
        return HeartbeatResult('quota_exhausted', digest, detail='execution')
    plan_raw = await quota_sentinel.execute_with_fallback(
        'execution', lambda spec: plan_call(spec, triage, snapshot),
        estimated_tokens=len(json.dumps({'triage': triage, 'snapshot': snapshot}, ensure_ascii=False).encode('utf-8')) + 1600,
    )
    plan = parse_json_object(plan_raw)
    tool_name = str(plan.get('tool_name') or '').strip()
    args = plan.get('args', {})
    summary = str(plan.get('summary') or triage.get('resumo') or '').strip()
    if not tool_name or not isinstance(args, dict) or not summary:
        raise ValueError('O plano precisa conter tool_name, args e summary válidos.')

    risk = evaluate_autonomous_tool(tool_name, args)
    if risk is RiskLevel.BLOCKED:
        state.last_snapshot_hash = digest
        state.save(state_path)
        return HeartbeatResult('blocked', digest, detail=tool_name)
    if risk is RiskLevel.SAFE:
        await executor(tool_name, args)
        state.last_snapshot_hash = digest
        state.save(state_path)
        return HeartbeatResult('executed_safe', digest, detail=tool_name)

    checkpoint = checkpoints.save_pending(tool_name, args, summary)
    await notifier.send_approval_request(checkpoint)
    state.last_snapshot_hash = digest
    state.save(state_path)
    return HeartbeatResult('approval_pending', digest, checkpoint.id, tool_name)


async def heartbeat_loop(
    stop_event: asyncio.Event,
    cycle: Callable[[], Awaitable[HeartbeatResult]],
    *,
    interval_minutes: int = 15,
    quiet_start_hour: int = 0,
    quiet_end_hour: int = 7,
    clock: Callable[[], datetime] | None = None,
) -> None:
    """Run the heartbeat until stopped; use longer intervals during configured quiet hours."""
    interval_minutes = max(1, min(int(interval_minutes), 24 * 60))
    while not stop_event.is_set():
        try:
            await cycle()
        except QuotaExceededError:
            _LOG.info('Heartbeat pausado por cota ou cooldown.')
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOG.exception('Falha no ciclo do heartbeat.')
        now = clock() if clock else datetime.now(_BRASILIA)
        start_hour = int(quiet_start_hour) % 24
        end_hour = int(quiet_end_hour) % 24
        quiet = (
            start_hour <= now.hour < end_hour
            if start_hour < end_hour
            else start_hour != end_hour and (now.hour >= start_hour or now.hour < end_hour)
        )
        wait_seconds = interval_minutes * (4 if quiet else 1) * 60
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=wait_seconds)
        except asyncio.TimeoutError:
            continue
