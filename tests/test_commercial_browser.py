"""Sessão do bridge isolada, sem abrir navegador ou chamar a OpenAI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')

class BrowserTests(unittest.TestCase):
    @unittest.skipUnless(NODE, 'Node.js necessário')
    def test_bridge_session_is_outside_installation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            installation = root / 'instalação com espaços'
            installation.mkdir()
            module = installation / 'session.mjs'
            shutil.copyfile(ROOT / 'tools/browser-agent/src/session.mjs', module)
            data = root / 'dados'
            code = f"import {{loadSession}} from {json.dumps(module.as_uri())}; loadSession();"
            result = subprocess.run([NODE, '--input-type=module', '-e', code],
                                    env={**os.environ, 'ELO_DATA_DIR':str(data)},
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((data / 'browser-session.json').is_file())
            self.assertFalse((root / '.session.json').exists())
            self.assertFalse((installation / '.session.json').exists())

    def test_extension_and_host_files_exist(self):
        bridge = ROOT / 'tools/browser-agent'
        self.assertTrue((bridge / 'mcp-server.mjs').exists())
        self.assertTrue((bridge / 'src').is_dir())

if __name__ == '__main__':
    unittest.main()
