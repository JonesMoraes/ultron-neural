import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from isolated_env import isolated_env


APP = Path(__file__).resolve().parents[1]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class ProviderKeyBankTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='elo-provider-keys-')
        self.data = Path(self.temp.name)
        self.env = isolated_env({'ELO_DATA_DIR': str(self.data)})
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ('elo_config', 'secret_store', 'commercial_paths', 'elo_reasoning')
        }
        import elo_config
        self.config = elo_config
        self.config.CONFIG_PATH = self.data / 'config.json'
        self.config.SOUL_PATH = self.data / 'ELO_SOUL.md'

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_import_provider_keys_adds_three_providers_without_returning_secrets(self):
        secrets = {
            'gemini': 'AIzaSyGeminiImportKey1111',
            'openai': 'sk-proj-OpenAIImportKey2222',
            'anthropic': 'sk-ant-AnthropicImportKey3333',
        }
        result = self.config.import_provider_api_keys({
            'providers': {
                'gemini': [{'key': secrets['gemini'], 'label': 'Gemini'}],
                'openai': [{'api_key': secrets['openai'], 'label': 'OpenAI'}],
                'anthropic': [secrets['anthropic']],
            },
        })

        self.assertEqual(result['added'], 3)
        self.assertEqual(result['duplicates'], 0)
        encoded = json.dumps(result['config'])
        for secret in secrets.values():
            self.assertNotIn(secret, encoded)
        self.assertEqual(result['config']['api_key_bank']['total'], 1)
        for provider in ('openai', 'anthropic'):
            bank = result['config']['reasoning'][provider]['key_bank']
            self.assertEqual(bank['total'], 1)
            self.assertEqual(bank['keys'][0]['status'], 'untested')
            self.assertTrue(bank['keys'][0]['active'])
        self.assertEqual(self.config._read_env_local()['GEMINI_API_KEY'], secrets['gemini'])

    def test_import_deduplicates_existing_keys_and_preserves_active_entries(self):
        first = 'sk-proj-ExistingOpenAIKey1111'
        second = 'sk-proj-NewOpenAIImportKey2222'
        original = self.config.import_provider_api_keys({
            'providers': {'openai': [{'key': first, 'label': 'OpenAI atual'}]},
        })
        active_id = original['config']['reasoning']['openai']['key_bank']['active_id']

        result = self.config.import_provider_api_keys({
            'providers': {'openai': [
                {'key': first, 'label': 'Duplicada'},
                {'key': second, 'label': 'Reserva'},
            ]},
        })

        bank = result['config']['reasoning']['openai']['key_bank']
        self.assertEqual(result['added'], 1)
        self.assertEqual(result['duplicates'], 1)
        self.assertEqual(bank['total'], 2)
        self.assertEqual(bank['active_id'], active_id)

    def test_import_accepts_root_schema_and_stores_additional_providers_masked(self):
        gemini = 'AIzaSyRootGeminiImportKey1111'
        kimi = 'sk-kimi-RootProviderKey2222'
        result = self.config.import_provider_api_keys({
            'google_gemini': [gemini],
            'kimi': [kimi],
        })

        self.assertEqual(result['added'], 2)
        public = json.dumps(result['config'])
        self.assertNotIn(gemini, public)
        self.assertNotIn(kimi, public)
        self.assertEqual(result['config']['api_key_bank']['total'], 1)
        self.assertEqual(result['config']['provider_api_key_banks']['kimi']['total'], 1)
        self.assertEqual(self.config.get_provider_api_key('kimi'), kimi)

    def test_import_rejects_invalid_provider_name_without_writing_any_key(self):
        with patch.object(self.config, 'write_secrets', wraps=self.config.write_secrets) as write:
            with self.assertRaisesRegex(ValueError, 'Nome de provedor'):
                self.config.import_provider_api_keys({
                    'bad provider name': [{'key': 'sk-unknown-key-123456789'}],
                })

        write.assert_not_called()
        self.assertEqual(self.config.get_config()['api_key_bank']['total'], 0)

    def test_import_rejects_invalid_key_or_over_limit_without_partial_write(self):
        with patch.object(self.config, 'write_secrets', wraps=self.config.write_secrets) as write:
            with self.assertRaises(ValueError):
                self.config.import_provider_api_keys({
                    'providers': {
                        'openai': [{'key': 'sk-proj-ValidBeforeInvalid1111'}],
                        'anthropic': [{'key': 'contains whitespace'}],
                    },
                })
        write.assert_not_called()
        self.assertEqual(self.config.get_config()['reasoning']['openai']['key_bank']['total'], 0)

        too_many = [f'sk-proj-limit-key-{index:02d}-abcdefghij' for index in range(51)]
        with patch.object(self.config, 'write_secrets', wraps=self.config.write_secrets) as write:
            with self.assertRaisesRegex(ValueError, '50'):
                self.config.import_provider_api_keys({'providers': {'openai': too_many}})
        write.assert_not_called()
        self.assertEqual(self.config.get_config()['reasoning']['openai']['key_bank']['total'], 0)

    def test_legacy_reasoning_key_migrates_to_provider_bank_and_is_masked(self):
        legacy = 'sk-ant-LegacyAnthropicKey9876'
        self.config.write_secrets({
            'reasoning': {
                'anthropic': {'key': legacy, 'model': 'claude-sonnet-4-6'},
            },
        })

        public = self.config.get_config()
        bank = public['reasoning']['anthropic']['key_bank']
        private = self.config.read_secrets()

        self.assertEqual(bank['total'], 1)
        self.assertEqual(bank['keys'][0]['masked'], 'sk-a••••9876')
        self.assertNotIn(legacy, json.dumps(public))
        self.assertNotIn('key', private['reasoning']['anthropic'])
        self.assertEqual(private['reasoning']['anthropic']['model'], 'claude-sonnet-4-6')
        self.assertEqual(private['provider_api_keys']['anthropic']['active_id'], bank['active_id'])

    def test_external_key_activation_and_removal_are_scoped_to_provider(self):
        self.config.import_provider_api_keys({'providers': {
            'openai': ['sk-proj-FirstOpenAIKey1111', 'sk-proj-SecondOpenAIKey2222'],
            'anthropic': ['sk-ant-IndependentKey3333'],
        }})
        before = self.config.get_config()
        openai_keys = before['reasoning']['openai']['key_bank']['keys']
        anthropic_active = before['reasoning']['anthropic']['key_bank']['active_id']

        self.config.activate_provider_api_key('openai', openai_keys[1]['id'])
        self.assertEqual(self.config.get_provider_api_key('openai'), 'sk-proj-SecondOpenAIKey2222')
        self.assertEqual(self.config.get_config()['reasoning']['anthropic']['key_bank']['active_id'], anthropic_active)

        self.config.remove_provider_api_key('openai', openai_keys[1]['id'])
        self.assertEqual(self.config.get_provider_api_key('openai'), 'sk-proj-FirstOpenAIKey1111')
        with self.assertRaisesRegex(ValueError, 'Provedor'):
            self.config.activate_provider_api_key('gemini', openai_keys[0]['id'])

    def test_repair_switch_checks_both_keys_and_never_overwrites_a_new_active_key(self):
        result = self.config.import_provider_api_keys({'providers': {
            'openai': ['sk-proj-FirstOpenAIKey1111', 'sk-proj-SecondOpenAIKey2222'],
        }})
        bank = result['config']['provider_api_key_banks']['openai']
        active, reserve = [entry['id'] for entry in bank['keys']]
        with self.assertRaisesRegex(ValueError, 'ativa mudou ou voltou'):
            self.config.activate_provider_api_key('openai', reserve, repair_from=active)
        self.config.set_provider_api_key_status('openai', active, 'invalid')
        with self.assertRaisesRegex(ValueError, 'reserva precisa passar'):
            self.config.activate_provider_api_key('openai', reserve, repair_from=active)
        self.config.set_provider_api_key_status('openai', reserve, 'available')
        switched = self.config.activate_provider_api_key('openai', reserve, repair_from=active)
        self.assertEqual(switched['provider_api_key_banks']['openai']['active_id'], reserve)
        with self.assertRaisesRegex(ValueError, 'ativa mudou ou voltou'):
            self.config.activate_provider_api_key('openai', reserve, repair_from=active)


if __name__ == '__main__':
    unittest.main()
