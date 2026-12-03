import json
import sys
import unittest
from unittest.mock import patch

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mcp_registry  # noqa: E402


def record(name="io.github.acme/demo", version="1.2.3", *, status="active", latest=True,
           packages=None, remotes=None):
    server = {"name": name, "version": version, "description": "Demo server",
              "packages": packages or [], "remotes": remotes or []}
    return {"server": server, "_meta": {mcp_registry.OFFICIAL_META_KEY:
            {"status": status, "isLatest": latest}}}


class McpRegistryTests(unittest.TestCase):
    def _response(self, payload):
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def read(self, _limit=-1): return json.dumps(payload).encode()
        return Response()

    def test_search_requires_three_characters_and_keeps_fixed_latest_filters(self):
        with self.assertRaises(mcp_registry.RegistryError):
            mcp_registry.search_servers("ab")
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(
            {"servers": [], "metadata": {"nextCursor": "next"}})) as urlopen:
            result = mcp_registry.search_servers("files")
        self.assertEqual(result["servers"], [])
        self.assertEqual(result["next_cursor"], "next")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url.split("?", 1)[0], mcp_registry.REGISTRY_BASE + "/v0.1/servers")
        self.assertIn("version=latest", request.full_url)
        self.assertIn("limit=50", request.full_url)

    def test_search_forwards_cursor_and_filters_inactive_and_superseded_records(self):
        npm = {"registryType": "npm", "identifier": "@acme/demo", "version": "1.2.3",
               "transport": {"type": "stdio"}, "environmentVariables": [
                   {"name": "DEMO_TOKEN", "isRequired": True, "isSecret": True}]}
        payload = {"servers": [record(packages=[npm]),
                               record(name="io.github.acme/old", latest=False),
                               record(name="io.github.acme/deprecated", status="deprecated")],
                   "metadata": {"nextCursor": "cursor-2"}}
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(payload)) as urlopen:
            result = mcp_registry.search_servers("demo", cursor="cursor-1")
        self.assertEqual(len(result["servers"]), 1)
        self.assertEqual(result["servers"][0]["package"], "@acme/demo")
        self.assertEqual(result["servers"][0]["secret_env"], ["DEMO_TOKEN"])
        self.assertEqual(result["servers"][0]["required_env"], ["DEMO_TOKEN"])
        self.assertEqual(result["servers"][0]["args"], [])
        self.assertTrue(result["servers"][0]["install_supported"])
        self.assertIn("cursor=cursor-1", urlopen.call_args.args[0].full_url)

    def test_http_is_supported_only_for_secure_streamable_remote(self):
        remote = {"type": "streamable-http", "url": "https://api.example.com/mcp"}
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(
            {"servers": [record(remotes=[remote])], "metadata": {}})), \
                patch.object(mcp_registry.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            entry = mcp_registry.search_servers("demo")["servers"][0]
        self.assertTrue(entry["install_supported"])
        self.assertEqual(entry["url"], remote["url"])
        self.assertEqual(entry["transport"], "streamable-http")

    def test_remote_target_rejects_local_private_and_non_https_addresses(self):
        self.assertFalse(mcp_registry._safe_remote_url("http://api.example.com/mcp"))
        self.assertFalse(mcp_registry._safe_remote_url("https://127.0.0.1/mcp"))
        self.assertFalse(mcp_registry._safe_remote_url("https://10.0.0.8/mcp"))
        self.assertFalse(mcp_registry._safe_remote_url("https://localhost/mcp"))

    def test_registry_package_does_not_accept_option_like_npm_names_or_bad_env_names(self):
        package = {"registryType": "npm", "identifier": "--help", "version": "1.2.3",
                   "transport": {"type": "stdio"}}
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(
            {"servers": [record(packages=[package])], "metadata": {}})):
            entry = mcp_registry.search_servers("demo")["servers"][0]
        self.assertFalse(entry["install_supported"])

    def test_exact_remote_fetch_blocks_hostnames_resolving_to_private_ips(self):
        remote_record = record(remotes=[{"type": "streamable-http", "url": "https://api.example.com/mcp"}])
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(remote_record)), \
                patch.object(mcp_registry.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("192.168.1.4", 443))]):
            with self.assertRaises(mcp_registry.RegistryError):
                mcp_registry.fetch_server("io.github.acme/demo", "1.2.3")

    def test_registry_outage_and_malformed_records_raise_friendly_errors(self):
        with patch.object(mcp_registry.urllib.request, "urlopen", side_effect=OSError("offline")):
            with self.assertRaises(mcp_registry.RegistryError):
                mcp_registry.search_servers("demo")
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(
            {"servers": [None], "metadata": {}})):
            self.assertEqual(mcp_registry.search_servers("demo")["servers"], [])
        malformed_meta = {"server": {"name": "demo", "version": "1.2.3"}, "_meta": []}
        with patch.object(mcp_registry.urllib.request, "urlopen", return_value=self._response(
            {"servers": [malformed_meta], "metadata": {}})):
            self.assertEqual(mcp_registry.search_servers("demo")["servers"], [])


if __name__ == "__main__":
    unittest.main()
