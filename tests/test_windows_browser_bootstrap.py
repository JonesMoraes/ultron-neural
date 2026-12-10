"""Execute the launcher's browser bootstrap with a controlled WinGet boundary."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


APP = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Windows CMD browser bootstrap")
class WindowsBrowserBootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = tempfile.TemporaryDirectory(prefix="ultron-winget-")
        cls.addClassCleanup(cls.tools.cleanup)
        folder = Path(cls.tools.name)
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not compiler.is_file():
            raise unittest.SkipTest("Windows .NET Framework compiler unavailable")
        source = folder / "winget.cs"
        source.write_text('''using System;
using System.IO;
class WinGetFixture {
    static int Main() {
        File.WriteAllText(Environment.GetEnvironmentVariable("ULTRON_TEST_WINGET_CALLED"), "called");
        string target = Environment.GetEnvironmentVariable("ULTRON_TEST_EDGE_PATH");
        if (String.IsNullOrEmpty(target)) return 1;
        Directory.CreateDirectory(Path.GetDirectoryName(target));
        File.WriteAllText(target, "browser fixture");
        return 0;
    }
}
''', encoding="utf-8")
        cls.winget = folder / "winget.exe"
        subprocess.run([str(compiler), "/nologo", "/target:exe", f"/out:{cls.winget}", str(source)],
                       check=True, capture_output=True)

    def run_browser_bootstrap(self, install_location=None, existing_browser=False):
        with tempfile.TemporaryDirectory(prefix="ultron navegador á ") as directory:
            root = Path(directory)
            env = os.environ.copy()
            for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
                env[variable.upper()] = str(root / variable)
            env["PROGRAMW6432"] = env["PROGRAMFILES"]
            installed = root / "winget-called"
            env["ULTRON_TEST_WINGET_CALLED"] = str(installed)
            target = (Path(env[install_location.upper()]) / "Microsoft/Edge/Application/msedge.exe"
                      if install_location else None)
            env["ULTRON_TEST_EDGE_PATH"] = str(target) if target else ""
            env["PATH"] = str(self.winget.parent) + os.pathsep + env.get("PATH", "")
            if existing_browser:
                chrome = Path(env["PROGRAMFILES"]) / "Google/Chrome/Application/chrome.exe"
                chrome.parent.mkdir(parents=True)
                chrome.write_text("browser fixture", encoding="utf-8")
            launcher = (APP / "INICIAR-ULTRON.cmd").read_text(encoding="utf-8")
            start = launcher.index('set "BROWSER_FOUND="')
            end = launcher.index('if exist "%LocalAppData%\\Microsoft\\WinGet\\Links"', start)
            script = root / "browser-bootstrap.cmd"
            script.write_text("@echo off\nsetlocal EnableDelayedExpansion\n" + launcher[start:end] +
                              "\nexit /b 0\n", encoding="utf-8")
            result = subprocess.run([os.environ["COMSPEC"], "/d", "/c", str(script)],
                                    cwd=root, env=env, capture_output=True, timeout=15)
            return result.returncode, installed.exists(), bool(target and target.is_file())

    def test_first_launch_opens_after_edge_install_in_each_supported_location(self):
        for location in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            with self.subTest(location=location):
                code, called, exists = self.run_browser_bootstrap(location)
                self.assertTrue(called)
                self.assertTrue(exists)
                self.assertEqual(code, 0, "Installed Edge must work on the first launch")

    def test_existing_browser_does_not_run_installer(self):
        code, called, _ = self.run_browser_bootstrap(existing_browser=True)
        self.assertEqual(code, 0)
        self.assertFalse(called)

    def test_failed_browser_install_does_not_claim_success(self):
        code, called, _ = self.run_browser_bootstrap()
        self.assertTrue(called)
        self.assertEqual(code, 3)
