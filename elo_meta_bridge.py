"""Optional Meta Graph webhook and approved messaging/publishing operations.

This adapter targets Facebook Pages and Instagram professional accounts linked to a Page.
Instagram Login-only accounts use a different host and permission set and are not supported here.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Awaitable, Callable

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

IncomingMetaCallback = Callable[[str, str, str, str, str], Awaitable[None]]


class MetaSocialBridge:
    def __init__(
        self,
        *,
        page_access_token: str,
        page_id: str,
        ig_user_id: str,
        verify_token: str,
        app_secret: str,
        on_incoming: IncomingMetaCallback,
        api_version: str = 'v27.0',
        client: httpx.AsyncClient | None = None,
    ):
        if not all(str(value or '').strip() for value in (page_access_token, page_id, verify_token, app_secret)):
            raise ValueError('Token, ID da Página, verify token e app secret são obrigatórios.')
        if not api_version.startswith('v') or not api_version[1:].replace('.', '').isdigit():
            raise ValueError('Versão da Graph API inválida.')
        self.page_access_token = page_access_token
        self.page_id = str(page_id)
        self.ig_user_id = str(ig_user_id or '')
        self.verify_token = verify_token
        self.app_secret = app_secret.encode('utf-8')
        self.on_incoming = on_incoming
        self.api_version = api_version
        self.http = client or httpx.AsyncClient(
            base_url=f'https://graph.facebook.com/{api_version}',
            timeout=httpx.Timeout(20.0),
        )
        self._owns_client = client is None
        self._last_inbound: dict[tuple[str, str], float] = {}
        self._seen_events: dict[str, float] = {}
        self.router = APIRouter(prefix='/webhook/meta', tags=['meta'])
        self.router.get('')(self._verify_webhook)
        self.router.post('')(self._handle_webhook)

    async def close(self) -> None:
        if self._owns_client:
            await self.http.aclose()

    async def _verify_webhook(
        self,
        hub_mode: str = Query(alias='hub.mode', default=''),
        hub_verify_token: str = Query(alias='hub.verify_token', default=''),
        hub_challenge: str = Query(alias='hub.challenge', default=''),
    ) -> PlainTextResponse:
        if hub_mode == 'subscribe' and hmac.compare_digest(hub_verify_token, self.verify_token):
            return PlainTextResponse(content=hub_challenge)
        raise HTTPException(status_code=403, detail='Invalid verify token')

    def _valid_signature(self, raw_body: bytes, signature: str | None) -> bool:
        if not signature or not signature.startswith('sha256='):
            return False
        expected = 'sha256=' + hmac.new(self.app_secret, raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)

    async def _handle_webhook(self, request: Request) -> dict[str, str]:
        raw_body = await request.body()
        if len(raw_body) > 1_000_000:
            raise HTTPException(status_code=413, detail='Webhook payload too large')
        if not self._valid_signature(raw_body, request.headers.get('x-hub-signature-256')):
            raise HTTPException(status_code=401, detail='Invalid webhook signature')
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail='Invalid JSON payload') from exc
        obj = str(payload.get('object') or '')
        if obj not in {'page', 'instagram'}:
            return {'status': 'ignored_object'}
        now = time.time()
        if len(self._seen_events) > 2048:
            self._seen_events = {key: value for key, value in self._seen_events.items() if value > now - 3600}

        for entry in payload.get('entry', [])[:100]:
            owner_id = str(entry.get('id') or '')
            if obj == 'page' and owner_id != self.page_id:
                continue
            if obj == 'instagram' and (not self.ig_user_id or owner_id != self.ig_user_id):
                continue
            platform = 'instagram' if obj == 'instagram' else 'facebook'
            for event in entry.get('messaging', [])[:100]:
                message = event.get('message') or {}
                sender_id = str((event.get('sender') or {}).get('id') or '')
                recipient_id = str((event.get('recipient') or {}).get('id') or owner_id)
                text = str(message.get('text') or '').strip()[:2000]
                message_id = str(message.get('mid') or '')
                if not text or not sender_id or message.get('is_echo') or sender_id == owner_id:
                    continue
                if recipient_id != owner_id:
                    continue
                if message_id and message_id in self._seen_events:
                    continue
                if message_id:
                    self._seen_events[message_id] = now
                self._last_inbound[(platform, sender_id)] = now
                await self.on_incoming(platform, 'dm', sender_id, sender_id, text)

            for change in entry.get('changes', [])[:100]:
                field = str(change.get('field') or '')
                value = change.get('value') or {}
                if obj == 'instagram' and field == 'comments':
                    text = str(value.get('text') or '').strip()[:2000]
                    comment_id = str(value.get('id') or '')
                    sender_id = str((value.get('from') or {}).get('id') or '')
                    event_id = 'ig-comment:' + comment_id if comment_id else ''
                    if text and comment_id and sender_id and sender_id != self.ig_user_id:
                        if event_id and event_id in self._seen_events:
                            continue
                        if event_id:
                            self._seen_events[event_id] = now
                        self._last_inbound[('instagram', sender_id)] = now
                        await self.on_incoming('instagram', 'comment', sender_id, comment_id, text)
                elif obj == 'page' and field == 'feed' and value.get('item') == 'comment':
                    text = str(value.get('message') or '').strip()[:2000]
                    comment_id = str(value.get('comment_id') or value.get('id') or '')
                    sender_id = str((value.get('from') or {}).get('id') or '')
                    event_id = 'fb-comment:' + comment_id if comment_id else ''
                    if text and comment_id and sender_id and sender_id != self.page_id:
                        if event_id and event_id in self._seen_events:
                            continue
                        if event_id:
                            self._seen_events[event_id] = now
                        self._last_inbound[('facebook', sender_id)] = now
                        await self.on_incoming('facebook', 'comment', sender_id, comment_id, text)
        return {'status': 'ok'}

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self.http.post(path, json={**payload, 'access_token': self.page_access_token})
        response.raise_for_status()
        return response.json()

    async def send_dm(self, platform: str, recipient_id: str, text: str) -> dict[str, Any]:
        key = (platform, str(recipient_id))
        last_inbound = self._last_inbound.get(key)
        if last_inbound is None or time.time() - last_inbound > 24 * 60 * 60:
            raise PermissionError('A janela padrão de 24 horas da Meta não está aberta.')
        if platform not in {'instagram', 'facebook'} or not str(text or '').strip():
            raise ValueError('Plataforma ou mensagem inválida.')
        owner_id = self.ig_user_id if platform == 'instagram' else self.page_id
        if platform == 'instagram' and not owner_id:
            raise ValueError('Instagram exige o ID da conta profissional vinculada à Página.')
        return await self._post(f'/{owner_id}/messages', {
            'recipient': {'id': recipient_id},
            'message': {'text': str(text)[:1000]},
            'messaging_type': 'RESPONSE',
        })

    async def reply_comment(self, platform: str, comment_id: str, text: str) -> dict[str, Any]:
        if platform not in {'instagram', 'facebook'} or not comment_id or not str(text or '').strip():
            raise ValueError('Plataforma, comentário ou texto inválido.')
        edge = 'replies' if platform == 'instagram' else 'comments'
        return await self._post(f'/{comment_id}/{edge}', {'message': str(text)[:1000]})

    async def publish_facebook_post(self, message: str, link: str | None = None) -> dict[str, Any]:
        if not str(message or '').strip():
            raise ValueError('A publicação precisa conter texto.')
        payload: dict[str, Any] = {'message': str(message)[:5000]}
        if link:
            payload['link'] = link
        return await self._post(f'/{self.page_id}/feed', payload)

    async def publish_instagram_photo(self, image_url: str, caption: str) -> dict[str, Any]:
        if not self.ig_user_id or not str(image_url or '').startswith('https://'):
            raise ValueError('Instagram exige ID profissional e URL HTTPS pública.')
        container = await self._post(f'/{self.ig_user_id}/media', {
            'image_url': image_url, 'caption': str(caption or '')[:2200],
        })
        creation_id = str(container.get('id') or '')
        if not creation_id:
            raise RuntimeError('Meta não retornou o ID do container de mídia.')
        return await self._post(f'/{self.ig_user_id}/media_publish', {'creation_id': creation_id})
