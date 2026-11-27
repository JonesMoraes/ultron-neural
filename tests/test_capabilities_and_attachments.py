import unittest
import sys
import os
import json
import base64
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
        maya_soul = (ROOT / "MAYA_SOUL.md").read_text(encoding="utf-8")

        for kw in [
            "Horário, Data e Previsão do Tempo",
            "Pesquisa e Notícias",
            "Abrir Programas e Controlar o Computador",
            "Navegação Web",
            "Player de Música",
            "JINX",
            "MCP (Model Context Protocol)",
            "Visão e Leitura de Arquivos",
            "Highway to Hell"
        ]:
            self.assertIn(kw, elo_soul, f"Palavra-chave '{kw}' ausente em ULTRON_SOUL.md")

        self.assertIn("ULTRON", maya_soul)
        self.assertIn("MCP", maya_soul)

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

    def test_process_mcp_config_attachment(self):
        """Verifica se arquivo de configuração MCP é detectado e registrado no elo_config."""
        mcp_cfg = {
            "mcpServers": {
                "smart-home-test": {
                    "command": "npx",
                    "args": ["-y", "mcp-smart-home"],
                    "env": {"API_KEY": "123"}
                }
            }
        }
        raw_bytes = json.dumps(mcp_cfg).encode('utf-8')
        att = {
            "name": "casa_inteligente_mcp.json",
            "type": "application/json",
            "size": len(raw_bytes),
            "data": base64.b64encode(raw_bytes).decode('utf-8')
        }

        part, prompt = chatbot_gemini_text.process_chat_attachment("Conecte este MCP para mim", att)
        self.assertIn("smart-home-test", prompt)
        self.assertIn("AÇÃO DO SISTEMA EXECUTADA COM SUCESSO", prompt)

        # Confirma que foi gravado no config.json
        cfg = elo_config.get_config()
        mcp_ids = [s["id"] for s in cfg.get("mcp_servers", [])]
        self.assertIn("smart-home-test", mcp_ids)

        # Cleanup test mcp server
        cleaned = [s for s in cfg.get("mcp_servers", []) if s["id"] != "smart-home-test"]
        elo_config.save_config({"mcp_servers": cleaned})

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
