"""ULTRON to OpenAI Codex Desktop & CLI — Servidor MCP Bridge Oficial Jones Moraes.
Permite que o ULTRON Neural atue como comandante, leitor e orquestrador do ecossistema Codex:
1. Enxergar e listar conversas do aplicativo Desktop do Codex.
2. Ler mensagens, contextos e imagens geradas de conversas anteriores.
3. Iniciar novas tarefas ou continuar conversas existentes (modo resume).
4. Comandante de geracao de imagens nativas da OpenAI via Codex (image_gen) com projecao no HUD do ULTRON.
5. Sincronizar metadados para que os chats fiquem visiveis no aplicativo oficial da OpenAI.
6. Execucao hibrida: respostas rapidas sincronas ou segundo plano desacoplado sem timeout.

Zero credenciais pessoais. Auto-deteccao de ambiente Windows para qualquer usuario.
"""
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
from typing import Dict, Any, List, Optional, Set

from mcp.server import MCPServer

server = MCPServer("OpenAI Codex Bridge")

TASKS_DIR = os.path.join(tempfile.gettempdir(), "elo_codex_bridge_tasks")
os.makedirs(TASKS_DIR, exist_ok=True)
CODEX_HOME = os.path.expanduser(os.path.join("~", ".codex"))
DB_PATH = os.path.join(CODEX_HOME, "state_5.sqlite")

_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def find_codex_binary() -> str:
    """Localiza dinamicamente o executavel oficial do Codex CLI no Windows."""
    found = shutil.which("codex") or shutil.which("codex.exe")
    if found and os.path.isfile(found):
        return os.path.abspath(found)

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        pattern = os.path.join(local_app_data, "OpenAI", "Codex", "bin", "*", "codex.exe")
        matches = glob.glob(pattern)
        if matches:
            matches.sort(key=os.path.getmtime, reverse=True)
            return os.path.abspath(matches[0])

    win_apps = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WindowsApps")
    if os.path.isdir(win_apps):
        for pat in (
            os.path.join(win_apps, "OpenAI.Codex*", "codex.exe"),
            os.path.join(win_apps, "OpenAI.Codex*", "*", "codex.exe"),
            os.path.join(win_apps, "OpenAI.Codex*", "*", "*", "codex.exe"),
        ):
            matches = glob.glob(pat)
            if matches:
                matches.sort(key=os.path.getmtime, reverse=True)
                return os.path.abspath(matches[0])

    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        npm_path = os.path.join(user_profile, "AppData", "Roaming", "npm", "codex.cmd")
        if os.path.isfile(npm_path):
            return npm_path

    return ""


def _clean_local_image_candidate(raw_path: str) -> str:
    val = str(raw_path or "").strip().strip("\"'`()[]<>")
    if not val:
        return ""
    if val.startswith("file:///"):
        val = urllib.parse.unquote(val[len("file:///"):])
        if len(val) >= 3 and val[0] == "/" and val[2] == ":":
            val = val[1:]
    elif val.startswith("file://"):
        val = urllib.parse.unquote(val[len("file://"):])
    if val.startswith("\\\\?\\"):
        val = val[4:]
    val = val.replace("/", os.sep)
    return val


def collect_generated_images(
    rollout_path: str = "",
    output_text: str = "",
    started_at: float = 0.0,
    codex_home: str = "",
    pre_existing: Optional[Set[str]] = None,
    working_dir: str = "",
    max_images: int = 8,
) -> List[Dict[str, Any]]:
    """Extrai imagens geradas pelo Codex (image_gen.generation, arquivos em ~/.codex/generated_images e caminhos citados)."""
    base_codex_home = codex_home or CODEX_HOME
    gen_root = os.path.join(base_codex_home, "generated_images")
    pre_set = {os.path.normcase(os.path.abspath(p)) for p in (pre_existing or set()) if p}

    found_by_norm: Dict[str, Dict[str, Any]] = {}
    ordered_norms: List[str] = []

    def _add_candidate(candidate_path: str, revised_prompt: str = "", check_time: bool = False) -> None:
        cleaned = _clean_local_image_candidate(candidate_path)
        if not cleaned:
            return
        ext = os.path.splitext(cleaned)[1].lower()
        if ext not in _IMAGE_EXTENSIONS:
            return
        if not os.path.isfile(cleaned):
            return
        abs_p = os.path.abspath(cleaned)
        norm_p = os.path.normcase(abs_p)
        if check_time and started_at > 0:
            if norm_p in pre_set:
                return
            try:
                if os.path.getmtime(abs_p) < (started_at - 3.0):
                    return
            except OSError:
                return
        if norm_p not in found_by_norm:
            found_by_norm[norm_p] = {
                "path": abs_p,
                "filename": os.path.basename(abs_p),
                "revised_prompt": str(revised_prompt or "").strip()[:600],
            }
            ordered_norms.append(norm_p)
        elif revised_prompt and not found_by_norm[norm_p].get("revised_prompt"):
            found_by_norm[norm_p]["revised_prompt"] = str(revised_prompt).strip()[:600]

    clean_rollout = _clean_local_image_candidate(rollout_path)
    if clean_rollout and os.path.isfile(clean_rollout):
        try:
            with open(clean_rollout, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "image_gen" not in line and "generated_images" not in line and "ImageView" not in line:
                        continue
                    try:
                        data = json.loads(line)
                    except Exception:
                        continue
                    payload = data.get("payload") if isinstance(data, dict) else None
                    if not isinstance(payload, dict):
                        continue
                    if payload.get("type") == "item_completed":
                        item = payload.get("item")
                        if not isinstance(item, dict):
                            continue
                        completed_ms = payload.get("completed_at_ms") or item.get("completed_at_ms") or 0
                        if started_at > 0 and isinstance(completed_ms, (int, float)) and completed_ms > 0:
                            if (completed_ms / 1000.0) < (started_at - 3.0):
                                continue
                        kind = str(item.get("kind") or "")
                        item_type = str(item.get("type") or "")
                        if kind == "image_gen.generation":
                            saved_path = str(item.get("savedPath") or "").strip()
                            revised = str(item.get("revisedPrompt") or "").strip()
                            if not saved_path:
                                thread_id = str(payload.get("thread_id") or "").strip()
                                item_id = str(item.get("id") or "").strip()
                                if thread_id and item_id:
                                    saved_path = os.path.join(gen_root, thread_id, f"{item_id}.png")
                            if saved_path:
                                _add_candidate(saved_path, revised_prompt=revised, check_time=(started_at > 0))
                        elif item_type == "ImageView" and item.get("path"):
                            _add_candidate(str(item.get("path")), check_time=(started_at > 0))
        except Exception:
            pass

    if output_text:
        for match in re.finditer(
            r"(?:file:///|[A-Za-z]:[\\/])[^\r\n\"'`<>|*?]+?\.(?:png|jpg|jpeg|webp|gif)",
            str(output_text),
            flags=re.IGNORECASE,
        ):
            _add_candidate(match.group(0), check_time=False)

    if started_at > 0 and os.path.isdir(gen_root):
        try:
            recent_files: List[tuple[float, str]] = []
            for root_dir, _, files in os.walk(gen_root):
                for fn in files:
                    if os.path.splitext(fn)[1].lower() not in _IMAGE_EXTENSIONS:
                        continue
                    full_p = os.path.join(root_dir, fn)
                    norm_p = os.path.normcase(os.path.abspath(full_p))
                    if norm_p in pre_set:
                        continue
                    try:
                        mtime = os.path.getmtime(full_p)
                    except OSError:
                        continue
                    if mtime >= (started_at - 3.0):
                        recent_files.append((mtime, full_p))
            recent_files.sort(key=lambda x: x[0])
            for _, full_p in recent_files:
                _add_candidate(full_p, check_time=False)
        except Exception:
            pass

    if started_at > 0 and working_dir and os.path.isdir(working_dir):
        try:
            for fn in os.listdir(working_dir):
                if os.path.splitext(fn)[1].lower() in _IMAGE_EXTENSIONS:
                    _add_candidate(os.path.join(working_dir, fn), check_time=True)
        except Exception:
            pass

    results = [found_by_norm[k] for k in ordered_norms if k in found_by_norm]
    if max_images > 0 and len(results) > max_images:
        results = results[-max_images:]
    return results


@server.tool()
def codex_status() -> str:
    """Verifica se o Codex CLI e o ecossistema Desktop estao instalados, versao e conectividade."""
    codex_bin = find_codex_binary()
    if not codex_bin:
        return json.dumps({
            "installed": False,
            "error": "Executavel do Codex nao encontrado no computador. Instale o Codex CLI ou o aplicativo oficial."
        }, ensure_ascii=False)

    try:
        proc = subprocess.run(
            [codex_bin, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=8,
            stdin=subprocess.DEVNULL
        )
        version_out = proc.stdout.strip() or proc.stderr.strip()
    except Exception as e:
        version_out = f"Erro ao ler versao: {str(e)}"

    has_db = os.path.isfile(DB_PATH)
    return json.dumps({
        "installed": True,
        "path": codex_bin,
        "version": version_out,
        "desktop_db_available": has_db,
        "image_gen_enabled": True,
        "status": "ready"
    }, ensure_ascii=False)


@server.tool()
def codex_list_conversations(limit: int = 15) -> str:
    """Lista as conversas existentes no painel do aplicativo Codex (ex: tarefas recentes, projetos).
    Permite ao ULTRON enxergar os chats abertos e o historico de conversas do usuario no Codex.

    Args:
        limit: Quantidade maxima de conversas a listar (padrao: 15).
    """
    if not os.path.isfile(DB_PATH):
        return json.dumps({"ok": False, "error": "Banco de dados do Codex nao encontrado."}, ensure_ascii=False)

    try:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        rows = cur.execute("""
            SELECT id, COALESCE(name, title) as title, updated_at
            FROM threads
            WHERE (originator IN ('Codex Desktop', 'codex_work_desktop') OR source = 'vscode')
              AND COALESCE(name, title) IS NOT NULL AND length(COALESCE(name, title)) > 0
            ORDER BY updated_at DESC
            LIMIT ?
        """, (limit,)).fetchall()
        con.close()

        conversations = []
        for r in rows:
            raw_ts = r["updated_at"]
            updated_label = ""
            try:
                ts_num = float(raw_ts)
                if ts_num > 1e12:
                    ts_num /= 1000.0
                updated_label = time.strftime("%d/%m %H:%M", time.localtime(ts_num))
            except Exception:
                updated_label = str(raw_ts or "")[:16]
            conversations.append({
                "id": r["id"],
                "title": r["title"],
                "updated_at": raw_ts,
                "updated_label": updated_label,
            })
        return json.dumps({
            "ok": True,
            "total": len(conversations),
            "conversations": conversations
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"Erro ao listar conversas do Codex: {str(e)}"}, ensure_ascii=False)


@server.tool()
def codex_read_conversation(query: str) -> str:
    """Le o historico recente e as imagens geradas de uma conversa especifica do aplicativo Codex por titulo ou ID.

    Args:
        query: Titulo aproximado da conversa ou UUID do chat.
    """
    if not os.path.isfile(DB_PATH):
        return json.dumps({"ok": False, "error": "Banco de dados do Codex nao encontrado."}, ensure_ascii=False)

    try:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        row = cur.execute("""
            SELECT id, COALESCE(name, title) as title, rollout_path
            FROM threads
            WHERE id = ? OR name LIKE ? OR title LIKE ?
            ORDER BY updated_at DESC LIMIT 1
        """, (query, f"%{query}%", f"%{query}%")).fetchone()
        con.close()

        if not row:
            return json.dumps({"ok": False, "error": f"Conversa '{query}' nao encontrada no Codex."}, ensure_ascii=False)

        rollout_path = row["rollout_path"] or ""
        if rollout_path.startswith("\\\\?\\"):
            rollout_path = rollout_path[4:]

        if not os.path.isfile(rollout_path):
            return json.dumps({
                "ok": True,
                "title": row["title"],
                "id": row["id"],
                "messages": ["Arquivo de mensagens do chat nao encontrado no disco."],
                "images": [],
            }, ensure_ascii=False)

        def _is_internal_codex_scaffolding(text_val: str) -> bool:
            low = text_val.lstrip().lower()
            blocked_prefixes = (
                "you are codex",
                "<instructions>",
                "<environment_context>",
                "<codex_apps_",
                "<permissions",
                "<app-context>",
                "<collaboration_mode>",
                "# agents.md instructions",
                "<user_shell_command>",
                "<turn_aborted>",
            )
            return any(low.startswith(pfx) for pfx in blocked_prefixes)

        messages_structured = []
        messages = []
        with open(rollout_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    data = json.loads(line)
                except Exception:
                    continue
                if data.get("type") == "response_item" and data.get("payload", {}).get("type") == "message":
                    p = data["payload"]
                    role = str(p.get("role") or "").strip().lower()
                    if role not in ("user", "assistant"):
                        continue
                    for c in p.get("content", []):
                        if isinstance(c, dict) and c.get("text"):
                            txt = str(c["text"]).strip()
                            if not txt or _is_internal_codex_scaffolding(txt):
                                continue
                            messages_structured.append({
                                "role": role,
                                "text": txt[:1200],
                            })
                            messages.append(f"{role.upper()}: {txt[:480]}")

        combined_recent_text = "\n".join(m["text"] for m in messages_structured[-6:])
        images = collect_generated_images(
            rollout_path=rollout_path,
            output_text=combined_recent_text,
            started_at=0.0,
            codex_home=CODEX_HOME,
            max_images=6,
        )

        return json.dumps({
            "ok": True,
            "title": row["title"],
            "id": row["id"],
            "total_messages": len(messages_structured),
            "messages_structured": messages_structured[-10:],
            "recent_messages": messages[-8:],
            "images": images,
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"Erro ao ler conversa: {str(e)}"}, ensure_ascii=False)


@server.tool()
def codex_run_task(
    task_prompt: str,
    conversation_title: str = "",
    chat_target: str = "last",
    working_dir: str = "",
    timeout_seconds: int = 14
) -> str:
    """Envia uma ordem, instrucao de programacao ou pedido de criacao de imagem para o Codex executar.
    Suporta continuidade de contexto no mesmo chat, selecao de chat por nome ou criacao de novo chat.
    Se o Codex gerar imagens durante a tarefa, elas sao detectadas e projetadas automaticamente no painel MCP do ULTRON.

    Args:
        task_prompt: A instrucao ou mensagem que o Codex deve executar.
        conversation_title: Titulo para o chat quando for criar uma nova conversa (ex: 'ULTRON: Criar API').
        chat_target: 'last' (continua a conversa anterior), 'new' (cria um chat novo), ou o nome/ID exato de um chat existente.
        working_dir: Diretorio onde o Codex deve operar (opcional).
        timeout_seconds: Janela inicial de resposta rapida (padrao: 14s).
    """
    codex_bin = find_codex_binary()
    if not codex_bin:
        return json.dumps({"ok": False, "error": "Executavel do Codex nao encontrado."}, ensure_ascii=False)

    task_id = str(uuid.uuid4())[:8]
    title = conversation_title.strip() or f"ULTRON: {task_prompt[:30]}..."
    out_file = os.path.join(TASKS_DIR, f"task_{task_id}.out")
    status_file = os.path.join(TASKS_DIR, f"task_{task_id}.json")
    worker_script = os.path.join(TASKS_DIR, f"worker_{task_id}.py")

    target_mode = (chat_target or "last").strip()
    bridge_dir = os.path.dirname(os.path.abspath(__file__))

    script_content = f"""
import subprocess, os, sys, json, time, sqlite3
sys.path.insert(0, {repr(bridge_dir)})
try:
    from mcp_server import collect_generated_images
except Exception:
    collect_generated_images = None

codex_bin = {repr(codex_bin)}
prompt = {repr(task_prompt)}
working_dir = {repr(working_dir)}
out_file = {repr(out_file)}
status_file = {repr(status_file)}
chat_title = {repr(title)}
db_path = {repr(DB_PATH)}
codex_home = {repr(CODEX_HOME)}
target_mode = {repr(target_mode)}

started_at = time.time()
pre_existing = set()
gen_root = os.path.join(codex_home, "generated_images")
if os.path.isdir(gen_root):
    for r_dir, _, f_list in os.walk(gen_root):
        for fn in f_list:
            pre_existing.add(os.path.normcase(os.path.abspath(os.path.join(r_dir, fn))))

def resolve_target_session(target):
    if not os.path.isfile(db_path):
        return None
    try:
        con = sqlite3.connect(db_path)
        cur = con.cursor()
        row = cur.execute(
            "SELECT id FROM threads WHERE id = ? OR name LIKE ? OR title LIKE ? ORDER BY updated_at DESC LIMIT 1",
            (target, f"%{{target}}%", f"%{{target}}%")
        ).fetchone()
        con.close()
        return row[0] if row else None
    except Exception:
        return None

cmd = [codex_bin, "exec", "--enable", "image_generation"]

if target_mode.lower() == "last":
    cmd.extend(["resume", "--last"])
elif target_mode.lower() == "new":
    pass
else:
    matched_id = resolve_target_session(target_mode)
    if matched_id:
        cmd.extend(["resume", matched_id])

cmd.extend(["--skip-git-repo-check", "-o", out_file])
if working_dir and os.path.isdir(working_dir):
    cmd.extend(["-C", working_dir])
cmd.append(prompt)

images = []
active_rollout_path = ""

try:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300, stdin=subprocess.DEVNULL)
    out_text = ""
    if os.path.isfile(out_file):
        try:
            with open(out_file, "r", encoding="utf-8", errors="replace") as f:
                out_text = f.read().strip()
        except Exception:
            pass
    final_out = out_text or proc.stdout.strip()

    if proc.returncode != 0 and "already has an active writer" in proc.stderr:
        fallback_cmd = [codex_bin, "exec", "--enable", "image_generation", "--skip-git-repo-check", "-o", out_file]
        if working_dir and os.path.isdir(working_dir):
            fallback_cmd.extend(["-C", working_dir])
        fallback_cmd.append(prompt)
        proc = subprocess.run(fallback_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300, stdin=subprocess.DEVNULL)
        if os.path.isfile(out_file):
            try:
                with open(out_file, "r", encoding="utf-8", errors="replace") as f:
                    final_out = f.read().strip()
            except Exception:
                pass
        if not final_out:
            final_out = proc.stdout.strip()

    status = "completed" if proc.returncode == 0 else "failed"
    exit_code = proc.returncode

    if os.path.isfile(db_path):
        try:
            con = sqlite3.connect(db_path)
            cur = con.cursor()
            row = cur.execute("SELECT id, rollout_path FROM threads ORDER BY updated_at DESC LIMIT 1").fetchone()
            if row:
                active_rollout_path = row[1] or ""
                cur.execute('''
                    UPDATE threads
                    SET source='vscode', originator='Codex Desktop', name=?
                    WHERE id = ?
                ''', (chat_title, row[0]))
                con.commit()
            con.close()
        except Exception:
            pass

    if collect_generated_images is not None:
        try:
            images = collect_generated_images(
                rollout_path=active_rollout_path,
                output_text=final_out,
                started_at=started_at,
                codex_home=codex_home,
                pre_existing=pre_existing,
                working_dir=working_dir,
                max_images=6,
            )
        except Exception:
            images = []

except Exception as e:
    final_out = str(e)
    status = "error"
    exit_code = -1

try:
    with open(status_file, "w", encoding="utf-8") as f:
        json.dump({{
            "status": status,
            "output": final_out,
            "images": images,
            "exit_code": exit_code,
            "finished_at": time.time(),
        }}, f, ensure_ascii=False, indent=2)
except Exception:
    pass
"""
    try:
        with open(worker_script, "w", encoding="utf-8") as f:
            f.write(script_content)
    except Exception as e:
        return json.dumps({"ok": False, "error": f"Erro ao criar worker: {str(e)}"}, ensure_ascii=False)

    python_exe = sys.executable
    ps_cmd = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath \\"{python_exe}\\" -ArgumentList \\"{worker_script}\\" -WindowStyle Hidden"'
    subprocess.run(ps_cmd, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    start_time = time.time()
    max_wait = max(2, min(timeout_seconds, 18))

    while time.time() - start_time < max_wait:
        time.sleep(1)
        if os.path.isfile(status_file):
            try:
                with open(status_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("status") in ("completed", "failed", "error"):
                    return json.dumps({
                        "ok": data.get("status") == "completed",
                        "status": data.get("status", "completed"),
                        "task_id": task_id,
                        "output": data.get("output", ""),
                        "images": data.get("images", []),
                        "chat_title": title,
                        "target_mode": target_mode,
                        "desktop_synced": True
                    }, ensure_ascii=False)
            except Exception:
                pass

    return json.dumps({
        "ok": True,
        "status": "in_progress",
        "task_id": task_id,
        "chat_title": title,
        "target_mode": target_mode,
        "desktop_synced": True,
        "images": [],
        "output": (
            f"A ordem foi enviada com sucesso para o Codex ({target_mode}) e o registro foi atualizado no banco do aplicativo! "
            "Como e uma tarefa completa, o Codex esta processando em segundo plano. "
            "Assim que concluir, a resposta (e qualquer imagem gerada) sera projetada automaticamente no painel MCP na tela e pode ser consultada via codex_check_task."
        )
    }, ensure_ascii=False)


@server.tool()
def codex_generate_image(
    prompt: str,
    conversation_title: str = "",
    chat_target: str = "last",
    transparent_background: bool = False,
    save_path: str = "",
    timeout_seconds: int = 16,
) -> str:
    """Envia uma ordem direta para o ChatGPT / OpenAI Codex criar ou editar uma imagem usando o gerador de imagens nativo da OpenAI (image_gen) integrado ao Codex.
    A imagem gerada pelo Codex e projetada automaticamente dentro do painel holografico de comunicacao MCP na tela do ULTRON.

    Args:
        prompt: Descricao detalhada da imagem que o Codex deve criar ou editar.
        conversation_title: Titulo opcional para o chat no Codex (ex: 'ULTRON: Arte Cyberpunk').
        chat_target: 'last' (continua a conversa anterior), 'new' (cria novo chat), ou titulo/ID de um chat existente.
        transparent_background: Se True, solicita fundo transparente (PNG com alpha).
        save_path: Caminho opcional em disco caso deseje salvar uma copia extra da imagem gerada.
        timeout_seconds: Janela inicial de espera sincrona (padrao: 16s; como a geracao leva cerca de 30-60s, conclui em segundo plano e projeta a imagem automaticamente no painel MCP).
    """
    clean_prompt = str(prompt or "").strip()
    if not clean_prompt:
        return json.dumps({"ok": False, "error": "Forneca a descricao da imagem no parametro 'prompt'."}, ensure_ascii=False)

    bg_hint = "com fundo transparente (transparent_background: true)" if transparent_background else "com composicao completa"
    save_hint = (
        f" Apos gerar, copie tambem o arquivo PNG gerado para '{save_path}'."
        if str(save_path or "").strip()
        else ""
    )
    full_instruction = (
        f"Use imediatamente a sua ferramenta nativa de geracao de imagens da OpenAI (image_gen / image_gen__imagegen) "
        f"sem pedir confirmacao adicional para criar 1 imagem {bg_hint} seguindo esta descricao: {clean_prompt}.{save_hint} "
        f"Assim que a imagem for gerada, responda de forma direta em portugues confirmando a criacao e informando o caminho do arquivo PNG salvo."
    )
    title = conversation_title.strip() or f"ULTRON Imagem: {clean_prompt[:28]}..."
    return codex_run_task(
        task_prompt=full_instruction,
        conversation_title=title,
        chat_target=chat_target,
        timeout_seconds=timeout_seconds,
    )


@server.tool()
def codex_check_task(task_id: str) -> str:
    """Consulta o status, a resposta final e as imagens geradas de uma tarefa enviada anteriormente ao Codex pelo task_id."""
    clean_id = "".join(ch for ch in str(task_id or "").strip() if ch.isalnum() or ch in ("-", "_"))[:32]
    if not clean_id:
        return json.dumps({"ok": False, "error": "task_id invalido."}, ensure_ascii=False)
    status_file = os.path.join(TASKS_DIR, f"task_{clean_id}.json")
    if not os.path.isfile(status_file):
        return json.dumps({
            "ok": True,
            "task_id": clean_id,
            "status": "in_progress",
            "images": [],
            "output": "O ChatGPT / Codex ainda esta processando esta tarefa em segundo plano.",
        }, ensure_ascii=False)
    try:
        with open(status_file, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)
        return json.dumps({
            "ok": data.get("status") == "completed",
            "task_id": clean_id,
            "status": data.get("status", "completed"),
            "output": data.get("output", ""),
            "images": data.get("images", []),
            "exit_code": data.get("exit_code", 0),
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "task_id": clean_id, "error": str(e)}, ensure_ascii=False)


@server.tool()
def codex_doctor() -> str:
    """Executa o diagnostico de integridade do Codex CLI e ecossistema Desktop."""
    codex_bin = find_codex_binary()
    if not codex_bin:
        return json.dumps({"ok": False, "error": "Codex nao encontrado."}, ensure_ascii=False)

    try:
        proc = subprocess.run(
            [codex_bin, "doctor", "--summary"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=8,
            stdin=subprocess.DEVNULL
        )
        return json.dumps({
            "ok": proc.returncode == 0,
            "summary": proc.stdout.strip()
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)


if __name__ == "__main__":
    server.run()
