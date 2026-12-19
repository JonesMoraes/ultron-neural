import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
ISS_PATH = ROOT / "packaging" / "ultron.iss"


class InstallerScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = ISS_PATH.read_bytes()
        self.text = ISS_PATH.read_text(encoding="utf-8-sig")

    def test_single_installer_script_source(self) -> None:
        # O instalador oficial e packaging/ultron.iss (usado por GERAR-ULTRON.ps1).
        # Um segundo .iss na raiz com o mesmo AppId gerava pacote quebrado.
        self.assertFalse((ROOT / "installer.iss").exists())

    def test_script_is_utf8_with_bom_for_inno_setup(self) -> None:
        # Sem BOM o Inno Setup le o script como ANSI e quebra os acentos.
        self.assertTrue(self.raw.startswith(b"\xef\xbb\xbf"))

    def test_version_and_output_filename(self) -> None:
        self.assertIn('AppVersion "2.8', self.text)
        self.assertIn("OutputBaseFilename=Instalar_ULTRON_Neural-{#AppVersion}", self.text)

    def test_no_duplicate_root_start_menu_shortcut(self) -> None:
        lines = [line.strip() for line in self.text.splitlines()]
        duplicate_lines = [
            line
            for line in lines
            if re.match(r'^Name:\s*"\{autoprograms\}\\ULTRON Neural";', line)
        ]
        self.assertEqual(
            duplicate_lines,
            [],
            f"Atalho duplicado encontrado no Menu Iniciar: {duplicate_lines}",
        )
        self.assertIn(
            'Name: "{autoprograms}\\ULTRON Neural\\ULTRON Neural";',
            self.text,
        )

    def test_setup_detects_prior_install_and_prompts_clean_wipe(self) -> None:
        self.assertIn("function InitializeSetup(): Boolean;", self.text)
        self.assertIn("procedure CurStepChanged(CurStep: TSetupStep);", self.text)
        self.assertIn("_is1", self.text)
        self.assertIn("DisplayVersion", self.text)
        self.assertIn("UninstallString", self.text)
        self.assertIn(r"{localappdata}\EloCommercial", self.text)
        self.assertIn(r"{localappdata}\Programs\UltronNeural", self.text)
        self.assertIn(r"{localappdata}\Programs\EloNeural", self.text)  # instalacoes legadas
        self.assertIn("secrets.dpapi", self.text)
        self.assertIn("taskkill", self.text.lower())
        self.assertIn("ULTRON.exe", self.text)
        self.assertIn("Elo.exe", self.text)
        self.assertIn("app_profile", self.text)
        self.assertIn("DelTree(", self.text)
        self.assertIn("WizardSilent", self.text)

    def test_same_app_id_as_previous_builds(self) -> None:
        # Mesmo AppId do instalador antigo: permite detectar e atualizar instalacoes existentes.
        self.assertEqual(self.text.count("D8E5F921-9988-4F8A-A4E2-8BCDE1234567"), 2)

    def test_uninstall_preserves_data_unless_user_opts_in(self) -> None:
        self.assertIn("function InitializeUninstall(): Boolean;", self.text)
        self.assertIn("procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);", self.text)
        # A desinstalacao silenciosa nao pode abrir dialogo nem apagar dados.
        self.assertIn("UninstallSilent()", self.text)
        self.assertIn("CleanUserData := False;", self.text)

    def test_deltree_of_registered_install_dir_is_guarded(self) -> None:
        self.assertIn("IsUnderProgramsDir(DetectedInstallDir)", self.text)


if __name__ == "__main__":
    unittest.main()
