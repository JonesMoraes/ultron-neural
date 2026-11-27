import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class MemoryDiarySyncAndSpotifyLikeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

        import elo_memory
        import elo_diary
        self.memory = elo_memory
        self.diary = elo_diary

    def test_diary_preferences_and_memories_sync_into_active_memory_per_persona(self):
        with self.memory.persona_scope("elo"):
            self.diary.create_diary_entry(
                title="Música Favorita: Blinding Lights — The Weeknd",
                content="Dani ama ouvir Blinding Lights no Spotify enquanto programa.",
                category="preferencia",
                tags="música, spotify, favorita",
            )
            self.diary.create_diary_entry(
                title="Rotina Criativa",
                content="Dani prefere trabalhar à noite com luz ambiente suave.",
                category="memoria",
                tags="rotina, pessoal",
            )
            mem_elo = self.memory.get_compacted_memory()
            self.assertIn("DIÁRIO NEURAL SINCRONIZADO", mem_elo)
            self.assertIn("Blinding Lights", mem_elo)
            self.assertIn("Rotina Criativa", mem_elo)

        with self.memory.persona_scope("maya"):
            mem_maya = self.memory.get_compacted_memory()
            # Preferências são compartilhadas: Maya enxerga Blinding Lights
            self.assertIn("Blinding Lights", mem_maya)
            # Memórias são estritamente isoladas: Maya NÃO enxerga a memória pessoal do Elo
            self.assertNotIn("Rotina Criativa", mem_maya)

    def test_search_memory_finds_diary_notes_per_persona(self):
        with self.memory.persona_scope("elo"):
            self.diary.create_diary_entry(
                title="Café Especial",
                content="Dani prefere café coado forte sem açúcar pela manhã.",
                category="memoria",
                tags="café, pessoal",
            )
            # Limpa os turnos para provar que a busca vem do próprio Diário Neural
            self.memory._save_current_session_turns([])
            found = self.memory.search_memory("coado forte")
            self.assertIn("[Diário Neural", found)
            self.assertIn("Café Especial", found)

        with self.memory.persona_scope("maya"):
            not_found = self.memory.search_memory("coado forte")
            # Memória pessoal do Elo não é encontrada pela Maya
            self.assertIn("Nenhum registro encontrado", not_found)

    def test_upsert_diary_entry_deduplicates_preferences(self):
        with self.memory.persona_scope("elo"):
            first = self.diary.upsert_diary_entry(
                title="Música Favorita: Starboy — The Weeknd",
                content="Curtida no Spotify na sessão 1.",
                category="preferencia",
                tags="música, spotify",
                sync_key="spotify:track:7MXVkk9YMctZqd1Srtv4MB",
            )
            second = self.diary.upsert_diary_entry(
                title="Música Favorita: Starboy — The Weeknd",
                content="Curtida novamente no Spotify com contexto atualizado.",
                category="preferencia",
                tags="música, spotify, favorita",
                sync_key="spotify:track:7MXVkk9YMctZqd1Srtv4MB",
            )
            self.assertFalse(first.get("updated"))
            self.assertTrue(second.get("updated"))
            self.assertEqual(first["filename"], second["filename"])
            entries = self.diary.list_diary_entries()
            self.assertEqual(len(entries), 1)
            self.assertIn("#favorita", entries[0]["tags"])

    def test_compacted_summary_respects_hard_cap_and_turn_trigger(self):
        self.assertEqual(self.memory.COMPACTION_THRESHOLD_CHARS, 48_000)
        self.assertEqual(self.memory.COMPACTION_THRESHOLD_TOKENS, 12_600)
        self.assertEqual(self.memory.COMPACTION_MAX_TURNS, 60)
        self.assertEqual(self.memory.KEEP_RECENT_TURNS, 12)
        self.assertEqual(self.memory.MAX_COMPACTED_SUMMARY_CHARS, 10_000)

        with self.memory.persona_scope("elo"):
            huge_existing = "# Memória\n\n" + ("Fato antigo importante.\n" * 800)
            turns = [{"role": "user", "content": f"Mensagem {i} sobre o projeto Elo."} for i in range(20)]
            synthesized = self.memory._synthesize_memory(huge_existing, turns, client=None)
            self.assertLessEqual(len(synthesized), self.memory.MAX_COMPACTED_SUMMARY_CHARS)

        # Verifica gatilho por número de turnos (60 turnos médios) mesmo abaixo de 48k chars
        triggered = []
        with patch.object(self.memory, "auto_compact", side_effect=lambda: triggered.append(True)):
            with self.memory.persona_scope("maya"):
                for i in range(60):
                    self.memory.record_turn("user" if i % 2 == 0 else "assistant", f"Turno {i}: " + ("x" * 240))
                self.assertGreaterEqual(len(triggered), 1)
                self.assertLess(self.memory.calculate_active_context_chars(), 48_000)

    def test_favorite_current_music_syncs_diary_hud_and_supports_named_query(self):
        import elo_spotify_cli
        import elo_tools

        hud_events = []
        diary_events = []
        old_music_cb = elo_tools._on_music_hud
        old_diary_cb = elo_tools._on_diary_hud
        elo_tools._on_music_hud = lambda payload: hud_events.append(payload)
        elo_tools._on_diary_hud = lambda payload: diary_events.append(payload)
        self.addCleanup(setattr, elo_tools, "_on_music_hud", old_music_cb)
        self.addCleanup(setattr, elo_tools, "_on_diary_hud", old_diary_cb)

        with self.memory.persona_scope("elo"):
            # 1) Curtir música atual tocando no Spotify
            mock_np = {
                "title": "Back to Friends",
                "artist": "sombr",
                "description": "Back to Friends — sombr",
                "uri": "spotify:track:1111111111111111111111",
                "is_playing": True,
            }
            with (
                patch.object(elo_spotify_cli, "is_cli_available", return_value=True),
                patch.object(elo_spotify_cli, "get_now_playing", return_value=mock_np),
                patch.object(elo_spotify_cli, "like_track", return_value=(True, "")) as mock_like,
            ):
                res = elo_tools.favorite_current_music(action="like")
                self.assertIn("favoritada", res.lower())
                self.assertIn("Back to Friends", res)
                mock_like.assert_called_once_with("spotify:track:1111111111111111111111")

            self.assertTrue(any(e.get("action") == "like" and e.get("liked") is True for e in hud_events))
            self.assertTrue(any(e.get("type") == "diary_hud" for e in diary_events))
            # Deve estar sincronizada na memória contínua via Diário Neural!
            mem = self.memory.get_compacted_memory()
            self.assertIn("Back to Friends", mem)

            # Curtir a mesma música de novo não duplica nota no Diário
            with (
                patch.object(elo_spotify_cli, "is_cli_available", return_value=True),
                patch.object(elo_spotify_cli, "get_now_playing", return_value=mock_np),
                patch.object(elo_spotify_cli, "like_track", return_value=(True, "")),
            ):
                elo_tools.favorite_current_music(action="like")
            entries = self.diary.list_diary_entries()
            self.assertEqual(len(entries), 1)

            # 2) Curtir uma música específica por nome (query)
            mock_search = [{
                "title": "Numb",
                "artist": "Linkin Park",
                "uri": "spotify:track:2nLtzopw4rPReszdYBJU6h",
                "type": "track",
            }]
            with (
                patch.object(elo_spotify_cli, "is_cli_available", return_value=True),
                patch.object(elo_spotify_cli, "search_catalog", return_value=mock_search),
                patch.object(elo_spotify_cli, "like_track", return_value=(True, "")) as mock_like_q,
            ):
                res_q = elo_tools.favorite_current_music(action="like", query="Numb Linkin Park")
                self.assertIn("favoritada", res_q.lower())
                self.assertIn("Numb", res_q)
                mock_like_q.assert_called_once_with("spotify:track:2nLtzopw4rPReszdYBJU6h")

            entries_after = self.diary.list_diary_entries()
            self.assertEqual(len(entries_after), 2)

    def test_frontend_handles_like_and_unlike_music_hud_events(self):
        main_ts = (ROOT / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
        self.assertIn('act === "like" || act === "unlike"', main_ts)


if __name__ == "__main__":
    unittest.main()
