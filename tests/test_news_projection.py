import importlib
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class NewsProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'ELO_DATA_DIR': self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        elo_config = importlib.import_module('elo_config')
        elo_config.save_config({'permissions': {'internet': True}})
        self.tools = importlib.import_module('elo_tools')
        self.addCleanup(self.tools.set_news_hud_callback, None)

    def test_read_and_project_news_projects_all_fetched_articles_by_default(self):
        bing_articles = [
            {
                'title': f'Notícia Bing {i}',
                'body': f'Resumo detalhado da notícia {i}.',
                'url': f'https://news.example.com/bing-{i}',
                'source': 'TechBR',
                'date': '12/11/2026 às 14:00',
                'published_ts': 1000.0 + (10 - i),
                'image': f'https://cdn.example.com/img-{i}.jpg',
            }
            for i in range(1, 4)
        ]
        google_articles = [
            {
                'title': f'Notícia Google {i}',
                'body': f'Resumo Google da notícia {i}.',
                'url': f'https://news.example.com/google-{i}',
                'source': 'G1 Tech',
                'date': '12/11/2026 às 13:30',
                'published_ts': 990.0 + (10 - i),
                'image': f'https://cdn.example.com/gimg-{i}.jpg',
            }
            for i in range(1, 4)
        ]

        captured = []
        self.tools.set_news_hud_callback(captured.append)

        with patch.object(self.tools, '_fetch_bing_news_rss', return_value=bing_articles), \
                patch.object(self.tools, '_fetch_google_news_rss', return_value=google_articles), \
                patch.object(self.tools, '_fetch_hero_image_for_news', return_value='https://cdn.example.com/fallback.jpg'):
            report = self.tools.read_and_project_news(query='principais notícias do dia')

        self.assertEqual(len(captured), 1)
        payload = captured[0]
        self.assertIn('articles', payload)
        self.assertEqual(len(payload['articles']), 6)
        self.assertEqual(payload['total_articles'], 6)
        self.assertEqual(payload['projected_count'], 6)

        titles = [a['title'] for a in payload['articles']]
        for i in range(1, 4):
            self.assertIn(f'Notícia Bing {i}', titles)
            self.assertIn(f'Notícia Google {i}', titles)
            self.assertIn(f'Notícia Bing {i}', report)
            self.assertIn(f'Notícia Google {i}', report)

    def test_read_and_project_news_focuses_single_article_when_index_gt_1(self):
        bing_articles = [
            {
                'title': f'Matéria {i}',
                'body': f'Corpo {i}',
                'url': f'https://news.example.com/{i}',
                'source': 'Portal',
                'date': '12/11/2026',
                'published_ts': 2000.0 - i,
                'image': f'https://cdn.example.com/{i}.jpg',
            }
            for i in range(1, 5)
        ]

        captured = []
        self.tools.set_news_hud_callback(captured.append)

        with patch.object(self.tools, '_fetch_bing_news_rss', return_value=bing_articles), \
                patch.object(self.tools, '_fetch_google_news_rss', return_value=[]):
            self.tools.read_and_project_news(query='tecnologia', article_index=2)

        self.assertEqual(len(captured), 1)
        payload = captured[0]
        self.assertEqual(payload['article_index'], 2)
        self.assertEqual(payload['title'], 'Matéria 2')
        self.assertEqual(len(payload['articles']), 1)
        self.assertEqual(payload['articles'][0]['title'], 'Matéria 2')


class LiveBridgeHistoryGuardTests(unittest.TestCase):
    def test_live_bridge_wraps_restored_history_as_already_completed_context(self):
        ws = importlib.import_module('ws_server')
        from google.genai import types as genai_types

        raw_turns = [
            genai_types.Content(
                role='user',
                parts=[genai_types.Part.from_text(text='Toca Consciência Digital')],
            ),
            genai_types.Content(
                role='model',
                parts=[genai_types.Part.from_text(text='Tocando Consciência Digital!')],
            ),
        ]

        wrapped = ws._format_live_history_turns_as_completed_context(raw_turns)
        self.assertGreater(len(wrapped), len(raw_turns))
        self.assertEqual(wrapped[0].role, 'user')
        self.assertEqual(wrapped[1].role, 'model')
        intro_text = wrapped[0].parts[0].text
        self.assertIn('NÃO re-execute', intro_text)
        self.assertIn('nem chame ferramentas', intro_text)
        self.assertEqual(wrapped[-2:], raw_turns)
        self.assertEqual(ws._format_live_history_turns_as_completed_context([]), [])


if __name__ == '__main__':
    unittest.main()
