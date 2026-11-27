import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class GooglePrepAndSpotifyStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_google_bridge_pkce_auth_url_and_dpapi_token_vault(self):
        import elo_google_bridge as gb

        initial = gb.get_google_connection_status()
        self.assertFalse(initial["connected"])
        self.assertNotIn("refresh_token", initial)
        self.assertNotIn("access_token", initial)

        verifier, challenge = gb.generate_pkce_pair()
        self.assertGreaterEqual(len(verifier), 43)
        self.assertGreaterEqual(len(challenge), 40)
        self.assertNotEqual(verifier, challenge)

        url = gb.build_authorization_url(
            client_id="demo-client-id.apps.googleusercontent.com",
            redirect_uri="http://127.0.0.1:49152/oauth2/callback",
            state="csrf-state-123",
            code_challenge=challenge,
            include_gmail=True,
        )
        self.assertIn("https://accounts.google.com/o/oauth2/v2/auth?", url)
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn("calendar.events", url)
        self.assertIn("gmail.readonly", url)
        self.assertIn("access_type=offline", url)

        gb.save_oauth_tokens(
            access_token="ya29.secret-access-token",
            refresh_token="1//secret-refresh-token",
            expires_in=3600,
            account_email="cliente@exemplo.com",
            account_name="Cliente Teste",
            scopes=list(gb.GOOGLE_CALENDAR_SCOPES),
        )
        connected = gb.get_google_connection_status()
        self.assertTrue(connected["connected"])
        self.assertEqual(connected["account_email"], "cliente@exemplo.com")
        self.assertTrue(connected["calendar_sync_enabled"])
        self.assertNotIn("ya29.secret-access-token", json.dumps(connected))
        self.assertNotIn("1//secret-refresh-token", json.dumps(connected))

        gb.clear_oauth_tokens()
        after = gb.get_google_connection_status()
        self.assertFalse(after["connected"])

    def test_agenda_reminder_stores_google_sync_fields_and_calls_bridge_hook(self):
        import elo_agenda
        import elo_google_bridge as gb

        sync_calls = []
        with patch.object(
            gb,
            "sync_local_reminder_event",
            side_effect=lambda action, reminder: (sync_calls.append((action, reminder["id"])), {"synced": False})[1],
        ):
            res = elo_agenda.add_reminder(
                title="Reunião com equipe",
                date="2026-11-25",
                time="15:00",
                theme="Trabalho",
            )

        self.assertEqual(res["status"], "created")
        rem = res["reminder"]
        self.assertIn("google_event_id", rem)
        self.assertIn("google_meet_link", rem)
        self.assertEqual(rem["sync_status"], "local_only")
        self.assertEqual(sync_calls, [("created", rem["id"])])

    def test_google_status_http_endpoint_returns_public_state(self):
        import ws_server

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ws_server._APIOnlyHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/google/status", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.assertIn("connected", data)
        self.assertIn("calendar_sync_enabled", data)
        self.assertNotIn("refresh_token", data)

    def test_open_microsoft_store_spotify_tool_and_prompt_tip(self):
        import chatbot_gemini_text
        import elo_tools
        import tool_policy

        self.assertIn("open_microsoft_store_spotify", tool_policy.GROUPS["media"])
        self.assertIn("open_microsoft_store_spotify", elo_tools.TOOL_REGISTRY)

        launched = []
        with patch.object(os, "startfile", side_effect=lambda uri: launched.append(uri), create=True):
            res = elo_tools.open_microsoft_store_spotify()

        self.assertEqual(launched, ["ms-windows-store://pdp/?ProductId=9NCBCSZSJRSB"])
        self.assertIn("microsoft store", res.lower())
        self.assertIn("spotify", res.lower())

        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("open_microsoft_store_spotify", prompt)
        self.assertIn("Loja da Microsoft", prompt)

    def test_spotify_installation_status_and_not_installed_recommendation(self):
        import elo_tools
        st = elo_tools._get_spotify_installation_status()
        self.assertIsInstance(st, dict)
        self.assertIn("installed", st)
        self.assertIn("is_store", st)
        self.assertIn("has_cli", st)
        self.assertIn("is_running", st)

        # Se simulamos que o Spotify não está instalado em lugar nenhum
        with patch.object(elo_tools, "_get_spotify_installation_status", return_value={
            "installed": False, "is_store": False, "has_cli": False, "is_running": False, "exe_path": None
        }):
            opened_urls = []
            with patch.object(elo_tools, "open_browser_url", side_effect=lambda u, **kw: opened_urls.append(u)):
                with patch.object(os, "startfile", side_effect=Exception("no startfile")):
                    msg = elo_tools.play_spotify("coldplay")
                    self.assertIn("não está instalado", msg.lower())
                    self.assertIn("microsoft store", msg.lower())
                    self.assertTrue(any("microsoft.com" in u for u in opened_urls))


if __name__ == "__main__":
    unittest.main()
