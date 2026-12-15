import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from isolated_env import isolated_env

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class ClockTests(unittest.TestCase):
    def test_device_clock_uses_brasilia_time(self):
        with tempfile.TemporaryDirectory() as data, isolated_env({'ELO_DATA_DIR': data}):
            saved = sys.modules.pop('elo_tools', None)
            def _restore():
                if saved is None:
                    sys.modules.pop('elo_tools', None)
                else:
                    sys.modules['elo_tools'] = saved
            self.addCleanup(_restore)
            tools = importlib.import_module('elo_tools')
            result = tools.get_current_time()
            self.assertIn('Brasília', result)
