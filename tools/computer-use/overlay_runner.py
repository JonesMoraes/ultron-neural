"""
SOL COMPUTER USE - OVERLAY VISUAL DEFUMADO ROXO DE FOCO (V5.0)
Desenvolvido por Sol para usuário (usuário).

Aura roxa defumada contínua e suave (True 32-bit ARGB per-pixel alpha),
com difusão por desfoque gaussiano profundo, sem degraus, sem linhas e sem quebras.

Comportamento Inteligente de Foco:
- Por padrão, foca EXCLUSIVAMENTE na tela/monitor onde a ação está ocorrendo (usuário Preference).
- Detecta o monitor automaticamente pela janela alvo (--hwnd), ponto (--point x y), janela ativa ou cursor.
- Suporta iluminação em todas as telas com a flag (--all) quando desejado.
"""

import os
import sys
import time
import ctypes
from ctypes import wintypes
from PIL import Image, ImageDraw, ImageFilter

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_longlong
user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.OpenDesktopW.restype = ctypes.c_void_p
user32.SetThreadDesktop.argtypes = [ctypes.c_void_p]
user32.SetThreadDesktop.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [ctypes.c_void_p]
user32.CloseDesktop.restype = wintypes.BOOL
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = ctypes.c_void_p
user32.ReleaseDC.argtypes = [wintypes.HWND, ctypes.c_void_p]
user32.ReleaseDC.restype = ctypes.c_int
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = ctypes.c_void_p
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = ctypes.c_void_p
user32.GetCursorPos.argtypes = [ctypes.c_void_p]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.LPARAM]
user32.EnumDisplayMonitors.restype = wintypes.BOOL
user32.RegisterClassW.argtypes = [ctypes.c_void_p]
user32.RegisterClassW.restype = wintypes.ATOM
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_longlong
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ctypes.c_void_p, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p, wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wintypes.HWND

gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateDIBSection.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.restype = wintypes.BOOL

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

def py_wnd_proc(hwnd, msg, wparam, lparam):
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

# Pinos globais vitais para evitar coleta de lixo pelo garbage collector do Python
GLOBAL_WND_PROC = WNDPROC(py_wnd_proc)

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", wintypes.BYTE),
        ("BlendFlags", wintypes.BYTE),
        ("SourceConstantAlpha", wintypes.BYTE),
        ("AlphaFormat", wintypes.BYTE)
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
        ("biClrImportant", wintypes.DWORD)
    ]

class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG)
    ]

class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD)
    ]


user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR)
    ]

GLOBAL_WC = WNDCLASSW()

_DEFAULT_DESKTOP_HANDLE = None


def ensure_default_desktop():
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

_registered = False
def register_window_class():
    global _registered, GLOBAL_WC
    if _registered:
        return "SolDefinitiveSmokyAuraV5"
    GLOBAL_WC.style = 3
    GLOBAL_WC.lpfnWndProc = GLOBAL_WND_PROC
    GLOBAL_WC.hInstance = kernel32.GetModuleHandleW(None)
    GLOBAL_WC.lpszClassName = "SolDefinitiveSmokyAuraV5"
    user32.RegisterClassW(ctypes.byref(GLOBAL_WC))
    _registered = True
    return "SolDefinitiveSmokyAuraV5"

def get_all_monitors():
    ensure_default_desktop()
    monitors = []

    def enum_proc(hmon, hdc, lprect, lparam):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcMonitor
        monitors.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)
    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(enum_proc), 0)
    if not monitors:
        sw = user32.GetSystemMetrics(0)
        sh = user32.GetSystemMetrics(1)
        monitors.append((0, 0, sw, sh))
    return monitors

def get_target_monitors(hwnd=None, x=None, y=None, all_screens=False):
    """
    Resolve a lista de monitores a iluminar.
    Por padrão do usuário, foca na tela exata onde a ação está ocorrendo.
    """
    ensure_default_desktop()
    if all_screens:
        return get_all_monitors()

    hmon = None
    if hwnd:
        try:
            h_int = int(hwnd, 16) if isinstance(hwnd, str) and hwnd.startswith("0x") else int(hwnd)
            hmon = user32.MonitorFromWindow(h_int, 2)
        except Exception:
            pass

    if not hmon and x is not None and y is not None:
        try:
            pt = POINT(int(x), int(y))
            hmon = user32.MonitorFromPoint(pt, 2)
        except Exception:
            pass

    if not hmon:
        fg = user32.GetForegroundWindow()
        if fg:
            hmon = user32.MonitorFromWindow(fg, 2)

    if not hmon:
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        hmon = user32.MonitorFromPoint(pt, 2)

    if hmon:
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            return [(r.left, r.top, r.right - r.left, r.bottom - r.top)]

    # Fallback para o monitor primário se nada for detectado
    sw = user32.GetSystemMetrics(0)
    sh = user32.GetSystemMetrics(1)
    return [(0, 0, sw, sh)]

def generate_smooth_smoky_vignette(mw, mh, border_px=140):
    """Gera um degradê perfeitamente suave com desfoque gaussiano contínuo."""
    img = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for i in range(border_px):
        factor = 1.0 - (i / border_px)
        alpha = int(220 * (factor ** 1.8))
        r = int(168 * factor + 115 * (1 - factor))
        g = int(50 * factor + 15 * (1 - factor))
        b = int(255 * factor + 225 * (1 - factor))
        draw.rectangle([i, i, mw - 1 - i, mh - 1 - i], outline=(r, g, b, alpha))

    img = img.filter(ImageFilter.GaussianBlur(radius=28))
    return img.convert("RGBa").tobytes("raw", "BGRa")

def generate_computer_use_border(mw, mh):
    """Cria uma moldura de foco roxa com realce ciano, no estilo Computer Use."""
    img = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    glow = Image.new("RGBA", (mw, mh), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.rectangle((3, 3, mw - 4, mh - 4), outline=(129, 104, 255, 115), width=14)
    glow_draw.rectangle((7, 7, mw - 8, mh - 8), outline=(68, 202, 255, 70), width=6)
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=11)))
    draw = ImageDraw.Draw(img)
    draw.rectangle((3, 3, mw - 4, mh - 4), outline=(160, 139, 255, 225), width=4)
    draw.rectangle((8, 8, mw - 9, mh - 9), outline=(111, 222, 255, 135), width=1)
    return img.convert("RGBa").tobytes("raw", "BGRa")


def show_smooth_smoky_aura(
    duration_sec=5.0,
    hwnd=None,
    x=None,
    y=None,
    all_screens=False,
    stop_event=None,
    control_border=False,
):
    ensure_default_desktop()
    cls_name = register_window_class()
    monitors = get_target_monitors(hwnd=hwnd, x=x, y=y, all_screens=all_screens)

    ref_w, ref_h = 1920, 1080
    premul_bytes = (
        generate_computer_use_border(ref_w, ref_h)
        if control_border
        else generate_smooth_smoky_vignette(ref_w, ref_h)
    )

    WS_EX_TOPMOST = 0x00000008
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_LAYERED = 0x00080000
    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_NOACTIVATE = 0x08000000
    WS_POPUP = 0x80000000

    windows = []
    hdc_screen = user32.GetDC(0)
    if not hdc_screen:
        return

    bmi = BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.biWidth = ref_w
    bmi.biHeight = -ref_h
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    try:
        for mx, my, w, h in monitors:
            hwnd_win = user32.CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                cls_name, "Sol Focused Smoky Aura", WS_POPUP,
                mx, my, w, h,
                None, None, kernel32.GetModuleHandleW(None), None
            )
            hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
            ppv_bits = ctypes.c_void_p()
            hbitmap = gdi32.CreateDIBSection(hdc_screen, ctypes.byref(bmi), 0, ctypes.byref(ppv_bits), None, 0)
            if not hwnd_win or not hdc_mem or not hbitmap or not ppv_bits.value:
                if hbitmap:
                    gdi32.DeleteObject(hbitmap)
                if hdc_mem:
                    gdi32.DeleteDC(hdc_mem)
                if hwnd_win:
                    user32.DestroyWindow(hwnd_win)
                continue
            ctypes.memmove(ppv_bits, premul_bytes, len(premul_bytes))
            old_bm = gdi32.SelectObject(hdc_mem, hbitmap)

            pt_dst = POINT(mx, my)
            sz_dst = SIZE(w, h)
            pt_src = POINT(0, 0)
            blend = BLENDFUNCTION(0, 0, 255, 1)

            user32.UpdateLayeredWindow(
                hwnd_win, hdc_screen, ctypes.byref(pt_dst), ctypes.byref(sz_dst),
                hdc_mem, ctypes.byref(pt_src), 0, ctypes.byref(blend), 2
            )
            user32.ShowWindow(hwnd_win, 5)
            windows.append((hwnd_win, hdc_mem, hbitmap, old_bm))

        # Message loop ativo
        t_end = time.time() + duration_sec if duration_sec is not None else None
        msg = wintypes.MSG()
        while (stop_event is None or not stop_event.is_set()) and (t_end is None or time.time() < t_end):
            while user32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.015)
    finally:
        # Limpeza garantida de recursos GDI e janelas Win32
        for hwnd_win, hdc_mem, hbitmap, old_bm in windows:
            if hdc_mem and old_bm:
                gdi32.SelectObject(hdc_mem, old_bm)
            if hbitmap:
                gdi32.DeleteObject(hbitmap)
            if hdc_mem:
                gdi32.DeleteDC(hdc_mem)
            if hwnd_win:
                user32.DestroyWindow(hwnd_win)

        user32.ReleaseDC(0, hdc_screen)

if __name__ == "__main__":
    ensure_default_desktop()
    dur = 4.0
    all_monitors = False
    target_hwnd = None
    target_x = None
    target_y = None

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--screen" and i + 1 < len(args):
            dur = float(args[i + 1])
            i += 2
        elif arg == "--all":
            all_monitors = True
            i += 1
        elif arg == "--hwnd" and i + 1 < len(args):
            target_hwnd = args[i + 1]
            i += 2
        elif arg == "--point" and i + 2 < len(args):
            target_x = float(args[i + 1])
            target_y = float(args[i + 2])
            i += 3
        else:
            try:
                dur = float(arg)
            except ValueError:
                pass
            i += 1

    show_smooth_smoky_aura(
        duration_sec=dur,
        hwnd=target_hwnd,
        x=target_x,
        y=target_y,
        all_screens=all_monitors
    )
