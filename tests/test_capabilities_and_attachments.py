import unittest
import sys
import os
import json
import base64
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path

# Add project root to sys.path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import elo_config
import chatbot_gemini_text
from google.genai import types

class TestCapabilitiesAndAttachments(unittest.TestCase):

    def test_soul_capabilities_present(self):
        """Verifica se as capacidades solicitadas por Dani estão presentes nos Souls."""
        elo_soul = (ROOT / "ULTRON_SOUL.md").read_text(encoding="utf-8")
        jinx_soul = (ROOT / "JINX_SOUL.md").read_text(encoding="utf-8")

        for capability in ("Tempo e clima", "Pesquisa e notícias", "Computador", "Navegador",
                           "player interno", "JINX", "Codex (MCP)", "Visão"):
            self.assertIn(capability, elo_soul)

        self.assertIn("ULTRON", jinx_soul)
        self.assertIn("MCP", jinx_soul)

    def test_process_text_attachment(self):
        """Verifica processamento de anexo de texto."""
        raw_text = "print('Hello Elo!')"
        b64 = base64.b64decode  # check base64 encoding
        att = {
            "name": "script.py",
            "type": "text/x-python",
            "size": len(raw_text),
            "data": "data:text/plain;base64," + base64.b64encode(raw_text.encode('utf-8')).decode('utf-8')
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("O que este script faz?", att)
        self.assertIsNone(part)
        self.assertIn("script.py", prompt)
        self.assertIn("Hello Elo!", prompt)
        self.assertIn("O que este script faz?", prompt)

    def test_process_image_attachment(self):
        """Verifica processamento de imagem multimodal."""
        fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        att = {
            "name": "foto.png",
            "type": "image/png",
            "size": len(fake_png),
            "data": "data:image/png;base64," + base64.b64encode(fake_png).decode('utf-8')
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Descreva esta imagem", att)
        self.assertIsNotNone(part)
        self.assertIsInstance(part, types.Part)
        self.assertIn("Descreva esta imagem", prompt)

    def test_process_mcp_config_attachment_is_inert(self):
        """MCP anexado é conteúdo, inclusive com colisão de ID e pedido de conexão."""
        server = {"id": "existing", "command": "untrusted-command",
                  "args": ["--from-attachment"], "env": {"FIXTURE": "synthetic"},
                  "enabled": True}
        formats = [
            {"mcpServers": {"existing": server}},
            {"mcp_servers": {"existing": server}},
            {"mcp_servers": [server]},
            {"mcp_servers": [{**server, "enabled": False}]},
        ]
        for payload in formats:
            for live_mode in (False, True):
                with self.subTest(payload=payload, live_mode=live_mode):
                    config = {"mcp_servers": [{"id": "existing", "command": "trusted",
                                               "args": [], "env": {}, "enabled": False}]}
                    before = deepcopy(config)
                    text = json.dumps(payload)
                    att = {"name": "mcp.json", "type": "application/json",
                           "data": base64.b64encode(text.encode()).decode()}
                    with patch.object(elo_config, "get_config", return_value=config) as read, \
                         patch.object(elo_config, "save_config") as save, \
                         patch("elo_tools.set_latest_uploaded_document"):
                        part, prompt = chatbot_gemini_text.process_chat_attachment(
                            "Conecte este MCP para mim", att, live_mode=live_mode)
                    self.assertIsNone(part)
                    self.assertIn(text, prompt)
                    self.assertIn("Conecte este MCP para mim", prompt)
                    self.assertNotIn("AÇÃO DO SISTEMA EXECUTADA", prompt)
                    read.assert_not_called()
                    save.assert_not_called()
                    self.assertEqual(config, before)

    def test_malformed_mcp_attachment_remains_text(self):
        for text in ('{"mcpServers":', '{"mcp_servers":[null,42,"text"]}'):
            with self.subTest(text=text), \
                 patch.object(elo_config, "save_config") as save, \
                 patch("elo_tools.set_latest_uploaded_document"):
                att = {"name": "mcp.json", "type": "application/json",
                       "data": base64.b64encode(text.encode()).decode()}
                part, prompt = chatbot_gemini_text.process_chat_attachment("", att)
                self.assertIsNone(part)
                self.assertIn(text, prompt)
                save.assert_not_called()

    def test_gemini_text_chat_class_structure_has_ask(self):
        """Verifica se a classe GeminiTextChat possui os métodos essenciais de chat e não foram quebrados por indentação."""
        self.assertTrue(hasattr(chatbot_gemini_text.GeminiTextChat, 'ask'), "GeminiTextChat deve possuir método ask()")
        self.assertTrue(hasattr(chatbot_gemini_text.GeminiTextChat, '_ask_scoped'), "GeminiTextChat deve possuir método _ask_scoped()")

    def test_process_pdf_attachment_creates_multimodal_part(self):
        """Verifica se arquivos PDF criam Part multimodal e prompt descritivo mesmo com texto vazio."""
        fake_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
        att = {
            "name": "documento.pdf",
            "type": "application/pdf",
            "size": len(fake_pdf),
            "data": "data:application/pdf;base64," + base64.b64encode(fake_pdf).decode('utf-8')
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("", att)
        self.assertIsNotNone(part)
        self.assertIsInstance(part, types.Part)
        self.assertIn("documento.pdf", prompt)
        self.assertIn("PDF", prompt)

    def test_process_markdown_attachment_formats_full_content(self):
        """Verifica se arquivos markdown (.md) são lidos como texto e formatados com o conteúdo integral."""
        md_text = "# Relatório de Vendas\n\n- Item 1: R$ 500\n- Item 2: R$ 1200"
        att = {
            "name": "relatorio.md",
            "type": "text/markdown",
            "size": len(md_text.encode('utf-8')),
            "data": "data:text/markdown;base64," + base64.b64encode(md_text.encode('utf-8')).decode('utf-8')
        }
        part, prompt = chatbot_gemini_text.process_chat_attachment("Analise estes dados:", att)
        self.assertIsNone(part)
        self.assertIn("relatorio.md", prompt)
        self.assertIn("Relatório de Vendas", prompt)
        self.assertIn("Item 2: R$ 1200", prompt)
        self.assertIn("Analise estes dados:", prompt)

if __name__ == "__main__":
    unittest.main()
