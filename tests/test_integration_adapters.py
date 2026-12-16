import unittest
from unittest.mock import patch

import elo_integration_tools as tools
from ultron_core.integrations import reasoning, telegram


class IntegrationAdapters(unittest.TestCase):
    def test_public_names_resolve_to_the_same_functions(self):
        for name in tools.__all__:
            adapter = reasoning if name == "consult_external_reasoning" else telegram
            self.assertIs(getattr(tools, name), getattr(adapter, name))

    @patch("elo_config._read_config_json", return_value={"permissions": {"internet": False}})
    def test_disabled_gateway_is_never_started_or_configured(self, config):
        with patch.dict("sys.modules", {"elo_telegram_bot": None}):
            self.assertIn("internet", tools.start_telegram_gateway())
            self.assertIn("internet", tools.configure_telegram("test", "1"))
