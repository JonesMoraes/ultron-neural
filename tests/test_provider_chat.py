import unittest
from types import SimpleNamespace
from unittest.mock import patch

import elo_reasoning
import elo_memory
import ws_server


class ProviderChatTests(unittest.TestCase):
    @patch('elo_reasoning.requests.post')
    def test_openai_chat_uses_chat_completions_auth_model_and_message_order(self, post):
        post.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'choices': [{'message': {'content': 'Resposta'}}]},
        )
        history = [
            {'role': 'user', 'content': 'pergunta antiga'},
            {'role': 'assistant', 'content': 'resposta antiga'},
        ]
        self.assertEqual(elo_reasoning.chat_reply(
            'openai', {'key': 'sk-test-provider-key', 'model': 'gpt-4.1-mini'},
            'pergunta atual', 'ULTRON', history,
        ), 'Resposta')
        args, kwargs = post.call_args
        self.assertEqual(args[0], 'https://api.openai.com/v1/chat/completions')
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer sk-test-provider-key')
        body = kwargs['json']
        self.assertEqual(body['model'], 'gpt-4.1-mini')
        self.assertEqual([item['role'] for item in body['messages']], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(body['messages'][-1]['content'], 'pergunta atual')

    @patch('elo_reasoning.requests.post')
    def test_anthropic_chat_keeps_system_prompt_out_of_messages(self, post):
        post.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'content': [{'type': 'text', 'text': 'Olá'}]},
        )
        self.assertEqual(elo_reasoning.chat_reply(
            'anthropic', {'key': 'sk-ant-test-provider-key', 'model': 'claude-sonnet-4-6'},
            'oi', 'Jinx', [
                {'role': 'user', 'content': 'anterior'},
                {'role': 'assistant', 'content': 'resposta anterior'},
            ],
        ), 'Olá')
        body = post.call_args.kwargs['json']
        self.assertEqual(body['system'], 'Você é Jinx. Responda no idioma do usuário.')
        self.assertEqual([item['role'] for item in body['messages']], ['user', 'assistant', 'user'])

    @patch('elo_reasoning.requests.post')
    def test_chat_history_is_limited_to_fourteen_previous_turns(self, post):
        post.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'choices': [{'message': {'content': 'ok'}}]},
        )
        history = [
            {'role': 'user' if index % 2 == 0 else 'assistant', 'content': str(index)}
            for index in range(40)
        ]
        elo_reasoning.chat_reply('openai', {'key': 'sk-test', 'model': 'gpt-4.1-mini'}, 'agora', 'Elo', history)
        messages = post.call_args.kwargs['json']['messages']
        self.assertEqual(len(messages), 30)  # system + 14 turnos anteriores + usuário atual
        self.assertEqual(messages[1]['content'], '12')
        self.assertEqual(messages[-2]['content'], '39')

    @patch('elo_reasoning.requests.get')
    def test_openai_model_test_rejects_invalid_key_and_returns_sanitized_catalog(self, get):
        self.assertEqual(elo_reasoning.test_provider_key('openai', 'chave com espaço')[0], 400)
        get.return_value = SimpleNamespace(status_code=200, json=lambda: {
            'data': [{'id': 'gpt-4.1-mini'}, {'id': 'sk-test-hidden-secret'}],
        })
        status, result = elo_reasoning.test_provider_key('openai', 'sk-test-hidden-secret')
        self.assertEqual(status, 200)
        self.assertEqual(result['models'], [{'id': 'gpt-4.1-mini', 'name': 'gpt-4.1-mini'}])
        self.assertNotIn('sk-test-hidden-secret', str(result))

    @patch('elo_config.get_soul', return_value='Diretriz da persona')
    @patch('elo_config.get_provider_api_key', return_value='sk-test-persona-key')
    @patch('elo_reasoning.chat_reply', return_value='Resposta externa')
    @patch('elo_memory.record_turn')
    @patch('elo_memory.get_current_session_turns')
    def test_external_chat_uses_selected_persona_history_and_records_after_success(
        self, get_turns, record, reply, get_key, get_soul,
    ):
        turns = [
            {'role': 'user' if index % 2 == 0 else 'assistant', 'content': f'turno-{index}'}
            for index in range(32)
        ]
        get_turns.return_value = turns
        result = ws_server._external_provider_chat_reply(
            'openai', {'openai': {'model': 'gpt-4.1-mini'}}, 'mensagem atual', 'jinx',
        )
        self.assertEqual(result, 'Resposta externa')
        self.assertEqual(elo_memory.current_persona(), 'elo')  # scope was restored after request
        get_key.assert_called_once_with('openai')
        self.assertEqual(reply.call_args.args[1]['system_instruction'], 'Diretriz da persona\n\nResponda no idioma do usuário. A persona atual é jinx.')
        self.assertEqual(reply.call_args.kwargs['history'][0]['content'], 'turno-4')
        self.assertEqual(reply.call_args.kwargs['history'][-1]['content'], 'turno-31')
        self.assertEqual(record.call_args_list[0].args, ('user', 'mensagem atual'))
        self.assertEqual(record.call_args_list[1].args, ('assistant', 'Resposta externa'))

    @patch('elo_config.get_soul', return_value='Diretriz')
    @patch('elo_config.get_provider_api_key', return_value='sk-test-persona-key')
    @patch('elo_reasoning.chat_reply', side_effect=ValueError('provedor indisponível'))
    @patch('elo_memory.record_turn')
    @patch('elo_memory.get_current_session_turns', return_value=[])
    def test_external_chat_failure_does_not_record_a_partial_turn(
        self, get_turns, record, reply, get_key, get_soul,
    ):
        with self.assertRaisesRegex(ValueError, 'indisponível'):
            ws_server._external_provider_chat_reply(
                'anthropic', {'anthropic': {'model': 'claude-sonnet-4-6'}}, 'mensagem atual', 'elo',
            )
        record.assert_not_called()

    @patch('elo_config.get_provider_api_key', side_effect=AssertionError('chat key should not be auto-used by reasoning'))
    def test_chat_key_import_does_not_enable_external_reasoning_calls(self, get_key):
        result = elo_reasoning.consult('análise', {
            'enabled': True,
            'priority': 'anthropic',
            'anthropic': {'key': ''},
        })
        get_key.assert_not_called()
        self.assertIn('indisponíveis', result)


if __name__ == '__main__':
    unittest.main()
