#!/usr/bin/env python3
"""ULTRON Neural - inicializador unico (Windows e Linux).

Uso:
  python ultron.py                  prepara o ambiente (se preciso) e abre o app
  python ultron.py setup [--check]  prepara .venv, dependencias e interface (--check so informa)
  python ultron.py build            recompila a interface (frontend)
  python ultron.py stop             encerra os servicos locais
  python ultron.py daemon           executa o daemon 24h (elo_daemon_24h.py)
  python ultron.py shortcut         cria/atualiza o atalho na Area de Trabalho
  python ultron.py --reinstalar     limpa a instalacao anterior e refaz tudo (Windows)

Qualquer outro argumento e repassado para elo_desktop_app.py.
O atalho da Area de Trabalho usa pythonw.exe (sem janela de console).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SELF = Path(__file__).resolve()
ROOT = SELF.parent
IS_WINDOWS = os.name == "nt"
HEADLESS = sys.stdout is None  # pythonw.exe (atalho): sem console

VENV = ROOT / ".venv"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
STAMP = VENV / ".ultron-install-complete"
FRONTEND = ROOT / "frontend"
BROWSER_AGENT = ROOT / "tools" / "browser-agent"
PORTS = (13000, 18765, 18766)
PROCESS_MARKERS = ("web_gemini_server.py", "elo_desktop_app.py", "ws_server.py")
WINGET_FLAGS = ["--exact", "--source", "winget",
                "--accept-package-agreements", "--accept-source-agreements"]
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
COMMANDS = ("run", "setup", "build", "stop", "daemon", "shortcut")


# ----------------------------------------------------------------------------
# Saida e execucao de comandos
# ----------------------------------------------------------------------------
def _version() -> str:
    try:
        data = json.loads((ROOT / "ultron_version.json").read_text(encoding="utf-8"))
        return str(data.get("version") or "")
    except (OSError, ValueError):
        return ""


def _title() -> str:
    version = _version()
    return f"ULTRON Neural v{version}" if version else "ULTRON Neural"


def say(message: str = "") -> None:
    if not HEADLESS:
        try:
            print(message, flush=True)
        except UnicodeEncodeError:
            print(message.encode("ascii", "replace").decode("ascii"), flush=True)


def banner(title: str) -> None:
    say()
    say("=" * 72)
    say("  " + title)
    say("=" * 72)


def fail(message: str, code: int) -> int:
    say()
    say("[ERRO] " + message)
    if HEADLESS and IS_WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "ULTRON", 0x30)
    return code


def _stdio() -> dict:
    """Sem console (pythonw) os handles padrao sao invalidos: redireciona para NUL."""
    if HEADLESS:
        return {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL}
    return {}


def run(cmd, cwd=None, quiet=False) -> int:
    """Executa um comando e devolve o codigo de saida."""
    args = [str(part) for part in cmd]
    extra = _stdio()
    if quiet:
        extra = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                 "stderr": subprocess.DEVNULL}
    try:
        return subprocess.call(args, cwd=str(cwd or ROOT), **extra)
    except OSError as exc:
        say(f"[ERRO] nao foi possivel executar {args[0]}: {exc}")
        return 127


def _console_python() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file():
        return str(exe.with_name("python.exe"))
    return str(exe)


def _inside_venv() -> bool:
    try:
        return Path(sys.prefix).resolve() == VENV.resolve()
    except OSError:
        return False


def _add_winget_links() -> None:
    local = os.environ.get("LocalAppData")
    if not local:
        return
    links = Path(local) / "Microsoft" / "WinGet" / "Links"
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if links.is_dir() and str(links) not in parts:
        os.environ["PATH"] = str(links) + os.pathsep + os.environ.get("PATH", "")


# ----------------------------------------------------------------------------
# Python e ambiente virtual
# ----------------------------------------------------------------------------
_PROBE = ("import os, sys; ok = sys.version_info >= (3, 12) and sys.maxsize > 2**32 and "
          "os.path.normcase(os.path.realpath(sys.prefix)) != "
          "os.path.normcase(os.path.realpath(sys.argv[1])); raise SystemExit(0 if ok else 1)")


def _python_candidates() -> list:
    if not IS_WINDOWS:
        return [[sys.executable], ["python3"], ["python"]]
    local = os.environ.get("LocalAppData", "")
    files = os.environ.get("ProgramFiles", "")
    found = [[_console_python()], ["python"], ["py", "-3.12"]]
    if local:
        found.append([str(Path(local) / "Programs/Python/Python312/python.exe")])
    if files:
        found.append([str(Path(files) / "Python312/python.exe")])
    return found


def find_python():
    """Comando de um Python 3.12+ de 64 bits (fora da .venv do projeto), ou None."""
    for candidate in _python_candidates():
        if run(candidate + ["-c", _PROBE, str(VENV)], quiet=True) == 0:
            return candidate
    return None


def ensure_venv() -> int:
    if VENV_PY.is_file():
        return 0
    banner("Criando ambiente virtual (.venv)...")
    python = find_python()
    if python is None and IS_WINDOWS and shutil.which("winget"):
        say("[INFO] Python nao encontrado. Instalando Python 3.12 via winget (pode demorar)...")
        run(["winget", "install", "--id", "Python.Python.3.12"] + WINGET_FLAGS)
        python = find_python()
    if python is None:
        return fail("Python 3.12+ (64-bit) nao encontrado. Instale em https://python.org", 1)
    if run(python + ["-m", "venv", VENV]) != 0 or not VENV_PY.is_file():
        return fail("Falha ao criar a .venv", 2)
    say("[OK] .venv criada.")
    return 0


# ----------------------------------------------------------------------------
# Estado da instalacao (hash dos manifestos de dependencias)
# ----------------------------------------------------------------------------
def _manifests() -> list:
    if IS_WINDOWS:
        return ["requirements.txt", "requirements-lock-windows.txt",
                "frontend/package-lock.json", "frontend/package.json",
                "tools/browser-agent/package-lock.json", "tools/browser-agent/package.json"]
    return ["requirements_gemini_text.txt"]


def install_hash() -> str:
    digest = hashlib.sha256()
    for name in _manifests():
        path = ROOT / name
        digest.update(path.read_bytes() if path.is_file() else b"")
    return digest.hexdigest()


def setup_reasons() -> list:
    reasons = []
    if not VENV_PY.is_file():
        reasons.append("ambiente virtual (.venv) ausente")
    saved = STAMP.read_text(encoding="utf-8", errors="ignore").strip() if STAMP.is_file() else ""
    if saved != install_hash():
        reasons.append("dependencias novas, alteradas ou instalacao incompleta")
    if IS_WINDOWS:
        if not (FRONTEND / "node_modules/.bin/vite.cmd").is_file():
            reasons.append("dependencias do frontend ausentes")
        if not (BROWSER_AGENT / "node_modules/ws/package.json").is_file():
            reasons.append("dependencias do browser-agent ausentes")
    return reasons


def frontend_is_stale() -> bool:
    index = FRONTEND / "dist" / "index.html"
    if not index.is_file():
        return True
    built = index.stat().st_mtime
    sources = [FRONTEND / name for name in ("index.html", "android.html", "package.json",
                                            "package-lock.json", "tsconfig.json", "vite.config.ts")]
    for folder in ("src", "public"):
        base = FRONTEND / folder
        if base.is_dir():
            sources.extend(path for path in base.rglob("*") if path.is_file())
    return any(path.is_file() and path.stat().st_mtime > built for path in sources)


def pending_work(reinstall: bool = False) -> bool:
    if IS_WINDOWS and (reinstall or not STAMP.is_file()):
        return True
    if setup_reasons():
        return True
    return IS_WINDOWS and (frontend_is_stale() or _find_browser() is None)


# ----------------------------------------------------------------------------
# Etapas de instalacao
# ----------------------------------------------------------------------------
def clean_install() -> int:
    say("[INFO] Removendo a instalacao anterior e os arquivos gerados do projeto...")
    script = ROOT / "scripts" / "Preparar-Instalacao-ULTRON.ps1"
    code = run(["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", script])
    return 0 if code == 0 else 5


def install_python_deps() -> int:
    banner("Instalando dependencias Python...")
    py = str(VENV_PY)
    pip = [py, "-m", "pip", "install"]
    if not IS_WINDOWS:
        run(pip + ["--upgrade", "pip"])  # falha aqui nao e fatal
        return 0 if run(pip + ["-r", ROOT / "requirements_gemini_text.txt"]) == 0 else 2
    is_312 = run([py, "-c", "import sys; raise SystemExit(sys.version_info[:2] != (3, 12))"],
                 quiet=True) == 0
    first = pip + ["-r", ROOT / "requirements.txt"]
    if is_312:
        first += ["-c", ROOT / "requirements-lock-windows.txt"]
    steps = [
        first,
        # dlib-bin fornece o modulo dlib com wheel para Windows.
        pip + ["--only-binary=dlib-bin", "dlib-bin"],
        pip + ["face-recognition-models", "Click", "numpy"],
        pip + ["--no-deps", "face-recognition"],
        [py, "-c", "from elo_face_db import detect_faces; import numpy; "
                   "detect_faces(numpy.zeros((32,32,3), dtype=numpy.uint8))"],
    ]
    for step in steps:
        if run(step) != 0:
            return 2
    say("[OK] Dependencias Python instaladas.")
    return 0


def _node_ok() -> bool:
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        return False
    probe = "process.exit(Number(process.versions.node.split('.')[0]) < 22 ? 1 : 0)"
    return run([node, "-e", probe], quiet=True) == 0 and run([npm, "--version"], quiet=True) == 0


def ensure_node() -> int:
    banner("Verificando Node.js para compilar a interface...")
    if _node_ok():
        return 0
    if IS_WINDOWS and shutil.which("winget"):
        say("[INFO] Node.js nao encontrado. Instalando via winget (pode demorar)...")
        run(["winget", "install", "--id", "OpenJS.NodeJS.LTS"] + WINGET_FLAGS)
        # O winget pode nao atualizar o PATH deste processo.
        for base in (os.environ.get("ProgramFiles"), str(Path(os.environ.get("LocalAppData", "")) / "Programs")):
            folder = Path(base or "") / "nodejs"
            if base and (folder / "node.exe").is_file():
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
        if _node_ok():
            return 0
    return fail("Node.js 22+/npm nao funcionou. Instale ou repare o Node.js LTS em "
                "https://nodejs.org e tente novamente.", 3)


def install_node_deps() -> int:
    npm = shutil.which("npm")
    banner("Instalando dependencias da interface (frontend)...")
    if run([npm, "--prefix", BROWSER_AGENT, "ci", "--no-audit", "--no-fund"]) != 0:
        return fail("Falha ao instalar as dependencias do browser-agent.", 4)
    if run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND) != 0:
        return fail("Falha ao instalar/verificar as dependencias Node.js.", 4)
    say("[OK] Dependencias do frontend instaladas.")
    return 0


def build_frontend() -> int:
    banner("Compilando interface (frontend) - pode demorar alguns minutos...")
    if run([shutil.which("npm"), "run", "build"], cwd=FRONTEND) != 0:
        return fail("Falha ao compilar o frontend com npm run build.", 4)
    if not (FRONTEND / "dist" / "index.html").is_file():
        return fail("frontend/dist/index.html nao encontrado apos o build.", 4)
    say("[OK] Interface compilada.")
    return 0


def _browser_candidates() -> list:
    pf = os.environ.get("ProgramFiles", "")
    pf86 = os.environ.get("ProgramFiles(x86)", "")
    local = os.environ.get("LocalAppData", "")
    layout = [
        (pf86, "Microsoft/Edge/Application/msedge.exe"),
        (pf, "Microsoft/Edge/Application/msedge.exe"),
        (local, "Microsoft/Edge/Application/msedge.exe"),
        (pf, "Google/Chrome/Application/chrome.exe"),
        (pf86, "Google/Chrome/Application/chrome.exe"),
        (local, "Google/Chrome/Application/chrome.exe"),
        (pf, "BraveSoftware/Brave-Browser/Application/brave.exe"),
    ]
    return [Path(base) / rel for base, rel in layout if base]


def _find_browser():
    for path in _browser_candidates():
        if path.is_file():
            return path
    return None


def ensure_browser() -> bool:
    """True se ha um navegador Chromium; tenta instalar o Edge via winget."""
    if not IS_WINDOWS or _find_browser() is not None:
        return True
    winget = shutil.which("winget")
    if winget:
        say("[INFO] Nenhum navegador Chromium encontrado. Instalando o Microsoft Edge via winget...")
        if run([winget, "install", "--id", "Microsoft.Edge"] + WINGET_FLAGS) == 0:
            return _find_browser() is not None
    return False


def ensure_cloudflared() -> None:
    """Cloudflare Quick Tunnel para acesso remoto. O modo local funciona sem tunel."""
    probe = "import remote_access; raise SystemExit(not remote_access.find_cloudflared())"
    if run([VENV_PY, "-c", probe], quiet=True) == 0:
        return
    if run(["winget", "install", "--id", "Cloudflare.cloudflared"] + WINGET_FLAGS) != 0:
        say("[AVISO] Cloudflared indisponivel. O acesso remoto por tunel requer instalacao separada.")


def refresh_shortcut(wait: bool = True) -> int:
    """Atalho 'ULTRON Neural' na Area de Trabalho: pythonw.exe ultron.py (sem console)."""
    if not IS_WINDOWS:
        return 0
    pythonw = VENV / "Scripts" / "pythonw.exe"
    if not pythonw.is_file():
        pythonw = Path(sys.executable).with_name("pythonw.exe")
    target = pythonw if pythonw.is_file() else Path(sys.executable)
    env = dict(os.environ,
               ULTRON_SC_TARGET=str(target), ULTRON_SC_ARGS=f'"{SELF}"', ULTRON_SC_DIR=str(ROOT),
               ULTRON_SC_ICON=str(FRONTEND / "public" / "jinx-icons" / "01.ico") + ",0")
    script = ("$p = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ULTRON Neural.lnk'; "
              "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p); "
              "$s.TargetPath = $env:ULTRON_SC_TARGET; $s.Arguments = $env:ULTRON_SC_ARGS; "
              "$s.WorkingDirectory = $env:ULTRON_SC_DIR; $s.IconLocation = $env:ULTRON_SC_ICON; "
              "$s.Description = 'Iniciar ULTRON Neural'; $s.Save()")
    cmd = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive",
           "-ExecutionPolicy", "Bypass", "-Command", script]
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
             "stderr": subprocess.DEVNULL}
    try:
        if not wait:
            subprocess.Popen(cmd, env=env, creationflags=CREATE_NO_WINDOW, **quiet)
            return 0
        code = subprocess.call(cmd, env=env, creationflags=CREATE_NO_WINDOW, **quiet)
    except OSError:
        code = 1
    say("[OK] Atalho ULTRON Neural criado/atualizado na Area de Trabalho."
        if code == 0 else "[AVISO] Nao foi possivel criar o atalho na Area de Trabalho.")
    return code


# ----------------------------------------------------------------------------
# Preparacao completa do ambiente
# ----------------------------------------------------------------------------
def prepare(reinstall: bool = False) -> int:
    clean = IS_WINDOWS and (reinstall or not STAMP.is_file())
    reasons = setup_reasons()
    if clean and _inside_venv():
        # A .venv sera apagada: precisa rodar fora dela.
        system = find_python()
        if system is None:
            return fail("Para limpar a instalacao, rode com o Python do sistema "
                        "(nao o da .venv): py -3.12 ultron.py --reinstalar", 5)
        say("[INFO] Reexecutando com o Python do sistema para limpar a .venv...")
        return subprocess.call(system + [str(SELF), "setup"] + (["--reinstalar"] if reinstall else []),
                               cwd=str(ROOT))
    if clean:
        code = clean_install()
        if code:
            return code
    code = ensure_venv()
    if code:
        return code
    deps = bool(reasons) or clean  # equivale ao INSTALL_DEPS do antigo .cmd
    stale = IS_WINDOWS and frontend_is_stale()
    if IS_WINDOWS:
        refresh_shortcut(wait=False)
    if deps:
        code = install_python_deps()
        if code:
            return code
    if IS_WINDOWS:
        if deps or stale:
            code = ensure_node() or (install_node_deps() if deps else 0) or build_frontend()
            if code:
                return code
        if not ensure_browser():
            return fail("Nenhum navegador Chromium encontrado apos a tentativa de instalacao.", 3)
        _add_winget_links()
        if deps:
            ensure_cloudflared()
    if deps:
        STAMP.write_text(install_hash() + "\n", encoding="utf-8")
    _add_winget_links()
    return 0


# ----------------------------------------------------------------------------
# Comandos
# ----------------------------------------------------------------------------
def relaunch_in_console(args: list) -> int:
    """Executa uma etapa demorada em uma janela de console visivel (atalho sem console)."""
    env = dict(os.environ, ULTRON_PAUSE_ON_ERROR="1")
    return subprocess.call([_console_python(), str(SELF)] + args, cwd=str(ROOT), env=env,
                           creationflags=CREATE_NEW_CONSOLE)


def _exec_compiled(args: list) -> None:
    """Linux: se existir o binario compilado, executa direto, sem depender de Python."""
    for candidate in (ROOT / "dist/ULTRON/ULTRON", ROOT / "Elo", ROOT / "dist/Elo/Elo"):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            os.execv(str(candidate), [str(candidate)] + args)


def run_app(args: list) -> int:
    banner(f"[{_title()}] Iniciando aplicativo desktop...")
    say("  Executando: elo_desktop_app.py")
    say("  Janela dedicada do navegador sera aberta automaticamente.")
    say("  Pressione Ctrl+C para encerrar o servidor.")
    flags = CREATE_NO_WINDOW if HEADLESS else 0
    proc = subprocess.Popen([str(VENV_PY), str(ROOT / "elo_desktop_app.py")] + args,
                            cwd=str(ROOT), creationflags=flags, **_stdio())
    try:
        code = proc.wait()
    except KeyboardInterrupt:
        # O app tambem recebe o Ctrl+C e faz a propria limpeza; aguarda antes de forcar.
        try:
            code = proc.wait(timeout=20)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            proc.terminate()
            code = 0
    if code and HEADLESS:
        fail(f"Falha ao iniciar o ULTRON (codigo {code}).", code)
    return code or 0


def cmd_run(args: list, reinstall: bool) -> int:
    if not IS_WINDOWS:
        _exec_compiled(args)
    if HEADLESS and pending_work(reinstall):
        relaunch_in_console(["setup"] + (["--reinstalar"] if reinstall else []))
        reinstall = False
        if pending_work():
            return fail("A preparacao do ambiente nao foi concluida. "
                        "Rode 'python ultron.py setup' em um terminal para ver o erro.", 2)
    banner(f"{_title()} - verificando ambiente...")
    code = prepare(reinstall)
    if code:
        return code
    return run_app(args)


def cmd_setup(reinstall: bool, check: bool) -> int:
    if check:
        reasons = setup_reasons()
        if IS_WINDOWS and (reinstall or not STAMP.is_file()):
            reasons.append("instalacao limpa sera executada (--reinstalar ou stamp ausente)")
        if IS_WINDOWS and frontend_is_stale():
            reasons.append("interface (frontend/dist) desatualizada")
        if IS_WINDOWS and _find_browser() is None:
            reasons.append("navegador Chromium ausente")
        say("Nada a fazer: ambiente em dia." if not reasons else
            "Pendencias:\n  - " + "\n  - ".join(reasons))
        return 1 if reasons else 0
    banner(f"{_title()} - preparando ambiente...")
    code = prepare(reinstall)
    if code == 0:
        banner("Ambiente pronto. Abra o app com: python ultron.py")
    return code


def cmd_build() -> int:
    return ensure_node() or build_frontend()


def _stop_fallback() -> int:
    if IS_WINDOWS:
        ports = ",".join(str(port) for port in PORTS)
        script = (f"Get-NetTCPConnection -LocalPort {ports} -ErrorAction SilentlyContinue | "
                  "Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object "
                  "{ Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }")
        run(["powershell", "-NoProfile", "-Command", script])
        say("Servicos locais liberados.")
    else:
        say("psutil indisponivel: rode 'python ultron.py setup' e tente novamente.")
    return 0


def cmd_stop() -> int:
    banner("[ULTRON Neural] Encerrando servicos locais...")
    try:
        import psutil
    except ImportError:
        if VENV_PY.is_file() and not _inside_venv():
            return run([VENV_PY, SELF, "stop"])
        return _stop_fallback()
    pids = set()
    try:
        for conn in psutil.net_connections(kind="inet"):
            if conn.pid and conn.laddr and conn.laddr.port in PORTS:
                pids.add(conn.pid)
    except psutil.Error:
        pass
    for proc in psutil.process_iter(["pid", "cmdline"]):
        cmdline = " ".join(proc.info.get("cmdline") or []).lower()
        if any(marker in cmdline for marker in PROCESS_MARKERS):
            pids.add(proc.info["pid"])
    pids.discard(os.getpid())
    procs = []
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            procs.append(proc)
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=5)
    for proc in alive:
        try:
            proc.kill()
        except psutil.Error:
            pass
    say(f"Processos encerrados com sucesso: {len(procs)}" if procs
        else "Nenhum processo ativo encontrado.")
    say("Portas liberadas: " + ", ".join(str(port) for port in PORTS))
    return 0


def cmd_daemon(args: list) -> int:
    if not VENV_PY.is_file():
        return fail("Ambiente nao preparado. Rode primeiro: python ultron.py setup", 2)
    return run([VENV_PY, ROOT / "elo_daemon_24h.py"] + args)


def main(argv: list) -> int:
    args = list(argv)
    if args and args[0] in ("-h", "--help", "/?"):
        say(__doc__)
        return 0
    command = "run"
    if args and args[0].lower() in COMMANDS:
        command = args.pop(0).lower()
    reinstall = any(arg.lower() == "--reinstalar" for arg in args)
    check = "--check" in args
    args = [arg for arg in args if arg.lower() != "--reinstalar" and arg != "--check"]
    if command == "setup":
        code = cmd_setup(reinstall, check)
    elif command == "build":
        code = cmd_build()
    elif command == "stop":
        code = cmd_stop()
    elif command == "daemon":
        code = cmd_daemon(args)
    elif command == "shortcut":
        code = refresh_shortcut()
    else:
        code = cmd_run(args, reinstall)
    if code and os.environ.get("ULTRON_PAUSE_ON_ERROR"):
        try:
            input("\nPressione Enter para fechar...")
        except EOFError:
            pass
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
