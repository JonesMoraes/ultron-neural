import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from mcp_runtime import MCPRuntime, repair_mcp_connection


class McpDiagnosticTests(unittest.TestCase):
    def test_invalid_remote_never_starts_transport(self):
        for url, mode in [('http://example.test/mcp', ''), ('https://example.test/mcp', 'oauth'),
                          ('https://example.test:invalid/mcp', ''), ('', 'oauth')]:
            server = {'id': 'second-brain', 'enabled': True, 'url': url, 'auth_mode': mode}
            runtime = MCPRuntime(lambda: [server])
            with self.subTest(url=url), patch.object(runtime, '_operation') as operation:
                self.assertEqual(runtime.call_tool('second-brain::read', {})['code'], 'invalid_endpoint')
                self.assertEqual(runtime.list_tools(), [])
                operation.assert_not_called()

    def test_repair_does_not_return_private_installer_output(self):
        server = {'id': 'fixture', 'enabled': True, 'command': 'missing-command-4721'}
        with patch('elo_config.get_runtime_mcp_servers', return_value=[server]), \
                patch('mcp_presets.repair_managed_launcher', side_effect=RuntimeError('private-output')):
            result = repair_mcp_connection('fixture')
            self.assertIn('repair_error', result)
            self.assertNotIn('private-output', str(result))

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

    def test_repair_replaces_missing_managed_launcher_only_after_successful_test(self):
        import elo_config
        import mcp_presets

        preset = mcp_presets._catalog_entry('everything-mcp')
        legacy_launcher = str(Path(tempfile.gettempdir()) / 'ultron-missing-runtime-4721' / 'npx.cmd')
        server = {
            'id': preset['id'], 'name': 'Custom name', 'enabled': True,
            'command': legacy_launcher, 'args': ['-y', f"{preset['package']}@{preset['version']}", '--custom'],
            'env': {'CUSTOM': 'vault-value'},
        }
        public = {**server, 'env': {'CUSTOM': '••••'}}
        with patch.object(elo_config, 'get_runtime_mcp_servers', return_value=[server]), \
                patch.object(elo_config, 'get_config', return_value={'mcp_servers': [public]}), \
                patch.object(mcp_presets, 'install_npm_package', return_value=Path(sys.executable)) as install, \
                patch.object(MCPRuntime, '_run', return_value=[{'name': 'test'}]) as probe, \
                patch.object(elo_config, 'save_config', side_effect=lambda updates, **kwargs: updates) as save:
            result = repair_mcp_connection(server['id'])

        self.assertTrue(result['repaired'])
        self.assertEqual(result['tool_count'], 1)
        install.assert_called_once()
        self.assertEqual(probe.call_args.args[0]['env'], {'CUSTOM': 'vault-value'})
        updated = save.call_args.args[0]['mcp_servers'][0]
        self.assertEqual(updated['args'], ['--custom'])
        self.assertEqual(save.call_args.kwargs['_verified_launcher'], (server['id'], updated['command'], updated['args']))
        self.assertEqual(updated['env'], {'CUSTOM': '••••'})
        self.assertEqual(updated['name'], 'Custom name')
        self.assertEqual(server['command'], legacy_launcher)

    def test_repair_keeps_custom_commands_and_failed_replacements_unsaved(self):
        import elo_config
        import mcp_presets

        preset = mcp_presets._catalog_entry('everything-mcp')
        server = {
            'id': preset['id'], 'enabled': True, 'command': 'missing-custom-mcp-4721',
            'args': ['--custom'], 'env': {},
        }
        with patch.object(elo_config, 'get_runtime_mcp_servers', return_value=[server]), \
                patch.object(mcp_presets, 'install_npm_package', return_value=Path(sys.executable)) as install, \
                patch.object(MCPRuntime, '_run', return_value={'ok': False, 'code': 'connection_failed'}), \
                patch.object(elo_config, 'save_config') as save:
            self.assertEqual(repair_mcp_connection(server['id'])['code'], 'command_missing')
            install.assert_not_called()

            server.update(command='missing-folder/npx.cmd',
                          args=['-y', f"{preset['package']}@{preset['version']}"])
            result = repair_mcp_connection(server['id'])
            self.assertEqual(result['code'], 'connection_failed')
            self.assertIn('também falhou', result['repair_error'])
            install.assert_called_once()
            save.assert_not_called()
