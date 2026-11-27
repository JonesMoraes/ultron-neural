"""
ULTRON Google Account Bridge — Base preparada para OAuth 2.0 Loopback + PKCE (2026).
Armazena credenciais/tokens de forma criptografada via cofre DPAPI (`secret_store.py`)
e oferece ganchos não-bloqueantes para sincronização futura da Agenda Interna com o
Google Agenda (Calendar) e integração incremental com Gmail.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import threading
import time
import urllib.parse
from typing import Any, Iterable, Optional

from secret_store import read_secrets, write_secrets

_GOOGLE_LOCK = threading.RLock()

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"

GOOGLE_IDENTITY_SCOPES: tuple[str, ...] = (
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
)
GOOGLE_CALENDAR_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/calendar.events",
)
GOOGLE_GMAIL_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
)


def _read_google_oauth_record() -> dict[str, Any]:
    with _GOOGLE_LOCK:
        try:
            vault = read_secrets()
        except Exception:
            return {}
        rec = vault.get("google_oauth")
        return dict(rec) if isinstance(rec, dict) else {}


def _write_google_oauth_record(record: Optional[dict[str, Any]]) -> None:
    with _GOOGLE_LOCK:
        try:
            vault = read_secrets()
        except Exception:
            vault = {}
        if record is None:
            vault.pop("google_oauth", None)
        else:
            vault["google_oauth"] = dict(record)
        write_secrets(vault)


def get_configured_client_id() -> str:
    """Resolve o OAuth Client ID configurado via ambiente ou futuro campo comercial."""
    return str(os.environ.get("ELO_GOOGLE_OAUTH_CLIENT_ID") or "").strip()


def generate_pkce_pair() -> tuple[str, str]:
    """Gera par PKCE RFC 7636 (code_verifier, code_challenge S256) para OAuth 2.0 Loopback."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def build_authorization_url(
    *,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    client_id: str = "",
    include_calendar: bool = True,
    include_gmail: bool = False,
    login_hint: str = "",
) -> str:
    """Monta a URL oficial de consentimento OAuth 2.0 do Google com PKCE (S256) e escopos incrementais."""
    cid = (client_id or get_configured_client_id()).strip()
    if not cid:
        raise ValueError("ELO_GOOGLE_OAUTH_CLIENT_ID ainda não configurado.")

    scopes: list[str] = list(GOOGLE_IDENTITY_SCOPES)
    if include_calendar:
        scopes.extend(GOOGLE_CALENDAR_SCOPES)
    if include_gmail:
        scopes.extend(GOOGLE_GMAIL_SCOPES)

    params: dict[str, str] = {
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    if login_hint.strip():
        params["login_hint"] = login_hint.strip()

    return f"{GOOGLE_AUTH_ENDPOINT}?{urllib.parse.urlencode(params)}"


def save_oauth_tokens(
    *,
    access_token: str,
    refresh_token: str = "",
    expires_in: int = 3600,
    account_email: str = "",
    account_name: str = "",
    scopes: Optional[Iterable[str]] = None,
    calendar_sync_enabled: bool = True,
) -> dict[str, Any]:
    """Salva os tokens OAuth do Google no cofre DPAPI criptografado do Windows."""
    existing = _read_google_oauth_record()
    final_refresh = (refresh_token or existing.get("refresh_token") or "").strip()
    scope_list = [str(s).strip() for s in (scopes or existing.get("scopes") or []) if str(s).strip()]
    now = int(time.time())
    record = {
        "access_token": str(access_token or "").strip(),
        "refresh_token": final_refresh,
        "expires_at": now + max(60, int(expires_in or 3600)),
        "account_email": str(account_email or existing.get("account_email") or "").strip(),
        "account_name": str(account_name or existing.get("account_name") or "").strip(),
        "scopes": scope_list,
        "calendar_sync_enabled": bool(calendar_sync_enabled),
        "connected_at": int(existing.get("connected_at") or now),
        "updated_at": now,
    }
    _write_google_oauth_record(record)
    return get_google_connection_status()


def clear_oauth_tokens() -> dict[str, Any]:
    """Remove os tokens OAuth do cofre local DPAPI."""
    _write_google_oauth_record(None)
    return get_google_connection_status()


def get_google_connection_status() -> dict[str, Any]:
    """Retorna apenas o status público (sem expor tokens) da conexão Google Account / Agenda / Gmail."""
    rec = _read_google_oauth_record()
    has_tokens = bool(rec.get("refresh_token") or rec.get("access_token"))
    scopes = list(rec.get("scopes") or [])
    has_calendar_scope = any("calendar" in s for s in scopes)
    has_gmail_scope = any("gmail" in s for s in scopes)
    client_ready = bool(get_configured_client_id())

    return {
        "configured": client_ready,
        "ready_for_oauth": client_ready,
        "connected": has_tokens,
        "account_email": str(rec.get("account_email") or ""),
        "account_name": str(rec.get("account_name") or ""),
        "scopes": scopes,
        "calendar_sync_enabled": bool(has_tokens and rec.get("calendar_sync_enabled", True) and has_calendar_scope),
        "gmail_enabled": bool(has_tokens and has_gmail_scope),
        "expires_at": int(rec.get("expires_at") or 0) if has_tokens else 0,
    }


def is_calendar_sync_active() -> bool:
    """Retorna True somente quando a conta Google está conectada e com sincronização de agenda ativa."""
    return bool(get_google_connection_status().get("calendar_sync_enabled"))


def sync_local_reminder_event(action: str, reminder: dict[str, Any]) -> dict[str, Any]:
    """Gancho não-bloqueante chamado pela Agenda Interna (`elo_agenda.py`) ao criar, atualizar ou excluir compromissos.

    Enquanto a conta Google não estiver conectada, retorna imediatamente sem custo nem rede.
    Quando o fluxo OAuth + REST do Google Calendar for ativado, este ponto central sincroniza
    automaticamente cada agendamento local com o calendário principal do usuário.
    """
    if not is_calendar_sync_active():
        return {
            "synced": False,
            "action": action,
            "reason": "not_connected",
            "reminder_id": str((reminder or {}).get("id") or ""),
        }
    return {
        "synced": False,
        "action": action,
        "reason": "calendar_rest_pending",
        "reminder_id": str((reminder or {}).get("id") or ""),
    }
