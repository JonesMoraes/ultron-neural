import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class LearningLoopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        from commercial_paths import get_data_dir
        self.data_patch = patch("elo_learning_loop.get_data_dir", return_value=Path(self.temp.name))
        self.data_patch.start()
        self.addCleanup(self.data_patch.stop)

    def test_extract_lesson_returns_proposal_without_saving(self):
        import elo_learning_loop as learning
        answer = {
            "lesson": {"name": "Revisão de PR", "description": "Revisar alterações antes do merge.",
                       "content": "Leia o diff e procure regressões.", "triggers": ["revisão", "pull request"]},
            "durable_preference": {"key": "respostas-diretas", "content": "Prefere respostas diretas.", "category": "style"},
        }
        with patch.object(learning, "_request_json", return_value=answer) as request:
            result = learning.extract_lesson([
                {"role": "user", "content": "Revise este diff."},
                {"role": "assistant", "content": "Encontrei uma regressão."},
            ])
        self.assertEqual(result["lesson"]["name"], "Revisão de PR")
        self.assertEqual(result["durable_preference"]["category"], "style")
        self.assertTrue(result["requires_user_confirmation"])
        request.assert_called_once()
        self.assertFalse((Path(self.temp.name) / "skills").exists())
        self.assertFalse((Path(self.temp.name) / "user_preferences").exists())

    def test_extract_lesson_redacts_keys_and_ignores_tool_messages(self):
        import elo_learning_loop as learning
        with patch.object(learning, "_request_json", return_value={"lesson": None, "durable_preference": None}) as request:
            self.assertIsNone(learning.extract_lesson([
                {"role": "tool", "content": "ignored"},
                {"role": "user", "content": "API_KEY=AIza" + "A" * 30},
            ]))
        prompt = request.call_args.args[0]
        self.assertNotIn("AIza" + "A" * 30, prompt)
        self.assertIn("[CREDENCIAL REDIGIDA]", prompt)

    def test_save_skill_writes_agent_skills_frontmatter_and_safe_slug(self):
        import elo_learning_loop as learning
        path = learning.save_as_skill("Revisão de Pull Request", "## Processo\n1. Leia o diff.", ["pull request", "revisão de código"])
        self.assertEqual(path.parent.name, "revisao-de-pull-request")
        raw = path.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith('---\nname: "revisao-de-pull-request"\ndescription: "'))
        self.assertIn('slash-command: "/revisao-de-pull-request"', raw)
        self.assertIn("## Quando usar", raw)
        self.assertEqual(learning.list_skills()[0]["command"], "/revisao-de-pull-request")
        with self.assertRaises(FileExistsError):
            learning.save_as_skill("Revisão de Pull Request", "Outra instrução")

    def test_named_bundle_and_stack_enforce_five_skill_limit(self):
        import elo_learning_loop as learning
        names = []
        for index in range(1, 6):
            path = learning.save_as_skill(f"Skill {index}", f"Instrução {index}")
            names.append(path.parent.name)
        bundle = learning.save_skill_bundle("rotina de engenharia", names)
        self.assertEqual(bundle, "bundle-rotina-de-engenharia")
        self.assertEqual(len(learning.resolve_skill_stack(bundle=bundle)), 5)
        with self.assertRaises(ValueError):
            learning.resolve_skill_stack(skill_names=names + [names[0]])
        with self.assertRaises(ValueError):
            learning.save_skill_bundle("bundle-grande", names + ["nao-existe"])

    def test_slash_commands_resolve_skills_and_keep_unrecognized_text(self):
        import elo_learning_loop as learning
        skill = learning.save_as_skill("Conferir logs", "1. Leia o log.\n2. Resuma o erro.")
        clean, context = learning.prepare_skill_commands(f"/{skill.parent.name} analise o erro")
        self.assertEqual(clean, "analise o erro")
        self.assertIn("Leia o log", context)
        original = "/comando-inexistente me ajude"
        self.assertEqual(learning.prepare_skill_commands(original), (original, ""))

    def test_durable_preference_detection_proposes_but_never_persists(self):
        import elo_learning_loop as learning
        candidate = learning.detect_durable_preference("De agora em diante, responda sempre com passos curtos.")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["category"], "style")
        self.assertFalse((Path(self.temp.name) / "user_preferences").exists())
        self.assertIsNone(learning.detect_durable_preference("Gostei dessa resposta."))

    def test_preference_confirmation_is_explicit_one_turn_and_persona_scoped(self):
        import elo_learning_loop as learning
        candidate = {"key": "tom-direto", "content": "Respostas diretas", "category": "style"}
        learning.set_pending_preference(candidate, "jinx")
        self.assertIsNone(learning.consume_preference_confirmation("talvez", "jinx"))
        self.assertIsNone(learning.consume_preference_confirmation("sim", "jinx"))
        learning.set_pending_preference(candidate, "elo")
        self.assertIsNone(learning.consume_preference_confirmation("sim", "jinx"))
        self.assertEqual(learning.consume_preference_confirmation("sim", "elo"), candidate)

    def test_detect_durable_project_and_decision_categories(self):
        import elo_learning_loop as learning
        project = learning.detect_durable_preference("De agora em diante, mantenha este projeto em andamento no contexto.")
        decision = learning.detect_durable_preference("Sempre use a arquitetura escolhida como padrão técnico.")
        self.assertEqual(project["category"], "project")
        self.assertEqual(decision["category"], "decision")

    def test_extract_lesson_rejects_non_list_triggers_safely(self):
        import elo_learning_loop as learning
        result = {
            "lesson": {"name": "Resumo", "description": "Guia", "content": "## Passos\nUse checklist.", "triggers": None},
            "durable_preference": None,
        }
        with patch.object(learning, "_request_json", return_value=result):
            extracted = learning.extract_lesson([{"role": "user", "content": "Reaproveite esta sequência."}])
        self.assertEqual(extracted["lesson"]["triggers"], [])

    def test_review_stages_preference_only_for_explicit_confirmation(self):
        import elo_learning_loop as learning
        import elo_memory
        result = {
            "lesson": None,
            "durable_preference": {"key": "tom", "content": "Prefere respostas concisas.", "category": "style"},
        }
        with patch.object(elo_memory, "get_current_session_turns", return_value=[{"role": "user", "content": "Revise o que aprendeu."}]), \
             patch.object(elo_memory, "current_persona", return_value="elo"), \
             patch.object(learning, "_request_json", return_value=result):
            proposal = json.loads(learning.review_current_conversation_for_learning())
        self.assertEqual(proposal["status"], "proposed")
        self.assertFalse((Path(self.temp.name) / "user_preferences").exists())
        self.assertEqual(learning.consume_preference_confirmation("sim", "elo")["key"], "tom")

    def test_refine_skill_preserves_agent_skills_frontmatter(self):
        import elo_learning_loop as learning
        path = learning.save_as_skill("Fluxo de teste", "## Passos\n1. Execute o teste.")
        with patch.object(learning, "_request_json", return_value={"body": "## Passos atualizados\n1. Execute o teste.\n2. Revise a saída."}):
            updated = learning.refine_skill("fluxo-de-teste", "Inclua a revisão da saída.")
        self.assertEqual(updated, path)
        raw = path.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith('---\nname: "fluxo-de-teste"'))
        self.assertIn("2. Revise a saída.", raw)


if __name__ == "__main__":
    unittest.main()
