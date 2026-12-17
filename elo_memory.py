"""
ULTRON Continuous Memory System (Estilo Servidor Agent - Nous Research)
Gerencia memória persistente de conversas, sincronização contínua com o Diário Neural,
recuperação contextual e compactação automática balanceada anti-alucinação.
"""

from __future__ import annotations

import datetime
import re
import uuid
from collections import deque
import json
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional

# Diretórios base de persistência
from commercial_paths import get_data_dir, persona_data_path
_active_persona = ContextVar('memory_persona', default='elo')
_locks = {}
_locks_guard = threading.Lock()
_operation = threading.local()


def current_persona() -> str:
    """Identity of the current conversation/task, including bound tool workers."""
    return _active_persona.get()


@contextmanager
def persona_scope(persona: str):
    """Isola a conversa por tarefa; nunca altera um estado global compartilhado."""
    if persona not in ('elo', 'jinx'):
        raise ValueError('Persona inválida: use elo ou jinx.')
    token = _active_persona.set(persona)
    try:
        yield
    finally:
        _active_persona.reset(token)


def _path(name: str) -> Path:
    base = getattr(_operation, 'base', None)
    if base is None:
        base = get_data_dir() / 'memory'
    root = persona_data_path(base, current_persona())
    return root / name if name else root


def compact_tool_docstring(doc: str) -> str:
    """Compacta docstrings verbosas de ferramentas sem perder resumo, parâmetros nem valores enum."""
    if not doc:
        return ""
    import inspect
    import re

    text = inspect.cleandoc(doc)
    text = re.split(r"\n\s*(?:Returns?|Retorno)\s*:\s*\n?", text, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    parts = re.split(r"\n\s*(?:Args?|Par[âa]metros?|Parameters?)\s*:\s*\n", text, maxsplit=1, flags=re.IGNORECASE)
    header = parts[0].strip()
    args_block = parts[1].strip() if len(parts) > 1 else ""

    header_lines = [ln.strip() for ln in header.splitlines() if ln.strip()]
    if args_block:
        summary = header_lines[0] if header_lines else ""
    else:
        summary = " ".join(header_lines[:3])
    summary = re.sub(r"\s*\((?:ex\.?:?|por exemplo:?)\s*[^)]{30,}\)", "", summary, flags=re.IGNORECASE)
    summary = re.sub(r"\s{2,}", " ", summary).strip()
    max_summary = 220 if args_block else 320
    if len(summary) > max_summary:
        summary = summary[: max_summary - 3].rsplit(" ", 1)[0].rstrip(",;:") + "."

    out_lines = [summary] if summary else []
    if args_block:
        out_lines.append("")
        out_lines.append("Args:")
        merged_args: list[str] = []
        for raw_ln in args_block.splitlines():
            s = raw_ln.strip()
            if not s:
                continue
            if re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*\s*(?:\([^)]+\))?\s*:", s):
                merged_args.append(s)
            elif merged_args:
                if s.startswith("- "):
                    merged_args[-1] += "; " + s[2:]
                else:
                    merged_args[-1] += " " + s
            else:
                merged_args.append(s)
        for arg_line in merged_args:
            cleaned = re.sub(r"\s*\((?:ex\.?:?|por exemplo:?)\s*[^)]{35,}\)", "", arg_line, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
            if len(cleaned) > 260:
                all_enums = re.findall(r"'[^']{1,32}'", cleaned)
                head = cleaned[:235].rsplit(" ", 1)[0].rstrip(",;:")
                missing_enums: list[str] = []
                seen: set[str] = set()
                for tok in all_enums:
                    if tok not in head and tok not in seen:
                        seen.add(tok)
                        missing_enums.append(tok)
                if missing_enums:
                    head += " | opções: " + ", ".join(missing_enums[:16])
                cleaned = head
            out_lines.append("    " + cleaned)
    return "\n".join(out_lines)


def bind_persona(func, persona: str):
    """Mantém o escopo mesmo quando o SDK chama ferramentas em outra thread."""
    if persona not in ('elo', 'jinx'):
        raise ValueError('Persona inválida: use elo ou jinx.')
    @wraps(func)
    def wrapped(*args, **kwargs):
        with persona_scope(persona):
            return func(*args, **kwargs)
    if wrapped.__doc__:
        wrapped.__doc__ = compact_tool_docstring(wrapped.__doc__)
    return wrapped


def _atomic_write_text(path: Path, text: str) -> None:
    """Grava em arquivo temporário único e troca de forma atômica, sem deixar lixo .tmp."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}-",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_file.write(text)
            tmp_file.flush()
            tmp_path = Path(tmp_file.name)
        # Um leitor pode manter o destino bloqueado por alguns ms no Windows.
        for attempt in range(4):
            try:
                os.replace(tmp_path, path)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.02 * (2 ** attempt))
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def _get_persona_lock() -> threading.RLock:
    key = str(_path(''))
    with _locks_guard:
        return _locks.setdefault(key, threading.RLock())


def _serialized(func):
    """Protege leitura/gravação concorrente da mesma persona neste processo."""
    @wraps(func)
    def wrapped(*args, **kwargs):
        # Nested reads and writes must use the same data directory as the lock.
        outermost = not hasattr(_operation, 'base')
        if outermost:
            _operation.base = get_data_dir() / 'memory'
        try:
            with _get_persona_lock():
                return func(*args, **kwargs)
        finally:
            if outermost:
                del _operation.base
    return wrapped

# Limite de compactação automática balanceado (evita compactar toda hora e evita acúmulo/alucinação):
# 48.000 caracteres (~12.600 tokens) ou 60 turnos com volume mínimo de 12.000 caracteres.
COMPACTION_THRESHOLD_CHARS = 48_000
COMPACTION_THRESHOLD_TOKENS = 12_600
COMPACTION_MAX_TURNS = 60
COMPACTION_MIN_CHARS_FOR_TURN_TRIGGER = 12_000
KEEP_RECENT_TURNS = 12
MAX_COMPACTED_SUMMARY_CHARS = 10_000
DIARY_DIGEST_MAX_CHARS = 3_200


def _cap_summary_text(text: str, max_chars: int = MAX_COMPACTED_SUMMARY_CHARS) -> str:
    """Garante teto rígido no resumo compactado para impedir crescimento infinito ou degradação de contexto."""
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return clean
    marker = "\n\n... [trechos antigos condensados para manter contexto limpo] ...\n\n"
    head_budget = min(1800, max_chars // 4)
    tail_budget = max(500, max_chars - head_budget - len(marker))
    return (clean[:head_budget].rstrip() + marker + clean[-tail_budget:].lstrip())[:max_chars]


def _get_synced_diary_digest(max_chars: int = DIARY_DIGEST_MAX_CHARS) -> str:
    """Obtém o resumo priorizado do Diário Neural da persona ativa sem vazar entre personas."""
    try:
        import elo_diary
        return elo_diary.build_diary_memory_digest(max_chars=max_chars)
    except Exception:
        return ""


@_serialized
def ensure_dirs() -> None:
    """Garante a existência de toda a estrutura de diretórios de memória."""
    _path('').mkdir(parents=True, exist_ok=True)
    _path('sessions').mkdir(parents=True, exist_ok=True)
    _path('archives').mkdir(parents=True, exist_ok=True)
    if not _path('stats.json').exists():
        _save_stats({
            "total_turns_recorded": 0,
            "total_compactions": 0,
            "current_context_chars": 0,
            "current_context_tokens": 0,
            "compaction_threshold_chars": COMPACTION_THRESHOLD_CHARS,
            "last_compaction": None,
            "created_at": datetime.datetime.now().isoformat(),
        })
    if not _path('compacted_summary.md').exists():
        initial_summary = "# Memória do usuário\n\nNenhum dado pessoal pré-carregado.\n"
        _atomic_write_text(_path('compacted_summary.md'), initial_summary)


@_serialized
def _load_stats() -> Dict[str, Any]:
    try:
        if _path('stats.json').exists():
            with open(_path('stats.json'), "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {
        "total_turns_recorded": 0,
        "total_compactions": 0,
        "current_context_chars": 0,
        "current_context_tokens": 0,
        "compaction_threshold_chars": COMPACTION_THRESHOLD_CHARS,
        "last_compaction": None,
    }


@_serialized
def _save_stats(stats: Dict[str, Any]) -> None:
    try:
        _atomic_write_text(_path('stats.json'), json.dumps(stats, indent=2, ensure_ascii=False))
    except Exception:
        pass


def estimate_tokens(text: str) -> int:
    """Estimativa de tokens para português/código (~3.8 caracteres por token)."""
    if not text:
        return 0
    return max(1, int(len(text) / 3.8))


@_serialized
def get_current_session_turns() -> List[Dict[str, Any]]:
    """Carrega os turnos da sessão ativa de memória."""
    ensure_dirs()
    session_file = _path('current_session.json')
    try:
        with open(session_file, "r", encoding="utf-8") as f:
            turns = json.load(f)
        if isinstance(turns, list):
            return turns
        raise ValueError('current_session.json não contém uma lista')
    except FileNotFoundError:
        return []
    except ValueError:
        # Preserva o arquivo ilegível para recuperação em vez de sobrescrevê-lo no próximo turno.
        try:
            os.replace(session_file, session_file.with_name('current_session.corrupt.json'))
        except Exception:
            pass
        return []


@_serialized
def _save_current_session_turns(turns: List[Dict[str, Any]]) -> None:
    ensure_dirs()
    _atomic_write_text(_path('current_session.json'), json.dumps(turns, indent=2, ensure_ascii=False))


@_serialized
def calculate_active_context_chars() -> int:
    """Calcula a contagem exata de caracteres do contexto ativo (resumo compactado + turnos recentes)."""
    ensure_dirs()
    summary_chars = 0
    if _path('compacted_summary.md').exists():
        try:
            summary_chars = len(_path('compacted_summary.md').read_text(encoding="utf-8"))
        except Exception:
            pass

    turns = get_current_session_turns()
    turns_chars = sum(len(str(t.get("content", "") or "")) for t in turns)
    return summary_chars + turns_chars


@_serialized
def calculate_active_context_tokens() -> int:
    """Calcula a contagem de tokens do contexto ativo (resumo compactado + turnos recentes)."""
    ensure_dirs()
    summary_tokens = 0
    if _path('compacted_summary.md').exists():
        try:
            summary_tokens = estimate_tokens(_path('compacted_summary.md').read_text(encoding="utf-8"))
        except Exception:
            pass

    turns = get_current_session_turns()
    turns_tokens = sum(estimate_tokens(t.get("content", "")) for t in turns)
    return summary_tokens + turns_tokens


@_serialized
def record_turn(role: str, content: str, tool_calls: Optional[List[Dict[str, Any]]] = None) -> None:
    """Registra um turno de mensagem de forma contínua no vault de memória."""
    turns = get_current_session_turns()
    timestamp = datetime.datetime.now().isoformat()
    tokens = estimate_tokens(content)

    turn_data = {
        "id": len(turns) + 1,
        "timestamp": timestamp,
        "role": role,
        "content": content,
        "chars": len(content or ""),
        "tokens": tokens,
    }
    if tool_calls:
        turn_data["tool_calls"] = tool_calls

    turns.append(turn_data)
    _save_current_session_turns(turns)

    # Atualiza estatísticas em passagem única (sem reler os arquivos do disco múltiplas vezes)
    summary_text = ""
    if _path('compacted_summary.md').exists():
        try:
            summary_text = _path('compacted_summary.md').read_text(encoding="utf-8")
        except Exception:
            summary_text = ""

    turns_chars = sum(len(str(t.get("content", "") or "")) for t in turns)
    turns_tokens = sum(estimate_tokens(t.get("content", "")) for t in turns)
    total_chars = len(summary_text) + turns_chars
    total_tokens = estimate_tokens(summary_text) + turns_tokens

    stats = _load_stats()
    stats["total_turns_recorded"] = stats.get("total_turns_recorded", 0) + 1
    stats["current_context_chars"] = total_chars
    stats["current_context_tokens"] = total_tokens
    stats["compaction_threshold_chars"] = COMPACTION_THRESHOLD_CHARS
    _save_stats(stats)

    # Dispara compactação automática inteligente no ponto ideal anti-alucinação
    should_compact_by_size = (
        total_chars >= COMPACTION_THRESHOLD_CHARS
        or total_tokens >= COMPACTION_THRESHOLD_TOKENS
    )
    should_compact_by_turns = (
        len(turns) >= COMPACTION_MAX_TURNS
        and turns_chars >= COMPACTION_MIN_CHARS_FOR_TURN_TRIGGER
    )
    if should_compact_by_size or should_compact_by_turns:
        auto_compact()



_FACT_PATTERNS = {
    "Nome": r"(?:meu nome é|my name is) (.+)",
    "Cidade": r"(?:eu moro em|moro em|i live in) (.+)",
    "Profissão": r"(?:eu trabalho como|trabalho como|i work as) (.+)",
    "Projeto atual": r"(?:meu projeto atual é|my current project is) (.+)",
}
_FACT_SECRET = re.compile(r"senha|password|passwd|token|secret|api.?key|sk-[a-z0-9]|AIza|chave|credential|credencial", re.I)
_fact_reviews = {}


def _fact_review():
    return _fact_reviews.setdefault(_path(""), ({}, deque(maxlen=128)))


def _approved_facts():
    path = _path("approved_facts.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


@_serialized
def observe_user_fact(text: str) -> None:
    if not 4 <= len(text) <= 240 or _FACT_SECRET.search(text):
        return
    text = text.strip().rstrip(".! ")
    if re.search(r'[\r\n?;:"<>]|[.!]\s|\b(?:se|if|mas|but)\b', text, re.I):
        return
    for label, pattern in _FACT_PATTERNS.items():
        match = re.fullmatch(pattern, text, re.I)
        if not match:
            continue
        value = " ".join(match[1].split())
        if not re.fullmatch(r"[\w ,&()+/-]{2,100}", value):
            return
        pending, seen = _fact_review()
        signature = (label, value.casefold())
        if signature in seen or len(pending) >= 16:
            return
        previous = _approved_facts().get(label)
        if previous and previous["value"].casefold() == value.casefold():
            return
        proposal_id = uuid.uuid4().hex
        pending[proposal_id] = {"id": proposal_id, "label": label, "value": value,
                                "base": previous["id"] if previous else None}
        seen.append(signature)
        return


@_serialized
def review_memory_facts():
    pending, _ = _fact_review()
    approved = _approved_facts()
    return {
        "pending": [{key: row[key] for key in ("id", "label", "value")} for row in pending.values()],
        "approved": [dict(id=row["id"], label=label, value=row["value"], can_undo="previous" in row)
                     for label, row in approved.items()],
    }


@_serialized
def change_memory_fact(action: str, proposal_id: str) -> None:
    pending, _ = _fact_review()
    if action == "reject":
        if pending.pop(proposal_id, None) is None:
            raise ValueError("Proposta não encontrada.")
        return

    facts = _approved_facts()
    if action == "approve":
        proposal = pending.get(proposal_id)
        if proposal is None:
            raise ValueError("Proposta não encontrada.")
        label = proposal["label"]
        current = facts.get(label)
        if (current["id"] if current else None) != proposal["base"]:
            raise ValueError("Este fato mudou. Rejeite a proposta desatualizada.")
        previous = {key: current[key] for key in ("id", "value")} if current else None
        facts[label] = {"id": proposal_id, "value": proposal["value"], "previous": previous}
    elif action == "undo":
        for label, row in facts.items():
            if row["id"] == proposal_id and "previous" in row:
                if row["previous"] is None:
                    del facts[label]
                else:
                    facts[label] = row["previous"]
                break
        else:
            raise ValueError("A aprovação já mudou ou foi desfeita.")
    else:
        raise ValueError("Ação de memória inválida.")

    _atomic_write_text(_path("approved_facts.json"), json.dumps(facts, ensure_ascii=False, indent=2))
    if action == "approve":
        del pending[proposal_id]


@_serialized
def import_facts(items: list[dict]) -> dict[str, int]:
    """Importa fatos/memórias externas (ex.: do segundo cérebro) sem apagar os existentes.

    Args:
        items: lista de dicts com 'label' e 'value'.
    Returns:
        dict com contadores imported (novos), updated (atualizados) e skipped (inválidos).
    """
    if not isinstance(items, list):
        raise ValueError("items deve ser uma lista de {label, value}.")
    facts = _approved_facts()
    imported = 0
    updated = 0
    skipped = 0
    for item in items:
        if not isinstance(item, dict):
            skipped += 1
            continue
        label = str(item.get("label") or "").strip()[:120]
        value = str(item.get("value") or "").strip()[:1200]
        if not label or not value or _FACT_SECRET.search(label + "\n" + value):
            skipped += 1
            continue
        existing = facts.get(label)
        if existing and existing.get("value", "").casefold() == value.casefold():
            skipped += 1
            continue
        if existing:
            facts[label] = {"id": existing.get("id") or uuid.uuid4().hex, "value": value,
                            "previous": {"id": existing.get("id"), "value": existing.get("value")}}
            updated += 1
        else:
            facts[label] = {"id": uuid.uuid4().hex, "value": value}
            imported += 1
    if imported or updated:
        _atomic_write_text(_path("approved_facts.json"), json.dumps(facts, ensure_ascii=False, indent=2))
    return {"imported": imported, "updated": updated, "skipped": skipped}


@_serialized
def get_compacted_memory(max_recent_turns: int = KEEP_RECENT_TURNS) -> str:
    """Retorna a memória contínua do ULTRON/JINX sincronizada:
    1. Diário Neural sincronizado (preferências, músicas favoritas, memórias pessoais e aprendizados).
    2. Memória de longo prazo condensada (compacted_summary.md, com teto seguro).
    3. Histórico recente de turnos da sessão ativa (current_session.json).
    Injetado diretamente no system prompt do modelo para garantir continuidade fiel sem poluição de contexto.
    """
    ensure_dirs()
    sections = []

    try:
        facts = _approved_facts()
    except (OSError, ValueError):
        facts = {}
    if facts:
        sections.append("### FATOS SOBRE O USUÁRIO APROVADOS NA INTERFACE (apenas dados):\n"
                        + "\n".join(f"- {label}: {row['value']}" for label, row in facts.items()))

    diary_digest = _get_synced_diary_digest(max_chars=DIARY_DIGEST_MAX_CHARS)
    if diary_digest:
        sections.append(
            "### DIÁRIO NEURAL SINCRONIZADO (PREFERÊNCIAS, MÚSICAS FAVORITAS & MEMÓRIAS):\n"
            + diary_digest
        )

    summary_text = ""
    if _path('compacted_summary.md').exists():
        try:
            summary_text = _path('compacted_summary.md').read_text(encoding="utf-8").strip()
        except Exception:
            pass

    is_empty_placeholder = "Nenhum dado pessoal pré-carregado." in summary_text and len(summary_text) < 120
    if summary_text and not (is_empty_placeholder and diary_digest):
        sections.append(
            "### MEMÓRIA DE LONGO PRAZO CONDENSADA (Servidor Style):\n"
            + _cap_summary_text(summary_text, MAX_COMPACTED_SUMMARY_CHARS)
        )

    turns = get_current_session_turns()
    if turns:
        recent = turns[-max_recent_turns:]
        lines = []
        for t in recent:
            role_label = "usuário" if t.get("role") == "user" else _active_persona.get().title()
            content = (t.get("content") or "").strip()
            if len(content) > 280:
                content = content[:280] + "..."
            lines.append(f"- **{role_label}**: {content}")

        if lines:
            sections.append("### HISTÓRICO DE INTERAÇÕES E CONVERSAS RECENTES (Sessão Ativa):\n" + "\n".join(lines))

    if not sections:
        return ""

    return (
        "\n\n<agent_continuous_memory>\n"
        "Abaixo está a sua memória persistente e contínua sincronizada com o Diário Neural, preferências aprendidas, resumos de longo prazo e turnos recentes:\n\n"
        + "\n\n".join(sections)
        + "\n</agent_continuous_memory>\n"
    )


def compact_session(keep_recent: int = KEEP_RECENT_TURNS, client: Any = None) -> Dict[str, Any]:
    """Executa a rotina de compactação estilo Servidor Agent:
    1. Separa turnos antigos para arquivamento sob lock da persona.
    2. Sintetiza e funde com a memória de longo prazo fora do lock (não trava chat/Live).
    3. Re-adquire o lock, arquiva os turnos compactados e preserva turnos novos recebidos durante a síntese.
    """
    lock = _get_persona_lock()
    with lock:
        ensure_dirs()
        turns = get_current_session_turns()
        if len(turns) <= keep_recent:
            return {"compacted": False, "reason": f"Turnos insuficientes ({len(turns)} <= {keep_recent})"}
        turns_to_compact = list(turns[:-keep_recent])
        existing_summary = ""
        if _path('compacted_summary.md').exists():
            existing_summary = _path('compacted_summary.md').read_text(encoding="utf-8")

    # Sintetiza com Gemini fora do lock para não travar gravação de turnos concorrentes
    updated_summary = _synthesize_memory(existing_summary, turns_to_compact, client)

    with lock:
        timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        archive_file = _path('archives') / f"archive_{timestamp_str}.json"
        try:
            _atomic_write_text(archive_file, json.dumps(turns_to_compact, indent=2, ensure_ascii=False))
        except Exception as e:
            return {"compacted": False, "error": f"Falha ao arquivar turnos: {e}"}

        try:
            _atomic_write_text(_path('compacted_summary.md'), updated_summary)
        except Exception as e:
            return {"compacted": False, "error": f"Falha ao gravar memória compactada: {e}"}

        # Mantém turnos recentes + eventuais turnos novos gravados durante a chamada à API
        latest_turns = get_current_session_turns()
        recent_turns = latest_turns[len(turns_to_compact):] if len(latest_turns) >= len(turns_to_compact) else latest_turns[-keep_recent:]
        _save_current_session_turns(recent_turns)

        stats = _load_stats()
        stats["total_compactions"] = stats.get("total_compactions", 0) + 1
        stats["last_compaction"] = datetime.datetime.now().isoformat()
        new_chars = calculate_active_context_chars()
        new_tokens = calculate_active_context_tokens()
        stats["current_context_chars"] = new_chars
        stats["current_context_tokens"] = new_tokens
        stats["compaction_threshold_chars"] = COMPACTION_THRESHOLD_CHARS
        _save_stats(stats)

        return {
            "compacted": True,
            "archived_turns": len(turns_to_compact),
            "kept_turns": len(recent_turns),
            "new_chars": new_chars,
            "new_tokens": new_tokens,
            "archive_file": str(archive_file),
        }


def _synthesize_memory(
    existing_summary: str,
    turns: Optional[List[Dict[str, Any]]] = None,
    client: Any = None,
    *,
    turns_to_compact: Optional[List[Dict[str, Any]]] = None,
    models_chain: Optional[List[str]] = None,
) -> str:
    """Usa IA para compactar os turnos em alta densidade ou faz condensação determinística."""
    turns_list = turns if turns is not None else (turns_to_compact or [])
    formatted_turns = []
    for t in turns_list:
        role = "usuário" if t.get("role") == "user" else _active_persona.get().title()
        content = t.get("content", t.get("text", ""))
        formatted_turns.append(f"{role}: {content}")
    turns_block = "\n".join(formatted_turns)

    user_identity_hint = ""
    try:
        import elo_config
        cfg = elo_config.get_config()
        loc = cfg.get("location") if isinstance(cfg.get("location"), dict) else {}
        u_name = (cfg.get("user_name") or (cfg.get("app_settings") or {}).get("user_name") or "").strip()
        u_city = (loc.get("city") or cfg.get("city") or "").strip()
        u_state = (loc.get("state") or cfg.get("state") or "").strip()
        if u_name or u_city:
            user_identity_hint = f"Identidade configurada do usuário: Nome={u_name or 'Usuário'}, Cidade={u_city} {u_state}.\n"
    except Exception:
        pass

    diary_snapshot = _get_synced_diary_digest(max_chars=2_000)
    diary_block = (
        f"\n### Notas Já Sincronizadas no Diário Neural (use para manter consistência; não contradiga nem duplique linha por linha):\n{diary_snapshot}\n"
        if diary_snapshot
        else ""
    )

    if client is not None:
        try:
            import elo_config
            compaction_prompt = (
                "Você é o módulo de compactação de memória contínua do ULTRON/JINX.\n"
                "Sua missão é destilar os diálogos passados em uma memória permanente de alta densidade, FIEIS AOS FATOS e SEM ALUCINAÇÃO.\n"
                f"{user_identity_hint}"
                "REGRAS ANTI-ALUCINAÇÃO E DE QUALIDADE:\n"
                "- Registre APENAS fatos explicitamente ditos ou confirmados nos turnos ou na memória pré-existente. NUNCA invente nomes, datas, preferências ou conclusões.\n"
                "- Remova cumprimentos repetitivos, testes triviais, erros transitórios já superados e informações substituídas por decisões mais novas.\n"
                "- Mantenha o documento final enxuto e objetivo (no máximo ~8.000 caracteres).\n\n"
                "Estruture em tópicos claros:\n"
                "1. Identidade, gostos e preferências confirmadas do usuário (nome, cidade, músicas/artistas/playlists favoritas, rotinas, estilo, projetos ativos)\n"
                "2. Decisões tomadas, assuntos relevantes e tarefas concluídas/pendentes\n"
                "3. Ambientes, agendamentos e parâmetros técnicos confirmados (ferramentas, arquivos, caminhos)\n"
                "4. Resumo consolidado breve dos temas recentes\n\n"
                "Mescle as novas informações com a memória pré-existente abaixo, atualizando o que mudou e preservando tudo que continua verdadeiro e útil.\n"
                f"{diary_block}\n"
                f"### Memória Pré-existente:\n{_cap_summary_text(existing_summary, MAX_COMPACTED_SUMMARY_CHARS)}\n\n"
                f"### Novos Turnos a Compactar:\n{turns_block}\n\n"
                "Retorne o documento final em Markdown limpo e conciso em português brasileiro."
            )
            from gemini_models import TEXT_MODELS, text_model_chain
            effective_chain = [model for model in (models_chain or ()) if model in TEXT_MODELS]
            if not effective_chain:
                effective_chain = text_model_chain(os.environ.get("ELO_GEMINI_TEXT_MODEL"))
            for model_name in effective_chain:
                try:
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=compaction_prompt,
                    )
                    if resp.text and resp.text.strip():
                        return _cap_summary_text(resp.text.strip(), MAX_COMPACTED_SUMMARY_CHARS)
                except Exception:
                    continue
        except Exception:
            pass

    # Fallback estruturado caso a chamada à API falhe: preserva últimas falas do usuário e aplica teto seguro
    date_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    user_mentions = [
        (t.get("content") or t.get("text") or "").strip()[:160]
        for t in turns_list[-6:]
        if t.get("role") == "user" and (t.get("content") or t.get("text") or "").strip()
    ]
    recent_highlights = "\n".join(f"  - {m}" for m in user_mentions) if user_mentions else (
        f"  - {(turns_list[-1].get('content') or turns_list[-1].get('text') or '')[:160]}" if turns_list else ""
    )
    fallback_addition = (
        f"\n\n### Compactação de Memória ({date_str} - {len(turns_list)} turnos arquivados)\n"
        f"- Turnos compactados com usuário cobrindo: {len(turns_list)} interações.\n"
        f"- Tópicos abordados recentes:\n{recent_highlights}\n"
    )
    return _cap_summary_text(existing_summary + fallback_addition, MAX_COMPACTED_SUMMARY_CHARS)


_compacting_personas: set[str] = set()
_compact_lock = threading.Lock()


def _resolve_active_gemini_key() -> str:
    """Resolve a chave ativa do banco de chaves DPAPI ou variáveis de ambiente de forma segura."""
    try:
        import elo_config
        raw = elo_config.get_active_api_key()
        if isinstance(raw, tuple):
            key_val = str(raw[1] or "").strip()
        else:
            key_val = str(raw or "").strip()
        if key_val:
            return key_val
    except Exception:
        pass
    try:
        from chatbot_gemini_text import load_env_file
        load_env_file()
    except Exception:
        pass
    return (
        os.environ.get("ELO_GOOGLE_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    ).strip()


def auto_compact() -> None:
    """Dispara a auto-compactação automática em segundo plano para não travar threads de chat/Live."""
    target_persona = current_persona()
    with _compact_lock:
        if target_persona in _compacting_personas:
            return
        _compacting_personas.add(target_persona)

    def _worker():
        client = None
        try:
            with persona_scope(target_persona):
                has_enough_turns = len(get_current_session_turns()) > KEEP_RECENT_TURNS
                if has_enough_turns:
                    from google import genai
                    api_key = _resolve_active_gemini_key()
                    client = genai.Client(http_options={"api_version": "v1beta"}, api_key=api_key) if api_key else None
                compact_session(keep_recent=KEEP_RECENT_TURNS, client=client)
        except Exception:
            try:
                with persona_scope(target_persona):
                    compact_session(keep_recent=KEEP_RECENT_TURNS, client=None)
            except Exception:
                pass
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
            with _compact_lock:
                _compacting_personas.discard(target_persona)

    threading.Thread(target=_worker, daemon=True, name=f"elo-auto-compact-{target_persona}").start()


@_serialized
def search_memory(query: str) -> str:
    """Busca termos no Diário Neural, na memória ativa recente, no resumo condensado e nos arquivos históricos."""
    return search_memory_in_background(query, lambda _percent: None)


def search_memory_in_background(query, progress):
    """Read atomic memory snapshots and report checkpoints without taking the chat lock."""
    progress(5)
    ensure_dirs()
    if not query or not query.strip():
        return "Erro: Termo de busca na memória não informado."

    query_lower = query.strip().lower()
    matches = []

    # 0. Busca prioritária no Diário Neural sincronizado da persona ativa (preferências, músicas favoritas, memórias)
    try:
        import elo_diary
        diary_hits = elo_diary.search_diary_notes(query)
        for item in diary_hits[:5]:
            cat = str(item.get("category") or "memoria")
            dt = str(item.get("date") or "")[:10]
            title = str(item.get("title") or "").strip()
            snippet = str(item.get("snippet") or "").strip()[:160]
            matches.append(f"[Diário Neural | {cat} | {dt}] {title} — {snippet}")
    except Exception:
        pass

    progress(30)
    # 1. Busca prioritária nos turnos recentes da sessão ativa atual
    current_turns = get_current_session_turns()
    for t in reversed(current_turns):
        content = t.get("content", "")
        if query_lower in content.lower():
            role_label = "usuário" if t.get("role") == "user" else _active_persona.get().title()
            ts = t.get("timestamp", "")[:19].replace("T", " ")
            matches.append(f"[Sessão Recente | {ts}] {role_label}: {content[:180]}")
            if len(matches) >= 8:
                break

    progress(55)
    # 2. Busca no resumo condensado de longo prazo
    if _path('compacted_summary.md').exists():
        lines = _path('compacted_summary.md').read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            if query_lower in line.lower():
                matches.append(f"[Memória Longo Prazo:L{idx+1}] {line.strip()}")
                if len(matches) >= 11:
                    break

    progress(75)
    # 3. Busca nas sessões arquivadas (histórico profundo)
    archive_files = sorted(list(_path('archives').glob("archive_*.json")), reverse=True)[:5]
    for arch in archive_files:
        progress(85)
        try:
            with open(arch, "r", encoding="utf-8") as f:
                arch_turns = json.load(f)
            for t in reversed(arch_turns):
                content = t.get("content", "")
                if query_lower in content.lower():
                    role_label = "usuário" if t.get("role") == "user" else _active_persona.get().title()
                    ts = t.get("timestamp", "")[:19].replace("T", " ")
                    matches.append(f"[{arch.stem} | {ts}] {role_label}: {content[:160]}...")
                    if len(matches) >= 14:
                        break
        except Exception:
            continue

    progress(95)
    if not matches:
        return f"Nenhum registro encontrado para a busca '{query}' na memória contínua do ULTRON."

    return f"Registros encontrados na memória contínua para '{query}':\n" + "\n".join(matches[:12])


@_serialized
def get_history_for_gemini(max_turns: int = 14) -> list[Any]:
    """Converte os turnos recentes da memória contínua em objetos types.Content para pré-popular chats.create()."""
    try:
        from google.genai import types

        turns = get_current_session_turns()
        if not turns:
            return []

        recent = turns[-max_turns:]
        history: list[types.Content] = []

        for t in recent:
            role = "user" if t.get("role") == "user" else "model"
            content = (t.get("content") or "").strip()
            if not content:
                continue
            for pfx in ("[Live] ", "[Voz Live] ", "[Nota no Chat] "):
                if content.startswith(pfx):
                    content = content[len(pfx):]

            if not history:
                if role != "user":
                    continue
                history.append(types.Content(role=role, parts=[types.Part.from_text(text=content)]))
            else:
                if history[-1].role == role:
                    prev_text = history[-1].parts[0].text or ""
                    history[-1].parts[0].text = prev_text + "\n" + content
                else:
                    history.append(types.Content(role=role, parts=[types.Part.from_text(text=content)]))

        if history and history[-1].role == "user":
            history.pop()

        return history
    except Exception:
        return []
