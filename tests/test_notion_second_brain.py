import asyncio
import queue
import unittest
from contextlib import nullcontext
from unittest import mock

import elo_notion_brain as brain


class NotionSecondBrainTests(unittest.TestCase):
    def setUp(self):
        self.old_connection = dict(brain._connection)
        self.old_queue = brain._callback_queue
        self.old_expected_state = brain._expected_oauth_state
        brain._callback_queue = queue.Queue(maxsize=1)
        brain._expected_oauth_state = ""

    def tearDown(self):
        brain._connection.update(self.old_connection)
        brain._callback_queue = self.old_queue
        brain._expected_oauth_state = self.old_expected_state

    def test_oauth_callback_requires_active_flow_and_supplies_state(self):
        brain._connection.update(status="connecting", error="")
        brain._expected_oauth_state = "csrf-state"
        status, _ = brain.receive_callback("code=auth-code&state=csrf-state&iss=https%3A%2F%2Fnotion.example")
        self.assertEqual(status, 200)
        self.assertEqual(brain._callback_queue.get_nowait(),
                         ("auth-code", "csrf-state", "", "https://notion.example"))

    def test_oauth_callback_rejects_wrong_state_without_poisoning_the_queue(self):
        brain._connection.update(status="connecting", error="")
        brain._expected_oauth_state = "expected-state"
        self.assertEqual(brain.receive_callback("code=fake&state=wrong-state")[0], 400)
        self.assertTrue(brain._callback_queue.empty())
        self.assertEqual(brain.receive_callback("code=valid&state=expected-state")[0], 200)
        self.assertEqual(brain._callback_queue.get_nowait(), ("valid", "expected-state", "", ""))

    def test_oauth_callback_rejects_unexpected_or_incomplete_return(self):
        brain._connection.update(status="disconnected", error="")
        self.assertEqual(brain.receive_callback("code=x&state=y")[0], 400)
        brain._connection.update(status="authorizing", error="")
        self.assertEqual(brain.receive_callback("code=x")[0], 400)

    def test_oauth_client_uses_native_loopback_and_no_client_secret(self):
        provider = asyncio.run(brain.oauth_provider(interactive=False))
        metadata = provider.context.client_metadata
        self.assertEqual(metadata.client_name, "ULTRON Neural")
        self.assertEqual(metadata.token_endpoint_auth_method, "none")
        self.assertTrue(str(metadata.redirect_uris[0]).startswith("http://127.0.0.1:"))

    def test_pull_imports_page_facts_without_clearing_local_facts(self):
        page = {"id": "page-id", "title": brain.PAGE_TITLE}
        with (
            mock.patch.object(brain, "_search_page", return_value=page),
            mock.patch.object(brain, "_page_markdown", return_value=(
                "<!-- ultron:approved-memory -->\n- **Cidade:** São Paulo\n- **Projeto:** ULTRON\n")),
            mock.patch("elo_memory.persona_scope", side_effect=lambda _persona: nullcontext()),
            mock.patch("elo_memory.import_facts", return_value={"imported": 1, "updated": 0, "skipped": 0}) as imported,
        ):
            result = brain.pull()
        self.assertEqual(result, {"imported": 2, "updated": 0, "skipped": 0})
        self.assertEqual(imported.call_count, 2)
        self.assertEqual(imported.call_args.args[0][0]["label"], "Cidade")

    def test_sync_merges_persona_facts_and_omits_secret_like_values(self):
        approved = {
            "Preferência": {"value": "Idioma português"},
            "API token": {"value": "token: abcdefghijk"},
        }
        with (
            mock.patch.object(brain, "_search_page", return_value=None),
            mock.patch("elo_memory.persona_scope", side_effect=lambda _persona: nullcontext()),
            mock.patch("elo_memory._approved_facts", return_value=approved),
            mock.patch.object(brain, "_create_or_replace_page") as save_page,
        ):
            result = brain.sync()
        self.assertEqual(result, {"updated": 1, "skipped": 0})
        markdown = save_page.call_args.args[0]
        self.assertIn("Idioma português", markdown)
        self.assertNotIn("token: abcdefghijk", markdown)
        self.assertEqual(markdown.count("**Preferência:**"), 1)
        self.assertIn(brain.MANAGED_FACTS_START, markdown)
        self.assertIn(brain.MANAGED_FACTS_END, markdown)

    def test_sync_preserves_manual_content_on_an_ultron_memory_page(self):
        page = {"id": "page-id", "title": brain.PAGE_TITLE}
        manual = (
            "<!-- ultron:approved-memory -->\n# ULTRON Neural — Memórias\n\n"
            "Anotação manual com **formatação**.\n\n- Item livre sem formato de fato.\n"
        )
        with (
            mock.patch.object(brain, "_search_page", return_value=page),
            mock.patch.object(brain, "_page_markdown", return_value=manual),
            mock.patch("elo_memory.persona_scope", side_effect=lambda _persona: nullcontext()),
            mock.patch("elo_memory._approved_facts", return_value={"Projeto": {"value": "ULTRON"}}),
            mock.patch.object(brain, "_create_or_replace_page") as save_page,
        ):
            brain.sync()
        markdown = save_page.call_args.args[0]
        self.assertIn("Anotação manual com **formatação**.", markdown)
        self.assertIn("- Item livre sem formato de fato.", markdown)
        self.assertIn(brain.MANAGED_FACTS_START, markdown)
        self.assertIn("- **Projeto:** ULTRON", markdown)


if __name__ == "__main__":
    unittest.main()
