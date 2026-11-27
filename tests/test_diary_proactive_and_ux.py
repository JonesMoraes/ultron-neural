import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class DiaryProactiveAndUxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="elo-diary-ux-")
        test_env = {"ELO_DATA_DIR": self.temp.name}
        if os.name == "nt" and os.environ.get("SYSTEMROOT"):
            test_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ("elo_diary", "elo_memory", "elo_config", "commercial_paths", "chatbot_gemini_text")
        }
        import elo_diary

        self.diary = elo_diary

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_humanize_conatus_affect_translates_latin_terms_to_portuguese(self):
        self.assertEqual(self.diary.humanize_conatus_affect("Acquiescentia in Se Ipso"), "Sintonia Plena")
        self.assertEqual(self.diary.humanize_conatus_affect("Laetitia Radiante"), "Alegria Radiante")
        self.assertEqual(self.diary.humanize_conatus_affect("Serenitas"), "Em Harmonia")
        self.assertEqual(self.diary.humanize_conatus_affect("Custodia / Sentinela"), "Proteção")
        self.assertEqual(self.diary.humanize_conatus_affect("Fortitudo / Determinação"), "Determinação")
        self.assertNotIn("Acquiescentia", self.diary.humanize_conatus_affect("Acquiescentia in Se Ipso"))

    def test_create_diary_entry_normalizes_category_and_produces_clean_snippet_and_24h_flag(self):
        entry = self.diary.create_diary_entry(
            title="Preferência: Playlist Favorita",
            content="Dani ama ouvir a playlist Top 50 Estados Unidos enquanto trabalha.",
            category="preferências",
            tags="música, playlist, favorita",
        )
        self.assertEqual(entry["category"], "preferencia")
        self.assertTrue(entry["is_recent_24h"])
        self.assertIsInstance(entry["created_ts"], (int, float))
        self.assertNotIn("Acquiescentia", entry["affect"])
        self.assertNotIn("Laetitia", entry["affect"])

        # Re-read from disk via list_diary_entries to verify parse_diary_file produces clean snippet
        listed = self.diary.list_diary_entries()
        self.assertEqual(len(listed), 1)
        item = listed[0]
        self.assertEqual(item["category"], "preferencia")
        self.assertTrue(item["is_recent_24h"])
        self.assertTrue(item["snippet"].startswith("Dani ama ouvir"), item["snippet"])
        self.assertNotIn("Nota de Memória", item["snippet"])
        self.assertNotIn("Registrado em", item["snippet"])

    def test_parse_legacy_latin_diary_note_cleans_snippet_translates_affect_and_checks_24h_expiry(self):
        ddir = self.diary.ensure_diary_dir()
        old_dt = datetime.datetime.now() - datetime.timedelta(hours=26)
        old_str = old_dt.strftime("%Y-%m-%d %H:%M:%S")
        legacy_md = (
            "---\n"
            'title: "Preferência: Playlist Favorita"\n'
            f'date: "{old_str}"\n'
            'category: "preferencia"\n'
            'tags: ["#música", "#playlist"]\n'
            'affect: "Acquiescentia in Se Ipso"\n'
            "conatus_score: 100\n"
            'sentiment_word: "SUCESSO"\n'
            "---\n\n"
            "# Preferência: Playlist Favorita\n\n"
            f"> **Nota de Memória de Elo**: Registrado em {old_str} com afeto em *Acquiescentia in Se Ipso* (SUCESSO).\n\n"
            "A playlist favorita do Dani no Spotify é a Top 50 Estados Unidos.\n"
        )
        legacy_file = ddir / "2026-11-17_preferencia-playlist.md"
        legacy_file.write_text(legacy_md, encoding="utf-8")

        parsed = self.diary.parse_diary_file(legacy_file)
        self.assertEqual(parsed["affect"], "Sintonia Plena")
        self.assertFalse(parsed["is_recent_24h"], "Nota com 26 horas não deve mais marcar is_recent_24h=True")
        self.assertEqual(
            parsed["snippet"],
            "A playlist favorita do Dani no Spotify é a Top 50 Estados Unidos.",
        )

    def test_system_prompt_instructs_proactive_preference_and_memory_diary_recording(self):
        import chatbot_gemini_text

        for persona in ("elo", "maya"):
            prompt = chatbot_gemini_text.load_system_prompt(persona)
            self.assertIn("DIÁRIO NEURAL PROATIVO", prompt)
            self.assertIn("record_diary_entry", prompt)
            self.assertIn("preferencia", prompt)


if __name__ == "__main__":
    unittest.main()
