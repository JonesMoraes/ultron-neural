import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class ApiKeyBankTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='elo-keybank-')
        self.data = Path(self.temp.name)
        test_env = {'ELO_DATA_DIR': str(self.data)}
        if os.name == 'nt' and os.environ.get('SYSTEMROOT'):
            test_env['SYSTEMROOT'] = os.environ['SYSTEMROOT']
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ('elo_config', 'secret_store', 'commercial_paths', 'elo_memory', 'chatbot_gemini_text')
        }
        import elo_config
        self.config = elo_config
        for name, filename in [
            ('CONFIG_PATH', 'config.json'),
            ('ENV_PATH', '.env.local'),
            ('SOUL_PATH', 'ELO_SOUL.md'),
        ]:
            setattr(self.config, name, self.data / filename)

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_save_legacy_key_populates_masked_bank_and_never_leaks_secret(self):
        secret1 = 'AIzaSyTestFirstSecretKey1111'
        self.config.save_config({'gemini_api_key': secret1})
        cfg = self.config.get_config(mask_secrets=False)
        self.assertTrue(cfg['has_api_key'])
        self.assertIn('api_key_bank', cfg)
        bank = cfg['api_key_bank']
        self.assertEqual(bank['total'], 1)
        self.assertEqual(bank['available'], 1)
        self.assertEqual(len(bank['keys']), 1)
        entry = bank['keys'][0]
        self.assertTrue(entry['active'])
        self.assertEqual(entry['masked'], 'AIza••••1111')
        self.assertNotIn(secret1, json.dumps(cfg))

    def test_add_activate_deduplicate_and_remove_multiple_keys(self):
        secret1 = 'AIzaSyTestPrimaryKeyAAAA1111'
        secret2 = 'AIzaSyTestBackupKeyBBBB2222'
        self.config.add_api_key(secret1, label='Conta Principal', make_active=True)
        self.config.add_api_key(secret2, label='Reserva', make_active=False)

        cfg = self.config.get_config()
        bank = cfg['api_key_bank']
        self.assertEqual(bank['total'], 2)
        self.assertEqual(bank['available'], 2)
        self.assertEqual([k['label'] for k in bank['keys']], ['Conta Principal', 'Reserva'])
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], secret1)

        # Adding duplicate raw key updates label instead of creating a third slot
        self.config.add_api_key(secret2, label='Reserva Atualizada', make_active=True)
        cfg2 = self.config.get_config()
        self.assertEqual(cfg2['api_key_bank']['total'], 2)
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], secret2)
        active_entries = [k for k in cfg2['api_key_bank']['keys'] if k['active']]
        self.assertEqual(len(active_entries), 1)
        self.assertEqual(active_entries[0]['label'], 'Reserva Atualizada')

        # Removing currently active key promotes remaining key cleanly
        first_id = [k['id'] for k in cfg2['api_key_bank']['keys'] if not k['active']][0]
        active_id = active_entries[0]['id']
        self.config.remove_api_key(active_id)
        cfg3 = self.config.get_config()
        self.assertEqual(cfg3['api_key_bank']['total'], 1)
        self.assertEqual(cfg3['api_key_bank']['active_id'], first_id)
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], secret1)
        self.assertNotIn(secret1, json.dumps(cfg3))
        self.assertNotIn(secret2, json.dumps(cfg3))

    def test_test_api_key_by_id_tracks_status_and_available_counter(self):
        secret1 = 'AIzaSyTestAvailableCCCC3333'
        secret2 = 'AIzaSyTestExhaustedDDDD4444'
        res1 = self.config.add_api_key(secret1, label='Chave 1', make_active=True)
        res2 = self.config.add_api_key(secret2, label='Chave 2', make_active=False)
        id1 = res1['api_key_bank']['keys'][0]['id']
        id2 = [k['id'] for k in res2['api_key_bank']['keys'] if k['label'] == 'Chave 2'][0]

        def fake_client_factory(*, api_key=None, **kwargs):
            class FakeClient:
                def __enter__(self_c):
                    def gen(**kw):
                        if api_key == secret2:
                            raise RuntimeError('429 RESOURCE_EXHAUSTED: quota exceeded')
                        return SimpleNamespace(text='ok')
                    return SimpleNamespace(models=SimpleNamespace(
                        list=lambda **kw: [SimpleNamespace(name='models/gemini-3.7-flash')],
                        generate_content=gen,
                    ))
                def __exit__(self_c, *a):
                    pass
            return FakeClient()

        fake_genai = SimpleNamespace(Client=fake_client_factory)
        fake_google = SimpleNamespace(genai=fake_genai)
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
            ok1, _ = self.config.test_api_key(key_id=id1)
            ok2, _ = self.config.test_api_key(key_id=id2)

        self.assertTrue(ok1)
        self.assertFalse(ok2)
        bank = self.config.get_config()['api_key_bank']
        self.assertEqual(bank['total'], 2)
        self.assertEqual(bank['available'], 1)
        by_id = {k['id']: k for k in bank['keys']}
        self.assertEqual(by_id[id1]['status'], 'available')
        self.assertEqual(by_id[id2]['status'], 'rate_limit')

    def test_failover_to_next_key_prioritizes_available_and_skips_failed(self):
        k1 = 'AIzaSyFailoverKeyOneEEEE1111'
        k2 = 'AIzaSyFailoverKeyTwoFFFF2222'
        k3 = 'AIzaSyFailoverKeyThreeGG3333'
        self.config.add_api_key(k1, label='Principal', make_active=True, status='available')
        self.config.add_api_key(k2, label='Reserva Nova', make_active=False, status='untested')
        self.config.add_api_key(k3, label='Reserva Validada', make_active=False, status='available')

        nxt = self.config.failover_to_next_api_key(k1, reason_code='rate_limit')
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt['key'], k3)  # available key prioritized over untested
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], k3)

        nxt2 = self.config.failover_to_next_api_key(k3, reason_code='rate_limit')
        self.assertIsNotNone(nxt2)
        self.assertEqual(nxt2['key'], k2)

        nxt3 = self.config.failover_to_next_api_key(k2, reason_code='invalid_api_key')
        self.assertIsNone(nxt3)

    def test_gemini_text_chat_auto_failover_switches_key_and_records_user_once(self):
        k1 = 'AIzaSyChatFailoverKey111111'
        k2 = 'AIzaSyChatFailoverKey222222'
        self.config.add_api_key(k1, label='Primária', make_active=True, status='available')
        self.config.add_api_key(k2, label='Backup', make_active=False, status='available')

        seen_keys = []

        class FakeChats:
            def __init__(self, key):
                self.key = key
            def create(self, **kwargs):
                key = self.key
                class FakeSession:
                    def send_message(self_s, contents):
                        seen_keys.append(key)
                        if key == k1:
                            raise RuntimeError('429 RESOURCE_EXHAUSTED: quota exceeded')
                        return SimpleNamespace(text='Resposta gerada com a chave reserva.')
                return FakeSession()

        class FakeGenaiClient:
            def __init__(self, *, api_key=None, **kwargs):
                self.chats = FakeChats(api_key)

        import chatbot_gemini_text
        import elo_memory
        with patch.object(chatbot_gemini_text.genai, 'Client', FakeGenaiClient):
            chat = chatbot_gemini_text.GeminiTextChat(persona='elo')
            reply = chat.ask('Olá, qual seu status?')

        self.assertEqual(reply, 'Resposta gerada com a chave reserva.')
        self.assertEqual(seen_keys, [k1, k2])
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], k2)
        with elo_memory.persona_scope('elo'):
            turns = elo_memory.get_current_session_turns()
        user_turns = [t for t in turns if t.get('role') == 'user']
        self.assertEqual(len(user_turns), 1)

    def test_gemini_text_overload_failover_reaches_third_key(self):
        keys = ['AIzaSyTextOverloadKeyOne1111', 'AIzaSyTextOverloadKeyTwo2222', 'AIzaSyTextOverloadKeyThree3333']
        for index, key in enumerate(keys):
            self.config.add_api_key(key, make_active=index == 0, status='available')

        attempted_keys = []

        def fake_client(*, api_key, **kwargs):
            def send_message(contents):
                attempted_keys.append(api_key)
                if api_key != keys[-1]:
                    raise RuntimeError('503 UNAVAILABLE: service unavailable')
                return SimpleNamespace(text='Resposta da terceira chave.')

            chats = SimpleNamespace(create=lambda **kw: SimpleNamespace(send_message=send_message))
            return SimpleNamespace(chats=chats, close=lambda: None)

        import chatbot_gemini_text
        from gemini_models import TEXT_MODELS
        with patch.object(chatbot_gemini_text.genai, 'Client', fake_client):
            reply = chatbot_gemini_text.GeminiTextChat(persona='elo').ask('Teste de sobrecarga')

        self.assertEqual(reply, 'Resposta da terceira chave.')
        # Sobrecarga e do modelo, nao da chave: cada chave sobrecarregada esgota a cadeia de
        # modelos de texto antes de a chave rotacionar; a terceira responde no primeiro modelo.
        models_per_key = len(TEXT_MODELS)
        self.assertEqual(
            attempted_keys,
            [keys[0]] * models_per_key + [keys[1]] * models_per_key + [keys[2]],
        )
        self.assertEqual(self.config.get_active_api_key()[1], keys[-1])

    def test_ws_server_tts_and_live_failover_and_http_bank_endpoints(self):
        k1 = 'AIzaSyServerKeyOne11111111'
        k2 = 'AIzaSyServerKeyTwo22222222'
        self.config.add_api_key(k1, label='Primária', make_active=True, status='available')
        self.config.add_api_key(k2, label='Secundária', make_active=False, status='available')

        import asyncio
        import google.genai as real_genai
        import ws_server

        # 1. Test TTS auto-failover from k1 -> k2
        tts_keys = []

        class FakeTTSClient:
            def __init__(self, *, api_key=None, **kwargs):
                self.api_key = api_key
                def gen(**kw):
                    tts_keys.append(self.api_key)
                    if self.api_key == k1:
                        raise RuntimeError('429 RESOURCE_EXHAUSTED: quota exceeded')
                    part = SimpleNamespace(inline_data=SimpleNamespace(data=b'\x00\x00' * 16))
                    return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])
                self.models = SimpleNamespace(generate_content=gen)

        sent_status = []
        sent_headers = []
        sent_body = io.BytesIO()
        handler = SimpleNamespace(
            path='/api/tts',
            headers={'Origin': 'http://127.0.0.1:13000'},
            _validated_json_body={'text': 'Olá, teste de áudio!', 'persona': 'elo'},
            send_response=sent_status.append,
            send_header=lambda k, v: sent_headers.append((k, v)),
            end_headers=lambda: None,
            wfile=sent_body,
        )

        with patch.object(real_genai, 'Client', FakeTTSClient):
            ws_server._handle_api_tts(handler)

        self.assertEqual(sent_status, [200])
        self.assertEqual(tts_keys, [k1, k2])
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], k2)

        # 2. Test Live failover back from k2 -> new key k3 when k2 fails with invalid_api_key
        k3 = 'AIzaSyServerKeyThree333333'
        self.config.add_api_key(k3, label='Terceira', make_active=False, status='available')
        live_keys = []

        class FakeLiveConnect:
            def __init__(self, key):
                self.key = key
            async def __aenter__(self):
                live_keys.append(self.key)
                if self.key == k2:
                    raise RuntimeError('API_KEY_INVALID')
                return SimpleNamespace()
            async def __aexit__(self, *a):
                return False

        class FakeLiveClient:
            def __init__(self, *, api_key=None, **kwargs):
                self.aio = SimpleNamespace(live=SimpleNamespace(connect=lambda **kw: FakeLiveConnect(api_key)))

        async def fake_run_once(ws, client, model, config, persona, voice):
            async with client.aio.live.connect(model=model, config=config):
                return None

        ws_msgs = []
        fake_ws = SimpleNamespace(
            path='/',
            send=lambda txt: ws_msgs.append(txt) or asyncio.sleep(0),
        )
        with patch.object(real_genai, 'Client', FakeLiveClient), \
             patch.object(ws_server, '_run_live_session_once', side_effect=fake_run_once), \
             patch.object(ws_server, 'send_event', lambda ev: None):
            asyncio.run(ws_server._live_handler_scoped(fake_ws))

        self.assertEqual(live_keys, [k2, k3])
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], k3)

    def test_http_key_bank_endpoints_add_activate_test_remove_and_clear_chat_cache(self):
        import ws_server

        def call_post(fn, body):
            status_box = []
            out = io.BytesIO()
            req = SimpleNamespace(
                path='/api/config/keys',
                headers={'Origin': 'http://127.0.0.1:13000'},
                _validated_json_body=body,
                send_response=status_box.append,
                send_header=lambda *a: None,
                end_headers=lambda: None,
                wfile=out,
            )
            fn(req)
            return status_box[0], json.loads(out.getvalue().decode('utf-8'))

        s1 = 'AIzaSyHttpKeyAlpha11111111'
        s2 = 'AIzaSyHttpKeyBeta22222222'
        ws_server._gemini_chat = {'elo': object(), 'jinx': object()}
        st, res = call_post(ws_server._handle_api_config_keys_add, {'api_key': s1, 'label': 'Alpha', 'activate': True})
        self.assertEqual(st, 200)
        self.assertTrue(res['ok'])
        self.assertEqual(ws_server._gemini_chat, {})
        self.assertEqual(res['config']['api_key_bank']['total'], 1)
        self.assertNotIn(s1, json.dumps(res))

        st2, res2 = call_post(ws_server._handle_api_config_keys_add, {'api_key': s2, 'label': 'Beta', 'activate': False})
        self.assertEqual(st2, 200)
        self.assertEqual(res2['config']['api_key_bank']['total'], 2)
        beta_id = [k['id'] for k in res2['config']['api_key_bank']['keys'] if k['label'] == 'Beta'][0]

        st3, res3 = call_post(ws_server._handle_api_config_keys_activate, {'id': beta_id})
        self.assertEqual(st3, 200)
        self.assertEqual(res3['config']['api_key_bank']['active_id'], beta_id)
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], s2)

        with patch.object(self.config, 'test_api_key', return_value=(True, 'Conexão OK!')) as mocked_test:
            st4, res4 = call_post(ws_server._handle_api_config_test_key, {'id': beta_id})
        self.assertEqual(st4, 200)
        self.assertTrue(res4['ok'])
        self.assertIn('config', res4)
        mocked_test.assert_called_once_with(None, key_id=beta_id)

        st5, res5 = call_post(ws_server._handle_api_config_keys_remove, {'id': beta_id})
        self.assertEqual(st5, 200)
        self.assertEqual(res5['config']['api_key_bank']['total'], 1)
        self.assertEqual(self.config._read_env_local()['ELO_GOOGLE_API_KEY'], s1)
        self.assertNotIn(s1, json.dumps(res5))
        self.assertNotIn(s2, json.dumps(res5))

    def test_test_api_key_timeout_httpx_classification_and_closed_socket_guard(self):
        import httpx
        import ws_server

        code, cat, msg = self.config.classify_provider_error(httpx.ReadTimeout('timed out'))
        self.assertEqual(code, 'connection_error')
        self.assertEqual(cat, 'timeout')
        self.assertIn('conexão', msg.lower())

        code2, cat2, _ = self.config.classify_provider_error(httpx.ConnectError('connect failed'))
        self.assertEqual(code2, 'connection_error')
        self.assertEqual(cat2, 'connection')

        secret = 'AIzaSyTimeoutTestKey111111'
        added = self.config.add_api_key(secret, label='Timeout Test', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']
        seen_http_options = []

        def fake_client_factory(*, api_key=None, http_options=None, **kwargs):
            seen_http_options.append(http_options)
            class FakeClient:
                def __enter__(self_c):
                    return SimpleNamespace(models=SimpleNamespace(
                        list=lambda **kw: [SimpleNamespace(name='models/gemini-3.7-flash')],
                        generate_content=lambda **kw: (_ for _ in ()).throw(httpx.ReadTimeout('read timed out')),
                    ))
                def __exit__(self_c, *a):
                    pass
            return FakeClient()

        fake_genai = SimpleNamespace(Client=fake_client_factory)
        fake_google = SimpleNamespace(genai=fake_genai)
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
            ok, msg_timeout = self.config.test_api_key(key_id=kid)

        self.assertFalse(ok)
        self.assertIn('tempo', msg_timeout.lower())
        self.assertTrue(seen_http_options and isinstance(seen_http_options[0], dict))
        self.assertTrue(int(seen_http_options[0].get('timeout') or 0) > 0)
        # Status should stay untested (not corrupted to invalid) when only timeout happens
        bank = self.config.get_config()['api_key_bank']
        self.assertEqual(bank['keys'][0]['status'], 'untested')

        # Writing to an already aborted client socket must not cascade into a second failure exception
        class BrokenWfile:
            def write(self, data):
                raise ConnectionAbortedError(10053, 'connection aborted')

        req = SimpleNamespace(
            path='/api/config/keys/test',
            headers={'Origin': 'http://127.0.0.1:13000'},
            _validated_json_body={'id': kid},
            send_response=lambda *a: None,
            send_header=lambda *a: None,
            end_headers=lambda: None,
            wfile=BrokenWfile(),
        )
        with patch.object(self.config, 'test_api_key', return_value=(True, 'Conexão OK!')):
            ws_server._handle_api_config_test_key(req)

    def test_test_api_key_uses_minimum_google_deadline_above_10s(self):
        added = self.config.add_api_key('AQ.AbcFakeDeadlineTestKey123456', label='Deadline Test', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']
        seen_http_options = []

        def fake_client_factory(*, api_key=None, http_options=None, **kwargs):
            seen_http_options.append(http_options or {})
            timeout_ms = int((http_options or {}).get('timeout') or 0)

            class FakeClient:
                def __enter__(self_c):
                    def fake_generate_content(**kw):
                        if timeout_ms < 10000:
                            raise RuntimeError(
                                "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': "
                                "'Manually set deadline 8s is too short. Minimum allowed deadline is 10s.', 'status': 'INVALID_ARGUMENT'}}"
                            )
                        return SimpleNamespace(text='ok')

                    return SimpleNamespace(models=SimpleNamespace(
                        list=lambda **kw: [SimpleNamespace(name='models/gemini-3.7-flash')],
                        generate_content=fake_generate_content,
                    ))

                def __exit__(self_c, *a):
                    pass

            return FakeClient()

        fake_genai = SimpleNamespace(Client=fake_client_factory)
        fake_google = SimpleNamespace(genai=fake_genai)
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
            ok, msg = self.config.test_api_key(key_id=kid)

        self.assertTrue(ok, msg)
        self.assertGreaterEqual(int(seen_http_options[0].get('timeout') or 0), 10000)
        bank = self.config.get_config()['api_key_bank']
        self.assertEqual(bank['keys'][0]['status'], 'available')

    def test_test_api_key_and_classifier_handle_server_overload_and_auth_ok_without_false_refusal(self):
        for raw_err, secret_tok in (
            ('503 UNAVAILABLE: private-cluster-overload', 'private-cluster-overload'),
            ('500 INTERNAL: internal-trace-id', 'internal-trace-id'),
        ):
            code, cat, msg = self.config.classify_provider_error(RuntimeError(raw_err), context='test_key')
            self.assertEqual(code, 'service_unavailable')
            self.assertEqual(cat, 'transient')
            self.assertNotIn(secret_tok, msg)

        added = self.config.add_api_key('AQ.AbcFakeOverloadTestKey12345', label='Overload Test', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']

        def run_probe(*, list_err=None, gen_err=None):
            seen_configs = []

            def fake_client_factory(*, api_key=None, http_options=None, **kwargs):
                class FakeClient:
                    def __enter__(self_c):
                        def fake_list(**kw):
                            if list_err is not None:
                                raise list_err
                            return [SimpleNamespace(name='models/gemini-3.7-flash')]

                        def fake_generate_content(**kw):
                            seen_configs.append(kw.get('config') or {})
                            if gen_err is not None:
                                raise gen_err
                            return SimpleNamespace(text='ok')

                        return SimpleNamespace(models=SimpleNamespace(
                            list=fake_list,
                            generate_content=fake_generate_content,
                        ))

                    def __exit__(self_c, *a):
                        pass

                return FakeClient()

            fake_genai = SimpleNamespace(Client=fake_client_factory)
            fake_google = SimpleNamespace(genai=fake_genai)
            with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
                return self.config.test_api_key(key_id=kid), seen_configs

        # 1. Auth succeeds, generate_content hits 503 UNAVAILABLE -> honest overload msg, never "recusou"
        (ok503, msg503), cfgs = run_probe(
            gen_err=RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand.', 'status': 'UNAVAILABLE'}}")
        )
        self.assertFalse(ok503)
        self.assertNotIn('recusou', msg503.lower())
        self.assertIn('autentic', msg503.lower())
        self.assertGreaterEqual(int(cfgs[0].get('max_output_tokens') or 0), 16)
        self.assertEqual(self.config.get_config()['api_key_bank']['keys'][0]['status'], 'untested')

        # 2. Auth succeeds, generate_content raises unexpected non-classified error -> never "recusou"
        (ok_unk, msg_unk), _ = run_probe(gen_err=RuntimeError('unexpected backend anomaly'))
        self.assertFalse(ok_unk)
        self.assertNotIn('recusou', msg_unk.lower())
        self.assertIn('autentic', msg_unk.lower())

        # 3. Handshake/auth itself fails with opaque error before auth_ok -> keeps refusal message
        (ok_pre, msg_pre), _ = run_probe(list_err=RuntimeError('opaque handshake failure'))
        self.assertFalse(ok_pre)
        self.assertIn('recusou', msg_pre.lower())

    def test_http_test_key_exposes_auth_ok_and_error_code_on_transient_503_vs_invalid(self):
        import ws_server

        def call_post(fn, body):
            status_box = []
            out = io.BytesIO()
            req = SimpleNamespace(
                path='/api/config/keys/test',
                headers={'Origin': 'http://127.0.0.1:13000'},
                _validated_json_body=body,
                send_response=status_box.append,
                send_header=lambda *a: None,
                end_headers=lambda: None,
                wfile=out,
            )
            fn(req)
            return status_box[0], json.loads(out.getvalue().decode('utf-8'))

        added = self.config.add_api_key('AIzaSyHttpProbeMeta123456', label='Probe Meta', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']

        def run_http_probe(*, list_err=None, gen_err=None):
            def fake_client_factory(*, api_key=None, http_options=None, **kwargs):
                class FakeClient:
                    def __enter__(self_c):
                        def fake_list(**kw):
                            if list_err is not None:
                                raise list_err
                            return [SimpleNamespace(name='models/gemini-3.7-flash')]

                        def fake_generate_content(**kw):
                            if gen_err is not None:
                                raise gen_err
                            return SimpleNamespace(text='ok')

                        return SimpleNamespace(models=SimpleNamespace(
                            list=fake_list,
                            generate_content=fake_generate_content,
                        ))

                    def __exit__(self_c, *a):
                        pass

                return FakeClient()

            fake_genai = SimpleNamespace(Client=fake_client_factory)
            fake_google = SimpleNamespace(genai=fake_genai)
            with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
                return call_post(ws_server._handle_api_config_test_key, {'id': kid})

        st503, res503 = run_http_probe(
            gen_err=RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'status': 'UNAVAILABLE'}}")
        )
        self.assertEqual(st503, 200)
        self.assertFalse(res503['ok'])
        self.assertTrue(res503.get('auth_ok'))
        self.assertEqual(res503.get('error_code'), 'service_unavailable')

        st_inv, res_inv = run_http_probe(list_err=RuntimeError('400 API_KEY_INVALID'))
        self.assertEqual(st_inv, 200)
        self.assertFalse(res_inv['ok'])
        self.assertFalse(res_inv.get('auth_ok'))
        self.assertEqual(res_inv.get('error_code'), 'invalid_api_key')

    def test_test_api_key_falls_back_to_gemini_38_live_when_primary_text_model_fails(self):
        import contextlib
        import httpx

        added = self.config.add_api_key('AIzaSyFallback38LiveKey1234', label='Live Fallback', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']

        for primary_err in (
            httpx.ReadTimeout('read timed out'),
            RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'status': 'UNAVAILABLE'}}"),
            RuntimeError('404 NOT_FOUND: model not found'),
        ):
            live_calls = []

            def fake_client_factory(*, api_key=None, http_options=None, **kwargs):
                class FakeClient:
                    def __enter__(self_c):
                        @contextlib.asynccontextmanager
                        async def fake_live_connect(*, model=None, config=None):
                            live_calls.append((model, config))
                            yield SimpleNamespace(session_id='ok-live')

                        def fake_list(**kw):
                            return [SimpleNamespace(name='models/gemini-3.7-flash')]

                        def fake_generate_content(**kw):
                            raise primary_err

                        return SimpleNamespace(
                            models=SimpleNamespace(
                                list=fake_list,
                                generate_content=fake_generate_content,
                            ),
                            aio=SimpleNamespace(
                                live=SimpleNamespace(connect=fake_live_connect),
                            ),
                        )

                    def __exit__(self_c, *a):
                        pass

                return FakeClient()

            fake_genai = SimpleNamespace(Client=fake_client_factory)
            fake_google = SimpleNamespace(genai=fake_genai)
            with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
                ok, msg = self.config.test_api_key(key_id=kid)

            meta = self.config.pop_last_test_key_meta()
            self.assertTrue(ok, msg)
            self.assertIn('gemini-3.8-live', msg.lower())
            self.assertEqual(live_calls[0][0], 'models/gemini-3.8-live')
            self.assertEqual(meta, {'auth_ok': True, 'code': '', 'category': 'ok'})
            bank = self.config.get_config()['api_key_bank']
            self.assertEqual(bank['keys'][0]['status'], 'available')

    def test_test_api_key_preserves_timeout_when_both_37_and_38_live_timeout_and_skips_live_on_invalid_key(self):
        import contextlib
        import httpx

        added = self.config.add_api_key('AIzaSyBothTimeoutKey123456', label='Both Timeout', make_active=True)
        kid = added['api_key_bank']['keys'][0]['id']
        live_calls = []

        def fake_timeout_client(*, api_key=None, http_options=None, **kwargs):
            class FakeClient:
                def __enter__(self_c):
                    @contextlib.asynccontextmanager
                    async def fake_live_connect(*, model=None, config=None):
                        live_calls.append(model)
                        raise TimeoutError('live timed out')
                        yield  # pragma: no cover

                    return SimpleNamespace(
                        models=SimpleNamespace(
                            list=lambda **kw: [SimpleNamespace(name='models/gemini-3.7-flash')],
                            generate_content=lambda **kw: (_ for _ in ()).throw(httpx.ReadTimeout('read timed out')),
                        ),
                        aio=SimpleNamespace(live=SimpleNamespace(connect=fake_live_connect)),
                    )

                def __exit__(self_c, *a):
                    pass

            return FakeClient()

        fake_genai = SimpleNamespace(Client=fake_timeout_client)
        fake_google = SimpleNamespace(genai=fake_genai)
        with patch.dict(sys.modules, {'google': fake_google, 'google.genai': fake_genai}):
            ok_to, msg_to = self.config.test_api_key(key_id=kid)

        self.assertFalse(ok_to)
        self.assertIn('tempo', msg_to.lower())
        self.assertEqual(live_calls, ['models/gemini-3.8-live'])
        self.assertTrue(self.config.pop_last_test_key_meta().get('auth_ok'))

        inv_live_calls = []

        def fake_invalid_client(*, api_key=None, http_options=None, **kwargs):
            class FakeClient:
                def __enter__(self_c):
                    @contextlib.asynccontextmanager
                    async def fake_live_connect(*, model=None, config=None):
                        inv_live_calls.append(model)
                        yield SimpleNamespace()

                    return SimpleNamespace(
                        models=SimpleNamespace(
                            list=lambda **kw: (_ for _ in ()).throw(RuntimeError('401 API_KEY_INVALID')),
                            generate_content=lambda **kw: SimpleNamespace(text='ok'),
                        ),
                        aio=SimpleNamespace(live=SimpleNamespace(connect=fake_live_connect)),
                    )

                def __exit__(self_c, *a):
                    pass

            return FakeClient()

        fake_genai_inv = SimpleNamespace(Client=fake_invalid_client)
        fake_google_inv = SimpleNamespace(genai=fake_genai_inv)
        with patch.dict(sys.modules, {'google': fake_google_inv, 'google.genai': fake_genai_inv}):
            ok_inv, msg_inv = self.config.test_api_key(key_id=kid)

        self.assertFalse(ok_inv)
        self.assertEqual(inv_live_calls, [])
        self.assertFalse(self.config.pop_last_test_key_meta().get('auth_ok'))
        self.assertEqual(self.config.get_config()['api_key_bank']['keys'][0]['status'], 'invalid')


if __name__ == '__main__':
    unittest.main()
