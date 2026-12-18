"""Execute the launcher's browser bootstrap with a controlled WinGet boundary."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
import ultron  # noqa: E402  (inicializador unico: ultron.py)


@unittest.skipUnless(os.name == "nt", "Windows browser bootstrap")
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
        """Return (browser available, winget called, Edge installed by the fixture)."""
        with tempfile.TemporaryDirectory(prefix="ultron navegador ã ç ") as directory:
            root = Path(directory)
            env = {variable.upper(): str(root / variable)
                   for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")}
            installed = root / "winget-called"
            env["ULTRON_TEST_WINGET_CALLED"] = str(installed)
            target = (Path(env[install_location.upper()]) / "Microsoft/Edge/Application/msedge.exe"
                      if install_location else None)
            env["ULTRON_TEST_EDGE_PATH"] = str(target) if target else ""
            env["PATH"] = str(self.winget.parent) + os.pathsep + os.environ.get("PATH", "")
            if existing_browser:
                chrome = Path(env["PROGRAMFILES"]) / "Google/Chrome/Application/chrome.exe"
                chrome.parent.mkdir(parents=True)
                chrome.write_text("browser fixture", encoding="utf-8")
            with mock.patch.dict(os.environ, env):
                available = ultron.ensure_browser()
            return available, installed.exists(), bool(target and target.is_file())

    def test_first_launch_opens_after_edge_install_in_each_supported_location(self):
        for location in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            with self.subTest(location=location):
                available, called, exists = self.run_browser_bootstrap(location)
                self.assertTrue(called)
                self.assertTrue(exists)
                self.assertTrue(available, "Installed Edge must work on the first launch")

    def test_existing_browser_does_not_run_installer(self):
        available, called, _ = self.run_browser_bootstrap(existing_browser=True)
        self.assertTrue(available)
        self.assertFalse(called)

    def test_failed_browser_install_does_not_claim_success(self):
        available, called, _ = self.run_browser_bootstrap()
        self.assertTrue(called)
        self.assertFalse(available)
