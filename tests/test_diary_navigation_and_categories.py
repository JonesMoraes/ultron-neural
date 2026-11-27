import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class DiaryNavigationAndCategoriesTests(unittest.TestCase):
    def setUp(self):
        import elo_tools
        self.elo_tools = elo_tools
        self._orig_cb = elo_tools._on_diary_drawer_toggle
        self._orig_panel_cb = elo_tools._on_open_settings_panel
        self.mock_cb = MagicMock()
        self.mock_panel_cb = MagicMock()
        elo_tools.set_diary_drawer_toggle_callback(self.mock_cb)
        elo_tools.set_open_settings_panel_callback(self.mock_panel_cb)

    def tearDown(self):
        self.elo_tools.set_diary_drawer_toggle_callback(self._orig_cb)
        self.elo_tools.set_open_settings_panel_callback(self._orig_panel_cb)

    def test_toggle_diary_drawer_category_normalization(self):
        # Preferências
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="preferencias")
        self.assertIn("Preferências", res)
        self.mock_cb.assert_called_with(True, "preferencia", "")

        # Memórias
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="memórias")
        self.assertIn("Memórias", res)
        self.mock_cb.assert_called_with(True, "memoria", "")

        # Aprendizados
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="aprendizados")
        self.assertIn("Aprendizados", res)
        self.mock_cb.assert_called_with(True, "aprendizado", "")

        # Arquitetura
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="arquitetura")
        self.assertIn("Arquitetura", res)
        self.mock_cb.assert_called_with(True, "arquitetura", "")

        # Todas / default
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="todas")
        self.assertIn("Diário Neural", res)
        self.mock_cb.assert_called_with(True, "all", "")

    def test_toggle_diary_drawer_search_query(self):
        res = self.elo_tools.toggle_diary_drawer(open_drawer=True, category="memoria", search_query="aniversário")
        self.assertIn("Memórias", res)
        self.mock_cb.assert_called_with(True, "memoria", "aniversário")

    def test_toggle_diary_drawer_close(self):
        res = self.elo_tools.toggle_diary_drawer(open_drawer=False)
        self.assertIn("recolhido", res.lower())
        self.mock_cb.assert_called_with(False, "all", "")

    def test_open_settings_panel_routes_diary_tabs(self):
        # Calling open_settings_panel with tab='preferencias' should route to diary drawer
        res = self.elo_tools.open_settings_panel(tab="preferencias")
        self.assertIn("Preferências", res)
        self.mock_cb.assert_called_with(True, "preferencia", "")

        # Calling open_settings_panel with tab='memoria'
        res = self.elo_tools.open_settings_panel(tab="memoria")
        self.assertIn("Memórias", res)
        self.mock_cb.assert_called_with(True, "memoria", "")

        # Calling open_settings_panel with tab='diario'
        res = self.elo_tools.open_settings_panel(tab="diario")
        self.assertIn("Diário Neural", res)
        self.mock_cb.assert_called_with(True, "all", "")

        # Regular settings tab should NOT route to diary
        self.mock_cb.reset_mock()
        res = self.elo_tools.open_settings_panel(tab="voice")
        self.assertNotIn("Diário", res)
        self.mock_cb.assert_not_called()
        self.mock_panel_cb.assert_called()

    def test_infer_action_effect_labels(self):
        infer = self.elo_tools._resolve_tool_effect
        act, ok, label = infer("toggle_diary_drawer", (), {"open_drawer": True, "category": "preferencia"})
        self.assertEqual(act, "diary_open")
        self.assertTrue(ok)
        self.assertEqual(label, "Diário: Preferências")

        act, ok, label = infer("toggle_diary_drawer", (), {"open_drawer": True, "category": "memoria"})
        self.assertEqual(label, "Diário: Memórias")

        act, ok, label = infer("toggle_diary_drawer", (), {"open_drawer": True, "category": "aprendizado"})
        self.assertEqual(label, "Diário: Aprendizados")

        act, ok, label = infer("toggle_diary_drawer", (), {"open_drawer": True, "category": "arquitetura"})
        self.assertEqual(label, "Diário: Arquitetura")

        act, ok, label = infer("toggle_diary_drawer", (), {"open_drawer": False})
        self.assertEqual(act, "diary_close")
        self.assertEqual(label, "Fechar Diário")

    def test_aliases_and_policy(self):
        import tool_policy
        self.assertIn("toggle_diary_drawer", tool_policy.SAFE_LOCAL)
        self.assertIn("open_diary_drawer", tool_policy.SAFE_LOCAL)
        self.assertIn("navigate_diary", tool_policy.SAFE_LOCAL)
        self.assertIn("open_diary_drawer", self.elo_tools.TOOL_REGISTRY)
        self.assertIn("navigate_diary", self.elo_tools.TOOL_REGISTRY)


if __name__ == "__main__":
    unittest.main()
