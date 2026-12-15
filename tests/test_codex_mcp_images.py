"""Unit tests for OpenAI Codex MCP Image Generation & Holographic Panel Projection."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CODEX_BRIDGE_DIR = PROJECT_ROOT / "tools" / "codex-bridge"
for p in (str(PROJECT_ROOT), str(CODEX_BRIDGE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import mcp_server as codex_mcp_server
import elo_tools
import ws_server


class TestCodexMcpImages(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.gen_dir = self.tmp_path / "generated_images" / "thread-123"
        self.gen_dir.mkdir(parents=True, exist_ok=True)
        self.sample_png = self.gen_dir / "exec-abc123.png"
        # Minimal valid PNG header
        self.sample_png.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_collect_generated_images_from_rollout_and_disk(self):
        """collect_generated_images extracts image_gen.generation savedPath and revisedPrompt from rollout JSONL."""
        rollout_file = self.tmp_path / "rollout-test.jsonl"
        rollout_lines = [
            {
                "type": "event_msg",
                "payload": {
                    "type": "item_completed",
                    "thread_id": "thread-123",
                    "turn_id": "turn-1",
                    "item": {
                        "type": "Extension",
                        "kind": "image_gen.generation",
                        "id": "exec-abc123",
                        "status": "completed",
                        "revisedPrompt": "A futuristic holographic neural core glowing in cyan and gold",
                        "savedPath": str(self.sample_png),
                    },
                },
            }
        ]
        rollout_file.write_text(
            "\n".join(json.dumps(x) for x in rollout_lines),
            encoding="utf-8",
        )

        images = codex_mcp_server.collect_generated_images(
            rollout_path=str(rollout_file),
            output_text=f"Imagem salva em {self.sample_png}",
            started_at=0.0,
            codex_home=str(self.tmp_path),
        )
        self.assertEqual(len(images), 1)
        self.assertEqual(Path(images[0]["path"]).resolve(), self.sample_png.resolve())
        self.assertEqual(images[0]["filename"], "exec-abc123.png")
        self.assertIn("futuristic holographic neural core", images[0]["revised_prompt"])

    def test_codex_generate_image_tool_is_registered(self):
        """codex_generate_image must be registered as an official MCP tool on the Codex Bridge server."""
        self.assertTrue(
            hasattr(codex_mcp_server, "codex_generate_image"),
            "codex_generate_image tool function must exist in mcp_server.py",
        )

    def test_codex_read_conversation_extracts_images(self):
        """codex_read_conversation returns generated images from the conversation rollout."""
        db_file = self.tmp_path / "state_5.sqlite"
        rollout_file = self.tmp_path / "rollout-conv.jsonl"
        rollout_lines = [
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "Crie uma logo futurista para o Elo"}],
                },
            },
            {
                "type": "event_msg",
                "payload": {
                    "type": "item_completed",
                    "thread_id": "thread-123",
                    "turn_id": "turn-1",
                    "item": {
                        "type": "Extension",
                        "kind": "image_gen.generation",
                        "id": "exec-abc123",
                        "status": "completed",
                        "revisedPrompt": "Futuristic Elo Neural logo",
                        "savedPath": str(self.sample_png),
                    },
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": f"Pronto! Gerei a imagem em {self.sample_png}"}],
                },
            },
        ]
        rollout_file.write_text("\n".join(json.dumps(x) for x in rollout_lines), encoding="utf-8")

        con = sqlite3.connect(str(db_file))
        con.execute(
            "CREATE TABLE threads (id TEXT, name TEXT, title TEXT, updated_at INTEGER, rollout_path TEXT)"
        )
        con.execute(
            "INSERT INTO threads VALUES (?, ?, ?, ?, ?)",
            ("thread-123", "Logo Elo", "Logo Elo", 1795000000, str(rollout_file)),
        )
        con.commit()
        con.close()

        with mock.patch.object(codex_mcp_server, "DB_PATH", str(db_file)), \
             mock.patch.object(codex_mcp_server, "CODEX_HOME", str(self.tmp_path)):
            raw = codex_mcp_server.codex_read_conversation("Logo Elo")
            parsed = json.loads(raw)

        self.assertTrue(parsed.get("ok"))
        self.assertIn("images", parsed)
        self.assertEqual(len(parsed["images"]), 1)
        self.assertEqual(parsed["images"][0]["filename"], "exec-abc123.png")

    def test_hud_does_not_echo_arbitrary_arguments_or_use_external_image_url(self):
        self.assertEqual(elo_tools._format_mcp_hud_prompt('lookup', {'token': 'fixture'}), 'lookup')
        images = elo_tools._normalize_mcp_hud_images([
            {'path': str(self.sample_png), 'url': 'https://example.test/external.png'}
        ])
        self.assertTrue(images[0]['url'].startswith('/api/mcp/image?path='))

    def test_extract_mcp_hud_response_includes_normalized_image_urls(self):
        """_extract_mcp_hud_response populates meta['images'] with /api/mcp/image?path=... URLs."""
        mcp_result = {
            "ok": True,
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "ok": True,
                            "status": "completed",
                            "task_id": "t123",
                            "chat_title": "Elo: Criar Imagem",
                            "output": f"Imagem criada com sucesso em {self.sample_png}",
                            "images": [
                                {
                                    "path": str(self.sample_png),
                                    "filename": "exec-abc123.png",
                                    "revised_prompt": "Holographic sphere",
                                }
                            ],
                        }
                    ),
                }
            ],
        }
        status, response_text, meta = elo_tools._extract_mcp_hud_response("codex_generate_image", mcp_result)
        self.assertEqual(status, "completed")
        self.assertIn("images", meta)
        self.assertEqual(len(meta["images"]), 1)
        img = meta["images"][0]
        self.assertTrue(img["url"].startswith("/api/mcp/image?path="))
        self.assertEqual(img["filename"], "exec-abc123.png")
        self.assertEqual(img["revised_prompt"], "Holographic sphere")

    def test_ws_server_allows_valid_codex_image_and_blocks_non_images(self):
        """_is_allowed_mcp_image_path allows PNGs inside ~/.codex/generated_images and blocks non-image files."""
        secret_db = self.tmp_path / "state_5.sqlite"
        secret_db.write_text("sqlite data", encoding="utf-8")

        self.assertTrue(
            ws_server._is_allowed_mcp_image_path(self.sample_png, extra_roots=[self.tmp_path])
        )
        self.assertFalse(
            ws_server._is_allowed_mcp_image_path(secret_db, extra_roots=[self.tmp_path])
        )


if __name__ == "__main__":
    unittest.main()
