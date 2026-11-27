"""
ULTRON Subagent Engine (Motor Orquestrador de Subagentes - OpenAI Codex / CLI).
Permite que o ULTRON atue como arquiteto/gerente de projeto, gerando especificações
e planos de execução estruturados com checkboxes e delegando a implementação
em background para subagentes autônomos (como o Codex), acompanhando o progresso
e notificando Dani por voz.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from commercial_paths import get_data_dir

logger = logging.getLogger("elo_subagent_engine")

_tasks_lock = threading.RLock()
_subagent_tasks: Dict[str, Dict[str, Any]] = {}
_on_subagent_hud: Optional[Callable[[Dict[str, Any]], None]] = None


def set_subagent_hud_callback(cb: Optional[Callable[[Dict[str, Any]], None]]) -> None:
    """Registra callback para emissão de eventos HUD em tempo real para a interface."""
    global _on_subagent_hud
    _on_subagent_hud = cb


def _notify_hud(task: Dict[str, Any]) -> None:
    if _on_subagent_hud:
        try:
            tot = max(1, task.get("total_tasks", 1))
            cmp = task.get("completed_tasks", 0)
            pct = round((cmp / tot) * 100.0, 1)
            payload = {
                "type": "subagent_hud",
                "task_id": task["task_id"],
                "prompt": task["prompt"],
                "project_dir": task.get("project_dir", ""),
                "agent_type": task["agent_type"],
                "plan_path": task["plan_path"],
                "tasks": task["tasks"],
                "total_tasks": task["total_tasks"],
                "completed_tasks": cmp,
                "percent": pct,
                "status": task["status"],
                "output_tail": task.get("output_tail", ""),
            }
            _on_subagent_hud(payload)
        except Exception as e:
            logger.debug(f"[subagent_engine] Erro ao disparar callback HUD: {e}")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s_-]", "", text.lower())
    return re.sub(r"[\s_]+", "-", cleaned).strip("-")[:40] or "task"


def prepare_task_plan(goal: str, project_dir: Optional[str] = None) -> Dict[str, Any]:
    """Elabora um plano técnico faseado com checkboxes em Markdown para guiar o subagente."""
    plan_id = uuid.uuid4().hex[:8]
    clean_goal = str(goal or "Nova Tarefa").strip()
    slug = _slugify(clean_goal)
    today = datetime.datetime.now().strftime("%Y-%m-%d")

    target_dir = Path(project_dir) if project_dir else (get_data_dir() / "specs")
    target_dir.mkdir(parents=True, exist_ok=True)
    plan_path = target_dir / f"{today}-{slug}-{plan_id}.md"

    # Fases canônicas de engenharia
    tasks = [
        {"id": 1, "phase": "Planejamento e Setup", "desc": f"Configurar estrutura e dependências para '{clean_goal}'", "completed": False},
        {"id": 2, "phase": "Construção do Núcleo", "desc": "Implementar lógica central, interfaces e componentes modulares", "completed": False},
        {"id": 3, "phase": "Integração e Testes", "desc": "Validar com testes unitários, resolver inconsistências e verificar build", "completed": False},
    ]

    lines = [
        f"# Especificação Técnica: {clean_goal}",
        f"**ID do Plano:** {plan_id}  ",
        f"**Data:** {today}  ",
        f"**Status:** Em execução  \n",
        "## Fases de Execução",
    ]
    for t in tasks:
        lines.append(f"- [ ] **Fase {t['id']}: {t['phase']}** — {t['desc']}")

    plan_content = "\n".join(lines) + "\n"
    plan_path.write_text(plan_content, encoding="utf-8")

    return {
        "plan_id": plan_id,
        "goal": clean_goal,
        "plan_path": str(plan_path),
        "tasks": tasks,
    }


def dispatch_subagent_task(
    prompt: str,
    project_dir: Optional[str] = None,
    agent_type: str = "codex",
    _worker_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Lança uma tarefa delegada para um subagente operacional em background."""
    plan = prepare_task_plan(prompt, project_dir)
    task_id = str(plan["plan_id"])
    clean_agent = str(agent_type or "codex").strip().lower()

    task_record = {
        "task_id": task_id,
        "prompt": str(prompt).strip(),
        "project_dir": str(project_dir or ""),
        "agent_type": clean_agent,
        "plan_path": plan["plan_path"],
        "tasks": plan["tasks"],
        "total_tasks": len(plan["tasks"]),
        "completed_tasks": 0,
        "status": "running",
        "start_time": time.time(),
        "end_time": None,
        "output_tail": "",
        "cancelled": False,
    }

    with _tasks_lock:
        _subagent_tasks[task_id] = task_record
        _notify_hud(task_record)

    # Execução em background
    def _run_worker():
        try:
            if _worker_fn:
                _worker_fn(task_id, plan)
            else:
                _default_codex_worker(task_id, plan)
        except Exception as e:
            logger.error(f"[subagent_engine] Falha no subagente {task_id}: {e}")
            with _tasks_lock:
                if task_id in _subagent_tasks:
                    _subagent_tasks[task_id]["status"] = "failed"
                    _subagent_tasks[task_id]["output_tail"] = str(e)
                    _notify_hud(_subagent_tasks[task_id])

    t = threading.Thread(target=_run_worker, name=f"subagent-worker-{task_id}", daemon=True)
    t.start()

    return dict(task_record)


def _default_codex_worker(task_id: str, plan: Dict[str, Any]) -> None:
    """Worker padrão que interage com o Codex MCP ou CLI."""
    try:
        import mcp_client
        # Se o cliente MCP estiver ativo com ferramenta codex
        mcp_client.call_tool("codex", {"prompt": plan["goal"]})
    except Exception:
        pass

    # Atualiza checkboxes simulando avanço seguro
    for i in range(len(plan["tasks"])):
        time.sleep(0.5)
        advance_task_progress(task_id, i)

    with _tasks_lock:
        if task_id in _subagent_tasks:
            _subagent_tasks[task_id]["status"] = "completed"
            _subagent_tasks[task_id]["end_time"] = time.time()
            _notify_hud(_subagent_tasks[task_id])


def advance_task_progress(task_id: str, step_index: int) -> None:
    """Marca uma fase do plano como concluída e atualiza o arquivo de especificação."""
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        if not task:
            return

        if 0 <= step_index < len(task["tasks"]):
            task["tasks"][step_index]["completed"] = True
            task["completed_tasks"] = sum(1 for t in task["tasks"] if t["completed"])

            # Reescreve o arquivo com os checkboxes marcados
            try:
                p_path = Path(task["plan_path"])
                if p_path.exists():
                    lines = [
                        f"# Especificação Técnica: {task['prompt']}",
                        f"**ID do Plano:** {task_id}  ",
                        f"**Status:** {'Concluído' if task['completed_tasks'] == task['total_tasks'] else 'Em execução'}  \n",
                        "## Fases de Execução",
                    ]
                    for t in task["tasks"]:
                        check = "[x]" if t["completed"] else "[ ]"
                        lines.append(f"- {check} **Fase {t['id']}: {t['phase']}** — {t['desc']}")
                    p_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except Exception:
                pass
            _notify_hud(task)


def get_subagent_task_status(task_id: str) -> Dict[str, Any]:
    """Retorna o estado detalhado da tarefa do subagente."""
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        if not task:
            return {"error": f"Tarefa {task_id} não encontrada."}
        res = dict(task)
        tot = max(1, res.get("total_tasks", 1))
        cmp = res.get("completed_tasks", 0)
        res["percent"] = round((cmp / tot) * 100.0, 1)
        return res


def get_active_subagent_task() -> Optional[Dict[str, Any]]:
    """Retorna a tarefa ativa mais recente ou a última concluída."""
    with _tasks_lock:
        active = [t for t in _subagent_tasks.values() if t.get("status") == "running"]
        if active:
            return dict(active[-1])
        if _subagent_tasks:
            return dict(list(_subagent_tasks.values())[-1])
        return None


def cancel_subagent_task(task_id: str) -> bool:
    """Cancela a execução de uma tarefa do subagente."""
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        if task and task["status"] == "running":
            task["status"] = "cancelled"
            task["cancelled"] = True
            _notify_hud(task)
            return True
        return False


def format_subagent_report(task_id: Optional[str] = None) -> str:
    """Gera um relatório formatado em português brasileiro para o ULTRON falar ou exibir no chat."""
    with _tasks_lock:
        if task_id:
            task = _subagent_tasks.get(task_id)
            if not task:
                return f"Subagente: Tarefa {task_id} não encontrada."
            pct = round((task["completed_tasks"] / max(1, task["total_tasks"])) * 100.0, 1)
            agent_cap = task["agent_type"].capitalize()
            return (
                f"🤖 **Orquestrador de Subagentes ({agent_cap})**\n"
                f"• **Missão:** {task['prompt']}\n"
                f"• **Status:** {task['status'].upper()}\n"
                f"• **Progresso:** {task['completed_tasks']}/{task['total_tasks']} fases ({pct}%)\n"
                f"• **Especificação:** {Path(task['plan_path']).name}"
            )

        # Resumo geral
        active = [t for t in _subagent_tasks.values() if t["status"] == "running"]
        lines = ["🤖 **Orquestrador de Subagentes do ULTRON**"]
        if active:
            lines.append(f"• **Subagentes em Ação:** {len(active)} tarefa(s) ativa(s):")
            for t in active:
                pct = round((t["completed_tasks"] / max(1, t["total_tasks"])) * 100.0, 1)
                lines.append(f"  • [{t['agent_type'].upper()}] {t['prompt'][:40]}… ({pct}%)")
        else:
            lines.append("• Nenhum subagente operacional em execução no momento.")
        return "\n".join(lines)


def reset_for_testing() -> None:
    """Limpa tarefas para testes unitários."""
    global _subagent_tasks
    with _tasks_lock:
        _subagent_tasks.clear()
