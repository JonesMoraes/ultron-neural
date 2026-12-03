import asyncio
import unittest

import httpx
from fastapi import FastAPI

from elo_whatsapp_bridge import EvolutionWhatsAppBridge


class WhatsAppBridgeTests(unittest.TestCase):
    def test_requires_strong_webhook_secret_and_private_remote_url(self):
        with self.assertRaises(ValueError):
            EvolutionWhatsAppBridge(
                api_url="http://example.com", api_key="key", instance_name="ultron",
                allowed_number="5532999998888", webhook_secret="weak",
                on_decision=None, status_text=None,
            )

    def test_webhook_rejects_invalid_secret_and_unapproved_sender(self):
        async def run():
            decisions = []
            sent = []
            transport = httpx.MockTransport(lambda request: (sent.append(request) or httpx.Response(200, json={"ok": True})))
            client = httpx.AsyncClient(transport=transport, base_url="http://test")
            bridge = EvolutionWhatsAppBridge(
                api_url="http://localhost:8080", api_key="key", instance_name="ultron",
                allowed_number="+55 (32) 99999-8888", webhook_secret="secret-is-long-enough",
                on_decision=lambda ident, approve: _decision(decisions, ident, approve),
                status_text=lambda: _status(), client=client,
            )
            app = FastAPI()
            app.include_router(bridge.router)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                payload = {"event": "messages.upsert", "data": {"key": {"remoteJid": "999@s.whatsapp.net"}}}
                bad = await test_client.post("/webhook/evolution", json=payload, headers={"x-webhook-secret": "wrong"})
                good = await test_client.post("/webhook/evolution", json=payload, headers={"x-webhook-secret": "secret-is-long-enough"})
            await bridge.close()
            await client.aclose()
            self.assertEqual(bad.status_code, 401)
            self.assertEqual(good.json()["status"], "unauthorized_sender")
            self.assertEqual(decisions, [])
            self.assertEqual(sent, [])

        asyncio.run(run())

    def test_only_authorized_sender_can_submit_approval_command(self):
        async def run():
            decisions = []
            sent = []
            transport = httpx.MockTransport(lambda request: (sent.append(request) or httpx.Response(200, json={"ok": True})))
            client = httpx.AsyncClient(transport=transport, base_url="http://test")
            bridge = EvolutionWhatsAppBridge(
                api_url="http://localhost:8080", api_key="key", instance_name="ultron",
                allowed_number="5532999998888", webhook_secret="secret-is-long-enough",
                on_decision=lambda ident, approve: _decision(decisions, ident, approve),
                status_text=lambda: _status(), client=client,
            )
            app = FastAPI()
            app.include_router(bridge.router)
            payload = {"event": "messages.upsert", "data": {
                "key": {"remoteJid": "5532999998888@s.whatsapp.net", "fromMe": False},
                "message": {"conversation": "APROVAR abc123456789"},
            }}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as test_client:
                response = await test_client.post("/webhook/evolution", json=payload,
                    headers={"x-webhook-secret": "secret-is-long-enough"})
            await bridge.close()
            await client.aclose()
            self.assertEqual(response.json()["status"], "decision_processed")
            self.assertEqual(decisions, [("abc123456789", True)])
            self.assertEqual(len(sent), 1)

        asyncio.run(run())


async def _decision(store, ident, approve):
    store.append((ident, approve))
    return "Ação aprovada." if approve else "Ação recusada."


async def _status():
    return "Status ULTRON."


if __name__ == "__main__":
    unittest.main()
