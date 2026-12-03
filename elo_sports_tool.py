"""Tool adapter for the ESPN scoreboard domain."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

def get_sports_scoreboard(
    query: str,
    *,
    fetch_scoreboard: Callable[[str], dict[str, Any]],
    wants_past_scores: Callable[[str], bool],
    reference_timezone,
    format_scoreboard: Callable[[dict[str, Any]], str],
    google_search: Callable[..., dict[str, Any] | None],
    on_hud: Callable[[dict[str, Any]], None] | None,
    log_hud_failure: Callable[[], None],
) -> str:
    """Combine the ESPN result with optional Google grounding and send the HUD payload."""
    clean_query = (query or '').strip()
    data = fetch_scoreboard(clean_query)
    allow_past = bool(data.get('allow_past')) or wants_past_scores(clean_query)
    ref_date = str(data.get('reference_date') or datetime.now(reference_timezone).strftime('%d/%m/%Y'))
    wants_google = 'google' in clean_query.lower()
    needs_google = wants_google or not data.get('matches') or data.get('outcome') in ('not_found', 'unavailable')

    if needs_google and clean_query:
        from tool_policy import check_tool
        if check_tool('search_web') is None:
            if allow_past:
                google_query = (
                    f'{clean_query} placar resultado final futebol data competição '
                    f'(consulta sobre jogo passado/atrasado solicitada em {ref_date})'
                )
            else:
                google_query = (
                    f'próximos jogos agenda calendário {clean_query} a partir de {ref_date} em diante '
                    f'(mostrar SOMENTE jogos a partir de {ref_date} em diante; ignorar jogos passados ou encerrados)'
                )
            grounding = google_search(google_query, max_sources=4)
            if grounding and (grounding.get('summary') or grounding.get('sources')):
                data = dict(data)
                data['google_summary'] = str(grounding.get('summary') or '').strip()
                google_sources = [item.get('link', '') for item in (grounding.get('sources') or []) if item.get('link')]
                data['sources'] = list(dict.fromkeys((data.get('sources') or []) + google_sources))
                if data.get('matches'):
                    data['source_label'] = 'ESPN + GOOGLE'
                else:
                    data['source_label'] = 'GOOGLE'
                    data['league'] = f"{data.get('league') or 'Esportes'} • Busca Google"
                    data['outcome'] = 'ok'
                    data['message'] = (
                        f'Consulta via API Google Search a partir de {ref_date} em diante.'
                        if not allow_past
                        else 'Resultado de jogo passado/atrasado consultado via API Google Search.'
                    )

    if on_hud:
        try:
            on_hud({**data, 'matches': list(data.get('matches') or [])[:4]})
        except Exception:
            log_hud_failure()

    text_out = format_scoreboard(data)
    if data.get('google_summary'):
        source_lines = [
            f"  Fonte Google: {url}" for url in (data.get('sources') or [])[:3]
            if 'espn.com' not in url.lower()
        ]
        text_out += '\n\n[Busca Google Search]:\n' + data['google_summary']
        if source_lines:
            text_out += '\n' + '\n'.join(source_lines)
    return text_out
