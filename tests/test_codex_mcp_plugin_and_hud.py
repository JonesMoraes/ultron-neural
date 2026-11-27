import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class CodexMcpPluginAndHudTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

        import elo_memory
        import elo_conatus
        import elo_tools
        self.memory = elo_memory
        self.conatus = elo_conatus
        self.tools = elo_tools

    def test_conatus_projection_has_no_particle_wording_and_caps_history_to_five(self):
        import ws_server

        with self.memory.persona_scope("elo"):
            for i in range(9):
                self.conatus.record_task_outcome("search_web", True, f"Busca #{i}")

            status_text = self.tools.get_conatus_status()
            self.assertNotIn("partículas", status_text.lower())
            self.assertIn("projetad", status_text.lower())

            express_text = self.tools.express_feeling("ALEGRIA")
            self.assertNotIn("partículas", express_text.lower())
            self.assertIn("projetad", express_text.lower())

            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ws_server._APIOnlyHandler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            port = server.server_address[1]

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/conatus?persona=elo", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(data["history"]), 5)
            # A variação mais recente deve estar no topo substituindo as mais antigas
            self.assertIn("Busca #8", data["history"][0]["text"])

    def test_mcp_presets_endpoint_exposes_one_click_openai_codex_plugin(self):
        import ws_server

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ws_server._APIOnlyHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/mcp/presets", timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))

        presets = payload.get("presets", [])
        codex_preset = next((p for p in presets if p.get("id") == "openai-codex"), None)
        self.assertIsNotNone(codex_preset)
        self.assertIn("ChatGPT", codex_preset["name"])
        self.assertTrue(codex_preset["command"])
        self.assertTrue(codex_preset["args"])
        self.assertTrue(Path(codex_preset["args"][0]).is_file())
        self.assertIn("detected", codex_preset)

        browser_preset = next((p for p in presets if p.get("id") == "browser-agent-chrome"), None)
        self.assertIsNotNone(browser_preset)
        self.assertIn("Navegador Chrome", browser_preset["name"])
        self.assertTrue(browser_preset["command"])
        self.assertTrue(browser_preset["args"])
        self.assertTrue(Path(browser_preset["args"][0]).is_file())
        self.assertIn("detected", browser_preset)

    def test_mcp_call_tool_emits_live_hud_projection_for_codex_communication(self):
        hud_events = []
        old_cb = getattr(self.tools, "_on_mcp_hud", None)
        self.tools.set_mcp_hud_callback(lambda payload: hud_events.append(payload))
        self.addCleanup(self.tools.set_mcp_hud_callback, old_cb)

        fake_codex_reply = json.dumps({
            "ok": True,
            "status": "completed",
            "task_id": "abc12345",
            "chat_title": "Elo: Revisar API",
            "output": "API revisada com sucesso pelo ChatGPT Codex! Nenhum erro encontrado.",
            "desktop_synced": True,
        }, ensure_ascii=False)

        fake_runtime_result = {
            "ok": True,
            "content": [{"type": "text", "text": fake_codex_reply}],
        }

        with patch("mcp_runtime.MCPRuntime.call_tool", return_value=fake_runtime_result):
            res = self.tools.mcp_call_tool(
                "openai-codex::codex_run_task",
                json.dumps({"task_prompt": "Revise a API de clientes", "chat_target": "last"}),
            )

        self.assertIn("API revisada com sucesso", res)
        self.assertGreaterEqual(len(hud_events), 2)
        self.assertEqual(hud_events[0]["status"], "running")
        self.assertIn("Revise a API de clientes", hud_events[0]["prompt"])
        self.assertEqual(hud_events[-1]["status"], "completed")
        self.assertIn("API revisada com sucesso", hud_events[-1]["response"])
        self.assertEqual(hud_events[-1]["server_id"], "openai-codex")

    def test_codex_bridge_has_check_task_tool_and_frontend_handles_mcp_hud(self):
        bridge_src = (ROOT / "tools" / "codex-bridge" / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIn("def codex_check_task", bridge_src)
        self.assertIn('"task_id"', bridge_src)

        main_ts = (ROOT / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
        self.assertIn('data.type === "mcp_hud"', main_ts)
        self.assertIn("showHolographicMcpBridge", main_ts)

    def test_asking_conatus_status_never_changes_emotion_and_emotions_follow_score_bands(self):
        with self.memory.persona_scope("elo"):
            self.conatus.set_emotion("alegria", score=94)
            for q in (
                "Elo, como você está se sentindo?",
                "Como está o seu Conatus agora?",
                "O que você está sentindo?",
                "Mostra o seu Conatus",
            ):
                changed = self.conatus.evaluate_user_turn(q)
                self.assertIsNone(changed)
                st = self.conatus.load_state()
                self.assertEqual(st["emotion"], "alegria")
                self.assertEqual(st["score"], 94)

            # Cada pontuação mantém emoções coerentes com a sua faixa
            for score, expected_band in (
                (30, self.conatus.get_emotions_for_score(30)),
                (68, self.conatus.get_emotions_for_score(68)),
                (82, self.conatus.get_emotions_for_score(82)),
                (95, self.conatus.get_emotions_for_score(95)),
            ):
                self.conatus.set_emotion(expected_band[0], score=score)
                res = self.conatus.record_task_outcome("search_web", True, "Pesquisa concluída")
                self.assertIn(res["emotion"], self.conatus.get_emotions_for_score(res["score"]))

    def test_codex_read_conversation_filters_developer_xml_and_emits_structured_messages(self):
        import sqlite3
        bridge_dir = str(ROOT / "tools" / "codex-bridge")
        if bridge_dir not in sys.path:
            sys.path.insert(0, bridge_dir)
        import mcp_server as codex_bridge

        db_path = Path(self.temp.name) / "state_5.sqlite"
        rollout_path = Path(self.temp.name) / "rollout_elo.jsonl"

        rollout_lines = [
            json.dumps({
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "developer",
                    "content": [{"text": "<codex_apps_client_time_context><timezone>America/Sao_Paulo</timezone></codex_apps_client_time_context>"}],
                },
            }),
            json.dumps({
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"text": "<environment_context><cwd>C:\\Users\\Demo</cwd></environment_context>"}],
                },
            }),
            json.dumps({
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"text": "Crie o layout da página inicial"}],
                },
            }),
            json.dumps({
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"text": "Layout criado com sucesso em HTML e CSS!"}],
                },
            }),
        ]
        rollout_path.write_text("\n".join(rollout_lines), encoding="utf-8")

        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE threads (id TEXT, name TEXT, title TEXT, rollout_path TEXT, updated_at INTEGER, originator TEXT, source TEXT)")
        con.execute(
            "INSERT INTO threads VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("thread-1", "Elo Poderoso", "Elo Poderoso", str(rollout_path), 1795123000, "Codex Desktop", "vscode"),
        )
        con.commit()
        con.close()

        with patch.object(codex_bridge, "DB_PATH", str(db_path)):
            raw = codex_bridge.codex_read_conversation("Elo Poderoso")
        parsed = json.loads(raw)
        self.assertTrue(parsed["ok"])
        msgs = parsed.get("messages_structured", [])
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "user")
        self.assertIn("Crie o layout", msgs[0]["text"])
        self.assertEqual(msgs[1]["role"], "assistant")
        self.assertNotIn("codex_apps_client_time_context", raw)
        self.assertNotIn("environment_context", raw)

        # Verifica que o extrator do HUD recebe mensagens estruturadas
        status, _, meta = self.tools._extract_mcp_hud_response(
            "codex_read_conversation",
            {"ok": True, "content": [{"type": "text", "text": raw}]},
        )
        self.assertEqual(status, "completed")
        self.assertEqual(len(meta.get("messages", [])), 2)

    def test_spotify_active_context_hint_suppresses_player_question(self):
        fake_ext = {
            "source": "Spotify Desktop",
            "player": "Spotify Desktop",
            "title": "Starboy",
            "artist": "The Weeknd",
            "status": "playing",
        }
        with (
            patch("elo_music.is_playing", return_value=False),
            patch.object(self.tools, "_detect_external_playing_music", return_value=fake_ext),
        ):
            self.assertTrue(self.tools._is_spotify_active_context())
            hint = self.tools.get_active_music_context_hint()
            self.assertIn("Spotify", hint)
            self.assertIn("Starboy", hint)
            self.assertIn("NUNCA pergunte", hint)


if __name__ == "__main__":
    unittest.main()
