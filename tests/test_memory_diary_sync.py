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


class MemoryDiarySyncTests(unittest.TestCase):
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
                content="Dani ama ouvir Blinding Lights no player enquanto programa.",
                category="preferencia",
                tags="música, local, favorita",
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

        with self.memory.persona_scope("jinx"):
            mem_jinx = self.memory.get_compacted_memory()
            # Preferências são compartilhadas: Jinx enxerga Blinding Lights
            self.assertIn("Blinding Lights", mem_jinx)
            # Memórias são estritamente isoladas: Jinx NÃO enxerga a memória pessoal do Elo
            self.assertNotIn("Rotina Criativa", mem_jinx)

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

        with self.memory.persona_scope("jinx"):
            not_found = self.memory.search_memory("coado forte")
            # Memória pessoal do Elo não é encontrada pela Jinx
            self.assertIn("Nenhum registro encontrado", not_found)

    def test_upsert_diary_entry_deduplicates_preferences(self):
        with self.memory.persona_scope("elo"):
            first = self.diary.upsert_diary_entry(
                title="Música Favorita: Starboy — The Weeknd",
                content="Curtida no player na sessão 1.",
                category="preferencia",
                tags="música, local",
                sync_key="local:track:7MXVkk9YMctZqd1Srtv4MB",
            )
            second = self.diary.upsert_diary_entry(
                title="Música Favorita: Starboy — The Weeknd",
                content="Curtida novamente no player com contexto atualizado.",
                category="preferencia",
                tags="música, local, favorita",
                sync_key="local:track:7MXVkk9YMctZqd1Srtv4MB",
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
            with self.memory.persona_scope("jinx"):
                for i in range(60):
                    self.memory.record_turn("user" if i % 2 == 0 else "assistant", f"Turno {i}: " + ("x" * 240))
                self.assertGreaterEqual(len(triggered), 1)
                self.assertLess(self.memory.calculate_active_context_chars(), 48_000)


if __name__ == "__main__":
    unittest.main()
