from __future__ import annotations

import atexit
import ctypes
from ctypes import wintypes
import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

# Configure default ports
HTTP_PORT = 13000
WS_PORT = 18765
LIVE_PORT = 18766

_single_instance_mutex = None
_job_handle = None
_log_stream_singleton = None


def _selected_ultron_icon(dist: Path) -> Path:
    import elo_config

    try:
        selected = elo_config._read_config_json()["app_settings"]["app_icon"]
    except (OSError, ValueError):
        selected = "04"
    icon = dist / "ultron-icons" / f"{selected}.ico"
    return icon if icon.is_file() else dist / "ultron-icons" / "04.ico"


def _selected_jinx_icon(dist: Path) -> Path:
    """Ícone principal do app: o da JINX escolhido em Configurações ('default' usa jinx-icons/01.ico)."""
    import elo_config

    try:
        selected = elo_config._read_config_json()["app_settings"]["jinx_app_icon"]
    except (OSError, ValueError, KeyError, TypeError):
        selected = "default"
    if selected not in elo_config.APP_ICON_IDS["jinx_app_icon"]:
        selected = "default"
    if selected == "default":
        selected = "01"
    icon = dist / "jinx-icons" / f"{selected}.ico"
    return icon if icon.is_file() else _selected_ultron_icon(dist)


def create_desktop_shortcut() -> Path:
    """Create or refresh the current user's Windows shortcut."""
    import pythoncom
    from win32com.client import Dispatch
    from win32com.shell import shell, shellcon

    frozen = getattr(sys, "frozen", False)
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    if frozen:
        target, arguments, workdir = Path(sys.executable), "", Path(sys.executable).parent
    else:
        # Fonte: pythonw.exe (sem console) + ultron.py, o inicializador unico.
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        target = pythonw if pythonw.is_file() else Path(sys.executable)
        arguments, workdir = f'"{root / "ultron.py"}"', root
    if not target.is_file() or (not frozen and not (root / "ultron.py").is_file()):
        raise FileNotFoundError("Inicializador do ULTRON indisponível.")

    icon = _selected_jinx_icon(root / "frontend" / "dist")

    desktop = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0))
    pythoncom.CoInitialize()
    shortcut = automation = None
    try:
        automation = Dispatch("WScript.Shell")
        shortcut_path = desktop / "ULTRON Neural.lnk"
        with tempfile.TemporaryDirectory(dir=desktop) as directory:
            pending = Path(directory) / shortcut_path.name
            shortcut = automation.CreateShortcut(str(pending))
            shortcut.TargetPath = str(target)
            shortcut.Arguments = arguments
            shortcut.WorkingDirectory = str(workdir)
            shortcut.Description = "Abrir ULTRON Neural"
            if icon.is_file():
                shortcut.IconLocation = f"{icon},0"
            shortcut.Save()
            pending.replace(shortcut_path)
        return shortcut_path
    finally:
        shortcut = automation = None
        pythoncom.CoUninitialize()


class _SafeLogStream(io.TextIOBase):
    """Stream seguro com rotação simples para modo GUI sem console (PyInstaller console=False)."""

    def __init__(self, log_path: Path, max_bytes: int = 512 * 1024) -> None:
        self._path = log_path
        self._max_bytes = max_bytes
        self._lock = threading.Lock()
        self._fp = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            if self._path.is_file() and self._path.stat().st_size > self._max_bytes:
                backup = self._path.with_suffix(".log.1")
                try:
                    self._path.replace(backup)
                except Exception:
                    pass
            self._fp = open(self._path, "a", encoding="utf-8", errors="replace", buffering=1)
        except Exception:
            self._fp = None

    @property
    def encoding(self) -> str:
        return "utf-8"

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, s: str) -> int:
        if not s:
            return 0
        with self._lock:
            if self._fp is not None:
                try:
                    written = self._fp.write(s)
                    self._fp.flush()
                    return written
                except Exception:
                    return len(s)
        return len(s)

    def flush(self) -> None:
        with self._lock:
            if self._fp is not None:
                try:
                    self._fp.flush()
                except Exception:
                    pass

    def close(self) -> None:
        with self._lock:
            if self._fp is not None:
                try:
                    self._fp.flush()
                    self._fp.close()
                except Exception:
                    pass
                self._fp = None


def ensure_stdio_streams() -> Path:
    """Garante sys.stdout e sys.stderr válidos em executável GUI Windows (console=False)."""
    global _log_stream_singleton
    try:
        from commercial_paths import get_data_dir
        log_dir = get_data_dir() / "logs"
    except Exception:
        log_dir = get_pid_file_path().parent / "logs"
    log_path = log_dir / "elo_desktop.log"

    if sys.stdout is None or sys.stderr is None:
        stream = _SafeLogStream(log_path)
        _log_stream_singleton = stream
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream
    return log_path


def init_job_object() -> bool:
    """Cria um Job Object no Windows com KILL_ON_JOB_CLOSE para que qualquer processo filho morra com o pai."""
    global _job_handle
    if os.name != 'nt':
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.AssignProcessToJobObject.restype = ctypes.c_bool
        kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.SetInformationJobObject.restype = ctypes.c_bool
        kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.restype = ctypes.c_bool
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ('ReadOperationCount', ctypes.c_uint64),
                ('WriteOperationCount', ctypes.c_uint64),
                ('OtherOperationCount', ctypes.c_uint64),
                ('ReadTransferCount', ctypes.c_uint64),
                ('WriteTransferCount', ctypes.c_uint64),
                ('OtherTransferCount', ctypes.c_uint64),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ('PerProcessUserTimeLimit', ctypes.c_int64),
                ('PerJobUserTimeLimit', ctypes.c_int64),
                ('LimitFlags', ctypes.c_uint32),
                ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t),
                ('ActiveProcessLimit', ctypes.c_uint32),
                ('Affinity', ctypes.c_size_t),
                ('PriorityClass', ctypes.c_uint32),
                ('SchedulingClass', ctypes.c_uint32),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ('IoInfo', IO_COUNTERS),
                ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryLimit', ctypes.c_size_t),
                ('PeakJobMemoryLimit', ctypes.c_size_t),
            ]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return False

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        JobObjectExtendedLimitInformation = 9
        res = kernel32.SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not res:
            kernel32.CloseHandle(job)
            return False

        current_proc = kernel32.GetCurrentProcess()
        if kernel32.AssignProcessToJobObject(job, current_proc):
            _job_handle = job
            return True
        else:
            kernel32.CloseHandle(job)
            return False
    except Exception:
        return False


def get_pid_file_path() -> Path:
    if os.name == 'nt':
        local_app = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
    elif sys.platform == 'darwin':
        local_app = Path.home() / 'Library' / 'Application Support'
    else:
        local_app = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config')))
    return local_app / 'EloCommercial' / 'elo_runtime.pid'


def write_pid_file(pid: int) -> None:
    try:
        p = get_pid_file_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(pid), encoding='utf-8')
    except Exception:
        pass


def remove_pid_file(pid: int | None = None) -> None:
    try:
        p = get_pid_file_path()
        if p.is_file():
            if pid is not None:
                content = p.read_text(encoding='utf-8').strip()
                if content != str(pid):
                    return
            p.unlink(missing_ok=True)
    except Exception:
        pass


def takeover_existing_instances(current_pid: int | None = None, ports: list[int] | None = None) -> int:
    """Localiza qualquer instância anterior do ULTRON ou processos travados nas portas e derruba para que a nova instância suba limpa."""
    import psutil
    if current_pid is None:
        current_pid = os.getpid()
    if ports is None:
        ports = [HTTP_PORT, WS_PORT, LIVE_PORT]

    # Windows virtualenv starts Python through a parent with the same script in argv.
    protected_pids = {current_pid}
    try:
        protected_pids.update(parent.pid for parent in psutil.Process(current_pid).parents())
    except psutil.Error:
        pass

    terminated_count = 0
    targets = []
    pid_file = get_pid_file_path()
    recorded_pid = None
    if pid_file.is_file():
        try:
            recorded_pid = int(pid_file.read_text(encoding='utf-8').strip())
        except Exception:
            recorded_pid = None

    port_pids: set[int] = set()
    try:
        for conn in psutil.net_connections(kind='inet'):
            if conn.pid and conn.laddr and conn.laddr.port in ports and conn.status == psutil.CONN_LISTEN:
                port_pids.add(conn.pid)
    except Exception:
        port_pids = set()

    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            pid = proc.info.get('pid') or proc.pid
            if pid in protected_pids:
                continue

            name = (proc.info.get('name') or proc.name() or '').lower()
            cmdline = proc.info.get('cmdline') if hasattr(proc, 'info') and isinstance(proc.info, dict) else None
            if cmdline is None:
                try:
                    cmdline = proc.cmdline()
                except Exception:
                    cmdline = []
            joined_cmd = os.path.normcase(' '.join(str(part) for part in cmdline))

            # 1. PID gravado no arquivo de runtime
            if recorded_pid and pid == recorded_pid:
                targets.append(proc)
                continue

            # 2. Executável ULTRON.exe
            if name in ('ultron.exe', 'elo.exe'):
                targets.append(proc)
                continue

            # 3. Processo Python rodando módulos do ULTRON
            if 'python' in name and any(m in joined_cmd for m in ['elo_desktop_app.py', 'web_gemini_server.py']):
                targets.append(proc)
                continue

            # 4. Processo do navegador associado ao app_profile do ULTRON
            if 'elocommercial' in joined_cmd and 'app_profile' in joined_cmd:
                targets.append(proc)
                continue

            # 5. Processo ouvindo nas portas do ULTRON (13000, 18765, 18766)
            if pid in port_pids:
                targets.append(proc)
                continue
        except Exception:
            continue

    seen_pids = set()
    unique_targets = []
    for t in targets:
        if t.pid not in seen_pids and t.pid not in protected_pids:
            seen_pids.add(t.pid)
            unique_targets.append(t)

    for p in unique_targets:
        try:
            p.terminate()
            terminated_count += 1
        except Exception:
            pass

    if unique_targets:
        try:
            _, alive = psutil.wait_procs(unique_targets, timeout=1.2)
            for p in alive:
                try:
                    p.kill()
                except Exception:
                    pass
        except Exception:
            pass

    remove_pid_file()
    write_pid_file(current_pid)
    return terminated_count


def focus_existing_elo_window() -> bool:
    """Tenta localizar e trazer a janela ativa do ULTRON para a frente da tela sem tocar em outros navegadores."""
    if os.name != 'nt':
        return False
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL

    target_hwnds = []

    def enum_cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value.strip()
            # Match estrito da janela do ULTRON, nunca substrings soltas em abas do navegador
            if title == "ULTRON Neural" or title.startswith("ULTRON Neural - "):
                target_hwnds.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    if target_hwnds:
        SW_RESTORE = 9
        for h in target_hwnds:
            if user32.IsIconic(h):
                user32.ShowWindow(h, SW_RESTORE)
            user32.SetForegroundWindow(h)
        return True
    return False



def _wait_ports_available(ports: list[int], timeout: float = 1.8) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        held: list[socket.socket] = []
        busy = False
        try:
            for port in ports:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                held.append(sock)
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    sock.bind(('127.0.0.1', port))
                except OSError:
                    busy = True
                    break
        finally:
            for sock in held:
                try:
                    sock.close()
                except Exception:
                    pass
        if not busy:
            return
        time.sleep(0.08)


def enforce_single_instance(ports=None) -> bool:
    """Garante que qualquer instância anterior (mesmo travada) seja cortada e a nova assuma o controle com portas limpas."""
    ports = list(ports or (HTTP_PORT, WS_PORT, LIVE_PORT))
    killed = takeover_existing_instances(os.getpid(), ports)
    if killed:
        _wait_ports_available(ports, timeout=1.8)
    else:
        time.sleep(0.05)
    return True


def resolve_base_dir() -> Path:
    if getattr(sys, 'frozen', False):
        base = Path(sys._MEIPASS if hasattr(sys, '_MEIPASS') else sys.executable).resolve()
        if not base.is_dir():
            base = base.parent
        return base
    return Path(__file__).resolve().parent


def configure_runtime_env(ports=None) -> Path:
    base_dir = resolve_base_dir()
    http_port, ws_port, live_port = ports or (HTTP_PORT, WS_PORT, LIVE_PORT)
    os.environ['ELO_HTTP_PORT'] = str(http_port)
    os.environ['ELO_WS_PORT'] = str(ws_port)
    os.environ['ELO_LIVE_PORT'] = str(live_port)
    os.environ['ELO_NO_BROWSER'] = '1'
    os.environ.setdefault('GOOGLE_GENAI_API_VERSION', 'v1beta')

    candidates = [
        base_dir / '_internal' / 'frontend' / 'dist',
        base_dir / 'frontend' / 'dist',
        base_dir.parent / 'frontend' / 'dist',
        base_dir.parent / '_internal' / 'frontend' / 'dist',
    ]
    dist_dir = None
    for c in candidates:
        if (c / 'index.html').is_file():
            dist_dir = c
            break

    if dist_dir is None:
        dist_dir = candidates[0]

    os.environ['ELO_DIST_DIR'] = str(dist_dir.resolve())
    if getattr(sys, 'frozen', False):
        try:
            import certifi
            ca_path = Path(certifi.where())
            if ca_path.is_file():
                os.environ.setdefault('SSL_CERT_FILE', str(ca_path))
                os.environ.setdefault('REQUESTS_CA_BUNDLE', str(ca_path))
        except Exception:
            pass
    return base_dir


def find_app_browser() -> str | None:
    import shutil
    if os.name == 'nt':
        prog_x86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
        prog_64 = os.environ.get('ProgramFiles', r'C:\Program Files')
        local_app = os.environ.get('LOCALAPPDATA', '')

        candidates = [
            Path(prog_x86) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
            Path(prog_64) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
            Path(local_app) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
            Path(prog_64) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
            Path(prog_x86) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
            Path(local_app) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
            Path(prog_64) / 'BraveSoftware' / 'Brave-Browser' / 'Application' / 'brave.exe',
            Path(prog_x86) / 'BraveSoftware' / 'Brave-Browser' / 'Application' / 'brave.exe',
            Path(local_app) / 'BraveSoftware' / 'Brave-Browser' / 'Application' / 'brave.exe',
            Path(prog_64) / 'Vivaldi' / 'Application' / 'vivaldi.exe',
            Path(local_app) / 'Vivaldi' / 'Application' / 'vivaldi.exe',
        ]
        for p in candidates:
            if p.is_file():
                return str(p)
        return None

    if sys.platform == 'darwin':
        mac_candidates = [
            Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
            Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
            Path('/Applications/Brave Browser.app/Contents/MacOS/Brave Browser'),
            Path('/Applications/Chromium.app/Contents/MacOS/Chromium'),
        ]
        for p in mac_candidates:
            if p.is_file():
                return str(p)
        return None

    for cmd in (
        'google-chrome',
        'google-chrome-stable',
        'chromium',
        'chromium-browser',
        'microsoft-edge',
        'microsoft-edge-stable',
        'brave-browser',
    ):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def configure_profile_permissions(profile_dir: Path, port: int) -> None:
    """Pré-autoriza microfone e câmera no perfil do navegador para a URL local do ULTRON."""
    try:
        default_dir = profile_dir / 'Default'
        default_dir.mkdir(parents=True, exist_ok=True)
        pref_file = default_dir / 'Preferences'
        prefs: dict = {}
        if pref_file.is_file():
            import json
            try:
                prefs = json.loads(pref_file.read_text(encoding='utf-8'))
            except Exception:
                prefs = {}
        if not isinstance(prefs, dict):
            prefs = {}
        profile = prefs.setdefault('profile', {})
        content_settings = profile.setdefault('content_settings', {})
        exceptions = content_settings.setdefault('exceptions', {})
        mic = exceptions.setdefault('media_stream_mic', {})
        camera = exceptions.setdefault('media_stream_camera', {})

        origin_key = f"http://127.0.0.1:{port},*"
        mic[origin_key] = {"setting": 1}
        camera[origin_key] = {"setting": 1}

        import json
        pref_file.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass


def build_browser_launch_args(browser_exe: str, url: str, profile_dir: Path) -> list[str]:
    return [
        browser_exe,
        f'--app={url}',
        '--new-window',
        '--start-fullscreen',
        '--app-id=EloNeuralApp',
        '--class=EloNeuralApp',
        '--window-size=1366,850',
        f'--user-data-dir={profile_dir}',
        '--no-first-run',
        '--no-default-browser-check',
        '--autoplay-policy=no-user-gesture-required',
        '--disable-background-mode',
        '--disable-background-networking',
        '--disable-extensions',
        '--disable-sync',
        '--disable-default-apps',
        '--no-service-autorun',
        '--disable-features=BackgroundMode',
    ]


def terminate_profile_browser_processes(
    profile_dir: Path | str | None,
    proc: subprocess.Popen | None = None,
) -> int:
    """Encerra apenas processos de navegador pertencentes ao perfil isolado do ULTRON (app_profile)."""
    terminated_count = 0
    if proc is not None:
        try:
            if proc.poll() is None:
                proc.terminate()
                terminated_count += 1
        except Exception:
            pass

    if not profile_dir:
        return terminated_count

    try:
        import psutil
        norm_profile = os.path.normcase(str(Path(profile_dir).resolve()))
        raw_profile = os.path.normcase(str(profile_dir))
        targets = []
        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = p.info.get('cmdline') if hasattr(p, 'info') and isinstance(p.info, dict) else p.cmdline()
                if not cmdline:
                    continue
                joined = os.path.normcase(' '.join(str(part) for part in cmdline))
                if norm_profile in joined or raw_profile in joined:
                    targets.append(p)
            except Exception:
                continue

        for p in targets:
            try:
                p.terminate()
                terminated_count += 1
            except Exception:
                pass

        if targets:
            try:
                _, alive = psutil.wait_procs(targets, timeout=1.5)
                for p in alive:
                    try:
                        p.kill()
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass

    return terminated_count


def _launcher_console_is_private(console_pids, process) -> bool:
    """Only a transient CMD created for the launcher may be hidden."""
    import psutil

    launcher_pids = {process.pid}
    try:
        for parent in process.parents():
            launcher_pids.add(parent.pid)
            name = parent.name().casefold()
            if name in ("python.exe", "pythonw.exe"):
                continue
            if name != "cmd.exe":
                return False
            args = [argument.casefold() for argument in parent.cmdline()[1:]]
            return ("/c" in args and any("iniciar-ultron.cmd" in argument for argument in args)
                    and console_pids <= launcher_pids)
    except psutil.Error:
        pass
    return False


def hide_launcher_console() -> None:
    if os.name != "nt":
        return
    import psutil

    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32
    kernel32.GetConsoleWindow.restype = wintypes.HWND
    kernel32.GetConsoleProcessList.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]
    kernel32.GetConsoleProcessList.restype = wintypes.DWORD
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    hwnd = kernel32.GetConsoleWindow()
    if not hwnd:
        return
    pids = (wintypes.DWORD * 16)()
    count = kernel32.GetConsoleProcessList(pids, len(pids))
    if 0 < count <= len(pids) and _launcher_console_is_private(set(pids[:count]), psutil.Process()):
        user32.ShowWindow(hwnd, 0)  # SW_HIDE


def _set_browser_window_icons(browser_pid: int, path: Path) -> list[int]:
    """Apply the selected icon only to top-level windows owned by our browser."""
    if os.name != "nt" or not path.is_file():
        return []
    import win32api
    import win32con
    import win32gui
    import win32process

    windows = []

    def collect(hwnd, _):
        try:
            if (win32gui.IsWindowVisible(hwnd)
                    and win32process.GetWindowThreadProcessId(hwnd)[1] == browser_pid
                    and win32gui.GetClassName(hwnd).startswith("Chrome_WidgetWin")):
                windows.append(hwnd)
        except win32gui.error:
            pass
        return True

    win32gui.EnumWindows(collect, None)
    handles = []
    for kind, size_x, size_y in (
        (win32con.ICON_BIG, win32con.SM_CXICON, win32con.SM_CYICON),
        (win32con.ICON_SMALL, win32con.SM_CXSMICON, win32con.SM_CYSMICON),
    ):
        if not windows:
            break
        try:
            icon = win32gui.LoadImage(0, str(path), win32con.IMAGE_ICON,
                                      win32api.GetSystemMetrics(size_x), win32api.GetSystemMetrics(size_y),
                                      win32con.LR_LOADFROMFILE)
        except win32gui.error:
            continue
        assigned = False
        for hwnd in windows:
            try:
                win32gui.SendMessageTimeout(hwnd, win32con.WM_SETICON, kind, icon,
                                            win32con.SMTO_ABORTIFHUNG, 300)
                assigned = True
            except win32gui.error:
                continue
        if assigned:
            handles.append(icon)
        else:
            win32gui.DestroyIcon(icon)
    return handles


def wait_for_app_exit(
    proc: subprocess.Popen | None,
    profile_dir: Path | None,
    ws_server_module,
    *,
    hide_console: bool = False,
    window_icon: Path | None = None,
) -> None:
    """Aguarda o fechamento da janela do ULTRON e encerra processos órfãos do app_profile."""
    started_at = time.monotonic()
    proc_exited_at: float | None = None
    icon_handles: list[int] = []
    icon_ready_at: float | None = None
    try:
        while True:
            time.sleep(0.4)
            now = time.monotonic()

            if ws_server_module.should_auto_shutdown(grace_seconds=3.5):
                break

            if hide_console and ws_server_module.has_active_clients():
                hide_launcher_console()
                hide_console = False
            if window_icon and proc is not None and ws_server_module.has_active_clients():
                if icon_ready_at is None:
                    # Let Chromium finish assigning the favicon before setting the window icon.
                    icon_ready_at = now + 2.0
                elif now >= icon_ready_at:
                    icon_handles = _set_browser_window_icons(proc.pid, window_icon)
                    if icon_handles:
                        window_icon = None

            if proc is not None and proc.poll() is not None:
                if proc_exited_at is None:
                    proc_exited_at = now
                if not ws_server_module.has_active_clients() and (now - proc_exited_at) >= 2.0 and (now - started_at) >= 8.0:
                    break
    finally:
        terminate_profile_browser_processes(profile_dir, proc)
        if icon_handles:
            import win32gui
            for icon in icon_handles:
                win32gui.DestroyIcon(icon)
        remove_pid_file(os.getpid())


def terminate_current_process_tree() -> None:
    """Garante que nenhum processo filho (Python, Node, subprocessos) continue órfão ao encerrar o ULTRON."""
    try:
        import psutil
        current = psutil.Process()
        children = current.children(recursive=True)
        for child in children:
            try:
                child.terminate()
            except Exception:
                pass
        if children:
            _, alive = psutil.wait_procs(children, timeout=1.0)
            for a in alive:
                try:
                    a.kill()
                except Exception:
                    pass
    except Exception:
        pass


def _is_port_bindable(port: int) -> bool:
    if not isinstance(port, int) or port <= 0 or port > 65535:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _pick_free_port(preferred: int, used: set[int]) -> int:
    for offset in range(0, 65):
        candidate = preferred + offset
        if candidate > 65535:
            break
        if candidate not in used and _is_port_bindable(candidate):
            return candidate
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])
        if port not in used:
            return port
    return preferred


def resolve_available_ports(
    http_default: int = HTTP_PORT,
    ws_default: int = WS_PORT,
    live_default: int = LIVE_PORT,
) -> tuple[int, int, int]:
    """Usa portas padrão (13000/18765/18766) ou faz fallback automático caso estejam ocupadas."""
    used: set[int] = set()
    http_port = _pick_free_port(http_default, used)
    used.add(http_port)
    ws_port = _pick_free_port(ws_default, used)
    used.add(ws_port)
    live_port = _pick_free_port(live_default, used)
    used.add(live_port)
    os.environ["ELO_HTTP_PORT"] = str(http_port)
    os.environ["ELO_WS_PORT"] = str(ws_port)
    os.environ["ELO_LIVE_PORT"] = str(live_port)
    return http_port, ws_port, live_port


def _show_desktop_launch_error(message: str) -> None:
    print(message, file=sys.stderr)
    if os.name == 'nt' and not sys.stderr.isatty():
        ctypes.windll.user32.MessageBoxW(0, message, "Erro de Inicialização — ULTRON", 0x10)


def main(*, ports=None, hide_console: bool = False) -> int:
    ensure_stdio_streams()
    init_job_object()
    preferred_ports = ports or (HTTP_PORT, WS_PORT, LIVE_PORT)
    browser_exe = find_app_browser()
    if not browser_exe:
        _show_desktop_launch_error("Nenhum Chrome, Edge ou Chromium foi encontrado para abrir a janela dedicada.")
        return 3
    if not enforce_single_instance(preferred_ports):
        return 0

    configure_runtime_env(preferred_ports)
    http_port, ws_port, live_port = resolve_available_ports(*preferred_ports)
    import ws_server
    from launch_support import wait_ready

    ws_server.HTTP_PORT = http_port
    ws_server.PORT = ws_port
    ws_server.LIVE_PORT = live_port

    ports = [http_port, ws_port, live_port]
    ws_server.reset_client_lifecycle_state()
    from startup_welcome import prepare
    try:
        prepare()
    except OSError:
        pass
    ws_server.start()

    if not wait_ready(ports, timeout=12, http_port=http_port):
        if os.name == 'nt':
            ctypes.windll.user32.MessageBoxW(
                0,
                f"Não foi possível iniciar os serviços locais do ULTRON.\nConfira se a porta {http_port} não está bloqueada.",
                "Erro de Inicialização — ULTRON",
                0x10  # MB_ICONERROR
            )
        remove_pid_file(os.getpid())
        return 3

    if ws_port != WS_PORT or live_port != LIVE_PORT:
        url = f"http://127.0.0.1:{http_port}/?ws_port={ws_port}&live_port={live_port}"
    else:
        url = f"http://127.0.0.1:{http_port}/"
    if os.name == 'nt':
        local_app = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
    elif sys.platform == 'darwin':
        local_app = Path.home() / 'Library' / 'Application Support'
    else:
        local_app = Path.home() / '.config'
    profile_dir = local_app / 'EloCommercial' / 'app_profile'
    url += "#voice"
    proc = None
    atexit.register(terminate_current_process_tree)
    atexit.register(remove_pid_file, os.getpid())
    atexit.register(terminate_profile_browser_processes, profile_dir, None)
    try:
        profile_dir.mkdir(parents=True, exist_ok=True)
        configure_profile_permissions(profile_dir, http_port)
        proc = subprocess.Popen(build_browser_launch_args(browser_exe, url, profile_dir))
        window_icon = _selected_jinx_icon(Path(os.environ['ELO_DIST_DIR'])) if os.name == 'nt' else None
        wait_for_app_exit(proc, profile_dir, ws_server, hide_console=hide_console, window_icon=window_icon)
    except OSError:
        _show_desktop_launch_error("Não foi possível abrir a janela dedicada do ULTRON.")
        return 3
    finally:
        terminate_profile_browser_processes(profile_dir, proc)
        try:
            import elo_process_watchdog
            elo_process_watchdog.stop_background_services()
        except Exception:
            pass
        terminate_current_process_tree()
        remove_pid_file(os.getpid())
    return 0


if __name__ == '__main__':
    exit_code = 0
    try:
        exit_code = main()
    except KeyboardInterrupt:
        exit_code = 0
    finally:
        terminate_current_process_tree()
        remove_pid_file(os.getpid())
    os._exit(exit_code)
