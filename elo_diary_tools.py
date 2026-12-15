"""Ferramentas de memória contínua e Diário Neural."""

from collections.abc import Callable
import json


def recall_memory(query: str) -> str:
    import elo_memory

    return elo_memory.search_memory(query)


def get_memory_status() -> str:
    import elo_memory

    stats = elo_memory._load_stats()
    curr_chars = elo_memory.calculate_active_context_chars()
    thresh_chars = elo_memory.COMPACTION_THRESHOLD_CHARS
    curr = elo_memory.calculate_active_context_tokens()
    thresh = elo_memory.COMPACTION_THRESHOLD_TOKENS
    active_turns = len(elo_memory.get_current_session_turns())
    max_turns = getattr(elo_memory, "COMPACTION_MAX_TURNS", 60)
    diary_count = 0
    try:
        import elo_diary

        diary_count = len(elo_diary.list_diary_entries())
    except Exception:
        pass
    pct = (curr_chars / thresh_chars) * 100 if thresh_chars else 0.0
    return (
        f"Memória Contínua Sincronizada (Servidor Style):\n"
        f"- Contexto ativo atual: {curr_chars:,} caracteres / {curr:,} tokens ({pct:.2f}% de {thresh_chars:,} caracteres / {thresh:,} tokens antes da auto-compactação)\n"
        f"- Turnos na sessão ativa: {active_turns}/{max_turns} (mantém {elo_memory.KEEP_RECENT_TURNS} recentes após compactar)\n"
        f"- Notas sincronizadas do Diário Neural: {diary_count}\n"
        f"- Total de turnos registrados: {stats.get('total_turns_recorded', 0)}\n"
        f"- Compactações realizadas: {stats.get('total_compactions', 0)}\n"
        f"- Última compactação: {stats.get('last_compaction') or 'Nenhuma até o momento'}"
    )


def compact_memory_now() -> str:
    import elo_memory

    client = None
    try:
        from google import genai

        api_key = elo_memory._resolve_active_gemini_key()
        if api_key:
            client = genai.Client(http_options={"api_version": "v1beta"}, api_key=api_key)
    except Exception:
        client = None
    res = elo_memory.compact_session(keep_recent=elo_memory.KEEP_RECENT_TURNS, client=client)
    if res.get("compacted"):
        return (
            f"Sucesso: Memória compactada com sincronização ao Diário Neural! {res.get('archived_turns')} turnos arquivados. "
            f"Novo contexto: {res.get('new_chars', 0)} caracteres ({res.get('new_tokens')} tokens)."
        )
    return f"Status da compactação: {res.get('reason') or res.get('error') or 'Não foi necessário compactar agora.'}"


def record_diary_entry(
    title: str, content: str, category: str = "memoria", tags: str = "", *, on_hud: Callable | None
) -> str:
    import elo_diary

    norm_cat = elo_diary.normalize_diary_category(category)
    if norm_cat == "preferencia":
        entry = elo_diary.upsert_diary_entry(title=title, content=content, category=norm_cat, tags=tags)
    else:
        entry = elo_diary.create_diary_entry(title=title, content=content, category=norm_cat, tags=tags)

    if on_hud:
        try:
            on_hud(
                {
                    "type": "diary_hud",
                    "action": "created",
                    "entry": entry,
                }
            )
        except Exception:
            pass

    return (
        f"=== MEMÓRIA REGISTRADA NO DIÁRIO NEURAL ===\n"
        f"Arquivo: {entry['filename']}\n"
        f"Título: {entry['title']}\n"
        f"Data: {entry['date']}\n"
        f"Afeto: {entry['affect']} (Palavra: {entry['sentiment_word']})\n"
        f"Categoria: {entry['category']} | Tags: {', '.join(entry['tags'])}\n\n"
        f"Resumo para usuário: Anotei essa memória no meu Diário Neural com muito carinho e precisão, usuário! "
        f"O arquivo '{entry['filename']}' já está salvo e disponível na sua pasta e na interface.\n"
        f"(Card de memória projetado e gaveta do diário sincronizada)."
    )


def search_diary_notes(query: str = "") -> str:
    import elo_diary

    results = elo_diary.search_diary_notes(query)
    if not results:
        return f"Consultei meu Diário Neural, usuário, mas não encontrei nenhuma anotação correspondente a '{query}'."

    lines = []
    for r in results[:8]:
        lines.append(
            f"• [{r.get('date', '')[:10]}] {r.get('title', '')} ({r.get('category', '')}) — {r.get('snippet', '')}"
        )

    return (
        f"=== DIÁRIO NEURAL DO ULTRON ({len(results)} nota(s) encontrada(s)) ===\n"
        + "\n".join(lines)
        + f"\n\nResumo para usuário: Encontrei {len(results)} anotação(ões) no meu Diário Neural sobre esse assunto."
    )


def toggle_diary_drawer(
    open_drawer: bool = True, category: str = "all", search_query: str = "", *, notify: Callable
) -> str:
    raw_cat = str(category or "all").strip().lower()
    cat_aliases = {
        "todas": "all",
        "tudo": "all",
        "all": "all",
        "preferencia": "preferencia",
        "preferencias": "preferencia",
        "preferência": "preferencia",
        "preferências": "preferencia",
        "gosto": "preferencia",
        "gostos": "preferencia",
        "favorito": "preferencia",
        "favoritos": "preferencia",
        "memoria": "memoria",
        "memorias": "memoria",
        "memória": "memoria",
        "memórias": "memoria",
        "lembranca": "memoria",
        "lembrancas": "memoria",
        "lembrança": "memoria",
        "lembranças": "memoria",
        "aprendizado": "aprendizado",
        "aprendizados": "aprendizado",
        "licao": "aprendizado",
        "lição": "aprendizado",
        "licoes": "aprendizado",
        "lições": "aprendizado",
        "arquitetura": "arquitetura",
        "decisao": "arquitetura",
        "decisões": "arquitetura",
        "decisoes": "arquitetura",
        "sistema": "arquitetura",
    }
    norm_cat = cat_aliases.get(raw_cat, "all")
    clean_query = str(search_query or "").strip()

    notify(bool(open_drawer), norm_cat, clean_query)

    labels = {
        "preferencia": "Preferências",
        "memoria": "Memórias",
        "aprendizado": "Aprendizados",
        "arquitetura": "Arquitetura",
        "all": "Todas as notas",
    }
    cat_label = labels.get(norm_cat, "Todas as notas")

    if open_drawer:
        if norm_cat != "all":
            return (
                f"Abrindo a aba {cat_label} no Diário Neural na tela. "
                f"As anotações e registros da categoria {cat_label} já estão visíveis para você."
            )
        return (
            "Abrindo o Diário Neural na interface para você. "
            "A barra lateral com todas as nossas memórias, preferências e notas já está visível na tela."
        )
    return "Diário Neural recolhido na interface."


def delete_diary_entry(filename: str = "", title: str = "", *, on_hud: Callable | None) -> str:
    import elo_diary

    res = elo_diary.delete_diary_note(filename=filename, title=title)
    if res.get("status") == "deleted" and on_hud:
        try:
            on_hud(
                {
                    "type": "diary_hud",
                    "action": "deleted",
                    "entry": res,
                }
            )
        except Exception:
            pass
    return json.dumps(res, ensure_ascii=False)
