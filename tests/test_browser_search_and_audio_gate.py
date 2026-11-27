"""Testes de validação da busca web (browser_search) e da calibração do gate anti-eco de áudio."""

import unittest
from unittest.mock import patch, MagicMock

import elo_tools
import ws_server


class TestBrowserSearchAndAudioGate(unittest.TestCase):
    def test_browser_search_mercadolivre_explicit(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("mouse branco", "mercadolivre")
            self.assertIn("Mercado Livre", res)
            self.assertIn("mouse branco", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertTrue(called_url.startswith("https://lista.mercadolivre.com.br/mouse+branco") or "mouse" in called_url)

    def test_browser_search_auto_detect_mercadolivre(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("mouse gamer branco no mercado livre")
            self.assertIn("Mercado Livre", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("mercadolivre.com.br", called_url)

    def test_browser_search_auto_detect_youtube(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("musica lofi relaxante no youtube")
            self.assertIn("YouTube", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("youtube.com/results", called_url)

    def test_browser_search_auto_detect_amazon(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("fone bluetooth na amazon")
            self.assertIn("Amazon", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("amazon.com.br/s", called_url)

    def test_browser_search_auto_detect_shopee(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("capinha iphone na shopee")
            self.assertIn("Shopee", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("shopee.com.br/search", called_url)

    def test_browser_search_default_google(self):
        with patch.object(elo_tools, "browser_open_url", return_value="OK") as mock_open:
            res = elo_tools.browser_search("previsão do tempo para amanhã")
            self.assertIn("Google", res)
            mock_open.assert_called_once()
            called_url = mock_open.call_args[0][0]
            self.assertIn("google.com/search", called_url)

    def test_browser_open_url_resilient_fallback(self):
        with patch.object(elo_tools, "_run_browser_agent", return_value="Erro no browser-agent: connection failed"):
            with patch("webbrowser.open") as mock_wb:
                res = elo_tools.browser_open_url("https://lista.mercadolivre.com.br/mouse-branco")
                self.assertIn("modo nativo", res)
                mock_wb.assert_called_once_with("https://lista.mercadolivre.com.br/mouse-branco")

    def test_audio_gate_protected_mode_ignores_echo(self):
        # Se mic_protected=True (Anti Retorno Mic), eco físico é descartado pois o buffer enviado é zerado
        assistant_speech = "vou abrir o navegador para pesquisar o produto que voce pediu agora"
        user_utterance = "vou abrir o navegador para pesquisar o produto que voce pediu agora"
        anomaly = ws_server.detect_live_audio_anomaly(
            user_text=user_utterance,
            recent_assistant_text=assistant_speech,
            telemetry={"mic_protected": True, "echo_leakage": True},
        )
        self.assertIsNone(anomaly)

    def test_audio_gate_short_phrases_not_flagged_as_echo(self):
        assistant_speech = "aqui estao os resultados da sua busca"
        user_utterance = "busca"
        anomaly = ws_server.detect_live_audio_anomaly(
            user_text=user_utterance,
            recent_assistant_text=assistant_speech,
            telemetry={"mic_protected": False},
        )
        self.assertIsNone(anomaly)

    def test_audio_gate_common_command_whitelist_not_flagged_as_repetition(self):
        # Usuário repete "aumenta o volume" duas vezes consecutivas
        recent_turns = ["aumenta o volume", "aumenta o volume"]
        anomaly = ws_server.detect_live_audio_anomaly(
            user_text="aumenta o volume",
            recent_user_turns=recent_turns,
            device_label="Microfone Padrão",
            telemetry={"mic_protected": True},
        )
        self.assertIsNone(anomaly)

    def test_audio_gate_genuine_echo_in_open_mode(self):
        # Modo aberto com frase longa idêntica da IA retornando pelo microfone
        assistant_speech = "comprei os ingressos para o cinema na sessao das vinte horas"
        user_utterance = "comprei os ingressos para o cinema na sessao das vinte horas"
        anomaly = ws_server.detect_live_audio_anomaly(
            user_text=user_utterance,
            recent_assistant_text=assistant_speech,
            telemetry={"mic_protected": False},
        )
        self.assertIsNotNone(anomaly)
        self.assertEqual(anomaly.get("issue_type"), "echo_feedback")


if __name__ == "__main__":
    unittest.main()
