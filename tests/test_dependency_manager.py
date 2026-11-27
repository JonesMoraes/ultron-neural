import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dependency_manager import DependencyManager


class DependencyManagerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.manager = DependencyManager(Path(folder.name), bundled=False)
        self.manager.check = Mock(return_value=[{"name": "Python", "ok": True, "detail": "OK"}])
        self.manager.install = Mock(return_value=[])

    def test_verify_does_not_install(self):
        result = self.manager.perform("verify")
        self.assertEqual(result["state"], "done")
        self.manager.install.assert_not_called()

    def test_repair_skips_healthy_environment_and_rechecks_after_changes(self):
        self.assertEqual(self.manager.perform("repair")["state"], "done")
        self.manager.install.assert_not_called()
        broken = [{"name": "Python", "ok": False, "detail": "Falha"}]
        self.manager.check.side_effect = [broken, [{"name": "Python", "ok": True, "detail": "OK"}]]
        result = self.manager.perform("repair")
        self.manager.install.assert_called_once_with("repair", broken)
        self.assertEqual(result["state"], "done")

    def test_install_reports_failures_without_claiming_success(self):
        self.manager.install.return_value = ["Não foi possível instalar Python."]
        result = self.manager.perform("install")
        self.assertEqual(result["state"], "attention")
        self.assertTrue(result["errors"])

    def test_installed_version_does_not_run_package_managers(self):
        self.manager.bundled = True
        self.manager.check.return_value = [{"name": "Python", "ok": False, "detail": "Falha"}]
        self.assertEqual(self.manager.perform("repair")["state"], "attention")
        self.manager.install.assert_not_called()

    def test_unknown_action_cannot_start_job(self):
        self.assertFalse(self.manager.dispatch(["install"])["ok"])
        self.assertEqual(self.manager.dispatch("status")["state"], "idle")

    def test_package_commands_use_project_manifests(self):
        manager = DependencyManager(self.manager.root, bundled=False)
        with patch.object(manager, "run", return_value=(0, "")) as execute, patch.object(
            manager, "npm", return_value=["node", "npm-cli.js"]
        ):
            self.assertEqual(manager.install("install", []), [])
        calls = [call.args for call in execute.call_args_list]
        self.assertIn("-r", calls[0][0])
        self.assertEqual(Path(calls[0][0][-1]).name, "requirements.txt")
        self.assertIn("ci", calls[1][0])
        self.assertIn("--ignore-scripts", calls[1][0])


if __name__ == "__main__":
    unittest.main()

