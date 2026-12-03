import asyncio
import hashlib
import hmac
import json
import unittest

import httpx
from fastapi import FastAPI

from elo_meta_bridge import MetaSocialBridge


class MetaBridgeTests(unittest.TestCase):
    def _bridge(self, incoming, requests):
        async def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"id": "sent"})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="https://graph.facebook.com/v27.0")
        return MetaSocialBridge(
            page_access_token="page-token", page_id="page-1", ig_user_id="ig-1",
            verify_token="verify-token", app_secret="app-secret",
            on_incoming=incoming, client=client,
        ), client

    def test_invalid_signature_is_rejected(self):
        async def run():
            incoming, requests = [], []
            async def on_incoming(*args):
                incoming.append(args)
            bridge, client = self._bridge(on_incoming, requests)
            app = FastAPI()
            app.include_router(bridge.router)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                response = await test_client.post("/webhook/meta", json={"object": "page", "entry": []})
            await bridge.close()
            await client.aclose()
            self.assertEqual(response.status_code, 401)
            self.assertEqual(incoming, [])

        asyncio.run(run())

    def test_signed_message_is_deduplicated_and_opens_24_hour_window(self):
        async def run():
            incoming, requests = [], []
            async def on_incoming(*args):
                incoming.append(args)
            bridge, client = self._bridge(on_incoming, requests)
            app = FastAPI()
            app.include_router(bridge.router)
            body = json.dumps({"object": "page", "entry": [{"id": "page-1", "messaging": [{
                "sender": {"id": "user-1"}, "recipient": {"id": "page-1"},
                "message": {"mid": "m-1", "text": "Olá"},
            }]}]}).encode()
            signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                first = await test_client.post("/webhook/meta", content=body, headers={
                    "content-type": "application/json", "x-hub-signature-256": signature,
                })
                second = await test_client.post("/webhook/meta", content=body, headers={
                    "content-type": "application/json", "x-hub-signature-256": signature,
                })
            response = await bridge.send_dm("facebook", "user-1", "Resposta")
            await bridge.close()
            await client.aclose()
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(len(incoming), 1)
            self.assertEqual(incoming[0], ("facebook", "dm", "user-1", "user-1", "Olá"))
            self.assertEqual(response["id"], "sent")
            self.assertEqual(requests[-1].url.path, "/v27.0/page-1/messages")
            self.assertEqual(json.loads(requests[-1].content)["message"], {"text": "Resposta"})

        asyncio.run(run())

    def test_private_message_requires_recent_inbound(self):
        async def run():
            async def on_incoming(*_):
                pass
            bridge, client = self._bridge(on_incoming, [])
            with self.assertRaises(PermissionError):
                await bridge.send_dm("facebook", "user-1", "fora da janela")
            await bridge.close()
            await client.aclose()

        asyncio.run(run())

    def test_instagram_direct_message_uses_professional_account_endpoint(self):
        async def run():
            requests = []
            async def on_incoming(*_):
                pass
            bridge, client = self._bridge(on_incoming, requests)
            bridge._last_inbound[('instagram', 'user-ig')] = __import__('time').time()
            await bridge.send_dm('instagram', 'user-ig', 'Resposta IG')
            await bridge.close()
            await client.aclose()
            self.assertEqual(requests[-1].url.path, '/v27.0/ig-1/messages')

        asyncio.run(run())

    def test_instagram_events_are_ignored_without_configured_account_id(self):
        async def run():
            incoming = []
            async def on_incoming(*args):
                incoming.append(args)
            requests = []
            bridge, client = self._bridge(on_incoming, requests)
            bridge.ig_user_id = ''
            app = FastAPI()
            app.include_router(bridge.router)
            body = json.dumps({"object": "instagram", "entry": [{"id": "unconfigured-ig", "messaging": [{
                "sender": {"id": "user-1"}, "recipient": {"id": "unconfigured-ig"},
                "message": {"mid": "ig-1", "text": "Oi"},
            }]}]}).encode()
            signature = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                response = await test_client.post("/webhook/meta", content=body, headers={
                    "content-type": "application/json", "x-hub-signature-256": signature,
                })
            await bridge.close()
            await client.aclose()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(incoming, [])

        asyncio.run(run())

    def test_webhook_verification_uses_configured_token(self):
        async def run():
            async def on_incoming(*_):
                pass
            bridge, client = self._bridge(on_incoming, [])
            app = FastAPI()
            app.include_router(bridge.router)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                good = await test_client.get("/webhook/meta", params={
                    "hub.mode": "subscribe", "hub.verify_token": "verify-token", "hub.challenge": "123",
                })
                bad = await test_client.get("/webhook/meta", params={
                    "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "123",
                })
            await bridge.close()
            await client.aclose()
            self.assertEqual(good.text, "123")
            self.assertEqual(bad.status_code, 403)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
