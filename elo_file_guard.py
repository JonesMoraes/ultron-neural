"""Confirmação, quarentena reversível e histórico para operações de arquivos."""
from __future__ import annotations

from datetime import datetime, timezone
import ast
import json
import os
from pathlib import Path
import re
import shutil
import threading
import uuid

from commercial_paths import get_data_dir


_LOCK = threading.RLock()
_PENDING: dict | None = None
_HISTORY: list[dict] = []
_HISTORY_PATH = get_data_dir() / 'file_action_history.json'
_QUARANTINE_ROOT = get_data_dir() / 'file_action_quarantine'
_MAX_HISTORY = 50

_DESTRUCTIVE_SHELL_COMMAND = re.compile(
    r'(?im)(?:^|[;|&]\s*|\s)(?:remove-item|ri|rm|rmdir|del|erase|move-item|mi|mv|rename-item|ren)\s+(?:-[\w]+\s+)*',
)


def inspect_shell_command(command: str) -> str | None:
    """Block common direct shell deletion/move commands that bypass the approval card."""
    if _DESTRUCTIVE_SHELL_COMMAND.search(str(command or '')):
        return 'Comandos diretos de exclusão ou movimentação foram bloqueados. Use as ferramentas de arquivo do ULTRON para revisar e confirmar no cartão.'
    return None


def inspect_python_code(code: str) -> str | None:
    """Block obvious Python file deletion/move APIs in executable tool code."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    blocked_methods = {'unlink', 'rmdir', 'rename', 'replace'}
    blocked_functions = {
        ('os', 'remove'), ('os', 'unlink'), ('os', 'rmdir'), ('os', 'rename'), ('os', 'replace'),
        ('shutil', 'move'), ('shutil', 'rmtree'),
    }
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute):
            if func.attr in blocked_methods:
                return 'Chamadas Python diretas para excluir ou mover arquivos foram bloqueadas. Use as ferramentas de arquivo do ULTRON para revisar e confirmar no cartão.'
            if isinstance(func.value, ast.Name) and (func.value.id, func.attr) in blocked_functions:
                return 'Chamadas Python diretas para excluir ou mover arquivos foram bloqueadas. Use as ferramentas de arquivo do ULTRON para revisar e confirmar no cartão.'
    return None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _copy(value):
    return json.loads(json.dumps(value, ensure_ascii=False))


def _load_history() -> None:
    global _HISTORY
    try:
        data = json.loads(_HISTORY_PATH.read_text(encoding='utf-8'))
        _HISTORY = data[-_MAX_HISTORY:] if isinstance(data, list) else []
    except (OSError, ValueError, TypeError):
        _HISTORY = []


def _save_history() -> None:
    _HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = _HISTORY_PATH.with_suffix('.tmp')
    temporary.write_text(json.dumps(_HISTORY[-_MAX_HISTORY:], ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, _HISTORY_PATH)


_load_history()


def reset_state_for_tests(history_path: Path | None = None) -> None:
    """Reset process state and redirect history/quarantine into an isolated test folder."""
    global _PENDING, _HISTORY, _HISTORY_PATH, _QUARANTINE_ROOT
    with _LOCK:
        _PENDING = None
        _HISTORY = []
        if history_path is not None:
            _HISTORY_PATH = Path(history_path)
            _QUARANTINE_ROOT = _HISTORY_PATH.parent / 'quarantine'


def _public_plan(plan: dict | None) -> dict | None:
    if not plan:
        return None
    return {
        'id': plan['id'],
        'created_at': plan['created_at'],
        'operations': [
            {key: value for key, value in op.items() if not key.startswith('_')}
            for op in plan['operations']
        ],
    }


def _public_history(records: list[dict]) -> list[dict]:
    fields = ('id', 'action', 'label', 'completed_at', 'approved_by', 'undone', 'undone_at')
    return [{key: item[key] for key in fields if key in item} for item in records]


def get_pending_plan() -> dict | None:
    with _LOCK:
        return _copy(_public_plan(_PENDING))


def get_recent_history(limit: int = 10) -> list[dict]:
    with _LOCK:
        _load_history()
        bounded = max(0, min(int(limit), _MAX_HISTORY))
        recent = list(reversed(_HISTORY[-bounded:])) if bounded else []
        return _copy(_public_history(recent))


def queue_file_operations(operations: list[dict], title: str = '', summary: str = '') -> dict:
    """Queue delete/move actions; nothing changes on disk until a person approves."""
    if not isinstance(operations, list) or not operations:
        return {'ok': False, 'error': 'Não há operações de arquivo para revisar.'}
    prepared = []
    for raw in operations:
        if not isinstance(raw, dict) or raw.get('action') not in ('delete', 'move'):
            return {'ok': False, 'error': 'A operação solicitada não pode ser revisada com segurança.'}
        source = Path(str(raw.get('source') or '')).expanduser().resolve()
        if not source.exists():
            return {'ok': False, 'error': f'O item {source.name!r} não existe mais.'}
        destination = raw.get('destination')
        if raw['action'] == 'move':
            if not isinstance(destination, str) or not destination.strip():
                return {'ok': False, 'error': 'Informe o destino do item.'}
            destination_path = Path(destination).expanduser().resolve()
            if source == destination_path:
                return {'ok': False, 'error': 'Origem e destino apontam para o mesmo item.'}
            if source.is_dir() and destination_path.is_relative_to(source):
                return {'ok': False, 'error': 'Não é possível mover uma pasta para dentro dela mesma.'}
            if destination_path.exists() and raw.get('overwrite') is not True:
                return {'ok': False, 'error': f'O destino {destination_path.name!r} já existe.'}
            destination = str(destination_path)
        else:
            destination = ''
        prepared.append({
            'id': f'op-{uuid.uuid4().hex[:10]}',
            'action': raw['action'],
            'source': str(source),
            'destination': destination,
            'is_directory': source.is_dir(),
            'overwrite': raw.get('overwrite') is True,
            'label': source.name,
        })

    with _LOCK:
        global _PENDING
        if _PENDING is None:
            _PENDING = {'id': f'plan-{uuid.uuid4().hex[:10]}', 'created_at': _now(), 'operations': []}
        existing = {(op['action'], op['source'], op['destination']) for op in _PENDING['operations']}
        for op in prepared:
            signature = (op['action'], op['source'], op['destination'])
            if signature not in existing:
                _PENDING['operations'].append(op)
                existing.add(signature)
        if title:
            _PENDING['title'] = str(title)[:120]
        if summary:
            _PENDING['summary'] = str(summary)[:300]
        return {'ok': True, 'pending': True, 'plan': _public_plan(_PENDING)}


def cancel_file_action_plan(plan_id: str = '') -> dict:
    global _PENDING
    with _LOCK:
        if not _PENDING or (plan_id and plan_id != _PENDING['id']):
            return {'ok': False, 'error': 'A confirmação pendente não foi encontrada.'}
        _PENDING = None
        return {'ok': True, 'message': 'Operação cancelada; nenhum arquivo foi alterado.'}


def _quarantine_path(plan_id: str, op_id: str, original: Path) -> Path:
    folder = _QUARANTINE_ROOT / plan_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f'{op_id}-{original.name}'


def _restore_record(record: dict) -> None:
    action = record['action']
    if action == 'delete':
        original, staged = Path(record['source']), Path(record['quarantine_path'])
        if original.exists():
            raise FileExistsError(f'O caminho original já existe: {original.name}')
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staged), str(original))
        return
    source, destination = Path(record['source']), Path(record['destination'])
    if not destination.exists():
        raise FileNotFoundError(f'O item movido não foi encontrado: {destination.name}')
    if source.exists():
        raise FileExistsError(f'O caminho original já está ocupado: {source.name}')
    source.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(destination), str(source))
    overwritten = record.get('overwritten_path')
    if overwritten:
        staged = Path(overwritten)
        original_destination = Path(record['destination'])
        if staged.exists():
            original_destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(staged), str(original_destination))


def _apply_one(plan_id: str, op: dict) -> dict:
    source = Path(op['source'])
    if not source.exists():
        raise FileNotFoundError(f'O item {source.name!r} não existe mais.')
    if op['action'] == 'delete':
        staged = _quarantine_path(plan_id, op['id'], source)
        shutil.move(str(source), str(staged))
        return {**op, 'quarantine_path': str(staged), 'completed_at': _now(), 'undone': False}

    destination = Path(op['destination'])
    if destination.exists() and op['overwrite'] is not True:
        raise FileExistsError(f'O destino {destination.name!r} já existe.')
    overwritten_path = ''
    if destination.exists():
        overwritten_path = str(_quarantine_path(plan_id, f"backup-{op['id']}", destination))
        shutil.move(str(destination), overwritten_path)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))
    except Exception:
        if overwritten_path and Path(overwritten_path).exists() and not destination.exists():
            shutil.move(overwritten_path, str(destination))
        raise
    return {**op, 'overwritten_path': overwritten_path, 'completed_at': _now(), 'undone': False}


def approve_file_action_plan(plan_id: str = '', approved_by: str = 'ui_button') -> dict:
    """Apply the pending file plan after explicit UI approval."""
    global _PENDING, _HISTORY
    with _LOCK:
        if not _PENDING or (plan_id and plan_id != _PENDING['id']):
            return {'ok': False, 'error': 'A confirmação pendente não foi encontrada.'}
        plan = _PENDING
        applied = []
        try:
            for op in plan['operations']:
                applied.append(_apply_one(plan['id'], op))
        except Exception as exc:
            for record in reversed(applied):
                try:
                    _restore_record(record)
                except Exception:
                    pass
            return {'ok': False, 'error': f'Não foi possível concluir a operação; os itens concluídos foram revertidos: {exc}'}
        previous_history = list(_HISTORY)
        for record in applied:
            record['approved_by'] = approved_by if approved_by in ('ui_button', 'voice_user_confirmation') else 'ui_button'
        _HISTORY.extend(applied)
        del _HISTORY[:-_MAX_HISTORY]
        try:
            _save_history()
        except Exception as exc:
            _HISTORY = previous_history
            rollback_errors = []
            for record in reversed(applied):
                try:
                    _restore_record(record)
                except Exception as rollback_exc:
                    rollback_errors.append(str(rollback_exc))
            details = f" Falha ao reverter: {'; '.join(rollback_errors)}" if rollback_errors else ''
            return {'ok': False, 'error': f'Não foi possível salvar o histórico; operações revertidas quando possível: {exc}.{details}'}
        _PENDING = None
        return {'ok': True, 'message': f'{len(applied)} operação(ões) concluída(s).', 'history': _copy(_public_history(applied))}


def undo_file_operation(operation_id: str = '') -> dict:
    with _LOCK:
        _load_history()
        target = next((item for item in reversed(_HISTORY) if item.get('id') == operation_id and not item.get('undone')), None)
        if not target:
            return {'ok': False, 'error': 'A operação reversível não foi encontrada.'}
        try:
            _restore_record(target)
        except Exception as exc:
            return {'ok': False, 'error': f'Não foi possível desfazer a operação: {exc}'}
        target['undone'] = True
        target['undone_at'] = _now()
        _save_history()
        return {'ok': True, 'message': f'Operação com {target["label"]!r} desfeita.'}
