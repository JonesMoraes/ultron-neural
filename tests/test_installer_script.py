import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
ISS_PATH = ROOT / "installer.iss"


class InstallerScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = ISS_PATH.read_text(encoding="utf-8")

    def test_version_and_output_filename_updated_to_2_7(self) -> None:
        self.assertTrue('MyAppVersion "2.7' in self.text or 'MyAppVersion "2.8' in self.text)
        self.assertTrue(
            "OutputBaseFilename={#OutputFileName}" in self.text
            or "OutputBaseFilename=Instalar_Elo_v2.7" in self.text
            or 'OutputFileName "Instalar_Elo_v2.7' in self.text
            or 'OutputFileName "Instalar_Elo_v2.8' in self.text
        )

    def test_no_duplicate_root_start_menu_shortcut(self) -> None:
        lines = [line.strip() for line in self.text.splitlines()]
        duplicate_lines = [
            line
            for line in lines
            if re.match(r'^Name:\s*"\{autoprograms\}\\\{#MyAppName\}";', line)
        ]
        self.assertEqual(
            duplicate_lines,
            [],
            f"Atalho duplicado encontrado no Menu Iniciar: {duplicate_lines}",
        )
        self.assertIn(
            'Name: "{autoprograms}\\{#MyAppName}\\{#MyAppName}";',
            self.text,
        )

    def test_setup_detects_prior_install_and_prompts_clean_wipe(self) -> None:
        self.assertIn("function InitializeSetup(): Boolean;", self.text)
        self.assertIn("procedure CurStepChanged(CurStep: TSetupStep);", self.text)
        self.assertIn("_is1", self.text)
        self.assertIn("DisplayVersion", self.text)
        self.assertIn("UninstallString", self.text)
        self.assertIn(r"{localappdata}\EloCommercial", self.text)
        self.assertIn(r"{localappdata}\Programs\EloNeural", self.text)
        self.assertIn("secrets.dpapi", self.text)
        self.assertIn("taskkill", self.text.lower())
        self.assertIn("elo.exe", self.text.lower())
        self.assertIn("app_profile", self.text)
        self.assertIn("DelTree(", self.text)
        self.assertIn("WizardSilent", self.text)


if __name__ == "__main__":
    unittest.main()
