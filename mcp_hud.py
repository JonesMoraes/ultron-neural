"""Formata dados MCP para os cartões do HUD sem executar ferramentas."""

import json
import os
import re
from typing import Any


def _format_mcp_hud_prompt(tool_name: str, arguments: dict[str, Any]) -> str:
    if not isinstance(arguments, dict):
        return tool_name
    for key in ("task_prompt", "prompt", "query", "message", "instruction", "task_id"):
        val = str(arguments.get(key) or "").strip()
        if val:
            return val[:500]
    labels = {
        "codex_status": "Verificar status e conexão com o ChatGPT / OpenAI Codex",
        "codex_list_conversations": "Listar conversas recentes no ChatGPT / OpenAI Codex",
        "codex_doctor": "Executar diagnóstico oficial do Codex CLI",
    }
    if tool_name in labels:
        return labels[tool_name]
    return tool_name


def _normalize_mcp_hud_images(raw_images: Any, fallback_text: str = "") -> list[dict[str, str]]:
    """Normaliza caminhos locais de imagens geradas pelo Codex em URLs seguras /api/mcp/image para o HUD."""
    import urllib.parse
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []
    if isinstance(raw_images, list):
        for entry in raw_images:
            if isinstance(entry, dict):
                candidates.append(entry)
            elif isinstance(entry, str) and entry.strip():
                candidates.append({"path": entry.strip()})
    if fallback_text:
        for match in re.finditer(
            r"(?:file:///|[A-Za-z]:[\\/])[^\r\n\"'`<>|*?]+?\.(?:png|jpg|jpeg|webp|gif)",
            str(fallback_text),
            flags=re.IGNORECASE,
        ):
            candidates.append({"path": match.group(0)})

    for item in candidates:
        raw_path = str(item.get("path") or "").strip().strip("\"'`()[]<>")
        if raw_path.startswith("file:///"):
            raw_path = urllib.parse.unquote(raw_path[len("file:///"):])
            if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
                raw_path = raw_path[1:]
        elif raw_path.startswith("file://"):
            raw_path = urllib.parse.unquote(raw_path[len("file://"):])
        if raw_path.startswith("\\\\?\\"):
            raw_path = raw_path[4:]
        raw_path = raw_path.replace("/", os.sep)
        if not raw_path:
            continue
        ext = os.path.splitext(raw_path)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            continue
        if not os.path.isfile(raw_path):
            continue
        abs_p = os.path.abspath(raw_path)
        norm_p = os.path.normcase(abs_p)
        if norm_p in seen:
            continue
        seen.add(norm_p)
        filename = str(item.get("filename") or os.path.basename(abs_p)).strip()
        revised_prompt = str(item.get("revised_prompt") or item.get("prompt") or "").strip()[:500]
        url = f"/api/mcp/image?path={urllib.parse.quote(abs_p, safe='')}"
        items.append({
            "url": url,
            "path": abs_p,
            "filename": filename,
            "revised_prompt": revised_prompt,
        })
    return items[:8]


def _extract_mcp_hud_response(tool_name: str, result: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Converte o retorno bruto do MCPRuntime em (status, resposta_legível, metadados)."""
    if not isinstance(result, dict):
        return "error", "Resposta inesperada do servidor MCP.", {}
    if not result.get("ok"):
        return "error", str(result.get("error") or "Falha na comunicação com o servidor MCP."), {}

    text_chunks: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("text"):
            text_chunks.append(str(item["text"]))
    raw_text = "\n".join(text_chunks).strip()
    if not raw_text:
        return "completed", "Comando executado com sucesso sem saída textual adicional.", {}

    try:
        parsed = json.loads(raw_text)
    except Exception:
        return "completed", raw_text[:2800], {"images": _normalize_mcp_hud_images([], raw_text)}

    if not isinstance(parsed, dict):
        return "completed", raw_text[:2800], {}

    meta: dict[str, Any] = {
        "task_id": str(parsed.get("task_id") or "").strip(),
        "chat_title": str(parsed.get("chat_title") or parsed.get("title") or "").strip(),
        "version": str(parsed.get("version") or "").strip(),
        "images": _normalize_mcp_hud_images(parsed.get("images"), str(parsed.get("output") or "")),
    }

    if parsed.get("installed") is False or parsed.get("ok") is False:
        return "error", str(parsed.get("error") or parsed.get("output") or raw_text)[:2800], meta

    raw_status = str(parsed.get("status") or "").strip().lower()
    if raw_status == "in_progress":
        return "in_progress", str(parsed.get("output") or "Processando no ChatGPT / OpenAI Codex..."), meta
    if raw_status in ("failed", "error"):
        return "error", str(parsed.get("output") or parsed.get("error") or "Falha durante a execução."), meta

    if parsed.get("output"):
        return "completed", str(parsed["output"])[:3200], meta
    if isinstance(parsed.get("messages_structured"), list):
        clean_msgs = [
            {"role": str(m.get("role") or "assistant"), "text": str(m.get("text") or "").strip()}
            for m in parsed["messages_structured"]
            if isinstance(m, dict) and str(m.get("text") or "").strip()
        ][-10:]
        meta["messages"] = clean_msgs
        summary_lines = [f"{m['role'].upper()}: {m['text'][:300]}" for m in clean_msgs]
        return "completed", ("\n\n".join(summary_lines) if summary_lines else "Conversa sem mensagens recentes.")[:3200], meta
    if isinstance(parsed.get("recent_messages"), list):
        lines = [str(m) for m in parsed["recent_messages"] if str(m).strip()]
        return "completed", ("\n\n".join(lines) if lines else "Conversa sem mensagens recentes.")[:3200], meta
    if isinstance(parsed.get("conversations"), list):
        convs = [c for c in parsed["conversations"][:15] if isinstance(c, dict)]
        meta["conversations"] = [
            {
                "id": str(c.get("id") or ""),
                "title": str(c.get("title") or "Sem título"),
                "updated_label": str(c.get("updated_label") or ""),
            }
            for c in convs
        ]
        lines = [f"• {c.get('title', 'Sem título')}" for c in convs]
        return "completed", ("\n".join(lines) if lines else "Nenhuma conversa encontrada no Codex.")[:2800], meta
    if parsed.get("summary"):
        return "completed", str(parsed["summary"])[:2800], meta
    if parsed.get("installed") is True:
        ver = parsed.get("version") or "instalado"
        db_txt = "Banco Desktop conectado" if parsed.get("desktop_db_available") else "Modo CLI ativo"
        return "completed", f"ChatGPT / OpenAI Codex pronto ({ver}) • {db_txt}.", meta

    return "completed", raw_text[:2800], meta
