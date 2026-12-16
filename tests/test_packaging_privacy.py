import ast
from pathlib import Path
import unittest


class PackagingPrivacy(unittest.TestCase):
    def setUp(self):
        source = (Path(__file__).resolve().parents[1] / "ultron.spec").read_text(encoding="utf8")
        self.tree = ast.parse(source)
        fn = next(n for n in self.tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "_keep_runtime_toc_entry")
        namespace = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "ultron.spec", "exec"), namespace)
        self.keep = namespace[fn.name]

    def test_rejects_private_sources_and_destinations(self):
        for path in ("CADERNO_DO_ELO/note.md", "tools/logs/test.txt", "config.dpapi",
                     "tools/native-host/com.openai.codexextension.json", ".env",
                     "private.pem", "token.key", ".env.local", "state.db", "tools/local.sqlite", "docs/CHANGELOG_AGENTES.md"):
            with self.subTest(path=path):
                self.assertFalse(self.keep((path, "safe")))
                self.assertFalse(self.keep(("safe", path.replace("/", chr(92)))))
        self.assertTrue(self.keep(("frontend/dist/app.js", "frontend/dist/app.js")))

    def test_only_certifi_bundle_can_ship_as_pem(self):
        self.assertTrue(self.keep(("certifi/cacert.pem", "site-packages/certifi/cacert.pem")))
        self.assertFalse(self.keep(("certifi/cacert.pem", "local/private.pem")))
        self.assertFalse(self.keep(("tools/private.pem", "site-packages/certifi/cacert.pem")))

    def test_local_folders_are_not_collected_wholesale(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Tuple) and len(node.elts) == 2:
                src, dest = node.elts
                if isinstance(dest, ast.Constant):
                    self.assertNotEqual(dest.value, "CADERNO_DO_ELO")
                    if dest.value == "musicas":
                        self.assertIn(".mp3", ast.unparse(src))
