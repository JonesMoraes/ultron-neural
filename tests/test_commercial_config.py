import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import patch

from isolated_env import isolated_env

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))

class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='elo-config-')
        self.data = Path(self.temp.name)
        self.env = isolated_env({'ELO_DATA_DIR': str(self.data)})
        self.env.start()
        path = APP / 'elo_config.py'
        self.assertTrue(path.is_file(), 'Configuração comercial ainda não implementada')
        spec = importlib.util.spec_from_file_location('elo_config_test', path)
        self.config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.config)
        for name, filename in [('CONFIG_PATH','config.json'), ('ENV_PATH','.env.local'), ('SOUL_PATH','ELO_SOUL.md'), ('BIONIC_MCP_PATH','bionic.json')]:
            setattr(self.config, name, self.data / filename)

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_empty_configuration_has_no_key_and_neutral_user(self):
        cfg = self.config.get_config()
        self.assertFalse(cfg['has_api_key'])
        self.assertEqual(cfg['user_name'], 'Usuário')
        self.assertEqual(cfg['mcp_servers'], [])
        self.assertEqual(
            cfg['permissions'],
            {'files': True, 'internet': True, 'browser': True, 'computer': True, 'terminal': True, 'media': True},
        )

    def test_permissions_can_still_be_explicitly_disabled_individually(self):
        self.config.save_config({'permissions': {'terminal': False, 'browser': False}})
        perms = self.config.get_config()['permissions']
        self.assertFalse(perms['terminal'])
        self.assertFalse(perms['browser'])
        self.assertTrue(perms['files'])
        self.assertTrue(perms['internet'])
        self.assertTrue(perms['computer'])
        self.assertTrue(perms['media'])

    def test_elo_environment_carries_configured_models_and_voices(self):
        env = self.config._read_env_local()
        self.assertEqual(env.get('ELO_GEMINI_MODEL'), self.config._read_config_json()['app_settings']['live_model'])
        self.assertEqual(env.get('ELO_GEMINI_VOICE'), self.config._read_config_json()['app_settings']['voice'])
        self.assertIn('ELO_GOOGLE_API_KEY', env)

    def test_clean_live_runtime_uses_38_without_changing_agent_voices(self):
        env = self.config._read_env_local()
        self.assertEqual(env['ELO_GEMINI_MODEL'], 'gemini-3.8-live')
        self.assertEqual(env['ELO_LIVE_VOICE'], 'Enceladus')
        self.assertEqual(self.config.get_config()['jinx_voice'], 'Zephyr')

    def test_voice_catalog_matches_official_gemini_live_voices(self):
        expected = {
            'Zephyr', 'Kore', 'Orus', 'Autonoe', 'Umbriel', 'Erinome', 'Laomedeia',
            'Schedar', 'Achird', 'Sadachbia', 'Puck', 'Fenrir', 'Aoede', 'Enceladus',
            'Algieba', 'Algenib', 'Achernar', 'Gacrux', 'Zubenelgenubi', 'Sadaltager',
            'Charon', 'Leda', 'Callirrhoe', 'Iapetus', 'Despina', 'Rasalgethi',
            'Alnilam', 'Pulcherrima', 'Vindemiatrix', 'Sulafat',
        }
        self.assertEqual(self.config.OFFICIAL_VOICE_IDS, expected)
        self.assertEqual(len(self.config.OFFICIAL_VOICES), 30)

    def test_retired_voice_choices_fall_back_and_cannot_be_saved_again(self):
        self.config.CONFIG_PATH.write_text(json.dumps({
            'app_settings': {'voice': 'Orion', 'jinx_voice': 'Ursa'},
        }), encoding='utf-8')
        cfg = self.config.get_config()
        self.assertEqual(cfg['voice'], 'Enceladus')
        self.assertEqual(cfg['jinx_voice'], 'Zephyr')
        with self.assertRaisesRegex(ValueError, 'voz oficial'):
            self.config.save_config({'voice': 'Orion'})

    def test_explicit_live_model_and_voice_choices_survive_reload(self):
        self.config.save_config({'live_model': 'gemini-3.8-live-extended-thinking',
                                 'voice': 'Puck', 'jinx_voice': 'Aoede'})
        self.assertEqual(self.config._read_env_local()['ELO_GEMINI_MODEL'],
                         'gemini-3.8-live')
        self.assertEqual(self.config._read_env_local()['ELO_LIVE_VOICE'], 'Puck')
        self.assertEqual(self.config.get_config()['jinx_voice'], 'Aoede')

    def test_legacy_31_live_model_is_migrated_to_38(self):
        raw_cfg = {'app_settings': {'live_model': 'gemini-3.1-flash-live-preview'}}
        self.config.CONFIG_PATH.write_text(json.dumps(raw_cfg), encoding='utf-8')
        env = self.config._read_env_local()
        self.assertEqual(env['ELO_GEMINI_MODEL'], 'gemini-3.8-live')

    def test_key_is_never_returned_even_with_legacy_unmasked_flag(self):
        key = 'sentinel-not-a-real-provider-key'
        self.config.save_config({'gemini_api_key': key})
        self.assertTrue(self.config.get_config()['has_api_key'])
        self.assertNotIn(key, json.dumps(self.config.get_config(False)))

    def test_key_is_not_written_into_plain_configuration_or_env(self):
        key = 'sentinel-private-value-for-storage'
        self.config.save_config({'gemini_api_key': key})
        for path in self.data.glob('*'):
            if path.suffix in ('.json', '.local'):
                self.assertNotIn(key, path.read_text(encoding='utf-8'))

    def test_names_and_soul_survive_config_reload(self):
        self.config.save_config({'user_name':'Cliente', 'agent_name':'Aurora', 'soul':'Responda com precisão.'})
        cfg = self.config.get_config()
        self.assertEqual(cfg['agent_name'], 'Aurora')
        self.assertEqual(cfg['user_name'], 'Cliente')
        self.assertEqual(cfg['soul'], 'Responda com precisão.')

    def test_location_has_country_and_no_silently_confirmed_coordinates(self):
        location = self.config.get_config()['location']
        self.assertEqual(location.get('country'), 'BR')
        self.assertIs(location.get('confirmed'), False)
        saved = self.config.save_config({'location': {'city': 'Lisboa', 'state': '', 'country': 'pt'}})
        self.assertEqual(saved['location']['country'], 'PT')
        self.assertEqual(saved['location']['city'], 'Lisboa')
        self.assertIsNone(saved['location']['latitude'])

    def test_confirmed_coordinates_survive_reload_but_label_change_requires_new_confirmation(self):
        saved = self.config.save_config({'location': {'city': 'São Paulo', 'state': 'SP',
            'country': 'BR', 'latitude': -23.5505, 'longitude': -46.6333, 'confirmed': True}})
        self.assertEqual(saved['location'].get('latitude'), -23.5505)
        self.assertIs(saved['location'].get('confirmed'), True)
        self.config.save_config({'location': {'city': 'São Paulo', 'state': 'SP'}})
        self.assertIs(self.config.get_config()['location']['confirmed'], True)
        saved = self.config.save_config({'location': {'city': 'Rio de Janeiro', 'state': 'RJ'}})
        self.assertIs(saved['location']['confirmed'], False)
        self.assertIsNone(saved['location']['latitude'])

    def test_malformed_location_cannot_overwrite_existing_configuration(self):
        self.config.save_config({'location': {'city': 'Lisboa', 'country': 'PT'}})
        before = self.config.CONFIG_PATH.read_bytes()
        for bad in [None, [], {'city': True}, {'country': 'BRA'}, {'confirmed': 'true'},
                    {'confirmed': True}, {'latitude': 91, 'longitude': 0},
                    {'latitude': True, 'longitude': 0}, {'city': 'X\nprivate'},
                    {'latitude': float('nan'), 'longitude': 0}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.config.save_config({'location': bad})
            self.assertEqual(self.config.CONFIG_PATH.read_bytes(), before)

    def test_weather_public_identity_is_optional_validated_and_not_a_google_key(self):
        self.config.save_config({'weather_user_agent': 'BuyerWeather/1 https://example.org/contact'})
        self.assertEqual(self.config.get_config().get('weather_user_agent'),
                         'BuyerWeather/1 https://example.org/contact')
        self.assertFalse(self.config.get_config()['has_api_key'])
        before = self.config.CONFIG_PATH.read_bytes()
        for bad in ['python-requests', 'App\r\nhttps://example.org', True, 'a' * 301]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.config.save_config({'weather_user_agent': bad})
            self.assertEqual(self.config.CONFIG_PATH.read_bytes(), before)
        self.config.save_config({'weather_user_agent': ''})
        self.assertEqual(self.config.get_config()['weather_user_agent'], '')

    def test_jinx_has_separate_editable_name_voice_and_soul(self):
        self.config.save_config({'jinx_name':'Luna', 'jinx_voice':'Kore', 'jinx_soul':'Sou Luna.'})
        self.config.save_config({'soul':'Sou Aurora.'})
        cfg = self.config.get_config()
        self.assertEqual(cfg['jinx_name'], 'Luna')
        self.assertEqual(cfg['jinx_soul'], 'Sou Luna.')
        self.assertEqual(cfg['soul'], 'Sou Aurora.')

    def test_config_does_not_read_or_modify_unrelated_bionic_profile(self):
        other = self.data / 'bionic.json'
        raw = '{"servers":[{"id":"unrelated","name":"Outro perfil","connection":{"command":"echo"}}]}'
        other.write_text(raw, encoding='utf-8')
        self.assertEqual(self.config.get_config()['mcp_servers'], [])
        self.config.save_config({'mcp_servers':[]})
        self.assertEqual(other.read_text(encoding='utf-8'), raw)

    def test_mcp_credentials_not_exposed_and_mask_roundtrip_preserves_value(self):
        self.config.save_config({'mcp_servers':[{'id':'demo', 'name':'Demo', 'enabled':False, 'command':'python', 'args':[], 'env':{'ACCESS_TOKEN':'sentinel-mcp-private'}}]})
        public = self.config.get_config()
        self.assertNotIn('sentinel-mcp-private', json.dumps(public))
        self.config.save_config({'mcp_servers':public['mcp_servers']})
        self.assertEqual(self.config.get_runtime_mcp_servers()[0]['env']['ACCESS_TOKEN'], 'sentinel-mcp-private')

    def test_classify_provider_error_and_test_api_key_report_rate_limit_clearly(self):
        code, category, msg = self.config.classify_provider_error(
            RuntimeError('429 RESOURCE_EXHAUSTED: private-project-quota')
        )
        self.assertEqual(code, 'rate_limit')
        self.assertEqual(category, 'rate-limit')
        self.assertIn('rate limit', msg.lower())
        self.assertIn('sem cota', msg.lower())
        self.assertIn('troque a chave api ou aguarde algum tempo', msg.lower())
        self.assertNotIn('private-project-quota', msg)

        from types import SimpleNamespace
        class FakeClient:
            def __enter__(self):
                return SimpleNamespace(models=SimpleNamespace(
                    list=lambda **kw: [SimpleNamespace(name='models/gemini-3.7-flash')],
                    generate_content=lambda **kw: (_ for _ in ()).throw(
                        RuntimeError('429 RESOURCE_EXHAUSTED: quota exceeded for secret-id')
                    )
                ))
            def __exit__(self, *args):
                pass
        fake_genai = SimpleNamespace(Client=lambda **kw: FakeClient())
        fake_google = SimpleNamespace(genai=fake_genai)
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
            ok, test_msg = self.config.test_api_key('fake-test-key')
        self.assertFalse(ok)
        self.assertIn('rate limit', test_msg.lower())
        self.assertIn('sem cota', test_msg.lower())
        self.assertIn('google', test_msg.lower())
        self.assertIn('ultron', test_msg.lower())
        self.assertNotIn('secret-id', test_msg)

    def test_provider_errors_explicitly_attribute_external_google_issues_while_elo_engine_is_healthy(self):
        for exc, expected_code in (
            (RuntimeError('503 UNAVAILABLE overloaded'), 'service_unavailable'),
            (RuntimeError('504 Gateway Time-out'), 'connection_error'),
            (TimeoutError('timed out'), 'connection_error'),
            (RuntimeError('401 API_KEY_INVALID'), 'invalid_api_key'),
            (RuntimeError('404 not_found model'), 'model_not_found'),
        ):
            code, _, msg = self.config.classify_provider_error(exc)
            self.assertEqual(code, expected_code)
            low = msg.lower()
            self.assertIn('google', low)
            self.assertIn('ultron', low)

    def test_rate_limit_error_guides_user_on_free_tier_and_pay_as_you_go(self):
        code, _, msg = self.config.classify_provider_error(
            RuntimeError('429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier')
        )
        self.assertEqual(code, 'rate_limit')
        low = msg.lower()
        self.assertIn('gratuito', low)
        self.assertIn('pay-as-you-go', low)
        self.assertIn('pré-pago', low)
        self.assertIn('google', low)
        self.assertIn('ultron', low)

    def test_performance_mode_defaults_to_auto_and_persists_valid_choices(self):
        cfg = self.config.get_config()
        self.assertEqual(cfg.get('performance'), {'mode': 'auto'})

        self.config.save_config({'performance': {'mode': 'lite'}})
        self.assertEqual(self.config.get_config()['performance'], {'mode': 'lite'})

        self.config.save_config({'performance': {'mode': 'balanced'}})
        self.assertEqual(self.config.get_config()['performance'], {'mode': 'balanced'})

        with self.assertRaises(ValueError):
            self.config.save_config({'performance': {'mode': 'turbo_ultra_invalido'}})

if __name__ == '__main__':
    unittest.main()
