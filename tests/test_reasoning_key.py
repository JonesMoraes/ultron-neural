from types import SimpleNamespace
import unittest
from unittest.mock import patch

from elo_reasoning import test_provider_key

def response(status, data=None):
    return SimpleNamespace(status_code=status, json=lambda: {'data': data})

class ProviderTests(unittest.TestCase):
    @patch('elo_reasoning.requests.get')
    def test_openrouter_checks_auth_before_public_catalog(self, get):
        get.side_effect = [response(200), response(200, [{'id':'chat','name':'Chat'}])]
        self.assertEqual(test_provider_key('openrouter','mock-secret'),
                         (200, {'ok':True,'models':[{'id':'chat','name':'Chat'}]}))
        self.assertEqual(get.call_args_list[0].kwargs['headers']['Authorization'],'Bearer mock-secret')
        self.assertFalse(get.call_args_list[0].kwargs['allow_redirects'])

    @patch('elo_reasoning.requests.get')
    def test_groq_filters_non_chat_and_rejects_unauthorized(self, get):
        get.side_effect = [response(200,[{'id':'chat'},{'id':'whisper-large'},{'id':'inactive','active':False}]),response(401)]
        self.assertEqual(test_provider_key('groq','mock-secret')[1]['models'], [{'id':'chat','name':'chat'}])
        status, result = test_provider_key('groq','mock-secret')
        self.assertEqual(status,401)
        self.assertNotIn('mock-secret',str(result))
