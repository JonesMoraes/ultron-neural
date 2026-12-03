"""Optional Evolution API webhook and approval channel for the 24h daemon."""
from __future__ import annotations

import hmac
import re
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Header, HTTPException, Request


DecisionCallback = Callable[[str, bool], Awaitable[str]]
StatusCallback = Callable[[], Awaitable[str]]


def _only_digits(value: str) -> str:
    return re.sub(r'\D', '', value or '')


class EvolutionWhatsAppBridge:
    def __init__(
        self,
        *,
        api_url: str,
        api_key: str,
        instance_name: str,
        allowed_number: str,
        webhook_secret: str,
        on_decision: DecisionCallback,
        status_text: StatusCallback,
        client: httpx.AsyncClient | None = None,
    ):
        parsed = urlsplit(str(api_url or '').strip())
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname:
            raise ValueError('EVOLUTION_API_URL precisa ser uma URL HTTP(S).')
        if parsed.scheme != 'https' and parsed.hostname not in {'localhost', '127.0.0.1', 'host.docker.internal'}:
            raise ValueError('Evolution remoto exige HTTPS.')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', str(instance_name or '')):
            raise ValueError('Nome de instância Evolution inválido.')
        number = _only_digits(allowed_number)
        if not 8 <= len(number) <= 15:
            raise ValueError('Número autorizado precisa conter DDI e DDD.')
        if not str(api_key or '').strip() or len(str(webhook_secret or '')) < 16:
            raise ValueError('Informe a chave da Evolution e um segredo de webhook com pelo menos 16 caracteres.')
        self.api_url = str(api_url).rstrip('/')
        self.instance_name = instance_name
        self.allowed_number = number
        self.webhook_secret = str(webhook_secret)
        self.on_decision = on_decision
        self.status_text = status_text
        self.http = client or httpx.AsyncClient(
            base_url=self.api_url,
            headers={'apikey': str(api_key), 'Content-Type': 'application/json'},
            timeout=httpx.Timeout(15.0),
        )
        self._owns_client = client is None
        self.router = APIRouter(prefix='/webhook/evolution', tags=['evolution'])
        self.router.post('')(self._handle_webhook)

    async def close(self) -> None:
        if self._owns_client:
            await self.http.aclose()

    async def send_text(self, text: str) -> None:
        response = await self.http.post(
            f'/message/sendText/{self.instance_name}',
            json={'number': self.allowed_number, 'text': str(text or '')[:3800]},
        )
        response.raise_for_status()

    async def send_approval_request(self, checkpoint) -> None:
        text = (
            f'ULTRON: aprovação necessária\nAção: {checkpoint.summary[:300]}\n'
            f'Ferramenta: {checkpoint.tool_name}\nID: {checkpoint.id}\n'
            f'Responda APROVAR {checkpoint.id} ou RECUSAR {checkpoint.id}.'
        )
        await self.send_text(text)

    async def send_notification(self, text: str) -> None:
        await self.send_text(text)

    @staticmethod
    def _message_text(data: dict[str, Any]) -> str:
        message = data.get('message') or {}
        extended = message.get('extendedTextMessage') or {}
        return str(message.get('conversation') or extended.get('text') or '').strip()[:2000]

    async def _handle_webhook(
        self,
        request: Request,
        x_webhook_secret: str | None = Header(default=None),
    ) -> dict[str, str]:
        if not x_webhook_secret or not hmac.compare_digest(x_webhook_secret, self.webhook_secret):
            raise HTTPException(status_code=401, detail='Invalid webhook secret')
        body = await request.body()
        if len(body) > 1_000_000:
            raise HTTPException(status_code=413, detail='Webhook payload too large')
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail='Invalid JSON payload') from exc
        event = str(payload.get('event') or '').lower().replace('_', '.')
        if event != 'messages.upsert':
            return {'status': 'ignored_event'}
        data = payload.get('data') or {}
        key = data.get('key') or {}
        if key.get('fromMe'):
            return {'status': 'ignored_from_me'}
        remote_jid = str(key.get('remoteJid') or '')
        if '@g.us' in remote_jid or '@broadcast' in remote_jid:
            return {'status': 'ignored_group'}
        sender = _only_digits(remote_jid.split('@', 1)[0])
        if not sender or not hmac.compare_digest(sender, self.allowed_number):
            return {'status': 'unauthorized_sender'}
        text = self._message_text(data)
        command = re.fullmatch(r'(?:/?(?:APROVAR|SIM|RECUSAR|NÃO|NAO))\s+([a-z0-9_-]{6,32})', text, re.IGNORECASE)
        if command:
            approve = text.lstrip('/').split()[0].upper() in {'APROVAR', 'SIM'}
            await self.send_text(await self.on_decision(command.group(1).lower(), approve))
            return {'status': 'decision_processed'}
        if text.strip().casefold() in {'status', '/status'}:
            await self.send_text(await self.status_text())
            return {'status': 'status_sent'}
        return {'status': 'ignored_message'}
