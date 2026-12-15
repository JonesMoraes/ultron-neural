import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import elo_memory
import ws_server as server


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
