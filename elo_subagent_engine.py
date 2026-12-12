"""
ULTRON Subagent Engine (Motor Orquestrador de Subagentes - OpenAI Codex / CLI).
Permite que o ULTRON atue como arquiteto/gerente de projeto, gerando especificações
e planos de execução estruturados com checkboxes e delegando a implementação
em background para subagentes autônomos (como o Codex), acompanhando o progresso
e notificando Dani por voz.
"""

from __future__ import annotations

import contextvars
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

    # A thread nova nasce sem o contexto da conversa; copiar o contexto mantém a persona
    # (ELO/JINX) para que HUD e avisos de conclusão cheguem ao cliente certo.
    worker_ctx = contextvars.copy_context()
    t = threading.Thread(
        target=worker_ctx.run, args=(_run_worker,), name=f"subagent-worker-{task_id}", daemon=True
    )
    t.start()

    return dict(task_record)


# Constantes do worker real do Codex (delegado por MCP).
_CODEX_RUN_SUFFIX = "::codex_run_task"
_CODEX_CHECK_SUFFIX = "::codex_check_task"
_CODEX_POLL_ATTEMPTS = 20
_CODEX_POLL_INTERVAL = 3.0


def _render_plan_markdown(task: Dict[str, Any]) -> str:
    """Renderiza a especificação Markdown a partir do registro da tarefa."""
    total = task.get("total_tasks", len(task.get("tasks", [])))
    completed = task.get("completed_tasks", 0)
    if total and completed >= total:
        status_label = "Concluído"
    elif task.get("status") == "failed":
        status_label = "Falhou"
    elif task.get("status") == "cancelled":
        status_label = "Cancelado"
    else:
        status_label = "Em execução"
    lines = [
        f"# Especificação Técnica: {task['prompt']}",
        f"**ID do Plano:** {task['task_id']}  ",
        f"**Status:** {status_label}  \n",
        "## Fases de Execução",
    ]
    for item in task["tasks"]:
        check = "[x]" if item["completed"] else "[ ]"
        lines.append(f"- {check} **Fase {item['id']}: {item['phase']}** — {item['desc']}")
    return "\n".join(lines) + "\n"


def _write_plan_file(task: Dict[str, Any]) -> None:
    """Reescreve o arquivo de especificação com os checkboxes atuais (silencioso em falha)."""
    try:
        p_path = Path(task["plan_path"])
        if p_path.exists():
            p_path.write_text(_render_plan_markdown(task), encoding="utf-8")
    except Exception:
        pass


def _finalize_task(task_id: str, ok: bool, output: str) -> None:
    """Fecha a tarefa com status real (completed/failed), grava o plano e emite HUD."""
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        if not task:
            return
        task["output_tail"] = str(output or "")[:2000]
        task["end_time"] = time.time()
        if ok:
            for item in task["tasks"]:
                item["completed"] = True
            task["completed_tasks"] = task["total_tasks"]
            task["status"] = "completed"
        else:
            task["status"] = "failed"
        _write_plan_file(task)
        _notify_hud(task)


def _default_codex_worker(task_id: str, plan: Dict[str, Any]) -> None:
    """Worker real: delega a tarefa ao Codex pela ponte MCP e reporta o status real.

    Nunca simula sucesso. Se o Codex/MCP não estiver configurado, marca a tarefa
    como failed com uma mensagem clara (sem inventar conclusão).
    """
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        project_dir = str((task or {}).get("project_dir", "") or "")

    goal = str(plan.get("goal", "") or "")
    output = ""
    ok = False
    runtime = None
    try:
        from mcp_runtime import MCPRuntime

        runtime = MCPRuntime()
        tools = runtime.list_tools()
        run_tool = next(
            (t.get("name") for t in tools if str(t.get("name", "")).endswith(_CODEX_RUN_SUFFIX)),
            None,
        )
        if not run_tool:
            _finalize_task(
                task_id,
                False,
                "Nenhuma ponte Codex MCP ativa foi encontrada. Instale o Codex e "
                "registre a ponte (tools/codex-bridge) para delegar tarefas reais.",
            )
            return

        prefix = run_tool.rsplit("::", 1)[0]
        check_candidate = f"{prefix}{_CODEX_CHECK_SUFFIX}"
        check_tool = check_candidate if any(
            str(t.get("name", "")) == check_candidate for t in tools
        ) else None

        result = runtime.call_tool(
            run_tool,
            {"task_prompt": goal, "chat_target": "new", "working_dir": project_dir},
        )
        payload = _decode_codex_result(result)
        if not payload.get("ok"):
            _finalize_task(
                task_id, False,
                str(payload.get("error") or payload.get("output") or "O Codex recusou ou não concluiu a tarefa."),
            )
            return

        status = str(payload.get("status") or "")
        output = str(payload.get("output") or "")
        codex_task_id = payload.get("task_id")

        attempts = 0
        while (
            status == "in_progress"
            and check_tool
            and codex_task_id
            and attempts < _CODEX_POLL_ATTEMPTS
        ):
            time.sleep(_CODEX_POLL_INTERVAL)
            attempts += 1
            poll = runtime.call_tool(check_tool, {"task_id": codex_task_id})
            poll = _decode_codex_result(poll)
            status = str(poll.get("status") or status)
            if poll.get("output"):
                output = str(poll.get("output"))
            if status in ("completed", "failed", "error"):
                break

        if status == "completed":
            ok = True
        elif status in ("failed", "error"):
            ok = False
        else:
            ok = False
            output = (
                output
                + "\n\n[Tempo limite de acompanhamento excedido; "
                + f"verifique o Codex pelo task_id {codex_task_id}.]"
            ).strip()
    except Exception as exc:
        output = f"Falha ao iniciar o subagente Codex: {type(exc).__name__}."
    finally:
        if runtime is not None:
            try:
                runtime.close()
            except Exception:
                pass

    _finalize_task(task_id, ok, output)


def _decode_codex_result(result: Any) -> Dict[str, Any]:
    """Extrai o JSON da ponte Codex de dentro do envelope MCP (content[].text)."""
    if not isinstance(result, dict):
        return {}
    if not result.get("ok") or "status" in result:
        return result
    for item in result.get("content") or []:
        try:
            parsed = json.loads(item.get("text") or "")
        except (AttributeError, TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and ("status" in parsed or "ok" in parsed):
            return parsed
    return {"ok": False, "error": "Resposta do Codex sem status reconhecível."}


def advance_task_progress(task_id: str, step_index: int) -> None:
    """Marca uma fase do plano como concluída e atualiza o arquivo de especificação."""
    with _tasks_lock:
        task = _subagent_tasks.get(task_id)
        if not task:
            return

        if 0 <= step_index < len(task["tasks"]):
            task["tasks"][step_index]["completed"] = True
            task["completed_tasks"] = sum(1 for t in task["tasks"] if t["completed"])
            _write_plan_file(task)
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
