import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from mcp_runtime import MCPRuntime


class McpDiagnosticTests(unittest.TestCase):
    def test_classifies_dependency_install_and_module_errors_without_showing_logs(self):
        cache = MCPRuntime._connection_error("npm error enoent Could not read package.json: C:\\private\\token")
        module = MCPRuntime._connection_error("Error [ERR_MODULE_NOT_FOUND]: Cannot find package")
        self.assertEqual(cache['code'], 'dependency_install_failed')
        self.assertEqual(module['code'], 'dependency_missing')
        self.assertNotIn('private', cache['error'])

    def test_reports_missing_preset_credentials_before_starting_server(self):
        selected = {'id':'notion-mcp','enabled':True,'command':'node','args':[],'env':{}}
        runtime = MCPRuntime(lambda:[selected],timeout=3)
        with patch.object(runtime, '_run', side_effect=AssertionError('must not start')):
            result = runtime.test_connection('notion-mcp')
        self.assertEqual(result['code'], 'credentials_missing')
        self.assertEqual(result['missing_credentials'], ['NOTION_TOKEN'])

    def test_doctor_accepts_remote_http_mcp_without_local_command(self):
        import elo_doctor
        with patch.object(elo_doctor.elo_config, 'get_config', return_value={'mcp_servers': [
            {'id':'docs','name':'Docs','enabled':True,'url':'https://example.com/mcp','command':''}
        ]}):
            result = elo_doctor._check_mcp_servers()
        self.assertEqual(result['status'], 'ok')
        self.assertIn('1 servidor(es)', result['detail'])

    def test_doctor_warns_when_marketplace_credentials_are_missing(self):
        import elo_doctor
        with patch.object(elo_doctor.elo_config, 'get_config', return_value={'mcp_servers': [
            {'id':'notion-mcp','name':'Notion','enabled':True,'command':'npx','args':[],'env':{}}
        ]}):
            result = elo_doctor._check_mcp_servers()
        self.assertEqual(result['status'], 'warning')
        self.assertIn('NOTION_TOKEN', result['detail'])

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
