import sys
import tempfile
import unittest
from pathlib import Path

from mcp_runtime import MCPRuntime


class McpDiagnosticTests(unittest.TestCase):
    def test_distinguishes_missing_command_and_failed_process(self):
        selected = {'id':'fixture','enabled':True}
        runtime = MCPRuntime(lambda:[selected],timeout=3)
        selected['command'] = 'ultron-diagnostic-definitely-missing-362'
        self.assertEqual(runtime.test_connection('fixture')['code'],'command_missing')
        selected['command'] = sys.executable
        selected['args'] = ['-c','raise SystemExit(1)']
        self.assertEqual(runtime.test_connection('fixture')['code'],'connection_failed')

    def test_distinguishes_timeout(self):
        selected = {'id':'fixture','enabled':True,'command':sys.executable,
                    'args':['-c','import time; time.sleep(10)']}
        runtime = MCPRuntime(lambda:[selected],timeout=1)
        self.assertEqual(runtime.test_connection('fixture')['code'],'timeout')
