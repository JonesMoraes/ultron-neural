import asyncio
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class LiveErrorTests(unittest.TestCase):
    def test_live_initialization_and_connection_failures_are_reported_without_private_details(self):
        with tempfile.TemporaryDirectory() as data, patch.dict(os.environ,{'ELO_DATA_DIR':data},clear=True):
            saved_ws = sys.modules.pop('ws_server', None)
            def _restore_ws_init():
                if saved_ws is None:
                    sys.modules.pop('ws_server', None)
                else:
                    sys.modules['ws_server'] = saved_ws
            self.addCleanup(_restore_ws_init)
            ws=importlib.import_module('ws_server')
            # Provider SDK boundary only; no real key, network, audio or tools.
            types=SimpleNamespace(**{name:(lambda **kwargs:SimpleNamespace(**kwargs)) for name in (
                'LiveConnectConfig','AudioTranscriptionConfig','SpeechConfig','VoiceConfig',
                'PrebuiltVoiceConfig','ContextWindowCompressionConfig','SlidingWindow')})
            class FailedConnection:
                async def __aenter__(self): raise RuntimeError('FICTIONAL_PRIVATE_VALUE')
                async def __aexit__(self,*args): pass
            genai=SimpleNamespace(Client=lambda **kwargs:SimpleNamespace(
                aio=SimpleNamespace(live=SimpleNamespace(connect=lambda **kwargs:FailedConnection()))))
            genai.types=types
            google=SimpleNamespace(genai=genai)
            chatbot=SimpleNamespace(load_env_file=lambda:os.environ.update(GEMINI_API_KEY='fixture-not-a-key'),
                                    load_system_prompt=lambda persona:'Neutral fixture')
            class Socket:
                request=SimpleNamespace(path='/?persona=elo')
                def __init__(self): self.messages=[]
                async def send(self,text): self.messages.append(json.loads(text))
            for stage in ('initialization','client','connect'):
                with self.subTest(stage=stage), patch.dict(sys.modules,{
                    'google':google,'google.genai':genai,'google.genai.types':types,
                    'chatbot_gemini_text':chatbot}), patch('elo_tools.get_all_tools',return_value=[]):
                    socket=Socket()
                    if stage=='initialization':
                        boundary=patch.object(chatbot,'load_env_file',side_effect=RuntimeError('FICTIONAL_PRIVATE_VALUE'))
                    elif stage=='client':
                        boundary=patch.object(genai,'Client',side_effect=RuntimeError('FICTIONAL_PRIVATE_VALUE'))
                    else:
                        boundary=patch.object(chatbot,'load_system_prompt',return_value='Neutral fixture')
                    with boundary, self.assertLogs(ws.logger,level='ERROR') as logs:
                        asyncio.run(ws._live_handler(socket))
                    errors=[m for m in socket.messages if m.get('type')=='error']
                    self.assertEqual(len(errors),1)
                    self.assertTrue(errors[0].get('message'))
                    self.assertNotIn('FICTIONAL_PRIVATE_VALUE',json.dumps(socket.messages))
                    self.assertNotIn('FICTIONAL_PRIVATE_VALUE','\n'.join(logs.output))
                    self.assertTrue(all(record.exc_info is None for record in logs.records))
                    self.assertEqual(ws._current_state,'idle')

    def test_live_rate_limit_reports_clear_message_without_private_details(self):
        with tempfile.TemporaryDirectory() as data, patch.dict(os.environ,{'ELO_DATA_DIR':data},clear=True):
            saved_ws = sys.modules.pop('ws_server', None)
            def _restore_ws_init():
                if saved_ws is None:
                    sys.modules.pop('ws_server', None)
                else:
                    sys.modules['ws_server'] = saved_ws
            self.addCleanup(_restore_ws_init)
            ws=importlib.import_module('ws_server')
            chatbot=SimpleNamespace(
                load_env_file=lambda:(_ for _ in ()).throw(RuntimeError('429 RESOURCE_EXHAUSTED: secret-live-quota')),
                load_system_prompt=lambda persona:'Neutral fixture',
            )
            class Socket:
                request=SimpleNamespace(path='/?persona=elo')
                def __init__(self): self.messages=[]
                async def send(self,text): self.messages.append(json.loads(text))
            socket=Socket()
            with patch.dict(sys.modules,{'chatbot_gemini_text':chatbot}), \
                    self.assertLogs(ws.logger,level='ERROR') as logs:
                asyncio.run(ws._live_handler(socket))
            errors=[m for m in socket.messages if m.get('type')=='error']
            self.assertEqual(len(errors),1)
            self.assertEqual(errors[0].get('code'),'rate_limit')
            self.assertIn('rate limit',errors[0].get('message','').lower())
            self.assertIn('sem cota',errors[0].get('message','').lower())
            self.assertIn('google',errors[0].get('message','').lower())
            self.assertNotIn('secret-live-quota',json.dumps(socket.messages))
            self.assertNotIn('secret-live-quota','\n'.join(logs.output))

    def test_live_failover_and_test_key_failure_emit_google_attribution_without_secrets(self):
        with tempfile.TemporaryDirectory() as data, patch.dict(os.environ, {'ELO_DATA_DIR': data}, clear=False):
            import elo_config
            import ws_server
            importlib.reload(elo_config)
            importlib.reload(ws_server)

            fake_req = SimpleNamespace(
                headers={'Content-Length': '2'},
                rfile=__import__('io').BytesIO(b'{}'),
                send_response=lambda code: None,
                send_header=lambda k, v: None,
                end_headers=lambda: None,
                wfile=__import__('io').BytesIO(),
            )
            injected = []
            with patch.object(elo_config, 'test_api_key', return_value=(False, 'Os servidores externos do Google Gemini estão sobrecarregados (503). Motor local do Elo operando normalmente.')), \
                 patch.object(ws_server, 'has_active_live_session', return_value=True), \
                 patch.object(ws_server, 'broadcast_live_turns_threadsafe', side_effect=lambda turns, **kw: injected.append((turns, kw)) or 1):
                ws_server._handle_api_config_test_key(fake_req)
            self.assertEqual(len(injected), 1)
            text_blob = injected[0][0][0].parts[0].text.lower()
            self.assertIn('google', text_blob)
            self.assertIn('elo', text_blob)
            self.assertIn('funcionando normalmente', text_blob)

            failover_payload = ws_server._build_failover_event({'label': 'Reserva', 'masked': 'AIza****1234'}, 'service_unavailable')
            self.assertTrue(failover_payload.get('message'))
            self.assertIn('google', failover_payload['message'].lower())
            self.assertIn('ultron', failover_payload['message'].lower())

if __name__=='__main__':unittest.main()
