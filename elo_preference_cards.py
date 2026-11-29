"""
ULTRON Preference Cards (Cartões de Preferência Transparentes em Markdown).
Permite que o ULTRON armazene fatos, regras e preferências duradouras do usuário
em arquivos Markdown planos e editáveis pelo usuário (na pasta 'user_preferences').
O usuário pode abrir esses arquivos em qualquer editor de texto (Notepad, VS Code, Obsidian)
e alterá-los diretamente.
"""

from __future__ import annotations

import datetime
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from commercial_paths import get_data_dir

logger = logging.getLogger("elo_preference_cards")
USER_MODEL_CATEGORIES = {
    "project": "Projetos",
    "decision": "Decisões",
    "style": "Estilo e preferências",
    "workflow": "Workflows e rotinas",
}


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s_-]", "", text.lower())
    return re.sub(r"[\s_]+", "-", cleaned).strip("-")[:50] or "pref"


def get_preferences_dir() -> Path:
    """Retorna o diretório canônico dos cartões de preferência."""
    d = get_data_dir() / "user_preferences"
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_preference_card(
    key: str,
    content: str,
    category: str = "geral",
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Salva ou atualiza um cartão de preferência em formato Markdown legível."""
    clean_key = str(key or "").strip()
    clean_cat = str(category or "geral").strip().lower()
    clean_content = str(content or "").strip()
    tag_list = [str(t).strip() for t in (tags or []) if str(t).strip()]

    slug = _slugify(clean_key)
    p_dir = get_preferences_dir()
    card_path = p_dir / f"{slug}.md"

    now_iso = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        f"# Preferência: {clean_key}",
        f"- **Chave:** {clean_key}",
        f"- **Categoria:** {clean_cat}",
        f"- **Atualizado em:** {now_iso}",
        f"- **Tags:** {', '.join(tag_list) if tag_list else 'nenhuma'}",
        "",
        "## Conteúdo",
        clean_content,
        "",
    ]
    card_path.write_text("\n".join(lines), encoding="utf-8")

    return {
        "key": clean_key,
        "category": clean_cat,
        "tags": tag_list,
        "content": clean_content,
        "updated_at": now_iso,
        "path": str(card_path),
    }


def save_user_model_item(
    key: str,
    content: str,
    category: str,
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Salva um item estruturado do modelo contínuo após confirmação do usuário."""
    clean_category = str(category or "").strip().lower()
    if clean_category not in USER_MODEL_CATEGORIES:
        raise ValueError("Use project, decision, style ou workflow.")
    return save_preference_card(key, content, category=clean_category, tags=tags)


def _parse_card_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"Erro ao ler cartão {path}: {e}")
        return None

    key_match = re.search(r"-\s*\*\*Chave:\*\*\s*(.+)", raw)
    cat_match = re.search(r"-\s*\*\*Categoria:\*\*\s*(.+)", raw)
    upd_match = re.search(r"-\s*\*\*Atualizado em:\*\*\s*(.+)", raw)
    tags_match = re.search(r"-\s*\*\*Tags:\*\*\s*(.+)", raw)

    key = key_match.group(1).strip() if key_match else path.stem
    category = cat_match.group(1).strip() if cat_match else "geral"
    updated_at = upd_match.group(1).strip() if upd_match else ""

    tags: List[str] = []
    if tags_match:
        t_str = tags_match.group(1).strip()
        if t_str and t_str.lower() != "nenhuma":
            tags = [t.strip() for t in t_str.split(",") if t.strip()]

    # Separa conteúdo após '## Conteúdo'
    content = ""
    parts = raw.split("## Conteúdo", 1)
    if len(parts) > 1:
        content = parts[1].strip()
    else:
        content = raw.strip()

    return {
        "key": key,
        "category": category,
        "tags": tags,
        "content": content,
        "updated_at": updated_at,
        "path": str(path),
    }


def load_preference_card(key: str) -> Optional[Dict[str, Any]]:
    """Carrega um cartão de preferência pelo identificador ou slug."""
    clean_key = str(key or "").strip()
    slug = _slugify(clean_key)
    p_dir = get_preferences_dir()

    # 1. Procura direta pelo slug
    target = p_dir / f"{slug}.md"
    if target.exists():
        return _parse_card_file(target)

    # 2. Busca iterativa caso a chave seja diferente do slug do arquivo
    for f in p_dir.glob("*.md"):
        card = _parse_card_file(f)
        if card and card.get("key", "").lower() == clean_key.lower():
            return card

    return None


def list_preference_cards(category: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista todos os cartões de preferência, opcionalmente filtrados por categoria."""
    p_dir = get_preferences_dir()
    cards: List[Dict[str, Any]] = []

    clean_filter = str(category).strip().lower() if category else None

    for f in sorted(p_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        parsed = _parse_card_file(f)
        if not parsed:
            continue
        if clean_filter and parsed.get("category", "").lower() != clean_filter:
            continue
        cards.append(parsed)

    return cards


def delete_preference_card(key: str) -> bool:
    """Exclui o arquivo Markdown correspondente à preferência."""
    card = load_preference_card(key)
    if not card or not card.get("path"):
        return False

    p = Path(card["path"])
    try:
        if p.exists():
            p.unlink()
            return True
    except Exception as e:
        logger.error(f"Erro ao excluir cartão de preferência {p}: {e}")
    return False


def build_preferences_context_block(max_tokens: int = 1500) -> str:
    """Gera bloco de texto em Markdown para injeção no prompt do sistema do ULTRON."""
    cards = list_preference_cards()
    if not cards:
        return ""

    lines = [
        "## Preferências do Usuário (Cartões Transparentes)",
        "Os seguintes dados duradouros foram explicitamente salvos pelo usuário e permanecem editáveis:",
    ]

    total_chars = 0
    max_chars = max_tokens * 4  # estimativa aproximada

    model_items = [card for card in cards if card.get("category") in USER_MODEL_CATEGORIES]
    legacy_items = [card for card in cards if card.get("category") not in USER_MODEL_CATEGORIES]
    for category, heading in USER_MODEL_CATEGORIES.items():
        grouped = [card for card in model_items if card.get("category") == category]
        if grouped:
            lines.append(f"### {heading}")
        for card in grouped:
            entry = f"- **{card['key']}:** {card['content']}"
            if total_chars + len(entry) > max_chars:
                lines.append("... [demais itens do modelo do usuário truncados por limite de contexto]")
                return "\n".join(lines)
            lines.append(entry)
            total_chars += len(entry)
    if legacy_items:
        lines.append("### Cartões legados")
    for card in legacy_items:
        entry = f"- **[{card['category'].upper()}] {card['key']}:** {card['content']}"
        if total_chars + len(entry) > max_chars:
            lines.append("... [demais cartões truncados por limite de contexto]")
            break
        lines.append(entry)
        total_chars += len(entry)

    return "\n".join(lines)


def format_preferences_report(category: Optional[str] = None) -> str:
    """Retorna relatório legível em português brasileiro das preferências cadastradas."""
    cards = list_preference_cards(category=category)
    if not cards:
        cat_msg = f" na categoria '{category}'" if category else ""
        return f"Nenhuma preferência transparente registrada{cat_msg}."

    lines = [
        f"📋 **Cartões de Preferência do Usuário ({len(cards)})**",
        "*(Armazenados em arquivos Markdown transparentes editáveis)*\n",
    ]
    for c in cards:
        tags_str = f" `#{' #'.join(c['tags'])}`" if c.get("tags") else ""
        lines.append(f"• **[{c['category'].upper()}] {c['key']}**{tags_str}:")
        lines.append(f"  {c['content']}\n")

    return "\n".join(lines).strip()
