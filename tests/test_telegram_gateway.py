import unittest
from unittest.mock import patch

import elo_telegram_bot


class TelegramGatewayTests(unittest.TestCase):
    def test_authorization_requires_allowlisted_positive_user_id(self):
        self.assertTrue(elo_telegram_bot.is_authorized(42, {42}))
        self.assertFalse(elo_telegram_bot.is_authorized(7, {42}))
        self.assertFalse(elo_telegram_bot.is_authorized(None, {42}))
        self.assertFalse(elo_telegram_bot.is_authorized(0, {0}))

    def test_text_routes_through_shared_persona_chat(self):
        class Chat:
            def __init__(self):
                self.calls = []

            def ask(self, text):
                self.calls.append(text)
                return 'resposta'

        chat = Chat()
        with patch('ws_server._get_gemini_chat', return_value=chat) as get_chat:
            self.assertEqual(elo_telegram_bot.handle_text_message(' Olá ', 'jinx'), 'resposta')
        get_chat.assert_called_once_with('jinx')
        self.assertEqual(chat.calls, ['Olá'])

    def test_empty_text_is_not_sent_to_gemini(self):
        with patch('ws_server._get_gemini_chat') as get_chat:
            self.assertIn('mensagem', elo_telegram_bot.handle_text_message('  '))
        get_chat.assert_not_called()

    def test_disabled_when_credentials_or_allowlist_missing(self):
        with patch.object(elo_telegram_bot, '_credentials', return_value=('token', set())):
            self.assertFalse(elo_telegram_bot.start_service())

    def test_voice_size_limit(self):
        with self.assertRaises(ValueError):
            elo_telegram_bot._transcribe_voice(b'x' * (18 * 1024 * 1024 + 1))


if __name__ == '__main__':
    unittest.main()
