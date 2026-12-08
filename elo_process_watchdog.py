"""
ULTRON Process Watchdog (Sentinela de Processos e Compilações).
Monitora tarefas de terminal, compilações e execuções em segundo plano,
detectando conclusão, falhas ou travamentos (aguardando input do usuário)
e notificando Dani via áudio/voz ou chat.
"""

from __future__ import annotations

import datetime
import logging
import subprocess
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("elo_process_watchdog")

_lock = threading.RLock()

# Dicionário de tarefas ativas e recentes (task_id -> dict)
_tasks: Dict[str, Dict[str, Any]] = {}

# Serviços gerenciados (ex.: gateway Telegram); callbacks de parada são locais e nunca persistidos.
_services: Dict[str, Dict[str, Any]] = {}

# Callback de notificação (msg: str, task_info: dict) -> None
_on_notification_cb: Optional[Callable[[str, Dict[str, Any]], None]] = None

DEFAULT_STALL_TIMEOUT_SECONDS = 90.0  # 90s sem saída indica processo travado/aguardando input


def set_notification_callback(cb: Optional[Callable[[str, Dict[str, Any]], None]]) -> None:
    """Configura o callback acionado quando uma tarefa conclui, falha ou trava."""
    global _on_notification_cb
    with _lock:
        _on_notification_cb = cb


def register_background_service(name: str, stop_callback: Callable[[], None]) -> None:
    """Registra callback para encerramento limpo de serviço auxiliar do processo ULTRON."""
    clean = str(name or '').strip()[:80]
    if not clean or not callable(stop_callback):
        raise ValueError('Serviço ou callback de parada inválido.')
    with _lock:
        _services[clean] = {'name': clean, 'status': 'running', 'stop': stop_callback}


def stop_background_services() -> None:
    """Encerra serviços registrados, fora do lock para evitar deadlocks."""
    with _lock:
        services = list(_services.items())
    for name, service in services:
        try:
            service['stop']()
            with _lock:
                if name in _services:
                    _services[name]['status'] = 'stopped'
        except Exception as exc:
            logger.warning('[watchdog] Falha ao encerrar serviço %s (%s)', name, type(exc).__name__)


def get_background_services() -> List[Dict[str, str]]:
    with _lock:
        return [{'name': row['name'], 'status': row['status']} for row in _services.values()]


def register_task(
    name: str,
    command: str,
    pid: Optional[int] = None,
    stall_timeout_seconds: float = DEFAULT_STALL_TIMEOUT_SECONDS,
) -> str:
    """Registra uma nova tarefa para acompanhamento em segundo plano."""
    task_id = uuid.uuid4().hex[:8]
    clean_name = str(name or f"Processo {task_id}").strip()
    clean_cmd = str(command or "").strip()
    now_ts = time.time()
    try:
        # Persona da conversa que iniciou a tarefa; o aviso de conclusão/travamento volta para ela.
        import elo_memory
        persona = elo_memory.current_persona()
    except Exception:
        persona = None

    with _lock:
        _tasks[task_id] = {
            "task_id": task_id,
            "persona": persona,
            "name": clean_name,
            "command": clean_cmd[:180],
            "pid": int(pid) if pid is not None else None,
            "start_time": now_ts,
            "last_output_time": now_ts,
            "end_time": None,
            "duration": 0.0,
            "status": "running",
            "exit_code": None,
            "output_tail": "",
            "stall_timeout_seconds": float(stall_timeout_seconds),
            "notified": False,
        }
        logger.info("[watchdog] Tarefa registrada (ID: %s, PID: %s)", task_id, pid)
        return task_id


def update_task_progress(task_id: str, output_chunk: str) -> None:
    """Atualiza o timestamp de atividade e o tail de saída da tarefa."""
    with _lock:
        task = _tasks.get(task_id)
        if not task or task["status"] != "running":
            return
        task["last_output_time"] = time.time()
        txt = str(output_chunk or "").strip()
        if txt:
            task["output_tail"] = txt[-400:]


def mark_task_completed(task_id: str, exit_code: int = 0, final_output: str = "") -> None:
    """Marca a tarefa como concluída ou com falha e aciona o alerta vocal."""
    now_ts = time.time()
    with _lock:
        task = _tasks.get(task_id)
        if not task:
            return

        task["end_time"] = now_ts
        task["duration"] = round(now_ts - task["start_time"], 1)
        task["exit_code"] = int(exit_code)
        if final_output:
            task["output_tail"] = str(final_output).strip()[-400:]

        dur_str = f"{task['duration']}s" if task["duration"] < 60 else f"{task['duration']/60:.1f}m"

        if exit_code == 0:
            task["status"] = "completed"
            msg = f"A tarefa '{task['name']}' terminou com sucesso em {dur_str}."
        else:
            task["status"] = "failed"
            msg = f"A tarefa '{task['name']}' falhou com código {exit_code} após {dur_str}."

        cb = _on_notification_cb
        task_info = dict(task)

    # Dispara o callback fora do lock para não causar deadlock
    if cb and not task_info["notified"]:
        try:
            cb(msg, task_info)
            with _lock:
                if task_id in _tasks:
                    _tasks[task_id]["notified"] = True
        except Exception as e:
            logger.warning(f"[watchdog] Falha no callback de notificação ({e})")


def check_stalled_tasks() -> List[Dict[str, Any]]:
    """Verifica se alguma tarefa em execução parou de emitir saída por mais tempo que o limite."""
    now_ts = time.time()
    stalled_tasks = []
    callbacks_to_fire = []

    with _lock:
        for tid, task in _tasks.items():
            if task["status"] == "running":
                silence = now_ts - task["last_output_time"]
                if silence > task["stall_timeout_seconds"] and not task["notified"]:
                    task["status"] = "stalled"
                    msg = (
                        f"Atenção: A tarefa '{task['name']}' parece estar travada ou "
                        f"aguardando confirmação no terminal há {int(silence)}s."
                    )
                    stalled_tasks.append(dict(task))
                    callbacks_to_fire.append((msg, dict(task)))

    cb = _on_notification_cb
    if cb:
        for msg, tinfo in callbacks_to_fire:
            try:
                cb(msg, tinfo)
                with _lock:
                    if tinfo["task_id"] in _tasks:
                        _tasks[tinfo["task_id"]]["notified"] = True
            except Exception as e:
                logger.warning(f"[watchdog] Falha ao notificar stall ({e})")

    return stalled_tasks


def get_active_tasks() -> List[Dict[str, Any]]:
    """Retorna lista das tarefas em execução ou travadas."""
    with _lock:
        return [dict(t) for t in _tasks.values() if t["status"] in ("running", "stalled")]


def get_all_tasks(limit: int = 20) -> List[Dict[str, Any]]:
    """Retorna o histórico das últimas tarefas registradas."""
    with _lock:
        sorted_tasks = sorted(_tasks.values(), key=lambda t: t["start_time"], reverse=True)
        return [dict(t) for t in sorted_tasks[:limit]]


def format_watchdog_report() -> str:
    """Formata o status das tarefas em texto claro para fala ou chat."""
    with _lock:
        active = get_active_tasks()
        recent = get_all_tasks(limit=5)

        lines = ["🛡️ **Sentinela de Processos do ULTRON (Process Watchdog)**"]
        if active:
            lines.append("• **Tarefas em Execução:**")
            for t in active:
                dur = round(time.time() - t["start_time"], 1)
                lines.append(f"  • {t['name']} (ID: {t['task_id']}) — {t['status'].upper()} ({dur}s decorridos)")
        else:
            lines.append("• Nenhuma tarefa em execução em segundo plano no momento.")

        services = get_background_services()
        if services:
            lines.append("• **Serviços auxiliares:**")
            for service in services:
                lines.append(f"  • {service['name']} — {service['status']}")

        finished = [t for t in recent if t["status"] in ("completed", "failed")]
        if finished:
            lines.append("• **Histórico Recente:**")
            for t in finished:
                icon = "✅" if t["status"] == "completed" else "❌"
                lines.append(f"  {icon} {t['name']} — {t['status']} (durou {t['duration']}s, exit {t['exit_code']})")

        return "\n".join(lines)


def reset_for_testing() -> None:
    """Limpa estado para testes."""
    global _tasks, _on_notification_cb
    with _lock:
        _tasks.clear()
        _services.clear()
        _on_notification_cb = None
# ── Background Jobs com PTY / pipes (Phase 5) ─────────────────────────────────

_MAX_OUTPUT_CHARS = 8000
_background_procs: Dict[str, subprocess.Popen] = {}
_bg_lock = threading.RLock()


def _make_pty_kwargs() -> dict[str, Any]:
    """Retorna kwargs para PTY no Windows (fallback para pipes quando indisponível)."""
    import os
    if os.name == "nt":
        return {
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200),
        }
    try:
        import pty  # noqa: F401
        return {"start_new_session": True}
    except Exception:
        return {}


def start_background_job(name: str, command: str, cwd: str | None = None) -> str:
    """Inicia um comando em background (PTY no Unix, pipes no Windows) e monitora."""
    clean_name = str(name or "").strip()[:120] or "background-job"
    clean_cmd = str(command or "").strip()
    if not clean_cmd:
        raise ValueError("Informe o comando a ser executado.")

    pty_kwargs = _make_pty_kwargs()
    proc = subprocess.Popen(
        clean_cmd, shell=True, cwd=cwd or None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **pty_kwargs,
    )
    task_id = register_task(name=clean_name, command=clean_cmd, pid=proc.pid)
    with _bg_lock:
        _background_procs[task_id] = proc

    def _reader() -> None:
        collected: list[str] = []
        try:
            for line in iter(proc.stdout.readline, ""):
                if not line:
                    break
                collected.append(line)
                update_task_progress(task_id, "".join(collected[-20:]))
                if sum(len(x) for x in collected) > _MAX_OUTPUT_CHARS:
                    collected = collected[-10:]
        except Exception:
            pass
        finally:
            try:
                proc.wait(timeout=5.0)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            exit_code = proc.returncode if proc.returncode is not None else -1
            mark_task_completed(task_id, exit_code=exit_code, final_output="".join(collected)[-_MAX_OUTPUT_CHARS:])
            with _bg_lock:
                _background_procs.pop(task_id, None)

    threading.Thread(target=_reader, name=f"bg-reader-{task_id}", daemon=True).start()
    return task_id


def check_background_job(task_id: str) -> Dict[str, Any]:
    """Retorna status, saída limitada e código de saída de um job em background."""
    with _lock:
        task = _tasks.get(task_id)
        if not task:
            return {"error": f"Tarefa {task_id} não encontrada."}
        result = dict(task)
    if len(result.get("output_tail", "")) > _MAX_OUTPUT_CHARS:
        result["output_tail"] = result["output_tail"][-_MAX_OUTPUT_CHARS:]
    return result


def cancel_background_job(task_id: str) -> bool:
    """Cancela um job em background ativo."""
    with _bg_lock:
        proc = _background_procs.get(task_id)
    if proc is None:
        return False
    try:
        proc.terminate()
    except Exception:
        return False
    mark_task_completed(task_id, exit_code=-1, final_output="cancelado")
    return True


def stop_all_background_jobs() -> None:
    """Encerra todos os jobs em background ativos (chamado no shutdown)."""
    with _bg_lock:
        procs = list(_background_procs.items())
    for task_id, proc in procs:
        try:
            proc.terminate()
        except Exception:
            pass
        mark_task_completed(task_id, exit_code=-1, final_output="encerrado no shutdown")
    with _bg_lock:
        _background_procs.clear()
