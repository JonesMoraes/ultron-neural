"""
SOL COMPUTER USE - MOTOR NATIVO DE CONTROLE E VISÃO DE DESKTOP (V2.5 - ULTRA RÁPIDO & SNAPPY CODEX GLIDE)
Desenvolvido por Sol para usuário (usuário).
Compatível com Antigravity, LM Bionic e automação local.

Superpoderes:
1. Visão Oculta DWM: Captura janelas em segundo plano via PW_RENDERFULLCONTENT (0x2).
2. Glide Ultra-Rápido Snappy (120ms): Movimento de cursor ágil, suave e idêntico ao Codex, sem atrasos artificiais.
3. Injeção Atômica SendInput: Substituição de mouse_event/keybd_event por SendInput direto no kernel Win32.
4. Digitação de Alta Velocidade (5ms/char): Digitação fluida e imediata.
5. Modo Lote (Batching): Executa múltiplos cliques, digitação e atalhos em microssegundos sem round-trip.
6. Sessão Resiliente: Bypassa isolamento de WindowStation do Windows 11 via OpenDesktopW("Default").
"""

import ctypes
from ctypes import wintypes
import os
import re
import sys
import time
import subprocess
import base64
import io
import math
from PIL import Image
import psutil

try:
    from overlay import trigger_aura, trigger_click_pulse, trigger_screen_aura, set_computer_control_border
except ImportError:
    try:
        from .overlay import trigger_aura, trigger_click_pulse, trigger_screen_aura, set_computer_control_border
    except ImportError:
        import importlib.util as _cu_importlib_util
        _overlay_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlay.py")
        _overlay_spec = _cu_importlib_util.spec_from_file_location("cu_overlay_local", _overlay_file)
        if _overlay_spec and _overlay_spec.loader and os.path.isfile(_overlay_file):
            _overlay_mod = _cu_importlib_util.module_from_spec(_overlay_spec)
            _overlay_spec.loader.exec_module(_overlay_mod)
            trigger_aura = _overlay_mod.trigger_aura
            trigger_click_pulse = _overlay_mod.trigger_click_pulse
            trigger_screen_aura = _overlay_mod.trigger_screen_aura
            set_computer_control_border = _overlay_mod.set_computer_control_border
        else:
            def trigger_aura(*args, **kwargs):
                return None
            def trigger_click_pulse(*args, **kwargs):
                return None
            def trigger_screen_aura(*args, **kwargs):
                return None
            def set_computer_control_border(*args, **kwargs):
                return None

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
dwmapi = ctypes.windll.dwmapi
kernel32 = ctypes.windll.kernel32

# Ativação de Per-Monitor DPI Awareness V2 para garantir coordenadas físicas 100% perfeitas
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79
VK_ESCAPE = 0x1B

PW_RENDERFULLCONTENT = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9
SW_HIDE = 0
SW_NORMAL = 1
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_SHOWMINNOACTIVE = 7
SW_SHOWNA = 8
SW_RESTORE = 9
SW_SHOWDEFAULT = 10
SW_FORCEMINIMIZE = 11
WM_CLOSE = 0x0010

# Constantes de Input
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
INPUT_HARDWARE = 2

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

MONITOR_DEFAULTTONEAREST = 2
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

RECT = wintypes.RECT
POINT = wintypes.POINT


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]

# Estruturas do SendInput Win32 (idênticas ao kernel e ao binário Rust do Codex)
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))
    ]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG))
    ]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD)
    ]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT)
    ]

class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION)
    ]

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# Assinaturas Win32 64-bit explícitas para evitar truncamento de handles (HWND/HDC/HBITMAP/HDESK)
user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.OpenDesktopW.restype = ctypes.c_void_p
user32.SetThreadDesktop.argtypes = [ctypes.c_void_p]
user32.SetThreadDesktop.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [ctypes.c_void_p]
user32.CloseDesktop.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.EnumDesktopWindows.argtypes = [ctypes.c_void_p, WNDENUMPROC, wintypes.LPARAM]
user32.EnumDesktopWindows.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = ctypes.c_void_p
user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.GetWindowDC.restype = ctypes.c_void_p
user32.ReleaseDC.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.ReleaseDC.restype = ctypes.c_int
user32.PrintWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
try:
    user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindowAsync.restype = wintypes.BOOL
except Exception:
    pass
try:
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL
except Exception:
    pass
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
try:
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
except Exception:
    pass

gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.restype = wintypes.BOOL

dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

_DEFAULT_DESKTOP_HANDLE = None


def ensure_default_desktop():
    """Garante que a thread do Python esteja atrelada à área de trabalho interativa da tela sem vazar handles."""
    global _DEFAULT_DESKTOP_HANDLE
    try:
        if _DEFAULT_DESKTOP_HANDLE:
            if user32.SetThreadDesktop(_DEFAULT_DESKTOP_HANDLE):
                return _DEFAULT_DESKTOP_HANDLE
            try:
                user32.CloseDesktop(_DEFAULT_DESKTOP_HANDLE)
            except Exception:
                pass
            _DEFAULT_DESKTOP_HANDLE = None
        h_desk = user32.OpenDesktopW("Default", 0, False, 0x01ff)
        if h_desk:
            user32.SetThreadDesktop(h_desk)
            _DEFAULT_DESKTOP_HANDLE = h_desk
            return h_desk
    except Exception:
        pass
    return None

class SolComputerUse:
    def __init__(self, enable_visual_aura=True):
        self.enable_visual_aura = enable_visual_aura
        self.last_capture_info = {}
        ensure_default_desktop()

    def get_mouse_pos(self):
        """Retorna a coordenada atual (x, y) física do cursor."""
        ensure_default_desktop()
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    def glide_mouse(self, target_x, target_y, duration=0.12, steps=10):
        """
        Move o cursor em alta velocidade (snappy flick ~120ms) usando curva suave ease-in-out.
        Idêntico ao movimento de ponteiro ágil do Codex.
        """
        ensure_default_desktop()
        start_x, start_y = self.get_mouse_pos()
        if start_x == target_x and start_y == target_y:
            return

        step_sleep = duration / max(steps, 1)
        for i in range(1, steps + 1):
            t = i / steps
            ease = (1.0 - math.cos(t * math.pi)) / 2.0
            cx = int(start_x + (target_x - start_x) * ease)
            cy = int(start_y + (target_y - start_y) * ease)
            user32.SetCursorPos(cx, cy)
            time.sleep(step_sleep)
        user32.SetCursorPos(int(target_x), int(target_y))

    def show_screen_aura(self, duration=2.5, hwnd=None, all_monitors=False, label=""):
        """Dispara a aura roxa defumada focada no monitor da ação (ou all_monitors se solicitado)."""
        if self.enable_visual_aura:
            trigger_screen_aura(duration=duration, hwnd=hwnd, all_screens=all_monitors, label=label)

    def set_control_active(self, active):
        """Exibe a moldura de controle enquanto as ferramentas Computer Use estão ativas."""
        if self.enable_visual_aura:
            set_computer_control_border(bool(active))

    @staticmethod
    def is_protected_window(hwnd) -> bool:
        """Verifica se a janela pertence ao ULTRON Neural, à JINX ou ao processo ativo para impedir auto-fechamento."""
        if not hwnd:
            return False
        try:
            if isinstance(hwnd, str):
                hwnd = int(hwnd, 16) if str(hwnd).startswith("0x") else int(hwnd)
            length = user32.GetWindowTextLengthW(hwnd)
            title = ""
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value.strip().lower()

            if any(p in title for p in ("elo neural", "jinx neural", "jones moraes", "sol 2.0")) or bool(re.search(r"(?:^|[\s\-–—|])(?:ultron|jinx|elo|jinx)(?:$|[\s\-–—|])", title)):
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            my_pid = os.getpid()
            if pid.value and pid.value == my_pid:
                return True

            try:
                curr_proc = psutil.Process(my_pid)
                parent = curr_proc.parent()
                if parent and pid.value == parent.pid:
                    return True
            except Exception:
                pass

            try:
                owner = psutil.Process(pid.value)
                if owner.name().lower() in ("ultron.exe", "elo.exe", "elo_desktop_app.exe"):
                    return True
                if any(arg.lower().startswith("--user-data-dir=") and
                       os.path.basename(os.path.normpath(arg.split("=", 1)[1])).lower() == "app_profile"
                       for arg in owner.cmdline()):
                    return True
            except Exception:
                pass
        except Exception:
            pass
        return False

    def list_windows(self, only_visible=True, min_size=50):
        ensure_default_desktop()
        windows = []

        def enum_callback(hwnd, lparam):
            if only_visible and not user32.IsWindowVisible(hwnd):
                return True

            length = user32.GetWindowTextLengthW(hwnd)
            title = ""
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                title = buff.value.strip()

            rect = RECT()
            dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect))
            w = rect.right - rect.left
            h = rect.bottom - rect.top

            if w < min_size or h < min_size:
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                w = rect.right - rect.left
                h = rect.bottom - rect.top

            if not user32.IsIconic(hwnd) and (w < min_size or h < min_size):
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pname = "unknown"
            try:
                pname = psutil.Process(pid.value).name()
            except Exception:
                pass

            is_active = (hwnd == user32.GetForegroundWindow())
            is_iconic = bool(user32.IsIconic(hwnd))

            if title:
                windows.append({
                    "hwnd": hwnd,
                    "hwnd_hex": hex(hwnd),
                    "title": title,
                    "process_name": pname,
                    "pid": pid.value,
                    "rect": {
                        "x": rect.left,
                        "y": rect.top,
                        "width": w,
                        "height": h
                    },
                    "is_active": is_active,
                    "is_iconic": is_iconic,
                })
            return True

        user32.EnumDesktopWindows(0, WNDENUMPROC(enum_callback), 0)
        return windows

    @staticmethod
    def _clean_window_query(query: str) -> str:
        """Limpa prefixos comuns como 'pasta', 'a pasta de', 'o aplicativo', 'a janela do'."""
        if not query:
            return ""
        q = str(query).strip().lower()
        import re
        prefixes = [
            r'^(?:o\s+|a\s+|as\s+|os\s+)?(?:programa|aplicativo|app|software|janela|pasta)\s+(?:de\s+|do\s+|da\s+|dos\s+|das\s+)?',
            r'^(?:da\s+|do\s+|de\s+|das\s+|dos\s+)?(?:pasta|janela|aplicativo|programa|app)\s+',
            r'^(?:pasta|janela|app|programa)\s+',
            r'^(?:o\s+|a\s+|os\s+|as\s+)',
        ]
        for p in prefixes:
            q = re.sub(p, '', q, flags=re.IGNORECASE).strip()
        return q

    def _desktop_window_descriptor(self):
        return {
            "hwnd": 0,
            "hwnd_hex": "0x0",
            "title": "Área de Trabalho (Desktop)",
            "process_name": "explorer.exe",
            "pid": 0,
            "rect": {
                "x": 0,
                "y": 0,
                "width": user32.GetSystemMetrics(0),
                "height": user32.GetSystemMetrics(1)
            },
            "is_active": True,
            "is_iconic": False,
        }

    def find_window(self, query):
        q_raw = str(query).strip().lower() if query else ""
        if q_raw in ("ele", "ela", "esse", "essa", "este", "esta", "atual", "janela atual", "isso", "programa atual", "quadradinho", "deixar quadradinho", "tamanho normal", "tamanho padrao", "janela"):
            query = ""
            q_raw = ""

        if not query:
            ensure_default_desktop()
            fg = user32.GetForegroundWindow()
            if fg and not self.is_protected_window(fg) and not user32.IsIconic(fg):
                wins = self.list_windows()
                for w in wins:
                    if w["hwnd"] == fg and not w.get("is_iconic"):
                        return w
            # Prioriza apenas janelas não minimizadas; se não houver, cai para a tela inteira (hwnd=0)
            wins = [
                w for w in self.list_windows()
                if not self.is_protected_window(w["hwnd"]) and not w.get("is_iconic")
            ]
            return wins[0] if wins else self._desktop_window_descriptor()
        desktop_aliases = (
            "desktop", "tela", "screen", "monitor", "geral", "tudo", "computador",
            "minha tela", "tela inteira", "tela toda", "tela principal",
            "area de trabalho", "área de trabalho", "meu monitor",
            "o que tem na tela", "o que está na tela", "o que esta na tela",
        )
        if q_raw in desktop_aliases or any(
            phrase in q_raw for phrase in ("tela inteira", "area de trabalho", "área de trabalho", "meu monitor", "minha tela")
        ):
            return self._desktop_window_descriptor()

        wins = self.list_windows()

        # 1. Correspondência exata por HWND (hex ou inteiro)
        for w in wins:
            if w["hwnd_hex"].lower() == q_raw or str(w["hwnd"]) == q_raw:
                return w

        # 2. Limpeza de prefixos na query
        q = self._clean_window_query(q_raw)
        if not q:
            q = q_raw

        # Permite focar ULTRON/JINX apenas se expressamente nomeado pelo usuário
        is_explicit_elo = any(k in q_raw for k in ("elo", "jinx", "jones moraes"))

        def is_safe_target(w):
            if is_explicit_elo:
                return True
            return not self.is_protected_window(w["hwnd"])

        # 3. Correspondência genérica de pasta ('pasta', 'pastas', 'explorer')
        if q in ("pasta", "pastas", "explorer", "gerenciador de arquivos"):
            for w in wins:
                if not is_safe_target(w):
                    continue
                pname = str(w.get("process_name") or "").lower()
                title = str(w.get("title") or "").strip()
                if pname == "explorer.exe" and title and title not in ("Program Manager", "Área de Trabalho", "Desktop"):
                    return w

        # 4. Mapa de aliases populares
        alias_map = {
            "bloco de notas": "notepad.exe",
            "notepad": "notepad.exe",
            "calculadora": "calculator",
            "calc": "calculator",
            "navegador": "chrome.exe",
            "chrome": "chrome.exe",
            "google chrome": "chrome.exe",
            "edge": "msedge.exe",
            "microsoft edge": "msedge.exe",
            "vscode": "code.exe",
            "vs code": "code.exe",
            "visual studio code": "code.exe",
            "terminal": "windowsterminal.exe",
            "powershell": "powershell.exe",
            "cmd": "cmd.exe",
            "prompt": "cmd.exe",
            "loja": "winstore.app.exe",
            "store": "winstore.app.exe",
            "microsoft store": "winstore.app.exe",
        }
        mapped_target = alias_map.get(q)

        # 5. Título exato (com query limpa)
        for w in wins:
            if not is_safe_target(w):
                continue
            if w["title"].strip().lower() == q:
                return w

        # 6. Substring no título (query limpa ou query bruta)
        for w in wins:
            if not is_safe_target(w):
                continue
            t_low = w["title"].lower()
            if q in t_low or q_raw in t_low:
                return w

        # 7. Substring no nome do processo ou alias
        for w in wins:
            if not is_safe_target(w):
                continue
            p_low = w["process_name"].lower()
            if q in p_low:
                return w
            if mapped_target and (mapped_target in p_low or mapped_target in w["title"].lower()):
                return w

        # 8. Todas as palavras da query presentes no título (token matching)
        tokens = [t for t in q.split() if len(t) > 2]
        if tokens:
            for w in wins:
                if not is_safe_target(w):
                    continue
                t_low = w["title"].lower()
                if all(tok in t_low for tok in tokens):
                    return w

        # 9. Pastas do Explorer cujo título contenha qualquer token
        for w in wins:
            if not is_safe_target(w):
                continue
            pname = str(w.get("process_name") or "").lower()
            if pname == "explorer.exe":
                t_low = w["title"].lower()
                if q in t_low or any(tok in t_low for tok in tokens):
                    return w

        return None

    def capture_screen(self, output_path=None, as_base64=False, max_width=1920, quality=85):
        """
        Captura a área virtual completa (suporta multi-monitor e DPI) via GDI BitBlt nativo (<10ms).
        """
        ensure_default_desktop()
        vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) or user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) or user32.GetSystemMetrics(1)
        hdc_screen = user32.GetDC(0)
        if not hdc_screen:
            raise RuntimeError("Falha ao obter DC da tela principal")

        hdc_mem = None
        hbm = None
        old_bm = None
        buf = ctypes.create_string_buffer(w * h * 4)
        try:
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            hbm = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
            if not hdc_mem or not hbm:
                raise RuntimeError("Falha ao alocar bitmap GDI para captura da tela")
            old_bm = gdi32.SelectObject(hdc_mem, hbm)
            SRCCOPY = 0x00CC0020
            gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, vx, vy, SRCCOPY)

            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = w
            bmi.biHeight = -h
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            gdi32.GetDIBits(hdc_mem, hbm, 0, h, buf, ctypes.byref(bmi), 0)
        finally:
            if hdc_mem and old_bm:
                gdi32.SelectObject(hdc_mem, old_bm)
            if hbm:
                gdi32.DeleteObject(hbm)
            if hdc_mem:
                gdi32.DeleteDC(hdc_mem)
            user32.ReleaseDC(0, hdc_screen)

        img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1)
        rgb_img = img.convert("RGB")

        scale_x = 1.0
        scale_y = 1.0
        if max_width and w > max_width:
            ratio = max_width / float(w)
            new_h = int(h * ratio)
            rgb_img = rgb_img.resize((max_width, new_h), Image.Resampling.LANCZOS)
            scale_x = w / float(max_width)
            scale_y = h / float(new_h)

        self.last_capture_info = {
            "hwnd": 0,
            "origin_x": vx,
            "origin_y": vy,
            "win_w": w,
            "win_h": h,
            "img_w": rgb_img.width,
            "img_h": rgb_img.height,
            "scale_x": scale_x,
            "scale_y": scale_y,
            "timestamp": time.time(),
        }

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            rgb_img.save(output_path, quality=quality)

        if as_base64:
            bio = io.BytesIO()
            rgb_img.save(bio, format="JPEG", quality=quality)
            b64 = base64.b64encode(bio.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"

        return rgb_img

    def capture_window(self, hwnd, output_path=None, as_base64=False, max_width=1920, quality=85):
        """
        Captura janela em segundo plano via DWM.
        Preserva a fidelidade 1:1 e registra fatores de escala para compensação matemática exata nos cliques da IA.
        """
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)

        if hwnd == 0 or user32.IsIconic(hwnd):
            return self.capture_screen(output_path=output_path, as_base64=as_base64, max_width=max_width, quality=quality)

        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top

        # Evita capturar barra minimizada padrão do Windows (160x28 em -32000,-32000 -> ~707 bytes cinza)
        if (w <= 160 and h <= 36) or (rect.left <= -30000 and rect.top <= -30000):
            return self.capture_screen(output_path=output_path, as_base64=as_base64, max_width=max_width, quality=quality)

        if w <= 0 or h <= 0:
            raise ValueError(f"Dimensões inválidas para janela {hex(hwnd)}: {w}x{h}")

        hwnd_dc = user32.GetWindowDC(hwnd)
        if not hwnd_dc:
            raise RuntimeError(f"Falha ao obter DC da janela {hex(hwnd)}")

        mem_dc = None
        hbitmap = None
        old_bm = None
        buf = ctypes.create_string_buffer(w * h * 4)
        try:
            mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
            hbitmap = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
            if not mem_dc or not hbitmap:
                raise RuntimeError(f"Falha ao alocar bitmap GDI para janela {hex(hwnd)}")
            old_bm = gdi32.SelectObject(mem_dc, hbitmap)

            res = user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT)
            if not res:
                res = user32.PrintWindow(hwnd, mem_dc, 0)

            bmi = BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.biWidth = w
            bmi.biHeight = -h
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0

            gdi32.GetDIBits(mem_dc, hbitmap, 0, h, buf, ctypes.byref(bmi), 0)
        finally:
            if mem_dc and old_bm:
                gdi32.SelectObject(mem_dc, old_bm)
            if hbitmap:
                gdi32.DeleteObject(hbitmap)
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(hwnd, hwnd_dc)

        img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1)
        rgb_img = img.convert("RGB")

        scale_x = 1.0
        scale_y = 1.0
        if max_width and w > max_width:
            ratio = max_width / float(w)
            new_h = int(h * ratio)
            rgb_img = rgb_img.resize((max_width, new_h), Image.Resampling.LANCZOS)
            scale_x = w / float(max_width)
            scale_y = h / float(new_h)

        self.last_capture_info = {
            "hwnd": hwnd,
            "win_w": w,
            "win_h": h,
            "img_w": rgb_img.width,
            "img_h": rgb_img.height,
            "scale_x": scale_x,
            "scale_y": scale_y,
            "timestamp": time.time(),
        }

        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            rgb_img.save(output_path, quality=quality)

        if as_base64:
            bio = io.BytesIO()
            rgb_img.save(bio, format="JPEG", quality=quality)
            b64 = base64.b64encode(bio.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"

        return rgb_img

    def crop_window(self, hwnd, x, y, width, height, output_path=None):
        """Captura apenas um recorte específico da janela, economizando memória e contexto."""
        full_img = self.capture_window(hwnd, max_width=None)
        crop_box = (int(x), int(y), int(x + width), int(y + height))
        cropped = full_img.crop(crop_box)
        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            cropped.save(output_path)
        return cropped

    def focus_window(self, hwnd, show_aura=True):
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)

        if hwnd == 0:
            return True

        user32.AllowSetForegroundWindow(0xFFFFFFFF)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE) # 9: restaura janela minimizada sem forçar tela cheia
        else:
            user32.ShowWindow(hwnd, SW_SHOW) # 5: traz para frente preservando tamanho original
        user32.SwitchToThisWindow(hwnd, True)
        user32.BringWindowToTop(hwnd)

        fore = user32.GetForegroundWindow()
        if fore and fore != hwnd:
            k32 = ctypes.windll.kernel32
            fore_tid = user32.GetWindowThreadProcessId(fore, None)
            target_tid = user32.GetWindowThreadProcessId(hwnd, None)
            cur_tid = k32.GetCurrentThreadId()
            try:
                if fore_tid and fore_tid != cur_tid:
                    user32.AttachThreadInput(fore_tid, cur_tid, True)
                if target_tid and target_tid != cur_tid:
                    user32.AttachThreadInput(target_tid, cur_tid, True)
                user32.SetForegroundWindow(hwnd)
            finally:
                if fore_tid and fore_tid != cur_tid:
                    user32.AttachThreadInput(fore_tid, cur_tid, False)
                if target_tid and target_tid != cur_tid:
                    user32.AttachThreadInput(target_tid, cur_tid, False)
        else:
            user32.SetForegroundWindow(hwnd)

        if show_aura and self.enable_visual_aura:
            trigger_screen_aura(duration=2.0, hwnd=hwnd)

        time.sleep(0.08)
        return True

    def _send_input_checked(self, inp, action_label="entrada"):
        sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        if sent == 0:
            raise PermissionError(
                f"Entrada bloqueada pelo Windows (UIPI/UAC) ao executar {action_label}: "
                "a janela em foco pode estar executando como Administrador. Execute a ação manualmente ou abra o ULTRON com o mesmo nível de privilégio."
            )
        return sent

    def _check_kill_switch(self, expected_pos=None):
        """Detecta interrupção de emergência (tecla Esc pressionada ou desvio manual brusco do mouse)."""
        try:
            if user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000:
                return True
        except Exception:
            pass
        if expected_pos is not None:
            try:
                cur_x, cur_y = self.get_mouse_pos()
                ex, ey = expected_pos
                if math.hypot(cur_x - ex, cur_y - ey) > 180:
                    return True
            except Exception:
                pass
        return False

    def get_foreground_window_title(self):
        """Retorna o título da janela atualmente em primeiro plano para verificação pós-ação."""
        try:
            fg = user32.GetForegroundWindow()
            if not fg:
                return ""
            length = user32.GetWindowTextLengthW(fg)
            if length <= 0:
                return ""
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(fg, buff, length + 1)
            return buff.value.strip()
        except Exception:
            return ""

    def inspect_window_ui(self, hwnd, max_elements=60):
        """Inspeciona controles nativos da janela via Windows UI Automation (zero dependências)."""
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)
        try:
            import uia_inspector
        except ImportError:
            import importlib.util as _iu
            _uia_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uia_inspector.py")
            _spec = _iu.spec_from_file_location("uia_inspector", _uia_path)
            uia_inspector = _iu.module_from_spec(_spec)
            _spec.loader.exec_module(uia_inspector)
        controls = uia_inspector.inspect_hwnd(int(hwnd), max_elements=max_elements)
        if not hasattr(self, "_last_uia_cache"):
            self._last_uia_cache = {}
        self._last_uia_cache[int(hwnd)] = controls
        return controls

    def _resolve_screen_coords(self, x, y, _already_scaled=False):
        if _already_scaled:
            return int(x), int(y)
        info = getattr(self, "last_capture_info", None)
        if info and info.get("hwnd") == 0 and (time.time() - info.get("timestamp", 0)) < 120:
            win_w = info.get("win_w", 0)
            win_h = info.get("win_h", 0)
            ox = info.get("origin_x", 0)
            oy = info.get("origin_y", 0)
            if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and win_w > 1 and win_h > 1:
                return int(ox + x * win_w), int(oy + y * win_h)
            sx = info.get("scale_x", 1.0)
            sy = info.get("scale_y", 1.0)
            return int(ox + x * sx), int(oy + y * sy)
        return int(x), int(y)

    def hover(self, x, y, duration=0.12, _already_scaled=False):
        """Move o cursor suavemente até (x, y) sem clicar (revela menus hover/tooltips)."""
        ensure_default_desktop()
        tx, ty = self._resolve_screen_coords(x, y, _already_scaled=_already_scaled)
        self.glide_mouse(tx, ty, duration=duration, steps=10)
        return True

    def hover_window(self, hwnd, rel_x, rel_y, focus_first=True, duration=0.12):
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)
        if hwnd == 0:
            return self.hover(rel_x, rel_y, duration=duration)
        if focus_first:
            self.focus_window(hwnd, show_aura=False)
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if 0.0 <= rel_x <= 1.0 and 0.0 <= rel_y <= 1.0 and w > 1 and h > 1:
            rel_x = rel_x * w
            rel_y = rel_y * h
        info = getattr(self, "last_capture_info", None)
        if info and info.get("hwnd") == hwnd and (time.time() - info.get("timestamp", 0)) < 120:
            rel_x = rel_x * info.get("scale_x", 1.0)
            rel_y = rel_y * info.get("scale_y", 1.0)
        return self.hover(rect.left + int(rel_x), rect.top + int(rel_y), duration=duration, _already_scaled=True)

    def _get_virtual_screen_bounds(self):
        vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN) or 0)
        vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN) or 0)
        vw = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) or 0)
        vh = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) or 0)
        if vw <= 0 or vh <= 0:
            vx, vy = 0, 0
            vw = max(640, int(user32.GetSystemMetrics(0) or 1920))
            vh = max(480, int(user32.GetSystemMetrics(1) or 1080))
        return vx, vy, vw, vh

    def _get_window_title(self, hwnd):
        try:
            length = user32.GetWindowTextLengthW(int(hwnd))
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(int(hwnd), buf, length + 1)
                return buf.value.strip()
        except Exception:
            pass
        return ""

    def _move_mouse_absolute(self, x, y, label="drag_move"):
        """Move o ponteiro via SendInput absoluto (com VIRTUALDESK) para compatibilidade real de drag no Windows 11."""
        vx, vy, vw, vh = self._get_virtual_screen_bounds()
        denom_x = max(1, vw - 1)
        denom_y = max(1, vh - 1)
        norm_x = int(round(((int(x) - vx) * 65535) / denom_x))
        norm_y = int(round(((int(y) - vy) * 65535) / denom_y))
        norm_x = max(0, min(65535, norm_x))
        norm_y = max(0, min(65535, norm_y))
        inp = INPUT(type=INPUT_MOUSE)
        inp.u.mi.dx = norm_x
        inp.u.mi.dy = norm_y
        inp.u.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
        self._send_input_checked(inp, label)

    def get_monitor_work_area(self, hwnd=0):
        """Retorna a área útil real (rcWork, descontando a Barra de Tarefas) do monitor onde a janela está."""
        ensure_default_desktop()
        try:
            hmon = user32.MonitorFromWindow(int(hwnd or 0), MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    rc = mi.rcWork
                    w = int(rc.right - rc.left)
                    h = int(rc.bottom - rc.top)
                    if w > 0 and h > 0:
                        return {
                            "left": int(rc.left),
                            "top": int(rc.top),
                            "right": int(rc.right),
                            "bottom": int(rc.bottom),
                            "width": w,
                            "height": h,
                        }
        except Exception:
            pass
        sw = max(640, int(user32.GetSystemMetrics(0) or 1920))
        sh = max(480, int(user32.GetSystemMetrics(1) or 1080))
        return {"left": 0, "top": 0, "right": sw, "bottom": sh, "width": sw, "height": sh}

    def move_window(self, hwnd, position="center", x=None, y=None, width=None, height=None, smooth=True, duration=0.22):
        """Posiciona, centraliza, encaixa ou redimensiona uma janela do Windows com precisão matemática de 1px via SetWindowPos."""
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)
        if not hwnd:
            raise ValueError("HWND inválido para mover janela.")

        # Se a janela estiver maximizada ou minimizada, restaura antes para obter dimensões flutuantes reais
        try:
            was_zoomed = bool(user32.IsZoomed(hwnd))
            was_iconic = bool(user32.IsIconic(hwnd))
            if was_zoomed or was_iconic:
                user32.ShowWindow(hwnd, SW_RESTORE)
                time.sleep(0.06)
        except Exception:
            pass

        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise RuntimeError(f"Não foi possível obter as dimensões da janela {hex(hwnd)}.")
        cur_x, cur_y = int(rect.left), int(rect.top)
        cur_w = max(200, int(rect.right - rect.left))
        cur_h = max(120, int(rect.bottom - rect.top))

        work = self.get_monitor_work_area(hwnd)
        wl, wt, wr, wb, ww, wh = (
            work["left"], work["top"], work["right"], work["bottom"], work["width"], work["height"]
        )

        raw_pos = str(position or "").strip().lower()
        pos_norm = (
            raw_pos.replace("á", "a").replace("à", "a").replace("ã", "a")
            .replace("é", "e").replace("ê", "e").replace("í", "i")
            .replace("ó", "o").replace("ô", "o").replace("ú", "u")
            .replace("ç", "c").replace("-", "_").replace(" ", "_")
        )

        target_w = min(cur_w, ww)
        target_h = min(cur_h, wh)
        tx, ty = cur_x, cur_y

        if pos_norm in ("center", "centro", "meio", "centralizar", "centralizada", "centro_da_tela"):
            tx = wl + (ww - target_w) // 2
            ty = wt + (wh - target_h) // 2
            canonical_pos = "center"
        elif pos_norm in ("left_half", "metade_esquerda", "snap_left", "esquerda_metade"):
            target_w = ww // 2
            target_h = wh
            tx, ty = wl, wt
            canonical_pos = "left_half"
        elif pos_norm in ("right_half", "metade_direita", "snap_right", "direita_metade"):
            target_w = ww - (ww // 2)
            target_h = wh
            tx, ty = wl + (ww // 2), wt
            canonical_pos = "right_half"
        elif pos_norm in ("top_half", "metade_superior", "metade_cima"):
            target_w = ww
            target_h = wh // 2
            tx, ty = wl, wt
            canonical_pos = "top_half"
        elif pos_norm in ("bottom_half", "metade_inferior", "metade_baixo"):
            target_w = ww
            target_h = wh - (wh // 2)
            tx, ty = wl, wt + (wh // 2)
            canonical_pos = "bottom_half"
        elif pos_norm in ("left", "esquerda"):
            tx = wl
            ty = wt + (wh - target_h) // 2
            canonical_pos = "left"
        elif pos_norm in ("right", "direita"):
            tx = wr - target_w
            ty = wt + (wh - target_h) // 2
            canonical_pos = "right"
        elif pos_norm in ("top", "cima", "topo", "superior"):
            tx = wl + (ww - target_w) // 2
            ty = wt
            canonical_pos = "top"
        elif pos_norm in ("bottom", "baixo", "inferior"):
            tx = wl + (ww - target_w) // 2
            ty = wb - target_h
            canonical_pos = "bottom"
        elif pos_norm in ("top_left", "canto_superior_esquerdo", "superior_esquerdo"):
            tx, ty = wl, wt
            canonical_pos = "top_left"
        elif pos_norm in ("top_right", "canto_superior_direito", "superior_direito"):
            tx, ty = wr - target_w, wt
            canonical_pos = "top_right"
        elif pos_norm in ("bottom_left", "canto_inferior_esquerdo", "inferior_esquerdo"):
            tx, ty = wl, wb - target_h
            canonical_pos = "bottom_left"
        elif pos_norm in ("bottom_right", "canto_inferior_direito", "inferior_direito"):
            tx, ty = wr - target_w, wb - target_h
            canonical_pos = "bottom_right"
        else:
            canonical_pos = "custom" if (x is not None or y is not None) else "center"
            if x is None and y is None:
                tx = wl + (ww - target_w) // 2
                ty = wt + (wh - target_h) // 2

        if width is not None:
            target_w = max(200, min(int(width), ww))
        if height is not None:
            target_h = max(120, min(int(height), wh))
        if x is not None:
            tx = int(x)
        if y is not None:
            ty = int(y)

        # Garante que a janela permaneça visível dentro da área útil do monitor
        tx = max(wl, min(tx, wr - min(target_w, ww)))
        ty = max(wt, min(ty, wb - min(target_h, wh)))

        flags = SWP_NOZORDER | SWP_NOACTIVATE
        if smooth and (abs(tx - cur_x) > 4 or abs(ty - cur_y) > 4):
            steps = max(6, int(max(0.08, float(duration)) / 0.02))
            step_sleep = max(0.008, float(duration) / steps)
            for i in range(1, steps):
                t = i / steps
                ease = 1.0 - pow(1.0 - t, 3)
                ix = int(round(cur_x + (tx - cur_x) * ease))
                iy = int(round(cur_y + (ty - cur_y) * ease))
                iw = int(round(cur_w + (target_w - cur_w) * ease))
                ih = int(round(cur_h + (target_h - cur_h) * ease))
                user32.SetWindowPos(hwnd, None, ix, iy, iw, ih, flags)
                time.sleep(step_sleep)

        ok = user32.SetWindowPos(hwnd, None, tx, ty, target_w, target_h, flags)
        if not ok:
            raise PermissionError(
                "Não consegui mover esta janela (ela pode estar rodando como Administrador/UAC ou protegida pelo Windows)."
            )

        title = self._get_window_title(hwnd)
        return {
            "hwnd": int(hwnd),
            "title": title,
            "x": int(tx),
            "y": int(ty),
            "width": int(target_w),
            "height": int(target_h),
            "position": canonical_pos,
            "monitor_work_area": work,
        }

    def drag(self, x1, y1, x2, y2, button="left", duration=0.35, _already_scaled=False):
        """Arrasta e solta de (x1, y1) até (x2, y2) com trajetória suave via SendInput absoluto e Kill-Switch de emergência."""
        ensure_default_desktop()
        sx, sy = self._resolve_screen_coords(x1, y1, _already_scaled=_already_scaled)
        ex, ey = self._resolve_screen_coords(x2, y2, _already_scaled=_already_scaled)

        self.glide_mouse(sx, sy, duration=0.10, steps=8)

        down_flag = MOUSEEVENTF_LEFTDOWN if button == "left" else MOUSEEVENTF_RIGHTDOWN if button == "right" else MOUSEEVENTF_MIDDLEDOWN
        up_flag = MOUSEEVENTF_LEFTUP if button == "left" else MOUSEEVENTF_RIGHTUP if button == "right" else MOUSEEVENTF_MIDDLEUP

        inp_down = INPUT(type=INPUT_MOUSE)
        inp_down.u.mi.dwFlags = down_flag
        inp_up = INPUT(type=INPUT_MOUSE)
        inp_up.u.mi.dwFlags = up_flag

        self._send_input_checked(inp_down, "drag_down")
        aborted = False
        try:
            time.sleep(0.03)
            steps = max(8, int(max(0.05, float(duration)) / 0.015))
            step_sleep = max(0.005, float(duration) / steps)
            for i in range(1, steps + 1):
                t = i / steps
                ease = 1 - pow(1 - t, 3)
                cx = int(sx + (ex - sx) * ease)
                cy = int(sy + (ey - sy) * ease)
                if self._check_kill_switch():
                    aborted = True
                    break
                self._move_mouse_absolute(cx, cy, label="drag_move")
                time.sleep(step_sleep)
            if not aborted:
                self._move_mouse_absolute(ex, ey, label="drag_move")
                time.sleep(0.03)
        finally:
            try:
                user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(INPUT))
            except Exception:
                pass
        return not aborted

    def drag_window(self, hwnd, x1, y1, x2, y2, button="left", duration=0.35, focus_first=True, dest_is_screen=False):
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)
        if hwnd == 0:
            return self.drag(x1, y1, x2, y2, button=button, duration=duration)
        if focus_first:
            self.focus_window(hwnd, show_aura=True)
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if 0.0 <= x1 <= 1.0 and 0.0 <= y1 <= 1.0 and w > 1 and h > 1:
            x1, y1 = x1 * w, y1 * h
        if not dest_is_screen and 0.0 <= x2 <= 1.0 and 0.0 <= y2 <= 1.0 and w > 1 and h > 1:
            x2, y2 = x2 * w, y2 * h
        info = getattr(self, "last_capture_info", None)
        if info and info.get("hwnd") == hwnd and (time.time() - info.get("timestamp", 0)) < 120:
            scx = info.get("scale_x", 1.0)
            scy = info.get("scale_y", 1.0)
            x1, y1 = x1 * scx, y1 * scy
            if not dest_is_screen:
                x2, y2 = x2 * scx, y2 * scy
        end_x = int(x2) if dest_is_screen else rect.left + int(x2)
        end_y = int(y2) if dest_is_screen else rect.top + int(y2)
        return self.drag(
            rect.left + int(x1),
            rect.top + int(y1),
            end_x,
            end_y,
            button=button,
            duration=duration,
            _already_scaled=True,
        )

    def click(self, x, y, button="left", clicks=1, glide=True, show_pulse=True, duration=0.12, _already_scaled=False):
        """
        Executa clique usando SendInput atômico com glide suave e ultra-rápido (120ms).
        """
        ensure_default_desktop()
        # Compensação automática apenas se as coordenadas ainda não tiverem sido escaladas por click_window
        x, y = self._resolve_screen_coords(x, y, _already_scaled=_already_scaled)

        if glide:
            self.glide_mouse(int(x), int(y), duration=duration, steps=10)
        else:
            user32.SetCursorPos(int(x), int(y))

        if show_pulse and self.enable_visual_aura:
            trigger_click_pulse(x, y, duration=0.35)

        down_flag = MOUSEEVENTF_LEFTDOWN if button == "left" else MOUSEEVENTF_RIGHTDOWN if button == "right" else MOUSEEVENTF_MIDDLEDOWN
        up_flag = MOUSEEVENTF_LEFTUP if button == "left" else MOUSEEVENTF_RIGHTUP if button == "right" else MOUSEEVENTF_MIDDLEUP

        inp_down = INPUT(type=INPUT_MOUSE)
        inp_down.u.mi.dwFlags = down_flag
        inp_up = INPUT(type=INPUT_MOUSE)
        inp_up.u.mi.dwFlags = up_flag

        for _ in range(clicks):
            self._send_input_checked(inp_down, "clique")
            time.sleep(0.015)
            self._send_input_checked(inp_up, "clique")
            if clicks > 1:
                time.sleep(0.04)
        return True

    def click_window(self, hwnd, rel_x, rel_y, button="left", clicks=1, focus_first=True, glide=True):
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)

        if hwnd == 0:
            return self.click(rel_x, rel_y, button=button, clicks=clicks, glide=glide, show_pulse=True)

        if focus_first:
            self.focus_window(hwnd, show_aura=True)

        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top

        # Normalização automática caso o modelo envie coordenadas normalizadas 0.0..1.0
        if 0.0 <= rel_x <= 1.0 and 0.0 <= rel_y <= 1.0 and w > 1 and h > 1:
            rel_x = rel_x * w
            rel_y = rel_y * h

        # Compensação matemática de escala caso a imagem enviada à IA tenha sido redimensionada
        if hasattr(self, "last_capture_info") and self.last_capture_info:
            info = self.last_capture_info
            if info.get("hwnd") == hwnd and (time.time() - info.get("timestamp", 0)) < 120:
                sx = info.get("scale_x", 1.0)
                sy = info.get("scale_y", 1.0)
                rel_x = rel_x * sx
                rel_y = rel_y * sy

        abs_x = rect.left + int(rel_x)
        abs_y = rect.top + int(rel_y)
        return self.click(abs_x, abs_y, button=button, clicks=clicks, glide=glide, show_pulse=True, _already_scaled=True)

    @staticmethod
    def is_foreground_window(hwnd):
        return int(user32.GetForegroundWindow() or 0) == int(hwnd)

    def read_focused_edit(self, hwnd):
        """Read a focused native Edit/RichEdit control without exposing password fields."""
        if not self.is_foreground_window(hwnd):
            return None

        class GuiThreadInfo(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("active", wintypes.HWND), ("focus", wintypes.HWND),
                ("capture", wintypes.HWND), ("menu", wintypes.HWND),
                ("move_size", wintypes.HWND), ("caret", wintypes.HWND), ("rect", RECT),
            ]

        info = GuiThreadInfo()
        info.size = ctypes.sizeof(info)
        get_thread_info = user32.GetGUIThreadInfo
        get_thread_info.argtypes = [wintypes.DWORD, ctypes.POINTER(GuiThreadInfo)]
        get_thread_info.restype = wintypes.BOOL
        if not get_thread_info(0, ctypes.byref(info)) or info.active != int(hwnd) or not info.focus:
            return None

        get_class = user32.GetClassNameW
        get_class.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        get_class.restype = ctypes.c_int
        class_name = ctypes.create_unicode_buffer(128)
        if not get_class(info.focus, class_name, len(class_name)):
            return None
        name = class_name.value.casefold()
        if name != "edit" and not name.startswith("richedit"):
            return None
        style = user32.GetWindowLongW
        style.argtypes = [wintypes.HWND, ctypes.c_int]
        style.restype = wintypes.LONG
        if style(info.focus, -16) & 0x20:  # ES_PASSWORD
            return None

        buffer = ctypes.create_unicode_buffer(32_769)
        result = ctypes.c_size_t()
        send = user32.SendMessageTimeoutW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                         wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        send.restype = wintypes.LPARAM
        if not send(info.focus, 0x000D, len(buffer), ctypes.addressof(buffer), 0x0002, 300, ctypes.byref(result)):
            return None
        return buffer.value if self.is_foreground_window(hwnd) else None

    def wait_for_focused_text(self, hwnd, expected, *, previous=None):
        expected = expected.replace("\r\n", "\n").replace("\r", "\n")
        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline and self.is_foreground_window(hwnd):
            if self._check_kill_switch():
                return False
            current = self.read_focused_edit(hwnd)
            if current is not None and current != previous:
                text = current.replace("\r\n", "\n").replace("\r", "\n")
                if expected in text:
                    return True
            time.sleep(.07)
        return False

    def type_text(self, text, delay=0.005, *, target_hwnd=None):
        """
        Digita texto instantaneamente ou com micro-intervalo (5ms/char) usando SendInput UNICODE,
        convertendo quebras de linha (\n) em VK_RETURN e tabulações (\t) em VK_TAB reais.
        """
        ensure_default_desktop()
        normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
        for char in normalized:
            if target_hwnd is not None and not self.is_foreground_window(target_hwnd):
                raise ValueError("A janela alvo perdeu o foco durante a digitação.")
            if char == "\n":
                inp_down = INPUT(type=INPUT_KEYBOARD)
                inp_down.u.ki.wVk = 0x0D  # VK_RETURN
                inp_up = INPUT(type=INPUT_KEYBOARD)
                inp_up.u.ki.wVk = 0x0D
                inp_up.u.ki.dwFlags = KEYEVENTF_KEYUP
                self._send_input_checked(inp_down, "Enter")
                if delay > 0:
                    time.sleep(delay)
                self._send_input_checked(inp_up, "Enter")
                continue
            if char == "\t":
                inp_down = INPUT(type=INPUT_KEYBOARD)
                inp_down.u.ki.wVk = 0x09  # VK_TAB
                inp_up = INPUT(type=INPUT_KEYBOARD)
                inp_up.u.ki.wVk = 0x09
                inp_up.u.ki.dwFlags = KEYEVENTF_KEYUP
                self._send_input_checked(inp_down, "Tab")
                if delay > 0:
                    time.sleep(delay)
                self._send_input_checked(inp_up, "Tab")
                continue

            code = ord(char)
            inp_down = INPUT(type=INPUT_KEYBOARD)
            inp_down.u.ki.wScan = code
            inp_down.u.ki.dwFlags = KEYEVENTF_UNICODE

            inp_up = INPUT(type=INPUT_KEYBOARD)
            inp_up.u.ki.wScan = code
            inp_up.u.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP

            self._send_input_checked(inp_down, "digitação")
            if delay > 0:
                time.sleep(delay)
            self._send_input_checked(inp_up, "digitação")
        return True

    def press_key(self, key_name):
        """
        Pressiona teclas e atalhos completos (ex: 'ctrl+shift+t', 'f12', 'home', 'enter') via SendInput atômico.
        """
        ensure_default_desktop()
        VK_MAP = {
            "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
            "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
            "insert": 0x2D, "ins": 0x2D, "home": 0x24, "end": 0x23,
            "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
            "printscreen": 0x2C, "prtsc": 0x2C, "capslock": 0x14, "numlock": 0x90,
            "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
            "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
            "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
            "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
            "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "slash": 0xBF,
        }

        parts = [p.strip().lower() for p in key_name.split("+") if p.strip()]
        is_close_shortcut = ("alt" in parts and "f4" in parts) or ("ctrl" in parts and "w" in parts) or ("ctrl" in parts and "f4" in parts)
        if is_close_shortcut:
            fg = user32.GetForegroundWindow()
            if self.is_protected_window(fg):
                raise PermissionError("A janela ativa em primeiro plano pertence ao ULTRON Neural. O atalho de encerramento foi bloqueado por auto-preservação.")
        vks = []
        for p in parts:
            if p in VK_MAP:
                vks.append(VK_MAP[p])
            elif len(p) == 1 and p.isalnum():
                vks.append(ord(p.upper()))
            else:
                raise ValueError(f"Tecla desconhecida: {p}")

        for vk in vks:
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.u.ki.wVk = vk
            self._send_input_checked(inp, f"tecla '{key_name}'")
            time.sleep(0.005)

        for vk in reversed(vks):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.u.ki.wVk = vk
            inp.u.ki.dwFlags = KEYEVENTF_KEYUP
            self._send_input_checked(inp, f"tecla '{key_name}'")
            time.sleep(0.005)
        return True

    def scroll(self, delta, x=None, y=None):
        ensure_default_desktop()
        if x is not None and y is not None:
            self.glide_mouse(int(x), int(y), duration=0.10, steps=8)

        # Converte pequenos valores (ex: -5, 3) para unidades WHEEL_DELTA (120) se aplicável
        wheel_data = int(delta * 120) if abs(delta) <= 25 else int(delta)

        inp = INPUT(type=INPUT_MOUSE)
        inp.u.mi.dwFlags = MOUSEEVENTF_WHEEL
        inp.u.mi.mouseData = wheel_data
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        return True

    def smooth_scroll(self, notches, steps=15, delay=0.035):
        """
        Rola a página de forma fluida, gradual e orgânica com inércia visual.
        notches: quantidade de cliques da rodinha (negativo desce, positivo sobe).
        """
        ensure_default_desktop()
        total_delta = int(notches * 120)
        delta_step = int(total_delta / max(steps, 1))
        for _ in range(steps):
            inp = INPUT(type=INPUT_MOUSE)
            inp.u.mi.dwFlags = MOUSEEVENTF_WHEEL
            inp.u.mi.mouseData = delta_step
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
            time.sleep(delay)
        return True

    def launch_app(self, command, wait_sec=1.5):
        ensure_default_desktop()
        safe_cmd = str(command or "").replace("'", "''")
        ps_cmd = f"Start-Process '{safe_cmd}'"
        run_kwargs = {"check": False, "capture_output": True}
        if os.name == "nt":
            run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], **run_kwargs)
        time.sleep(wait_sec)
        return True

    def close_window(self, hwnd):
        ensure_default_desktop()
        if isinstance(hwnd, str):
            hwnd = int(hwnd, 16) if hwnd.startswith("0x") else int(hwnd)
        if self.is_protected_window(hwnd):
            raise PermissionError("A janela do ULTRON Neural possui trava de auto-preservação e não pode ser fechada.")
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return True

    def minimize_window(self, window_query=None):
        """Minimiza uma janela específica ou todas as janelas do Windows."""
        ensure_default_desktop()
        if not window_query or str(window_query).strip().lower() in ("desktop", "tela", "todas", "tudo", "todas as janelas", "all"):
            return self.minimize_all()

        if isinstance(window_query, (int, str)) and (str(window_query).startswith("0x") or str(window_query).isdigit()):
            hwnd = int(window_query, 16) if str(window_query).startswith("0x") else int(window_query)
            w = {"hwnd": hwnd, "title": f"HWND 0x{hwnd:x}", "process_name": "unknown"}
        else:
            w = self.find_window(window_query)
            if not w:
                raise ValueError(f"Janela '{window_query}' não encontrada para minimizar.")
            hwnd = w["hwnd"]

        if self.is_protected_window(hwnd) and not any(k in str(window_query).lower() for k in ("elo", "jinx")):
            raise PermissionError("A janela do ULTRON Neural não pode ser minimizada por comando genérico.")

        try:
            user32.ShowWindowAsync(hwnd, SW_MINIMIZE)
        except Exception:
            pass
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return {"minimized": True, "hwnd": hwnd, "title": w.get("title", ""), "process_name": w.get("process_name", "")}

    def maximize_window(self, window_query=None):
        """Maximiza uma janela específica no Windows em tela cheia."""
        ensure_default_desktop()
        if isinstance(window_query, (int, str)) and (str(window_query).startswith("0x") or str(window_query).isdigit()):
            hwnd = int(window_query, 16) if str(window_query).startswith("0x") else int(window_query)
            w = {"hwnd": hwnd, "title": f"HWND 0x{hwnd:x}", "process_name": "unknown"}
        else:
            w = self.find_window(window_query)
            if not w:
                raise ValueError(f"Janela '{window_query}' não encontrada para maximizar.")
            hwnd = w["hwnd"]

        if hwnd and user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        try:
            user32.ShowWindowAsync(hwnd, SW_MAXIMIZE)
        except Exception:
            pass
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return {"maximized": True, "hwnd": hwnd, "title": w.get("title", ""), "process_name": w.get("process_name", "")}

    def restore_window(self, window_query=None):
        """Restaura o tamanho padrão (flutuante) de uma janela no Windows."""
        ensure_default_desktop()
        if isinstance(window_query, (int, str)) and (str(window_query).startswith("0x") or str(window_query).isdigit()):
            hwnd = int(window_query, 16) if str(window_query).startswith("0x") else int(window_query)
            w = {"hwnd": hwnd, "title": f"HWND 0x{hwnd:x}", "process_name": "unknown"}
        else:
            w = self.find_window(window_query)
            if not w:
                raise ValueError(f"Janela '{window_query}' não encontrada para restaurar.")
            hwnd = w["hwnd"]

        if hwnd and user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        try:
            user32.ShowWindowAsync(hwnd, SW_RESTORE)
        except Exception:
            pass
        user32.ShowWindow(hwnd, SW_RESTORE)
        try:
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        return {"restored": True, "hwnd": hwnd, "title": w.get("title", ""), "process_name": w.get("process_name", "")}

    def minimize_all(self):
        """Minimiza todas as janelas abertas para exibir a Área de Trabalho (Win+D)."""
        ensure_default_desktop()
        self.press_key("win+d")
        return {"minimized_all": True}

    def execute_batch(self, window_query, actions, max_steps=12):
        """
        Executa uma sequência de ações sem latência de ida-e-volta com a IA, com Kill-Switch de segurança (Esc).
        actions: list de dicts com 'click': [x, y], 'hover': [x, y], 'drag': [x1, y1, x2, y2],
                 'type': 'texto', 'key': 'enter', 'scroll': -300, 'wait': 0.1
        """
        w = self.find_window(window_query)
        if not w:
            raise ValueError(f"Janela '{window_query}' não encontrada para execução em lote.")

        self.focus_window(w["hwnd"], show_aura=True)
        results = []
        aborted = False
        reason = ""
        for index, act in enumerate(list(actions or [])[: max(1, int(max_steps))], 1):
            if self._check_kill_switch():
                aborted = True
                reason = "Esc pressionado"
                break
            if not self.is_foreground_window(w["hwnd"]):
                aborted = True
                reason = f"a janela alvo não estava em foco no passo {index}"
                break
            if not isinstance(act, dict):
                continue
            if "expect_text" in act:
                expected = act["expect_text"]
                if not isinstance(expected, str) or not expected or not self.wait_for_focused_text(w["hwnd"], expected):
                    aborted = True
                    reason = f"o texto esperado não foi confirmado no passo {index}"
                    break
                results.append(f"texto confirmado no passo {index}")
            elif "click" in act:
                cx, cy = act["click"]
                self.click_window(w["hwnd"], cx, cy, focus_first=False, glide=True)
                results.append(f"click({cx}, {cy})")
            elif "hover" in act:
                hx, hy = act["hover"]
                self.hover_window(w["hwnd"], hx, hy, focus_first=False)
                results.append(f"hover({hx}, {hy})")
            elif "drag" in act:
                x1, y1, x2, y2 = act["drag"]
                ok_drag = self.drag_window(w["hwnd"], x1, y1, x2, y2, focus_first=False)
                results.append(f"drag({x1},{y1}->{x2},{y2})")
                if not ok_drag:
                    aborted = True
                    break
            elif "type" in act:
                self.type_text(act["type"], delay=0.005, target_hwnd=w["hwnd"])
                results.append(f"texto digitado no passo {index}")
            elif "key" in act:
                self.press_key(act["key"])
                results.append(f"key('{act['key']}')")
            elif "scroll" in act:
                self.scroll(int(act["scroll"]))
                results.append(f"scroll({act['scroll']})")
            elif "wait" in act:
                time.sleep(min(5.0, max(0.0, float(act["wait"]))))
                results.append(f"wait({act['wait']})")
        return {"batch_executed": not aborted, "aborted": aborted, "steps": results, "reason": reason}


def cli():
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Sol Computer Use CLI - Automação Ultrarrápida e Leve")
    subparsers = parser.add_subparsers(dest="command", help="Comando a executar")

    # list
    p_list = subparsers.add_parser("list", help="Lista janelas visíveis")
    p_list.add_argument("--all", action="store_true", help="Incluir janelas invisíveis")

    # focus
    p_focus = subparsers.add_parser("focus", help="Foca uma janela e exibe a aura")
    p_focus.add_argument("window", help="Título, processo ou HWND da janela")
    p_focus.add_argument("--no-aura", action="store_true", help="Não exibir aura")

    # click
    p_click = subparsers.add_parser("click", help="Clica em coordenadas")
    p_click.add_argument("x", type=int, help="Coordenada X")
    p_click.add_argument("y", type=int, help="Coordenada Y")
    p_click.add_argument("--window", "-w", help="Janela alvo (coordenadas relativas à janela)")
    p_click.add_argument("--button", "-b", default="left", choices=["left", "right", "middle"], help="Botão do mouse")
    p_click.add_argument("--clicks", "-c", type=int, default=1, help="Quantidade de cliques")
    p_click.add_argument("--no-glide", action="store_true", help="Desativa glide suave")

    # type
    p_type = subparsers.add_parser("type", help="Digita texto")
    p_type.add_argument("text", help="Texto a digitar")
    p_type.add_argument("--window", "-w", help="Focar janela antes de digitar")

    # key
    p_key = subparsers.add_parser("key", help="Pressiona tecla especial")
    p_key.add_argument("key", help="Nome da tecla (enter, tab, esc, f5, etc)")

    # scroll
    p_scroll = subparsers.add_parser("scroll", help="Rola o scroll do mouse")
    p_scroll.add_argument("delta", type=int, help="Delta (+ para cima, - para baixo)")
    p_scroll.add_argument("--window", "-w", help="Focar janela antes de rolar")

    # shot
    p_shot = subparsers.add_parser("shot", help="Captura screenshot de janela")
    p_shot.add_argument("window", help="Título ou HWND da janela")
    p_shot.add_argument("--output", "-o", help="Caminho do arquivo de saída")

    # crop
    p_crop = subparsers.add_parser("crop", help="Recorta região de uma janela")
    p_crop.add_argument("window", help="Título ou HWND da janela")
    p_crop.add_argument("x", type=int, help="X relativo")
    p_crop.add_argument("y", type=int, help="Y relativo")
    p_crop.add_argument("width", type=int, help="Largura")
    p_crop.add_argument("height", type=int, help="Altura")
    p_crop.add_argument("--output", "-o", help="Caminho do arquivo de saída")

    # aura
    p_aura = subparsers.add_parser("aura", help="Dispara a aura roxa na tela")
    p_aura.add_argument("--window", "-w", help="Janela opcional")
    p_aura.add_argument("--duration", "-d", type=float, default=2.0, help="Duração em segundos")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    engine = SolComputerUse()

    if args.command == "list":
        wins = engine.list_windows(only_visible=not args.all)
        print(json.dumps(wins, indent=2, ensure_ascii=False))

    elif args.command == "focus":
        w = engine.find_window(args.window)
        if not w:
            print(f"Erro: janela '{args.window}' não encontrada.", file=sys.stderr)
            sys.exit(1)
        engine.focus_window(w["hwnd"], show_aura=not args.no_aura)
        print(f"Janela focada: {w['title']} ({hex(w['hwnd'])})")

    elif args.command == "click":
        if args.window:
            w = engine.find_window(args.window)
            if not w:
                print(f"Erro: janela '{args.window}' não encontrada.", file=sys.stderr)
                sys.exit(1)
            engine.click_window(w["hwnd"], args.x, args.y, button=args.button, clicks=args.clicks, glide=not args.no_glide)
            print(f"Clicado relativo em {w['title']}: ({args.x}, {args.y}) [{args.button}]")
        else:
            engine.click(args.x, args.y, button=args.button, clicks=args.clicks, glide=not args.no_glide)
            print(f"Clicado absoluto: ({args.x}, {args.y}) [{args.button}]")

    elif args.command == "type":
        if args.window:
            w = engine.find_window(args.window)
            if w:
                engine.focus_window(w["hwnd"], show_aura=False)
        engine.type_text(args.text)
        print(f"Digitado com sucesso: {args.text}")

    elif args.command == "key":
        engine.press_key(args.key)
        print(f"Tecla pressionada: {args.key}")

    elif args.command == "scroll":
        if args.window:
            w = engine.find_window(args.window)
            if w:
                engine.focus_window(w["hwnd"], show_aura=False)
        engine.scroll(args.delta)
        print(f"Scroll executado: {args.delta}")

    elif args.command == "shot":
        w = engine.find_window(args.window)
        if not w:
            print(f"Erro: janela '{args.window}' não encontrada.", file=sys.stderr)
            sys.exit(1)
        out = args.output
        if not out:
            cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
            os.makedirs(cache_dir, exist_ok=True)
            out = os.path.join(cache_dir, f"shot_{w['hwnd']}_{int(time.time())}.jpg")
        img = engine.capture_window(w["hwnd"], output_path=out, as_base64=False)
        print(f"Capturado com sucesso: {out} ({img.width}x{img.height})")

    elif args.command == "crop":
        w = engine.find_window(args.window)
        if not w:
            print(f"Erro: janela '{args.window}' não encontrada.", file=sys.stderr)
            sys.exit(1)
        out = args.output
        if not out:
            cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
            os.makedirs(cache_dir, exist_ok=True)
            out = os.path.join(cache_dir, f"crop_{w['hwnd']}_{int(time.time())}.jpg")
        cropped = engine.crop_window(w["hwnd"], args.x, args.y, args.width, args.height, output_path=out)
        print(f"Recorte capturado com sucesso: {out} ({cropped.width}x{cropped.height})")

    elif args.command == "aura":
        hwnd = None
        if args.window:
            w = engine.find_window(args.window)
            if w:
                hwnd = w["hwnd"]
        trigger_screen_aura(duration=args.duration, hwnd=hwnd)
        print(f"Aura disparada por {args.duration}s")


if __name__ == "__main__":
    cli()
