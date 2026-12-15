import asyncio
import base64
import http.client
import http.server
import io
import json
import os
import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import docx
import httpx
import openpyxl
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import chatbot_gemini_text
import elo_config
import elo_memory
import elo_tools
import ws_server


def _build_docx_bytes(title: str = "Relatório Mensal") -> bytes:
    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph("Cláusula 1: Entrega confirmada sem pendências.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Item"
    table.cell(0, 1).text = "Status"
    table.cell(1, 0).text = "Servidor A"
    table.cell(1, 1).text = "Ativo"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Caixa"
    ws.append(["Categoria", "Valor"])
    ws.append(["Licença", 420])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_raster_pdf_bytes() -> bytes:
    img = Image.new("RGB", (320, 200), (240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def _build_text_pdf_bytes(text: str = "Contrato de Prestacao de Servicos Alpha Beta 2026") -> bytes:
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 40 720 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def _build_bmp_bytes() -> bytes:
    img = Image.new("RGB", (64, 48), (18, 92, 180))
    buf = io.BytesIO()
    img.save(buf, format="BMP")
    return buf.getvalue()


class _FakeLiveSession:
    def __init__(self) -> None:
        self.calls: list[tuple[list, bool]] = []
        self.event = threading.Event()

    async def send_client_content(self, turns, turn_complete=False):
        self.calls.append((list(turns), bool(turn_complete)))
        self.event.set()


class LiveAttachmentRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        elo_config.save_config({"user_name": "Dani"})
        elo_tools.set_latest_uploaded_document(None)
        self.addCleanup(elo_tools.set_latest_uploaded_document, None)
        with ws_server._active_live_sessions_lock:
            ws_server._active_live_sessions.clear()
        self._loops: list[asyncio.AbstractEventLoop] = []

    def tearDown(self):
        with ws_server._active_live_sessions_lock:
            ws_server._active_live_sessions.clear()
        for loop in self._loops:
            if not loop.is_closed():
                loop.call_soon_threadsafe(loop.stop)

    def _start_live_bridge(self, persona: str = "elo"):
        loop_ready = queue.Queue()

        def _runner():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop_ready.put(loop)
            try:
                loop.run_forever()
            finally:
                loop.close()

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        loop = loop_ready.get(timeout=3)
        self._loops.append(loop)
        fake_session = _FakeLiveSession()
        bridge = ws_server._ActiveLiveSession(fake_session, loop, persona=persona)
        ws_server._register_live_session(bridge)

        def _cleanup():
            ws_server._unregister_live_session(bridge)
            if not loop.is_closed():
                loop.call_soon_threadsafe(loop.stop)
            t.join(timeout=2)

        self.addCleanup(_cleanup)
        return fake_session, bridge

    def _start_http_server(self):
        ready = queue.Queue()
        real_server = http.server.ThreadingHTTPServer

        class CapturedServer(real_server):
            def __init__(server, *args, **kwargs):
                super().__init__(*args, **kwargs)
                ready.put(server)

        dist = Path(self.temp.name) / "dist"
        dist.mkdir(exist_ok=True)
        (dist / "index.html").write_text("<p>UI</p>", encoding="utf-8")
        patches = [
            patch.object(ws_server, "HTTP_PORT", 0),
            patch.object(ws_server, "_DIST_DIR", dist),
            patch.object(ws_server.http.server, "ThreadingHTTPServer", CapturedServer),
        ]
        for p in patches:
            p.start()
        thread = threading.Thread(target=ws_server._serve_http, daemon=True)
        thread.start()
        server = ready.get(timeout=3)

        def _cleanup():
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
            for p in reversed(patches):
                p.stop()

        self.addCleanup(_cleanup)
        return server.server_port

    def _post_chat(self, port: int, payload: dict):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            body = json.dumps(payload).encode("utf-8")
            conn.request(
                "POST",
                "/api/chat",
                body=body,
                headers={
                    "Origin": f"http://127.0.0.1:{port}",
                    "Content-Type": "application/json",
                },
            )
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, json.loads(raw.decode("utf-8"))
        finally:
            conn.close()

    def test_live_active_routes_docx_directly_to_matching_persona_without_text_chat(self):
        elo_live, _ = self._start_live_bridge("elo")
        jinx_live, _ = self._start_live_bridge("jinx")
        port = self._start_http_server()

        docx_raw = _build_docx_bytes("Relatório Estratégico Qwen")
        att = {
            "name": "pesquisa_qwen.docx",
            "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size": len(docx_raw),
            "data": base64.b64encode(docx_raw).decode("ascii"),
        }

        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Text chat must not run in Live mode")):
            status, body = self._post_chat(
                port,
                {"message": "", "persona": "elo", "attachment": att, "live_active": True},
            )

        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertEqual(body.get("reply"), "")

        self.assertTrue(elo_live.event.wait(timeout=2), "Expected active Elo Live session to receive content")
        self.assertEqual(len(elo_live.calls), 1)
        self.assertEqual(len(jinx_live.calls), 0, "Jinx Live session must remain isolated from Elo uploads")

        turns, turn_complete = elo_live.calls[0]
        self.assertTrue(turn_complete)
        self.assertEqual(turns[0].role, "user")
        combined_text = "\n".join(getattr(p, "text", "") or "" for p in turns[0].parts)
        self.assertIn("Relatório Estratégico Qwen", combined_text)
        self.assertIn("Servidor A", combined_text)

        latest = elo_tools.get_latest_uploaded_document_data()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["name"], "pesquisa_qwen.docx")

        with elo_memory.persona_scope("elo"):
            elo_turns = elo_memory.get_current_session_turns()
        with elo_memory.persona_scope("jinx"):
            jinx_turns = elo_memory.get_current_session_turns()
        self.assertEqual(len([t for t in elo_turns if "pesquisa_qwen.docx" in t.get("content", "")]), 1)
        self.assertEqual(jinx_turns, [])

    def test_live_active_routes_rtf_directly_without_raw_control_codes(self):
        elo_live, _ = self._start_live_bridge("elo")
        port = self._start_http_server()

        rtf_bytes = (
            b"{\\rtf1\\ansi\\ansicpg1252"
            b"{\\fonttbl{\\f0 Segoe UI;}}"
            b"Nota de Produ\\'e7\\'e3o: Sistema operando 100%.\\par\n"
            b"Pr\\'f3xima revis\\u227?o agendada.}"
        )
        att = {
            "name": "nota_producao.rtf",
            "type": "application/rtf",
            "size": len(rtf_bytes),
            "data": base64.b64encode(rtf_bytes).decode("ascii"),
        }

        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Text chat forbidden in Live")):
            status, body = self._post_chat(
                port,
                {"message": "", "persona": "elo", "attachment": att, "live_active": True},
            )

        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertTrue(elo_live.event.wait(timeout=2))
        turns, turn_complete = elo_live.calls[0]
        self.assertTrue(turn_complete)
        combined_text = "\n".join(getattr(p, "text", "") or "" for p in turns[0].parts)
        self.assertIn("Nota de Produção: Sistema operando 100%.", combined_text)
        self.assertIn("Próxima revisão agendada.", combined_text)
        self.assertNotIn("Segoe UI", combined_text)
        self.assertNotIn("\\ansicpg1252", combined_text)


    def test_live_active_routes_xlsx_bmp_image_and_scanned_pdf_safely(self):
        elo_live, _ = self._start_live_bridge("elo")
        port = self._start_http_server()

        # 1. Excel .xlsx
        xlsx_raw = _build_xlsx_bytes()
        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Text chat forbidden")):
            status, body = self._post_chat(
                port,
                {
                    "message": "Quanto deu a licença?",
                    "persona": "elo",
                    "live_active": True,
                    "attachment": {
                        "name": "caixa.xlsx",
                        "type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "size": len(xlsx_raw),
                        "data": base64.b64encode(xlsx_raw).decode("ascii"),
                    },
                },
            )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertTrue(elo_live.event.wait(timeout=2))
        xlsx_turns, tc1 = elo_live.calls[0]
        self.assertTrue(tc1)
        xlsx_txt = "\n".join(getattr(p, "text", "") or "" for p in xlsx_turns[0].parts)
        self.assertIn("420", xlsx_txt)
        self.assertIn("Quanto deu a licença?", xlsx_txt)

        # 2. BMP image converted to PNG/JPEG compatible with Live
        elo_live.event.clear()
        bmp_raw = _build_bmp_bytes()
        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Text chat forbidden")):
            status, body = self._post_chat(
                port,
                {
                    "message": "",
                    "persona": "elo",
                    "live_active": True,
                    "attachment": {
                        "name": "tela.bmp",
                        "type": "image/bmp",
                        "size": len(bmp_raw),
                        "data": base64.b64encode(bmp_raw).decode("ascii"),
                    },
                },
            )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertTrue(elo_live.event.wait(timeout=2))
        bmp_turns, tc2 = elo_live.calls[1]
        self.assertTrue(tc2)
        img_parts = [p for p in bmp_turns[0].parts if getattr(p, "inline_data", None)]
        self.assertEqual(len(img_parts), 1)
        self.assertIn(img_parts[0].inline_data.mime_type, ("image/png", "image/jpeg", "image/webp"))

        # 3. Scanned raster PDF: NEVER send raw application/pdf to Live; render JPEG pages instead
        elo_live.event.clear()
        raster_pdf = _build_raster_pdf_bytes()
        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Text chat forbidden")):
            status, body = self._post_chat(
                port,
                {
                    "message": "",
                    "persona": "elo",
                    "live_active": True,
                    "attachment": {
                        "name": "comprovante_escaneado.pdf",
                        "type": "application/pdf",
                        "size": len(raster_pdf),
                        "data": base64.b64encode(raster_pdf).decode("ascii"),
                    },
                },
            )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertTrue(elo_live.event.wait(timeout=3))
        pdf_turns, tc3 = elo_live.calls[2]
        self.assertTrue(tc3)
        inline_mimes = [p.inline_data.mime_type for p in pdf_turns[0].parts if getattr(p, "inline_data", None)]
        self.assertNotIn("application/pdf", inline_mimes)
        self.assertIn("image/jpeg", inline_mimes)

    def test_extract_pdf_for_live_reads_text_pdf_and_handles_corrupt_pdf(self):
        text_pdf = _build_text_pdf_bytes("Contrato de Prestacao de Servicos Alpha Beta 2026")
        extracted_text, page_jpegs = chatbot_gemini_text.extract_pdf_for_live(text_pdf, "contrato.pdf")
        self.assertIn("Contrato de Prestacao de Servicos", extracted_text)
        # Short text (<200 chars) also falls back to rendering page image cleanly when renderable, or empty list cleanly.
        self.assertIsInstance(page_jpegs, list)

        bad_text, bad_jpegs = chatbot_gemini_text.extract_pdf_for_live(b"not-a-pdf", "quebrado.pdf")
        self.assertIn("Aviso", bad_text)
        self.assertEqual(bad_jpegs, [])

    def test_live_active_falls_back_to_text_chat_if_session_disconnected(self):
        port = self._start_http_server()

        class FakeChat:
            def ask(self, text, attachment=None):
                return f"Fallback texto: {text}"

        with patch.object(ws_server, "_get_gemini_chat", return_value=FakeChat()):
            status, body = self._post_chat(
                port,
                {"message": "Oi Elo", "persona": "elo", "live_active": True},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "text")
        self.assertEqual(body.get("reply"), "Fallback texto: Oi Elo")

    def test_typed_chat_uses_another_model_on_overload_without_rotating_the_api_key(self):
        port = self._start_http_server()
        for label in ("Principal", "Reserva"):
            elo_config.add_api_key(f"test-key-{label}", label=label, make_active=label == "Principal", status="available")
        primary, backup = elo_config.SUPPORTED_TEXT_MODELS[:2]
        requests = []

        def gemini(request):
            model = request.url.path.split("/")[-1].split(":")[0]
            payload = json.loads(request.content)
            requests.append((model, payload))
            if model == primary:
                return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE", "message": "Busy"}})
            return httpx.Response(200, json={"candidates": [{
                "content": {"role": "model", "parts": [{"text": "Resposta do modelo de reserva."}]},
                "finishReason": "STOP",
            }]})

        # O SDK cria os dois clientes, mesmo quando o chat usa apenas o síncrono.
        options = dict(chatbot_gemini_text._chat_http_options(),
                       client_args={"transport": httpx.MockTransport(gemini)},
                       async_client_args={"transport": httpx.MockTransport(gemini)})
        chatbot_gemini_text.reset_model_cooldowns()
        self.addCleanup(chatbot_gemini_text.reset_model_cooldowns)
        with patch.object(chatbot_gemini_text, "_chat_http_options", return_value=options), \
             patch.object(ws_server, "_gemini_chat", {}), patch.object(ws_server, "send_event") as event:
            for message in ("oi", "Oi, consulte o calendário"):
                status, body = self._post_chat(port, {"message": message, "persona": "elo", "live_active": False})
                self.assertEqual((status, body), (200, {"routed": "text", "reply": "Resposta do modelo de reserva."}))
            self.assertFalse(any(call.args[0].get("type") == "api_key_failover" for call in event.call_args_list))

        self.assertEqual([model for model, _ in requests], [primary, backup, backup])
        self.assertTrue(requests[2][1]["tools"][0]["functionDeclarations"])
        self.assertIn("Resposta do modelo de reserva.", str(requests[2][1]["contents"][:-1]))
        self.assertEqual(elo_config.get_active_api_key()[1], "test-key-Principal")
        self.assertTrue(all(k["status"] == "available" for k in elo_config.get_config()["api_key_bank"]["keys"]))

    def test_live_active_routes_typed_text_to_live_for_spoken_reply_even_for_local_shortcuts(self):
        live, _ = self._start_live_bridge("elo")
        port = self._start_http_server()

        with patch.object(ws_server, "_get_gemini_chat", side_effect=AssertionError("Live text must not fall back to text chat")):
            status, body = self._post_chat(
                port,
                {"message": "Que horas são?", "persona": "elo", "live_active": True},
            )

        self.assertEqual(status, 200)
        self.assertEqual(body.get("routed"), "live")
        self.assertTrue(live.event.wait(timeout=2), "Typed text must reach the active Live session for an audio response")
        turns, turn_complete = live.calls[0]
        self.assertTrue(turn_complete)
        self.assertEqual(turns[0].role, "user")
        self.assertIn("Que horas são?", " ".join(getattr(part, "text", "") or "" for part in turns[0].parts))

    def test_chat_accepts_payloads_above_20mb_for_20mb_binary_uploads(self):
        port = self._start_http_server()
        self.assertGreaterEqual(ws_server._max_body_for_path("/api/chat"), 27 * 1024 * 1024)

        class FakeChat:
            def ask(self, text, attachment=None):
                return "Recebido tamanho grande"

        big_b64 = "A" * (21 * 1024 * 1024)
        with patch.object(ws_server, "_get_gemini_chat", return_value=FakeChat()):
            status, body = self._post_chat(
                port,
                {
                    "message": "grande",
                    "persona": "elo",
                    "attachment": {"name": "grande.txt", "type": "text/plain", "size": 15728640, "data": big_b64},
                },
            )
        self.assertEqual(status, 200)
        self.assertEqual(body.get("reply"), "Recebido tamanho grande")


if __name__ == "__main__":
    unittest.main()
