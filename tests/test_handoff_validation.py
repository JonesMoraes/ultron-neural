"""Prova os validadores com contexto isolado, sem editar o checkout real."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent


class HandoffValidationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="ultron-handoff-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        paths = ["AGENTS.md", "CLAUDE.md", "HANDOFF.md", "docs/HANDOFF.md",
                 "docs/CHANGELOG_AGENTES.md", "docs/DECISOES.md", "docs/CAPACIDADES.md",
                 "scripts/handoff-check.py", "scripts/handoff-check.ps1"]
        paths += [f"{directory}/skills/{skill}/SKILL.md"
                  for directory in (".claude", ".agents") for skill in ("handoff", "retomar")]
        for name in paths:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.handoff = self.root / "docs/HANDOFF.md"
        self.env = {key: value for key, value in os.environ.items()
                    if key.upper() != "PSMODULEPATH"}
        self.env.update(PYTHONIOENCODING="utf-8", GIT_DIR=str(ROOT / ".git"),
                        GIT_WORK_TREE=str(self.root))
        self.commands = [[sys.executable, str(self.root / "scripts/handoff-check.py")]]
        if shutil.which("powershell"):
            self.commands.append(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                  "-File", str(self.root / "scripts/handoff-check.ps1")])

    def run_checks(self, expected, message=None, forbidden=None):
        for command in self.commands:
            with self.subTest(runtime=command[0]):
                result = subprocess.run(command, cwd=self.root, env=self.env, capture_output=True,
                                        text=True, encoding="utf-8", errors="replace", timeout=30)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if message:
                    self.assertIn(message, result.stdout)
                if forbidden:
                    self.assertNotIn(forbidden, result.stdout + result.stderr)

    def replace(self, pattern, value):
        text = self.handoff.read_text(encoding="utf-8")
        text, count = re.subn(pattern, lambda _: value, text, flags=re.MULTILINE)
        self.assertEqual(count, 1)
        self.handoff.write_text(text, encoding="utf-8")

    def test_existing_context_is_accepted(self):
        self.run_checks(0)

    def test_portuguese_word_todo_is_not_a_placeholder(self):
        self.handoff.write_text(self.handoff.read_text(encoding="utf-8") + "\nVerificar todo o contexto.\n",
                                encoding="utf-8")
        self.run_checks(0)

    def test_empty_metadata_is_rejected(self):
        self.replace(r"^- \*\*Agente:\*\*.*$", "- **Agente:**")
        self.run_checks(1, "Agente")

    def test_empty_section_is_rejected(self):
        self.replace(r"(?s)^## Objetivo da tarefa\n.*?(?=\n## )", "## Objetivo da tarefa\n")
        self.run_checks(1, "Objetivo da tarefa")

    def test_invalid_date_is_rejected(self):
        self.replace(r"^- \*\*Data/hora:\*\*.*$", "- **Data/hora:** ontem")
        self.run_checks(1, "Data/hora")

    def test_old_declared_date_is_detected_even_after_copy(self):
        self.replace(r"^- \*\*Data/hora:\*\*.*$", "- **Data/hora:** 2000-01-01 00:00")
        self.run_checks(0, "AVISO:")

    def test_secret_is_rejected_without_echoing_it(self):
        fake_secret = "sk-" + "x" * 30
        self.handoff.write_text(self.handoff.read_text(encoding="utf-8") + "\n" + fake_secret,
                                encoding="utf-8")
        self.run_checks(1, forbidden=fake_secret)

    @unittest.skipUnless(shutil.which("powershell"), "Hook exclusivo do PowerShell")
    def test_reminder_reports_invalid_context_as_json(self):
        self.replace(r"^- \*\*Agente:\*\*.*$", "- **Agente:**")
        result = subprocess.run(self.commands[-1] + ["-Lembrete"], cwd=self.root,
                                env=self.env,
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("systemMessage", json.loads(result.stdout))


if __name__ == "__main__":
    unittest.main()
