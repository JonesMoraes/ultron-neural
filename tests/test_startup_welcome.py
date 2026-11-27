import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import startup_welcome


class StartupWelcomeTests(unittest.TestCase):
    def test_exact_previous_session_and_launch_only_once(self):
        stamp = dt.datetime(2026,11,25,20,6)
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, patch('startup_welcome.get_data_dir', return_value=Path(folder)):
            startup_welcome.prepare(stamp - dt.timedelta(hours=2))
            startup_welcome.prepare(stamp)
            items = [
                {'timestamp':'2026-11-25T14:00:00','role':'user','content':'sessão antiga'},
                {'timestamp':'2026-11-25T19:00:00','role':'user','content':'[Live] planejar a semana'},
                {'timestamp':'2026-11-25T19:01:00','role':'assistant','content':'[Voz Live] montamos uma lista'},
                {'timestamp':'2026-11-25T20:07:00','role':'user','content':'sessão de agora'},
            ]
            with patch('elo_memory.get_current_session_turns',return_value=items):
                prompt = startup_welcome.claim('elo',now=stamp)
                self.assertIn('quarta-feira, 25 de novembro de 2026',prompt)
                self.assertIn('20:06',prompt)
                self.assertIn('planejar a semana',prompt)
                self.assertIn('montamos uma lista',prompt)
                self.assertNotIn('sessão antiga',prompt)
                self.assertNotIn('sessão de agora',prompt)
                self.assertIsNone(startup_welcome.claim('maya',now=stamp))
                startup_welcome.allow_retry()
                self.assertIsNotNone(startup_welcome.claim('elo',now=stamp))

    def test_empty_history_is_explicit(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, patch('startup_welcome.get_data_dir',return_value=Path(folder)), patch('elo_memory.get_current_session_turns',return_value=[]):
            startup_welcome.prepare(dt.datetime(2026,11,25,20))
            self.assertIn('Nenhuma atividade anterior disponível',startup_welcome.claim('elo'))

class StartupLiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_sends_welcome_once_without_creating_a_memory_turn(self):
        import asyncio
        import json
        from contextlib import asynccontextmanager
        from types import SimpleNamespace
        from google.genai import types
        import ws_server

        class Browser:
            def __init__(self):
                self.events = []

            async def send(self, raw):
                self.events.append(json.loads(raw))

            async def __aiter__(self):
                await asyncio.sleep(60)
                if False:
                    yield None

        class Upstream:
            def __init__(self):
                self.texts = []
                self.tool_replies = []

            async def send_realtime_input(self, *, text):
                self.texts.append(text)

            async def send_tool_response(self, *, function_responses):
                self.tool_replies.extend(function_responses)

            async def receive(self):
                if self.texts:
                    yield types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[
                        types.FunctionCall(id='x',name='get_current_time',args={}),
                    ]))
                    yield types.LiveServerMessage(server_content=types.LiveServerContent(
                        model_turn=types.Content(parts=[
                            types.Part.from_bytes(data=b'\x00\x00',mime_type='audio/pcm;rate=24000'),
                            types.Part.from_text(text='Bem-vindo de volta!'),
                        ]), turn_complete=True,
                    ))
                yield types.LiveServerMessage(go_away=types.LiveServerGoAway())

        @asynccontextmanager
        async def connect(**kwargs):
            yield next(connections)

        first, second = Upstream(), Upstream()
        connections = iter((first, second))
        client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))
        browser = Browser()
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, patch('startup_welcome.get_data_dir', return_value=Path(folder)), patch('elo_memory.get_current_session_turns', return_value=[]), patch('elo_memory.record_turn') as record, patch('elo_tools.duck_spotify'), patch('elo_quota_sentinel.record_request'):
            startup_welcome.prepare(dt.datetime(2026,11,25,20))
            await ws_server._run_live_session_once(browser,client,'test-model',None,'elo','test-voice')
            await ws_server._run_live_session_once(browser,client,'test-model',None,'elo','test-voice',is_reconnect=True)
            self.assertEqual(len(first.texts),1)
            self.assertIn('ABERTURA AUTOMÁTICA',first.texts[0])
            self.assertEqual(len(first.tool_replies),1)
            self.assertEqual(second.texts,[])
            self.assertTrue(any(event['type']=='audio' for event in browser.events),browser.events)
            record.assert_not_called()
