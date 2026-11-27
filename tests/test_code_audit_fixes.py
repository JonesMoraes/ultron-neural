import os
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class CodeAuditRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="elo-audit-")
        test_env = {"ELO_DATA_DIR": self.temp.name}
        if os.name == "nt" and os.environ.get("SYSTEMROOT"):
            test_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved = {
            name: sys.modules.pop(name, None)
            for name in (
                "commercial_paths",
                "secret_store",
                "elo_config",
                "elo_memory",
                "elo_agenda",
                "elo_conatus",
                "elo_diary",
                "elo_music",
                "elo_spotify_cli",
                "elo_tools",
                "elo_doctor",
                "mcp_runtime",
            )
        }

    def tearDown(self):
        for name, mod in self._saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_elo_tools_no_duplicate_music_callback_and_vision_timeout_in_ms(self):
        src = (APP / "elo_tools.py").read_text(encoding="utf-8")
        self.assertEqual(
            len(re.findall(r"^def set_music_hud_callback\b", src, re.M)),
            1,
            "set_music_hud_callback não pode estar duplicada em elo_tools.py",
        )
        self.assertNotIn('"timeout": 12.0', src, "HttpOptions.timeout em google.genai usa milissegundos (12000), não 12.0")

    def test_elo_tools_inprocess_python_respects_lock_without_corrupting_stdout(self):
        import elo_tools

        orig_stdout = sys.stdout
        fake_lock = MagicMock()
        fake_lock.acquire.return_value = False
        with patch.object(elo_tools, "_INPROCESS_PYTHON_LOCK", fake_lock):
            out = elo_tools._run_python_inprocess("print('boom')", timeout_seconds=5)
        self.assertIn("já está em execução", out.lower())
        self.assertIs(sys.stdout, orig_stdout)

    def test_elo_tools_generate_image_does_not_crash_with_nameerror(self):
        import elo_tools

        fake_part = SimpleNamespace(
            inline_data=SimpleNamespace(data=b"\xff\xd8\xff\xe0FAKEJPEG", mime_type="image/jpeg")
        )
        fake_res = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[fake_part]))]
        )
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_res

        with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaFakeKey1234567890"}):
            with patch("google.genai.Client", return_value=fake_client):
                with patch.object(elo_tools, "authorize_path", side_effect=PermissionError("no desktop")):
                    with patch.object(elo_tools, "launch_file_on_windows", return_value=(False, "skip")):
                        res = elo_tools.generate_image("um gato astronauta", open_after=True)

        self.assertIn("IMAGEM GERADA COM SUCESSO", res)
        fake_client.close.assert_called_once()

    def test_elo_agenda_toggle_preserves_high_priority_and_create_list_accepts_item_text(self):
        import elo_agenda

        created = elo_agenda.manage_task("create", title="Revisar contrato", priority="alta")
        self.assertEqual(created["status"], "created")
        tid = created["task"]["id"]

        toggled = elo_agenda.manage_task("toggle", task_id=tid)
        self.assertEqual(toggled["status"], "updated")
        self.assertEqual(toggled["task"]["priority"], "alta")

        lst = elo_agenda.manage_list("create", list_name="Mercado", item_text="Café")
        self.assertEqual(lst["status"], "created", lst)
        self.assertEqual(len(lst["list"]["items"]), 1)

        done1 = elo_agenda.manage_list("complete_all", list_name="Mercado")
        self.assertTrue(all(it["checked"] for it in done1["list"]["items"]))
        done2 = elo_agenda.manage_list("complete_all", list_name="Mercado")
        self.assertTrue(all(it["checked"] for it in done2["list"]["items"]))

    def test_elo_config_runtime_mcp_handles_secret_error_and_save_does_not_leak_env(self):
        import elo_config

        with patch.object(elo_config, "read_secrets", side_effect=RuntimeError("dpapi fail")):
            self.assertEqual(elo_config.get_runtime_mcp_servers(), [])

        os.environ["GEMINI_API_KEY"] = "AIzaOriginalKey123456"
        with self.assertRaises(ValueError):
            elo_config.save_config(
                {
                    "gemini_api_key": "AIzaShouldNotLeak123456",
                    "permissions": "not-a-dict",
                }
            )
        self.assertEqual(os.environ.get("GEMINI_API_KEY"), "AIzaOriginalKey123456")

    def test_elo_doctor_does_not_call_nonexistent_load_config(self):
        src = (APP / "elo_doctor.py").read_text(encoding="utf-8")
        self.assertNotIn("elo_config.load_config(", src)

    def test_elo_conatus_load_state_merges_partial_metrics_without_calling_get_config(self):
        import elo_conatus
        import elo_config

        state_file = elo_conatus._conatus_path()
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text('{"metrics": {"tasks_completed": 77}, "history": "corrupt"}', encoding="utf-8")

        with patch.object(elo_config, "get_config", side_effect=AssertionError("não deve chamar get_config")):
            st = elo_conatus.load_state()

        self.assertEqual(st["metrics"]["tasks_completed"], 77)
        self.assertIn("errors_total", st["metrics"])
        self.assertIsInstance(st["history"], list)

    def test_elo_memory_synthesize_reads_nested_location_and_per_persona_compaction(self):
        import elo_memory

        self.assertTrue(hasattr(elo_memory, "_compacting_personas"))

        captured_prompt = {}
        fake_client = MagicMock()

        def fake_gen(**kwargs):
            captured_prompt["contents"] = kwargs.get("contents", "")
            return SimpleNamespace(text="# Resumo\nOk")

        fake_client.models.generate_content.side_effect = fake_gen
        fake_cfg = {
            "app_settings": {"user_name": "Dani", "agent_name": "Elo"},
            "location": {"city": "Curitiba", "state": "PR"},
        }
        with patch("elo_config.get_config", return_value=fake_cfg):
            summary = elo_memory._synthesize_memory(
                existing_summary="",
                turns_to_compact=[{"role": "user", "text": "Oi"}],
                client=fake_client,
                models_chain=["gemini-2.5-flash"],
            )
        self.assertIn("Resumo", summary)
        self.assertIn("Curitiba", captured_prompt["contents"])
        self.assertIn("PR", captured_prompt["contents"])

    def test_elo_music_get_active_track_returns_copy_under_lock(self):
        import elo_music

        fake_mp3 = Path(self.temp.name) / "musicas" / "song.mp3"
        fake_mp3.parent.mkdir(parents=True, exist_ok=True)
        fake_mp3.write_bytes(b"ID3")
        with patch.object(elo_music, "resolve_track_file", return_value=fake_mp3):
            elo_music.set_current_track({"id": "t1", "title": "Song", "filename": "song.mp3"}, playing=True)
            tr = elo_music.get_active_track()
            self.assertIsNotNone(tr)
            tr["title"] = "MUTATED"
            self.assertEqual(elo_music.get_active_track()["title"], "Song")

    def test_elo_diary_parse_handles_non_list_tags_and_missing_file(self):
        import elo_diary

        p = Path(self.temp.name) / "nota.md"
        p.write_text('---\ntitle: "Teste"\ntags: null\n---\nCorpo da nota\n', encoding="utf-8")
        parsed = elo_diary.parse_diary_file(p)
        self.assertEqual(parsed["tags"], [])
        self.assertIn("created_ts", parsed)

        missing = Path(self.temp.name) / "nao_existe.md"
        parsed_missing = elo_diary.parse_diary_file(missing)
        self.assertIn("created_ts", parsed_missing)
        self.assertIn("is_recent_24h", parsed_missing)

    def test_elo_spotify_cli_handles_null_items_and_dict_artists(self):
        import elo_spotify_cli

        with patch.object(elo_spotify_cli, "run_cli_command", return_value=(0, "ok", {"items": None})):
            self.assertEqual(elo_spotify_cli.list_user_playlists(), [])

        fake_search = {
            "tracks": [
                {
                    "name": "Faixa X",
                    "uri": "spotify:track:1",
                    "artists": [{"name": "Artista A"}, {"name": "Artista B"}],
                }
            ]
        }
        with patch.object(elo_spotify_cli, "run_cli_command", return_value=(0, "ok", fake_search)):
            items = elo_spotify_cli.search_catalog("Faixa X")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["artist"], "Artista A, Artista B")


if __name__ == "__main__":
    unittest.main()
