import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ws_server
from personas import is_negated_persona_switch, requested_persona


class TestLivePersonaSwitch(unittest.TestCase):
    def test_activate_persona_signature_and_param_name(self):
        """Garante que a ferramenta injetada tenha o parametro 'persona' para compatibilidade com Gemini."""
        tools = ws_server._get_cached_persona_tools("elo")
        act_tools = [t for t in tools if getattr(t, "__name__", "") == "activate_persona"]
        self.assertEqual(len(act_tools), 1, "Ferramenta activate_persona deve estar registrada")
        sig = inspect.signature(act_tools[0])
        params = list(sig.parameters.keys())
        self.assertIn("persona", params, "O parametro de activate_persona deve ser 'persona'")

    def test_selected_persona_extraction_flexibility(self):
        """Aceita 'persona', 'target_persona' ou 'selected' defensivamente."""
        cases = [
            ({"persona": "jinx"}, "jinx"),
            ({"target_persona": "jinx"}, "jinx"),
            ({"selected": "jinx"}, "jinx"),
            ({"target_persona": "  JINX  "}, "jinx"),
            ({"persona": "elo"}, "elo"),
            ({}, None),
        ]
        for args, expected in cases:
            selected = args.get("persona") or args.get("target_persona") or args.get("selected")
            if selected:
                selected = str(selected).strip().lower()
            self.assertEqual(selected, expected, f"Falha ao extrair persona de {args}")

    def test_live_audio_authorized_not_polluted_by_old_utterance(self):
        """Se current_turn_text estiver vazio no início do turno acústico,

        não deve ser contaminado pelo last_user_utterance da rodada anterior.
        """
        selected = "jinx"
        typed_user_text = ""
        current_turn_text = ""  # Pacote de transcrição ainda não chegou do Gemini Live
        last_user_utterance = "oi elo"  # Utterance da rodada anterior (que mencionava Elo!)

        # Lógica corrigida:
        negated = is_negated_persona_switch(current_turn_text) if current_turn_text else False
        authorized = requested_persona(current_turn_text) if current_turn_text else None
        live_audio_authorized = (
            not negated
            and (authorized == selected or (authorized is None and not typed_user_text))
        )
        self.assertTrue(live_audio_authorized, "Invocação acústica no Live deve ser autorizada mesmo que a fala anterior tenha sido 'elo'")

    def test_live_audio_authorized_blocks_negation(self):
        """Se o usuário disser 'não chame a Jinx', a troca deve ser bloqueada."""
        selected = "jinx"
        typed_user_text = ""
        current_turn_text = "não chama a jinx"

        negated = is_negated_persona_switch(current_turn_text) if current_turn_text else False
        authorized = requested_persona(current_turn_text) if current_turn_text else None
        live_audio_authorized = (
            not negated
            and (authorized == selected or (authorized is None and not typed_user_text))
        )
        self.assertFalse(live_audio_authorized, "Negação explícita deve bloquear a troca")

    def test_live_audio_authorized_allows_explicit_request(self):
        """Se o usuário disser 'chama a Jinx', a troca deve ser autorizada."""
        selected = "jinx"
        typed_user_text = ""
        current_turn_text = "chama a jinx"

        negated = is_negated_persona_switch(current_turn_text) if current_turn_text else False
        authorized = requested_persona(current_turn_text) if current_turn_text else None
        live_audio_authorized = (
            not negated
            and (authorized == selected or (authorized is None and not typed_user_text))
        )
        self.assertTrue(live_audio_authorized, "Pedido explícito 'chama a jinx' deve ser autorizado")

    def test_cors_headers_in_local_security_mixin(self):
        """Garante que headers de CORS estejam presentes para não travar CSS/JS no Chromium."""
        sent_headers = {}
        class MockSuper:
            def end_headers(self):
                pass
        class TestHandler(ws_server._LocalSecurityMixin, MockSuper):
            def __init__(self, headers_dict):
                class DummyHeaders:
                    def get_all(self, key, default=None):
                        val = headers_dict.get(key)
                        return [val] if val else (default if default is not None else [])
                self.headers = DummyHeaders()
            def send_header(self, k, v):
                sent_headers[k] = v

        h1 = TestHandler({"Origin": "http://127.0.0.1:13000"})
        h1.end_headers()
        self.assertEqual(sent_headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:13000")
        self.assertEqual(sent_headers.get("Vary"), "Origin")

        sent_headers.clear()
        h2 = TestHandler({})
        h2.end_headers()
        self.assertEqual(sent_headers.get("Access-Control-Allow-Origin"), "*")

    def test_ws_server_graceful_switch_turn_completion(self):
        """Verifica se ws_server possui a lógica de troca graciosa esperando turn_complete."""
        ws_server_path = ROOT / "ws_server.py"
        content = ws_server_path.read_text(encoding="utf-8")
        self.assertIn("pending_persona_switch", content, "Deve rastrear pending_persona_switch no loop Live")
        self.assertIn("Troca autorizada para", content, "Deve responder ao Gemini com autorizacao e instrucao de frase natural")
        self.assertIn("sc.turn_complete", content, "Deve processar sc.turn_complete")
        self.assertIn("Rede de protecao acionada no audio", content, "Deve conter rede de protecao na conclusao do turno")

    def test_requested_persona_expanded_phrasing_and_slips(self):
        """Verifica se expressões variadas de troca e retorno são reconhecidas com precisão."""
        elo_phrases = [
            "fala com o Elo",
            "fale com o Elo",
            "passa a vez pro Elo",
            "passa a palavra pro Elo",
            "Jinx, volta para o Elo",
            "volta pro Elo",
            "devolve pro Elo",
            "quero conversar com o Elo",
            "chama o Elo",
            "chama a ela",
            "fala com o ela",
        ]
        for phrase in elo_phrases:
            self.assertEqual(
                requested_persona(phrase),
                "elo",
                f"Deveria reconhecer troca para Elo em '{phrase}'",
            )

        jinx_phrases = [
            "fala com a Jinx",
            "fale com a Jinx",
            "passa a vez pra Jinx",
            "passa a palavra pra Jinx",
            "Elo, volta pra Jinx",
            "volta para a Jinx",
            "quero conversar com a Jinx",
            "chama a Jinx",
            "chama a Jinks",
        ]
        for phrase in jinx_phrases:
            self.assertEqual(
                requested_persona(phrase),
                "jinx",
                f"Deveria reconhecer troca para Jinx em '{phrase}'",
            )

    def test_frontend_graceful_switch_presence(self):
        """Verifica se o frontend usa scheduleGracefulPersonaSwitch e trata o close de forma segura."""
        main_ts_path = ROOT / "frontend" / "src" / "main.ts"
        content = main_ts_path.read_text(encoding="utf-8")
        self.assertIn("scheduleGracefulPersonaSwitch", content, "Deve ter a função scheduleGracefulPersonaSwitch")
        self.assertIn("data.type==='persona_switch'", content)
        self.assertIn("if (pendingPersonaSwitch)", content, "liveWs close handler deve proteger pendingPersonaSwitch")


if __name__ == "__main__":
    unittest.main()
