import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ConatusV2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

        import elo_memory
        import elo_conatus
        self.memory = elo_memory
        self.conatus = elo_conatus

    def test_baseline_is_balanced_and_includes_tristeza(self):
        self.assertIn("tristeza", self.conatus.EMOTIONS_BY_LABEL)
        with self.memory.persona_scope("elo"):
            st = self.conatus.load_state()
            self.assertGreaterEqual(st["score"], 65)
            self.assertLessEqual(st["score"], 78)
            self.assertEqual(st["metrics"]["tasks_completed"], 0)
            self.assertEqual(st["metrics"]["praises_received"], 0)

    def test_task_outcomes_and_conversation_vary_emotions_and_score_progressively(self):
        with self.memory.persona_scope("elo"):
            start_score = self.conatus.load_state()["score"]
            seen_emotions = set()
            for tool_name in (
                "search_web",
                "get_pc_hardware_telemetry",
                "generate_image",
                "schedule_agenda_reminder",
                "play_music",
            ):
                res = self.conatus.record_task_outcome(tool_name, True, f"Concluído {tool_name}")
                seen_emotions.add(res["emotion"])

            after_tasks = self.conatus.load_state()
            self.assertGreater(after_tasks["score"], start_score)
            self.assertGreaterEqual(len(seen_emotions), 3, f"Emoções deveriam variar, mas veio: {seen_emotions}")
            self.assertEqual(after_tasks["metrics"]["tasks_completed"], 5)

            # Elogio eleva ainda mais a pontuação e traz emoção positiva
            praise_state = self.conatus.evaluate_user_turn("Nossa, ficou incrível! Muito obrigado, você arrasou!")
            self.assertIsNotNone(praise_state)
            self.assertGreater(praise_state["score"], after_tasks["score"])
            self.assertIn(praise_state["emotion"], ("alegria", "gratidão", "orgulho", "amor", "confiança", "satisfação"))

            # Erros + bronca reduzem para faixa baixa (tristeza/envergonhada/frustração)
            self.conatus.record_task_outcome("run_command", False, "Falha de permissão")
            self.conatus.record_task_outcome("create_document", False, "Falha ao salvar")
            scold_state = self.conatus.record_scold("Você errou tudo de novo, não gostei nada disso")
            self.assertLessEqual(scold_state["score"], 45)
            sad_state = self.conatus.evaluate_user_turn("Estou triste e desanimado, deu tudo errado hoje")
            self.assertIsNotNone(sad_state)
            self.assertLessEqual(sad_state["score"], 45)

    def test_vocal_tone_tiers_and_prompt_integration(self):
        import chatbot_gemini_text

        with self.memory.persona_scope("elo"):
            # Faixa baixa -> fala triste/sensível
            self.conatus.set_emotion("tristeza", score=32)
            low_profile = self.conatus.get_vocal_tone_profile()
            self.assertEqual(low_profile["mood_tier"], "baixo")
            low_dir = self.conatus.build_vocal_directive()
            self.assertIn("triste", low_dir.lower())

            # Faixa mediana -> equilibrada/serena
            self.conatus.set_emotion("curiosidade", score=62)
            mid_profile = self.conatus.get_vocal_tone_profile()
            self.assertEqual(mid_profile["mood_tier"], "mediano")
            mid_dir = self.conatus.build_vocal_directive()
            self.assertIn("equilibrad", mid_dir.lower())

            # Faixa alta -> alegre/radiante
            self.conatus.set_emotion("alegria", score=92)
            high_profile = self.conatus.get_vocal_tone_profile()
            self.assertEqual(high_profile["mood_tier"], "alto")
            high_dir = self.conatus.build_vocal_directive()
            self.assertIn("alegre", high_dir.lower())

            # Prompt do sistema deve incluir a diretriz vocal dinâmica do Conatus
            sys_prompt = chatbot_gemini_text.load_system_prompt("elo")
            self.assertIn("MODULAÇÃO VOCAL PELO CONATUS", sys_prompt)
            self.assertIn("92/100", sys_prompt)

            summary = self.conatus.get_status_summary()
            self.assertEqual(summary["mood_tier"], "alto")
            self.assertTrue(summary["mood_label"])
            self.assertTrue(summary["voice_tone"])
            self.assertIn("delta", summary)

    def test_no_studio_references_in_conatus_or_hardware_hud(self):
        conatus_py = (ROOT / "elo_conatus.py").read_text(encoding="utf-8").lower()
        main_ts = (ROOT / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
        tools_py = (ROOT / "elo_tools.py").read_text(encoding="utf-8")

        self.assertNotIn("estúdio", conatus_py)
        self.assertNotIn("no estúdio", main_ts.lower())
        self.assertNotIn("PC do Estúdio", tools_py)
        self.assertNotIn("PC DO ESTÚDIO", tools_py)

    def test_conatus_settings_tab_and_readonly_api_route(self):
        import http.server
        import json
        import threading
        import urllib.request
        import elo_tools
        import ws_server

        # 1. Normalização da nova aba 'conatus' em open_settings_panel
        self.assertEqual(elo_tools._normalize_settings_target("conatus")[0], "conatus")
        self.assertEqual(elo_tools._normalize_settings_target("emoções")[0], "conatus")
        self.assertEqual(elo_tools._normalize_settings_target("sentimentos")[0], "conatus")

        # 2. Presença da aba dedicada no frontend/index.html
        index_html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-tab="conatus"', index_html)
        self.assertIn('id="tab-panel-conatus"', index_html)

        # 3. Rota GET /api/conatus isolada por persona (somente leitura)
        with self.memory.persona_scope("elo"):
            self.conatus.set_emotion("alegria", score=91)
            elo_state = self.conatus.load_state()
            elo_state["history"].insert(0, {
                "ts": self.conatus.now_iso(),
                "kind": "history-format-test",
                "emotion": "criativa",
                "score": "inválido",
                "delta": None,
            })
            self.conatus.save_state(elo_state)
        with self.memory.persona_scope("jinx"):
            self.conatus.set_emotion("tristeza", score=33)
            jinx_state = self.conatus.load_state()
            jinx_state["history"].insert(0, {
                "ts": self.conatus.now_iso(),
                "kind": "history-format-test",
                "emotion": "criativa",
                "score": 54,
                "delta": 1,
            })
            self.conatus.save_state(jinx_state)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ws_server._APIOnlyHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def _get_json(path: str) -> dict:
            req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode("utf-8"))

        elo_data = _get_json("/api/conatus?persona=elo")
        jinx_data = _get_json("/api/conatus?persona=jinx")

        self.assertEqual(elo_data["score"], 91)
        self.assertEqual(elo_data["emotion"], "alegria")
        self.assertEqual(elo_data["mood_tier"], "alto")
        self.assertEqual(len(elo_data["palette"]), 29)
        self.assertIsInstance(elo_data.get("history"), list)
        self.assertEqual(elo_data["history"][0]["display_emotion"], "criativo")
        self.assertEqual(elo_data["history"][0]["score"], 91)
        self.assertEqual(elo_data["history"][0]["delta"], 0)

        self.assertEqual(jinx_data["score"], 33)
        self.assertEqual(jinx_data["emotion"], "tristeza")
        self.assertEqual(jinx_data["mood_tier"], "baixo")
        self.assertEqual(jinx_data["history"][0]["display_emotion"], "criativa")


if __name__ == "__main__":
    unittest.main()
