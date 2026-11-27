import os
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))

import elo_tools


class TestPoiDuckingDisambiguation(unittest.TestCase):
    def test_spotify_ducking_in_background_thread_does_not_crash(self):
        """Verifica se duck_spotify roda com segurança em thread secundária sem estourar erro de COM."""
        err = None
        def worker():
            nonlocal err
            try:
                # Mesmo que o Spotify não esteja rodando no ambiente de CI, a função não pode
                # disparar exceção de COM uninitialized e deve retornar boolean
                res = elo_tools.duck_spotify(True)
                self.assertIsInstance(res, bool)
                res_restore = elo_tools.duck_spotify(False)
                self.assertIsInstance(res_restore, bool)
            except Exception as e:
                err = e

        t = threading.Thread(target=worker)
        t.start()
        t.join(timeout=3.0)
        self.assertIsNone(err, f"duck_spotify lançou exceção em worker thread: {err}")

    def test_end_conversation_redirects_projections_and_dismissals(self):
        """Garante que 'fecha', 'pode fechar', 'fecha o mapa' não encerrem a chamada, redirecionando para fechar projeção."""
        end_call_called = False
        def mock_end_call(payload):
            nonlocal end_call_called
            end_call_called = True

        elo_tools.set_end_call_callback(mock_end_call)

        closed_target = None
        def mock_close_hud(payload):
            nonlocal closed_target
            closed_target = payload.get("target")

        elo_tools.set_close_visual_hud_callback(mock_close_hud)

        # 1. Caso falso positivo: 'fecha o mapa'
        end_call_called = False
        closed_target = None
        resp = elo_tools.end_conversation("fecha o mapa")
        self.assertFalse(end_call_called, "end_conversation encerrou chamada em 'fecha o mapa'")
        self.assertIn("conversa continua 100% ativa", resp)
        self.assertEqual(closed_target, "all")

        # 2. Caso comando de tela ambíguo: 'pode fechar'
        end_call_called = False
        closed_target = None
        resp = elo_tools.end_conversation("pode fechar")
        self.assertFalse(end_call_called, "end_conversation encerrou chamada em 'pode fechar'")
        self.assertIn("conversa continua ativa", resp)
        self.assertEqual(closed_target, "all")

        # 3. Caso despedida inequívoca de voz: 'tchau Elo, pode desligar'
        end_call_called = False
        resp = elo_tools.end_conversation("tchau Elo, pode desligar")
        self.assertTrue(end_call_called, "end_conversation deveria ter encerrado chamada em despedida real")
        self.assertIn("Conversa encerrada com sucesso", resp)

    def test_close_visual_projection_supports_map_and_all(self):
        """Verifica se close_visual_projection aciona o callback de mapa e fecha projeções."""
        closed_map = False
        def mock_close_map():
            nonlocal closed_map
            closed_map = True

        elo_tools.set_close_planetary_map_hud_callback(mock_close_map)

        closed_map = False
        resp = elo_tools.close_visual_projection(target="map")
        self.assertTrue(closed_map)
        self.assertIn("Mapa Planetário 3D recolhido", resp)

        closed_map = False
        resp_all = elo_tools.close_visual_projection(target="all")
        self.assertTrue(closed_map)
        self.assertIn("Projeção visual fechada", resp_all)

    def test_project_planetary_map_poi_mode_and_zoom(self):
        """Verifica se buscas por estabelecimentos (restaurante, paróquia, academia) ativam modo satélite e zoom aproximado."""
        received_payload = None
        def mock_map_hud(payload):
            nonlocal received_payload
            received_payload = payload

        elo_tools.set_planetary_map_hud_callback(mock_map_hud)

        # Simula busca de restaurante em cidade
        resp = elo_tools.project_planetary_map("restaurante e lanchonete em Mogi das Cruzes, São Paulo")
        self.assertIsNotNone(received_payload)
        self.assertEqual(received_payload.get("mode"), "satellite")
        self.assertGreaterEqual(received_payload.get("zoom", 0), 16)
        self.assertIn("restaurante e lanchonete", received_payload.get("query", "").lower())

    def test_canonical_live_tool_signature_deduplication(self):
        """Testa se assinaturas de chamadas em tempo real deduplicam comandos de mapas e navegadores."""
        import ws_server
        sig1 = ws_server._canonical_live_tool_signature(
            "open_browser_url",
            {"url": "https://www.google.com/maps/search/?api=1&query=Monte+Castelo"}
        )
        sig2 = ws_server._canonical_live_tool_signature(
            "project_planetary_map",
            {"location": "Monte Castelo, SP", "mode": "external"}
        )
        self.assertEqual(sig1, sig2, "Chamadas de Maps no navegador e Modo Externo do Globo devem compartilhar assinatura canônica")

        sig_url1 = ws_server._canonical_live_tool_signature("open_browser_url", {"url": "https://www.google.com/"})
        sig_url2 = ws_server._canonical_live_tool_signature("open_browser_url", {"url": "https://google.com"})
        self.assertEqual(sig_url1, sig_url2, "Variações de www e barra final em URLs devem colapsar na mesma assinatura")

        sig_globe1 = ws_server._canonical_live_tool_signature("project_planetary_map", {"location": "Monte Castelo"})
        sig_globe2 = ws_server._canonical_live_tool_signature("project_planetary_map", {"location": "Monte Castelo, SP"})
        self.assertEqual(sig_globe1, sig_globe2, "Variações com estado/preposição no globo devem deduplicar")

    def test_launch_guard_deduplication(self):
        """Verifica se o launch guard bloqueia reaberturas rápidas de abas no Windows."""
        test_url = "https://example.com/dedup-test"
        elo_tools._record_launch_guard(test_url, "Aberto para teste")
        hit = elo_tools._check_recent_launch_guard(test_url)
        self.assertIsNotNone(hit)
        self.assertEqual(hit, "Aberto para teste")

        # Testa com variação de barra final
        hit_slash = elo_tools._check_recent_launch_guard(test_url + "/")
        self.assertIsNotNone(hit_slash, "Deduplicação de URL deve normalizar barras finais")


if __name__ == "__main__":
    unittest.main()
