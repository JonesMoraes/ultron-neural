import asyncio
from concurrent.futures import ThreadPoolExecutor
import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from isolated_env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = isolated_env({'ELO_DATA_DIR': self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_memory', 'commercial_paths')
        }
        def _restore():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore)
        self.memory = importlib.import_module('elo_memory')

    def test_turn_resolves_data_directory_once_and_releases_it_on_error(self):
        with patch.object(self.memory, 'get_data_dir', wraps=self.memory.get_data_dir) as resolve:
            self.memory.record_turn('user', 'primeiro')
            resolve.assert_called_once_with()
        with patch.object(self.memory, '_save_current_session_turns', side_effect=OSError('test')):
            with self.assertRaises(OSError):
                self.memory.record_turn('user', 'falha')
        with tempfile.TemporaryDirectory() as other, patch.dict(os.environ, {'ELO_DATA_DIR': other}):
            self.assertEqual(self.memory.get_current_session_turns(), [])
            self.memory.record_turn('user', 'outro')
        self.assertEqual([t['content'] for t in self.memory.get_current_session_turns()], ['primeiro'])

    def test_personas_keep_distinct_persistent_turns(self):
        for persona in ('elo', 'jinx'):
            with self.memory.persona_scope(persona):
                self.memory.record_turn('user', 'privado-' + persona)
        self.memory = importlib.reload(self.memory)
        for persona in ('elo', 'jinx'):
            with self.memory.persona_scope(persona):
                turns = self.memory.get_current_session_turns()
                self.assertEqual([t['content'] for t in turns], ['privado-' + persona])
                self.assertEqual(self.memory._load_stats()['total_turns_recorded'], 1)

    def test_archives_summary_and_search_do_not_leak(self):
        with self.memory.persona_scope('jinx'):
            for i in range(3):
                self.memory.record_turn('user', 'segredo-jinx-' + str(i))
            result = self.memory.compact_session(keep_recent=1)
            self.assertTrue(result['compacted'])
            self.assertIn('segredo-jinx', self.memory.search_memory('segredo-jinx'))
            self.assertIn('segredo-jinx', self.memory.get_compacted_memory())
        with self.memory.persona_scope('elo'):
            self.assertNotIn('segredo-jinx', self.memory.get_compacted_memory())
            self.assertNotIn('Registros encontrados', self.memory.search_memory('segredo-jinx'))
            self.assertEqual(self.memory._load_stats()['total_compactions'], 0)

    def test_scope_restores_after_exception_and_rejects_path_traversal(self):
        with self.assertRaises(RuntimeError):
            with self.memory.persona_scope('jinx'):
                raise RuntimeError('teste')
        self.memory.record_turn('user', 'elo-default')
        with self.memory.persona_scope('jinx'):
            self.assertEqual(self.memory.get_current_session_turns(), [])
        for invalid in ('../private', '', 'JINX', None):
            with self.assertRaises(ValueError):
                with self.memory.persona_scope(invalid):
                    pass

    def test_interleaved_async_tasks_keep_their_persona(self):
        async def worker(persona):
            with self.memory.persona_scope(persona):
                await asyncio.sleep(0)
                await asyncio.to_thread(self.memory.record_turn, 'user', persona)
                await asyncio.sleep(0)
                return self.memory.get_current_session_turns()[0]['content']
        async def run():
            return await asyncio.gather(worker('elo'), worker('jinx'))
        self.assertEqual(asyncio.run(run()), ['elo', 'jinx'])

    def test_session_retries_temporary_file_lock_and_reports_persistent_failure(self):
        self.memory.record_turn('user', 'first')
        replace = os.replace
        blocked = True

        def locked_once(src, dst):
            nonlocal blocked
            if blocked and Path(dst).name == 'current_session.json':
                blocked = False
                raise PermissionError('busy')
            replace(src, dst)

        with patch.object(os, 'replace', side_effect=locked_once):
            self.memory.record_turn('user', 'second')
        self.assertEqual([t['content'] for t in self.memory.get_current_session_turns()], ['first', 'second'])
        with patch.object(os, 'replace', side_effect=PermissionError('busy')):
            with self.assertRaises(PermissionError):
                self.memory.record_turn('user', 'third')
        self.assertEqual(len(self.memory.get_current_session_turns()), 2)
        self.assertEqual(self.memory._load_stats()['total_turns_recorded'], 2)

    def test_failed_read_does_not_reset_the_session(self):
        self.memory.record_turn('user', 'first')
        with patch('builtins.open', side_effect=PermissionError('busy')):
            with self.assertRaises(PermissionError):
                self.memory.record_turn('user', 'second')
        self.assertEqual([t['content'] for t in self.memory.get_current_session_turns()], ['first'])

    def test_parallel_writers_do_not_lose_turns(self):
        def worker(i):
            with self.memory.persona_scope('jinx'):
                self.memory.record_turn('user', str(i))
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(worker, range(40)))
        with self.memory.persona_scope('jinx'):
            turns = self.memory.get_current_session_turns()
            self.assertEqual(len(turns), 40)
            self.assertEqual(len({t['content'] for t in turns}), 40)
            self.assertEqual(self.memory._load_stats()['total_turns_recorded'], 40)

    def test_auto_compaction_triggers_at_balanced_threshold_and_resolves_tuple_key(self):
        self.assertEqual(self.memory.COMPACTION_THRESHOLD_CHARS, 48_000)
        self.assertEqual(self.memory.COMPACTION_THRESHOLD_TOKENS, 12_600)
        triggered = []
        with patch.object(self.memory, 'auto_compact', side_effect=lambda: triggered.append(True)):
            with self.memory.persona_scope('elo'):
                self.memory.record_turn('user', 'a' * 24_000)
                self.assertEqual(len(triggered), 0)
                self.memory.record_turn('assistant', 'b' * 24_050)
                self.assertEqual(len(triggered), 1)
                self.assertGreaterEqual(self.memory.calculate_active_context_chars(), 48_000)

        fake_cfg = unittest.mock.MagicMock()
        fake_cfg.get_active_api_key.return_value = ('key-1', 'AIzaTupleSecretKey')
        with patch.dict(sys.modules, {'elo_config': fake_cfg}):
            self.assertEqual(self.memory._resolve_active_gemini_key(), 'AIzaTupleSecretKey')


if __name__ == '__main__':
    unittest.main()
