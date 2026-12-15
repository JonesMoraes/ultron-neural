"""Execução MCP, encerramento do runtime e atualização dos cartões do HUD."""

import json
import threading
import time
from types import ModuleType


def mcp_list_tools() -> str:
    from mcp_runtime import MCPRuntime

    runtime = MCPRuntime()
    try:
        tools = runtime.list_tools()
        return json.dumps({"tools": tools, "errors": runtime.errors}, ensure_ascii=False)
    finally:
        runtime.close()


def watch_codex_background_task_for_hud(
    tools: ModuleType,
    *,
    task_id: str,
    server_id: str,
    server_label: str,
    tool_name: str,
    prompt_text: str,
    chat_title: str,
    agent_name: str,
) -> None:
    from mcp_runtime import mcp_process_dirs

    clean_id = "".join(ch for ch in str(task_id or "").strip() if ch.isalnum() or ch in ("-", "_"))[:32]
    if not clean_id or not tools._on_mcp_hud:
        return
    _, task_temp = mcp_process_dirs(server_id)
    status_file = task_temp / "elo_codex_bridge_tasks" / f"task_{clean_id}.json"

    def _poller() -> None:
        deadline = time.time() + 300.0
        while time.time() < deadline:
            time.sleep(1.5)
            if not status_file.is_file():
                continue
            try:
                data = json.loads(status_file.read_text(encoding="utf-8", errors="replace"))
                st = str(data.get("status") or "").lower()
                if st in ("completed", "failed", "error"):
                    out_txt = str(data.get("output") or "").strip()
                    norm_images = tools._normalize_mcp_hud_images(data.get("images"), out_txt)
                    if tools._on_mcp_hud:
                        tools._on_mcp_hud(
                            {
                                "type": "mcp_hud",
                                "server_id": server_id,
                                "server_label": server_label,
                                "tool": tool_name,
                                "status": "completed" if st == "completed" else "error",
                                "prompt": prompt_text,
                                "response": (out_txt or "Tarefa finalizada sem texto de retorno.")[:3200],
                                "chat_title": chat_title,
                                "task_id": clean_id,
                                "images": norm_images,
                                "agent": agent_name,
                            }
                        )
                    if tools._on_chat_broadcast:
                        try:
                            if st == "completed":
                                tools._on_chat_broadcast(f"{server_label} terminou a tarefa solicitada.")
                            else:
                                detail = (out_txt or "sem detalhes").replace("\n", " ")[:300]
                                tools._on_chat_broadcast(
                                    f"{server_label} n\u00e3o conseguiu concluir a tarefa: {detail}"
                                )
                        except Exception:
                            pass
                    return
            except Exception:
                continue

    # Mantém a persona (ELO/JINX) da conversa na thread do poller; sem isso o card e o aviso
    # de conclusão seriam entregues à persona padrão e sumiriam para quem usa a JINX.
    import contextvars

    poller_ctx = contextvars.copy_context()
    threading.Thread(
        target=poller_ctx.run, args=(_poller,), daemon=True, name=f"elo-codex-hud-{clean_id}"
    ).start()


def mcp_call_tool(tools: ModuleType, name: str, arguments_json: str = "{}") -> str:
    from mcp_runtime import MCPRuntime

    try:
        arguments = json.loads(arguments_json)
    except (ValueError, TypeError):
        return json.dumps({"ok": False, "error": "Argumentos MCP precisam ser um objeto JSON."})
    if not isinstance(arguments, dict):
        return json.dumps({"ok": False, "error": "Argumentos MCP precisam ser um objeto JSON."})

    server_id, tool_short = (
        name.split("::", 1) if isinstance(name, str) and "::" in name else (str(name or "mcp"), "")
    )
    is_codex = (
        "codex" in server_id.lower()
        or "chatgpt" in server_id.lower()
        or tool_short.lower().startswith("codex_")
    )
    server_label = "ChatGPT / OpenAI Codex" if is_codex else server_id
    prompt_preview = tools._format_mcp_hud_prompt(tool_short or name, arguments)
    agent_name = "ULTRON"
    try:
        import elo_memory
        import elo_config

        cfg = elo_config._read_config_json().get("app_settings", {})
        agent_name = str(
            cfg.get("jinx_name" if elo_memory.current_persona() == "jinx" else "agent_name") or agent_name
        )
    except Exception:
        pass

    if tools._on_mcp_hud:
        try:
            tools._on_mcp_hud(
                {
                    "type": "mcp_hud",
                    "server_id": server_id,
                    "server_label": server_label,
                    "tool": tool_short or name,
                    "status": "running",
                    "prompt": prompt_preview,
                    "response": f"Aguardando resposta de {server_label}...",
                    "chat_title": str(
                        arguments.get("conversation_title") or arguments.get("chat_target") or ""
                    ).strip(),
                    "agent": agent_name,
                }
            )
        except Exception:
            pass

    runtime = MCPRuntime(timeout=35 if is_codex else 20)
    try:
        result = runtime.call_tool(name, arguments)
    finally:
        runtime.close()

    if tools._on_mcp_hud:
        try:
            hud_status, hud_response, meta = tools._extract_mcp_hud_response(tool_short or name, result)
            tools._on_mcp_hud(
                {
                    "type": "mcp_hud",
                    "server_id": server_id,
                    "server_label": server_label,
                    "tool": tool_short or name,
                    "status": hud_status,
                    "prompt": prompt_preview,
                    "response": hud_response,
                    "chat_title": meta.get("chat_title")
                    or str(arguments.get("conversation_title") or "").strip(),
                    "task_id": meta.get("task_id", ""),
                    "version": meta.get("version", ""),
                    "messages": meta.get("messages", []),
                    "conversations": meta.get("conversations", []),
                    "images": meta.get("images", []),
                    "agent": agent_name,
                }
            )
            if is_codex and hud_status == "in_progress" and meta.get("task_id"):
                tools._watch_codex_background_task_for_hud(
                    task_id=meta["task_id"],
                    server_id=server_id,
                    server_label=server_label,
                    tool_name=tool_short or name,
                    prompt_text=prompt_preview,
                    chat_title=meta.get("chat_title", ""),
                    agent_name=agent_name,
                )
        except Exception:
            pass

    return json.dumps(result, ensure_ascii=False)
