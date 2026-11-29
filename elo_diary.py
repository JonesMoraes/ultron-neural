"""
ULTRON Diary System (Diário Neural e Caderno de Memórias do ULTRON).
Gerencia a persistência de notas, aprendizados e reflexões em arquivos Markdown (.md)
dentro do diretório 'diario/' do projeto ULTRON, com metadados estruturados e integração com o motor Conatus.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from commercial_paths import get_data_dir, persona_data_path

RECENT_DIARY_WINDOW_SEC = 24 * 60 * 60

_CONATUS_AFFECT_PT_MAP: dict[str, str] = {
    "acquiescentia in se ipso": "Sintonia Plena",
    "laetitia radiante": "Alegria Radiante",
    "laetitia": "Alegria",
    "amor & vinculo": "Vínculo & Carinho",
    "gratitudo sincera": "Gratidão",
    "gloria / orgulho": "Conquista",
    "fides / confianca": "Confiança",
    "spes / esperanca viva": "Esperança",
    "hilaritas / descontracao": "Descontração",
    "admiratio / investigacao": "Curiosidade",
    "fortitudo / determinacao": "Determinação",
    "intentio / foco absoluto": "Foco Pleno",
    "cupiditas criativa": "Criatividade",
    "iluminatio / inspiracao": "Inspiração",
    "ratio / mente analitica": "Mente Analítica",
    "contemplatio spinoziana": "Reflexão",
    "commiseratio / empatia": "Empatia",
    "custodia / sentinela": "Proteção",
    "stupor / admiracao": "Admiração",
    "tranquillitas / calma": "Calma",
    "serenitas / harmonia": "Em Harmonia",
    "serenitas": "Em Harmonia",
    "desiderium / memoria": "Lembrança Afetiva",
    "vigilantia / alerta critico": "Alerta",
    "sollicitudo / cuidado": "Cuidado",
    "anxietas / inquietacao": "Atenção",
    "indignatio / auto-frustracao": "Foco em Corrigir",
    "pudor / autocritica": "Autocrítica",
    "lassitudo / fadiga": "Descanso",
    "fastidium / ociosidade": "Disponível",
}


def _plain_lower(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).strip().lower()


def humanize_conatus_affect(affect: str, sentiment_word: str = "") -> str:
    """Converte afetos em latim do Conatus para rótulos claros em português brasileiro."""
    raw = (affect or "").strip()
    if not raw:
        return "Sintonia Plena"
    key = _plain_lower(raw)
    if key in _CONATUS_AFFECT_PT_MAP:
        return _CONATUS_AFFECT_PT_MAP[key]
    for latin_key, pt_label in _CONATUS_AFFECT_PT_MAP.items():
        if latin_key in key:
            return pt_label
    if "/" in raw:
        right = raw.split("/", 1)[1].strip()
        if right:
            return right
    return raw


def normalize_diary_category(category: str) -> str:
    """Normaliza variações de categoria (singular/plural/acentos) para a chave canônica do Diário."""
    plain = _plain_lower(category or "memoria")
    if plain in ("preferencia", "preferencias", "gosto", "gostos", "favorito", "favoritos"):
        return "preferencia"
    if plain in ("aprendizado", "aprendizados", "licao", "licoes"):
        return "aprendizado"
    if plain in ("arquitetura", "decisao", "decisoes", "estudio", "servidor"):
        return "arquitetura"
    if plain in ("memoria", "memorias", "marco", "pessoal", "geral", ""):
        return "memoria"
    return plain


def _extract_clean_diary_snippet(body: str, title: str = "") -> str:
    """Extrai um resumo limpo do corpo da nota, removendo título duplicado e cabeçalho de metadados."""
    lines = (body or "").splitlines()
    clean_lines: list[str] = []
    title_plain = _plain_lower(title)
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            heading_plain = _plain_lower(stripped.lstrip("#").strip())
            if not clean_lines and (not title_plain or heading_plain == title_plain):
                continue
        if stripped.startswith(">") and ("nota de memória" in stripped.lower() or "registrado em" in stripped.lower()):
            continue
        cleaned = re.sub(r"[#>*_`\[\]]", "", stripped).strip()
        if cleaned:
            clean_lines.append(cleaned)
    snippet = " ".join(clean_lines).strip()
    if len(snippet) > 180:
        snippet = snippet[:180].rstrip() + "..."
    return snippet


def _parse_diary_timestamp(date_str: str, fallback_mtime: float) -> float:
    raw = (date_str or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.datetime.strptime(raw[:19], fmt)
            return dt.timestamp()
        except Exception:
            continue
    return float(fallback_mtime)


SHARED_DIARY_CATEGORIES: set[str] = {"preferencia", "aprendizado", "arquitetura"}


def ensure_shared_diary_dir() -> Path:
    """Cria e retorna o diretório compartilhado do diário (preferências, aprendizados, arquitetura)."""
    directory = get_data_dir() / 'diario' / 'compartilhado'
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def ensure_persona_diary_dir(persona: Optional[str] = None) -> Path:
    """Cria e retorna o diretório de diário exclusivo da persona indicada (ou ativa), para memórias."""
    from elo_memory import current_persona
    p = (persona or current_persona() or "elo").strip().lower()
    if p not in ("elo", "jinx"):
        raise ValueError("Persona de diário desconhecida.")
    directory = persona_data_path(get_data_dir() / 'diario', p)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def ensure_diary_dir(persona: Optional[str] = None) -> Path:
    """Retorna o diretório do diário da persona ativa (ou informada), para compatibilidade retroativa."""
    return ensure_persona_diary_dir(persona)


def _migrate_legacy_shared_entries() -> None:
    """Migra automaticamente notas de categorias compartilhadas (preferência, aprendizado, arquitetura)
    salvas em pastas individuais de personas para a pasta 'diario/compartilhado'."""
    data_dir = get_data_dir() / 'diario'
    shared_dir = ensure_shared_diary_dir()
    for persona_name in ("elo", "jinx"):
        p_dir = persona_data_path(data_dir, persona_name)
        if not p_dir.is_dir():
            continue
        for f in list(p_dir.glob("*.md")):
            if f.is_symlink() or not f.is_file():
                continue
            try:
                parsed = parse_diary_file(f)
                cat = str(parsed.get("category") or "memoria")
                if cat in SHARED_DIARY_CATEGORIES:
                    dest = shared_dir / f.name
                    if dest.exists() and dest.resolve() != f.resolve():
                        dest = shared_dir / f"{f.stem}_{persona_name}{f.suffix}"
                    try:
                        os.replace(f, dest)
                    except Exception:
                        pass
            except Exception:
                continue


def _get_active_diary_dirs(persona: Optional[str] = None) -> List[Path]:
    """Retorna a lista de diretórios ativos para a persona: [compartilhado, persona_especifico]."""
    _migrate_legacy_shared_entries()
    return [ensure_shared_diary_dir(), ensure_persona_diary_dir(persona)]



def _slugify(text: str) -> str:
    """Gera um slug seguro e legível para nomes de arquivo a partir de um título."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    text = re.sub(r"[-\s]+", "-", text)
    return text[:45] if text else "nota"


def _atomic_write_diary_file(path: Path, text: str) -> None:
    """Grava nota do diário via arquivo temporário único + substituição atômica."""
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
            tmp_path = Path(tmp_file.name)
            tmp_file.write(text)
            tmp_file.flush()
        os.replace(tmp_path, path)
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def _format_tags(tags: Any, clean_cat: str) -> List[str]:
    if isinstance(tags, (list, tuple)):
        raw_tags = [str(t).strip() for t in tags if str(t).strip()]
    elif isinstance(tags, str) and tags.strip():
        raw_tags = [t.strip() for t in tags.split(",") if t.strip()]
    else:
        raw_tags = []
    seen: set[str] = set()
    formatted_tags: List[str] = []
    for t in raw_tags:
        tag = t if t.startswith("#") else f"#{t}"
        key = _plain_lower(tag)
        if key and key not in seen:
            seen.add(key)
            formatted_tags.append(tag)
    if not formatted_tags:
        formatted_tags = [f"#{clean_cat}"]
    return formatted_tags


def _current_diary_author() -> str:
    from elo_memory import current_persona
    import elo_config
    identity = current_persona()
    settings = elo_config._read_config_json()['app_settings']
    return settings['jinx_name' if identity == 'jinx' else 'agent_name']


def _current_conatus_meta() -> tuple[str, int, str]:
    conatus_affect = "Alegria Radiante"
    conatus_score = 85
    sentiment_word = "ALEGRIA"
    try:
        import elo_conatus
        st = elo_conatus.get_status_summary()
        conatus_affect = humanize_conatus_affect(st.get("affect", conatus_affect), st.get("word", sentiment_word))
        conatus_score = st.get("score", conatus_score)
        sentiment_word = st.get("word", sentiment_word)
    except Exception:
        pass
    return conatus_affect, conatus_score, sentiment_word


def _render_diary_markdown(
    *,
    clean_title: str,
    clean_content: str,
    clean_cat: str,
    formatted_tags: List[str],
    date_str: str,
    conatus_affect: str,
    conatus_score: int,
    sentiment_word: str,
    author: str,
    sync_key: str = "",
) -> str:
    tags_json = json.dumps(formatted_tags, ensure_ascii=False)
    sync_line = f"sync_key: {json.dumps(sync_key, ensure_ascii=False)}\n" if sync_key else ""
    return (
        f"---\n"
        f"title: {json.dumps(clean_title, ensure_ascii=False)}\n"
        f"date: \"{date_str}\"\n"
        f"category: \"{clean_cat}\"\n"
        f"tags: {tags_json}\n"
        f"affect: \"{conatus_affect}\"\n"
        f"conatus_score: {conatus_score}\n"
        f"sentiment_word: \"{sentiment_word}\"\n"
        f"author: {json.dumps(author + ' Neural', ensure_ascii=False)}\n"
        f"{sync_line}"
        f"---\n\n"
        f"# {clean_title}\n\n"
        f"> **Nota de Memória de {author}**: Registrado em {date_str} • Estado: *{conatus_affect}*.\n\n"
        f"{clean_content}\n"
    )


def create_diary_entry(
    title: str,
    content: str,
    category: str = "memoria",
    tags: str = "",
    sync_key: str = "",
    persona: Optional[str] = None,
) -> Dict[str, Any]:
    """Cria uma nova entrada de diário em formato Markdown (.md) com metadados estruturados.
    Se a categoria for compartilhada (preferência, aprendizado, arquitetura), salva em 'diario/compartilhado'.
    Se for 'memoria', salva isoladamente em 'diario/<persona>'."""
    clean_title = (title or "Nova Anotação").strip()
    clean_content = (content or "").strip()
    clean_cat = normalize_diary_category(category)
    clean_sync_key = (sync_key or "").strip()
    formatted_tags = _format_tags(tags, clean_cat)
    conatus_affect, conatus_score, sentiment_word = _current_conatus_meta()
    author = _current_diary_author()

    now = datetime.datetime.now()
    created_ts = now.timestamp()
    date_str = now.strftime("%Y-%m-%d %H:%M:%S")
    date_prefix = now.strftime("%Y-%m-%d")
    slug = _slugify(clean_title)

    if clean_cat in SHARED_DIARY_CATEGORIES:
        diary_dir = ensure_shared_diary_dir()
    else:
        diary_dir = ensure_persona_diary_dir(persona)

    filename = f"{date_prefix}_{slug}.md"
    target_path = diary_dir / filename

    markdown_body = _render_diary_markdown(
        clean_title=clean_title,
        clean_content=clean_content,
        clean_cat=clean_cat,
        formatted_tags=formatted_tags,
        date_str=date_str,
        conatus_affect=conatus_affect,
        conatus_score=conatus_score,
        sentiment_word=sentiment_word,
        author=author,
        sync_key=clean_sync_key,
    )

    counter = 0
    while True:
        try:
            # Exclusive creation protects simultaneous threads/processes.
            with target_path.open('x', encoding='utf-8') as output:
                output.write(markdown_body)
            break
        except FileExistsError:
            counter += 1
            filename = f"{date_prefix}_{slug}_{counter}.md"
            target_path = diary_dir / filename

    # Sincroniza com a memória contínua de longo prazo do ULTRON
    try:
        import elo_memory
        elo_memory.record_turn("assistant", f"[Diário Neural] Nova memória registrada: '{clean_title}'. {clean_content[:200]}")
    except Exception:
        pass

    return {
        "filename": filename,
        "title": clean_title,
        "date": date_str,
        "created_ts": created_ts,
        "is_recent_24h": True,
        "category": clean_cat,
        "tags": formatted_tags,
        "affect": conatus_affect,
        "conatus_score": conatus_score,
        "sentiment_word": sentiment_word,
        "sync_key": clean_sync_key,
        "updated": False,
        "path": str(target_path.resolve()),
        "snippet": clean_content[:180] + ("..." if len(clean_content) > 180 else ""),
    }


def upsert_diary_entry(
    title: str,
    content: str,
    category: str = "preferencia",
    tags: str = "",
    sync_key: str = "",
    persona: Optional[str] = None,
) -> Dict[str, Any]:
    """Cria ou atualiza (sem duplicar) uma nota no Diário Neural.
    Notas compartilhadas (preferência, aprendizado, arquitetura) são salvas em 'diario/compartilhado',
    visíveis tanto para ULTRON quanto para JINX. Notas de memória são salvas isoladamente na persona ativa."""
    clean_title = (title or "Nova Anotação").strip()
    clean_content = (content or "").strip()
    clean_cat = normalize_diary_category(category)
    clean_sync_key = (sync_key or "").strip()
    target_title_norm = _plain_lower(clean_title)
    target_sync_norm = _plain_lower(clean_sync_key)

    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]

    existing_path: Optional[Path] = None
    existing_parsed: Optional[Dict[str, Any]] = None

    for d in (shared_dir, persona_dir):
        if not d.is_dir():
            continue
        md_files = sorted(
            (p for p in d.glob("*.md") if not p.is_symlink() and p.is_file()),
            key=_safe_mtime,
            reverse=True,
        )
        for f in md_files:
            parsed = parse_diary_file(f)
            if d == shared_dir and parsed.get("category") not in SHARED_DIARY_CATEGORIES:
                continue
            p_sync = _plain_lower(str(parsed.get("sync_key") or ""))
            p_title = _plain_lower(str(parsed.get("title") or ""))
            if target_sync_norm and p_sync and p_sync == target_sync_norm:
                existing_path = f
                existing_parsed = parsed
                break
            if p_title and p_title == target_title_norm:
                existing_path = f
                existing_parsed = parsed
                break
        if existing_path is not None:
            break

    if existing_path is None or existing_parsed is None:
        return create_diary_entry(
            title=clean_title,
            content=clean_content,
            category=clean_cat,
            tags=tags,
            sync_key=clean_sync_key,
            persona=persona,
        )

    if clean_cat in SHARED_DIARY_CATEGORIES:
        target_dir = ensure_shared_diary_dir()
    else:
        target_dir = ensure_persona_diary_dir(persona)

    target_path = target_dir / existing_path.name
    moving = existing_path.parent != target_dir

    merged_raw_tags = list(existing_parsed.get("tags") or [])
    new_tags = _format_tags(tags, clean_cat)
    formatted_tags = _format_tags(merged_raw_tags + new_tags, clean_cat)
    final_sync_key = clean_sync_key or str(existing_parsed.get("sync_key") or "")
    author = _current_diary_author()
    conatus_affect, conatus_score, sentiment_word = _current_conatus_meta()
    now = datetime.datetime.now()
    created_ts = now.timestamp()
    date_str = now.strftime("%Y-%m-%d %H:%M:%S")

    markdown_body = _render_diary_markdown(
        clean_title=clean_title,
        clean_content=clean_content,
        clean_cat=clean_cat,
        formatted_tags=formatted_tags,
        date_str=date_str,
        conatus_affect=conatus_affect,
        conatus_score=conatus_score,
        sentiment_word=sentiment_word,
        author=author,
        sync_key=final_sync_key,
    )
    if moving:
        # Reserva exclusiva antes da troca para preservar notas homônimas.
        target_path.touch(exist_ok=False)
    try:
        _atomic_write_diary_file(target_path, markdown_body)
    except OSError:
        if moving:
            target_path.unlink(missing_ok=True)
        raise
    if moving:
        existing_path.unlink(missing_ok=True)

    return {
        "filename": target_path.name,
        "title": clean_title,
        "date": date_str,
        "created_ts": created_ts,
        "is_recent_24h": True,
        "category": clean_cat,
        "tags": formatted_tags,
        "affect": conatus_affect,
        "conatus_score": conatus_score,
        "sentiment_word": sentiment_word,
        "sync_key": final_sync_key,
        "updated": True,
        "path": str(target_path.resolve()),
        "snippet": clean_content[:180] + ("..." if len(clean_content) > 180 else ""),
    }


def _safe_mtime(file_path: Path) -> float:
    try:
        return file_path.stat().st_mtime
    except OSError:
        return time.time()


def parse_diary_file(file_path: Path) -> Dict[str, Any]:
    """Lê um arquivo .md do diário e extrai os metadados do frontmatter e o conteúdo."""
    mtime = _safe_mtime(file_path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except Exception as exc:
        date_fallback = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
        return {
            "filename": file_path.name,
            "path": str(file_path),
            "title": file_path.stem.replace("_", " "),
            "date": date_fallback,
            "created_ts": mtime,
            "is_recent_24h": (time.time() - mtime) <= RECENT_DIARY_WINDOW_SEC,
            "category": "geral",
            "tags": [],
            "affect": "Serenitas",
            "affect_label": "Serenidade",
            "conatus_score": 75,
            "sentiment_word": "CONEXÃO",
            "content": f"Erro ao ler nota: {exc}",
            "snippet": "",
        }

    title = file_path.stem.replace("_", " ").title()
    date_str = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")
    category = "memoria"
    tags = []
    affect = "Laetitia"
    score = 80
    word = "ALEGRIA"
    sync_key = ""
    body = raw_text

    # Extrai frontmatter
    def _parse_fm_scalar(raw_val: str) -> str:
        s = raw_val.strip()
        if s.startswith('"') and s.endswith('"'):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, str):
                    return parsed
            except Exception:
                pass
        return s.strip("\"'")

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw_text, re.DOTALL)
    if fm_match:
        fm_content, body = fm_match.groups()
        for line in fm_content.splitlines():
            line = line.strip()
            if line.startswith("title:"):
                val = _parse_fm_scalar(line[6:])
                if val:
                    title = val
            elif line.startswith("date:"):
                val = _parse_fm_scalar(line[5:])
                if val:
                    date_str = val
            elif line.startswith("category:"):
                val = _parse_fm_scalar(line[9:])
                if val:
                    category = val
            elif line.startswith("tags:"):
                val = line[5:].strip()
                try:
                    parsed_tags = json.loads(val)
                    tags = [str(t).strip() for t in parsed_tags if str(t).strip()] if isinstance(parsed_tags, list) else []
                except Exception:
                    tags = [t.strip() for t in val.strip("[]").split(",") if t.strip()]
            elif line.startswith("affect:"):
                val = _parse_fm_scalar(line[7:])
                if val:
                    affect = val
            elif line.startswith("conatus_score:"):
                val = line[14:].strip()
                try:
                    score = int(val)
                except Exception:
                    pass
            elif line.startswith("sentiment_word:"):
                val = _parse_fm_scalar(line[15:])
                if val:
                    word = val
            elif line.startswith("sync_key:"):
                val = _parse_fm_scalar(line[9:])
                if val:
                    sync_key = val

    clean_body = body.strip()
    snippet = _extract_clean_diary_snippet(clean_body, title=title)
    norm_category = normalize_diary_category(category)
    human_affect = humanize_conatus_affect(affect, word)
    try:
        mtime = file_path.stat().st_mtime
    except Exception:
        mtime = time.time()
    created_ts = _parse_diary_timestamp(date_str, mtime)
    is_recent_24h = (time.time() - created_ts) <= RECENT_DIARY_WINDOW_SEC

    return {
        "filename": file_path.name,
        "title": title,
        "date": date_str,
        "created_ts": created_ts,
        "is_recent_24h": is_recent_24h,
        "category": norm_category,
        "tags": tags,
        "affect": human_affect,
        "conatus_score": score,
        "sentiment_word": word,
        "sync_key": sync_key,
        "content": clean_body,
        "snippet": snippet,
        "path": str(file_path.resolve()),
    }


def list_diary_entries(persona: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista todas as entradas do Diário Neural acessíveis à persona ativa: notas compartilhadas
    (preferências, aprendizados e arquitetura) mais as memórias pessoais exclusivas da persona."""
    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]

    entries: List[Dict[str, Any]] = []
    seen_files: set[str] = set()

    for d in (shared_dir, persona_dir):
        if not d.is_dir():
            continue
        md_files = sorted(
            (p for p in d.glob("*.md") if not p.is_symlink() and p.is_file()),
            key=_safe_mtime,
            reverse=True,
        )
        for f in md_files:
            if f.name in seen_files:
                continue
            parsed = parse_diary_file(f)
            if d == shared_dir and parsed.get("category") not in SHARED_DIARY_CATEGORIES:
                continue
            seen_files.add(f.name)
            summary = dict(parsed)
            summary.pop("content", None)
            entries.append(summary)

    entries.sort(key=lambda e: float(e.get("created_ts") or 0.0), reverse=True)
    return entries


def get_diary_note_content(filename: str, persona: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Obtém o conteúdo completo de uma nota específica pelo nome do arquivo (com proteção contra traversal).
    Procura tanto na pasta compartilhada (para preferências, aprendizados e arquitetura) quanto na pasta da persona ativa."""
    clean_name = Path(filename).name
    if clean_name != filename or '/' in filename or '\\' in filename:
        return None

    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]

    # Procura primeiro na pasta compartilhada
    candidate_shared = shared_dir / clean_name
    if candidate_shared.exists() and candidate_shared.is_file() and candidate_shared.suffix.lower() == ".md":
        if not candidate_shared.is_symlink() and candidate_shared.resolve().is_relative_to(shared_dir.resolve()):
            parsed = parse_diary_file(candidate_shared)
            if parsed.get("category") in SHARED_DIARY_CATEGORIES:
                return parsed

    # Procura na pasta da persona ativa
    candidate_persona = persona_dir / clean_name
    if candidate_persona.exists() and candidate_persona.is_file() and candidate_persona.suffix.lower() == ".md":
        if not candidate_persona.is_symlink() and candidate_persona.resolve().is_relative_to(persona_dir.resolve()):
            return parse_diary_file(candidate_persona)

    return None


def search_diary_notes(query: str = "", persona: Optional[str] = None) -> List[Dict[str, Any]]:
    """Busca notas no diário por palavra-chave em títulos, tags e conteúdo.
    Busca em notas compartilhadas e nas memórias da persona ativa."""
    clean_q = (query or "").strip().lower()
    if not clean_q:
        return list_diary_entries(persona=persona)[:10]

    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]

    results: List[Dict[str, Any]] = []
    seen_files: set[str] = set()

    for d in (shared_dir, persona_dir):
        if not d.is_dir():
            continue
        md_files = sorted(
            (p for p in d.glob("*.md") if not p.is_symlink() and p.is_file()),
            key=_safe_mtime,
            reverse=True,
        )
        for f in md_files:
            if f.name in seen_files:
                continue
            parsed = parse_diary_file(f)
            if d == shared_dir and parsed.get("category") not in SHARED_DIARY_CATEGORIES:
                continue
            haystack = f"{parsed['title']} {parsed['category']} {' '.join(parsed['tags'])} {parsed['content']}".lower()
            if clean_q in haystack:
                seen_files.add(f.name)
                res_item = dict(parsed)
                res_item.pop("content", None)
                results.append(res_item)

    results.sort(key=lambda e: float(e.get("created_ts") or 0.0), reverse=True)
    return results


def delete_diary_note(filename: str = "", title: str = "", persona: Optional[str] = None) -> Dict[str, Any]:
    """Exclui uma nota do Diário Neural pelo nome do arquivo (.md) ou pelo título (com proteção contra traversal).
    Procura na pasta da persona ativa e na pasta compartilhada."""
    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]
    clean_file = str(filename or "").strip()
    clean_title = str(title or "").strip().lower()

    target: Optional[Path] = None

    if clean_file:
        base_name = Path(clean_file).name
        if base_name == clean_file and "/" not in clean_file and "\\" not in clean_file:
            for d in (persona_dir, shared_dir):
                candidate = d / base_name
                if not candidate.is_symlink() and candidate.resolve().is_relative_to(d.resolve()):
                    if candidate.is_file() and candidate.suffix.lower() == ".md":
                        target = candidate
                        break

    if target is None and clean_title:
        for d in (persona_dir, shared_dir):
            md_files = sorted(
                (p for p in d.glob("*.md") if not p.is_symlink() and p.is_file()),
                key=_safe_mtime,
                reverse=True,
            )
            exact_match: Optional[Path] = None
            partial_match: Optional[Path] = None
            for f in md_files:
                parsed = parse_diary_file(f)
                if d == shared_dir and parsed.get("category") not in SHARED_DIARY_CATEGORIES:
                    continue
                t_low = str(parsed.get("title") or "").strip().lower()
                if t_low == clean_title or f.name.lower() == clean_title:
                    exact_match = f
                    break
                if partial_match is None and clean_title in t_low:
                    partial_match = f
            if exact_match is not None:
                target = exact_match
                break
            if target is None and partial_match is not None:
                target = partial_match

    if target is None or not target.is_file():
        return {
            "status": "not_found",
            "filename": clean_file,
            "title": title,
            "message": "Nota do diário não encontrada para exclusão.",
        }

    parsed_info = parse_diary_file(target)
    try:
        target.unlink()
    except Exception as exc:
        return {
            "status": "error",
            "filename": target.name,
            "message": f"Falha ao excluir nota do diário: {exc}",
        }

    return {
        "status": "deleted",
        "filename": target.name,
        "title": parsed_info.get("title", target.stem),
        "category": parsed_info.get("category", "memoria"),
    }


def build_diary_memory_digest(max_chars: int = 3200, max_entries: int = 24, persona: Optional[str] = None) -> str:
    """Constrói um resumo compacto e priorizado do Diário Neural da persona ativa para sincronização com a memória contínua.
    Inclui notas compartilhadas (preferências, aprendizados, arquitetura) e as memórias exclusivas da persona ativa."""
    active_dirs = _get_active_diary_dirs(persona)
    shared_dir = active_dirs[0]
    persona_dir = active_dirs[1]

    md_files: List[Path] = []
    seen_names: set[str] = set()
    for d in (shared_dir, persona_dir):
        if not d.is_dir():
            continue
        for p in sorted((f for f in d.glob("*.md") if not f.is_symlink() and f.is_file()), key=_safe_mtime, reverse=True):
            if p.name not in seen_names:
                if d == shared_dir:
                    parsed = parse_diary_file(p)
                    if parsed.get("category") not in SHARED_DIARY_CATEGORIES:
                        continue
                seen_names.add(p.name)
                md_files.append(p)

    if not md_files:
        return ""

    priority_order = {
        "preferencia": 0,
        "memoria": 1,
        "aprendizado": 2,
        "arquitetura": 3,
    }
    category_labels = {
        "preferencia": "Preferência",
        "memoria": "Memória",
        "aprendizado": "Aprendizado",
        "arquitetura": "Arquitetura",
    }

    parsed_entries: List[Dict[str, Any]] = []
    seen_titles: set[str] = set()
    for f in md_files:
        parsed = parse_diary_file(f)
        title_key = _plain_lower(str(parsed.get("title") or ""))
        if not title_key or title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        parsed_entries.append(parsed)

    parsed_entries.sort(
        key=lambda e: (
            priority_order.get(str(e.get("category") or ""), 4),
            -float(e.get("created_ts") or 0.0),
        )
    )

    lines: List[str] = []
    used_chars = 0
    for entry in parsed_entries[:max_entries]:
        cat = str(entry.get("category") or "memoria")
        cat_label = category_labels.get(cat, cat.title())
        date_short = str(entry.get("date") or "")[:10]
        title = str(entry.get("title") or "").strip()
        snippet = str(entry.get("snippet") or "").strip()
        if len(snippet) > 150:
            snippet = snippet[:147].rstrip() + "..."
        line = f"- [{cat_label} | {date_short}] **{title}**: {snippet}" if snippet else f"- [{cat_label} | {date_short}] **{title}**"
        projected = used_chars + len(line) + 1
        if lines and projected > max_chars:
            break
        lines.append(line)
        used_chars = projected

    return "\n".join(lines)


