import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import elo_tools


class FileActionGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ultron-file-guard-')
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.guard = sys.modules.get('elo_file_guard')
        if self.guard is not None:
            self.guard.reset_state_for_tests(self.root / 'history.json')

    def _guard(self):
        if self.guard is None:
            import elo_file_guard
            self.guard = elo_file_guard
        return self.guard

    def _resolve(self, path):
        return Path(path).resolve()

    def test_delete_waits_for_user_approval_and_cancel_keeps_the_file(self):
        target = self.root / 'relatorio.txt'
        target.write_text('preservar', encoding='utf-8')
        with patch.object(elo_tools, 'resolve_system_path', side_effect=self._resolve), \
             patch.object(elo_tools, '_is_protected_directory', return_value=False):
            result = elo_tools.delete_file_or_folder(str(target))

        self.assertTrue(target.exists(), 'pedir confirmação não pode apagar o arquivo')
        guard = self._guard()
        self.assertIsNotNone(guard.get_pending_plan())
        cancelled = guard.cancel_file_action_plan()
        self.assertTrue(cancelled['ok'])
        self.assertEqual(target.read_text(encoding='utf-8'), 'preservar')
        self.assertIn('confirma', result.lower())

    def test_approved_delete_is_reversible_with_undo(self):
        target = self.root / 'nota.txt'
        target.write_text('conteúdo', encoding='utf-8')
        with patch.object(elo_tools, 'resolve_system_path', side_effect=self._resolve), \
             patch.object(elo_tools, '_is_protected_directory', return_value=False):
            elo_tools.delete_file_or_folder(str(target))

        self.assertTrue(target.exists())
        guard = self._guard()
        plan = guard.get_pending_plan()
        approved = guard.approve_file_action_plan(plan['id'])
        self.assertTrue(approved['ok'])
        self.assertFalse(target.exists())
        record = approved['history'][0]
        self.assertNotIn('quarantine_path', record)
        recent = guard.get_recent_history()
        self.assertEqual(recent[0]['id'], record['id'])
        self.assertNotIn('source', recent[0])
        undone = guard.undo_file_operation(record['id'])
        self.assertTrue(undone['ok'])
        self.assertEqual(target.read_text(encoding='utf-8'), 'conteúdo')

    def test_move_waits_for_approval_and_undo_restores_the_source(self):
        source = self.root / 'rascunho.txt'
        destination = self.root / 'final.txt'
        source.write_text('original', encoding='utf-8')
        with patch.object(elo_tools, 'resolve_system_path', side_effect=self._resolve), \
             patch.object(elo_tools, '_is_protected_directory', return_value=False):
            elo_tools.move_or_rename(str(source), str(destination))

        self.assertTrue(source.exists())
        self.assertFalse(destination.exists())
        guard = self._guard()
        plan = guard.get_pending_plan()
        result = guard.approve_file_action_plan(plan['id'])
        self.assertTrue(result['ok'])
        self.assertEqual(destination.read_text(encoding='utf-8'), 'original')
        self.assertTrue(guard.undo_file_operation(result['history'][0]['id'])['ok'])
        self.assertEqual(source.read_text(encoding='utf-8'), 'original')

    def test_overwrite_plan_preserves_the_previous_destination_for_undo(self):
        source = self.root / 'novo.txt'
        destination = self.root / 'atual.txt'
        source.write_text('novo', encoding='utf-8')
        destination.write_text('anterior', encoding='utf-8')
        with patch.object(elo_tools, 'resolve_system_path', side_effect=self._resolve), \
             patch.object(elo_tools, '_is_protected_directory', return_value=False):
            elo_tools.move_or_rename(str(source), str(destination), overwrite=True)

        self.assertEqual(source.read_text(encoding='utf-8'), 'novo')
        self.assertEqual(destination.read_text(encoding='utf-8'), 'anterior')
        guard = self._guard()
        plan = guard.get_pending_plan()
        result = guard.approve_file_action_plan(plan['id'])
        self.assertTrue(result['ok'])
        self.assertEqual(destination.read_text(encoding='utf-8'), 'novo')
        self.assertTrue(guard.undo_file_operation(result['history'][0]['id'])['ok'])
        self.assertEqual(source.read_text(encoding='utf-8'), 'novo')
        self.assertEqual(destination.read_text(encoding='utf-8'), 'anterior')

    def test_failed_history_write_rolls_back_and_keeps_plan_pending(self):
        target = self.root / 'keep.txt'
        target.write_text('safe', encoding='utf-8')
        guard = self._guard()
        guard.queue_file_operations([{'action': 'delete', 'source': str(target)}])
        plan = guard.get_pending_plan()
        with patch.object(guard, '_save_history', side_effect=OSError('disco indisponível')):
            result = guard.approve_file_action_plan(plan['id'])
        self.assertFalse(result['ok'])
        self.assertTrue(target.exists())
        self.assertEqual(guard.get_pending_plan()['id'], plan['id'])

    def test_copy_refuses_to_overwrite_existing_destination(self):
        source, destination = self.root / 'source.txt', self.root / 'destination.txt'
        source.write_text('novo', encoding='utf-8')
        destination.write_text('preservar', encoding='utf-8')
        with patch.object(elo_tools, 'resolve_system_path', side_effect=self._resolve):
            result = elo_tools.copy_file_or_folder(str(source), str(destination))
        self.assertIn('já existe', result)
        self.assertEqual(destination.read_text(encoding='utf-8'), 'preservar')

    def test_terminal_and_python_shortcuts_for_deletion_are_blocked(self):
        shell = self._guard().inspect_shell_command('Remove-Item -Recurse C:\\temp\\data')
        python = self._guard().inspect_python_code('from pathlib import Path\nPath("x").unlink()')
        self.assertIsNotNone(shell)
        self.assertIsNotNone(python)
        self.assertIsNone(self._guard().inspect_shell_command('Get-ChildItem C:\\temp'))
        self.assertIsNone(self._guard().inspect_python_code('print("hello")'))


if __name__ == '__main__':
    unittest.main()
