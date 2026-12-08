import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from remote_access import RemoteAccess, find_cloudflared


class RemoteAccessTests(unittest.TestCase):
    def test_finds_portable_cloudflared_beside_source_or_packaged_app(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)
            bundled = app / "mcp-bundle/cloudflared/cloudflared.exe"
            bundled.parent.mkdir(parents=True)
            bundled.touch()
            with patch("remote_access.shutil.which", return_value=None), \
                 patch("remote_access.__file__", str(app / "remote_access.py")):
                self.assertTrue(Path(find_cloudflared()).samefile(bundled))
            with patch("remote_access.shutil.which", return_value=None), \
                 patch("remote_access.sys.frozen", True, create=True), \
                 patch("remote_access.sys.executable", str(app / "Elo.exe")):
                self.assertTrue(Path(find_cloudflared()).samefile(bundled))

    def test_close_idle_and_stop_cloudflare_leave_funnel_alone(self):
        access = RemoteAccess()
        with patch.object(access, "_stop_funnel") as stop_funnel:
            access.close()
            access.status = {"ok": True, "state": "ready", "provider": "cloudflare"}
            self.assertEqual(access.dispatch({"action": "stop"}, ()), {"ok": True, "state": "idle"})
        stop_funnel.assert_not_called()

    def test_cancelled_start_does_not_activate_funnel(self):
        access = RemoteAccess()
        revision = access.revision
        with patch("remote_access.find_tailscale", return_value="tailscale-test"), \
             patch("remote_access.subprocess.run", return_value=SimpleNamespace(returncode=1, stderr="test")) as run:
            access.close()
            self.assertIsNone(access._start_funnel(revision))
        run.assert_not_called()

    def test_successful_activation_is_stopped_even_if_status_query_fails(self):
        access = RemoteAccess()
        with patch("remote_access.find_tailscale", return_value="tailscale-test"), \
             patch("remote_access.subprocess.run", side_effect=[
                 SimpleNamespace(returncode=0), SimpleNamespace(returncode=1),
             ]), patch.object(access, "_stop_funnel") as stop_funnel:
            with self.assertRaisesRegex(ValueError, "obter o endereço"):
                access._start_funnel(access.revision)
            access.close()
            access.close()
        stop_funnel.assert_called_once_with()
