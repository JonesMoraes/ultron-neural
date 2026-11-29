import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {'ELO_DATA_DIR': str(Path(self.temp.name) / 'data')})
        self.env.start()
        self.addCleanup(self.env.stop)
        import elo_config
        self.config = elo_config
        self.root = Path(self.temp.name) / 'workspace'
        self.root.mkdir()
        self.config.save_config({'permissions': {'files': True}, 'allowed_paths': [str(self.root)]})
        import elo_checkpoints
        self.checkpoints = elo_checkpoints

    def test_write_file_creates_checkpoint_before_mutation(self):
        import elo_tools
        target = self.root / 'created-by-tool.txt'
        result = elo_tools.write_file(str(target), 'first')
        self.assertTrue(result.startswith('Sucesso:'), result)
        first_checkpoint = self.checkpoints.list_checkpoints()[0]['id']
        self.assertEqual(target.read_text(encoding='utf-8'), 'first')
        self.checkpoints.rollback_checkpoint(first_checkpoint)
        self.assertFalse(target.exists())

    def test_restore_existing_file_and_created_file_state(self):
        file = self.root / 'existing.txt'
        file.write_text('before', encoding='utf-8')
        created = self.root / 'later.txt'
        checkpoint_id = self.checkpoints.create_checkpoint([str(file), str(created)], 'pre-write')
        file.write_text('after', encoding='utf-8')
        created.write_text('new', encoding='utf-8')
        result = self.checkpoints.rollback_checkpoint(checkpoint_id)
        self.assertEqual(file.read_text(encoding='utf-8'), 'before')
        self.assertFalse(created.exists())
        self.assertIn('2 arquivo', result)

    def test_history_is_capped_at_50(self):
        file = self.root / 'counter.txt'
        for number in range(52):
            file.write_text(str(number), encoding='utf-8')
            self.checkpoints.create_checkpoint([str(file)], f'checkpoint-{number}')
        self.assertEqual(len(self.checkpoints.list_checkpoints(100)), 50)

    def test_rollback_rejects_unlisted_checkpoint(self):
        with self.assertRaises(ValueError):
            self.checkpoints.rollback_checkpoint('unknown')

    def test_path_outside_allowlist_is_rejected(self):
        outside = Path(self.temp.name) / 'outside.txt'
        outside.write_text('private', encoding='utf-8')
        with self.assertRaises(PermissionError):
            self.checkpoints.create_checkpoint([str(outside)])


if __name__ == '__main__':
    unittest.main()
