import unittest
from types import SimpleNamespace
from unittest.mock import patch

import ws_server


class ProviderKeyHttpTests(unittest.TestCase):
    def test_import_route_uses_importer_and_returns_only_public_result(self):
        secret = 'sk-proj-http-secret-value'
        payload = {'providers': {'openai': [secret]}}
        handler = SimpleNamespace(
            _validated_json_body=payload,
            path='/api/config/provider-keys/import',
        )
        public_config = {'reasoning': {'openai': {'key_bank': {'total': 1, 'keys': []}}}}
        with patch('elo_config.import_provider_api_keys', return_value={
            'added': 1, 'duplicates': 0, 'config': public_config,
        }) as importer, patch.object(ws_server, '_json_response') as response:
            ws_server._handle_api_provider_key_import(handler)

        importer.assert_called_once_with(payload)
        sent = response.call_args.args[2]
        self.assertEqual(response.call_args.args[1], 200)
        self.assertNotIn(secret, str(sent))
        self.assertEqual(sent['added'], 1)

    def test_import_route_body_limit_is_one_mebibyte(self):
        self.assertEqual(ws_server._max_body_for_path('/api/config/provider-keys/import'), 1024 * 1024)
        self.assertGreater(ws_server._max_body_for_path('/api/chat'), ws_server._max_body_for_path('/api/config/provider-keys/import'))

    def test_legacy_reasoning_test_route_reads_external_active_key_from_bank(self):
        secret = 'sk-proj-legacy-route-test-key'
        handler = SimpleNamespace(_validated_json_body={'provider': 'openai'})
        with patch('elo_config.get_provider_api_key', return_value=secret) as get_key, \
                patch('elo_reasoning.test_provider_key', return_value=(200, {'ok': True, 'models': []})) as test_key, \
                patch.object(ws_server, '_json_response') as response:
            ws_server._handle_api_reasoning_test_key(handler)
        get_key.assert_called_once_with('openai')
        test_key.assert_called_once_with('openai', secret)
        self.assertNotIn(secret, str(response.call_args.args[2]))


if __name__ == '__main__':
    unittest.main()
