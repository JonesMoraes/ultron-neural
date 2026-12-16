import unittest
from unittest.mock import patch

import mcp_runtime
from mcp_runtime import MCPRuntime, repair_mcp_connection


class RemoteMcpDiagnosisTests(unittest.TestCase):
    def test_http_401_is_reported_as_authentication_not_unreachable(self):
        server = {'id': 'remote', 'url': 'https://example.test/mcp', 'env': {}}
        with patch.object(mcp_runtime, 'probe_remote_endpoint', return_value=401):
            result = MCPRuntime._classify_remote_failure(server)
        self.assertEqual(result['code'], 'authentication_failed')
        self.assertIn('exige login', result['error'])

    def test_saved_token_rejected_asks_to_update_credential(self):
        server = {'id': 'remote', 'url': 'https://example.test/mcp',
                  'auth_header_env': 'TOKEN', 'env': {'TOKEN': 'secret-value'}}
        with patch.object(mcp_runtime, 'probe_remote_endpoint', return_value=403):
            result = MCPRuntime._classify_remote_failure(server)
        self.assertEqual(result['code'], 'authentication_failed')
        self.assertNotIn('secret-value', str(result))

    def test_not_found_and_network_failures_are_distinguished(self):
        server = {'id': 'remote', 'url': 'https://example.test/mcp', 'env': {}}
        with patch.object(mcp_runtime, 'probe_remote_endpoint', return_value=404):
            self.assertEqual(MCPRuntime._classify_remote_failure(server)['code'], 'endpoint_not_found')
        with patch.object(mcp_runtime, 'probe_remote_endpoint', return_value=None):
            self.assertEqual(MCPRuntime._classify_remote_failure(server)['code'], 'unreachable')


class RemoteMcpRepairTests(unittest.TestCase):
    server = {'id': 'remote', 'name': 'Remote', 'enabled': True, 'url': 'https://example.test/mcp', 'env': {}}

    def test_repair_saves_alternative_url_only_after_it_responds(self):
        failed = {'ok': False, 'code': 'endpoint_not_found', 'error': 'x'}
        saved = {'mcp_servers': [{'id': 'remote', 'url': 'https://example.test/mcp/'}]}
        public = [{'id': 'remote', 'url': 'https://example.test/mcp'}]
        calls = []

        def fake_test(self, ident):
            calls.append(self._snapshot_servers()[0]['url'])
            if calls[-1] == 'https://example.test/mcp':
                return failed
            return {'ok': True, 'tool_count': 3}

        with patch('elo_config.get_runtime_mcp_servers', return_value=[self.server]), \
                patch('elo_config.get_config', return_value={'mcp_servers': public}), \
                patch('elo_config.save_config', return_value=saved) as save, \
                patch.object(MCPRuntime, 'test_connection', fake_test):
            result = repair_mcp_connection('remote')
        self.assertTrue(result['repaired'])
        self.assertEqual(public[0]['url'], 'https://example.test/mcp/')
        save.assert_called_once()

    def test_repair_never_changes_url_when_credentials_are_saved(self):
        server = {**self.server, 'env': {'TOKEN': 'secret-value'}, 'auth_header_env': 'TOKEN'}
        failed = {'ok': False, 'code': 'connection_failed', 'error': 'x'}
        with patch('elo_config.get_runtime_mcp_servers', return_value=[server]), \
                patch('elo_config.save_config') as save, \
                patch.object(MCPRuntime, 'test_connection', return_value=failed):
            result = repair_mcp_connection('remote')
        self.assertIn('repair_error', result)
        self.assertNotIn('secret-value', str(result))
        save.assert_not_called()

    def test_authentication_failures_are_returned_without_guessing_urls(self):
        failed = {'ok': False, 'code': 'authentication_failed', 'error': 'login'}
        with patch('elo_config.get_runtime_mcp_servers', return_value=[self.server]), \
                patch('elo_config.save_config') as save, \
                patch.object(MCPRuntime, 'test_connection', return_value=failed):
            result = repair_mcp_connection('remote')
        self.assertEqual(result['code'], 'authentication_failed')
        save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
