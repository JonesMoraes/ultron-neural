"""
Testes unitários para o módulo elo_preference_cards (Cartões de Preferência Transparentes em Markdown).
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import elo_preference_cards


class TestPreferenceCards(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.pref_dir = Path(self.temp_dir.name) / "user_preferences"
        self.pref_dir.mkdir(parents=True, exist_ok=True)
        self.patcher = patch("elo_preference_cards.get_data_dir", return_value=Path(self.temp_dir.name))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_save_and_load_card(self):
        card = elo_preference_cards.save_preference_card(
            key="tema_editor",
            content="Dani prefere fontes monoespaçadas com tema escuro e fundo azul meia-noite.",
            category="design",
            tags=["ui", "editor"],
        )
        self.assertTrue(Path(card["path"]).exists())
        self.assertEqual(card["key"], "tema_editor")
        self.assertEqual(card["category"], "design")

        loaded = elo_preference_cards.load_preference_card("tema_editor")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["key"], "tema_editor")
        self.assertEqual(loaded["category"], "design")
        self.assertIn("Dani prefere fontes monoespaçadas", loaded["content"])

    def test_list_and_filter_cards(self):
        elo_preference_cards.save_preference_card("estilo_codigo", "Clean code em Python", category="dev")
        elo_preference_cards.save_preference_card("musica_foco", "Synthwave lo-fi instrumental", category="audio")

        all_cards = elo_preference_cards.list_preference_cards()
        self.assertEqual(len(all_cards), 2)

        dev_cards = elo_preference_cards.list_preference_cards(category="dev")
        self.assertEqual(len(dev_cards), 1)
        self.assertEqual(dev_cards[0]["key"], "estilo_codigo")

    def test_delete_card(self):
        elo_preference_cards.save_preference_card("temp_note", "Nota temporária", category="geral")
        self.assertIsNotNone(elo_preference_cards.load_preference_card("temp_note"))

        deleted = elo_preference_cards.delete_preference_card("temp_note")
        self.assertTrue(deleted)
        self.assertIsNone(elo_preference_cards.load_preference_card("temp_note"))

    def test_build_context_block_for_prompt(self):
        elo_preference_cards.save_preference_card("nome", "Chamar sempre de Dani", category="perfil")
        elo_preference_cards.save_preference_card("tom", "Respostas técnicas diretas e acolhedoras", category="voz")

        block = elo_preference_cards.build_preferences_context_block()
        self.assertIn("Preferências do Usuário (Cartões Transparentes)", block)
        self.assertIn("Chamar sempre de Dani", block)
        self.assertIn("Respostas técnicas diretas", block)

    def test_user_model_categories_keep_legacy_cards_compatible(self):
        elo_preference_cards.save_preference_card("legado", "Cartão anterior permanece legível", category="voz")
        project = elo_preference_cards.save_user_model_item(
            "Ultron Neural", "Implementação em andamento", category="project", tags=["ultron"]
        )
        decision = elo_preference_cards.save_user_model_item(
            "modelos de texto", "3.7 primary com fallback", category="decision"
        )
        self.assertEqual(project["category"], "project")
        self.assertEqual(decision["category"], "decision")
        cards = elo_preference_cards.list_preference_cards()
        self.assertEqual(len(cards), 3)
        block = elo_preference_cards.build_preferences_context_block()
        self.assertIn("### Projetos", block)
        self.assertIn("### Decisões", block)
        self.assertIn("### Cartões legados", block)
        self.assertIn("Cartão anterior permanece legível", block)

    def test_user_model_rejects_unknown_category(self):
        with self.assertRaises(ValueError):
            elo_preference_cards.save_user_model_item("x", "y", category="misc")


if __name__ == "__main__":
    unittest.main()
