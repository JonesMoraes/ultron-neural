import unittest
from unittest.mock import patch

import elo_tools


class OpenBrowserUrlSafetyTest(unittest.TestCase):
    def test_fallback_sem_cmd_e_sem_aspas(self):
        calls = []
        url = 'https://exemplo.test/a"&calc&"\r\nb'
        with patch.object(elo_tools, "find_chrome_executable", return_value=None), \
             patch.object(elo_tools, "find_edge_executable", return_value=None), \
             patch.object(elo_tools, "_check_recent_launch_guard", return_value=None), \
             patch.object(elo_tools, "_record_launch_guard"), \
             patch.object(elo_tools, "_ensure_window_raised"), \
             patch.object(elo_tools, "_on_file_action_hud", None), \
             patch.object(elo_tools, "launch_on_user_desktop",
                          side_effect=lambda cmd, cwd=None: (calls.append(cmd) or (True, "ok"))):
            elo_tools.open_browser_url(url)

        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("rundll32.exe url.dll,FileProtocolHandler https://"))
        for proibido in ("cmd.exe", '"', "\r", "\n"):
            self.assertNotIn(proibido, calls[0])


if __name__ == "__main__":
    unittest.main()
