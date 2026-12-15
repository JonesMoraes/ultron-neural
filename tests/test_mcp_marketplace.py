"""Testes do Marketplace MCP: catálogo curado, instalação e cofre de segredos.

Regras cobertas:
- o catálogo usa versões exatas do npm e argumentos específicos do pacote;
- as credenciais ficam declaradas em `secret_env` e nunca em `env` (público);
- a instalação persiste via `elo_config.save_config` e é idempotente;
- reinstalar preserva as credenciais já cadastradas;
- a resposta pública nunca devolve o valor real do segredo (mask do cofre);
- nada é gravado fora de `%TEMP%\\Ultron`.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mcp_presets  # noqa: E402


class McpMarketplaceCatalogTests(unittest.TestCase):
    def test_installed_npm_package_resolves_the_persistent_executable_shim(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            package = target / "node_modules" / "@modelcontextprotocol" / "server-everything"
            package.mkdir(parents=True)
            (package / "package.json").write_text(json.dumps({
                "name": "@modelcontextprotocol/server-everything",
                "bin": {"mcp-server-everything": "dist/index.js"},
            }), encoding="utf-8")
            suffix = ".cmd" if sys.platform == "win32" else ""
            shim = target / "node_modules" / ".bin" / f"mcp-server-everything{suffix}"
            shim.parent.mkdir(parents=True)
            shim.write_text("@echo off\n", encoding="utf-8")
            preset = mcp_presets._catalog_entry("everything-mcp")
            with patch.object(mcp_presets, "npm_package_directory", return_value=target):
                self.assertEqual(mcp_presets.installed_npm_executable(preset), shim)

    def test_catalog_uses_exact_versions_and_package_specific_arguments(self):
        entries = {e["id"]: e for e in mcp_presets.build_preset_entries(command="npx")}
        self.assertGreaterEqual(len(entries), 20)

        filesystem = entries["filesystem-mcp"]
        if filesystem["command"] == "npx":
            self.assertEqual(filesystem["args"][0], "-y")
            self.assertEqual(filesystem["args"][1], "@modelcontextprotocol/server-filesystem@2.4.1")
        else:
            self.assertTrue(Path(filesystem["command"]).name.startswith("mcp-server-filesystem"))
            self.assertEqual(len(filesystem["args"]), 1)
        # O diretório liberado fica dentro de %TEMP%\Ultron.
        allowed = Path(filesystem["args"][2] if filesystem["command"] == "npx" else filesystem["args"][0])
        self.assertIn("Ultron", allowed.parts)
        self.assertNotIn("Desktop", allowed.parts)

        sqlite = entries["sqlite-mcp"]
        if sqlite["command"] == "npx":
            self.assertEqual(sqlite["args"][0], "-y")
            self.assertEqual(sqlite["args"][1], "mcp-server-sqlite@0.0.2")
        else:
            # Com o executável já instalado, o comando é direto e não usa npx.
            self.assertEqual(sqlite["args"][0], "--db")
        self.assertIn("--db", sqlite["args"])
        self.assertNotIn("Desktop", str(sqlite["args"][-1]))

        memory = entries["memory-mcp"]
        self.assertTrue(memory["env"]["MEMORY_FILE_PATH"].endswith("memory.json"))
        self.assertNotIn("Desktop", memory["env"]["MEMORY_FILE_PATH"])

        remote = entries["microsoft-learn-mcp"]
        self.assertEqual(remote["runtime"], "http")
        self.assertEqual(remote["url"], "https://learn.microsoft.com/api/mcp")
        self.assertEqual(remote["command"], "")
        github_remote = entries["github-remote-mcp"]
        self.assertEqual(github_remote["auth_header_env"], "GITHUB_REMOTE_PAT")
        self.assertIn("GITHUB_REMOTE_PAT", github_remote["secret_env"])

    def test_catalog_never_exposes_credentials_in_the_public_environment(self):
        for entry in mcp_presets.build_preset_entries(command="npx"):
            secret_names = set(entry.get("secret_env") or [])
            self.assertFalse(secret_names & set(entry.get("env") or {}),
                             f"{entry['id']} mistura segredo no env público")
            for name, value in (entry.get("env") or {}).items():
                self.assertIsInstance(value, str)
                self.assertNotIn("Desktop", value)

    def test_github_preset_uses_the_official_binary_not_a_third_party_npm_package(self):
        github = mcp_presets.find_preset("github-mcp", command="npx")
        self.assertIsNotNone(github)
        self.assertEqual(github["runtime"], "binary")
        self.assertEqual(github["args"], ["stdio"])
        self.assertIn("GITHUB_PERSONAL_ACCESS_TOKEN", github["secret_env"])
        # O pacote npm "github-mcp-server" é um servidor de operações Git de
        # terceiros: o catálogo do ULTRON não deve oferecê-lo como o GitHub.
        self.assertNotIn("github-mcp-server@1.8.7", json.dumps(github))
        self.assertIn("Ultron", github["command"])

    def test_preset_ids_are_unique_and_lookup_rejects_unknown_ids(self):
        ids = [e["id"] for e in mcp_presets.build_preset_entries(command="npx")]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIsNone(mcp_presets.find_preset("nao-existe-mcp", command="npx"))
        self.assertIsNone(mcp_presets.find_preset("", command="npx"))
        self.assertIsNone(mcp_presets.find_preset(None, command="npx"))


class McpMarketplaceApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {"ELO_DATA_DIR": self.temp.name}, clear=False)
        env.start()
        self.addCleanup(env.stop)

        import elo_config
        self.elo_config = elo_config

        import ws_server
        self.ws_server = ws_server
        import mcp_presets
        self.fake_mcp_executable = Path(self.temp.name) / "mcp-server.cmd"
        self.fake_mcp_executable.write_text("@echo off\n", encoding="utf-8")
        install_patch = patch.object(mcp_presets, "install_npm_package", return_value=self.fake_mcp_executable)
        install_patch.start()
        self.addCleanup(install_patch.stop)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ws_server._APIOnlyHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def _url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def _get(self, path):
        with urllib.request.urlopen(self._url(path), timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def _post(self, path, payload):
        # O servidor exige origem local em toda requisição POST.
        request = urllib.request.Request(
            self._url(path),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{self.port}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_presets_endpoint_exposes_curated_catalog_with_installed_flag(self):
        status, payload = self._get("/api/mcp/presets")
        self.assertEqual(status, 200)
        presets = payload["presets"]
        ids = {p["id"] for p in presets}
        self.assertIn("openai-codex", ids)
        self.assertIn("github-mcp", ids)
        self.assertIn("filesystem-mcp", ids)
        self.assertIn("microsoft-learn-mcp", ids)
        self.assertIn("deepwiki-mcp", ids)
        self.assertIn("cloudflare-docs-mcp", ids)
        self.assertIn("github-remote-mcp", ids)
        self.assertIn("cloudflare-api-mcp", ids)
        for preset in presets:
            self.assertIn("installed", preset)
            self.assertIn("secret_env", preset)
            self.assertFalse(set(preset.get("secret_env") or []) & set(preset.get("env") or {}))
        github = next(p for p in presets if p["id"] == "github-mcp")
        self.assertFalse(github["installed"])

    def test_registry_search_route_returns_normalized_discovery_results(self):
        import mcp_registry
        expected = {"servers": [{"id": "mcp-registry-123", "name": "io.github.demo/server"}],
                    "next_cursor": "cursor-next"}
        with patch.object(mcp_registry, "search_servers", return_value=expected) as search:
            status, payload = self._get("/api/mcp/registry/search?q=server&cursor=cursor-a")
        self.assertEqual(status, 200)
        self.assertEqual(payload, expected)
        search.assert_called_once_with("server", "cursor-a")

    def test_registry_install_revalidates_and_persists_only_declared_credentials(self):
        import mcp_registry
        import mcp_presets
        record = {"id": "mcp-registry-abc", "name": "io.github.demo/server", "version": "1.2.3",
                  "transport": "stdio", "install_supported": True, "package": "@demo/server",
                  "package_version": "1.2.3", "args": [], "required_env": ["DEMO_TOKEN"],
                  "secret_env": ["DEMO_TOKEN"], "auth_header_env": ""}
        executable = Path(self.temp.name) / "registry-server.cmd"
        with patch.object(mcp_registry, "fetch_server", return_value=record) as fetch, \
                patch.object(mcp_presets, "install_npm_package", return_value=executable) as install:
            status, payload = self._post("/api/mcp/registry/install", {
                "name": record["name"], "version": record["version"],
                "env": {"DEMO_TOKEN": "registry_secret_abcdef"},
            })
        self.assertEqual(status, 200)
        fetch.assert_called_once_with(record["name"], record["version"])
        install.assert_called_once_with({"id": record["id"], "version": "1.2.3", "package": "@demo/server"})
        self.assertNotIn("registry_secret_abcdef", json.dumps(payload))
        saved = next(item for item in payload["config"]["mcp_servers"] if item["id"] == record["id"])
        self.assertEqual(saved["command"], str(executable))
        runtime = next(item for item in self.elo_config.get_runtime_mcp_servers() if item["id"] == record["id"])
        self.assertEqual(runtime["env"]["DEMO_TOKEN"], "registry_secret_abcdef")

    def test_registry_install_rejects_missing_credentials_and_unsupported_types(self):
        import mcp_registry
        supported = {"id": "mcp-registry-abc", "name": "demo", "version": "1.2.3",
                     "transport": "stdio", "install_supported": True, "package": "@demo/server",
                     "package_version": "1.2.3", "args": [], "required_env": ["DEMO_TOKEN"],
                     "secret_env": ["DEMO_TOKEN"]}
        with patch.object(mcp_registry, "fetch_server", return_value=supported):
            status, payload = self._post("/api/mcp/registry/install", {"name": "demo", "version": "1.2.3"})
        self.assertEqual(status, 400)
        self.assertEqual(payload["missing_env"], ["DEMO_TOKEN"])
        self.assertFalse(any(item.get("id") == supported["id"] for item in self.elo_config.get_config()["mcp_servers"]))
        unsupported = {**supported, "install_supported": False, "unsupported_reason": "Use HTTP transport."}
        with patch.object(mcp_registry, "fetch_server", return_value=unsupported):
            status, payload = self._post("/api/mcp/registry/install", {"name": "demo", "version": "1.2.3"})
        self.assertEqual(status, 400)
        self.assertIn("HTTP", payload["error"])

    def test_install_unknown_preset_returns_404(self):
        status, payload = self._post("/api/mcp/presets/install", {"id": "servidor-inexistente-xyz"})
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_install_requires_a_preset_id(self):
        status, payload = self._post("/api/mcp/presets/install", {})
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])

    def test_install_persists_server_and_masks_credentials_in_response(self):
        import mcp_presets

        secret = "ghp_preset_de_teste_1234567890"
        executable = Path(self.temp.name) / "github-mcp-server.exe"
        request = {"id": "github-mcp", "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": secret}}
        with patch.object(mcp_presets, "install_binary", side_effect=urllib.error.URLError("sem rede")):
            status, failure = self._post("/api/mcp/presets/install", request)
        self.assertEqual(status, 502)
        self.assertEqual(failure["code"], "mcp_download_failed")
        self.assertFalse(any(s["id"] == "github-mcp" for s in self.elo_config.get_runtime_mcp_servers()))
        with patch.object(mcp_presets, "install_binary", return_value=executable) as install:
            status, payload = self._post("/api/mcp/presets/install", request)
        self.assertEqual(install.call_args.args[0]["id"], "github-mcp")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["requires_env"], ["GITHUB_PERSONAL_ACCESS_TOKEN"])

        servers = payload["config"]["mcp_servers"]
        installed = next(s for s in servers if s["id"] == "github-mcp")
        self.assertTrue(installed["enabled"])
        self.assertEqual(installed["command"], str(executable))
        self.assertEqual(installed["args"], ["stdio"])
        # A resposta pública só pode exibir o mask do cofre.
        self.assertNotIn(secret, json.dumps(payload))
        self.assertNotEqual(installed["env"].get("GITHUB_PERSONAL_ACCESS_TOKEN"), secret)

        # O valor real fica no cofre criptografado e é recuperado em runtime.
        runtime = self.elo_config.get_runtime_mcp_servers()
        runtime_server = next(s for s in runtime if s["id"] == "github-mcp")
        self.assertEqual(runtime_server["env"]["GITHUB_PERSONAL_ACCESS_TOKEN"], secret)

    def test_install_is_idempotent_and_preserves_previous_credentials(self):
        first = "token_original_aaa"
        self._post("/api/mcp/presets/install", {
            "id": "notion-mcp",
            "env": {"NOTION_TOKEN": first},
        })
        status, payload = self._post("/api/mcp/presets/install", {
            "id": "notion-mcp",
            "env": {},
        })
        self.assertEqual(status, 200)
        servers = payload["config"]["mcp_servers"]
        matches = [s for s in servers if s["id"] == "notion-mcp"]
        self.assertEqual(len(matches), 1, "a reinstalação não pode duplicar o servidor")

        runtime = self.elo_config.get_runtime_mcp_servers()
        runtime_server = next(s for s in runtime if s["id"] == "notion-mcp")
        self.assertEqual(runtime_server["env"]["NOTION_TOKEN"], first)

    def test_install_requires_the_credential_before_registering_the_server(self):
        """Um preset que exige segredo não pode ser instalado sem ele."""
        status, payload = self._post("/api/mcp/presets/install", {"id": "github-mcp", "env": {}})
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["requires_env"], ["GITHUB_PERSONAL_ACCESS_TOKEN"])
        self.assertEqual(payload["missing_env"], ["GITHUB_PERSONAL_ACCESS_TOKEN"])

        # Nada pode ter sido gravado: o servidor recusado não entra na config.
        servers = self.elo_config.get_config().get("mcp_servers") or []
        self.assertFalse(any(s.get("id") == "github-mcp" for s in servers))
        _, listing = self._get("/api/mcp/presets")
        github = next(p for p in listing["presets"] if p["id"] == "github-mcp")
        self.assertFalse(github["installed"])

    def test_install_reuses_the_stored_credential_when_none_is_supplied(self):
        """Reinstalar sem digitar o segredo reaproveita o valor do cofre."""
        secret = "notion_token_reaproveitado"
        self._post("/api/mcp/presets/install", {
            "id": "notion-mcp",
            "env": {"NOTION_TOKEN": secret},
        })
        status, payload = self._post("/api/mcp/presets/install", {"id": "notion-mcp"})
        self.assertEqual(status, 200)
        runtime = self.elo_config.get_runtime_mcp_servers()
        runtime_server = next(s for s in runtime if s["id"] == "notion-mcp")
        self.assertEqual(runtime_server["env"]["NOTION_TOKEN"], secret)

    def test_install_updates_installed_flag_on_the_presets_listing(self):
        self._post("/api/mcp/presets/install", {"id": "filesystem-mcp"})
        _, payload = self._get("/api/mcp/presets")
        filesystem = next(p for p in payload["presets"] if p["id"] == "filesystem-mcp")
        self.assertTrue(filesystem["installed"])

    def test_masked_credentials_stay_bound_to_the_saved_destination(self):
        cfg = self.elo_config
        for endpoint, change in [
            ({"url": "https://one.test/mcp"}, {"url": "https://two.test/mcp"}),
            ({"url": "https://one.test/mcp"}, {"url": "", "command": "local"}),
            ({"command": "local"}, {"url": "https://one.test/mcp"}),
            ({"command": "local"}, {"command": "other"}),
            ({"command": "local"}, {"args": ["other"]}),
        ]:
            with self.subTest(endpoint=endpoint, change=change):
                server = {"id": "sample", "env": {"CUSTOM": "fixture-only"}, **endpoint}
                public = cfg.save_config({"mcp_servers": [server]})["mcp_servers"][0]
                self.assertEqual(public["env"]["CUSTOM"], cfg.MASK)
                cfg.save_config({"mcp_servers": [dict(public, enabled=True)]})
                original = cfg.get_runtime_mcp_servers()
                with self.assertRaisesRegex(ValueError, "destino MCP mudou"):
                    cfg.save_config({"mcp_servers": [{**public, **change}]})
                self.assertEqual(cfg.get_runtime_mcp_servers(), original)
                cfg.save_config({"mcp_servers": [{**public, **change, "env": {"CUSTOM": "new-value"}}]})
                self.assertEqual(cfg.get_runtime_mcp_servers()[0]["env"]["CUSTOM"], "new-value")

    def test_notion_oauth_requires_official_endpoint_and_no_extra_bearer(self):
        server = {"id": "second-brain", "auth_mode": "oauth", "url": "https://mcp.notion.com/mcp"}
        for change in ({"url": "https://other.test/mcp"}, {"auth_header_env": "CUSTOM"}):
            with self.assertRaises(ValueError):
                self.elo_config.save_config({"mcp_servers": [{**server, **change}]})
        self.assertEqual(self.elo_config.save_config({"mcp_servers": [server]})["mcp_servers"][0]["auth_mode"], "oauth")

    def test_install_remote_preset_persists_endpoint_and_masks_bearer_token(self):
        secret = "ghp_remote_preset_secret_123456"
        status, payload = self._post("/api/mcp/presets/install", {
            "id": "github-remote-mcp", "env": {"GITHUB_REMOTE_PAT": secret},
        })
        self.assertEqual(status, 200)
        self.assertNotIn(secret, json.dumps(payload))
        server = next(s for s in payload["config"]["mcp_servers"]
                      if s["id"] == "github-remote-mcp")
        self.assertEqual(server["url"], "https://api.githubcopilot.com/mcp/")
        self.assertEqual(server["auth_header_env"], "GITHUB_REMOTE_PAT")
        runtime_server = next(s for s in self.elo_config.get_runtime_mcp_servers()
                              if s["id"] == "github-remote-mcp")
        self.assertEqual(runtime_server["env"]["GITHUB_REMOTE_PAT"], secret)

    def test_install_never_writes_outside_the_temp_ultron_workspace(self):
        desktop = Path.home() / "Desktop"
        before = set(desktop.rglob("*")) if desktop.exists() else set()
        self._post("/api/mcp/presets/install", {"id": "filesystem-mcp"})
        after = set(desktop.rglob("*")) if desktop.exists() else set()
        self.assertEqual(before, after, "a instalação não pode criar arquivos na Área de Trabalho")

    def test_binary_preset_installs_into_the_temp_workspace_only(self):
        """O GitHub oficial é um binário: deve cair em %TEMP%\\Ultron."""
        import mcp_presets

        preset = mcp_presets._catalog_entry("github-mcp")
        target = mcp_presets.binary_target(preset)
        self.assertIn("Ultron", target.parts)
        self.assertNotIn("Desktop", target.parts)
        self.assertEqual(target.name, "github-mcp-server.exe")
        # A URL de release aponta para o repositório oficial do GitHub.
        self.assertEqual(preset["release"]["repo"], "github/github-mcp-server")
        self.assertEqual(preset["release"]["tag"], "v2.3.0")
        self.assertIn("Windows_x86_64", preset["release"]["assets"]["Windows"])

    def test_install_binary_is_idempotent_and_keeps_the_executable(self):
        import mcp_presets

        preset = mcp_presets._catalog_entry("github-mcp")
        target = mcp_presets.binary_target(preset)
        if target.exists():
            self.addCleanup(target.unlink, missing_ok=True)
        else:
            self.skipTest("binário oficial ainda não baixado neste ambiente")

        # Uma segunda chamada não pode reinstalar nem duplicar o executável.
        again = mcp_presets.install_binary(preset)
        self.assertEqual(again, target)
        self.assertTrue(target.is_file())


if __name__ == "__main__":
    unittest.main()
