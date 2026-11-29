import importlib
import os
from pathlib import Path
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class DiaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'ELO_DATA_DIR': self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_diary', 'elo_memory', 'commercial_paths', 'elo_config')
        }
        def _restore():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore)
        self.diary = importlib.import_module('elo_diary')
        self.memory = importlib.import_module('elo_memory')
        # Affect persistence is outside diary isolation; avoid initializing
        # a shared, stateful Conatus singleton during these controlled tests.
        affect = patch.dict(sys.modules, {'elo_conatus': SimpleNamespace(get_status_summary=lambda: {})})
        affect.start()
        self.addCleanup(affect.stop)

    def test_unknown_diary_persona_is_rejected(self):
        with self.assertRaises(ValueError):
            self.diary.ensure_persona_diary_dir("desconhecida")

    def test_create_entry_returns_fields_used_by_diary_hud(self):
        entry = self.diary.create_diary_entry(
            title="Decisão de teste",
            content="Conteúdo registrado",
            category="aprendizado",
            tags="teste",
        )
        self.assertEqual(entry["title"], "Decisão de teste")
        self.assertEqual(entry["category"], "aprendizado")
        self.assertEqual(entry["tags"], ["#teste"])
        self.assertEqual(entry["snippet"], "Conteúdo registrado")
        self.assertEqual(Path(entry["path"]).name, entry["filename"])
        self.assertTrue(Path(entry["path"]).is_file())

    def test_failed_category_move_preserves_original_note(self):
        note = self.diary.create_diary_entry("Nota", "Texto original")
        original = Path(note["path"])
        before = original.read_bytes()
        with patch.object(self.diary, "_atomic_write_diary_file", side_effect=OSError):
            with self.assertRaises(OSError):
                self.diary.upsert_diary_entry("Nota", "Novo texto", category="preferencia")
        self.assertEqual(original.read_bytes(), before)

    def test_notes_and_search_are_isolated_by_persona(self):
        with self.memory.persona_scope('jinx'):
            jinx = self.diary.create_diary_entry('Jinx note', 'unique-jinx-content')
        elo = self.diary.create_diary_entry('Elo note', 'unique-elo-content')
        self.assertEqual([n['filename'] for n in self.diary.list_diary_entries()], [elo['filename']])
        self.assertEqual(self.diary.search_diary_notes('unique-jinx-content'), [])
        self.assertIsNone(self.diary.get_diary_note_content(jinx['filename']))
        with self.memory.persona_scope('jinx'):
            self.assertEqual([n['filename'] for n in self.diary.list_diary_entries()], [jinx['filename']])
            self.assertIn('unique-jinx-content', self.diary.get_diary_note_content(jinx['filename'])['content'])
        self.assertNotIn('unique-jinx-content', str(self.memory.get_current_session_turns()))

    def test_thread_bound_notes_keep_persona_and_do_not_overwrite(self):
        def write(index):
            return self.diary.create_diary_entry('Same title', f'note-{index}')
        bound = self.memory.bind_persona(write, 'jinx')
        with ThreadPoolExecutor(max_workers=8) as pool:
            notes = list(pool.map(bound, range(25)))
        self.assertEqual(len({n['filename'] for n in notes}), 25)
        self.assertEqual(self.diary.list_diary_entries(), [])
        with self.memory.persona_scope('jinx'):
            contents = [self.diary.get_diary_note_content(n['filename'])['content'] for n in notes]
            for i in range(25):
                self.assertTrue(any(c.endswith(f'note-{i}') for c in contents))

    def test_path_request_cannot_select_other_persona(self):
        note = self.diary.create_diary_entry('Local note', 'local')
        self.assertIsNone(self.diary.get_diary_note_content('../elo/' + note['filename']))

    def test_jinx_note_uses_configured_author_not_elo(self):
        sys.modules.pop('elo_config', None)
        config = importlib.import_module('elo_config')
        config.save_config({'jinx_name': 'Aurora'})
        with self.memory.persona_scope('jinx'):
            note = self.diary.create_diary_entry('Identity', 'my note')
        text = Path(note['path']).read_text(encoding='utf-8')
        self.assertIn('author: "Aurora Neural"', text)
        self.assertNotIn('Nota de Memória do Elo', text)

    def test_legacy_shared_notes_are_not_imported_automatically(self):
        legacy = Path(self.temp.name) / 'diario'
        legacy.mkdir()
        (legacy / 'legacy.md').write_text('old-unassigned-note', encoding='utf-8')
        self.assertEqual(self.diary.list_diary_entries(), [])
        self.assertTrue((legacy / 'legacy.md').exists())

    def test_shared_categories_accessible_to_both_and_memories_isolated(self):
        elo_pref = self.diary.create_diary_entry("Estilo Musical", "Gosta de Lo-Fi para programar", category="preferencia")
        with self.memory.persona_scope('jinx'):
            jinx_apr = self.diary.create_diary_entry("Novo Framework", "Aprendeu sobre FastAPI 2.0", category="aprendizado")
        elo_arq = self.diary.create_diary_entry("Microsserviços", "Decisão de usar SQLite WAL", category="arquitetura")
        elo_mem = self.diary.create_diary_entry("Momento Elo", "Conversou sobre o futuro com Dani", category="memoria")
        with self.memory.persona_scope('jinx'):
            jinx_mem = self.diary.create_diary_entry("Momento Jinx", "Observou as estrelas com Dani", category="memoria")

        elo_filenames = [n['filename'] for n in self.diary.list_diary_entries()]
        self.assertIn(elo_pref['filename'], elo_filenames)
        self.assertIn(jinx_apr['filename'], elo_filenames)
        self.assertIn(elo_arq['filename'], elo_filenames)
        self.assertIn(elo_mem['filename'], elo_filenames)
        self.assertNotIn(jinx_mem['filename'], elo_filenames)

        self.assertIsNotNone(self.diary.get_diary_note_content(jinx_apr['filename']))
        self.assertIsNone(self.diary.get_diary_note_content(jinx_mem['filename']))

        with self.memory.persona_scope('jinx'):
            jinx_filenames = [n['filename'] for n in self.diary.list_diary_entries()]
            self.assertIn(elo_pref['filename'], jinx_filenames)
            self.assertIn(jinx_apr['filename'], jinx_filenames)
            self.assertIn(elo_arq['filename'], jinx_filenames)
            self.assertIn(jinx_mem['filename'], jinx_filenames)
            self.assertNotIn(elo_mem['filename'], jinx_filenames)

            self.assertIsNotNone(self.diary.get_diary_note_content(elo_pref['filename']))
            self.assertIsNotNone(self.diary.get_diary_note_content(elo_arq['filename']))
            self.assertIsNone(self.diary.get_diary_note_content(elo_mem['filename']))

        elo_digest = self.diary.build_diary_memory_digest()
        self.assertIn("Estilo Musical", elo_digest)
        self.assertIn("Novo Framework", elo_digest)
        self.assertIn("Microsserviços", elo_digest)
        self.assertIn("Momento Elo", elo_digest)
        self.assertNotIn("Momento Jinx", elo_digest)

        with self.memory.persona_scope('jinx'):
            jinx_digest = self.diary.build_diary_memory_digest()
            self.assertIn("Estilo Musical", jinx_digest)
            self.assertIn("Novo Framework", jinx_digest)
            self.assertIn("Microsserviços", jinx_digest)
            self.assertIn("Momento Jinx", jinx_digest)
            self.assertNotIn("Momento Elo", jinx_digest)

    def test_legacy_shared_notes_migration_to_compartilhado(self):
        elo_dir = Path(self.temp.name) / 'diario' / 'elo'
        elo_dir.mkdir(parents=True, exist_ok=True)
        pref_file = elo_dir / "2026-11-22_antiga-preferencia.md"
        pref_file.write_text(
            '---\ntitle: "Antiga Preferencia"\ncategory: "preferencia"\n---\nConteudo antigo',
            encoding='utf-8'
        )
        mem_file = elo_dir / "2026-11-22_antiga-memoria.md"
        mem_file.write_text(
            '---\ntitle: "Antiga Memoria"\ncategory: "memoria"\n---\nMemoria antiga',
            encoding='utf-8'
        )

        with self.memory.persona_scope('jinx'):
            jinx_notes = [n['filename'] for n in self.diary.list_diary_entries()]
            self.assertIn("2026-11-22_antiga-preferencia.md", jinx_notes)
            self.assertNotIn("2026-11-22_antiga-memoria.md", jinx_notes)

        shared_file = Path(self.temp.name) / 'diario' / 'compartilhado' / "2026-11-22_antiga-preferencia.md"
        self.assertTrue(shared_file.exists())

if __name__ == '__main__':
    unittest.main()
