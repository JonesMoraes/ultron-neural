import asyncio
from concurrent.futures import ThreadPoolExecutor
import importlib
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class ChatMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'ELO_DATA_DIR': self.temp.name}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        google = ModuleType('google')
        genai = ModuleType('google.genai')
        types = ModuleType('google.genai.types')
        types.GenerateContentConfig = lambda **kw: kw
        google.genai = genai
        genai.types = types
        websockets = ModuleType('websockets')
        server = ModuleType('websockets.server')
        server.WebSocketServerProtocol = object
        modules = patch.dict(sys.modules, {'google': google, 'google.genai': genai,
                            'google.genai.types': types, 'websockets': websockets,
                            'websockets.server': server})
        modules.start()
        self.addCleanup(modules.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_memory', 'elo_config', 'commercial_paths', 'personas',
                         'chatbot_gemini_text', 'ws_server', 'elo_diary')
        }
        def _restore_modules():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore_modules)
        self.memory = importlib.import_module('elo_memory')
        self.chat = importlib.import_module('chatbot_gemini_text')
        self.ws = importlib.import_module('ws_server')

    def test_prompt_reads_only_selected_persona_memory(self):
        with self.memory.persona_scope('maya'):
            self.memory.record_turn('user', 'memoria-privada-maya')
        self.assertIn('memoria-privada-maya', self.chat.load_system_prompt('maya'))
        self.assertNotIn('memoria-privada-maya', self.chat.load_system_prompt('elo'))

    def test_text_chat_records_user_assistant_and_tool_in_same_persona(self):
        chat = object.__new__(self.chat.GeminiTextChat)
        chat.persona = 'maya'
        chat.history = []
        def reply(text):
            self.memory.record_turn('assistant', 'nota-ferramenta-maya')
            return SimpleNamespace(text='resposta-maya')
        chat.chat = SimpleNamespace(send_message=reply)
        chat.ask('pergunta-maya')
        with self.memory.persona_scope('maya'):
            self.assertEqual(len(self.memory.get_current_session_turns()), 3)
        self.assertEqual(self.memory.get_current_session_turns(), [])

    def test_live_route_binds_memory_context(self):
        async def fake_live(ws):
            self.memory.record_turn('user', 'live-maya')
        ws = SimpleNamespace(request=SimpleNamespace(path='/?persona=maya'))
        with patch.object(self.ws, '_live_handler_scoped', fake_live):
            asyncio.run(self.ws._live_handler(ws))
        with self.memory.persona_scope('maya'):
            self.assertEqual(self.memory.get_current_session_turns()[0]['content'], 'live-maya')
        self.assertEqual(self.memory.get_current_session_turns(), [])

    def test_http_recent_history_uses_requested_persona(self):
        with self.memory.persona_scope('maya'):
            self.memory.record_turn('user', 'historico-http-maya')
        handler = SimpleNamespace(path='/api/memory/recent?persona=maya')
        with patch.object(self.ws, '_json_response') as response:
            self.ws._handle_api_memory_recent(handler)
            self.assertEqual(response.call_args.args[1], 200)
            self.assertEqual(response.call_args.args[2]['turns'][0]['text'], 'historico-http-maya')
            handler.path = '/api/memory/recent?persona=elo'
            self.ws._handle_api_memory_recent(handler)
            self.assertEqual(response.call_args.args[2]['turns'], [])

    def test_chat_cache_initializes_and_reuses_each_persona(self):
        tools = MagicMock()
        with patch.dict(sys.modules, {'elo_tools': tools}), patch.object(
                self.chat, 'GeminiTextChat', side_effect=lambda p: SimpleNamespace(persona=p)) as factory:
            elo = self.ws._get_gemini_chat('elo')
            maya = self.ws._get_gemini_chat('maya')
            self.assertIs(self.ws._get_gemini_chat('elo'), elo)
            self.assertIs(self.ws._get_gemini_chat('maya'), maya)
            self.assertEqual(factory.call_count, 2)

    def test_saving_configuration_discards_stale_text_chats(self):
        self.ws._gemini_chat['elo'] = SimpleNamespace(persona='elo')
        self.ws._gemini_chat['maya'] = SimpleNamespace(persona='maya')
        with patch.object(self.ws, '_read_json_body', return_value={'agent_name': 'Orion'}), \
                patch.object(self.ws, '_json_response') as response:
            self.ws._handle_api_config_save(SimpleNamespace())
        self.assertEqual(response.call_args.args[1], 200)
        self.assertEqual(self.ws._gemini_chat, {})

    def test_diary_http_list_and_note_select_request_persona(self):
        sys.modules.pop('elo_diary', None)
        diary = importlib.import_module('elo_diary')
        with self.memory.persona_scope('maya'):
            note = diary.create_diary_entry('Only Maya', 'maya-http-private')
        handler = SimpleNamespace(path='/api/diary?persona=elo')
        with patch.object(self.ws, '_json_response') as output:
            self.ws._handle_api_diary_list(handler)
            self.assertEqual(output.call_args.args[2]['count'], 0)
            handler.path = '/api/diary?persona=maya'
            self.ws._handle_api_diary_list(handler)
            self.assertEqual(output.call_args.args[2]['notes'][0]['filename'], note['filename'])
            handler.path = '/api/diary/note?persona=maya&file=' + note['filename']
            self.ws._handle_api_diary_note(handler)
            self.assertIn('maya-http-private', output.call_args.args[2]['content'])

    def test_diary_folder_http_selects_persona_without_opening_real_explorer(self):
        handler = SimpleNamespace(path='/api/diary/open-folder?persona=maya')
        with patch.object(self.ws.os, 'startfile', create=True) as opened, \
                patch.object(self.ws, '_json_response') as output:
            self.ws._handle_api_diary_open_folder(handler)
        self.assertEqual(Path(output.call_args.args[2]['path']).parts[-2:], ('diario', 'maya'))
        self.assertEqual(Path(opened.call_args.args[0]).parts[-2:], ('diario', 'maya'))

    def test_sdk_tool_worker_keeps_constructor_persona(self):
        def tool_note(message: str) -> str:
            self.memory.record_turn('assistant', message)
            return message
        tools = SimpleNamespace(get_all_tools=lambda: [tool_note])
        create = MagicMock(return_value=SimpleNamespace())
        client = SimpleNamespace(chats=SimpleNamespace(create=create))
        def read_history(**kwargs):
            return self.memory.get_current_session_turns()
        with self.memory.persona_scope('maya'):
            self.memory.record_turn('user', 'historico-maya')
        with patch.dict(os.environ, {'GOOGLE_API_KEY': 'fake-key-no-network'}), \
                patch.dict(sys.modules, {'elo_tools': tools}), \
                patch.object(self.chat, 'load_env_file'), \
                patch.object(self.chat.genai, 'Client', return_value=client, create=True), \
                patch.object(self.memory, 'get_history_for_gemini', side_effect=read_history):
            chat = self.chat.GeminiTextChat('maya')
        self.assertEqual(create.call_args.kwargs['history'][0]['content'], 'historico-maya')
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(chat.tools[0], 'nota-em-thread').result()
        with self.memory.persona_scope('maya'):
            self.assertEqual(len(self.memory.get_current_session_turns()), 2)
        self.assertEqual(self.memory.get_current_session_turns(), [])

    def test_private_events_reach_only_the_subscribed_persona(self):
        import json
        class Client:
            def __init__(self, persona):
                self.request = SimpleNamespace(path='/?persona=' + persona)
                self.sent = []
                self.closed = asyncio.Event()
            async def send(self, message):
                self.sent.append(json.loads(message))
            async def wait_closed(self):
                await self.closed.wait()
        async def scenario():
            elo, maya = Client('elo'), Client('maya')
            handlers = [asyncio.create_task(self.ws._handler(c)) for c in (elo, maya)]
            await asyncio.sleep(0)
            self.ws._loop = asyncio.get_running_loop()
            try:
                with self.memory.persona_scope('maya'):
                    self.ws.send_event({'type':'diary_hud', 'entry':{'title':'maya-private'}})
                with self.memory.persona_scope('elo'):
                    self.ws.send_event({'type':'diary_updated'})
                await asyncio.sleep(0.02)
                self.assertEqual([e['type'] for e in elo.sent if 'type' in e], ['diary_updated'])
                self.assertEqual([e['type'] for e in maya.sent if 'type' in e], ['diary_hud'])
                self.assertEqual(maya.sent[-1]['persona'], 'maya')
            finally:
                elo.closed.set(); maya.closed.set()
                await asyncio.gather(*handlers)
                self.ws._loop = None
            self.assertEqual(self.ws._clients, set())
        asyncio.run(scenario())


if __name__ == '__main__':
    unittest.main()
