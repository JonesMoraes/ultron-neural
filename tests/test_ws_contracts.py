import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import elo_memory
import ws_server as server
from ws_sessions import ClientSessions, LiveTurnLatency, PendingPersonaSwitch


class LatencyTests(unittest.TestCase):
    def test_last_transcript_to_first_audio(self):
        timer = LiveTurnLatency()
        with patch('ws_sessions.time.monotonic', side_effect=[1, 2, 2.25]):
            timer.mark_input('voice')
            timer.mark_input('voice')
            timer.mark_audio()
            timer.mark_audio()
        self.assertEqual(timer.finish(), ('voice', 250))
        self.assertEqual(timer.finish(), ('', 0))

    def test_welcome_interruption_and_missing_audio_do_not_leak_between_turns(self):
        timer = LiveTurnLatency()
        timer.mark_audio()
        timer.mark_input('voice')
        self.assertEqual(timer.finish(), ('', 0))
        timer.mark_input('voice')
        timer.reset()
        timer.mark_audio()
        self.assertEqual(timer.finish(), ('', 0))
        timer.mark_input('live_text')
        self.assertEqual(timer.finish()[1], 0)
        with patch('ws_sessions.time.monotonic', side_effect=[7, 7.5]):
            timer.mark_input('live_text')
            timer.mark_audio()
        self.assertEqual(timer.finish(), ('live_text', 500))


class SessionContracts(unittest.TestCase):
    def setUp(self):
        self.sessions = ClientSessions()
        self.enterContext(patch.object(server, "_sessions", self.sessions))

    def test_shutdown_waits_for_last_live_and_hud_client(self):
        hud = object()
        with patch("ws_sessions.time.monotonic", return_value=10) as clock:
            self.sessions.connect_live()
            self.sessions.connect_live()
            self.sessions.connect_hud(hud, "jinx")
            self.sessions.disconnect_live()
            self.sessions.disconnect_hud(hud)
            self.assertTrue(server.has_active_clients())
            self.assertFalse(self.sessions.personas)
            clock.return_value = 30
            self.sessions.disconnect_live()
            clock.return_value = 34
            self.assertFalse(server.should_auto_shutdown())
            clock.return_value = 35
            self.assertTrue(server.should_auto_shutdown())

    def test_reconnect_clears_close_beacon(self):
        with patch("ws_sessions.time.monotonic", return_value=10) as clock:
            server.record_client_closed()
            clock.return_value = 14
            self.assertTrue(server.should_auto_shutdown())
            self.sessions.connect_live()
            self.sessions.disconnect_live()
            self.assertFalse(server.should_auto_shutdown())

    def test_live_cancellation_releases_client_and_persona_scope(self):
        ws = Mock()
        ws.request.path = "/?persona=jinx"

        async def cancel(_ws):
            self.assertTrue(server.has_active_clients())
            self.assertEqual(elo_memory.current_persona(), "jinx")
            raise asyncio.CancelledError

        async def run():
            with elo_memory.persona_scope("elo"):
                with self.assertRaises(asyncio.CancelledError):
                    await server._live_handler(ws)
                self.assertEqual(elo_memory.current_persona(), "elo")

        with patch.object(server, "_live_handler_scoped", cancel), patch.object(server, "set_state") as state:
            asyncio.run(run())
            state.assert_called_once_with("idle")
        self.assertFalse(server.has_active_clients())

    def test_persona_switch_is_consumed_once_per_session(self):
        first, second = PendingPersonaSwitch(), PendingPersonaSwitch()
        with patch("ws_sessions.time.monotonic", return_value=10) as clock:
            first.request("jinx")
            second.request("elo")
            clock.return_value = 18
            self.assertIsNone(first.take(only_if_expired=True))
            self.assertEqual(second.take(), "elo")
            clock.return_value = 18.1
            self.assertEqual(first.take(only_if_expired=True), "jinx")
            self.assertIsNone(first.take())
            self.assertIsNone(second.take())


class ServerContracts(unittest.TestCase):
    def test_api_only_preserves_query_and_distinguishes_methods(self):
        request = Mock(path="/api/ui/state?persona=jinx")
        with patch.object(server, "_handle_api_ui_state") as handle:
            server._APIOnlyHandler.do_GET(request)
            handle.assert_called_once_with(request, is_post=False)
            handle.reset_mock()
            server._APIOnlyHandler.do_POST(request)
            handle.assert_called_once_with(request, is_post=True)
        self.assertEqual(request.path, "/api/ui/state?persona=jinx")

    def test_api_only_does_not_expose_frontend_only_routes(self):
        for method, path in (("GET", "/api/file-actions/status"), ("POST", "/api/holographic/map")):
            request = Mock(path=path)
            getattr(server._APIOnlyHandler, "do_" + method)(request)
            request.send_error.assert_called_once_with(404)

    def test_live_and_hud_keep_separate_handlers_and_message_limits(self):
        with patch.object(server, "_serve_ws_with_retry", new_callable=AsyncMock) as serve:
            asyncio.run(server._serve_live())
            serve.assert_awaited_once_with(server._live_handler, server.LIVE_PORT, max_size=8 * 1024 * 1024)
            serve.reset_mock()
            with patch.object(server, "_warmup_live_cache_async", new_callable=AsyncMock):
                asyncio.run(server._serve())
            serve.assert_awaited_once_with(server._handler, server.PORT, max_size=64 * 1024)

    def test_shared_state_reaches_other_clients_after_one_send_fails(self):
        broken, healthy = AsyncMock(), AsyncMock()
        broken.send.side_effect = ConnectionError("closed")
        with patch.object(server, "_clients", {broken, healthy}):
            asyncio.run(server._broadcast("idle", True))
        broken.send.assert_awaited_once()
        healthy.send.assert_awaited_once()
        self.assertEqual(json.loads(healthy.send.call_args.args[0]), {"state": "idle", "muted": True})

    def test_hud_rechecks_subscriptions_before_delivery(self):
        ws = AsyncMock()
        personas = {ws: "jinx"}
        loop = Mock()
        loop.is_closed.return_value = False
        with (
            patch.object(server, "_loop", loop),
            patch.object(server, "_clients", {ws}),
            patch.object(server, "_client_personas", personas),
            patch.object(asyncio, "run_coroutine_threadsafe") as schedule,
            elo_memory.persona_scope("jinx"),
        ):
            server.send_event({"type": "diary_hud"})
            personas[ws] = "elo"
            asyncio.run(schedule.call_args.args[0])
        ws.send.assert_not_awaited()

    def test_hud_captures_origin_before_delivery_and_ignores_spoofed_persona(self):
        elo, jinx = AsyncMock(), AsyncMock()
        event = {"type": "diary_hud", "persona": "elo"}
        loop = Mock()
        loop.is_closed.return_value = False
        with (
            patch.object(server, "_loop", loop),
            patch.object(server, "_clients", {elo, jinx}),
            patch.object(server, "_client_personas", {elo: "elo", jinx: "jinx"}),
            patch.object(asyncio, "run_coroutine_threadsafe") as schedule,
        ):
            with elo_memory.persona_scope("jinx"):
                server.send_event(event)
            with elo_memory.persona_scope("elo"):
                asyncio.run(schedule.call_args.args[0])
        elo.send.assert_not_awaited()
        jinx.send.assert_awaited_once()
        self.assertEqual(json.loads(jinx.send.call_args.args[0]), {"type": "diary_hud", "persona": "jinx"})
        self.assertEqual(event["persona"], "elo")
