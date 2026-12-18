"""Logica do inicializador unico (ultron.py) sem tocar no ambiente real."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
import ultron  # noqa: E402


class UltronLauncherTests(unittest.TestCase):
    def test_install_hash_changes_with_manifest_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "requirements.txt"
            manifest.write_text("a==1\n", encoding="utf-8")
            with mock.patch.object(ultron, "ROOT", root), \
                    mock.patch.object(ultron, "_manifests", return_value=["requirements.txt", "ausente.txt"]):
                first = ultron.install_hash()
                self.assertEqual(first, ultron.install_hash())
                manifest.write_text("a==2\n", encoding="utf-8")
                self.assertNotEqual(first, ultron.install_hash())

    def test_frontend_is_stale_follows_source_mtime(self):
        with tempfile.TemporaryDirectory() as directory:
            frontend = Path(directory)
            (frontend / "src").mkdir()
            (frontend / "dist").mkdir()
            source = frontend / "src" / "main.tsx"
            index = frontend / "dist" / "index.html"
            source.write_text("x", encoding="utf-8")
            with mock.patch.object(ultron, "FRONTEND", frontend):
                self.assertTrue(ultron.frontend_is_stale(), "sem dist/index.html precisa compilar")
                index.write_text("<html></html>", encoding="utf-8")
                now = time.time()
                os.utime(source, (now - 60, now - 60))
                os.utime(index, (now, now))
                self.assertFalse(ultron.frontend_is_stale())
                os.utime(source, (now + 60, now + 60))
                self.assertTrue(ultron.frontend_is_stale())

    def test_unknown_arguments_are_forwarded_and_reinstall_flag_is_consumed(self):
        with mock.patch.object(ultron, "cmd_run", return_value=0) as run:
            ultron.main(["--minha-flag", "--reinstalar"])
        run.assert_called_once_with(["--minha-flag"], True)

    def test_commands_dispatch_to_their_handlers(self):
        with mock.patch.object(ultron, "cmd_stop", return_value=0) as stop, \
                mock.patch.object(ultron, "cmd_setup", return_value=0) as setup:
            ultron.main(["stop"])
            ultron.main(["setup", "--check"])
        stop.assert_called_once_with()
        setup.assert_called_once_with(False, True)


if __name__ == "__main__":
    unittest.main()
