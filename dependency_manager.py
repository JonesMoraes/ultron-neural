"""Local dependency checks and installation for the source workspace."""
from importlib.util import find_spec
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from urllib.parse import urlsplit

from commercial_paths import get_data_dir


# Distribution metadata and import names can differ. Run the checks in the
# environment selected by the launcher so the UI never checks another Python.
PYTHON_PROBE = """
import importlib.metadata as metadata
import importlib.util
import json
from pathlib import Path
import sys
from pip._vendor.packaging.requirements import Requirement

modules = {
    'google-genai': 'google.genai', 'pillow': 'PIL', 'python-docx': 'docx',
    'python-pptx': 'pptx', 'pywin32': 'win32api', 'imageio-ffmpeg': 'imageio_ffmpeg',
    'APScheduler': 'apscheduler', 'python-telegram-bot': 'telegram',
    'pymupdf': 'fitz', 'duckduckgo-search': 'duckduckgo_search',
}
missing = []
broken = []
for line in Path(sys.argv[1]).read_text(encoding='utf-8-sig').splitlines():
    if not line.strip() or line.lstrip().startswith('#'):
        continue
    req = Requirement(line)
    if req.marker and not req.marker.evaluate():
        continue
    try:
        version = metadata.version(req.name)
    except metadata.PackageNotFoundError:
        missing.append(req.name)
        continue
    if req.specifier and not req.specifier.contains(version, prereleases=True):
        missing.append(req.name)
    module = modules.get(req.name, req.name.replace('-', '_'))
    try:
        available = importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        available = False
    if not available:
        broken.append(str(req) if req.name in missing else f"{req.name}=={version}")
print(json.dumps({'missing': missing, 'broken': broken}))
"""


def item(name, ok, detail, **fields):
    return {"name": name, "ok": ok, "detail": detail, **fields}


class DependencyManager:
    def __init__(self, root, bundled):
        self.root = Path(root)
        self.bundled = bundled
        self.frontend = self.root / "frontend"
        self.requirements = self.root / "requirements.txt"
        self.python = Path(sys.executable)
        if self.python.name.lower() == "pythonw.exe":
            self.python = self.python.with_name("python.exe")
        self.lock = threading.Lock()
        self.result = {"ok": True, "state": "idle", "bundled": bundled}

    def dispatch(self, action):
        with self.lock:
            if action == "status":
                return self.result.copy()
            if action not in ("verify", "install", "repair"):
                return {"ok": False, "error": "Ação de dependências inválida."}
            if self.bundled and action != "verify":
                return {"ok": False, "error": "Use o instalador do ULTRON para repor os arquivos do aplicativo."}
            if self.result["state"] == "running":
                return self.result.copy()
            self.result = {"ok": True, "state": "running", "action": action}
            threading.Thread(target=self._work, args=(action,), daemon=True).start()
            return self.result.copy()

    def _work(self, action):
        try:
            result = self.perform(action)
        except Exception:
            result = {"ok": True, "state": "attention", "action": action, "checks": [],
                      "errors": ["Não foi possível concluir a operação de dependências."]}
        with self.lock:
            self.result = result

    def perform(self, action):
        checks = self.check()
        errors = []
        incomplete = any(not check["ok"] for check in checks)
        if not self.bundled and (action == "install" or action == "repair" and incomplete):
            errors = self.install(action, checks)
            checks = self.check()
        return {
            "ok": True, "action": action,
            "state": "attention" if errors or any(not check["ok"] for check in checks) else "done",
            "checks": checks, "errors": errors, "bundled": self.bundled,
        }

    def run(self, command, cwd, timeout=40):
        env = {
            name: value for name, value in os.environ.items()
            if not name.startswith(("ELO_", "GOOGLE_", "GEMINI_", "OPENAI_", "ANTHROPIC_"))
        }
        completed = subprocess.run(
            [str(arg) for arg in command], cwd=cwd, env=env, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return completed.returncode, completed.stdout

    def npm(self):
        if os.name == "nt":
            node = shutil.which("node")
            if node:
                cli = Path(node).parent / "node_modules/npm/bin/npm-cli.js"
                if cli.is_file():
                    return [node, str(cli)]
            return []
        npm = shutil.which("npm")
        return [npm] if npm else []

    def check_python(self):
        try:
            code, output = self.run([self.python, "-B", "-c", PYTHON_PROBE, self.requirements], self.root)
            if code == 0:
                report = json.loads(output)
                code, conflicts = self.run([self.python, "-B", "-m", "pip", "--disable-pip-version-check", "check"], self.root)
                names = report["missing"] + report["broken"]
                if names:
                    return item("Python", False, "Pacotes ausentes ou incompatíveis: " + ", ".join(sorted(set(names))),
                                broken=report["broken"])
                if code != 0:
                    notes = []
                    for line in conflicts.splitlines()[:4]:
                        conflict = re.fullmatch(
                            r"([\w.-]+) [\w.+!-]+ has requirement ([\w.,<>=!~*+\[\] -]+), but you have ([\w.-]+ [\w.+!-]+)\.",
                            line,
                        )
                        if conflict:
                            package, requirement, installed = conflict.groups()
                            notes.append(f"{package} exige {requirement}. Instalado: {installed}.")
                    detail = " ".join(notes) or "O pip encontrou conflitos entre os pacotes instalados."
                    return item("Python", False, detail)
                return item("Python", True, "Pacotes declarados e compatibilidade conferidos.")
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
        return item("Python", False, "Não foi possível verificar o Python, o pip ou requirements.txt.")

    def check(self):
        index = self.frontend / "dist/index.html"
        frontend = item("Interface", index.is_file(), "Arquivos da interface disponíveis." if index.is_file()
                        else "A interface precisa ser gerada.")
        if self.bundled:
            modules = ("google.genai", "websockets", "psutil", "PIL", "mcp", "pypdf")
            missing = [name for name in modules if not self.has_module(name)]
            detail = "Bibliotecas incluídas no executável disponíveis."
            if missing:
                detail = "Arquivos do aplicativo ausentes: " + ", ".join(missing) + ". Reinstale o ULTRON."
            checks = [item("Python empacotado", not missing, detail), frontend]
        else:
            npm = self.npm()
            node_ok = False
            if npm:
                try:
                    code, _ = self.run([*npm, "ls", "--depth=0", "--include=dev", "--offline",
                                        "--no-update-notifier", "--logs-max=0"], self.frontend)
                    node_ok = code == 0
                except (OSError, subprocess.TimeoutExpired):
                    pass
            node_detail = ("Pacotes do frontend disponíveis." if node_ok else
                           "Há pendências nos pacotes do frontend." if npm else "Node.js com npm não encontrado.")
            checks = [self.check_python(), item("Node.js e npm", node_ok, node_detail), frontend]

        data = get_data_dir()
        profile = data / "config.json"
        try:
            servers = json.loads(profile.read_text(encoding="utf-8-sig")).get("mcp_servers", []) if profile.is_file() else []
            enabled = [server for server in servers if server.get("enabled")]
            import mcp_presets
            remote_catalog = {entry["id"]: entry for entry in mcp_presets._catalog()
                              if entry.get("runtime") == "http"}
            missing = []
            checked = 0
            for server in enabled:
                name = str(server.get("name") or server.get("id") or "MCP")
                url = str(server.get("url") or "").strip()
                preset = remote_catalog.get(server.get("id"))
                if not url and preset:
                    url = str(preset.get("url") or "").strip()
                if url:
                    parsed = urlsplit(url)
                    if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
                        checked += 1
                    else:
                        missing.append(f"{name} (URL remota inválida)")
                    continue
                command = str(server.get("command") or "").strip()
                if not command:
                    missing.append(name)
                    continue
                checked += 1
                if not (Path(command).is_file() or shutil.which(command)):
                    missing.append(name)
            detail = (f"{checked} conector(es) habilitado(s) com destino configurado." if not missing else
                      "Executáveis ou destinos inválidos: " + ", ".join(missing) + ". Revise Integrações.")
            checks.append(item("Conectores MCP", not missing, detail))
        except (OSError, ValueError, KeyError):
            checks.append(item("Conectores MCP", False, "Não foi possível ler os conectores configurados."))
        return checks

    @staticmethod
    def has_module(name):
        try:
            return find_spec(name) is not None
        except (ImportError, ValueError):
            return False

    def install(self, action, checks):
        by_name = {check["name"]: check for check in checks}
        errors = []

        def run_step(command, directory, error):
            try:
                code, _ = self.run(command, directory, 900)
                if code == 0:
                    return
            except (OSError, subprocess.TimeoutExpired):
                pass
            errors.append(error)

        python = by_name.get("Python", {})
        if action == "install" or not python.get("ok"):
            pip = [self.python, "-B", "-m", "pip", "--disable-pip-version-check", "--no-input", "install"]
            run_step([*pip, "-r", self.requirements], self.root, "O pip não conseguiu instalar requirements.txt.")
            broken = python.get("broken", [])
            if action == "repair" and broken and not errors:
                run_step([*pip, "--force-reinstall", "--no-deps", *broken], self.root,
                         "O pip não conseguiu repor os pacotes Python com arquivos ausentes.")

        if action == "install" or not by_name.get("Node.js e npm", {}).get("ok"):
            npm = self.npm()
            if npm:
                run_step([*npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--no-update-notifier"],
                         self.frontend, "O npm não conseguiu instalar os pacotes do frontend.")
            else:
                errors.append("Instale Node.js com npm e execute a operação novamente.")

        if by_name.get("Interface", {}).get("ok") is False:
            node = shutil.which("node")
            if node:
                run_step([node, self.frontend / "build-recovered.mjs"], self.frontend,
                         "Não foi possível gerar os arquivos da interface.")
            else:
                errors.append("Node.js é necessário para gerar os arquivos da interface.")
        if action == "repair" and by_name.get("Conectores MCP", {}).get("ok") is False:
            errors.extend(self.repair_mcp_binaries())
        return errors

    def repair_mcp_binaries(self):
        """Reinstala binários oficiais conhecidos; deixa comandos externos para configuração manual."""
        try:
            profile = get_data_dir() / "config.json"
            servers = json.loads(profile.read_text(encoding="utf-8-sig")).get("mcp_servers", []) if profile.is_file() else []
            import mcp_presets
            catalog = {entry["id"]: entry for entry in mcp_presets._catalog()}
        except (OSError, ValueError, TypeError):
            return ["Não foi possível ler a lista de servidores MCP para reparo."]

        errors = []
        for server in servers:
            if not isinstance(server, dict) or server.get("enabled") is not True:
                continue
            if server.get("url"):
                continue
            preset = catalog.get(str(server.get("id") or ""))
            if preset and preset.get("runtime") == "http":
                continue
            command = str(server.get("command") or "").strip()
            if not command or Path(command).is_file() or shutil.which(command):
                continue
            if not preset or preset.get("runtime") != "binary":
                errors.append(f"{server.get('name') or server.get('id')}: confira o comando e o PATH em Integrações.")
                continue
            try:
                mcp_presets.install_binary(preset)
            except Exception:
                errors.append(f"{server.get('name') or server.get('id')}: não foi possível baixar o binário oficial.")
        return errors


bundled = getattr(sys, "frozen", False)
project_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
dependency_manager = DependencyManager(project_root, bundled)

