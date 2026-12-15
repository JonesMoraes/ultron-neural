import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class AppLauncherAndFilesystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        test_env = {"ELO_DATA_DIR": self.temp.name}
        if os.name == "nt" and os.environ.get("SYSTEMROOT"):
            test_env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ("elo_tools", "elo_config", "commercial_paths")
        }
        import elo_config
        import elo_tools

        elo_config.save_config(
            {
                "permissions": {"files": True, "computer": True, "browser": True},
                "allowed_paths": [],
            }
        )
        self.tools = elo_tools
        self.home = Path(self.temp.name) / "Home"
        self.desk = self.home / "Desktop"
        self.docs = self.home / "Documents"
        self.downloads = self.home / "Downloads"
        self.pictures = self.home / "Pictures"
        self.music = self.home / "Music"
        self.videos = self.home / "Videos"
        for d in (self.desk, self.docs, self.downloads, self.pictures, self.music, self.videos):
            d.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    # ── Filesystem safety & folder resolution tests ──────────────────────────

    def test_move_or_rename_same_file_does_not_delete_data(self):
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            note = self.desk / "contrato.txt"
            note.write_text("conteudo importante", encoding="utf-8")

            res = self.tools.move_or_rename("Desktop/contrato.txt", "Desktop/contrato.txt")
            self.assertTrue(note.exists(), "Arquivo foi destruído em move_or_rename para o mesmo caminho!")
            self.assertEqual(note.read_text(encoding="utf-8"), "conteudo importante")
            self.assertNotIn("FileNotFoundError", res)

            # Moving file into the exact folder where it already resides must NOT delete it either
            res2 = self.tools.move_or_rename("Desktop/contrato.txt", "Desktop")
            self.assertTrue(note.exists(), "Arquivo foi destruído ao mover para a própria pasta pai!")
            self.assertEqual(note.read_text(encoding="utf-8"), "conteudo importante")
            self.assertNotIn("FileNotFoundError", res2)

    def test_move_or_rename_blocks_moving_folder_into_itself_and_protected_dirs(self):
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            proj = self.desk / "ProjetoX"
            (proj / "sub").mkdir(parents=True)
            marker = proj / "dados.txt"
            marker.write_text("seguro", encoding="utf-8")

            res_self = self.tools.move_or_rename(str(proj), str(proj / "sub" / "ProjetoX"))
            self.assertTrue(res_self.startswith("Erro:"), res_self)
            self.assertTrue(marker.exists())

            res_prot = self.tools.move_or_rename("Desktop", str(self.docs / "DesktopMovido"))
            self.assertTrue(res_prot.startswith("Erro"), res_prot)
            self.assertTrue(self.desk.exists())

    def test_copy_file_or_folder_blocks_self_copy_and_subfolder_recursion(self):
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            proj = self.desk / "PastaCopia"
            (proj / "interna").mkdir(parents=True)
            (proj / "a.txt").write_text("abc", encoding="utf-8")

            res_rec = self.tools.copy_file_or_folder(str(proj), str(proj / "interna"))
            self.assertTrue(res_rec.startswith("Erro:"), res_rec)

            f = self.desk / "solo.txt"
            f.write_text("ok", encoding="utf-8")
            res_same = self.tools.copy_file_or_folder(str(f), str(f))
            self.assertTrue(res_same.startswith("Erro:"), res_same)
            self.assertEqual(f.read_text(encoding="utf-8"), "ok")

    def test_resolve_system_path_and_create_folder_support_all_user_folders(self):
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            self.assertEqual(self.tools.resolve_system_path("Documentos/Faturas"), (self.docs / "Faturas").resolve())
            self.assertEqual(self.tools.resolve_system_path("Downloads/Clips"), (self.downloads / "Clips").resolve())
            self.assertEqual(self.tools.resolve_system_path("Imagens/Capas"), (self.pictures / "Capas").resolve())
            self.assertEqual(self.tools.resolve_system_path("Músicas/Beats"), (self.music / "Beats").resolve())
            self.assertEqual(self.tools.resolve_system_path("Vídeos/Edits"), (self.videos / "Edits").resolve())

            res = self.tools.create_folder("Documentos/Contratos_2026")
            self.assertTrue(res.startswith("Sucesso:"), res)
            self.assertTrue((self.docs / "Contratos_2026").is_dir())

    def test_resolve_system_path_still_enforces_allowed_paths_on_user_folder_aliases(self):
        import elo_config

        allowed = self.desk / "SoAqui"
        allowed.mkdir()
        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(allowed)]})
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            with self.assertRaises(PermissionError):
                self.tools.resolve_system_path("Documentos/Bloqueado")

    def test_find_file_in_user_dirs_rejects_result_outside_allowed_paths(self):
        import elo_config

        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(self.docs)]})
        (self.downloads / "fora_do_escopo.txt").write_text("conteudo", encoding="utf-8")
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            with self.assertRaises(PermissionError) as ctx:
                self.tools.find_file_in_user_dirs("fora_do_escopo.txt")
        self.assertIn("fora das pastas autorizadas", str(ctx.exception))

    def test_direct_recent_and_folder_launch_respect_current_roots(self):
        import elo_config

        target = self.downloads / "recente.txt"
        target.touch()
        elo_config.save_config({"allowed_paths": [str(self.docs)]})
        with patch.object(self.tools, "_LAST_LOCAL_MEDIA_PATH", target), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "launch_file_on_windows") as launch, \
             patch.object(self.tools, "launch_on_user_desktop") as desktop:
            for action, value in (
                (self.tools.open_system_target, str(target)),
                (self.tools.open_system_target, str(self.downloads)),
                (self.tools.open_system_target, "arquivo"),
                (self.tools.open_application, "arquivo"),
                (self.tools.open_application, "downloads"),
            ):
                with self.subTest(action=action.__name__, value=value):
                    self.assertIn("fora das pastas autorizadas", action(value))
            launch.assert_not_called()
            desktop.assert_not_called()

    def test_browser_local_url_checks_decoded_path_before_launch(self):
        import elo_config

        elo_config.save_config({"allowed_paths": [str(self.docs)]})
        allowed = self.docs / "texto com espaço.txt"
        allowed.touch()
        with patch.object(self.tools, "_check_recent_launch_guard", return_value="ok") as guard, \
             patch.object(self.tools, "launch_on_user_desktop") as launch:
            for url in ("file://server/share/test", "file:relative", "file:////server/share",
                        self.docs.as_uri() + "/%2e%2e/Downloads/test.txt"):
                with self.subTest(url=url):
                    self.assertIn("Erro:", self.tools.open_browser_url(url))
            guard.assert_not_called()
            self.assertIn("Sucesso:", self.tools.open_browser_url(allowed.as_uri()))
            guard.assert_called_once_with(allowed.resolve().as_uri())
            elo_config.save_config({"permissions": {"files": False, "browser": True}})
            self.assertIn("não habilitado", self.tools.open_browser_url(allowed.as_uri()))
            launch.assert_not_called()

    def test_find_file_in_user_dirs_returns_path_inside_allowed_root(self):
        import elo_config

        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(self.downloads)]})
        target = self.downloads / "permitido.txt"
        target.write_text("ok", encoding="utf-8")
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            found = self.tools.find_file_in_user_dirs("permitido.txt")
        self.assertEqual(found, target.resolve())

    def test_find_file_in_user_dirs_requires_files_permission(self):
        import elo_config

        elo_config.save_config({"permissions": {"files": False}, "allowed_paths": []})
        (self.downloads / "qualquer.txt").write_text("x", encoding="utf-8")
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            with self.assertRaises(PermissionError) as ctx:
                self.tools.find_file_in_user_dirs("qualquer.txt")
        self.assertIn("Acesso a arquivos não habilitado", str(ctx.exception))

    def test_read_file_does_not_fall_back_to_unallowed_user_dirs(self):
        import elo_config

        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(Path.cwd().resolve())]})
        (self.downloads / "segredo_teste.txt").write_text("conteudo_sensivel", encoding="utf-8")
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            res = self.tools.read_file("segredo_teste.txt")
        self.assertIn("Caminho fora das pastas autorizadas", res)
        self.assertNotIn("conteudo_sensivel", res)

    def test_preview_and_open_rejects_unallowed_path_before_reading(self):
        import elo_config

        elo_config.save_config({"permissions": {"files": True}, "allowed_paths": [str(self.docs)]})
        (self.downloads / "foto_teste.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home):
            res = self.tools.preview_and_open_local_file("foto_teste.png", open_file=False)
        self.assertIn("Caminho fora das pastas autorizadas", res)
        self.assertNotIn("MINIATURA HOLOGRÁFICA", res)

    # ── App Launcher tests ───────────────────────────────────────────────────

    def test_open_application_never_launches_uninstaller_or_manual_over_real_app(self):
        sm_dir = self.home / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        (sm_dir / "Filmora").mkdir(parents=True)
        # Alphabetically BEFORE the real app shortcut
        uninstall_lnk = sm_dir / "Filmora" / "Desinstalar Wondershare Filmora 13.lnk"
        manual_lnk = sm_dir / "Filmora" / "Ajuda Filmora Manual.lnk"
        real_lnk = sm_dir / "Filmora" / "Wondershare Filmora 13.lnk"
        for p in (uninstall_lnk, manual_lnk, real_lnk):
            p.write_bytes(b"lnk")

        launched_items = []

        def fake_launch_file(item):
            launched_items.append(Path(item).name)
            return True, f"Aplicativo '{Path(item).stem}' iniciado."

        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "_get_start_menu_dirs", return_value=[sm_dir]), \
             patch.object(self.tools, "_get_windows_start_apps", return_value=[]), \
             patch.object(self.tools, "_find_app_in_registry", return_value=None), \
             patch.object(self.tools, "WINDOWS_KNOWN_APPS", {}), \
             patch.object(self.tools, "launch_file_on_windows", side_effect=fake_launch_file):
            res = self.tools.open_application("Filmora")

        self.assertTrue(res.startswith("Sucesso:"), res)
        self.assertEqual(launched_items, ["Wondershare Filmora 13.lnk"])

    def test_open_application_rejects_short_unrelated_shortcut_hijack(self):
        sm_dir = self.home / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm_dir.mkdir(parents=True)
        tiny_lnk = sm_dir / "Go.lnk"
        tiny_lnk.write_bytes(b"lnk")

        launched_items = []
        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "_get_start_menu_dirs", return_value=[sm_dir]), \
             patch.object(self.tools, "_get_windows_start_apps", return_value=[]), \
             patch.object(self.tools, "_find_app_in_registry", return_value=None), \
             patch.object(self.tools, "WINDOWS_KNOWN_APPS", {}), \
             patch.object(self.tools, "launch_file_on_windows", side_effect=lambda x: (launched_items.append(str(x)) or True, "ok")):
            res = self.tools.open_application("Google Earth Pro")

        self.assertTrue(res.startswith("Erro:"), res)
        self.assertEqual(launched_items, [])

    def test_open_application_discovers_uwp_store_apps_with_accents(self):
        launched_cmds = []

        def fake_launch_cmd(cmd, cwd=None):
            launched_cmds.append(cmd)
            return True, "ok"

        fake_start_apps = [
            ("Desinstalar Câmera Antiga", "Fake.Uninstall!App"),
            ("Câmera", "Microsoft.WindowsCamera_8wekyb3d8bbwe!App"),
            ("Configurações", "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel"),
            ("CapCut", "CapCut.Desktop!App"),
        ]

        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "_get_start_menu_dirs", return_value=[]), \
             patch.object(self.tools, "_get_windows_start_apps", return_value=fake_start_apps), \
             patch.object(self.tools, "_find_app_in_registry", return_value=None), \
             patch.object(self.tools, "WINDOWS_KNOWN_APPS", {}), \
             patch.object(self.tools, "launch_on_user_desktop", side_effect=fake_launch_cmd):
            r_cam = self.tools.open_application("camera")
            r_cap = self.tools.open_application("CapCut")

        self.assertTrue(r_cam.startswith("Sucesso:"), r_cam)
        self.assertTrue(r_cap.startswith("Sucesso:"), r_cap)
        self.assertIn('explorer.exe "shell:AppsFolder\\Microsoft.WindowsCamera_8wekyb3d8bbwe!App"', launched_cmds)
        self.assertIn('explorer.exe "shell:AppsFolder\\CapCut.Desktop!App"', launched_cmds)

    def test_open_application_prefers_installed_start_menu_app_over_matching_download_pdf(self):
        sm_dir = self.home / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        sm_dir.mkdir(parents=True)
        app_lnk = sm_dir / "Adobe Photoshop 2026.lnk"
        app_lnk.write_bytes(b"lnk")
        pdf = self.downloads / "Photoshop_tutorial.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        launched_items = []

        def fake_launch_file(item):
            launched_items.append(Path(item).name)
            return True, f"Iniciado {Path(item).name}"

        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "_get_start_menu_dirs", return_value=[sm_dir]), \
             patch.object(self.tools, "_get_windows_start_apps", return_value=[]), \
             patch.object(self.tools, "_find_app_in_registry", return_value=None), \
             patch.object(self.tools, "WINDOWS_KNOWN_APPS", {}), \
             patch.object(self.tools, "launch_file_on_windows", side_effect=fake_launch_file):
            res = self.tools.open_application("Photoshop")

        self.assertTrue(res.startswith("Sucesso:"), res)
        self.assertEqual(launched_items, ["Adobe Photoshop 2026.lnk"])

    def test_open_application_falls_through_when_store_shell_app_is_not_installed(self):
        fake_demoplayer_exe = self.home / "AppData" / "Roaming" / "DemoPlayer" / "DemoPlayer.exe"
        fake_demoplayer_exe.parent.mkdir(parents=True)
        fake_demoplayer_exe.write_bytes(b"MZ")

        launched_cmds = []

        def fake_launch_cmd(cmd, cwd=None):
            launched_cmds.append(cmd)
            return True, "ok"

        known = {
            "demoplayer": [
                r"shell:AppsFolder\Demo.Player_abcd!DemoPlayer",
                "demoplayer:",
                str(fake_demoplayer_exe),
            ]
        }

        with patch.object(self.tools, "DESKTOP_PATH", self.desk), \
             patch.object(self.tools, "USER_HOME", self.home), \
             patch.object(self.tools, "_get_start_menu_dirs", return_value=[]), \
             patch.object(self.tools, "_get_windows_start_apps", return_value=[]), \
             patch.object(self.tools, "_is_windows_protocol_registered", return_value=False), \
             patch.object(self.tools, "WINDOWS_KNOWN_APPS", known), \
             patch.object(self.tools, "launch_on_user_desktop", side_effect=fake_launch_cmd):
            res = self.tools.open_application("DemoPlayer")

        self.assertTrue(res.startswith("Sucesso:"), res)
        self.assertEqual(len(launched_cmds), 1)
        self.assertIn("DemoPlayer.exe", launched_cmds[0])
        self.assertNotIn("shell:AppsFolder", launched_cmds[0])

    def test_launch_file_on_windows_preserves_lnk_arguments(self):
        fake_exe = self.home / "Update.exe"
        fake_exe.write_bytes(b"MZ")
        fake_lnk = self.desk / "Discord.lnk"
        fake_lnk.write_bytes(b"lnk")

        launched_cmds = []

        def fake_launch_cmd(cmd, cwd=None):
            launched_cmds.append((cmd, cwd))
            return True, "ok"

        with patch.object(
            self.tools,
            "_resolve_lnk_details",
            return_value=(str(fake_exe), str(self.home), "--processStart Discord.exe"),
        ), patch.object(self.tools, "launch_on_user_desktop", side_effect=fake_launch_cmd):
            ok, _ = self.tools.launch_file_on_windows(fake_lnk)

        self.assertTrue(ok)
        self.assertEqual(len(launched_cmds), 1)
        self.assertIn("--processStart Discord.exe", launched_cmds[0][0])


if __name__ == "__main__":
    unittest.main()
