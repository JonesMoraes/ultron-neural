import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class ConatusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'ELO_DATA_DIR':self.temp.name})
        env.start();self.addCleanup(env.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_conatus', 'elo_memory', 'elo_config', 'commercial_paths')
        }
        def _restore():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore)
        self.memory=importlib.import_module('elo_memory')
        self.conatus=importlib.import_module('elo_conatus')

    def test_jinx_feedback_does_not_change_elo_affect_or_history(self):
        original=self.conatus.load_state()
        with self.memory.persona_scope('jinx'):
            self.conatus.record_scold('jinx-private-feedback')
            self.assertEqual(self.conatus.get_status_summary()['emotion'],'envergonhada')
        self.assertEqual(self.conatus.load_state(),original)
        with self.memory.persona_scope('jinx'):
            self.assertIn('jinx-private-feedback',json.dumps(self.conatus.load_state()))
        self.assertNotIn('jinx-private-feedback',json.dumps(self.conatus.load_state()))

    def test_configured_persona_name_is_used_in_state_and_hud(self):
        import elo_config
        elo_config.save_config({'agent_name':'Orion','jinx_name':'Aurora'})
        with self.memory.persona_scope('jinx'):
            self.assertEqual(self.conatus.load_state()['agent'],'Aurora')
            self.assertEqual(self.conatus.get_status_summary()['agent'],'Aurora')
        self.assertEqual(self.conatus.get_status_summary()['agent'],'Orion')

    def test_parallel_worker_feedback_is_not_lost_or_mixed(self):
        initial=self.conatus.load_state()['metrics']['praises_received']
        with self.memory.persona_scope('jinx'):
            worker=self.memory.bind_persona(self.conatus.record_praise, 'jinx')
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(worker, ['jinx-'+str(i) for i in range(25)]))
        with self.memory.persona_scope('jinx'):
            state=self.conatus.load_state()
            self.assertEqual(state['metrics']['praises_received'],initial+25)
            self.assertEqual(len([e for e in state['history'] if e['text'].startswith('jinx-')]),25)
        self.assertEqual(self.conatus.load_state()['metrics']['praises_received'],initial)

    def test_legacy_unassigned_state_is_preserved_and_not_inherited(self):
        old=Path(self.temp.name)/'elo_conatus.json'
        old.write_text('{"score":20,"history":[{"text":"legacy-private"}]}',encoding='utf8')
        before=old.read_bytes()
        self.assertNotIn('legacy-private',json.dumps(self.conatus.load_state()))
        self.assertEqual(old.read_bytes(),before)

if __name__ == '__main__':
    unittest.main()
