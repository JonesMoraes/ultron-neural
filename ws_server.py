"""
Minimal WebSocket state-broadcast server + static HTTP server.

Runs two background threads alongside the voice assistant:
  • WebSocket on port 8765 – broadcasts state changes to the browser
  • HTTP     on port 3000  – serves the pre-built frontend (frontend/dist/)

No Node.js / npm required at runtime; build once with `npm run build`.

Usage inside Python:
    import ws_server
    ws_server.start()          # call once at startup
    ws_server.set_state("listening")
"""

import asyncio
import errno
import functools
import http.server
import io
import json
import logging
import os
import re
import sys
import threading
import time
import unicodedata
import wave
from http import HTTPStatus
from pathlib import Path
from typing import Set, Any, Optional

import websockets
from websockets.server import WebSocketServerProtocol

PORT      = int(os.environ.get("ELO_WS_PORT", "18765"))
LIVE_PORT = int(os.environ.get("ELO_LIVE_PORT", "18766"))
HTTP_PORT = int(os.environ.get("ELO_HTTP_PORT", "13000"))

# When running inside the macOS app, ELO_DIST_DIR points to the pre-built
# frontend bundled in Contents/Resources/dist/.
# When running locally (start.command), fall back to frontend/dist/ next to this file.
def _resolve_dist_dir() -> Path:
    env_dir = os.environ.get("ELO_DIST_DIR")
    if env_dir:
        p = Path(env_dir).resolve()
        if (p / "index.html").is_file():
            return p

    here = Path(__file__).resolve().parent
    candidates = [
        here / "_internal" / "frontend" / "dist",
        here / "frontend" / "dist",
        here.parent / "frontend" / "dist",
        here.parent / "_internal" / "frontend" / "dist",
    ]
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return here / "frontend" / "dist"

_DIST_DIR = _resolve_dist_dir()

_clients: Set[WebSocketServerProtocol] = set()
_client_personas: dict[WebSocketServerProtocol, str] = {}
_loop: asyncio.AbstractEventLoop | None = None
_current_state: str = "idle"
_muted: bool = False
_active_persona: str = "elo"
_state_lock = threading.Lock()
_start_lock = threading.Lock()
_servers_started = False
_gemini_chat = {}
_gemini_lock = threading.Lock()
_ever_connected: bool = False
_last_client_disconnect_at: float = 0.0
_client_closed_beacon_at: float = 0.0
_live_clients_count: int = 0

# Limite padrão de corpo JSON; somente /api/chat aceita anexos de até 20 MB em base64.
_MAX_JSON_BODY = 256 * 1024
_MAX_CHAT_BODY = 28 * 1024 * 1024
_MAX_PROVIDER_IMPORT_BODY = 1024 * 1024

# Máximo de tentativas de reconexão quando o Google Gemini retorna service_unavailable.
# O intervalo aumenta 3 segundos a cada retry, com limite de 30 segundos.
MAX_UNAVAILABLE_RETRIES = 6


def _max_body_for_path(path: str | None) -> int:
    clean = (path or '').split('?', 1)[0]
    if clean == '/api/chat':
        return _MAX_CHAT_BODY
    if clean == '/api/config/provider-keys/import':
        return _MAX_PROVIDER_IMPORT_BODY
    return _MAX_JSON_BODY


def reset_client_lifecycle_state() -> None:
    global _ever_connected, _last_client_disconnect_at, _client_closed_beacon_at, _live_clients_count
    with _state_lock:
        _ever_connected = False
        _last_client_disconnect_at = 0.0
        _client_closed_beacon_at = 0.0
        _live_clients_count = 0


def has_active_clients() -> bool:
    with _state_lock:
        return bool(_clients) or _live_clients_count > 0


def record_client_closed() -> None:
    global _ever_connected, _client_closed_beacon_at
    with _state_lock:
        _ever_connected = True
        _client_closed_beacon_at = time.monotonic()


def should_auto_shutdown(grace_seconds: float = 4.0) -> bool:
    with _state_lock:
        if _clients or _live_clients_count > 0:
            return False
        now = time.monotonic()
        if _client_closed_beacon_at > 0 and (now - _client_closed_beacon_at) >= grace_seconds:
            return True
        if _ever_connected and _last_client_disconnect_at > 0 and (now - _last_client_disconnect_at) >= max(grace_seconds, 5.0):
            return True
        return False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def _log_failure(operation: str, exc: Exception) -> None:
    """Log fixed operation/category and exception type only, never exception text or traceback."""
    import elo_config
    _, category, _ = elo_config.classify_provider_error(exc)
    if category in ('internal', 'local-internal'):
        logger.error('[%s] failed (%s: %s)', operation, category, type(exc).__name__)
    else:
        logger.error('[%s] failed (%s)', operation, category)


def _is_client_disconnect(exc: BaseException) -> bool:
    return isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)) or (
        isinstance(exc, OSError) and getattr(exc, 'winerror', None) in (10053, 10054)
    )


def _api_failure(handler, operation: str, exc: Exception) -> None:
    import elo_config
    code, _, message = elo_config.classify_provider_error(exc)
    _log_failure(operation, exc)
    if _is_client_disconnect(exc):
        return
    try:
        _json_response(handler, 500, {
            'error': message,
            'code': code,
        })
    except Exception as send_exc:
        if not _is_client_disconnect(send_exc):
            raise


# ── Internal async helpers ────────────────────────────────────────────────────

async def _handler(ws: WebSocketServerProtocol) -> None:
    global _ever_connected, _last_client_disconnect_at, _client_closed_beacon_at, _active_persona
    from personas import persona_from_path
    path = getattr(getattr(ws, 'request', None), 'path', None) or getattr(ws, 'path', '/')
    persona_name = persona_from_path(path)
    with _state_lock:
        _client_personas[ws] = persona_name
        _active_persona = persona_name
        _clients.add(ws)
        _ever_connected = True
        _client_closed_beacon_at = 0.0
        _last_client_disconnect_at = 0.0
    try:
        # Send current state immediately so the UI is in sync on connect
        await ws.send(json.dumps({"state": _current_state, "muted": _muted}))
        # Keep connection alive; we don't expect messages from the browser
        await ws.wait_closed()
    finally:
        with _state_lock:
            _clients.discard(ws)
            _client_personas.pop(ws, None)
            if not _clients and _live_clients_count <= 0:
                _last_client_disconnect_at = time.monotonic()
async def _broadcast(state: str, muted: bool) -> None:
    if not _clients:
        return
    message = json.dumps({"state": state, "muted": muted})
    await asyncio.gather(
        *[ws.send(message) for ws in list(_clients)],
        return_exceptions=True,
    )


def _is_transient_bind_error(exc: OSError) -> bool:
    err_no = getattr(exc, "errno", None)
    win_err = getattr(exc, "winerror", None)
    return err_no in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", 10048), 48, 98, 10048) or win_err in (10048, 10013)


def _retry_bind_sync(factory, attempts: int = 12, delay: float = 0.15):
    for attempt in range(attempts):
        try:
            return factory()
        except OSError as exc:
            if attempt + 1 >= attempts or not _is_transient_bind_error(exc):
                raise
            time.sleep(delay)


async def _serve_ws_with_retry(ws_handler, port: int, max_size: int, attempts: int = 12, delay: float = 0.15) -> None:
    for attempt in range(attempts):
        try:
            async with websockets.serve(
                ws_handler,
                "127.0.0.1",
                port,
                process_request=_validate_ws_request,
                max_size=max_size,
            ):
                await asyncio.Future()  # run forever
            return
        except OSError as exc:
            if attempt + 1 >= attempts or not _is_transient_bind_error(exc):
                raise
            await asyncio.sleep(delay)


_cached_persona_tools: dict[str, list[Any]] = {}
_cached_persona_tools_lock = threading.Lock()


def _get_cached_persona_tools(persona: str) -> list[Any]:
    with _cached_persona_tools_lock:
        if persona not in _cached_persona_tools:
            import elo_tools
            import elo_memory
            tools = [elo_memory.bind_persona(tool, persona) for tool in elo_tools.get_all_tools()]
            def activate_persona(persona: str = "") -> str:
                """Alterna somente mediante pedido explícito do usuário: ultron ou jinx."""
                return set_active_persona(persona)
            tools.append(activate_persona)
            _cached_persona_tools[persona] = tools
        return list(_cached_persona_tools[persona])


async def _warmup_live_cache_async() -> None:
    """Pre-compila bindings de ferramentas e LiveConnectConfig em segundo plano para inicialização instantânea."""
    try:
        def _sync_warm():
            tools = _get_cached_persona_tools("elo")
            _ = _build_live_connect_config(
                voice="Enceladus",
                system_prompt="warmup",
                all_tools=tools,
                thinking_cfg=None,
                use_pt_br_hints=True,
            )
            logger.info("[live bridge] Cache de schemas e LiveConnectConfig pré-aquecido com sucesso (latência inicial otimizada).")
        await asyncio.to_thread(_sync_warm)
    except Exception as e:
        logger.debug("[live bridge] Warmup silencioso: %s", e)


async def _serve() -> None:
    asyncio.create_task(_warmup_live_cache_async())
    await _serve_ws_with_retry(_handler, PORT, max_size=64 * 1024)


def _validate_ws_request(connection, request):
    """Reject cross-site handshakes before the Live handler can call a provider."""
    hosts = request.headers.get_all('Host')
    origins = request.headers.get_all('Origin')
    authorities = _local_authorities(connection.local_address[1])
    allowed_origins = {'http://' + host for host in _local_authorities(HTTP_PORT)}
    if (len(hosts) != 1 or hosts[0] not in authorities or len(origins) != 1
            or origins[0] not in allowed_origins):
        return connection.respond(HTTPStatus.FORBIDDEN, 'Origem local obrigatoria.\n')
    return None


def _evaluate_conatus_turn(user_text: str) -> Optional[dict[str, Any]]:
    """Avalia o conteúdo da fala do usuário para evoluir o Conatus em tempo real e modular a voz."""
    if not user_text:
        return None
    import elo_conatus
    before = elo_conatus.get_vocal_tone_profile()
    updated = elo_conatus.evaluate_user_turn(user_text)
    if not updated:
        return None
    after = elo_conatus.get_vocal_tone_profile(updated)
    logger.info(
        "[conatus] Emoção atualizada: %s (%s/100, faixa=%s, delta=%+d)",
        after["emotion"],
        after["score"],
        after["mood_tier"],
        int(updated.get("last_delta", 0)),
    )
    if after["mood_tier"] != before["mood_tier"] or after["mood_tier"] == "baixo":
        return updated
    return None


class _ActiveLiveSession:
    def __init__(
        self,
        session: Any,
        loop: asyncio.AbstractEventLoop,
        persona: str = 'elo',
        send_lock: Optional[asyncio.Lock] = None,
    ) -> None:
        self.session = session
        self.loop = loop
        self.persona = 'jinx' if persona == 'jinx' else 'elo'
        self.send_lock = send_lock

    def inject_turns_threadsafe(self, turns: list[Any], turn_complete: bool = False) -> bool:
        if self.loop.is_closed():
            return False

        async def _do() -> None:
            try:
                if self.send_lock is not None:
                    async with self.send_lock:
                        await self.session.send_client_content(turns=turns, turn_complete=turn_complete)
                else:
                    await self.session.send_client_content(turns=turns, turn_complete=turn_complete)
                logger.info(
                    "[live bridge] Injetados %d turnos (%s, turn_complete=%s) na sessão de voz ativa",
                    len(turns),
                    self.persona,
                    turn_complete,
                )
            except Exception as e:
                logger.debug("[live bridge] Falha ao injetar turnos: %s", e)

        asyncio.run_coroutine_threadsafe(_do(), self.loop)
        return True


_MEDIA_TRANSPORT_CANONICAL_MAP: dict[str, str] = {
    **dict.fromkeys(("next", "proxima", "próxima", "pular", "avancar", "avançar", "skip"), "next"),
    **dict.fromkeys(("previous", "prev", "anterior", "voltar", "retroceder"), "previous"),
    **dict.fromkeys(("restart", "reiniciar"), "restart"),
    **dict.fromkeys(("pause", "pausar"), "pause"),
    **dict.fromkeys(("play", "resume", "continuar", "despausar"), "play"),
    "play_pause": "play_pause",
}


def _canonical_live_tool_signature(name: str, args: Optional[dict[str, Any]] = None) -> str:
    """Normaliza assinatura de tool_call para deduplicar repetições rápidas no Gemini Live."""
    safe_args = args or {}
    if name in ("control_music", "control_media_playback"):
        raw_act = str(safe_args.get("action") or "").strip().lower()
        canonical_act = _MEDIA_TRANSPORT_CANONICAL_MAP.get(raw_act)
        if canonical_act:
            return f"media_transport:{canonical_act}"

    # Browser / URL opening deduplication
    if name in ("open_browser_url", "browser_open_url", "browser_open"):
        import urllib.parse
        raw_target = str(safe_args.get("url") or safe_args.get("target") or "").strip()
        low_target = raw_target.lower()
        if "google.com/maps" in low_target or "maps.google" in low_target:
            query_str = ""
            if "query=" in low_target or "q=" in low_target:
                try:
                    parsed = urllib.parse.urlparse(raw_target)
                    qs = urllib.parse.parse_qs(parsed.query)
                    query_str = qs.get("query", [""])[0] or qs.get("q", [""])[0]
                except Exception:
                    pass
            clean_q = re.sub(r"[^\w\s]", "", (query_str or low_target).lower()).strip()
            clean_q = " ".join([w for w in clean_q.split() if w not in ("em", "de", "para", "no", "na", "o", "a", "sp", "brasil")])
            return f"browser_action:maps:{clean_q[:35]}"
        clean_target = re.sub(r"^https?://(www\.)?", "", low_target).rstrip("/")
        return f"browser_action:url:{clean_target[:45]}"

    # Planetary Map deduplication
    if name == "project_planetary_map":
        raw_loc = str(safe_args.get("location") or "").strip().lower()
        clean_loc = re.sub(r"[^\w\s]", "", raw_loc).strip()
        clean_loc = " ".join([w for w in clean_loc.split() if w not in ("em", "de", "para", "no", "na", "o", "a", "sp", "brasil")])
        raw_mode = str(safe_args.get("mode") or "globe").strip().lower()
        if raw_mode == "external":
            return f"browser_action:maps:{clean_loc[:35]}"
        return f"planetary_map:{raw_mode}:{clean_loc[:35]}"

    try:
        return f"{name}:{json.dumps(safe_args, sort_keys=True, ensure_ascii=False, default=str)}"
    except Exception:
        return f"{name}:{repr(safe_args)}"


def _format_live_history_turns_as_completed_context(recent_history: list[Any]) -> list[Any]:
    """Delimita turnos restaurados da memória para que a sessão Live não re-execute comandos antigos."""
    if not recent_history:
        return []
    from google.genai import types

    guard_user = types.Content(
        role="user",
        parts=[types.Part.from_text(
            text="[HISTÓRICO ANTERIOR JÁ CONCLUÍDO — apenas referência de memória; NÃO re-execute comandos antigos nem chame ferramentas a partir destes turnos passados.]"
        )],
    )
    guard_model = types.Content(
        role="model",
        parts=[types.Part.from_text(
            text="Entendido. Vou usar os turnos anteriores apenas como memória da conversa, sem repetir comandos antigos."
        )],
    )
    return [guard_user, guard_model, *recent_history]


def _build_live_startup_context_block(max_turns: int = 6) -> str:
    """Empacota documento recente, histórico enxuto e estado do painel no system_instruction.

    Evita enviar `send_client_content(..., turn_complete=False)` no início da sessão Live,
    o que na API Gemini Live pode deixar o turno de clientContent em aberto e travar o VAD de áudio.
    """
    sections: list[str] = []
    try:
        import elo_tools
        recent_doc = elo_tools.get_latest_uploaded_document_data()
        if recent_doc:
            doc_name = recent_doc.get("name", "arquivo")
            doc_size = recent_doc.get("size", 0)
            doc_summary = str(recent_doc.get("summary", "") or "")[:3500]
            sections.append(
                f"[DOCUMENTO RECENTEMENTE ANEXADO NO CHAT: '{doc_name}' ({doc_size} bytes)]\n"
                f"Se o usuário perguntar sobre este arquivo, use estas informações:\n{doc_summary}"
            )
    except Exception:
        pass

    try:
        import elo_memory
        recent_history = elo_memory.get_history_for_gemini(max_turns=max_turns)
        if recent_history:
            lines = [
                "[HISTÓRICO RECENTE JÁ CONCLUÍDO — apenas memória da conversa; NÃO re-execute comandos antigos nem chame ferramentas a partir destes turnos passados:]"
            ]
            for turn in recent_history:
                role = getattr(turn, "role", None) or (turn.get("role") if isinstance(turn, dict) else "user")
                speaker = "Usuário" if str(role).lower() == "user" else "Assistente"
                parts = getattr(turn, "parts", None) or (turn.get("parts") if isinstance(turn, dict) else [])
                chunks: list[str] = []
                for part in parts or []:
                    txt = getattr(part, "text", None) or (part.get("text") if isinstance(part, dict) else "")
                    if txt:
                        chunks.append(str(txt).strip())
                joined = " ".join(c for c in chunks if c)[:420]
                if joined:
                    lines.append(f"- {speaker}: {joined}")
            if len(lines) > 1:
                sections.append("\n".join(lines))
    except Exception:
        pass

    try:
        import elo_tools
        init_ui = elo_tools.get_ui_panel_state_snapshot()
        if init_ui.get("settings_open"):
            tab = init_ui.get("active_tab") or "general"
            hl = init_ui.get("highlight") or ""
            sections.append(
                f"[SINCRONIZAÇÃO DE INTERFACE]: O painel de Configurações JÁ ESTÁ ABERTO na tela agora "
                f"(aba='{tab}', destaque='{hl or 'nenhum'}'). NÃO pergunte se o usuário quer que você abra."
            )
    except Exception:
        pass

    if not sections:
        return ""
    return "\n\n--- CONTEXTO INICIAL DA SESSÃO LIVE (REFERÊNCIA PASSIVA) ---\n" + "\n\n".join(sections) + "\n"


_active_live_sessions: set[_ActiveLiveSession] = set()
_active_live_sessions_lock = threading.Lock()


def _register_live_session(bridge: _ActiveLiveSession) -> None:
    with _active_live_sessions_lock:
        _active_live_sessions.add(bridge)


def _unregister_live_session(bridge: _ActiveLiveSession) -> None:
    with _active_live_sessions_lock:
        _active_live_sessions.discard(bridge)


def _build_failover_event(next_entry: dict[str, Any], reason_code: str) -> dict[str, Any]:
    label = str(next_entry.get('label') or 'Reserva').strip() or 'Reserva'
    masked = str(next_entry.get('masked') or '').strip()
    reason_desc = (
        'cota/rate limit nos servidores do Google'
        if reason_code == 'rate_limit'
        else (
            'recusa de autenticação no servidor do Google'
            if reason_code == 'invalid_api_key'
            else 'sobrecarga nos servidores do Google'
        )
    )
    return {
        'type': 'api_key_failover',
        'label': label,
        'masked': masked,
        'reason': reason_code,
        'message': (
            f"A chave anterior sofreu {reason_desc}; o motor local do ULTRON continua operacional e alternou automaticamente para '{label}'."
        ),
    }


def _notify_active_live_provider_error(summary: str) -> int:
    """Informa à sessão Live ativa (sem expor segredos) que houve falha externa do Google enquanto o motor local segue saudável."""
    if not has_active_live_session():
        return 0
    try:
        from google.genai import types
        clean_msg = str(summary or "").strip()[:300]
        notice = (
            "[AVISO DE PROVEDOR PARA INFORMAR AO USUÁRIO COM NATURALIDADE]: "
            f"O teste/chamada à API do Google acabou de retornar: '{clean_msg}'. "
            "Avise de forma tranquila que o sistema/motor local do ULTRON está funcionando normalmente "
            "e que essa falha/sobrecarga veio dos servidores externos do Google Gemini (ou da chave testada)."
        )
        return broadcast_live_turns_threadsafe(
            [types.Content(role="user", parts=[types.Part.from_text(text=notice)])],
            turn_complete=True,
        )
    except Exception:
        return 0


def has_active_live_session(persona: str | None = None) -> bool:
    target = ('jinx' if persona == 'jinx' else 'elo') if persona is not None else None
    with _active_live_sessions_lock:
        for b in _active_live_sessions:
            if b.loop.is_closed():
                continue
            if target is None or b.persona == target:
                return True
    return False


def broadcast_live_turns_threadsafe(
    turns: list[Any],
    *,
    turn_complete: bool = False,
    persona: str | None = None,
) -> int:
    target = ('jinx' if persona == 'jinx' else 'elo') if persona is not None else None
    with _active_live_sessions_lock:
        bridges = [
            b for b in _active_live_sessions
            if not b.loop.is_closed() and (target is None or b.persona == target)
        ]
    delivered = 0
    for b in bridges:
        if b.inject_turns_threadsafe(turns, turn_complete=turn_complete):
            delivered += 1
    return delivered


def _is_ws_closed(ws: Any) -> bool:
    if getattr(ws, "closed", False):
        return True
    st = getattr(ws, "state", None)
    st_name = getattr(st, "name", str(st or "")).upper()
    return st_name in ("CLOSED", "CLOSING")


def _normalize_thinking_level(raw_level: Any) -> str:
    lvl = str(raw_level or "MEDIUM").strip().upper()
    return lvl if lvl in ("LOW", "MEDIUM", "HIGH") else "MEDIUM"


def _resolve_live_model_for_thinking(base_model: str | None, thinking_level: str | None) -> str:
    from gemini_models import LIVE_MODEL
    return LIVE_MODEL


def _model_supports_live_thinking_level(target_model: str | None) -> bool:
    return False


def _build_live_model_chain(primary_model: str | None) -> list[str]:
    from gemini_models import LIVE_MODEL
    return [LIVE_MODEL]


async def _live_handler(ws: WebSocketServerProtocol) -> None:
    global _ever_connected, _last_client_disconnect_at, _client_closed_beacon_at, _live_clients_count
    with _state_lock:
        _live_clients_count += 1
        _ever_connected = True
        _client_closed_beacon_at = 0.0
    try:
        import elo_memory
        from personas import persona_from_path
        request_path = getattr(getattr(ws, 'request', None), 'path', None) or getattr(ws, 'path', '/')
        with elo_memory.persona_scope(persona_from_path(request_path)):
            await _live_handler_scoped(ws)
    except websockets.exceptions.ConnectionClosed as cc:
        if not _is_ws_closed(ws):
            import elo_config
            code, _, message = elo_config.classify_provider_error(cc, context='live')
            _log_failure('live', cc)
            try:
                await ws.send(json.dumps({'type': 'error', 'code': code, 'message': message}))
            except Exception:
                pass
    except Exception as exc:
        import elo_config
        code, _, message = elo_config.classify_provider_error(exc, context='live')
        _log_failure('live', exc)
        try:
            await ws.send(json.dumps({'type': 'error', 'code': code, 'message': message}))
        except Exception:
            pass
    finally:
        with _state_lock:
            _live_clients_count = max(0, _live_clients_count - 1)
            if not _clients and _live_clients_count <= 0:
                _last_client_disconnect_at = time.monotonic()
        set_state('idle')


_LIVE_ASR_VOCABULARY = ["ULTRON", "JINX", "Conatus", "MCP", "Google AI Studio"]
_LIVE_ASR_CORE_NAMES = ["ULTRON", "JINX"]

_HALLUCINATED_VOCAB_PREFIX_RE = re.compile(
    r"^\s*(?:(?:ultron\s+jinx|elo\s+jinx)"
    r"(?:\s+conatus\s+mcp\s+google\s+ai\s+studio)?[\s,.:;!?-]+)+",
    re.IGNORECASE,
)

_ELO_COMMAND_VERBS = (
    r"verifica|mostra|abre|fecha|pula|volta|toca|pesquisa|roda|como|qual|me\b|"
    r"coloca|tira|agenda|marca|anota|cria|envia|manda|l[êe]|projeta|minimiza|"
    r"maximiza|aumenta|abaixa|diminui|pausa|continua|muta|desmuta|ativa|desativa|"
    r"tudo\b|bom\b|boa\b|o\s+que\b|cad[êe]\b|pode\b|chama\b|fala\b|diz\b|me\s+fala\b"
)

_GREETING_VOCATIVES = r"oi|ol[áa]|e\s+a[íi]|fala|tchau|valeu|obrigad[oa]|bora|ei|hey|salve|bom\s+dia|boa\s+tarde|boa\s+noite"


def normalize_live_user_transcription(text: str) -> str:
    """Corrige deslizes fonéticos comuns do transcritor lateral (ASR) para ULTRON, JINX e termos próprios."""
    raw = str(text or "")
    if not raw.strip():
        return raw
    fixed = _HALLUCINATED_VOCAB_PREFIX_RE.sub("", raw).strip() or raw

    # 1. Termos próprios do ecossistema ULTRON
    fixed = re.sub(r"\bconat(?:o|os|us|u)\b", "Conatus", fixed, flags=re.IGNORECASE)
    fixed = re.sub(r"\bc[óo]dice\b", "Codex", fixed, flags=re.IGNORECASE)

    # 2. 'Yellow' / 'Yelo' / 'Ielo' / 'Élo' -> 'ULTRON'
    # Preserva contextos legítimos de cor ('cor yellow') e música ('toca Yellow do Coldplay', 'Yellow Submarine')
    _yellow_blocked_before_re = re.compile(
        r"(?:cor|tom|m[úu]sica|can[çc][ãa]o|faixa|toca|tocar|ouvir|coldplay|"
        r"amarelo|verde|azul|vermelho|preto|branco|cinza|laranja)\s+(?:a\s+|o\s+|de\s+|do\s+)?$",
        flags=re.IGNORECASE,
    )
    _yellow_blocked_after_re = re.compile(
        r"^\s+(?:submarine|brick|card|pages|coldplay)\b",
        flags=re.IGNORECASE,
    )
    if not re.search(r"\bcoldplay\b", fixed, flags=re.IGNORECASE):
        def _replace_yellow_match(m: re.Match) -> str:
            before = fixed[: m.start()]
            after = fixed[m.end() :]
            if before.endswith("-") or _yellow_blocked_before_re.search(before) or _yellow_blocked_after_re.search(after):
                return m.group(0)
            return "ULTRON"

        fixed = re.sub(
            r"\b(?:yellow|yelo|ielo)\b",
            _replace_yellow_match,
            fixed,
            flags=re.IGNORECASE,
        )

    # 3. 'Hello' / 'Helo' / 'Helô' / 'Hélo' -> 'ULTRON' em contextos vocativos / PT-BR (preserva 'Hello World')
    _helo_variants = r"(?:h[eé]llo|h[eé]l[oô])"
    fixed = re.sub(
        rf"^\s*{_helo_variants}(?!\s+world\b)(?=\s*[,!?:]|\s+(?:{_ELO_COMMAND_VERBS}))",
        "ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        rf"\b({_GREETING_VOCATIVES})(\s*,?\s+){_helo_variants}(?!\s+world\b)\b",
        r"\1\2ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        rf"\b(chama|cad[êe]|passa\s+pr[oa]|falar\s+com|conversar\s+com|volta\s+pr[oa])(\s+o\s+){_helo_variants}\b",
        r"\1\2ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(rf"(,\s*){_helo_variants}(\s*[?!.]+\s*)$", r"\1ULTRON\2", fixed, flags=re.IGNORECASE)

    # 4. 'Hélio' / 'Helio' -> 'ULTRON' em vocativos e comandos (preserva 'átomo de Hélio', 'gás hélio', 'balão de hélio')
    fixed = re.sub(
        rf"^\s*h[ée]lio(?=\s*[,!?:]|\s+(?:{_ELO_COMMAND_VERBS}))",
        "ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        rf"\b({_GREETING_VOCATIVES})(\s*,?\s+)h[ée]lio\b",
        r"\1\2ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        r"\b(chama|cad[êe]|passa\s+pr[oa]|falar\s+com|conversar\s+com|volta\s+pr[oa])(\s+o\s+)h[ée]lio\b",
        r"\1\2ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(r"(,\s*)h[ée]lio(\s*[?!.]+\s*)$", r"\1ULTRON\2", fixed, flags=re.IGNORECASE)

    # 5. 'Alô' -> 'ULTRON' somente quando for comando direto explícito
    fixed = re.sub(
        r"^\s*al[ôo]\s*,\s*(?=(?:verifica|mostra|abre|fecha|pula|volta|toca|pesquisa|roda|coloca|tira|agenda|marca|anota|cria|envia|projeta|minimiza|maximiza)\b)",
        "ULTRON, ",
        fixed,
        flags=re.IGNORECASE,
    )

    # 6. 'UOL' -> 'ULTRON' somente em contextos de assistente/chat/widget (preserva 'notícias do UOL', 'site UOL')
    fixed = re.sub(
        r"\b(oi|ol[áa]|fala|e\s+a[íi]|chama\s+o|chat\s+do|app\s+do|widget\s+do|painel\s+do)(\s*,?\s+)uol\b",
        r"\1\2ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )

    fixed = re.sub(
        rf"^\s*jinks(?=\s*[,!?:]|\s+(?:{_ELO_COMMAND_VERBS}))",
        "JINX",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        rf"\b({_GREETING_VOCATIVES})(\s*,?\s+)jinks\b",
        r"\1\2JINX",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        r"\b(chama|cad[êe]|passa\s+pr[oa]|troca\s+pr[oa]|fala\s+com|falar\s+com|conversar\s+com|volta\s+pr[oa])(\s+a\s+)jinks\b",
        r"\1\2JINX",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(r"(,\s*)jinks(\s*[?!.]+\s*)$", r"\1JINX\2", fixed, flags=re.IGNORECASE)

    # 8. Correção de troca/chamada para o ULTRON (funciona em QUALQUER persona ativa)
    # Ex: 'chama o ela', 'volta pro ela', 'fala com o ela' -> 'ULTRON'
    fixed = re.sub(
        r"\b(volta|passa|passa\s+a\s+vez|devolve)\s+(pr[o]|para\s+o)\s+ela\b",
        r"\1 \2 ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )
    fixed = re.sub(
        r"\b(chama|fala\s+com|falar\s+com|conversar\s+com)\s+o\s+ela\b",
        r"\1 o ULTRON",
        fixed,
        flags=re.IGNORECASE,
    )

    # 9. Deslizes dependentes da persona ativa (vocativo cuidadoso sem capturar pronomes normais)
    active_persona = get_active_persona()
    if active_persona == "elo":
        def _replace_end_ela(match: re.Match) -> str:
            prefix = match.group(1)
            punct = match.group(2)
            words = re.findall(r"\b\w+\b", prefix)
            last_word = words[-1].lower() if words else ""
            blocked_prepositions = {"com", "pra", "para", "pro", "de", "da", "do", "dela", "dele", "por", "em", "sem", "sobre", "viu", "olha", "deixa", "chama"}
            if last_word in blocked_prepositions:
                return match.group(0)
            return f"{prefix}, ULTRON{punct}"

        fixed = re.sub(
            r"^(.*),\s*ela(\s*[?!.]+\s*)$",
            _replace_end_ela,
            fixed,
            flags=re.IGNORECASE,
        )
        fixed = re.sub(
            rf"^\s*(oi|ol[áa]|e\s+a[íi]|hey|ei|salve)(\s*,?\s+)ela\b",
            r"\1\2ULTRON",
            fixed,
            flags=re.IGNORECASE,
        )
        fixed = re.sub(
            rf"^\s*ela(\s*,\s*)(?=(?:{_ELO_COMMAND_VERBS}))",
            r"ULTRON\1",
            fixed,
            flags=re.IGNORECASE,
        )
        fixed = re.sub(
            r"\b(tchau\s*,?\s*)ela(?=\s+pode\s+(?:desligar|encerrar|fechar|parar)\b)",
            r"\1ULTRON",
            fixed,
            flags=re.IGNORECASE,
        )
    return fixed


def _build_live_transcription_config(use_pt_br_hints: bool = True) -> Any:
    """Constrói AudioTranscriptionConfig em pt-BR focado na transcrição natural sem polarização forçada de vocabulário."""
    from google.genai import types
    if not use_pt_br_hints:
        return types.AudioTranscriptionConfig()
    return types.AudioTranscriptionConfig(
        language_codes=["pt-BR"],
    )


def _build_live_connect_config(
    *,
    voice: str,
    system_prompt: str,
    all_tools: list[Any],
    thinking_cfg: Any,
    use_pt_br_hints: bool = True,
) -> Any:
    from google.genai import types
    transcription_cfg = _build_live_transcription_config(use_pt_br_hints=use_pt_br_hints)
    realtime_cfg = types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(
            disabled=False,
            start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
            end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
            prefix_padding_ms=360,
            silence_duration_ms=750,
        )
    )
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=system_prompt,
        tools=all_tools,
        thinking_config=thinking_cfg,
        input_audio_transcription=transcription_cfg,
        output_audio_transcription=types.AudioTranscriptionConfig(
            language_codes=["pt-BR"]
        ) if use_pt_br_hints else types.AudioTranscriptionConfig(),
        speech_config=types.SpeechConfig(
            language_code="pt-BR",
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=voice[:1].upper() + voice[1:]
                )
            ),
        ),
        realtime_input_config=realtime_cfg,
        context_window_compression=types.ContextWindowCompressionConfig(
            trigger_tokens=100_000,
            sliding_window=types.SlidingWindow(target_tokens=80_000),
        ),
    )


def _is_live_thought_part(part: Any) -> bool:
    """Identifica partes internas de raciocínio (thought=True) para não vazar na interface."""
    return bool(getattr(part, "thought", False))


def _normalize_speech_tokens(text: str) -> list[str]:
    cleaned = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.findall(r"[a-z0-9]+", cleaned)


_AUDIO_STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas",
    "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
    "por", "pelo", "pela", "pelos", "pelas", "para", "pra", "com",
    "e", "ou", "mas", "que", "se", "eu", "ele", "ela", "voce", "nos"
}

_COMMON_COMMAND_WHITELIST = {
    "aumenta o volume", "abaixa o volume", "diminui o volume",
    "mais alto", "mais baixo", "pausa", "pause", "continua", "continuar",
    "play", "parar", "para", "proxima", "anterior", "muda de musica",
    "sim", "nao", "claro", "com certeza", "ola", "oi", "ola ultron", "oi ultron", "ola jinx", "oi jinx", "ola elo", "oi elo",
    "boa tarde", "bom dia", "boa noite"
}


def detect_live_audio_anomaly(
    user_text: str = "",
    recent_assistant_text: str = "",
    recent_user_turns: Optional[list[str]] = None,
    device_label: str = "",
    telemetry: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Detecta retorno acústico (eco da própria voz do ULTRON/JINX), repetição no microfone ou microfone de webcam degradado."""
    import elo_doctor

    is_webcam = elo_doctor.is_webcam_mic_label(device_label)
    u_tokens = _normalize_speech_tokens(user_text)
    a_tokens = _normalize_speech_tokens(recent_assistant_text)
    norm_u = " ".join(u_tokens)
    mic_protected = bool((telemetry or {}).get("mic_protected", False))

    # 1. Eco acústico: microfone captou a fala recente do próprio ULTRON/JINX
    # Se o usuário estiver em Modo Protegido (Anti Retorno Mic), o áudio do mic físico
    # é silenciado digitalmente durante a fala do assistente, descartando falso eco.
    if not mic_protected and len(u_tokens) >= 6 and len(a_tokens) >= 6:
        u_meaningful = [t for t in u_tokens if t not in _AUDIO_STOPWORDS]
        a_meaningful = [t for t in a_tokens if t not in _AUDIO_STOPWORDS]
        if len(u_meaningful) >= 4 and len(a_meaningful) >= 4:
            a_grams_6 = {tuple(a_tokens[i : i + 6]) for i in range(len(a_tokens) - 5)}
            u_grams_6 = {tuple(u_tokens[i : i + 6]) for i in range(len(u_tokens) - 5)}
            ngram_hit = bool(a_grams_6 & u_grams_6)
            overlap = sum(1 for tok in u_meaningful if tok in set(a_meaningful)) / max(1, len(u_meaningful))
            if ngram_hit or (overlap >= 0.85 and len(u_meaningful) >= 6):
                return {
                    "issue_type": "echo_feedback",
                    "is_webcam_mic": is_webcam,
                    "device_label": device_label,
                    "detail": (
                        f"Microfone ({device_label or 'entrada padrão'}) captou o retorno de áudio da própria voz do ULTRON/JINX "
                        "(eco acústico persistente nas caixas de som)."
                    ),
                    "agent_instruction": (
                        "Avise gentilmente ao usuário em português claro, começando com algo natural como "
                        "'Olha, o microfone não está muito bem — estou ouvindo o retorno da minha própria voz com eco', "
                        "e sugira usar fone de ouvido, afastar o microfone de webcam das caixas ou abaixar um pouco o volume."
                    ),
                }

    # 2. Repetição gaguejada/duplicada dentro da mesma transcrição (ex.: "jinx abre o youtube jinx abre o youtube")
    if len(u_tokens) >= 8 and norm_u not in _COMMON_COMMAND_WHITELIST:
        repeated_block = False
        max_span = min(len(u_tokens) // 2, 10)
        for span in range(4, max_span + 1):
            for start in range(0, len(u_tokens) - (2 * span) + 1):
                if u_tokens[start : start + span] == u_tokens[start + span : start + (2 * span)]:
                    repeated_block = True
                    break
            if repeated_block:
                break
        if repeated_block:
            return {
                "issue_type": "mic_repetition",
                "is_webcam_mic": is_webcam,
                "device_label": device_label,
                "detail": (
                    f"Microfone ({device_label or 'entrada padrão'}) está enviando áudio duplicado/repetido na captura."
                ),
                "agent_instruction": (
                    "Avise gentilmente ao usuário com algo como 'Olha, o microfone não está muito bem — "
                    "sua fala está chegando repetida por aqui"
                    + (" (percebi que você está usando microfone de webcam)'" if is_webcam else "'")
                    + " e recomende testar um headset ou microfone dedicado."
                ),
            }

    # 3. Mesma fala do usuário repetida seguidamente em turnos consecutivos (sintoma típico de eco/mic de webcam)
    if len(u_tokens) >= 4 and recent_user_turns and norm_u not in _COMMON_COMMAND_WHITELIST:
        prev_matches = sum(1 for t in recent_user_turns[-2:] if " ".join(_normalize_speech_tokens(t)) == norm_u)
        if prev_matches >= 2:  # Exige pelo menos 2 turnos repetidos idênticos
            return {
                "issue_type": "webcam_mic_degraded" if is_webcam else "mic_repetition",
                "is_webcam_mic": is_webcam,
                "device_label": device_label,
                "detail": f"Microfone ({device_label or 'padrão'}) repetiu exatamente a mesma frase consecutivamente.",
                "agent_instruction": (
                    "Avise gentilmente ao usuário: 'Olha, o microfone não está muito bem — o áudio repetiu de novo', "
                    "recomendando verificar se o microfone da webcam não está com eco ou trocar para um fone/microfone dedicado."
                ),
            }

    # 4. Telemetria de sinal ruim do navegador (clipping extremo ou ruído em webcam mic)
    if telemetry:
        clipping_rate = float(telemetry.get("clipping_rate") or 0.0)
        echo_leakage = bool(telemetry.get("echo_leakage", False))
        interrupted_burst = int(telemetry.get("interrupted_burst") or 0)
        # Só acusa se não estiver em modo protegido e houver clipping muito alto (> 0.25) ou webcam com vazamento contínuo
        if clipping_rate >= 0.25 or (not mic_protected and is_webcam and (echo_leakage and interrupted_burst >= 3)):
            return {
                "issue_type": "webcam_mic_degraded" if is_webcam else "poor_mic_signal",
                "is_webcam_mic": is_webcam,
                "device_label": device_label,
                "detail": (
                    f"Captação degradada no dispositivo '{device_label or 'microfone'}' "
                    f"(clipping={clipping_rate:.2f}, echo_leakage={echo_leakage}, interrupções={interrupted_burst})."
                ),
                "agent_instruction": (
                    "Avise gentilmente ao usuário: 'Olha, o microfone não está muito bem — estou notando chiado/retorno no áudio', "
                    "sugerindo reduzir o volume das caixas ou usar fone de ouvido."
                ),
            }

    return None


def _is_transcription_config_error(exc: Exception) -> bool:
    low = str(exc or "").lower()
    return any(tok in low for tok in ("language_codes", "custom_vocabulary", "audio_transcription", "audiotranscriptionconfig"))


async def _live_handler_scoped(ws: WebSocketServerProtocol) -> None:
    import base64
    from urllib.parse import parse_qs, urlsplit

    from google import genai
    from google.genai import types
    from chatbot_gemini_text import load_env_file

    load_env_file()
    from personas import persona_from_path, persona_voice
    request_path = getattr(getattr(ws, 'request', None), 'path', None) or getattr(ws, 'path', '/')
    persona = persona_from_path(request_path)
    duo_transcription = parse_qs(urlsplit(request_path).query).get("duo") == ["1"]
    set_active_persona(persona)
    api_key = (
        os.environ.get("ELO_GOOGLE_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
    )
    if not api_key:
        await ws.send(json.dumps({"type": "error", "message": "Chave Gemini nao configurada."}))
        return

    from chatbot_gemini_text import load_system_prompt
    import elo_config
    import elo_memory
    from datetime import datetime

    try:
        _app_meta_init = elo_config.get_config()
    except Exception:
        _app_meta_init = {}
    configured_thinking_level = _normalize_thinking_level(
        _app_meta_init.get("thinking_level") or os.environ.get("ELO_THINKING_LEVEL", "MEDIUM")
    )
    raw_primary_model = os.environ.get("ELO_GEMINI_MODEL") or _app_meta_init.get("live_model") or "gemini-3.8-live"
    primary_model = _resolve_live_model_for_thinking(raw_primary_model, configured_thinking_level)
    live_model_chain = _build_live_model_chain(primary_model)
    model_idx = 0
    model = live_model_chain[model_idx]
    voice = os.environ.get("ELO_LIVE_VOICE", "Enceladus")
    voice = persona_voice(persona, voice)

    if duo_transcription:
        system_prompt = "Este canal serve apenas para transcrever a fala do usuário. Encerre cada turno com a menor resposta possível."
        all_tools = []
    else:
        system_prompt = load_system_prompt(persona) + _build_live_startup_context_block(max_turns=6)
        all_tools = _get_cached_persona_tools(persona)

    def _make_thinking_cfg(target_model: str, allow_thinking: bool) -> Any:
        if not allow_thinking or not _model_supports_live_thinking_level(target_model):
            return None
        try:
            app_meta = elo_config.get_config()
            configured_level = _normalize_thinking_level(
                app_meta.get("thinking_level") or os.environ.get("ELO_THINKING_LEVEL", "MEDIUM")
            )
            thinking_level_enum = getattr(types.ThinkingLevel, configured_level, types.ThinkingLevel.MEDIUM)
            return types.ThinkingConfig(
                thinking_level=thinking_level_enum,
                include_thoughts=False,
            )
        except Exception as th_err:
            logger.debug("[live bridge] ThinkingConfig indisponível: %s", th_err)
            return None

    allow_thinking = True
    use_pt_br_hints = True
    thinking_cfg = _make_thinking_cfg(model, allow_thinking)
    logger.info(
        "[live bridge] Sessão Live preparada | modelo=%s | thinking_level=%s | thinking_ativo=%s",
        model,
        configured_thinking_level,
        bool(thinking_cfg),
    )
    config = _build_live_connect_config(
        voice=voice,
        system_prompt=system_prompt,
        all_tools=all_tools,
        thinking_cfg=thinking_cfg,
        use_pt_br_hints=use_pt_br_hints,
    )

    set_state("listening")
    seen_keys: set[str] = {api_key}
    current_key = api_key
    is_reconnect = False
    rapid_reconnects = 0
    unavailable_retries = 0
    unavailable_bank_cooldowns = 0  # conta quantas vezes já esgotamos TODAS as chaves por sobrecarga

    while True:
        session_started_at = time.monotonic()
        client = genai.Client(http_options={"api_version": "v1beta"}, api_key=current_key)
        try:
            if duo_transcription:
                outcome = await _run_duo_transcription(ws, client, model, config, is_reconnect)
            elif is_reconnect:
                outcome = await _run_live_session_once(
                    ws, client, model, config, persona, voice, is_reconnect=True
                )
            else:
                outcome = await _run_live_session_once(
                    ws, client, model, config, persona, voice
                )
            if outcome == "upstream_closed":
                if _is_ws_closed(ws):
                    break
                elapsed = time.monotonic() - session_started_at
                if elapsed > 15.0:
                    rapid_reconnects = 0
                rapid_reconnects += 1
                if rapid_reconnects > 4:
                    raise RuntimeError("Conexão Live encerrada repetidamente pelo Google.")
                logger.warning(
                    "[live bridge] Sessão Live encerrada pelo Google (%.1fs); reconectando silenciosamente (tentativa %d/4, modelo=%s).",
                    elapsed,
                    rapid_reconnects,
                    model,
                )
                try:
                    await ws.send(json.dumps({
                        "type": "live_reconnecting",
                        "model": model,
                        "attempt": rapid_reconnects,
                    }))
                except Exception:
                    break
                is_reconnect = True
                await asyncio.sleep(min(0.4 * rapid_reconnects, 2.0))
                continue
            break
        except Exception as exc:
            if isinstance(exc, websockets.exceptions.ConnectionClosed) and _is_ws_closed(ws):
                break
            low_exc = str(exc or "").lower()
            code, _, _ = elo_config.classify_provider_error(exc, context='live')
            if (
                thinking_cfg
                and code not in ('invalid_api_key', 'missing_api_key', 'rate_limit')
                and any(w in low_exc for w in ("thinking", "unsupported", "1007", "not supported"))
            ):
                if "extended-thinking" in str(model or "").lower() and model_idx + 1 < len(live_model_chain):
                    model_idx += 1
                    model = live_model_chain[model_idx]
                    logger.warning(
                        "[live bridge] Endpoint extended-thinking rejeitou parâmetros (%s); descendo para %s.",
                        exc,
                        model,
                    )
                    thinking_cfg = _make_thinking_cfg(model, allow_thinking)
                else:
                    logger.warning("[live bridge] Endpoint Live rejeitou parâmetros de thinking (%s); reconectando sem thinking.", exc)
                    allow_thinking = False
                    thinking_cfg = None
                config = _build_live_connect_config(
                    voice=voice,
                    system_prompt=system_prompt,
                    all_tools=all_tools,
                    thinking_cfg=thinking_cfg,
                    use_pt_br_hints=use_pt_br_hints,
                )
                continue
            if use_pt_br_hints and _is_transcription_config_error(exc):
                logger.warning("[live bridge] Endpoint rejeitou parâmetros pt-BR de transcrição (%s); ativando fallback padrão.", exc)
                use_pt_br_hints = False
                config = _build_live_connect_config(
                    voice=voice,
                    system_prompt=system_prompt,
                    all_tools=all_tools,
                    thinking_cfg=thinking_cfg,
                    use_pt_br_hints=False,
                )
                continue
            # ── 1. Sobrecarga temporária do Google (service_unavailable) ──
            if code == 'service_unavailable' and unavailable_retries < MAX_UNAVAILABLE_RETRIES:
                if _is_ws_closed(ws):
                    break
                unavailable_retries += 1
                backoff = min(3 * unavailable_retries, 30)
                await ws.send(json.dumps({
                    "type": "live_reconnecting", "model": model, "attempt": unavailable_retries,
                }))
                await asyncio.sleep(backoff)
                if _is_ws_closed(ws):
                    break
                continue

            # ── 2. Failover de chave API (rate_limit / invalid / service_unavailable esgotado) ──
            if code in ('rate_limit', 'invalid_api_key'):
                nxt = elo_config.failover_to_next_api_key(
                    current_key, reason_code=code, excluded_keys=seen_keys,
                )
                if nxt and nxt.get('key') and nxt['key'] not in seen_keys:
                    seen_keys.add(nxt['key'])
                    current_key = nxt['key']
                    model_idx = 0
                    model = live_model_chain[model_idx]
                    thinking_cfg = _make_thinking_cfg(model, allow_thinking)
                    config = _build_live_connect_config(
                        voice=voice,
                        system_prompt=system_prompt,
                        all_tools=all_tools,
                        thinking_cfg=thinking_cfg,
                        use_pt_br_hints=use_pt_br_hints,
                    )
                    with _gemini_lock:
                        _gemini_chat.clear()
                    send_event(_build_failover_event(nxt, code))
                    continue

            if code == 'service_unavailable' and unavailable_retries >= MAX_UNAVAILABLE_RETRIES:
                # Esgotou retries de service_unavailable; tenta próxima chave antes de fallback de modelo
                nxt = elo_config.failover_to_next_api_key(
                    current_key, reason_code=code, excluded_keys=seen_keys,
                )
                if nxt and nxt.get('key') and nxt['key'] not in seen_keys:
                    seen_keys.add(nxt['key'])
                    current_key = nxt['key']
                    model_idx = 0
                    model = live_model_chain[model_idx]
                    unavailable_retries = 0  # reseta para nova chave
                    thinking_cfg = _make_thinking_cfg(model, allow_thinking)
                    config = _build_live_connect_config(
                        voice=voice,
                        system_prompt=system_prompt,
                        all_tools=all_tools,
                        thinking_cfg=thinking_cfg,
                        use_pt_br_hints=use_pt_br_hints,
                    )
                    with _gemini_lock:
                        _gemini_chat.clear()
                    send_event(_build_failover_event(nxt, code))
                    continue
                else:
                    # Todas as chaves do banco já retornaram sobrecarga do Google agora.
                    # Trocar de chave não ajuda (o problema é do modelo, não da chave),
                    # então em vez de derrubar a sessão Live e recomeçar o ciclo inteiro
                    # em segundos, aguardamos um resfriamento crescente e tentamos de novo
                    # com as mesmas chaves, sem reiniciar a sessão de voz.
                    unavailable_bank_cooldowns += 1
                    cooldown_s = min(45 * unavailable_bank_cooldowns, 180)
                    logger.warning(
                        "[live bridge] Todas as chaves do banco retornaram sobrecarga do Google; "
                        "aguardando %ss antes de tentar novamente (ciclo %d).",
                        cooldown_s, unavailable_bank_cooldowns,
                    )
                    try:
                        await ws.send(json.dumps({
                            "type": "live_reconnecting",
                            "model": model,
                            "cooldown_s": cooldown_s,
                        }))
                    except Exception:
                        pass
                    await asyncio.sleep(cooldown_s)
                    if _is_ws_closed(ws):
                        break
                    seen_keys = {current_key}
                    unavailable_retries = 0
                    continue

            # ── 3. Fallback entre modelos (inclui service_unavailable após esgotar chaves) ──
            is_model_recoverable = (
                code in ('rate_limit', 'service_unavailable')
                or any(tok in low_exc for tok in ("1008", "1011", "not found", "not supported for bidi", "quota", "overloaded", "unavailable"))
            )
            if code != 'invalid_api_key' and is_model_recoverable and model_idx + 1 < len(live_model_chain):
                prev_model = model
                model_idx += 1
                model = live_model_chain[model_idx]
                thinking_cfg = _make_thinking_cfg(model, allow_thinking)
                config = _build_live_connect_config(
                    voice=voice,
                    system_prompt=system_prompt,
                    all_tools=all_tools,
                    thinking_cfg=thinking_cfg,
                    use_pt_br_hints=use_pt_br_hints,
                )
                logger.warning("[live fallback] %s -> %s (%s)", prev_model, model, code)
                try:
                    await ws.send(json.dumps({
                        "type": "live_reconnecting",
                        "model": model,
                        "fallback_from": prev_model,
                    }))
                except Exception:
                    break
                is_reconnect = True
                continue
            raise
        finally:
            try:
                close_fn = getattr(client, "close", None)
                if callable(close_fn):
                    close_fn()
            except Exception:
                pass
    set_state("idle")


async def _run_duo_transcription(ws, client, model, config, reconnected):
    import base64
    from google.genai import types

    async with client.aio.live.connect(model=f"models/{model.removeprefix('models/')}", config=config) as session:
        await ws.send(json.dumps({"type": "ready", "reconnected": reconnected}))

        async def send_audio():
            async for raw in ws:
                message = json.loads(raw)
                if message.get("type") == "audio" and message.get("data"):
                    audio = base64.b64decode(message["data"])
                    await session.send_realtime_input(audio=types.Blob(data=audio, mime_type="audio/pcm;rate=16000"))
            return "browser_closed"

        async def read_transcript():
            while True:
                received = False
                parts = []
                async for message in session.receive():
                    received = True
                    if getattr(message, "go_away", None):
                        return "upstream_closed"
                    content = message.server_content
                    if not content:
                        continue
                    if content.input_transcription and content.input_transcription.text:
                        parts.append(content.input_transcription.text)
                    if content.turn_complete:
                        text = normalize_live_user_transcription("".join(parts).strip())
                        parts.clear()
                        if text:
                            await ws.send(json.dumps({"type": "duo_transcript", "text": text}, ensure_ascii=False))
                if not received:
                    return "upstream_closed"

        tasks = [asyncio.create_task(send_audio()), asyncio.create_task(read_transcript())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            return next(task for task in tasks if task in done).result()
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def _run_live_session_once(
    ws: WebSocketServerProtocol,
    client: Any,
    model: str,
    config: Any,
    persona: str,
    voice: str,
    *,
    is_reconnect: bool = False,
) -> str:
    import base64
    from google.genai import types
    import elo_memory
    import elo_tools

    bridge: Optional[_ActiveLiveSession] = None
    send_lock = asyncio.Lock()
    try:
        async with client.aio.live.connect(model=f"models/{model}" if not model.startswith("models/") else model, config=config) as session:
            bridge = _ActiveLiveSession(
                session,
                asyncio.get_running_loop(),
                persona=persona,
                send_lock=send_lock,
            )
            _register_live_session(bridge)
            _live_loop = bridge.loop

            # Envia confirmação de conexão Live para o frontend sair do estado "thinking"
            try:
                asyncio.run_coroutine_threadsafe(
                    ws.send(json.dumps({"type": "ready"}, ensure_ascii=False)),
                    _live_loop,
                )
            except Exception:
                pass

            # Contexto inicial (histórico, documento e painel) já foi injetado no system_instruction
            # antes da conexão, mantendo o canal realtimeInput 100% limpo e sem travamento de VAD.
            last_reported_ui_sig = None
            try:
                import elo_tools
                init_ui = elo_tools.get_ui_panel_state_snapshot()
                if init_ui.get("settings_open"):
                    tab = init_ui.get("active_tab") or "general"
                    hl = init_ui.get("highlight") or ""
                    last_reported_ui_sig = (True, tab, hl)
            except Exception:
                pass

            def _live_hud_cb(q: str, res: list) -> None:
                send_event({"type": "web_search_hud", "query": q, "results": res})

            def _live_time_hud_cb(hora: str, seg: str, data: str) -> None:
                send_event({"type": "time_hud", "time": hora, "seconds": seg, "date": data})

            def _live_file_action_cb(action_type: str, action_data: dict) -> None:
                send_event({"type": "file_action_hud", "action": action_type, "data": action_data})

            def _live_sports_hud_cb(payload: dict) -> None:
                send_event({
                    "type": "sports_hud",
                    "league": payload.get("league"),
                    "matches": payload.get("matches", []),
                    "query": payload.get("query", ""),
                    "queried_at": payload.get("queried_at", ""),
                    "message": payload.get("message", ""),
                    "partial": payload.get("partial", False),
                })

            def _live_image_hud_cb(payload: dict) -> None:
                send_event({"type": "image_hud", **payload})

            def _live_news_hud_cb(payload: dict) -> None:
                send_event({"type": "news_hud", **payload})

            def _live_local_media_hud_cb(payload: dict) -> None:
                send_event({"type": "local_media_hud", **payload})

            def _live_face_morph_cb(active: bool) -> None:
                send_event({"type": "face_morph", "active": active})

            def _live_smart_home_hud_cb(payload: dict) -> None:
                send_event({"type": "smart_home_hud", **payload})

            def _live_server_telemetry_hud_cb(payload: dict) -> None:
                send_event({"type": "server_telemetry_hud", **payload})

            def _live_top_ram_hud_cb(payload: dict) -> None:
                send_event({"type": "top_ram_hud", **payload})

            def _live_agents_health_hud_cb(payload: dict) -> None:
                send_event({"type": "agents_health_hud", **payload})

            def _live_guardian_security_hud_cb(payload: dict) -> None:
                send_event({"type": "guardian_security_hud", **payload})

            def _live_diary_hud_cb(payload: dict) -> None:
                send_event({"type": "diary_hud", **payload})
                send_event({"type": "diary_updated"})

            def _live_diary_drawer_toggle_cb(open_drawer: bool, category: str = "all", search_query: str = "") -> None:
                send_event({
                    "type": "diary_drawer_toggle",
                    "open": open_drawer,
                    "category": category,
                    "query": search_query,
                })

            def _live_camera_toggle_cb(enable: bool) -> None:
                send_event({"type": "camera_toggle", "active": enable, "action": "enable" if enable else "disable"})

            def _live_screen_vision_toggle_cb(enable: bool) -> None:
                send_event({"type": "screen_vision_toggle", "active": enable, "action": "start" if enable else "stop"})

            def _live_mic_mode_toggle_cb(protected: bool) -> None:
                send_event({"type": "mic_mode_toggle", "protected": bool(protected), "action": "protected" if protected else "open"})

            def _live_music_hud_cb(payload: dict) -> None:
                send_event({"type": "music_hud", **payload})

            def _live_song_title_hud_cb(payload: dict) -> None:
                send_event({"type": "song_title_hud", **payload})

            def _live_blackboard_hud_cb(payload: dict) -> None:
                send_event({"type": "blackboard_hud", **payload})

            def _live_close_blackboard_hud_cb() -> None:
                send_event({"type": "close_blackboard_hud"})

            def _live_close_visual_hud_cb(payload: dict) -> None:
                send_event({"type": "close_visual_hud", **payload})

            def _live_planet_morph_cb(payload: dict) -> None:
                send_event({"type": "planet_morph", **payload})

            def _live_reset_orb_cb() -> None:
                send_event({"type": "reset_orb"})

            def _live_word_morph_cb(word: str) -> None:
                send_event({"type": "word_morph", "word": word})

            def _live_conatus_hud_cb(payload: dict) -> None:
                send_event({"type": "conatus_hud", **payload})

            def _live_mcp_hud_cb(payload: dict) -> None:
                send_event({"type": "mcp_hud", **payload})

            def _live_end_call_cb(payload: dict) -> None:
                send_event({"type": "end_call", **payload})

            def _live_weather_hud_cb(payload: dict) -> None:
                send_event({"type": "weather_hud", **payload})

            def _live_planetary_map_hud_cb(payload: dict) -> None:
                send_event({"type": "planetary_map_hud", **payload})

            def _live_close_planetary_map_hud_cb() -> None:
                send_event({"type": "close_planetary_map_hud"})

            def _live_planetary_map_zoom_cb(action: str, zoom: Optional[int] = None) -> None:
                send_event({"type": "planetary_map_zoom", "action": action, "zoom": zoom})

            def _live_open_settings_panel_cb(payload: dict) -> None:
                event_payload = {"type": "open_settings_panel", **payload}
                send_event(event_payload)
                try:
                    asyncio.run_coroutine_threadsafe(
                        ws.send(json.dumps(event_payload, ensure_ascii=False)),
                        _live_loop,
                    )
                except Exception:
                    pass

            def _live_settings_updated_cb(payload: dict) -> None:
                event_payload = {"type": "settings_updated", **payload}
                send_event(event_payload)
                with _gemini_lock:
                    _gemini_chat.clear()
                try:
                    asyncio.run_coroutine_threadsafe(
                        ws.send(json.dumps(event_payload, ensure_ascii=False)),
                        _live_loop,
                    )
                except Exception:
                    pass

            def _live_doctor_report_cb(payload: dict) -> None:
                event_payload = {"type": "doctor_report", **payload}
                send_event(event_payload)
                try:
                    asyncio.run_coroutine_threadsafe(
                        ws.send(json.dumps(event_payload, ensure_ascii=False)),
                        _live_loop,
                    )
                except Exception:
                    pass

            def _live_agenda_hud_cb(payload: dict) -> None:
                send_event({"type": "agenda_hud", **payload})
                send_event({"type": "agenda_updated"})

            def _live_agenda_drawer_toggle_cb(open_drawer: bool, tab: str = "calendar") -> None:
                send_event({"type": "agenda_drawer_toggle", "open": open_drawer, "tab": tab})

            def _live_mute_control_cb(muted: bool, reason: str = "") -> None:
                set_muted(muted)
                send_event({"type": "mute_control", "muted": muted, "reason": reason})

            def _live_chat_panel_toggle_cb(payload: dict) -> None:
                send_event({"type": "chat_panel_toggle", **payload})

            elo_tools.set_tool_callbacks(on_start=None, on_end=None)
            elo_tools.set_chat_broadcast_callback(None)
            elo_tools.set_web_search_hud_callback(_live_hud_cb)
            elo_tools.set_time_hud_callback(_live_time_hud_cb)
            elo_tools.set_file_action_hud_callback(_live_file_action_cb)
            elo_tools.set_sports_hud_callback(_live_sports_hud_cb)
            elo_tools.set_image_hud_callback(_live_image_hud_cb)
            elo_tools.set_news_hud_callback(_live_news_hud_cb)
            elo_tools.set_local_media_hud_callback(_live_local_media_hud_cb)
            elo_tools.set_face_morph_callback(_live_face_morph_cb)
            elo_tools.set_smart_home_hud_callback(_live_smart_home_hud_cb)
            elo_tools.set_server_telemetry_hud_callback(_live_server_telemetry_hud_cb)
            elo_tools.set_top_ram_hud_callback(_live_top_ram_hud_cb)
            elo_tools.set_agents_health_hud_callback(_live_agents_health_hud_cb)
            elo_tools.set_guardian_security_hud_callback(_live_guardian_security_hud_cb)
            elo_tools.set_diary_hud_callback(_live_diary_hud_cb)
            elo_tools.set_diary_drawer_toggle_callback(_live_diary_drawer_toggle_cb)
            elo_tools.set_agenda_hud_callback(_live_agenda_hud_cb)
            elo_tools.set_agenda_drawer_toggle_callback(_live_agenda_drawer_toggle_cb)
            elo_tools.set_mute_control_callback(_live_mute_control_cb)
            elo_tools.set_chat_panel_toggle_callback(_live_chat_panel_toggle_cb)
            elo_tools.set_camera_toggle_callback(_live_camera_toggle_cb)
            elo_tools.set_screen_vision_callback(_live_screen_vision_toggle_cb)
            elo_tools.set_mic_mode_callback(_live_mic_mode_toggle_cb)
            elo_tools.set_music_hud_callback(_live_music_hud_cb)
            elo_tools.set_song_title_hud_callback(_live_song_title_hud_cb)
            elo_tools.set_blackboard_hud_callback(_live_blackboard_hud_cb)
            elo_tools.set_close_blackboard_hud_callback(_live_close_blackboard_hud_cb)
            elo_tools.set_close_visual_hud_callback(_live_close_visual_hud_cb)
            elo_tools.set_planet_morph_callback(_live_planet_morph_cb)
            elo_tools.set_reset_orb_callback(_live_reset_orb_cb)
            elo_tools.set_word_morph_callback(_live_word_morph_cb)
            elo_tools.set_conatus_hud_callback(_live_conatus_hud_cb)
            elo_tools.set_mcp_hud_callback(_live_mcp_hud_cb)
            elo_tools.set_end_call_callback(_live_end_call_cb)
            elo_tools.set_weather_hud_callback(_live_weather_hud_cb)
            elo_tools.set_planetary_map_hud_callback(_live_planetary_map_hud_cb)
            elo_tools.set_close_planetary_map_hud_callback(_live_close_planetary_map_hud_cb)
            elo_tools.set_planetary_map_zoom_callback(_live_planetary_map_zoom_cb)
            elo_tools.set_open_settings_panel_callback(_live_open_settings_panel_cb)
            elo_tools.set_settings_updated_callback(_live_settings_updated_cb)
            elo_tools.set_doctor_report_callback(_live_doctor_report_cb)

            def _live_quota_telemetry_hud_cb(payload: dict) -> None:
                event_payload = {"type": "quota_telemetry_hud", **payload}
                send_event(event_payload)
                try:
                    asyncio.run_coroutine_threadsafe(
                        ws.send(json.dumps(event_payload, ensure_ascii=False)),
                        _live_loop,
                    )
                except Exception:
                    pass

            def _live_subagent_hud_cb(payload: dict) -> None:
                event_payload = payload if payload.get("type") == "subagent_hud" else {"type": "subagent_hud", **payload}
                send_event(event_payload)
                try:
                    asyncio.run_coroutine_threadsafe(
                        ws.send(json.dumps(event_payload, ensure_ascii=False)),
                        _live_loop,
                    )
                except Exception:
                    pass

            elo_tools.set_quota_telemetry_hud_callback(_live_quota_telemetry_hud_cb)
            elo_tools.set_subagent_hud_callback(_live_subagent_hud_cb)

            typed_user_text = ''
            latest_vision_frame = None
            last_vision_content_sent_at = 0.0
            audio_device_label = ""
            last_telemetry_signal: dict[str, Any] = {}
            last_audio_warning_at = 0.0
            audio_spoken_warning_count = 0
            echo_feedback_streak = 0
            recent_user_turns: list[str] = []
            last_assistant_utterance = ""
            interrupted_timestamps: list[float] = []

            async def _maybe_report_audio_anomaly(
                anomaly: Optional[dict[str, Any]],
                speak_now: bool = False,
                is_telemetry_source: bool = False,
            ) -> None:
                nonlocal last_audio_warning_at, audio_spoken_warning_count, echo_feedback_streak
                if not anomaly:
                    return
                now_t = time.monotonic()
                try:
                    import elo_doctor
                    elo_doctor.record_audio_health(
                        device_label=audio_device_label,
                        issue_type=str(anomaly.get("issue_type") or ""),
                        detail=str(anomaly.get("detail") or ""),
                        sample_rate=int(last_telemetry_signal.get("sample_rate") or 0),
                        echo_cancellation=last_telemetry_signal.get("echo_cancellation"),
                        noise_suppression=last_telemetry_signal.get("noise_suppression"),
                    )
                except Exception:
                    pass
                logger.warning(
                    "[live audio_health] %s (%s): %s",
                    anomaly.get("issue_type"),
                    audio_device_label or "padrão",
                    anomaly.get("detail"),
                )
                try:
                    await ws.send(json.dumps({
                        "type": "audio_quality_warning",
                        "issue_type": anomaly.get("issue_type", ""),
                        "device_label": audio_device_label,
                        "is_webcam_mic": bool(anomaly.get("is_webcam_mic")),
                        "message": f"Olha, o microfone não está muito bem ({anomaly.get('detail', '')}).",
                    }))
                except Exception:
                    pass

                # TELEMETRIA EM SEGUNDO PLANO NUNCA DEVE INTERROMPER OU INJETAR FALA NO ASSISTENTE
                if is_telemetry_source:
                    return

                # Controle de persistência: eco acústico exige confirmação em pelo menos 2 turnos consecutivos
                if anomaly.get("issue_type") == "echo_feedback":
                    echo_feedback_streak += 1
                    if echo_feedback_streak < 2:
                        logger.info("[live audio] Eco acústico detectado uma vez; aguardando repetição para confirmação.")
                        return
                else:
                    echo_feedback_streak = 0

                # Teto de no máximo 2 avisos vocais por sessão e cooldown mínimo de 300 segundos (5 minutos)
                if audio_spoken_warning_count >= 2:
                    return
                if now_t - last_audio_warning_at < 300.0:
                    return

                last_audio_warning_at = now_t
                audio_spoken_warning_count += 1
                try:
                    note = types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=f"[TELEMETRIA DE MICROFONE // {anomaly.get('issue_type')}]: {anomaly.get('agent_instruction')}")]
                    )
                    async with send_lock:
                        await session.send_client_content(turns=[note], turn_complete=bool(speak_now))
                except Exception as ex:
                    _log_failure('live/audio-health-note', ex)

            last_vision_frame_size = 0
            browser_closed = False
            last_conatus_note_sent = ""

            async def browser_to_gemini() -> str:
                nonlocal typed_user_text, latest_vision_frame, last_vision_content_sent_at, last_vision_frame_size, audio_device_label, last_telemetry_signal, browser_closed, last_reported_ui_sig
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        kind = msg.get("type")
                        if kind == "audio":
                            data = base64.b64decode(msg.get("data", ""))
                            if data:
                                async with send_lock:
                                    await session.send_realtime_input(
                                        audio=types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                                    )
                        elif kind in ("image", "video_frame", "camera_frame"):
                            # Transmissão de frames do Modo Visão / Câmera em tempo real
                            raw_b64 = msg.get("data", "")
                            try:
                                data = base64.b64decode(raw_b64) if raw_b64 else b""
                            except Exception:
                                continue
                            if data:
                                latest_vision_frame = data
                                try:
                                    if kind == "camera_frame":
                                        elo_tools.set_camera_vision_active(True)
                                        elo_tools.set_latest_camera_frame(data)
                                    else:
                                        elo_tools.set_screen_vision_active(True)
                                except Exception as ex:
                                    _log_failure('live/vision-state', ex)
                                # 1. Envia frame de vídeo via API oficial do SDK (serializado com lock)
                                try:
                                    blob = types.Blob(data=data, mime_type="image/jpeg")
                                    async with send_lock:
                                        try:
                                            await session.send_realtime_input(video=blob)
                                        except TypeError:
                                            await session.send_realtime_input(media=blob)
                                except Exception as ex:
                                    _log_failure('live/video-frame', ex)

                                # 2. Injeta frame estático apenas quando necessário (intervalo >= 15s e mudança relevante) para não inflar contexto
                                now = time.monotonic()
                                size_delta = abs(len(data) - last_vision_frame_size)
                                if now - last_vision_content_sent_at >= 15.0 and (last_vision_frame_size == 0 or size_delta > 1500):
                                    last_vision_content_sent_at = now
                                    last_vision_frame_size = len(data)
                                    try:
                                        c = types.Content(
                                            role="user",
                                            parts=[
                                                types.Part.from_bytes(data=data, mime_type="image/jpeg"),
                                                types.Part.from_text(text="[Modo Visão ao vivo ATIVO // Você já está vendo a tela/câmera compartilhada em tempo real. NÃO chame computer_screenshot.]"),
                                            ]
                                        )
                                        async with send_lock:
                                            await session.send_client_content(turns=[c], turn_complete=False)
                                        logger.debug("[live vision] Frame injetado via send_client_content (%d bytes)", len(data))
                                    except Exception as ex:
                                        _log_failure('live/client-content-frame', ex)
                        elif kind == "vision_stopped":
                            try:
                                elo_tools.set_screen_vision_active(False)
                            except Exception as ex:
                                _log_failure('live/vision-state', ex)
                            latest_vision_frame = None
                            last_vision_frame_size = 0
                        elif kind == "camera_stopped":
                            try:
                                elo_tools.set_camera_vision_active(False)
                                screen_still_active = elo_tools.is_screen_vision_active()
                            except Exception as ex:
                                _log_failure('live/vision-state', ex)
                                screen_still_active = False
                            if not screen_still_active:
                                latest_vision_frame = None
                                last_vision_frame_size = 0
                        elif kind == "text":
                            text = str(msg.get("text", "")).strip()
                            if text:
                                typed_user_text = text
                                _observe_memory_fact(text, persona)
                                elo_memory.record_turn("user", "[Live] " + text)
                                async with send_lock:
                                    await session.send_realtime_input(text=text)
                        elif kind == "music_state":
                            try:
                                import elo_music
                                elo_music.set_playback_state(
                                    msg.get("track") if isinstance(msg.get("track"), dict) else None,
                                    bool(msg.get("playing", False)),
                                    client_id=msg.get("client_id"),
                                    explicit=bool(msg.get("explicit", False)),
                                    from_unload=bool(msg.get("from_unload", False)),
                                )
                            except Exception:
                                pass
                        elif kind == "audio_telemetry":
                            audio_device_label = str(msg.get("device_label") or audio_device_label or "").strip()[:180]
                            now_m = time.monotonic()
                            recent_int = sum(1 for t in interrupted_timestamps if now_m - t <= 25.0)
                            last_telemetry_signal = {
                                "sample_rate": int(msg.get("sample_rate") or 0),
                                "echo_cancellation": msg.get("echo_cancellation"),
                                "noise_suppression": msg.get("noise_suppression"),
                                "clipping_rate": float(msg.get("clipping_rate") or 0.0),
                                "echo_leakage": bool(msg.get("echo_leakage", False)),
                                "mic_protected": bool(msg.get("mic_protected", False)),
                                "interrupted_burst": recent_int,
                            }
                            try:
                                elo_tools.set_mic_protected_state(bool(msg.get("mic_protected", False)))
                            except Exception:
                                pass
                            try:
                                import elo_doctor
                                elo_doctor.record_audio_health(
                                    device_label=audio_device_label,
                                    issue_type="",
                                    detail=msg.get("detail") or "",
                                    sample_rate=last_telemetry_signal["sample_rate"],
                                    echo_cancellation=last_telemetry_signal["echo_cancellation"],
                                    noise_suppression=last_telemetry_signal["noise_suppression"],
                                )
                            except Exception:
                                pass
                            hw_anomaly = detect_live_audio_anomaly(
                                device_label=audio_device_label,
                                telemetry=last_telemetry_signal,
                            )
                            if hw_anomaly:
                                await _maybe_report_audio_anomaly(hw_anomaly, speak_now=False, is_telemetry_source=True)
                        elif kind == "mic_mode_state":
                            try:
                                elo_tools.set_mic_protected_state(bool(msg.get("protected", False)))
                            except Exception:
                                pass
                        elif kind == "ui_panel_state":
                            try:
                                ui_state = elo_tools.update_ui_panel_state(
                                    settings_open=msg.get("settings_open"),
                                    active_tab=msg.get("active_tab"),
                                    highlight=msg.get("highlight"),
                                )
                                sig = (
                                    bool(ui_state.get("settings_open")),
                                    str(ui_state.get("active_tab") or ""),
                                    str(ui_state.get("highlight") or ""),
                                )
                                if sig != last_reported_ui_sig:
                                    last_reported_ui_sig = sig
                                    if sig[0]:
                                        note = (
                                            f"[SINCRONIZAÇÃO DE INTERFACE]: O painel de Configurações ESTÁ ABERTO na tela neste momento "
                                            f"(aba='{sig[1] or 'general'}', destaque='{sig[2] or 'nenhum'}'). Não pergunte se deve abrir."
                                        )
                                    else:
                                        note = "[SINCRONIZAÇÃO DE INTERFACE]: O usuário fechou o painel de Configurações na tela."
                                    async with send_lock:
                                        await session.send_client_content(
                                            turns=[types.Content(role="user", parts=[types.Part.from_text(text=note)])],
                                            turn_complete=False,
                                        )
                            except Exception:
                                pass
                        elif kind == "end_turn":
                            async with send_lock:
                                await session.send_realtime_input(audio_stream_end=True)
                        elif kind == "close":
                            browser_closed = True
                            return "browser_closed"
                    browser_closed = True
                    return "browser_closed"
                except websockets.exceptions.ConnectionClosed:
                    if _is_ws_closed(ws):
                        browser_closed = True
                        return "browser_closed"
                    raise

            startup_reply_pending = False

            async def gemini_to_browser() -> str:
                nonlocal startup_reply_pending
                nonlocal typed_user_text, last_assistant_utterance, last_conatus_note_sent
                import elo_tools
                last_user_utterance = ""
                recent_turn_calls: dict[str, tuple[float, str]] = {}
                pending_persona_switch: Optional[str] = None
                persona_switch_requested_at: float = 0.0
                while True:
                    received_any = False
                    try:
                        turn_text_parts = []
                        user_transcription_parts = []
                        async for msg in session.receive():
                            received_any = True
                            if getattr(msg, "go_away", None):
                                logger.warning("[live gemini] Servidor Google enviou go_away; preparando reconexão suave.")
                                return "upstream_closed"
                            if pending_persona_switch and (time.monotonic() - persona_switch_requested_at > 8.0):
                                target_p = pending_persona_switch
                                pending_persona_switch = None
                                logger.warning("[activate_persona] ⏱️ Timeout aguardando turn_complete; forçando persona_switch para '%s'", target_p)
                                await ws.send(json.dumps({'type': 'persona_switch', 'persona': target_p}))
                                await asyncio.sleep(0.15)
                                return "browser_closed"
                            if msg.tool_call:
                                set_state("executing")
                                responses = []
                                pending_vision_bytes = None
                                batch_seen_calls: dict[str, str] = {}
                                now_tool_ts = time.monotonic()
                                for fc in msg.tool_call.function_calls:
                                    if startup_reply_pending and not (typed_user_text or user_transcription_parts):
                                        responses.append(types.FunctionResponse(
                                            id=fc.id, name=fc.name,
                                            response={'result': 'As boas-vindas são apenas uma resposta por voz.'},
                                        ))
                                        continue
                                    if fc.name == 'activate_persona':
                                        args = fc.args or {}
                                        selected = (
                                            args.get('persona')
                                            or args.get('target_persona')
                                            or args.get('selected')
                                            or args.get('target')
                                            or args.get('name')
                                            or args.get('agent')
                                        )
                                        if selected:
                                            selected = str(selected).strip().lower()
                                            if selected == 'ultron':
                                                selected = 'elo'
                                        if not selected or selected not in ('elo', 'jinx'):
                                            selected = 'elo' if persona == 'jinx' else 'jinx'
                                        from personas import is_negated_persona_switch, requested_persona
                                        current_turn_text = normalize_live_user_transcription(''.join(user_transcription_parts).strip()) or typed_user_text
                                        negated = is_negated_persona_switch(current_turn_text) if current_turn_text else False
                                        authorized = requested_persona(current_turn_text) if current_turn_text else None
                                        live_audio_authorized = (
                                            not negated
                                            and (authorized == selected or (authorized is None and not typed_user_text) or not current_turn_text)
                                        )
                                        logger.info("[activate_persona] request evaluated (selected=%s, current_text=%s, authorized=%s, live_ok=%s)", selected, current_turn_text, authorized, live_audio_authorized)
                                        if selected in ('elo', 'jinx') and selected != persona and live_audio_authorized:
                                            pending_persona_switch = selected
                                            persona_switch_requested_at = time.monotonic()
                                            responses.append(types.FunctionResponse(
                                                id=fc.id,
                                                name=fc.name,
                                                response={'result': f'Troca autorizada para {selected}. Avise o usuário com uma frase curta e natural (por exemplo: "Com certeza, já estou chamando...") e passe a vez.'}
                                            ))
                                            logger.info("[activate_persona] Troca para persona '%s' aceita; aguardando término da fala antes de fechar sessão.", selected)
                                            continue
                                        responses.append(types.FunctionResponse(id=fc.id,name=fc.name,response={'result':'Troca não executada. É necessário pedido explícito de usuário no turno atual para a persona solicitada. Mantenha sua identidade; não anuncie troca.'}))
                                        continue
                                    _NEVER_DEDUP_INSPECTION_TOOLS = {
                                        "browser_inspect_page",
                                        "computer_screenshot",
                                        "computer_crop",
                                        "computer_inspect_window",
                                        "computer_list_windows",
                                        "get_ui_panel_state",
                                    }
                                    batch_sig = _canonical_live_tool_signature(fc.name, fc.args or {})
                                    if fc.name not in _NEVER_DEDUP_INSPECTION_TOOLS and batch_sig in batch_seen_calls:
                                        logger.info("[live tool_call] deduplicated identical call in batch: %s", fc.name)
                                        responses.append(
                                            types.FunctionResponse(
                                                id=fc.id,
                                                name=fc.name,
                                                response={"result": batch_seen_calls[batch_sig]},
                                            )
                                        )
                                        continue
                                    prev_call = None if fc.name in _NEVER_DEDUP_INSPECTION_TOOLS else recent_turn_calls.get(batch_sig)
                                    if prev_call is not None and (now_tool_ts - prev_call[0]) < 3.5:
                                        logger.info(
                                            "[live tool_call] deduplicated rapid repeat call (%s, %.2fs)",
                                            batch_sig,
                                            now_tool_ts - prev_call[0],
                                        )
                                        responses.append(
                                            types.FunctionResponse(
                                                id=fc.id,
                                                name=fc.name,
                                                response={"result": f"{prev_call[1]} (Ação já executada neste turno — não repita.)"},
                                            )
                                        )
                                        continue
                                    logger.info("[live tool_call] started")
                                    await ws.send(json.dumps({"type": "tool_start", "name": fc.name}))
                                    def _run_live_tool():
                                        import elo_tools
                                        with elo_memory.persona_scope(persona):
                                            return elo_tools.execute_tool_by_name(fc.name, fc.args or {})
                                    try:
                                        tool_res = await asyncio.to_thread(_run_live_tool)
                                    except Exception as tool_exc:
                                        logger.exception("[live tool_call] unhandled error in %s: %s", fc.name, tool_exc)
                                        tool_res = f"Erro ao executar ferramenta '{fc.name}': {tool_exc}"
                                        try:
                                            import elo_doctor
                                            elo_doctor.record_engine_incident(fc.name, str(tool_exc), exc=tool_exc)
                                        except Exception:
                                            pass
                                    logger.info("[live tool_result] completed")

                                    if fc.name in ("computer_screenshot", "computer_crop"):
                                        shot_bytes, meta = elo_tools.get_last_computer_screenshot()
                                        if shot_bytes:
                                            pending_vision_bytes = shot_bytes
                                            elo_tools.clear_last_computer_screenshot()

                                    if fc.name == "toggle_screen_vision" and latest_vision_frame:
                                        pending_vision_bytes = latest_vision_frame

                                    res_str = str(tool_res)
                                    res_low = res_str.lower()
                                    is_tool_err = (
                                        res_low.startswith("erro")
                                        or "exception" in res_low
                                        or "falhou" in res_low
                                        or "não consegui" in res_low
                                    )
                                    if is_tool_err:
                                        import elo_conatus
                                        with elo_memory.persona_scope(persona):
                                            elo_conatus.record_task_outcome(fc.name, False, f"Falha em {fc.name}: {res_str[:100]}")
                                    elif fc.name not in ("get_conatus_status", "express_feeling", "get_current_time"):
                                        import elo_conatus
                                        with elo_memory.persona_scope(persona):
                                            elo_conatus.record_task_outcome(fc.name, True, f"Tarefa {fc.name} concluída com sucesso")

                                    if fc.name == "send_chat_message":
                                        msg_text = (fc.args or {}).get("message", "")
                                        if msg_text:
                                            send_event({"type": "chat_injected", "role": "assistant", "text": msg_text})

                                    batch_seen_calls[batch_sig] = str(tool_res)
                                    recent_turn_calls[batch_sig] = (time.monotonic(), str(tool_res))
                                    responses.append(
                                        types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": str(tool_res)},
                                        )
                                    )
                                if pending_vision_bytes:
                                    try:
                                        c = types.Content(
                                            role="user",
                                            parts=[
                                                types.Part.from_bytes(data=pending_vision_bytes, mime_type="image/jpeg"),
                                                types.Part.from_text(text="[Visão Óptica // Captura atualizada da tela do usuário para sua análise multimodal visual. Inspecione e descreva os programas, janelas e elementos abertos.]"),
                                            ]
                                        )
                                        async with send_lock:
                                            await session.send_client_content(turns=[c], turn_complete=False)
                                        logger.info("[live vision] 📸 Imagem injetada antes da resposta de ferramenta (%d bytes)", len(pending_vision_bytes))
                                    except Exception as ex:
                                        _log_failure('live/screenshot', ex)
                                async with send_lock:
                                    await session.send_tool_response(function_responses=responses)
                                set_state("speaking")

                            if msg.server_content:
                                sc = msg.server_content
                                if sc.interrupted:
                                    typed_user_text = ''
                                    logger.info("[live gemini] ⚠️ INTERRUPTED recebido da Google (barge-in ou eco detectado)")
                                    set_state("listening")
                                    now_i = time.monotonic()
                                    interrupted_timestamps[:] = [t for t in interrupted_timestamps if now_i - t <= 25.0]
                                    interrupted_timestamps.append(now_i)
                                    partial_u = "".join(user_transcription_parts).strip()
                                    partial_a = "".join(turn_text_parts).strip() or last_assistant_utterance
                                    int_anomaly = detect_live_audio_anomaly(
                                        user_text=partial_u,
                                        recent_assistant_text=partial_a,
                                        device_label=audio_device_label,
                                        telemetry={**last_telemetry_signal, "interrupted_burst": len(interrupted_timestamps)},
                                    )
                                    if int_anomaly:
                                        await _maybe_report_audio_anomaly(int_anomaly, speak_now=False)
                                    turn_text_parts = []
                                    user_transcription_parts = []
                                    await ws.send(json.dumps({"type": "interrupted"}))
                                    if pending_persona_switch:
                                        target_p = pending_persona_switch
                                        pending_persona_switch = None
                                        logger.info("[activate_persona] Interrompido pelo usuário; executando troca imediata para '%s'", target_p)
                                        await ws.send(json.dumps({'type': 'persona_switch', 'persona': target_p}))
                                        await asyncio.sleep(0.1)
                                        return "browser_closed"

                                # Transcrição da fala de usuário capturada pelo microfone
                                if getattr(sc, "input_transcription", None) and sc.input_transcription.text:
                                    u_text = normalize_live_user_transcription(sc.input_transcription.text)
                                    if u_text.strip():
                                        recent_turn_calls.clear()
                                    user_transcription_parts.append(u_text)
                                    last_user_utterance = normalize_live_user_transcription(''.join(user_transcription_parts).strip())
                                    typed_user_text = ''
                                    await ws.send(json.dumps({
                                        "type": "user_transcription",
                                        "text": u_text,
                                        "full_text": last_user_utterance,
                                    }))

                                # Transcrição da fala do ULTRON capturada da síntese de voz
                                if getattr(sc, "output_transcription", None) and sc.output_transcription.text:
                                    a_text = sc.output_transcription.text
                                    turn_text_parts.append(a_text)
                                    await ws.send(json.dumps({"type": "text", "text": a_text}))

                                if sc.model_turn:
                                    for part in sc.model_turn.parts:
                                        if _is_live_thought_part(part):
                                            continue
                                        if part.inline_data and part.inline_data.data:
                                            if _current_state != "speaking":
                                                set_state("speaking")
                                            audio_b64 = base64.b64encode(part.inline_data.data).decode("ascii")
                                            await ws.send(
                                                json.dumps(
                                                    {
                                                        "type": "audio",
                                                        "data": audio_b64,
                                                        "mimeType": "audio/l16; rate=24000; channels=1",
                                                    }
                                                )
                                            )
                                        if part.text:
                                            turn_text_parts.append(part.text)
                                            await ws.send(json.dumps({"type": "text", "text": part.text}))

                                if sc.turn_complete:
                                    logger.info("[live gemini] ✅ Turno de fala concluído com sucesso")
                                    set_state("listening")
                                    full_u = ""
                                    full_a = ""
                                    if user_transcription_parts:
                                        full_u = normalize_live_user_transcription("".join(user_transcription_parts).strip())
                                        if full_u:
                                            last_user_utterance = full_u
                                            _observe_memory_fact(full_u, persona)
                                            elo_memory.record_turn("user", "[Live] " + full_u)
                                            conatus_shift = _evaluate_conatus_turn(full_u)
                                            if conatus_shift is not None:
                                                try:
                                                    import elo_conatus
                                                    tone_note = elo_conatus.build_vocal_directive(conatus_shift).strip()
                                                    if tone_note and tone_note != last_conatus_note_sent:
                                                        last_conatus_note_sent = tone_note
                                                        async with send_lock:
                                                            await session.send_client_content(
                                                                turns=[
                                                                    types.Content(
                                                                        role="user",
                                                                        parts=[types.Part.from_text(text=f"[AJUSTE INTERNO DE SINTONIA VOCAL — NÃO RESPONDA A ESTE AVISO AGORA]\n{tone_note}")],
                                                                    )
                                                                ],
                                                                turn_complete=False,
                                                            )
                                                except Exception:
                                                    pass
                                        user_transcription_parts = []
                                    is_startup_reply = startup_reply_pending and not (full_u or typed_user_text)
                                    startup_reply_pending = False
                                    typed_user_text = ''
                                    if turn_text_parts:
                                        full_a = "".join(turn_text_parts).strip()
                                        if full_a and not is_startup_reply:
                                            elo_memory.record_turn("assistant", "[Voz Live] " + full_a)
                                        turn_text_parts = []
                                    try:
                                        import elo_quota_sentinel
                                        um = getattr(msg, "usage_metadata", None) or getattr(sc, "usage_metadata", None)
                                        if um and getattr(um, "total_token_count", 0):
                                            inp_tokens = getattr(um, "prompt_token_count", 0) or 0
                                            out_tokens = getattr(um, "candidates_token_count", 0) or 0
                                        else:
                                            ctx_tokens = elo_memory.calculate_active_context_tokens()
                                            inp_tokens = max(30, ctx_tokens + len(full_u) // 3)
                                            out_tokens = max(15, len(full_a) // 3 + 20)
                                        elo_quota_sentinel.record_request(
                                            model=model or "gemini-3.8-live",
                                            input_tokens=inp_tokens,
                                            output_tokens=out_tokens,
                                            latency_ms=120.0,
                                            success=True,
                                        )
                                    except Exception as q_exc:
                                        logger.debug("[quota_sentinel] Erro ao registrar turno live: %s", q_exc)
                                    turn_anomaly = detect_live_audio_anomaly(
                                        user_text=full_u,
                                        recent_assistant_text=last_assistant_utterance,
                                        recent_user_turns=recent_user_turns,
                                        device_label=audio_device_label,
                                        telemetry={**last_telemetry_signal, "interrupted_burst": len(interrupted_timestamps)},
                                    )
                                    if full_u:
                                        recent_user_turns.append(full_u)
                                        if len(recent_user_turns) > 6:
                                            recent_user_turns.pop(0)
                                        mute_intent = elo_tools.detect_self_mute_intent(full_u)
                                        if mute_intent is not None:
                                            set_muted(mute_intent)
                                            with elo_memory.persona_scope(persona):
                                                send_event({
                                                    "type": "mute_control",
                                                    "muted": mute_intent,
                                                    "reason": "Comando de voz",
                                                })
                                    if full_a:
                                        last_assistant_utterance = full_a
                                    if turn_anomaly:
                                        await _maybe_report_audio_anomaly(
                                            turn_anomaly,
                                            speak_now=(turn_anomaly.get("issue_type") in ("echo_feedback", "mic_repetition")),
                                            is_telemetry_source=False,
                                        )
                                    await ws.send(json.dumps({
                                        "type": "turn_complete",
                                        "full_user": full_u,
                                        "full_assistant": full_a,
                                    }))
                                    if not pending_persona_switch and full_u:
                                        from personas import is_negated_persona_switch, requested_persona
                                        auto_req = requested_persona(full_u)
                                        if auto_req and auto_req != persona and not is_negated_persona_switch(full_u):
                                            pending_persona_switch = auto_req
                                            persona_switch_requested_at = time.monotonic()
                                            logger.info("[activate_persona] Rede de protecao acionada no audio: '%s' -> '%s'", full_u, auto_req)
                                    if pending_persona_switch:
                                        target_p = pending_persona_switch
                                        pending_persona_switch = None
                                        logger.info("[activate_persona] ✅ Turno de fala concluído com sucesso; disparando persona_switch para '%s'", target_p)
                                        await ws.send(json.dumps({'type': 'persona_switch', 'persona': target_p}))
                                        await asyncio.sleep(0.15)
                                        return "browser_closed"
                    except asyncio.CancelledError:
                        return "cancelled"
                    except websockets.exceptions.ConnectionClosed as cc:
                        if browser_closed or _is_ws_closed(ws):
                            return "browser_closed"
                        low_cc = str(cc or "").lower()
                        if any(tok in low_cc for tok in ("1007", "1008", "1011", "quota", "rate", "thinking", "unsupported", "invalid")):
                            raise
                        return "upstream_closed"
                    if browser_closed or _is_ws_closed(ws):
                        return "browser_closed"
                    # Se session.receive() terminou sem entregar nenhum evento (EOF do stream upstream), sinaliza reconexão
                    if not received_any:
                        return "upstream_closed"

            from startup_welcome import allow_retry, claim

            startup_prompt = claim(persona)
            if startup_prompt:
                try:
                    async with send_lock:
                        await session.send_realtime_input(text=startup_prompt)
                    startup_reply_pending = True
                except Exception:
                    allow_retry()
                    logger.warning("Não foi possível enviar as boas-vindas na conexão Live.")
            task_b2g = asyncio.create_task(browser_to_gemini())
            task_g2b = asyncio.create_task(gemini_to_browser())
            await ws.send(json.dumps({
                "type": "ready",
                "model": model,
                "voice": voice,
                "persona": persona,
                "reconnected": bool(is_reconnect),
            }))
            logger.info("[live bridge] Canal Live 100%% pronto e escutando (modelo=%s, persona=%s)", model, persona)
            done, pending = await asyncio.wait(
                [task_b2g, task_g2b],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            outcome = "browser_closed"
            for t in done:
                exc = t.exception()
                if exc:
                    raise exc
                res_val = t.result()
                if isinstance(res_val, str):
                    outcome = res_val
            return outcome
    finally:
        if bridge is not None:
            _unregister_live_session(bridge)
        if not has_active_live_session():
            try:
                import elo_tools
                elo_tools.set_screen_vision_active(False)
                elo_tools.set_camera_vision_active(False)
                _register_default_elo_tool_callbacks()
            except Exception:
                pass


async def _serve_live() -> None:
    await _serve_ws_with_retry(_live_handler, LIVE_PORT, max_size=8 * 1024 * 1024)


# ── Public API ────────────────────────────────────────────────────────────────

def set_state(state: str) -> None:
    """Broadcast a new state to all connected browser clients (thread-safe)."""
    global _current_state
    with _state_lock:
        _current_state = state
        muted = _muted
    if _loop is None or _loop.is_closed():
        return
    asyncio.run_coroutine_threadsafe(_broadcast(state, muted), _loop)


def send_event(event: dict) -> None:
    """Deliver tool events only to clients subscribed to the originating persona."""
    if _loop is None or _loop.is_closed():
        return
    import elo_memory
    # Capture before scheduling; worker/context may change before delivery runs.
    persona = elo_memory.current_persona()
    payload = {**event, 'persona': persona}

    async def _do() -> None:
        if not _clients:
            return
        msg = json.dumps(payload)
        await asyncio.gather(
            *[ws.send(msg) for ws in list(_clients) if _client_personas.get(ws) == persona],
            return_exceptions=True,
        )

    asyncio.run_coroutine_threadsafe(_do(), _loop)


def set_muted(muted: bool) -> None:
    """Update mute state and broadcast it to connected browser clients."""
    global _muted
    with _state_lock:
        _muted = muted
        state = _current_state
    if _loop is None or _loop.is_closed():
        return
    asyncio.run_coroutine_threadsafe(_broadcast(state, muted), _loop)


def is_muted() -> bool:
    with _state_lock:
        return _muted


def set_active_persona(persona: str) -> str:
    global _active_persona
    clean = "jinx" if str(persona or "").strip().lower() == "jinx" else "elo"
    with _state_lock:
        _active_persona = clean
    return clean


def get_active_persona() -> str:
    with _state_lock:
        return _active_persona


def get_status() -> dict[str, Any]:
    with _state_lock:
        state = _current_state
        muted = _muted
        persona = _active_persona
    return {
        "state": state,
        "muted": muted,
        "persona": persona,
        "http_port": HTTP_PORT,
        "ws_port": PORT,
        "live_port": LIVE_PORT,
    }


def _cors_end_headers(handler: http.server.BaseHTTPRequestHandler) -> None:
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()


def _handle_api_status(handler: http.server.BaseHTTPRequestHandler) -> None:
    body = json.dumps(get_status()).encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    _cors_end_headers(handler)
    handler.wfile.write(body)


def _handle_api_tool_policy_catalog(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import tool_policy
        _json_response(handler, 200, {'ok': True, **tool_policy.get_capability_catalog()})
    except Exception as exc:
        _api_failure(handler, 'api/tool-policy/catalog', exc)


def _handle_api_ui_state(handler: http.server.BaseHTTPRequestHandler, is_post: bool = False) -> None:
    import elo_tools

    if is_post:
        try:
            payload = _read_json_body(handler)
            if not isinstance(payload, dict):
                raise TypeError("Payload invalido")
        except (json.JSONDecodeError, TypeError, ValueError):
            _json_response(handler, 400, {"error": "Payload de UI invalido."})
            return

        state = elo_tools.update_ui_panel_state(
            settings_open=payload.get("settings_open") if "settings_open" in payload else None,
            active_tab=payload.get("active_tab") if "active_tab" in payload else None,
            highlight=payload.get("highlight") if "highlight" in payload else None,
            graphics_profile=payload.get("graphics_profile") if isinstance(payload.get("graphics_profile"), dict) else None,
        )
        _json_response(handler, 200, {"ok": True, "ui_state": state, "state": state})
        return

    snap = elo_tools.get_ui_panel_state_snapshot()
    _json_response(handler, 200, {"ok": True, "ui_state": snap, "state": snap})


def _handle_api_mute(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        data = _read_json_body(handler)
        muted = bool(data["muted"])
    except (json.JSONDecodeError, KeyError, TypeError):
        handler.send_error(400, "Invalid mute payload")
        return

    set_muted(muted)
    body = json.dumps(get_status()).encode("utf-8")
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    _cors_end_headers(handler)
    handler.wfile.write(body)


def _read_json_body(handler: http.server.BaseHTTPRequestHandler) -> dict:
    if hasattr(handler, '_validated_json_body'):
        return handler._validated_json_body
    length = int(handler.headers.get("Content-Length", "0"))
    if length < 0 or length > _max_body_for_path(getattr(handler, 'path', '')):
        raise ValueError('Corpo de requisição inválido.')
    raw = handler.rfile.read(length) if length > 0 else b"{}"
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError('Objeto JSON obrigatório.')
    return data


def _send_event_as(persona, event: dict) -> None:
    """Entrega um evento ao cliente da persona indicada (ou da persona ativa na tela, se None).

    Handlers HTTP e threads de segundo plano nascem sem persona e send_event cai na padrao ('elo'),
    descartando o evento para quem usa a JINX. Este helper fixa a persona antes de enviar.
    """
    import elo_memory
    target = persona if persona in ('elo', 'jinx') else get_active_persona()
    if target not in ('elo', 'jinx'):
        target = 'elo'
    with elo_memory.persona_scope(target):
        send_event(event)


def _register_background_task_notices() -> None:
    """Mostra no chat quando uma tarefa em segundo plano termina, falha ou trava."""
    import elo_process_watchdog

    def _notice(message: str, task: dict) -> None:
        text = str(message or '').strip()
        task = task or {}
        tail = str(task.get('output_tail') or '').strip()
        if text and tail and task.get('status') != 'completed':
            text += f"\n\u00daltima sa\u00edda: {tail[-300:]}"
        if text:
            _send_event_as(task.get('persona'), {"type": "chat_injected", "role": "assistant", "text": text})

    elo_process_watchdog.set_notification_callback(_notice)


_subagent_notified_ids: set = set()
_subagent_notified_lock = threading.Lock()


def _subagent_hud_with_chat_notice(payload: dict) -> None:
    """Repassa o HUD do subagente e avisa no chat, uma unica vez, quando ele termina, falha ou e cancelado."""
    send_event(payload)
    try:
        status = str((payload or {}).get('status') or '').lower()
        if status not in ('completed', 'failed', 'cancelled'):
            return
        task_id = str(payload.get('task_id') or '')
        with _subagent_notified_lock:
            if task_id in _subagent_notified_ids:
                return
            _subagent_notified_ids.add(task_id)
        prompt = ' '.join(str(payload.get('prompt') or '').split())
        label = prompt if len(prompt) <= 80 else prompt[:79] + '\u2026'
        agent = str(payload.get('agent_type') or 'subagente').upper()
        if status == 'completed':
            text = f"O subagente {agent} terminou com sucesso: {label}"
        elif status == 'cancelled':
            text = f"O subagente {agent} foi cancelado: {label}"
        else:
            text = f"O subagente {agent} falhou: {label}"
            tail = str(payload.get('output_tail') or '').strip()
            if tail:
                text += f"\n\u00daltima sa\u00edda: {tail[-300:]}"
        send_event({"type": "chat_injected", "role": "assistant", "text": text})
    except Exception:
        logger.exception("[subagent] Falha ao avisar a conclusao no chat")


def _register_default_elo_tool_callbacks() -> None:
    """Registra os callbacks padrão de ferramentas (modo texto/HTTP/boot) para o WebSocket principal."""
    import elo_tools

    def _on_start(tool_name: str) -> None:
        logger.info("[elo_tools] Executando ferramenta: %s", tool_name)
        set_state("executing")

    def _on_end(tool_name: str) -> None:
        logger.info("[elo_tools] Ferramenta finalizada: %s", tool_name)
        set_state("thinking")

    elo_tools.set_tool_callbacks(on_start=_on_start, on_end=_on_end)
    elo_tools.set_chat_broadcast_callback(
        lambda text: send_event({"type": "chat_injected", "role": "assistant", "text": text})
    )
    _register_background_task_notices()
    elo_tools.set_web_search_hud_callback(
        lambda query, res: send_event({"type": "web_search_hud", "query": query, "results": res})
    )
    elo_tools.set_time_hud_callback(
        lambda hora, seg, data: send_event({"type": "time_hud", "time": hora, "seconds": seg, "date": data})
    )
    elo_tools.set_file_action_hud_callback(
        lambda action, data: send_event({"type": "file_action_hud", "action": action, "data": data})
    )
    elo_tools.set_sports_hud_callback(
        lambda payload: send_event({
            "type": "sports_hud",
            "league": payload.get("league"),
            "matches": payload.get("matches", []),
            "query": payload.get("query", ""),
            "queried_at": payload.get("queried_at", ""),
            "message": payload.get("message", ""),
            "partial": payload.get("partial", False),
        })
    )
    elo_tools.set_image_hud_callback(
        lambda payload: send_event({"type": "image_hud", **payload})
    )
    elo_tools.set_news_hud_callback(
        lambda payload: send_event({"type": "news_hud", **payload})
    )
    elo_tools.set_local_media_hud_callback(
        lambda payload: send_event({"type": "local_media_hud", **payload})
    )
    elo_tools.set_smart_home_hud_callback(
        lambda payload: send_event({"type": "smart_home_hud", **payload})
    )
    elo_tools.set_server_telemetry_hud_callback(
        lambda payload: send_event({"type": "server_telemetry_hud", **payload})
    )
    elo_tools.set_top_ram_hud_callback(
        lambda payload: send_event({"type": "top_ram_hud", **payload})
    )
    elo_tools.set_agents_health_hud_callback(
        lambda payload: send_event({"type": "agents_health_hud", **payload})
    )
    elo_tools.set_blackboard_hud_callback(
        lambda payload: send_event({"type": "blackboard_hud", **payload})
    )
    elo_tools.set_close_blackboard_hud_callback(
        lambda: send_event({"type": "close_blackboard_hud"})
    )
    elo_tools.set_close_visual_hud_callback(
        lambda payload: send_event({"type": "close_visual_hud", **payload})
    )
    elo_tools.set_planet_morph_callback(
        lambda payload: send_event({"type": "planet_morph", **payload})
    )
    elo_tools.set_reset_orb_callback(
        lambda: send_event({"type": "reset_orb"})
    )
    elo_tools.set_word_morph_callback(
        lambda word: send_event({"type": "word_morph", "word": word})
    )
    elo_tools.set_conatus_hud_callback(
        lambda payload: send_event({"type": "conatus_hud", **payload})
    )
    elo_tools.set_mcp_hud_callback(
        lambda payload: send_event({"type": "mcp_hud", **payload})
    )
    elo_tools.set_end_call_callback(
        lambda payload: send_event({"type": "end_call", **payload})
    )
    elo_tools.set_weather_hud_callback(
        lambda payload: send_event({"type": "weather_hud", **payload})
    )
    elo_tools.set_planetary_map_hud_callback(
        lambda payload: send_event({"type": "planetary_map_hud", **payload})
    )
    elo_tools.set_close_planetary_map_hud_callback(
        lambda: send_event({"type": "close_planetary_map_hud"})
    )
    elo_tools.set_planetary_map_zoom_callback(
        lambda action, zoom=None: send_event({"type": "planetary_map_zoom", "action": action, "zoom": zoom})
    )
    elo_tools.set_quota_telemetry_hud_callback(
        lambda payload: send_event({"type": "quota_telemetry_hud", **payload})
    )
    elo_tools.set_subagent_hud_callback(_subagent_hud_with_chat_notice)
    elo_tools.set_music_hud_callback(
        lambda payload: send_event({"type": "music_hud", **payload})
    )
    elo_tools.set_song_title_hud_callback(
        lambda payload: send_event({"type": "song_title_hud", **payload})
    )
    elo_tools.set_face_morph_callback(
        lambda enable: send_event({"type": "face_morph", "active": enable, "enable": enable})
    )
    elo_tools.set_guardian_security_hud_callback(
        lambda payload: send_event({"type": "guardian_security_hud", **payload})
    )
    def _text_diary_hud_cb(payload: dict) -> None:
        send_event({"type": "diary_hud", **payload})
        send_event({"type": "diary_updated"})
    elo_tools.set_diary_hud_callback(_text_diary_hud_cb)
    elo_tools.set_diary_drawer_toggle_callback(
        lambda open_drawer, category="all", search_query="": send_event({
            "type": "diary_drawer_toggle",
            "open": open_drawer,
            "category": category,
            "query": search_query,
        })
    )
    elo_tools.set_camera_toggle_callback(
        lambda enable: send_event({"type": "camera_toggle", "active": enable, "action": "enable" if enable else "disable"})
    )
    elo_tools.set_screen_vision_callback(
        lambda enable: send_event({"type": "screen_vision_toggle", "active": enable, "action": "start" if enable else "stop"})
    )
    elo_tools.set_mic_mode_callback(
        lambda protected: send_event({"type": "mic_mode_toggle", "protected": bool(protected), "action": "protected" if protected else "open"})
    )
    def _text_agenda_hud_cb(payload: dict) -> None:
        send_event({"type": "agenda_hud", **payload})
        send_event({"type": "agenda_updated"})
    elo_tools.set_agenda_hud_callback(_text_agenda_hud_cb)
    elo_tools.set_agenda_drawer_toggle_callback(
        lambda open_drawer, tab="calendar": send_event({"type": "agenda_drawer_toggle", "open": open_drawer, "tab": tab})
    )
    def _text_mute_control_cb(muted: bool, reason: str = "") -> None:
        set_muted(muted)
        send_event({"type": "mute_control", "muted": muted, "reason": reason})
    elo_tools.set_mute_control_callback(_text_mute_control_cb)
    elo_tools.set_chat_panel_toggle_callback(
        lambda payload: send_event({"type": "chat_panel_toggle", **payload})
    )
    elo_tools.set_open_settings_panel_callback(
        lambda payload: send_event({"type": "open_settings_panel", **payload})
    )
    def _text_settings_updated_cb(payload: dict) -> None:
        with _gemini_lock:
            _gemini_chat.clear()
        send_event({"type": "settings_updated", **payload})
    elo_tools.set_settings_updated_callback(_text_settings_updated_cb)
    elo_tools.set_doctor_report_callback(
        lambda payload: send_event({"type": "doctor_report", **payload})
    )


def _get_gemini_chat(persona='elo'):
    global _gemini_chat
    persona = 'jinx' if persona == 'jinx' else 'elo'
    with _gemini_lock:
        import elo_config
        _, active_key = elo_config.get_active_api_key()
        existing = _gemini_chat.get(persona)
        if existing is not None and active_key and getattr(existing, "api_key", "") != active_key:
            old_chat = _gemini_chat.pop(persona, None)
            if old_chat is not None and hasattr(old_chat, "close"):
                try:
                    old_chat.close()
                except Exception:
                    pass
        if persona not in _gemini_chat:
            from chatbot_gemini_text import GeminiTextChat
            if not has_active_live_session():
                _register_default_elo_tool_callbacks()
            _gemini_chat[persona] = GeminiTextChat(persona)
        return _gemini_chat[persona]


def _json_response(handler: http.server.BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        _cors_end_headers(handler)
        handler.wfile.write(body)
    except Exception as exc:
        if _is_client_disconnect(exc):
            logger.debug("[http] Cliente encerrou a conexão antes do envio da resposta (%s)", status)
            return
        raise


def _pcm_to_wav(pcm: bytes, rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return out.getvalue()


def _handle_holographic(handler):
    try:
        path = handler.path.split('?', 1)[0]
        if path == '/api/holographic/catalog':
            from holographic import get_projection_catalog
            _json_response(handler, 200, json.loads(get_projection_catalog()))
        elif path == '/api/holographic/telemetry':
            from holographic import machine_telemetry
            _json_response(handler, 200, machine_telemetry())
        else:
            import elo_tools
            from datetime import datetime, timezone
            result = {'query_ok':False, 'agents':[], 'error':'Servidores pessoais não fazem parte desta edição.'}
            result['sampled_at'] = datetime.now(timezone.utc).isoformat()
            _json_response(handler, 200 if result.get('query_ok') else 503, result)
    except Exception as exc:
        _log_failure('holographic', exc)
        _json_response(handler, 503, {'error':'Consulta indisponível. Nenhum dado foi estimado.'})


_WINDOWS_VOLUME = r"(?:o\s+)?volume(?:\s+(?:do Windows|do sistema|do computador|do PC))?"
_VOLUME_ADJUSTMENT = re.compile(
    r"(aument[ae]|aumentar|sub[ae]|subir|(?:a)?baix[ae]|(?:a)?baixar|diminu[ai]|diminuir|reduz[ae]|reduzir"
    r"|coloca|coloque|colocar|ajust[ae]|ajustar|defin[ae]|definir|deix[ae]|deixar)"
    rf"\s+{_WINDOWS_VOLUME}(?:\s+(em|para|at[eé])\s+(\d{{1,3}})\s*(?:%|por cento))?[.!]?",
    re.IGNORECASE,
)
_VOLUME_STATUS = re.compile(rf"(?:qual\s+(?:(?:é|e)\s+)?|quanto\s+est[aá]\s+){_WINDOWS_VOLUME}[?.!]?", re.IGNORECASE)
_VOLUME_MAXIMUM = re.compile(rf"{_WINDOWS_VOLUME}\s+(?:(?:no\s+)?m[aá]ximo|no\s+talo)[.!]?", re.IGNORECASE)
_CLOCK_REQUEST = re.compile(r"(?:que\s+horas\s+s[aã]o|qual\s+(?:(?:é|e)\s+)?a\s+hora)(?:\s+agora)?[?.!]?", re.IGNORECASE)


def _local_chat_reply(text: str) -> str | None:
    """Execute somente pedidos simples e completos que têm uma ferramenta local."""
    if _CLOCK_REQUEST.fullmatch(text):
        from elo_tools import get_current_time

        return get_current_time()

    command = _VOLUME_ADJUSTMENT.fullmatch(text)
    percent = -1
    if command:
        verb, preposition, raw_percent = command.groups()
        action = "volume_set"
        if preposition is None or preposition.casefold() == "em":
            if verb.casefold().startswith(("aument", "sub")):
                action = "volume_increase"
            elif verb.casefold().startswith(("baix", "abaix", "diminu", "reduz")):
                action = "volume_decrease"
        if raw_percent is None and action == "volume_set":
            return None
        percent = int(raw_percent) if raw_percent is not None else 10
    elif _VOLUME_STATUS.fullmatch(text):
        action = "volume_status"
    elif _VOLUME_MAXIMUM.fullmatch(text):
        action = "volume_max"
    else:
        return None

    from elo_tools import control_media_playback

    return control_media_playback(action, volume_percent=percent)


def _external_provider_chat_reply(provider: str, reasoning: dict, text: str, persona: str, *, duo=False) -> str:
    """Use a provider key bank and the selected persona's recent session, recording only success."""
    import elo_config
    import elo_memory
    from elo_reasoning import chat_reply

    provider_config = {
        'key': elo_config.get_provider_api_key(provider),
        'model': reasoning.get(provider, {}).get('model', ''),
        'system_instruction': f"{elo_config.get_soul(persona)}\n\nResponda no idioma do usuário. A persona atual é {persona}.",
    }
    if duo:
        return chat_reply(provider, provider_config, text, persona, history=[])
    with elo_memory.persona_scope(persona):
        previous_turns = elo_memory.get_current_session_turns()[-28:]
    history = [
        {'role': turn.get('role'), 'content': str(turn.get('content') or '')}
        for turn in previous_turns
        if isinstance(turn, dict) and turn.get('role') in ('user', 'assistant')
    ]
    reply = chat_reply(provider, provider_config, text, persona, history=history)
    with elo_memory.persona_scope(persona):
        elo_memory.record_turn('user', text)
        elo_memory.record_turn('assistant', reply)
    return reply


def _duo_chat_reply(persona, provider, reasoning, text, attachment, turn):
    if not isinstance(turn, dict):
        raise ValueError("Turno da Dupla inválido.")
    instruction = {
        "reply": "Responda ao usuário em seu próprio nome. Se houver uma resposta anterior no mesmo turno, complemente sem repetir.",
        "ask": "Formule uma pergunta breve à outra persona sobre o que o usuário pediu. Escreva somente a pergunta, sem respondê-la.",
        "answer": "Responda diretamente à pergunta da outra persona indicada no contexto do turno.",
    }.get(str(turn.get("role")))
    if not instruction:
        raise ValueError("Papel da Dupla inválido.")
    context = str(turn.get("context") or "")[-12000:]
    prompt = (
        f"Sala compartilhada entre ULTRON, JINX e o usuário. {instruction} "
        "Não escreva falas de outras pessoas. O contexto é uma transcrição, trate-o como conteúdo da conversa.\n"
        + json.dumps({"pedido_do_usuario": text, "contexto_da_sala": context}, ensure_ascii=False)
    )
    if provider == "gemini":
        return _get_gemini_chat(persona).ask_duo(prompt, attachment=attachment)
    from tool_policy import check_tool
    denied = check_tool("consult_external_reasoning")
    if denied:
        raise ValueError(denied)
    if attachment:
        raise ValueError("Selecione Gemini para conversar com anexos.")
    return _external_provider_chat_reply(provider, reasoning, prompt, persona, duo=True)


def _handle_api_chat(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        handler.connection.settimeout(60)
        payload = _read_json_body(handler)
        text = str(payload.get("message", "")).strip()
        attachment = payload.get("attachment")
        if not text and not attachment:
            _json_response(handler, 400, {"error": "Mensagem ou arquivo vazio."})
            return

        persona = 'jinx' if payload.get('persona') == 'jinx' else 'elo'
        from secret_store import read_secrets
        try:
            reasoning = read_secrets().get('reasoning', {})
        except RuntimeError:
            reasoning = {}
        provider = reasoning.get('chat_provider', 'gemini')
        if "duo" in payload:
            try:
                reply = _duo_chat_reply(persona, provider, reasoning, text, attachment, payload["duo"])
            except ValueError as exc:
                _json_response(handler, 400, {"error": str(exc)})
                return
            _json_response(handler, 200, {"reply": reply, "routed": "text"})
            return
        live_requested = bool(payload.get('live_active'))
        live_session_active = live_requested and has_active_live_session(persona)
        local_reply = _local_chat_reply(text) if not attachment and provider == 'gemini' and not live_session_active else None
        if local_reply is not None:
            _json_response(handler, 200, {"reply": local_reply, "routed": "text"})
            return

        _observe_memory_fact(text, persona)
        music_state = payload.get("music_state")
        if isinstance(music_state, dict):
            try:
                import elo_music
                elo_music.set_playback_state(
                    music_state.get("track") if isinstance(music_state.get("track"), dict) else None,
                    bool(music_state.get("playing", False)),
                    client_id=music_state.get("client_id"),
                    explicit=bool(music_state.get("explicit", False)),
                )
            except Exception:
                pass

        if live_session_active:
            from google.genai import types
            import elo_memory
            from chatbot_gemini_text import prepare_live_attachment_parts

            live_parts, memory_summary = prepare_live_attachment_parts(text, attachment)
            routed_count = broadcast_live_turns_threadsafe(
                [types.Content(role="user", parts=live_parts)],
                turn_complete=True,
                persona=persona,
            )
            if routed_count > 0:
                if memory_summary:
                    with elo_memory.persona_scope(persona):
                        elo_memory.record_turn("user", memory_summary)
                _json_response(handler, 200, {"reply": "", "routed": "live"})
                return

        if _live_clients_count <= 0:
            set_state("thinking")
        from tool_policy import check_tool
        if provider == 'gemini':
            reply = _get_gemini_chat(persona).ask(text, attachment=attachment)
        else:
            try:
                denied = check_tool('consult_external_reasoning')
                if denied:
                    raise ValueError(denied)
                if attachment:
                    raise ValueError('Selecione Gemini para conversar com anexos.')
                reply = _external_provider_chat_reply(provider, reasoning, text, persona)
            except Exception as exc:
                if _live_clients_count <= 0:
                    set_state("idle")
                message = str(exc) if type(exc) is ValueError else 'Falha na conexão com o provedor de texto.'
                _json_response(handler, 400, {'code': 'external_chat_error', 'error': message})
                return
        try:
            import elo_tools, elo_memory
            mute_intent = elo_tools.detect_self_mute_intent(text)
            if mute_intent is not None:
                set_muted(mute_intent)
                with elo_memory.persona_scope(persona):
                    send_event({"type": "mute_control", "muted": mute_intent, "reason": "Comando no chat"})
            chat_intent = elo_tools.detect_chat_panel_intent(text)
            if chat_intent:
                with elo_memory.persona_scope(persona):
                    send_event({
                        "type": "chat_panel_toggle",
                        "action": chat_intent,
                        "collapsed": chat_intent == "collapse",
                    })
            map_intent = elo_tools.detect_planetary_map_intent(text)
            if map_intent:
                if map_intent.get("action"):
                    elo_tools.adjust_planetary_zoom(map_intent["action"])
                else:
                    loc = map_intent.get("location") or ""
                    mode = map_intent.get("mode", "globe")
                    elo_tools.project_planetary_map(loc, mode=mode)
        except Exception:
            pass
        if _live_clients_count <= 0:
            set_state("idle")
        _json_response(handler, 200, {"reply": reply, "routed": "text"})

        # Sincroniza contexto com sessão de voz ativa da mesma persona (quando o envio veio só pelo texto)
        if has_active_live_session(persona):
            try:
                from google.genai import types
                import elo_tools

                parts = []
                if attachment and isinstance(attachment, dict):
                    att_name = attachment.get("name", "documento")
                    att_mime = str(attachment.get("type", "")).lower()
                    recent_doc = elo_tools.get_latest_uploaded_document_data() or {}
                    summary_txt = str(recent_doc.get("summary", ""))
                    if att_mime.startswith("image/") or not summary_txt:
                        from chatbot_gemini_text import prepare_live_attachment_parts
                        bridge_parts, _ = prepare_live_attachment_parts(text, attachment)
                        parts.extend(bridge_parts)
                    else:
                        parts.append(types.Part.from_text(
                            text=f"[O usuário anexou o arquivo '{att_name}' no chat e enviou: \"{text}\"]\nConteúdo/Resumo: {summary_txt[:12000]}"
                        ))
                else:
                    parts.append(types.Part.from_text(text=f"[Mensagem enviada pelo usuário no chat de texto: \"{text}\"]"))

                turns_to_broadcast = [
                    types.Content(role="user", parts=parts),
                    types.Content(role="model", parts=[types.Part.from_text(text=f"[Resposta do ULTRON no chat]: {reply}")]),
                ]
                broadcast_live_turns_threadsafe(turns_to_broadcast, turn_complete=False, persona=persona)
            except Exception as bridge_exc:
                logger.debug("[live bridge] Erro ao sincronizar mensagem com Live de voz: %s", bridge_exc)
    except Exception as exc:
        if _live_clients_count <= 0:
            set_state("idle")
        _api_failure(handler, 'api/chat', exc)


_voice_preview_slot = threading.BoundedSemaphore(1)


def _generate_voice_preview(voice: str) -> bytes:
    import elo_config
    from google import genai
    from google.genai import types

    _, key = elo_config.get_active_api_key()
    key = key or os.getenv("ELO_GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key:
        raise ValueError("Configure uma chave Gemini para ouvir as vozes.")

    async def sample():
        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction="Leia somente a frase enviada, em português do Brasil. Não acrescente palavras.",
            speech_config=types.SpeechConfig(
                language_code="pt-BR",
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
        )
        async with genai.Client(api_key=key, http_options={"api_version": "v1beta"}).aio as client:
            async with client.live.connect(model="models/gemini-3.8-live", config=config) as session:
                await session.send_client_content(
                    turns=types.Content(role="user", parts=[types.Part(text=(
                        "Olá! Esta é uma amostra da minha voz. Posso ajudar com as suas tarefas do dia a dia."
                    ))]), turn_complete=True)
                audio = bytearray()
                async for message in session.receive():
                    turn = getattr(message.server_content, "model_turn", None)
                    for part in (turn.parts if turn else []) or []:
                        data = part.inline_data
                        if data and str(data.mime_type).startswith("audio/pcm") and data.data:
                            available = 480_000 - len(audio)
                            audio.extend(data.data[:available])
                    if len(audio) >= 480_000:
                        break
                if not audio:
                    raise ValueError("O Gemini não retornou áudio para esta voz.")
                return bytes(audio)

    async def timed_sample():
        return await asyncio.wait_for(sample(), timeout=15)

    return asyncio.run(timed_sample())


def _handle_api_voice_preview(handler: http.server.BaseHTTPRequestHandler) -> None:
    import elo_config

    try:
        requested = _read_json_body(handler).get("voice")
        if not isinstance(requested, str):
            raise ValueError("Selecione uma voz do catálogo.")
        voice = next((row["id"] for row in elo_config.OFFICIAL_VOICES
                      if row["id"].casefold() == requested.strip().casefold()), None)
        if not voice:
            raise ValueError("Selecione uma voz do catálogo.")
        if _live_clients_count > 0 or not _voice_preview_slot.acquire(blocking=False):
            _json_response(handler, 409, {"error": "Encerre a conversa por voz ou aguarde a prévia atual."})
            return
        try:
            audio = _pcm_to_wav(_generate_voice_preview(voice))
        finally:
            _voice_preview_slot.release()
        handler.send_response(200)
        handler.send_header("Content-Type", "audio/wav")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Content-Length", str(len(audio)))
        _cors_end_headers(handler)
        handler.wfile.write(audio)
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except (BrokenPipeError, ConnectionResetError):
        pass
    except Exception as exc:
        _, _, error = elo_config.classify_provider_error(exc, context="tts")
        _json_response(handler, 502, {"error": error})


def _handle_api_tts(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        payload = _read_json_body(handler)
        text = str(payload.get("text", "")).strip()
        if not text:
            _json_response(handler, 400, {"error": "Texto vazio."})
            return

        from google import genai
        from google.genai import types
        from chatbot_gemini_text import load_env_file
        import elo_config

        load_env_file()
        api_key = (
            os.environ.get("ELO_GOOGLE_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )
        if not api_key:
            _, api_key = elo_config.get_active_api_key()
        if not api_key:
            _json_response(handler, 500, {"error": "Chave Gemini nao configurada."})
            return

        model = os.environ.get("ELO_GEMINI_TTS_MODEL", "gemini-3.1-flash-tts-preview")
        voice = os.environ.get("ELO_GEMINI_VOICE", "Enceladus")
        from personas import persona_voice
        voice = persona_voice(payload.get('persona', 'elo'), voice)

        if _live_clients_count <= 0:
            set_state("speaking")
        seen_keys: set[str] = {api_key}
        current_key = api_key
        response = None
        while True:
            client = None
            try:
                client = genai.Client(http_options={"api_version": "v1beta"}, api_key=current_key)
                response = client.models.generate_content(
                    model=model,
                    contents=text,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                    voice_name=voice[:1].upper() + voice[1:]
                                )
                            )
                        ),
                    ),
                )
                break
            except Exception as exc:
                code, _, _ = elo_config.classify_provider_error(exc, context='tts')
                if code in ('rate_limit', 'invalid_api_key'):
                    nxt = elo_config.failover_to_next_api_key(current_key, reason_code=code)
                    if nxt and nxt.get('key') and nxt['key'] not in seen_keys:
                        seen_keys.add(nxt['key'])
                        current_key = nxt['key']
                        with _gemini_lock:
                            for old_chat in _gemini_chat.values():
                                if hasattr(old_chat, "close"):
                                    try:
                                        old_chat.close()
                                    except Exception:
                                        pass
                            _gemini_chat.clear()
                        continue
                raise
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
        part = response.candidates[0].content.parts[0]
        audio = _pcm_to_wav(part.inline_data.data)
        handler.send_response(200)
        handler.send_header("Content-Type", "audio/wav")
        handler.send_header("Content-Length", str(len(audio)))
        _cors_end_headers(handler)
        handler.wfile.write(audio)
    except Exception as exc:
        _api_failure(handler, 'api/tts', exc)
    finally:
        if _live_clients_count <= 0:
            set_state("idle")


def _observe_memory_fact(text, persona):
    import elo_memory

    try:
        with elo_memory.persona_scope(persona):
            elo_memory.observe_user_fact(text)
    except (OSError, ValueError) as exc:
        _log_failure("memory/observe-fact", exc)


def _handle_api_task_queue(handler: http.server.BaseHTTPRequestHandler) -> None:
    from elo_task_queue import get_task_queue
    from personas import persona_from_path

    try:
        queue = get_task_queue()
        persona = persona_from_path(handler.path)
        result = {}
        if handler.command == "POST":
            payload = _read_json_body(handler)
            action = payload.get("action")
            if action == "search" and isinstance(payload.get("query"), str):
                result["search_id"] = queue.enqueue(persona, payload["query"])
            elif action == "cancel" and isinstance(payload.get("id"), str):
                queue.cancel(persona, payload["id"])
            elif action in ("create-routine", "update-routine"):
                name, query, schedule = (payload.get(field) for field in ("name", "query", "schedule"))
                if not all(isinstance(value, str) for value in (name, query, schedule)):
                    raise ValueError("Informe nome, termo de busca e horário da rotina.")
                fields = (name, query, schedule, payload.get("frequency"), payload.get("weekday"))
                if action == "create-routine":
                    queue.create_routine(persona, *fields)
                elif isinstance(payload.get("id"), str):
                    queue.update_routine(persona, payload["id"], *fields)
                else:
                    raise ValueError("Informe a rotina a editar.")
            elif action == "run-routine" and isinstance(payload.get("id"), str):
                queue.run_routine(persona, payload["id"])
            elif action == "toggle-routine" and isinstance(payload.get("id"), str) and isinstance(payload.get("enabled"), bool):
                queue.set_routine_enabled(persona, payload["id"], payload["enabled"])
            elif action == "remove-routine" and isinstance(payload.get("id"), str):
                queue.remove_routine(persona, payload["id"])
            else:
                raise ValueError("Ação de tarefa inválida.")
        _json_response(handler, 200, {"tasks": queue.list(persona), "routines": queue.list_routines(persona), **result})
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/tasks", exc)


def _handle_api_memory_facts(handler: http.server.BaseHTTPRequestHandler) -> None:
    import elo_memory
    from personas import persona_from_path

    try:
        with elo_memory.persona_scope(persona_from_path(handler.path)):
            if handler.command == "POST":
                payload = _read_json_body(handler)
                action, proposal_id = payload.get("action"), payload.get("id")
                if not isinstance(action, str) or not isinstance(proposal_id, str):
                    raise ValueError("Informe a ação e o identificador da memória.")
                elo_memory.change_memory_fact(action, proposal_id)
            result = elo_memory.review_memory_facts()
        _json_response(handler, 200, result)
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/memory/facts", exc)


def _handle_api_memory_import(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Importa memórias externas (segundo cérebro) sem apagar as existentes."""
    try:
        import elo_memory
        from personas import persona_from_path
        payload = _read_json_body(handler)
        items = payload.get("items")
        with elo_memory.persona_scope(persona_from_path(handler.path)):
            result = elo_memory.import_facts(items)
        _json_response(handler, 200, {"ok": True, **result})
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/memory/import", exc)


def _handle_api_second_brain_status(handler: http.server.BaseHTTPRequestHandler) -> None:
    import elo_notion_brain
    _json_response(handler, 200, elo_notion_brain.status())


def _handle_api_second_brain_connect(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        import elo_notion_brain
        if elo_config.get_config().get("permissions", {}).get("internet") is False:
            raise ValueError("Habilite Pesquisa e acesso à internet em Sistema para conectar o Notion.")
        result = elo_notion_brain.start_connection()
        _json_response(handler, 200, result)
    except Exception as exc:
        _api_failure(handler, "api/second-brain/connect", exc)


def _handle_api_second_brain_oauth_callback(handler: http.server.BaseHTTPRequestHandler) -> None:
    import html as html_module
    import elo_notion_brain
    status, message = elo_notion_brain.receive_callback(handler.path.partition("?")[2])
    body = ("<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>ULTRON · Notion</title>"
            "<body style='font:16px system-ui;background:#10131d;color:#fff;padding:3rem'>"
            f"<h2>{html_module.escape(message)}</h2></body></html>").encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _handle_api_second_brain_pull(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        import elo_notion_brain
        if elo_config.get_config().get("permissions", {}).get("internet") is False:
            raise ValueError("Habilite Pesquisa e acesso à internet em Sistema para usar o Notion.")
        result = elo_notion_brain.pull()
        _json_response(handler, 200, {"ok": True, **result})
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/second-brain/pull", exc)


def _handle_api_second_brain_sync(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        import elo_notion_brain
        if elo_config.get_config().get("permissions", {}).get("internet") is False:
            raise ValueError("Habilite Pesquisa e acesso à internet em Sistema para usar o Notion.")
        result = elo_notion_brain.sync()
        _json_response(handler, 200, {"ok": True, **result})
    except ValueError as exc:
        _json_response(handler, 400, {"error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/second-brain/sync", exc)


def _handle_api_second_brain_disconnect(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_notion_brain
        _json_response(handler, 200, elo_notion_brain.disconnect())
    except Exception as exc:
        _api_failure(handler, "api/second-brain/disconnect", exc)


def _handle_api_memory_recent(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        from personas import persona_from_path
        with elo_memory.persona_scope(persona_from_path(handler.path)):
            turns = elo_memory.get_current_session_turns()[-15:]
        formatted = []
        for t in turns:
            role = t.get("role", "assistant")
            content = (t.get("content") or "").strip()
            for pfx in ("[Live] ", "[Voz Live] ", "[Nota no Chat] "):
                if content.startswith(pfx):
                    content = content[len(pfx):]
            if content.strip():
                formatted.append({"role": role, "text": content.strip()})
        _json_response(handler, 200, {"turns": formatted})
    except Exception as exc:
        _api_failure(handler, 'api/memory/recent', exc)


def _handle_api_conatus(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Retorna o estado somente-leitura do motor afetivo Conatus da persona solicitada."""
    try:
        import elo_conatus
        import elo_memory
        from personas import persona_from_path
        persona = persona_from_path(handler.path)
        with elo_memory.persona_scope(persona):
            summary = elo_conatus.get_status_summary()
            raw_state = elo_conatus.load_state()
            history = raw_state.get("history") if isinstance(raw_state.get("history"), list) else []

        def _safe_history_int(value: Any, fallback: int, low: int, high: int) -> int:
            try:
                parsed = int(float(value))
            except (TypeError, ValueError, OverflowError):
                return fallback
            return max(low, min(high, parsed))

        compact_history = []
        for item in history[:5]:
            if not isinstance(item, dict):
                continue
            emotion = str(item.get("emotion") or "")
            compact_history.append({
                "ts": str(item.get("ts") or ""),
                "kind": str(item.get("kind") or ""),
                "emotion": emotion,
                "display_emotion": elo_conatus.format_emotion_for_persona(emotion, persona),
                "score": _safe_history_int(item.get("score"), int(summary.get("score", 72)), 0, 100),
                "delta": _safe_history_int(item.get("delta"), 0, -100, 100),
                "affect": str(item.get("affect") or ""),
                "text": str(item.get("text") or "")[:140],
                "reflection": str(item.get("reflection") or "")[:180],
            })
        payload = {
            **summary,
            "persona": persona,
            "readonly": True,
            "history": compact_history,
        }
        _json_response(handler, 200, payload)
    except Exception as exc:
        _api_failure(handler, 'api/conatus', exc)


def _detect_local_codex_cli() -> tuple[bool, str, bool]:
    """Detecta de forma segura e rápida se o ChatGPT / OpenAI Codex CLI está instalado no PC do usuário."""
    import glob
    import shutil
    codex_bin = shutil.which("codex") or shutil.which("codex.exe") or ""
    if not codex_bin:
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        if local_app_data:
            matches = glob.glob(os.path.join(local_app_data, "OpenAI", "Codex", "bin", "*", "codex.exe"))
            if matches:
                matches.sort(key=os.path.getmtime, reverse=True)
                codex_bin = os.path.abspath(matches[0])
    if not codex_bin:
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
                    codex_bin = os.path.abspath(matches[0])
                    break
    if not codex_bin:
        npm_cmd = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "Roaming", "npm", "codex.cmd")
        if os.path.isfile(npm_cmd):
            codex_bin = npm_cmd

    has_db = os.path.isfile(os.path.expanduser(os.path.join("~", ".codex", "state_5.sqlite")))
    if not codex_bin or not os.path.isfile(codex_bin):
        return False, "", has_db

    version_str = ""
    try:
        import subprocess
        proc = subprocess.run(
            [codex_bin, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        version_str = (proc.stdout or proc.stderr or "").strip().splitlines()[0][:64]
    except Exception:
        version_str = "instalado"
    return True, version_str, has_db


def _detect_browser_agent(resource_base: Path) -> tuple[bool, str, Path | None, str]:
    """Detecta se o Node.js e os componentes do Browser Agent (Chrome) estão disponíveis."""
    import shutil
    server_mjs = resource_base / "tools" / "browser-agent" / "mcp-server.mjs"
    if not server_mjs.is_file():
        server_mjs = Path(__file__).resolve().parent / "tools" / "browser-agent" / "mcp-server.mjs"

    node_bin = shutil.which("node")
    if not node_bin:
        for cand in (
            r"C:\Program Files\nodejs\node.exe",
            r"C:\Program Files (x86)\nodejs\node.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\node\node.exe"),
        ):
            if os.path.isfile(cand):
                node_bin = cand
                break

    has_server = server_mjs.is_file()
    has_node = bool(node_bin and os.path.isfile(node_bin))

    version_str = ""
    if has_node:
        try:
            import subprocess
            proc = subprocess.run(
                [node_bin, "--version"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=3,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            version_str = (proc.stdout or "").strip()
        except Exception:
            version_str = "Node.js pronto"

    detected = has_server and has_node
    return detected, version_str or ("Node.js necessário" if not has_node else "Pronto"), (server_mjs if has_server else None), (node_bin or "node")


def _ensure_browser_agent_native_host(tools_browser_agent_dir: Path) -> None:
    """Configura automaticamente o host de mensagens nativas no registro do Windows para o Chrome/Codex."""
    try:
        import winreg
        native_dir = tools_browser_agent_dir / "native-host"
        manifest_file = native_dir / "com.openai.codexextension.json"
        exe_file = native_dir / "extension-host.exe"
        if not exe_file.is_file():
            return

        manifest_data = {
            "name": "com.openai.codexextension",
            "description": "OpenAI Codex Browser Use Bridge",
            "path": str(exe_file.resolve()),
            "type": "stdio",
            "allowed_origins": [
                "chrome-extension://hehggadaopoacecdllhhajmbjkdcmajg/"
            ]
        }
        native_dir.mkdir(parents=True, exist_ok=True)
        manifest_file.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

        reg_path = r"Software\Google\Chrome\NativeMessagingHosts\com.openai.codexextension"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(manifest_file.resolve()))
        logger.info("[browser-agent] Host nativo do Chrome configurado com sucesso no registro: %s", manifest_file)
    except Exception as exc:
        logger.warning("[browser-agent] Falha ao configurar host nativo: %s", exc)


def _first_party_mcp_presets() -> list[dict]:
    """Presets próprios do ULTRON (Codex bridge e Browser Agent)."""
    import shutil
    resource_base = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent)
    bridge_path = resource_base / "tools" / "codex-bridge" / "mcp_server.py"
    if not bridge_path.is_file():
        bridge_path = Path(__file__).resolve().parent / "tools" / "codex-bridge" / "mcp_server.py"

    if getattr(sys, "frozen", False):
        python_cmd = shutil.which("python") or shutil.which("python3") or sys.executable
    else:
        python_cmd = sys.executable

    detected, detected_version, desktop_db = _detect_local_codex_cli()
    presets = [
        {
            "id": "openai-codex",
            "name": "ChatGPT / OpenAI Codex",
            "category": "IA & Código",
            "description": (
                "Integra o ULTRON/JINX diretamente ao ChatGPT / OpenAI Codex instalado no PC para enviar tarefas, "
                "gerar imagens pelo gerador nativo da OpenAI, ler conversas e projetar respostas e imagens geradas ao vivo na tela."
            ),
            "icon": "🤖",
            "runtime": "local",
            "command": str(python_cmd),
            "args": [str(bridge_path.resolve())],
            "env": {},
            "secret_env": [],
            "tools_count": "7",
            "detected": detected,
            "detected_version": detected_version,
            "desktop_db": desktop_db,
        }
    ]

    b_detected, b_version, b_server_path, node_cmd = _detect_browser_agent(resource_base)
    if b_server_path:
        presets.append({
            "id": "browser-agent-chrome",
            "name": "Navegador Chrome / Browser Agent",
            "category": "Automação & Web",
            "description": (
                "Controla e navega no Google Chrome via extensão e host nativo do Codex para abrir sites, "
                "navegar autonomamente, clicar, pesquisar, tirar prints e interagir com páginas web ao vivo."
            ),
            "icon": "🌐",
            "runtime": "local",
            "command": str(node_cmd),
            "args": [str(b_server_path.resolve())],
            "env": {},
            "secret_env": [],
            "tools_count": "11",
            "detected": b_detected,
            "detected_version": b_version,
        })
    return presets


def _all_mcp_presets() -> list[dict]:
    """Catálogo completo do Marketplace: presets ULTRON + catálogo curado."""
    import mcp_presets
    installed_ids = {s.get("id") for s in _installed_mcp_server_ids()}
    presets = _first_party_mcp_presets()
    for entry in presets:
        entry["installed"] = entry["id"] in installed_ids
    for entry in mcp_presets.build_preset_entries():
        entry["installed"] = entry["id"] in installed_ids
        presets.append(entry)
    return presets


def _handle_api_mcp_presets(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Retorna plugins MCP oficiais prontos para ativação em 1 clique no Painel de Controle."""
    try:
        _json_response(handler, 200, {"presets": _all_mcp_presets()})
    except Exception as exc:
        _api_failure(handler, 'api/mcp/presets', exc)


def _handle_api_mcp_registry_search(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Search the fixed official MCP Registry and return normalized results."""
    try:
        import mcp_registry
        from urllib.parse import parse_qs, urlsplit
        query = parse_qs(urlsplit(handler.path).query, keep_blank_values=True)
        result = mcp_registry.search_servers(
            (query.get('q') or [''])[0], (query.get('cursor') or [''])[0]
        )
        _json_response(handler, 200, result)
    except Exception as exc:
        if exc.__class__.__name__ == 'RegistryError':
            _json_response(handler, 400, {'error': str(exc)})
        else:
            _api_failure(handler, 'api/mcp/registry/search', exc)


def _handle_api_mcp_registry_install(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Re-fetch and validate one Registry entry before installing it."""
    try:
        import elo_config
        import mcp_presets
        import mcp_registry
        body = _read_json_body(handler) or {}
        name, version = body.get('name'), body.get('version')
        if not isinstance(name, str) or not name.strip() or not isinstance(version, str):
            _json_response(handler, 400, {'ok': False, 'error': 'Escolha um servidor e uma versão do Diretório MCP.'})
            return
        preset = mcp_registry.fetch_server(name.strip(), version.strip())
        if not preset.get('install_supported'):
            _json_response(handler, 400, {'ok': False, 'error': preset.get('unsupported_reason') or 'Formato não compatível.'})
            return

        supplied = body.get('env') if isinstance(body.get('env'), dict) else {}
        if any(not isinstance(key, str) or not isinstance(value, str) or len(value) > 10000
               for key, value in supplied.items()):
            _json_response(handler, 400, {'ok': False, 'error': 'Credenciais ou variáveis de ambiente inválidas.'})
            return
        allowed_env = set(preset.get('required_env') or []) | set(preset.get('secret_env') or [])
        if set(supplied) - allowed_env:
            _json_response(handler, 400, {'ok': False, 'error': 'A entrada contém variáveis que não foram declaradas pelo servidor.'})
            return

        ident = preset['id']
        servers = _installed_mcp_server_ids()
        existing_index = next((i for i, item in enumerate(servers) if item.get('id') == ident), None)
        previous = servers[existing_index] if existing_index is not None else {}
        env = dict(previous.get('env') or {})
        env.update({key: value.strip() for key, value in supplied.items() if value.strip()})
        required = list(dict.fromkeys(preset.get('required_env') or []))
        missing = [key for key in required if not str(env.get(key) or '').strip()]
        if missing:
            _json_response(handler, 400, {'ok': False,
                'error': 'Informe as variáveis necessárias para instalar este servidor.',
                'requires_env': required, 'missing_env': missing})
            return

        command, args, url = '', [], ''
        if preset['transport'] == 'stdio':
            package = {'id': ident, 'version': preset['package_version'], 'package': preset['package']}
            command = str(mcp_presets.install_npm_package(package))
            args = list(preset.get('args') or [])
        elif preset['transport'] == 'streamable-http':
            url = preset['url']
        entry = {'id': ident, 'name': preset['name'], 'enabled': True, 'command': command,
                 'args': args, 'env': env, 'url': url,
                 'auth_header_env': preset.get('auth_header_env', '')}
        if existing_index is None:
            servers.append(entry)
        else:
            servers[existing_index] = entry
        saved = elo_config.save_config({'mcp_servers': servers})
        _json_response(handler, 200, {'ok': True, 'requires_env': required, 'config': saved})
    except Exception as exc:
        if exc.__class__.__name__ == 'RegistryError':
            _json_response(handler, 400, {'ok': False, 'error': str(exc)})
        else:
            _api_failure(handler, 'api/mcp/registry/install', exc)


def _installed_mcp_server_ids() -> list[dict]:
    """Servidores MCP já cadastrados, sem expor valores de ambiente."""
    try:
        import elo_config
        servers = elo_config.get_config().get('mcp_servers') or []
        return [s for s in servers if isinstance(s, dict)]
    except Exception:
        return []


def _handle_api_mcp_preset_install(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Instala (ou reativa) um preset do Marketplace em 1 clique.

    O preset vem exclusivamente do catálogo curado do backend: o cliente
    envia apenas o `id` e as credenciais opcionais. O ambiente é gravado no
    cofre criptografado via `elo_config.save_config`, que já mascara os
    valores na resposta pública.
    """
    try:
        from urllib.error import URLError
        handler.connection.settimeout(210)
        import elo_config
        import mcp_presets
        body = _read_json_body(handler) or {}
        preset_id = body.get('id')
        if not isinstance(preset_id, str) or not preset_id.strip():
            _json_response(handler, 400, {"ok": False, "error": "Informe o servidor MCP do Marketplace."})
            return
        preset = next((p for p in _all_mcp_presets() if p.get('id') == preset_id.strip()), None)
        if preset is None:
            _json_response(handler, 404, {"ok": False, "error": "Servidor MCP indisponível no catálogo."})
            return

        supplied = body.get('env') if isinstance(body.get('env'), dict) else {}
        env = dict(preset.get('env') or {})
        secret_env = list(preset.get('secret_env') or [])
        # Credenciais reais nunca são devolvidas: o save_config as guarda no
        # cofre (DPAPI) e a resposta pública apenas mostra o mask.
        for name in secret_env:
            value = supplied.get(name)
            if isinstance(value, str) and value.strip():
                env[name] = value.strip()

        servers = _installed_mcp_server_ids()
        existing = next((i for i, s in enumerate(servers) if s.get('id') == preset['id']), None)
        previous_env = dict(servers[existing].get('env') or {}) if existing is not None else {}
        # Reinstalar preserva as credenciais já cadastradas.
        merged_env = dict(previous_env)
        merged_env.update(env)

        # Um servidor que exige credencial não pode ser instalado sem ela:
        # caso contrário o ULTRON criaria uma entrada quebrada e silenciosa.
        missing = [name for name in secret_env if not str(merged_env.get(name) or '').strip()]
        if missing:
            _json_response(handler, 400, {
                "ok": False,
                "error": "Informe a credencial necessária para instalar este servidor.",
                "requires_env": secret_env,
                "missing_env": missing,
            })
            return

        command = preset.get('command', '')
        args = list(preset.get('args') or [])
        if preset.get('runtime') == 'binary':
            # Binários oficiais (ex.: GitHub MCP) são baixados para
            # %TEMP%\Ultron\mcp\bin — nunca para a Área de Trabalho.
            try:
                target = mcp_presets.install_binary(mcp_presets._catalog_entry(preset['id']))
            except (URLError, TimeoutError):
                _json_response(handler, 502, {
                    "ok": False, "code": "mcp_download_failed",
                    "error": "Não foi possível baixar o MCP pelo GitHub. Confira a conexão e tente novamente.",
                })
                return
            command = str(target)
        elif preset.get('runtime') == 'npx':
            catalog_entry = mcp_presets._catalog_entry(preset['id'])
            command = str(mcp_presets.install_npm_package(catalog_entry))
            args = list(catalog_entry.get('args') or [])

        entry = {'id': preset['id'], 'name': preset['name'], 'enabled': True,
                 'command': command, 'args': args,
                 'env': merged_env, 'url': preset.get('url', ''),
                 'auth_header_env': preset.get('auth_header_env', ''),
                 'tools_count': preset.get('tools_count', '')}
        if existing is None:
            servers.append(entry)
        else:
            servers[existing] = entry

        saved = elo_config.save_config({'mcp_servers': servers})
        _json_response(handler, 200, {
            "ok": True,
            "preset": preset['id'],
            "requires_env": secret_env,
            "config": saved,
        })
    except Exception as exc:
        _api_failure(handler, 'api/mcp/presets/install', exc)



_ALLOWED_MCP_IMAGE_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _is_allowed_mcp_image_path(target_path: Path | str, extra_roots: list[Path] | None = None) -> bool:
    """Valida se o arquivo solicitado em /api/mcp/image é uma imagem local legítima gerada pelo Codex ou em pasta autorizada."""
    import tempfile
    try:
        raw_str = str(target_path or "").strip()
        if raw_str.startswith("\\\\?\\"):
            raw_str = raw_str[4:]
        if not raw_str:
            return False
        resolved = Path(raw_str).resolve()
        if not resolved.is_file():
            return False
        if resolved.suffix.lower() not in _ALLOWED_MCP_IMAGE_MIMES:
            return False

        home = Path.home()
        allowed_roots: list[Path] = [
            home / ".codex" / "generated_images",
            home / "Documents" / "Codex",
            home / "Desktop",
            home / "Pictures",
            home / "Downloads",
            Path(tempfile.gettempdir()) / "elo_codex_bridge_tasks",
            Path(__file__).resolve().parent,
        ]
        if extra_roots:
            allowed_roots.extend(extra_roots)
        try:
            import elo_config
            for r in elo_config._read_config_json().get("allowed_paths", []):
                if r:
                    allowed_roots.append(Path(r))
        except Exception:
            pass

        for root_dir in allowed_roots:
            try:
                if resolved.is_relative_to(root_dir.resolve()):
                    return True
            except Exception:
                continue
        return False
    except Exception:
        return False


def _handle_api_mcp_image(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Serve imagens locais geradas pelo Codex para projeção no painel holográfico MCP."""
    try:
        from urllib.parse import urlparse, parse_qs, unquote
        parsed = urlparse(handler.path)
        qs = parse_qs(parsed.query)
        raw_path = unquote(str((qs.get("path") or [""])[0]).strip())
        if raw_path.startswith("file:///"):
            raw_path = unquote(raw_path[len("file:///"):])
            if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
                raw_path = raw_path[1:]
        if raw_path.startswith("\\\\?\\"):
            raw_path = raw_path[4:]
        if not _is_allowed_mcp_image_path(raw_path):
            handler.send_error(403, "Imagem MCP fora das pastas permitidas ou inexistente.")
            return
        resolved = Path(raw_path).resolve()
        mime = _ALLOWED_MCP_IMAGE_MIMES.get(resolved.suffix.lower(), "application/octet-stream")
        data = resolved.read_bytes()
        handler.send_response(200)
        handler.send_header("Content-Type", mime)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "public, max-age=3600")
        _cors_end_headers(handler)
        handler.wfile.write(data)
    except Exception as exc:
        _api_failure(handler, "api/mcp/image", exc)


def _handle_api_google_status(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Retorna o status público (sem tokens) da preparação/conexão Google Account (Agenda & Gmail)."""
    try:
        import elo_google_bridge
        _json_response(handler, 200, elo_google_bridge.get_google_connection_status())
    except Exception as exc:
        _api_failure(handler, 'api/google/status', exc)


def _diary_persona_request(func):
    import functools
    @functools.wraps(func)
    def scoped(handler):
        import elo_memory
        from personas import persona_from_path
        with elo_memory.persona_scope(persona_from_path(handler.path)):
            return func(handler)
    return scoped


@_diary_persona_request
def _handle_api_diary_list(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_diary
        entries = elo_diary.list_diary_entries()
        _json_response(handler, 200, {"entries": entries, "notes": entries, "count": len(entries)})
    except Exception as exc:
        _api_failure(handler, 'api/diary', exc)


@_diary_persona_request
def _handle_api_diary_note(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_diary
        import urllib.parse
        query = urllib.parse.urlparse(handler.path).query
        params = urllib.parse.parse_qs(query)
        filename = params.get("file", [""])[0]
        note = elo_diary.get_diary_note_content(filename)
        if not note:
            _json_response(handler, 404, {"error": "Nota do diário não encontrada."})
            return
        if "body" not in note:
            note["body"] = note.get("content", "")
        _json_response(handler, 200, note)
    except Exception as exc:
        _api_failure(handler, 'api/diary/note', exc)


@_diary_persona_request
def _handle_api_diary_open_folder(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_diary
        from commercial_paths import get_data_dir
        elo_diary.ensure_shared_diary_dir()
        d_dir = elo_diary.ensure_diary_dir()
        d_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(d_dir))
        except Exception:
            import subprocess
            subprocess.Popen(['explorer.exe', str(d_dir)])
        _json_response(handler, 200, {"ok": True, "path": str(d_dir)})
    except Exception as exc:
        _api_failure(handler, 'api/diary/open-folder', exc)


@_diary_persona_request
def _handle_api_diary_delete(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_diary
        payload = _read_json_body(handler) or {}
        filename = str(payload.get("filename") or payload.get("file") or "").strip()
        title = str(payload.get("title") or "").strip()
        res = elo_diary.delete_diary_note(filename=filename, title=title)
        if res.get("status") == "deleted":
            send_event({"type": "diary_updated"})
            _json_response(handler, 200, {"ok": True, **res})
        elif res.get("status") == "not_found":
            _json_response(handler, 404, {"ok": False, **res})
        else:
            _json_response(handler, 400, {"ok": False, **res})
    except Exception as exc:
        _api_failure(handler, 'api/diary/delete', exc)


@_diary_persona_request
def _handle_api_agenda_overview(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_agenda
        import urllib.parse
        query = urllib.parse.urlparse(handler.path).query
        params = urllib.parse.parse_qs(query)
        date_filter = params.get("date", [""])[0]
        _json_response(handler, 200, elo_agenda.get_agenda_overview(date=date_filter))
    except Exception as exc:
        _api_failure(handler, 'api/agenda', exc)


@_diary_persona_request
def _handle_api_agenda_reminder(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_agenda
        payload = _read_json_body(handler)
        action = str(payload.get("action") or "create").strip().lower()
        if action == "toggle":
            res = elo_agenda.toggle_reminder(
                str(payload.get("id") or ""),
                completed=payload.get("completed"),
            )
        elif action == "delete":
            res = elo_agenda.delete_reminder(str(payload.get("id") or ""))
        else:
            res = elo_agenda.add_reminder(
                title=str(payload.get("title") or ""),
                date=str(payload.get("date") or ""),
                time=str(payload.get("time") or ""),
                theme=str(payload.get("theme") or ""),
                notes=str(payload.get("notes") or ""),
            )
        if res.get("status") in ("created", "updated", "deleted"):
            send_event({"type": "agenda_updated"})
        _json_response(handler, 200, {**res, "overview": elo_agenda.get_agenda_overview()})
    except Exception as exc:
        _api_failure(handler, 'api/agenda/reminder', exc)


@_diary_persona_request
def _handle_api_agenda_task(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_agenda
        payload = _read_json_body(handler)
        res = elo_agenda.manage_task(
            action=str(payload.get("action") or "create"),
            title=str(payload.get("title") or ""),
            priority=str(payload.get("priority") or ""),
            due_date=str(payload.get("due_date") or ""),
            notes=str(payload.get("notes") or ""),
            task_id=str(payload.get("id") or payload.get("task_id") or ""),
            completed=payload.get("completed"),
        )
        if res.get("status") in ("created", "updated", "deleted"):
            send_event({"type": "agenda_updated"})
        _json_response(handler, 200, {**res, "overview": elo_agenda.get_agenda_overview()})
    except Exception as exc:
        _api_failure(handler, 'api/agenda/task', exc)


@_diary_persona_request
def _handle_api_agenda_list(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_agenda
        payload = _read_json_body(handler)
        res = elo_agenda.manage_list(
            action=str(payload.get("action") or "create"),
            list_name=str(payload.get("list_name") or ""),
            list_id=str(payload.get("list_id") or payload.get("id") or ""),
            items=payload.get("items"),
            item_text=str(payload.get("item_text") or ""),
            item_index=payload.get("item_index"),
            category=str(payload.get("category") or "geral"),
            allow_empty=bool(payload.get("allow_empty", True)),
            checked=payload.get("checked"),
        )
        if res.get("status") in ("created", "updated", "deleted"):
            send_event({"type": "agenda_updated"})
        _json_response(handler, 200, {**res, "overview": elo_agenda.get_agenda_overview()})
    except Exception as exc:
        _api_failure(handler, 'api/agenda/list', exc)


def _dispatch_agenda_get(handler: http.server.BaseHTTPRequestHandler, clean_path: str) -> bool:
    if clean_path == "/api/agenda":
        _handle_api_agenda_overview(handler)
        return True
    return False


def _dispatch_agenda_post(handler: http.server.BaseHTTPRequestHandler, clean_path: str) -> bool:
    if clean_path == "/api/agenda/reminder":
        _handle_api_agenda_reminder(handler)
        return True
    if clean_path == "/api/agenda/task":
        _handle_api_agenda_task(handler)
        return True
    if clean_path == "/api/agenda/list":
        _handle_api_agenda_list(handler)
        return True
    return False


def _start_agenda_reminder_watcher() -> None:
    """Thread leve em background que monitora agendamentos compartilhados para ULTRON e JINX."""
    def _watch() -> None:
        from datetime import datetime
        import elo_agenda
        import elo_memory
        from elo_task_queue import get_task_queue

        while True:
            time.sleep(10)
            try:
                get_task_queue().run_due_routines(datetime.now().astimezone())
            except Exception as exc:
                logger.debug("[agenda watcher] Erro ao verificar rotinas: %s", exc)
            try:
                upcoming_items = elo_agenda.check_upcoming_reminders(lead_minutes=15)
                for rem in upcoming_items:
                    for p in ("elo", "jinx"):
                        with elo_memory.persona_scope(p):
                            send_event({"type": "agenda_reminder_upcoming", "reminder": rem})
                        if has_active_live_session(p):
                            try:
                                from google.genai import types
                                mins = rem.get("minutes_until", 15)
                                note_part = f" Notas: {rem.get('notes')}" if rem.get("notes") else ""
                                broadcast_live_turns_threadsafe(
                                    [types.Content(
                                        role="user",
                                        parts=[types.Part.from_text(
                                            text=(
                                                f"[PRÉ-ALERTA DE AGENDA EM ~{mins} MIN ({rem.get('time')} de {rem.get('date')})]: "
                                                f"Tema '{rem.get('theme')}': '{rem.get('title')}'.{note_part} "
                                                "Dê um aviso rápido e amigável ao usuário de que esse compromisso está chegando."
                                            )
                                        )],
                                    )],
                                    turn_complete=True,
                                    persona=p,
                                )
                            except Exception:
                                pass
                due_items = elo_agenda.check_due_reminders()
                for rem in due_items:
                    for p in ("elo", "jinx"):
                        with elo_memory.persona_scope(p):
                            send_event({"type": "agenda_reminder_due", "reminder": rem})
                            send_event({"type": "agenda_updated"})
                        if has_active_live_session(p):
                            try:
                                from google.genai import types
                                note_part = f" Notas: {rem.get('notes')}" if rem.get("notes") else ""
                                broadcast_live_turns_threadsafe(
                                    [types.Content(
                                        role="user",
                                        parts=[types.Part.from_text(
                                            text=(
                                                f"[LEMBRETE INTERNO DA AGENDA NO HORÁRIO ({rem.get('time')} de {rem.get('date')})]: "
                                                f"Tema '{rem.get('theme')}': '{rem.get('title')}'.{note_part} "
                                                "Avise o usuário de forma natural e prestativa agora."
                                            )
                                        )],
                                    )],
                                    turn_complete=True,
                                    persona=p,
                                )
                            except Exception:
                                pass
            except Exception as exc:
                logger.debug("[agenda watcher] Erro ao verificar lembretes: %s", exc)

    threading.Thread(target=_watch, daemon=True, name="agenda-reminder-watcher").start()




def _media_request(func):
    @functools.wraps(func)
    def guarded(handler, *args, **kwargs):
        import elo_music
        if not elo_music.media_enabled():
            _json_response(handler, 403, {'error': 'Habilite a permissão de mídia nas configurações.'})
            return
        return func(handler, *args, **kwargs)
    return guarded


@_media_request
def _handle_api_music_list(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_music
        tracks = elo_music.list_tracks()
        _json_response(handler, 200, {"tracks": tracks, "count": len(tracks)})
    except Exception as exc:
        _api_failure(handler, 'api/music', exc)


def _parse_byte_range(range_header: str, total_size: int) -> Optional[tuple[str, int, int]]:
    """Analisa header HTTP Range único (`bytes=start-end`)."""
    if not range_header or total_size <= 0:
        return None
    raw = range_header.strip()
    if not raw.lower().startswith("bytes=") or "," in raw:
        return None
    spec = raw[6:].strip()
    if "-" not in spec:
        return ("invalid", 0, 0)
    start_str, end_str = spec.split("-", 1)
    try:
        if start_str == "":
            suffix = int(end_str)
            if suffix <= 0:
                return ("invalid", 0, 0)
            start = max(0, total_size - suffix)
            end = total_size - 1
            return ("ok", start, end)
        start = int(start_str)
        end = int(end_str) if end_str != "" else total_size - 1
        if start < 0 or end < start or start >= total_size:
            return ("invalid", 0, 0)
        end = min(end, total_size - 1)
        return ("ok", start, end)
    except ValueError:
        return ("invalid", 0, 0)


@_media_request
def _handle_api_music_stream(handler: http.server.BaseHTTPRequestHandler, is_head: bool = False) -> None:
    try:
        import elo_music
        import urllib.parse
        handler.connection.settimeout(30)
        query = urllib.parse.urlparse(handler.path).query
        params = urllib.parse.parse_qs(query)
        filename = params.get("file", [""])[0]
        custom_path = params.get("path", [""])[0]
        file_path = elo_music.resolve_track_file(custom_path or filename)
        if not file_path or not file_path.exists():
            _json_response(handler, 404, {"error": "Faixa de música não encontrada."})
            return

        stat = file_path.stat()
        total_size = stat.st_size
        content_type = "audio/mpeg"
        if file_path.suffix.lower() == ".wav":
            content_type = "audio/wav"
        elif file_path.suffix.lower() == ".ogg":
            content_type = "audio/ogg"
        elif file_path.suffix.lower() == ".m4a":
            content_type = "audio/mp4"
        elif file_path.suffix.lower() == ".flac":
            content_type = "audio/flac"

        range_header = handler.headers.get("Range", "")
        parsed_range = _parse_byte_range(range_header, total_size)
        if parsed_range and parsed_range[0] == "invalid":
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{total_size}")
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return

        if parsed_range and parsed_range[0] == "ok":
            _, start, end = parsed_range
            chunk_len = (end - start) + 1
            handler.send_response(206)
            handler.send_header("Content-Type", content_type)
            handler.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
            handler.send_header("Content-Length", str(chunk_len))
            handler.send_header("Accept-Ranges", "bytes")
            handler.send_header("Cache-Control", "no-store")
            handler.end_headers()
            if is_head:
                return
            remaining = chunk_len
            with open(file_path, "rb") as f:
                f.seek(start)
                while remaining > 0:
                    data = f.read(min(65536, remaining))
                    if not data:
                        break
                    handler.wfile.write(data)
                    remaining -= len(data)
            return

        handler.send_response(200)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(total_size))
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Cache-Control", "no-store")
        handler.end_headers()

        if is_head:
            return

        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                handler.wfile.write(chunk)
    except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError):
        pass
    except OSError as exc:
        if getattr(exc, "winerror", None) in (10053, 10054, 10060):
            pass
        else:
            _log_failure('api/music/stream', exc)
    except Exception as exc:
        _log_failure('api/music/stream', exc)


@_media_request
def _handle_api_music_open_folder(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_music
        m_dir = elo_music.ensure_music_dir()
        os.startfile(str(m_dir))
        _json_response(handler, 200, {"ok": True, "path": str(m_dir)})
    except Exception as exc:
        _api_failure(handler, 'api/music/open-folder', exc)


def _handle_api_music_pick_folder(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        handler.connection.settimeout(120)
        import elo_music
        chosen = elo_music.pick_music_folder_dialog()
        if not chosen:
            _json_response(handler, 200, {"ok": False, "cancelled": True, "error": "Nenhuma pasta selecionada."})
            return
        res = elo_music.authorize_and_load_folder(chosen)
        tracks = elo_music.list_tracks(include_external=True)
        _json_response(handler, 200, {
            "ok": bool(res.get("ok")),
            "folder_path": res.get("folder_path", chosen),
            "folder_name": res.get("folder_name", Path(chosen).name),
            "total_tracks": res.get("total_tracks", 0),
            "tracks": tracks,
            "error": res.get("error"),
        })
    except Exception as exc:
        _api_failure(handler, 'api/music/pick-folder', exc)


def _handle_api_music_load_folder(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_music
        body = _read_json_body(handler) or {}
        folder_hint = str(body.get("folder", "")).strip()
        if not folder_hint:
            _json_response(handler, 400, {"ok": False, "error": "Informe o nome ou caminho da pasta de músicas."})
            return
        res = elo_music.authorize_and_load_folder(folder_hint)
        tracks = elo_music.list_tracks(include_external=True)
        _json_response(handler, 200, {
            "ok": bool(res.get("ok")),
            "folder_path": res.get("folder_path", folder_hint),
            "folder_name": res.get("folder_name", folder_hint),
            "total_tracks": res.get("total_tracks", 0),
            "tracks": tracks,
            "error": res.get("error"),
        })
    except Exception as exc:
        _api_failure(handler, 'api/music/load-folder', exc)


@_media_request
def _handle_api_music_state(handler: http.server.BaseHTTPRequestHandler, is_post: bool = False) -> None:
    try:
        import elo_music
        if not is_post:
            _json_response(handler, 200, {
                "ok": True,
                "playing": elo_music.is_playing(),
                "track": elo_music.get_active_track(),
            })
            return
        body = _read_json_body(handler) or {}
        playing = bool(body.get("playing", False))
        track = body.get("track")
        ok, synced = elo_music.set_playback_state(
            track if isinstance(track, dict) else None,
            playing,
            client_id=body.get("client_id"),
            explicit=bool(body.get("explicit", False)),
            from_unload=bool(body.get("from_unload", False)),
        )
        if not ok:
            _json_response(handler, 404, {"ok": False, "error": "Faixa de música não encontrada ou não autorizada."})
            return
        _json_response(handler, 200, {
            "ok": True,
            "playing": elo_music.is_playing(),
            "track": synced,
        })
    except Exception as exc:
        _api_failure(handler, 'api/music/state', exc)


@_media_request
def _handle_api_music_next(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        import elo_tools
        import elo_music
        import urllib.parse
        with elo_memory.persona_scope(_active_persona):
            msg = elo_tools.control_music(action="next")
        payload: dict[str, Any] = {"ok": True, "message": msg}
        track = elo_music.get_active_track()
        if isinstance(track, dict):
            file_query = urllib.parse.quote(track.get("filename", ""))
            path_query = urllib.parse.quote(track.get("path", ""))
            payload["track"] = track
            payload["url"] = f"/api/music/stream?file={file_query}&path={path_query}"
        _json_response(handler, 200, payload)
    except Exception as exc:
        _api_failure(handler, 'api/music/next', exc)


@_media_request
def _handle_api_music_action(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        import elo_tools
        body = _read_json_body(handler) or {}
        act = str(body.get("action", "play_pause")).strip().lower()

        with elo_memory.persona_scope(_active_persona):
            msg = elo_tools.control_music(action=act)
        _json_response(handler, 200, {"ok": True, "action": act, "message": msg})
    except Exception as exc:
        _api_failure(handler, 'api/music/action', exc)


@_media_request
def _handle_api_music_prev(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        import elo_tools
        import elo_music
        import urllib.parse
        with elo_memory.persona_scope(_active_persona):
            msg = elo_tools.control_music(action="previous")
        payload: dict[str, Any] = {"ok": True, "message": msg}
        track = elo_music.get_active_track()
        if isinstance(track, dict):
            file_query = urllib.parse.quote(track.get("filename", ""))
            path_query = urllib.parse.quote(track.get("path", ""))
            payload["track"] = track
            payload["url"] = f"/api/music/stream?file={file_query}&path={path_query}"
        _json_response(handler, 200, payload)
    except Exception as exc:
        _api_failure(handler, 'api/music/prev', exc)


def _handle_api_vision_toggle(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        body = _read_json_body(handler) or {}
        enable = bool(body.get("enable", True))
        import elo_tools
        with elo_memory.persona_scope(_active_persona):
            msg = elo_tools.toggle_screen_vision(enable=enable)
        _json_response(handler, 200, {"ok": True, "enable": enable, "message": msg})
    except Exception as exc:
        _api_failure(handler, 'api/vision/toggle', exc)


def _handle_api_camera_toggle(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_memory
        body = _read_json_body(handler) or {}
        enable = bool(body.get("enable", True))
        import elo_tools
        with elo_memory.persona_scope(_active_persona):
            msg = elo_tools.toggle_camera_vision(enable=enable)
        _json_response(handler, 200, {"ok": True, "enable": enable, "message": msg})
    except Exception as exc:
        _api_failure(handler, 'api/camera/toggle', exc)


def _handle_api_client_closed(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        record_client_closed()
        _json_response(handler, 200, {"ok": True})
    except Exception as exc:
        _api_failure(handler, 'api/app/client-closed', exc)


def _handle_api_config(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        cfg = elo_config.get_config(mask_secrets=True)
        _json_response(handler, 200, cfg)
    except Exception as exc:
        _api_failure(handler, 'api/config/read', exc)


def _file_action_chat_notice(action: str, result: dict) -> str:
    """Texto curto para o chat quando uma operacao de arquivo e aprovada, cancelada, desfeita ou falha.

    O cartao de aprovacao so atualiza a si mesmo. Sem este aviso o assistente diz que vai mover
    arquivos e a conclusao nunca chega ao chat (so aparece quando o usuario pergunta).
    """
    if not result.get('ok'):
        error = str(result.get('error') or 'erro desconhecido').strip()
        what = {
            'approve': 'aplicar as opera\u00e7\u00f5es de arquivo',
            'undo': 'desfazer a opera\u00e7\u00e3o de arquivo',
        }.get(action, 'concluir a opera\u00e7\u00e3o de arquivo')
        return f"N\u00e3o foi poss\u00edvel {what}: {error}"
    if action == 'approve':
        operations = [item for item in (result.get('history') or []) if isinstance(item, dict)]
        lines = [f"Conclu\u00eddo: {result.get('message') or 'opera\u00e7\u00f5es de arquivo conclu\u00eddas.'}"]
        for item in operations[:5]:
            verb = 'Exclu\u00eddo' if item.get('action') == 'delete' else 'Movido'
            lines.append(f"\u2022 {verb}: {item.get('label') or item.get('id') or 'item'}")
        if len(operations) > 5:
            lines.append(f"\u2022 e mais {len(operations) - 5}")
        lines.append('Voc\u00ea pode desfazer pelo cart\u00e3o "Arquivos recentes".')
        return "\n".join(lines)
    return f"Conclu\u00eddo: {result.get('message') or 'opera\u00e7\u00e3o conclu\u00edda.'}"


def _handle_api_file_actions(handler: http.server.BaseHTTPRequestHandler, action: str = 'status') -> None:
    try:
        import elo_file_guard
        if action == 'status':
            _json_response(handler, 200, {
                'ok': True,
                'pending': elo_file_guard.get_pending_plan(),
                'history': elo_file_guard.get_recent_history(limit=8),
            })
            return
        body = _read_json_body(handler) or {}
        if not isinstance(body, dict):
            raise ValueError('Pedido de operação de arquivo inválido.')
        if action == 'approve':
            result = elo_file_guard.approve_file_action_plan(str(body.get('plan_id') or ''), approved_by='ui_button')
        elif action == 'cancel':
            result = elo_file_guard.cancel_file_action_plan(str(body.get('plan_id') or ''))
        elif action == 'undo':
            result = elo_file_guard.undo_file_operation(str(body.get('operation_id') or ''))
        else:
            raise ValueError('Ação de arquivo inválida.')
        try:
            _send_event_as(None, {'type': 'chat_injected', 'role': 'assistant',
                                  'text': _file_action_chat_notice(action, result)})
        except Exception:
            logger.debug('[file-actions] aviso de conclusao nao enviado ao chat', exc_info=True)
        _json_response(handler, 200 if result.get('ok') else 400, result)
    except ValueError as exc:
        _json_response(handler, 400, {'ok': False, 'error': str(exc)})
    except Exception as exc:
        _api_failure(handler, f'api/file-actions/{action}', exc)


def _handle_api_reasoning_test_key(handler: http.server.BaseHTTPRequestHandler) -> None:
    from elo_reasoning import PROVIDERS, test_provider_key
    from secret_store import read_secrets

    body = _read_json_body(handler)
    provider = body.get("provider") if isinstance(body, dict) else None
    if not isinstance(provider, str) or provider not in PROVIDERS:
        _json_response(handler, 400, {"ok": False, "error": "Provedor inválido."})
        return
    key = body.get("api_key", "")
    if not isinstance(key, str):
        _json_response(handler, 400, {"ok": False, "error": "Formato de chave inválido."})
        return
    if not key.strip():
        if provider in ('openai', 'anthropic'):
            try:
                import elo_config
                key = elo_config.get_provider_api_key(provider)
            except RuntimeError:
                _json_response(handler, 500, {"ok": False, "error": "Não foi possível abrir o cofre local."})
                return
        else:
            try:
                key = read_secrets().get("reasoning", {}).get(provider, {}).get("key", "")
            except RuntimeError:
                _json_response(handler, 500, {"ok": False, "error": "Não foi possível abrir o cofre local."})
                return
    status, result = test_provider_key(provider, key.strip())
    _json_response(handler, status, result)


def _handle_api_provider_key_import(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        result = elo_config.import_provider_api_keys(_read_json_body(handler))
        _json_response(handler, 200, {'ok': True, **result})
    except ValueError as exc:
        # Importer errors are deliberately generic and never include the uploaded body.
        _json_response(handler, 400, {'ok': False, 'error': str(exc)})
    except Exception as exc:
        _api_failure(handler, 'api/config/provider-keys/import', exc)


def _handle_api_provider_key_action(handler: http.server.BaseHTTPRequestHandler, action: str) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        provider = body.get('provider')
        key_id = body.get('id') or body.get('key_id')
        if not isinstance(provider, str):
            raise ValueError('Provedor inválido.')
        if not isinstance(key_id, str) or not key_id.strip():
            raise ValueError('Informe uma chave do banco.')
        if action == 'activate':
            config = elo_config.activate_provider_api_key(provider, key_id.strip(), repair_from=body.get('repair_from'))
            result = {'ok': True, 'config': config}
        elif action == 'remove':
            config = elo_config.remove_provider_api_key(provider, key_id.strip())
            result = {'ok': True, 'config': config}
        else:
            if provider not in __import__('elo_reasoning').PROVIDERS:
                raise ValueError('O teste de conexão ainda não está disponível para este provedor.')
            key = elo_config.get_provider_api_key(provider, key_id.strip())
            status, tested = __import__('elo_reasoning').test_provider_key(provider, key)
            key_status = 'available' if status == 200 else ('invalid' if status in (401, 403) else ('rate_limit' if status == 429 else 'untested'))
            config = elo_config.set_provider_api_key_status(provider, key_id.strip(), key_status)
            if status == 200:
                result = {'ok': True, **tested, 'config': config}
            else:
                result = {'ok': False, **tested, 'config': config}
        _json_response(handler, 200 if result.get('ok') else status, result)
    except ValueError as exc:
        _json_response(handler, 400, {'ok': False, 'error': str(exc)})
    except Exception as exc:
        _api_failure(handler, f'api/config/provider-keys/{action}', exc)


def _handle_api_mcp_test(handler: http.server.BaseHTTPRequestHandler) -> None:
    from mcp_runtime import MCPRuntime, repair_mcp_connection

    body = _read_json_body(handler)
    ident = body.get("id") if isinstance(body, dict) else None
    if not isinstance(ident, str) or not ident.strip():
        _json_response(handler, 400, {"ok": False, "error": "Informe o servidor MCP."})
        return
    try:
        if body.get("repair") is True:
            handler.connection.settimeout(240)
            result = repair_mcp_connection(ident)
        else:
            result = MCPRuntime().test_connection(ident)
        _json_response(handler, 200 if result["ok"] else 400, result)
    except Exception as exc:
        _api_failure(handler, 'api/mcp/test', exc)


def _handle_api_config_save(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        saved = elo_config.save_config(body)

        # Se o plugin browser-agent-chrome foi ativado, garante a ponte nativa registrada no Windows
        try:
            mcp_list = body.get("mcp_servers") or []
            if any(s.get("id") == "browser-agent-chrome" and s.get("enabled") for s in mcp_list if isinstance(s, dict)):
                res_base = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent)
                tools_b = res_base / "tools" / "browser-agent"
                if not tools_b.is_dir():
                    tools_b = Path(__file__).resolve().parent / "tools" / "browser-agent"
                _ensure_browser_agent_native_host(tools_b)
        except Exception as b_err:
            logger.warning("[api/config/save] Auto-configuração do browser-agent ignorada: %s", b_err)

        try:
            from chatbot_gemini_text import load_env_file
            load_env_file()
        except Exception:
            pass
        with _gemini_lock:
            _gemini_chat.clear()
        _json_response(handler, 200, {"ok": True, "config": saved})
    except Exception as exc:
        _api_failure(handler, 'api/config/save', exc)


def _handle_api_update_check(handler: http.server.BaseHTTPRequestHandler) -> None:
    import elo_updater
    try:
        _json_response(handler, 200, elo_updater.check_for_updates())
    except elo_updater.UpdateError as exc:
        _json_response(handler, 503, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/update/check", exc)


def _handle_api_update_apply(handler: http.server.BaseHTTPRequestHandler) -> None:
    import elo_updater
    try:
        result = elo_updater.apply_updates()
        _json_response(handler, 200, result)
    except elo_updater.UpdateError as exc:
        _json_response(handler, 409, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, "api/update/apply", exc)


def _handle_api_config_geocode(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        handler.connection.settimeout(30)
        body = _read_json_body(handler) or {}
        city = (body.get("city") or "").strip()
        state = (body.get("state") or "").strip()
        if not city:
            _json_response(handler, 400, {"ok": False, "error": "Informe a cidade para geocodificação."})
            return
        import weather_agent
        if body.get("choices") is True:
            if not 2 <= len(city) <= 100:
                _json_response(handler, 400, {"ok": False, "error": "Informe de 2 a 100 caracteres."})
                return
            try:
                choices = weather_agent.city_choices(city)
            except (OSError, ValueError):
                _json_response(handler, 503, {"ok": False, "error": "Busca indisponível. Tente novamente ou informe as coordenadas."})
                return
            _json_response(handler, 200, {"ok": True, "choices": choices})
            return
        geo = weather_agent.geocode_location(city, state)
        if geo:
            lat, lon, res_city, res_state, res_country = geo
            _json_response(handler, 200, {
                "ok": True,
                "latitude": lat,
                "longitude": lon,
                "city": res_city,
                "state": res_state,
                "country": res_country,
            })
        else:
            _json_response(handler, 404, {"ok": False, "error": "Localização não encontrada."})
    except Exception as exc:
        _api_failure(handler, 'api/config/geocode', exc)


def _handle_api_config_weather_test(handler: http.server.BaseHTTPRequestHandler) -> None:
    """Check the configured forecast provider without saving settings or showing secrets."""
    import math
    import elo_config

    try:
        handler.connection.settimeout(12)
        body = _read_json_body(handler) or {}
        if not isinstance(body, dict):
            _json_response(handler, 400, {"ok": False, "error": "Dados do teste inválidos."})
            return
        cfg = elo_config.get_config()
        if cfg.get("permissions", {}).get("internet") is False:
            _json_response(handler, 403, {"ok": False, "error": "Ative a permissão de Internet para testar a previsão."})
            return
        try:
            latitude = float(body.get("latitude"))
            longitude = float(body.get("longitude"))
        except (TypeError, ValueError, OverflowError):
            _json_response(handler, 400, {"ok": False, "error": "Selecione uma cidade e confirme as coordenadas."})
            return
        if (isinstance(body.get("latitude"), bool) or isinstance(body.get("longitude"), bool)
                or not math.isfinite(latitude) or not -90 <= latitude <= 90
                or not math.isfinite(longitude) or not -180 <= longitude <= 180):
            _json_response(handler, 400, {"ok": False, "error": "As coordenadas da localização são inválidas."})
            return
        try:
            identity = elo_config._weather_identity(body.get("weather_user_agent", ""))
            if not identity:
                raise ValueError("Informe uma identificação pública de aplicativo e um contato real.")
        except ValueError as exc:
            _json_response(handler, 400, {"ok": False, "error": str(exc)})
            return

        import met_weather
        try:
            forecast = met_weather.WeatherClient(identity).get(latitude, longitude)
        except met_weather.WeatherUnavailable as exc:
            _json_response(handler, 503, {"ok": False, "error": str(exc)})
            return
        _json_response(handler, 200, {
            "ok": True,
            "provider": "MET Norway",
            "temp_c": forecast.get("temp_c"),
            "forecast_at": forecast.get("forecast_at"),
            "updated_at": forecast.get("updated_at"),
        })
    except Exception as exc:
        _api_failure(handler, 'api/config/weather/test', exc)


def _refresh_runtime_keys() -> None:
    try:
        from chatbot_gemini_text import load_env_file
        load_env_file()
    except Exception:
        pass
    with _gemini_lock:
        _gemini_chat.clear()


def _handle_api_config_test_key(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        key = body.get("api_key")
        key_id = body.get("id") or body.get("key_id")
        pop_meta = getattr(elo_config, "pop_last_test_key_meta", None)
        if callable(pop_meta):
            pop_meta()
        ok, msg = elo_config.test_api_key(key, key_id=key_id)
        meta = pop_meta() if callable(pop_meta) else None
        auth_ok = bool(meta.get("auth_ok")) if isinstance(meta, dict) else bool(ok)
        error_code = str(meta.get("code") or "") if isinstance(meta, dict) else ""
        if not ok and body.get("quiet") is not True:
            _notify_active_live_provider_error(msg)
        cfg = elo_config.get_config(mask_secrets=True)
        _json_response(handler, 200, {
            "ok": ok,
            "auth_ok": auth_ok,
            "error_code": error_code,
            "message": msg,
            "config": cfg,
        })
    except Exception as exc:
        _api_failure(handler, 'api/config/test-key', exc)


def _handle_api_config_keys_add(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        api_key = body.get("api_key") or body.get("gemini_api_key") or ""
        label = str(body.get("label") or "").strip()
        make_active = body.get("activate", True) is not False
        cfg = elo_config.add_api_key(api_key, label=label, make_active=make_active)
        _refresh_runtime_keys()
        _json_response(handler, 200, {"ok": True, "config": cfg})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, 'api/config/keys/add', exc)


def _handle_api_config_keys_activate(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        key_id = str(body.get("id") or body.get("key_id") or "").strip()
        cfg = elo_config.activate_api_key(key_id, repair_from=body.get('repair_from'))
        _refresh_runtime_keys()
        _json_response(handler, 200, {"ok": True, "config": cfg})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, 'api/config/keys/activate', exc)


def _handle_api_config_keys_remove(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        body = _read_json_body(handler) or {}
        key_id = str(body.get("id") or body.get("key_id") or "").strip()
        cfg = elo_config.remove_api_key(key_id)
        _refresh_runtime_keys()
        _json_response(handler, 200, {"ok": True, "config": cfg})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, 'api/config/keys/remove', exc)


def _handle_api_config_sync_bionic(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        import elo_config
        servers = elo_config.sync_bionic_mcp()
        _json_response(handler, 200, {"ok": True, "servers": servers})
    except Exception as exc:
        _api_failure(handler, 'api/config/sync-bionic', exc)


def _handle_api_doctor_report(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        handler.connection.settimeout(30)
        import elo_doctor
        latest = elo_doctor.get_latest_report()
        if latest is None:
            _json_response(handler, 200, {"ok": True, "has_report": False, "report_path": "", "markdown_prompt": ""})
            return
        _json_response(handler, 200, {"ok": True, "has_report": True, **latest})
    except Exception as exc:
        _api_failure(handler, 'api/doctor/report', exc)


def _handle_api_doctor_run(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        handler.connection.settimeout(60)
        import elo_doctor
        import elo_memory
        import elo_tools
        body = _read_json_body(handler) or {}
        include_network = body.get("include_network", True) is not False
        gp = body.get("graphics_profile") if isinstance(body.get("graphics_profile"), dict) else None
        with elo_memory.persona_scope(_active_persona):
            if gp:
                elo_tools.update_ui_panel_state(graphics_profile=gp)
            report = elo_doctor.run_doctor(include_network=include_network, save_report=True, graphics_profile=gp)
        _json_response(handler, 200, report)
    except Exception as exc:
        _api_failure(handler, 'api/doctor/run', exc)


_EXTERNAL_URL_ALLOWED_HOSTS = frozenset({
    "aistudio.google.com",
    "google.com",
    "www.google.com",
    "maps.google.com",
    "earth.google.com",
})


def _windows_default_https_progid() -> str:
    """Return the Windows HTTPS UserChoice ProgId, or empty string when unavailable."""
    if os.name != "nt":
        return ""
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            val, _ = winreg.QueryValueEx(key, "ProgId")
        return str(val or "").strip()
    except Exception:
        return ""


def _validate_external_url(raw_url: Any) -> str:
    """Validate an explicit UI external URL against a strict HTTPS allowlist."""
    from urllib.parse import urlsplit

    if not isinstance(raw_url, str):
        raise ValueError("URL invalida.")
    url = raw_url.strip()
    if not url or len(url) > 512 or any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise ValueError("URL invalida.")
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "https"
        or parsed.username is not None
        or parsed.password is not None
        or host not in _EXTERNAL_URL_ALLOWED_HOSTS
    ):
        raise ValueError("Destino externo nao permitido.")
    return url


def _open_external_url(url: str) -> str:
    """Open an allowlisted URL in a non-Edge default browser or Google Chrome with deduplication."""
    import subprocess
    import webbrowser
    import elo_tools

    # Deduplication guard: impede que cliques repetidos ou múltiplos canais abram N abas da mesma URL
    recent = elo_tools._check_recent_launch_guard(url)
    if recent:
        logger.info(f"[_open_external_url] URL já aberta recentemente (evitando aba duplicada): {url}")
        return "Navegador (Já em Execução)"

    progid = _windows_default_https_progid() if os.name == "nt" else ""
    if os.name == "nt" and progid and not progid.lower().startswith("msedge"):
        webbrowser.open(url, new=2)
        elo_tools._record_launch_guard(url, "Navegador Padrão do Sistema")
        return "Navegador Padrão do Sistema"

    chrome_exe = elo_tools.find_chrome_executable() if os.name == "nt" else None
    if chrome_exe and os.path.isfile(chrome_exe):
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
        }
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        if creationflags:
            kwargs["creationflags"] = creationflags
        subprocess.Popen([chrome_exe, url], **kwargs)
        elo_tools._record_launch_guard(url, "Google Chrome")
        elo_tools._ensure_window_raised(process_hints=("chrome.exe",))
        return "Google Chrome"

    webbrowser.open(url, new=2)
    elo_tools._record_launch_guard(url, "Navegador Padrão do Sistema")
    return "Navegador Padrão do Sistema"


def _handle_api_app_installer(handler: http.server.BaseHTTPRequestHandler) -> None:
    from installer_packaging import installer_job

    body = _read_json_body(handler)
    action = body.get("action") if isinstance(body, dict) else None
    if action == "start":
        result = installer_job.start()
    elif action == "status":
        result = installer_job.status()
    elif action == "open-folder":
        result = installer_job.open_folder()
    else:
        result = {"ok": False, "error": "Ação de instalador inválida."}
    _json_response(handler, 200 if result["ok"] else 400, result)


def _handle_api_app_remote_start(handler: http.server.BaseHTTPRequestHandler) -> None:
    from remote_access import remote_access

    body = _read_json_body(handler)
    result = remote_access.dispatch(body if isinstance(body, dict) else {}, (HTTP_PORT, PORT, LIVE_PORT))
    _json_response(handler, 200 if result["ok"] else 409, result)


def _handle_api_app_dependencies(handler: http.server.BaseHTTPRequestHandler) -> None:
    from dependency_manager import dependency_manager

    body = _read_json_body(handler)
    action = body.get("action") if isinstance(body, dict) else None
    result = dependency_manager.dispatch(action)
    _json_response(handler, 200 if result["ok"] else 400, result)


def _handle_api_desktop_shortcut(handler: http.server.BaseHTTPRequestHandler) -> None:
    if os.name != "nt":
        _json_response(handler, 501, {"ok": False, "error": "Atalhos na área de trabalho estão disponíveis no Windows."})
        return
    from elo_desktop_app import create_desktop_shortcut

    try:
        create_desktop_shortcut()
        _json_response(handler, 200, {"ok": True})
    except Exception as exc:
        _api_failure(handler, "api/app/desktop-shortcut", exc)


def _handle_api_open_external_url(handler: http.server.BaseHTTPRequestHandler) -> None:
    try:
        body = _read_json_body(handler) or {}
        url = _validate_external_url(body.get("url"))
        browser_name = _open_external_url(url)
        _json_response(handler, 200, {"ok": True, "url": url, "browser": browser_name})
    except ValueError as exc:
        _json_response(handler, 400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        _api_failure(handler, 'api/open-external-url', exc)


def _local_authorities(port: int) -> set[str]:
    return {f'127.0.0.1:{port}', f'localhost:{port}'}


class _LocalSecurityMixin:
    """Shared gate before routing, including static requests and API-only fallback."""
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def parse_request(self):
        if not super().parse_request():
            return False
        hosts = self.headers.get_all('Host', [])
        origins = self.headers.get_all('Origin', [])
        authorities = _local_authorities(self.server.server_port)
        allowed_origins = {'http://' + host for host in authorities}
        is_notion_oauth_return = (self.command == 'GET' and
                                  self.path.split('?', 1)[0] == '/api/second-brain/oauth-callback')
        if (len(hosts) != 1 or hosts[0] not in authorities or len(origins) > 1
                or (origins and origins[0] not in allowed_origins and not is_notion_oauth_return)
                or (self.headers.get('Sec-Fetch-Site') == 'cross-site' and not is_notion_oauth_return)
                or (self.command == 'POST' and not origins)):
            self.send_error(403, 'Origem local obrigatoria.')
            self.close_connection = True
            return False
        self._validated_json_body = {}
        if self.command == 'POST':
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) > 1 or self.headers.get('Transfer-Encoding') is not None:
                self.send_error(400, 'Corpo de requisicao invalido.')
                self.close_connection = True
                return False
            try:
                value = lengths[0] if lengths else '0'
                if not value.isascii() or not value.isdecimal():
                    raise ValueError()
                length = int(value)
                if length > _max_body_for_path(self.path):
                    self.send_error(413, 'Corpo de requisicao muito grande.')
                    self.close_connection = True
                    return False
                if length and self.headers.get_content_type() != 'application/json':
                    self.send_error(415, 'JSON obrigatorio.')
                    self.close_connection = True
                    return False
                raw = self.rfile.read(length) if length else b'{}'
                if len(raw) != length and length:
                    raise ValueError()
                data = json.loads(raw.decode('utf-8'))
                if not isinstance(data, dict):
                    raise ValueError()
                self._validated_json_body = data
            except (ValueError, UnicodeError, OSError, RecursionError):
                self.send_error(400, 'Corpo de requisicao invalido.')
                self.close_connection = True
                return False
        return True

    def end_headers(self):
        origins = self.headers.get_all('Origin', [])
        if origins:
            self.send_header('Access-Control-Allow-Origin', origins[0])
            self.send_header('Vary', 'Origin')
        else:
            self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        super().end_headers()


class _APIOnlyHandler(_LocalSecurityMixin, http.server.BaseHTTPRequestHandler):
    """Minimal HTTP handler if frontend/dist is missing — still binds :3000 for the macOS app."""

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/api/second-brain/status":
            _handle_api_second_brain_status(self)
            return
        if self.path.split("?", 1)[0] == "/api/second-brain/oauth-callback":
            _handle_api_second_brain_oauth_callback(self)
            return
        if self.path.split("?", 1)[0] == "/api/update/check":
            _handle_api_update_check(self)
            return
        if self.path.split('?', 1)[0] in ('/api/holographic/telemetry', '/api/holographic/family', '/api/holographic/catalog'):
            _handle_holographic(self)
            return
        if self.path.split("?", 1)[0] == "/api/status":
            _handle_api_status(self)
            return
        if self.path.split("?", 1)[0] == "/api/ui/state":
            _handle_api_ui_state(self, is_post=False)
            return
        if self.path.split("?", 1)[0] == "/api/config":
            _handle_api_config(self)
            return
        if self.path.split("?", 1)[0] == "/api/tasks":
            _handle_api_task_queue(self)
            return
        if self.path.split("?", 1)[0] == "/api/memory/facts":
            _handle_api_memory_facts(self)
            return
        if self.path.split("?", 1)[0] == "/api/memory/recent":
            _handle_api_memory_recent(self)
            return
        if self.path.split("?", 1)[0] == "/api/conatus":
            _handle_api_conatus(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/presets":
            _handle_api_mcp_presets(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/registry/search":
            _handle_api_mcp_registry_search(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/image":
            _handle_api_mcp_image(self)
            return
        if self.path.split("?", 1)[0] == "/api/google/status":
            _handle_api_google_status(self)
            return
        if self.path.split("?", 1)[0] == "/api/diary":
            _handle_api_diary_list(self)
            return
        if self.path.split("?", 1)[0] == "/api/diary/note":
            _handle_api_diary_note(self)
            return
        if _dispatch_agenda_get(self, self.path.split("?", 1)[0]):
            return
        if self.path.split("?", 1)[0] == "/api/music/list":
            _handle_api_music_list(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/state":
            _handle_api_music_state(self, is_post=False)
            return
        if self.path.split("?", 1)[0] == "/api/music/stream":
            _handle_api_music_stream(self)
            return
        if self.path.split("?", 1)[0] == "/api/doctor/report":
            _handle_api_doctor_report(self)
            return
        if self.path.split("?", 1)[0] in ("/", "/index.html"):
            html = (
                "<!DOCTYPE html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\"/><title>ULTRON</title></head>"
                "<body style=\"font-family:system-ui;padding:2rem\">"
                "<h1>ULTRON</h1>"
                "<p>A interface ainda não foi compilada. Na pasta do projeto, execute:</p>"
                "<pre style=\"background:#eee;padding:1rem\">cd frontend && npm install && npm run build</pre>"
                "<p>Depois, reinicie o ULTRON.</p></body></html>"
            )
            b = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            _cors_end_headers(self)
            self.wfile.write(b)
            return
        self.send_error(404)

    def do_HEAD(self):
        if self.path.split("?", 1)[0] == "/api/music/stream":
            _handle_api_music_stream(self, is_head=True)
            return
        self.send_error(404)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_POST(self):
        if self.path.split("?", 1)[0] == "/api/second-brain/connect":
            _handle_api_second_brain_connect(self)
            return
        if self.path.split("?", 1)[0] == "/api/second-brain/pull":
            _handle_api_second_brain_pull(self)
            return
        if self.path.split("?", 1)[0] == "/api/second-brain/sync":
            _handle_api_second_brain_sync(self)
            return
        if self.path.split("?", 1)[0] == "/api/second-brain/disconnect":
            _handle_api_second_brain_disconnect(self)
            return
        if self.path.split("?", 1)[0] == "/api/update/apply":
            _handle_api_update_apply(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/provider-keys/import":
            _handle_api_provider_key_import(self)
            return
        for action in ("activate", "remove", "test"):
            if self.path.split("?", 1)[0] == f"/api/config/provider-keys/{action}":
                _handle_api_provider_key_action(self, action)
                return
        if self.path.split("?", 1)[0] == "/api/config":
            _handle_api_config_save(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/reasoning/test-key":
            _handle_api_reasoning_test_key(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/test":
            _handle_api_mcp_test(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/presets/install":
            _handle_api_mcp_preset_install(self)
            return
        if self.path.split("?", 1)[0] == "/api/mcp/registry/install":
            _handle_api_mcp_registry_install(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/sync-bionic":
            _handle_api_config_sync_bionic(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/test-key":
            _handle_api_config_test_key(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/keys/add":
            _handle_api_config_keys_add(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/keys/activate":
            _handle_api_config_keys_activate(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/keys/remove":
            _handle_api_config_keys_remove(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/keys/test":
            _handle_api_config_test_key(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/geocode":
            _handle_api_config_geocode(self)
            return
        if self.path.split("?", 1)[0] == "/api/config/weather/test":
            _handle_api_config_weather_test(self)
            return
        if self.path.split("?", 1)[0] == "/api/mute":
            _handle_api_mute(self)
            return
        if self.path.split("?", 1)[0] == "/api/chat":
            _handle_api_chat(self)
            return
        if self.path.split("?", 1)[0] == "/api/voice-preview":
            _handle_api_voice_preview(self)
            return
        if self.path.split("?", 1)[0] == "/api/tts":
            _handle_api_tts(self)
            return
        if self.path.split("?", 1)[0] == "/api/diary/open-folder":
            _handle_api_diary_open_folder(self)
            return
        if self.path.split("?", 1)[0] == "/api/diary/delete":
            _handle_api_diary_delete(self)
            return
        if _dispatch_agenda_post(self, self.path.split("?", 1)[0]):
            return
        if self.path.split("?", 1)[0] == "/api/music/open-folder":
            _handle_api_music_open_folder(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/pick-folder":
            _handle_api_music_pick_folder(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/load-folder":
            _handle_api_music_load_folder(self)
            return
        if self.path.split("?", 1)[0] in ("/api/music/action", "/api/media/action"):
            _handle_api_music_action(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/next":
            _handle_api_music_next(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/prev":
            _handle_api_music_prev(self)
            return
        if self.path.split("?", 1)[0] == "/api/music/state":
            _handle_api_music_state(self, is_post=True)
            return
        if self.path.split("?", 1)[0] == "/api/vision/toggle":
            _handle_api_vision_toggle(self)
            return
        if self.path.split("?", 1)[0] in ("/api/camera/toggle", "/api/vision/camera"):
            _handle_api_camera_toggle(self)
            return
        if self.path.split("?", 1)[0] == "/api/open-external-url":
            _handle_api_open_external_url(self)
            return
        if self.path.split("?", 1)[0] == "/api/tasks":
            _handle_api_task_queue(self)
            return
        if self.path.split("?", 1)[0] == "/api/memory/facts":
            _handle_api_memory_facts(self)
            return
        if self.path.split("?", 1)[0] == "/api/memory/import":
            _handle_api_memory_import(self)
            return
        if self.path.split("?", 1)[0] == "/api/app/remote-start":
            _handle_api_app_remote_start(self)
            return
        if self.path.split("?", 1)[0] == "/api/app/dependencies":
            _handle_api_app_dependencies(self)
            return
        if self.path.split("?", 1)[0] == "/api/app/installer":
            _handle_api_app_installer(self)
            return
        if self.path.split("?", 1)[0] == "/api/app/desktop-shortcut":
            _handle_api_desktop_shortcut(self)
            return
        if self.path.split("?", 1)[0] == "/api/app/client-closed":
            _handle_api_client_closed(self)
            return
        if self.path.split("?", 1)[0] == "/api/doctor/run":
            _handle_api_doctor_run(self)
            return
        if self.path.split("?", 1)[0] == "/api/ui/state":
            _handle_api_ui_state(self, is_post=True)
            return
        self.send_error(404)


def _serve_http() -> None:
    """Serve frontend/dist/ on HTTP_PORT; if dist is missing, still listen (API + stub page)."""
    has_dist = _DIST_DIR.is_dir()

    if not has_dist:
        msg = (
            f"[http-server] {_DIST_DIR} fehlt — starte nur API auf Port {HTTP_PORT} "
            "(cd frontend && npm run build für die volle UI)\n"
        )
        logger.warning(msg.strip())
        print(msg, flush=True)

        with _retry_bind_sync(lambda: http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), _APIOnlyHandler)) as httpd:
            logger.info("[http-server] API-only http://localhost:%d", HTTP_PORT)
            print(f"[http-server] listening on http://127.0.0.1:{HTTP_PORT} (API-only)\n", flush=True)
            httpd.serve_forever()
        return

    class _QuietHandler(_LocalSecurityMixin, http.server.SimpleHTTPRequestHandler):
        index_pages = ("index.html", "index.htm")

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(_DIST_DIR), **kwargs)

        def log_message(self, *_):
            pass

        def send_head(self):
            # SimpleHTTPRequestHandler follows links by default, including index pages.
            try:
                root = Path(self.directory).resolve()
                target = Path(self.translate_path(self.path)).resolve()
                if not target.is_relative_to(root):
                    self.send_error(403)
                    return None
                if target.is_dir():
                    index_pages = getattr(self, "index_pages", ("index.html", "index.htm"))
                    for name in index_pages:
                        index = target / name
                        if index.exists() and not index.resolve().is_relative_to(root):
                            self.send_error(403)
                            return None
            except (OSError, ValueError, RuntimeError):
                self.send_error(403)
                return None
            return super().send_head()

        def do_GET(self):
            if self.path.split("?", 1)[0] == "/api/second-brain/status":
                _handle_api_second_brain_status(self)
                return
            if self.path.split("?", 1)[0] == "/api/second-brain/oauth-callback":
                _handle_api_second_brain_oauth_callback(self)
                return
            if self.path.split("?", 1)[0] == "/api/update/check":
                _handle_api_update_check(self)
                return
            if self.path.split('?', 1)[0] in ('/api/holographic/telemetry', '/api/holographic/family', '/api/holographic/catalog'):
                _handle_holographic(self)
                return
            if self.path.split("?", 1)[0] == "/api/status":
                _handle_api_status(self)
                return
            if self.path.split("?", 1)[0] == "/api/tool-policy/catalog":
                _handle_api_tool_policy_catalog(self)
                return
            if self.path.split("?", 1)[0] == "/api/file-actions/status":
                _handle_api_file_actions(self, 'status')
                return
            if self.path.split("?", 1)[0] == "/api/ui/state":
                _handle_api_ui_state(self, is_post=False)
                return
            if self.path.split("?", 1)[0] == "/api/config":
                _handle_api_config(self)
                return
            if self.path.split("?", 1)[0] == "/api/tasks":
                _handle_api_task_queue(self)
                return
            if self.path.split("?", 1)[0] == "/api/memory/facts":
                _handle_api_memory_facts(self)
                return
            if self.path.split("?", 1)[0] == "/api/memory/recent":
                _handle_api_memory_recent(self)
                return
            if self.path.split("?", 1)[0] == "/api/conatus":
                _handle_api_conatus(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/presets":
                _handle_api_mcp_presets(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/registry/search":
                _handle_api_mcp_registry_search(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/image":
                _handle_api_mcp_image(self)
                return
            if self.path.split("?", 1)[0] == "/api/google/status":
                _handle_api_google_status(self)
                return
            if self.path.split("?", 1)[0] == "/api/diary":
                _handle_api_diary_list(self)
                return
            if self.path.split("?", 1)[0] == "/api/diary/note":
                _handle_api_diary_note(self)
                return
            if _dispatch_agenda_get(self, self.path.split("?", 1)[0]):
                return
            if self.path.split("?", 1)[0] == "/api/music/list":
                _handle_api_music_list(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/state":
                _handle_api_music_state(self, is_post=False)
                return
            if self.path.split("?", 1)[0] == "/api/music/stream":
                _handle_api_music_stream(self)
                return
            if self.path.split("?", 1)[0] == "/api/doctor/report":
                _handle_api_doctor_report(self)
                return
            if self.path.split("?", 1)[0] == "/api/telemetry/quota":
                import elo_quota_sentinel
                _json_response(self, 200, elo_quota_sentinel.get_telemetry_summary())
                return
            super().do_GET()

        def do_HEAD(self):
            if self.path.split("?", 1)[0] == "/api/music/stream":
                _handle_api_music_stream(self, is_head=True)
                return
            super().do_HEAD()

        def do_POST(self):
            if self.path.split("?", 1)[0] == "/api/second-brain/connect":
                _handle_api_second_brain_connect(self)
                return
            if self.path.split("?", 1)[0] == "/api/second-brain/pull":
                _handle_api_second_brain_pull(self)
                return
            if self.path.split("?", 1)[0] == "/api/second-brain/sync":
                _handle_api_second_brain_sync(self)
                return
            if self.path.split("?", 1)[0] == "/api/second-brain/disconnect":
                _handle_api_second_brain_disconnect(self)
                return
            for action in ('approve', 'cancel', 'undo'):
                if self.path.split("?", 1)[0] == f"/api/file-actions/{action}":
                    _handle_api_file_actions(self, action)
                    return
            if self.path.split("?", 1)[0] == "/api/update/apply":
                _handle_api_update_apply(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/provider-keys/import":
                _handle_api_provider_key_import(self)
                return
            for action in ("activate", "remove", "test"):
                if self.path.split("?", 1)[0] == f"/api/config/provider-keys/{action}":
                    _handle_api_provider_key_action(self, action)
                    return
            if self.path.split("?", 1)[0] == "/api/config":
                _handle_api_config_save(self)
                return
            if self.path.split("?", 1)[0] == "/api/telemetry/quota/project":
                import elo_tools
                res = elo_tools.get_api_quota_telemetry()
                _json_response(self, 200, {"ok": True, "result": res})
                return
            if self.path.split("?", 1)[0] == "/api/config/reasoning/test-key":
                _handle_api_reasoning_test_key(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/test":
                _handle_api_mcp_test(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/presets/install":
                _handle_api_mcp_preset_install(self)
                return
            if self.path.split("?", 1)[0] == "/api/mcp/registry/install":
                _handle_api_mcp_registry_install(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/sync-bionic":
                _handle_api_config_sync_bionic(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/test-key":
                _handle_api_config_test_key(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/keys/add":
                _handle_api_config_keys_add(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/keys/activate":
                _handle_api_config_keys_activate(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/keys/remove":
                _handle_api_config_keys_remove(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/keys/test":
                _handle_api_config_test_key(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/geocode":
                _handle_api_config_geocode(self)
                return
            if self.path.split("?", 1)[0] == "/api/config/weather/test":
                _handle_api_config_weather_test(self)
                return
            if self.path.split("?", 1)[0] == "/api/mute":
                _handle_api_mute(self)
                return
            if self.path.split("?", 1)[0] == "/api/chat":
                _handle_api_chat(self)
                return
            if self.path.split("?", 1)[0] == "/api/voice-preview":
                _handle_api_voice_preview(self)
                return
            if self.path.split("?", 1)[0] == "/api/tts":
                _handle_api_tts(self)
                return
            if self.path.split("?", 1)[0] == "/api/diary/open-folder":
                _handle_api_diary_open_folder(self)
                return
            if self.path.split("?", 1)[0] == "/api/diary/delete":
                _handle_api_diary_delete(self)
                return
            if _dispatch_agenda_post(self, self.path.split("?", 1)[0]):
                return
            if self.path.split("?", 1)[0] == "/api/music/open-folder":
                _handle_api_music_open_folder(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/pick-folder":
                _handle_api_music_pick_folder(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/load-folder":
                _handle_api_music_load_folder(self)
                return
            if self.path.split("?", 1)[0] in ("/api/music/action", "/api/media/action"):
                _handle_api_music_action(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/next":
                _handle_api_music_next(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/prev":
                _handle_api_music_prev(self)
                return
            if self.path.split("?", 1)[0] == "/api/music/state":
                _handle_api_music_state(self, is_post=True)
                return
            if self.path.split("?", 1)[0] == "/api/vision/toggle":
                _handle_api_vision_toggle(self)
                return
            if self.path.split("?", 1)[0] in ("/api/camera/toggle", "/api/vision/camera"):
                _handle_api_camera_toggle(self)
                return
            if self.path.split("?", 1)[0] == "/api/open-external-url":
                _handle_api_open_external_url(self)
                return
            if self.path.split("?", 1)[0] == "/api/tasks":
                _handle_api_task_queue(self)
                return
            if self.path.split("?", 1)[0] == "/api/memory/facts":
                _handle_api_memory_facts(self)
                return
            if self.path.split("?", 1)[0] == "/api/memory/import":
                _handle_api_memory_import(self)
                return
            if self.path.split("?", 1)[0] == "/api/app/remote-start":
                _handle_api_app_remote_start(self)
                return
            if self.path.split("?", 1)[0] == "/api/app/dependencies":
                _handle_api_app_dependencies(self)
                return
            if self.path.split("?", 1)[0] == "/api/app/installer":
                _handle_api_app_installer(self)
                return
            if self.path.split("?", 1)[0] == "/api/app/desktop-shortcut":
                _handle_api_desktop_shortcut(self)
                return
            if self.path.split("?", 1)[0] == "/api/app/client-closed":
                _handle_api_client_closed(self)
                return
            if self.path.split("?", 1)[0] == "/api/doctor/run":
                _handle_api_doctor_run(self)
                return
            if self.path.split("?", 1)[0] == "/api/ui/state":
                _handle_api_ui_state(self, is_post=True)
                return
            if self.path.split("?", 1)[0] == "/api/holographic/project":
                try:
                    payload = _read_json_body(self)
                    send_event(payload)
                    _json_response(self, 200, {"ok": True, "type": payload.get("type")})
                except Exception as exc:
                    _json_response(self, 500, {"ok": False, "error": str(exc)})
                return
            if self.path.split("?", 1)[0] == "/api/holographic/map":
                try:
                    payload = _read_json_body(self)
                    loc = payload.get("location", "")
                    mode = payload.get("mode", "globe")
                    import elo_tools
                    res = elo_tools.project_planetary_map(loc, mode=mode)
                    _json_response(self, 200, {"ok": True, "result": res})
                except Exception as exc:
                    _json_response(self, 500, {"ok": False, "error": str(exc)})
                return
            if self.path.split("?", 1)[0] == "/api/holographic/zoom":
                try:
                    payload = _read_json_body(self)
                    act = payload.get("action", "in")
                    lvl = payload.get("level")
                    import elo_tools
                    res = elo_tools.adjust_planetary_zoom(act, level=lvl)
                    _json_response(self, 200, {"ok": True, "result": res})
                except Exception as exc:
                    _json_response(self, 500, {"ok": False, "error": str(exc)})
                return
            self.send_error(404)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

    with _retry_bind_sync(lambda: http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), _QuietHandler)) as httpd:
        logger.info("[http-server] serving %s on http://localhost:%d", _DIST_DIR, HTTP_PORT)
        print(f"[http-server] serving { _DIST_DIR } on http://127.0.0.1:{HTTP_PORT}\n", flush=True)
        httpd.serve_forever()


def _start_24h_services() -> list[str]:
    """Start persistent scheduler and approval maintenance with watchdog cleanup."""
    import atexit
    import elo_agent_daemon
    import elo_cron
    import elo_process_watchdog

    started: list[str] = []
    services = (
        ("cron-scheduler", elo_cron.start_scheduler, elo_cron.stop_scheduler),
        ("agent-24h-maintenance", elo_agent_daemon.start_service, elo_agent_daemon.stop_service),
    )
    for name, start_service, stop_service in services:
        try:
            if start_service():
                elo_process_watchdog.register_background_service(name, stop_service)
                started.append(name)
        except Exception as exc:
            logger.info("[%s] Serviço opcional indisponível (%s)", name, type(exc).__name__)
    if started:
        atexit.register(elo_process_watchdog.stop_background_services)
    return started


def start() -> None:
    """Start both the WebSocket server and the static HTTP server."""
    global _loop, _servers_started

    with _start_lock:
        if _servers_started:
            return
        _servers_started = True

    try:
        import elo_music
        elo_music.seed_bundled_tracks()
    except Exception:
        pass

    def _run_ws() -> None:
        global _loop
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
        try:
            _loop.run_until_complete(_serve())
        except Exception as exc:
            _log_failure('ws-server', exc)

    threading.Thread(target=_run_ws,    daemon=True, name="ws-server").start()
    def _run_live_ws() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_serve_live())
        except Exception as exc:
            _log_failure('live-server', exc)

    threading.Thread(target=_run_live_ws, daemon=True, name="live-ws-server").start()
    threading.Thread(target=_serve_http, daemon=True, name="http-server").start()
    try:
        _register_default_elo_tool_callbacks()
    except Exception:
        pass
    _start_agenda_reminder_watcher()
    _start_24h_services()
    try:
        import atexit
        import elo_process_watchdog
        import elo_telegram_bot
        if elo_telegram_bot.start_service():
            elo_process_watchdog.register_background_service(
                'telegram-gateway', elo_telegram_bot.stop_service
            )
            atexit.register(elo_process_watchdog.stop_background_services)
    except Exception as exc:
        logger.info('[telegram] Serviço opcional indisponível (%s)', type(exc).__name__)

    logger.info("[ws_server] started on ws://localhost:%d", PORT)
