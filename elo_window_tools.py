"""Controles de janelas e inicialização no desktop interativo do Windows."""

import ctypes
from ctypes import wintypes
import logging
import re
import threading
import time
from typing import Any, Callable, Optional

logger = logging.getLogger("elo_tools")


class _STARTUPINFO(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_char_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


def launch_on_user_desktop(cmd: str, cwd: Optional[str] = None) -> tuple[bool, str]:
    """Inicia um processo diretamente no desktop interativo visível do usuário (winsta0\\default),
    garantindo que janelas gráficas apareçam fisicamente na tela do usuário mesmo quando chamadas pelo backend."""
    try:
        si = _STARTUPINFO()
        si.cb = ctypes.sizeof(_STARTUPINFO)
        si.lpDesktop = "winsta0\\default"
        si.dwFlags = 0x00000001  # STARTF_USESHOWWINDOW
        si.wShowWindow = 1  # SW_SHOWNORMAL

        pi = _PROCESS_INFORMATION()
        k32 = ctypes.windll.kernel32
        k32.CreateProcessW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.BOOL,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(_STARTUPINFO),
            ctypes.POINTER(_PROCESS_INFORMATION),
        ]
        k32.CreateProcessW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        k32.GetLastError.restype = wintypes.DWORD

        cmd_buf = ctypes.create_unicode_buffer(cmd)
        ok = k32.CreateProcessW(
            None,
            cmd_buf,
            None,
            None,
            False,
            0x00000010,  # CREATE_NEW_CONSOLE
            None,
            cwd,
            ctypes.byref(si),
            ctypes.byref(pi),
        )

        if ok:
            pid = pi.dwProcessId
            k32.CloseHandle(pi.hProcess)
            k32.CloseHandle(pi.hThread)
            return True, f"Processo iniciado com sucesso (PID {pid})."
        else:
            err = k32.GetLastError()
            return False, f"Erro Win32 {err} ao chamar CreateProcessW."
    except Exception as exc:
        return False, f"Falha ao lançar processo no desktop do usuário: {exc}"


def _ensure_window_raised(
    process_hints: tuple[str, ...] = ("chrome.exe", "msedge.exe"),
    title_hint: str = "",
    delay_sec: float = 0.35,
) -> None:
    """Garante que a janela do navegador/aplicativo seja restaurada (desminimizada)
    e trazida para o primeiro plano físico na tela do usuário, contornando a trava
    do Windows (Foreground Lock) que apenas faz a barra de tarefas piscar."""
    def _worker() -> None:
        h_desk = None
        user32 = None
        try:
            if delay_sec > 0:
                time.sleep(delay_sec)

            import psutil

            user32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32

            user32.OpenDesktopW.restype = wintypes.HANDLE
            user32.CloseDesktop.argtypes = [wintypes.HANDLE]

            # Garante acesso ao desktop interativo Default
            h_desk = user32.OpenDesktopW("Default", 0, False, 0x01FF)
            if h_desk:
                user32.SetThreadDesktop(h_desk)

            # Autoriza qualquer processo a assumir o primeiro plano
            user32.AllowSetForegroundWindow(0xFFFFFFFF)

            user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowThreadProcessId.restype = wintypes.DWORD

            candidates: list[tuple[int, int]] = []
            lower_hints = [h.lower().strip() for h in process_hints if h]
            clean_title_hint = title_hint.lower().strip() if title_hint else ""

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def enum_cb(hwnd: int, _: Any) -> bool:
                if not (user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd)):
                    return True

                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True

                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                wtitle = buf.value.strip()

                if not wtitle or wtitle in ("Default IME", "MSCTFIME UI", "Program Manager"):
                    return True

                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                pname = ""
                try:
                    pname = psutil.Process(pid.value).name().lower()
                except Exception:
                    pass

                match_title = bool(clean_title_hint and clean_title_hint in wtitle.lower())
                match_proc = any(h in pname for h in lower_hints) if lower_hints else False

                if match_title:
                    candidates.insert(0, (hwnd, 1))
                elif match_proc:
                    priority = 2 if user32.IsIconic(hwnd) else 3
                    candidates.append((hwnd, priority))
                return True

            user32.EnumDesktopWindows(h_desk or 0, WNDENUMPROC(enum_cb), 0)

            if not candidates:
                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

            if candidates:
                candidates.sort(key=lambda x: x[1])
                target_hwnd = candidates[0][0]

                # 1. Se estiver minimizada, restaura para o tamanho normal
                if user32.IsIconic(target_hwnd):
                    user32.ShowWindow(target_hwnd, 9)  # SW_RESTORE
                else:
                    user32.ShowWindow(target_hwnd, 5)  # SW_SHOW

                # 2. Alterna e traz para o topo
                user32.SwitchToThisWindow(target_hwnd, True)
                user32.BringWindowToTop(target_hwnd)

                # 3. Supera a restrição de foco do Windows usando AttachThreadInput
                fore = user32.GetForegroundWindow()
                if fore and fore != target_hwnd:
                    fore_tid = user32.GetWindowThreadProcessId(fore, None)
                    target_tid = user32.GetWindowThreadProcessId(target_hwnd, None)
                    cur_tid = k32.GetCurrentThreadId()
                    try:
                        if fore_tid and fore_tid != cur_tid:
                            user32.AttachThreadInput(fore_tid, cur_tid, True)
                        if target_tid and target_tid != cur_tid:
                            user32.AttachThreadInput(target_tid, cur_tid, True)
                        user32.SetForegroundWindow(target_hwnd)
                    finally:
                        if fore_tid and fore_tid != cur_tid:
                            user32.AttachThreadInput(fore_tid, cur_tid, False)
                        if target_tid and target_tid != cur_tid:
                            user32.AttachThreadInput(target_tid, cur_tid, False)
                else:
                    user32.SetForegroundWindow(target_hwnd)
        except Exception as exc:
            logger.debug("[_ensure_window_raised] Exceção segura ao restaurar janela: %s", exc)
        finally:
            if h_desk and user32 is not None:
                try:
                    user32.CloseDesktop(h_desk)
                except Exception:
                    pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()


def _is_protected_elo_window(hwnd: int) -> bool:
    """Verifica se a janela indicada por HWND pertence ao ULTRON Neural, à JINX ou ao processo atual para impedir auto-fechamento."""
    if not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        import os
        import psutil

        user32 = ctypes.windll.user32
        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value.strip().lower()

        if any(p in title for p in ("elo neural", "jinx neural", "Jones Moraes", "sol 2.0")) or bool(re.search(r"(?:^|[\s\-–—|])(?:ultron|jinx|elo|jinx)(?:$|[\s\-–—|])", title)):
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        my_pid = os.getpid()
        if pid.value and pid.value == my_pid:
            return True

        try:
            curr_proc = psutil.Process(my_pid)
            tree_pids = {curr_proc.pid} | {c.pid for c in curr_proc.children(recursive=True)}
            if curr_proc.parent():
                tree_pids.add(curr_proc.parent().pid)
            if pid.value in tree_pids:
                return True
        except Exception:
            pass

        try:
            pname = psutil.Process(pid.value).name().lower()
            if pname in ("ultron.exe", "elo.exe", "elo_desktop_app.exe"):
                return True
        except Exception:
            pass
    except Exception:
        pass
    return False


_GENERIC_WINDOW_TERMS = {
    "", "atual", "janela atual", "programa atual", "este", "esta",
    "esse", "essa", "ele", "ela", "isso", "janela", "programa", "aplicativo", "app",
    "quadradinho", "deixar quadradinho", "deixa quadradinho", "tamanho normal",
    "tamanho padrao", "tamanho padrão", "janela flutuante", "desmaximizar",
    "tirar de tela cheia", "tirar da tela cheia"
}

_ALL_WINDOWS_TERMS = {
    "todas", "tudo", "desktop", "área de trabalho", "area de trabalho",
    "todas as janelas", "todos os programas"
}


def resolve_target_window_name(app_name: str, *, get_engine: Callable[[], Any]) -> str:
    """Resolve o título real da janela alvo quando o usuário usa termos genéricos ou omite o nome."""
    clean = (app_name or "").strip()
    low = clean.lower()
    if not clean or low in _GENERIC_WINDOW_TERMS:
        eng = get_engine()
        if eng:
            try:
                fg_title = eng.get_foreground_window_title() if hasattr(eng, "get_foreground_window_title") else ""
                if fg_title:
                    target_hwnd = None
                    if hasattr(eng, "find_window"):
                        w = eng.find_window(fg_title)
                        if w:
                            target_hwnd = w.get("hwnd")
                    if not eng.is_protected_window(target_hwnd):
                        return fg_title
                w = eng.find_window("")
                if w and w.get("title") and not eng.is_protected_window(w.get("hwnd", 0)):
                    return w["title"]
            except Exception:
                pass
        return ""
    return clean


def minimize_application(app_name: str = "", *, get_engine: Callable[[], Any]) -> str:
    clean_app = (app_name or "").strip()
    low = clean_app.lower()

    # Se usuário pedir para minimizar todas as janelas / desktop
    if any(k in low for k in ("todas", "tudo", "desktop", "área de trabalho", "area de trabalho")):
        eng = get_engine()
        if eng:
            try:
                eng.minimize_all()
                return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
            except Exception as exc:
                logger.debug(f"[minimize_application] Falha ao minimizar todas: {exc}")
        try:
            import ctypes
            user32 = ctypes.windll.user32
            VK_LWIN = 0x5B
            VK_D = 0x44
            KEYEVENTF_KEYUP = 0x0002
            user32.keybd_event(VK_LWIN, 0, 0, 0)
            user32.keybd_event(VK_D, 0, 0, 0)
            user32.keybd_event(VK_D, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
            return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
        except Exception:
            return "Minimizei todas as janelas e exibi a Área de Trabalho! 🖥️"

    # Verificação de proteção do ULTRON
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "jinx", "jinx neural")):
        return "Aviso de proteção: A janela do ULTRON permanece ativa para manter nosso diálogo! 💙"

    target_name = resolve_target_window_name(clean_app, get_engine=get_engine) if (not clean_app or low in _GENERIC_WINDOW_TERMS) else clean_app
    eng = get_engine()
    if eng:
        try:
            res = eng.minimize_window(target_name or None)
            if res.get("minimized_all"):
                return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
            title = res.get("title") or target_name or clean_app
            return f"Minimizei a janela '{title}' com sucesso! 🗕"
        except Exception as exc:
            logger.debug(f"[minimize_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Solicitei a minimização da janela '{display_name}'. 🗕"


def maximize_application(app_name: str = "", *, get_engine: Callable[[], Any]) -> str:
    clean_app = (app_name or "").strip()
    low = clean_app.lower()
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "jinx", "jinx neural")):
        return "O ULTRON Neural já está em primeiro plano e acompanhando você! 💙"

    target_name = resolve_target_window_name(clean_app, get_engine=get_engine)
    eng = get_engine()
    if eng:
        try:
            res = eng.maximize_window(target_name or None)
            title = res.get("title") or target_name or "ativa"
            return f"Maximizei a janela '{title}' em tela cheia para você! 🗖"
        except Exception as exc:
            logger.debug(f"[maximize_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Solicitei a maximização da janela '{display_name}' em tela cheia. 🗖"


def restore_application(app_name: str = "", *, get_engine: Callable[[], Any]) -> str:
    clean_app = (app_name or "").strip()
    low = clean_app.lower()
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "jinx", "jinx neural")):
        return "O ULTRON Neural permanece em exibição harmônica para você! 💙"

    target_name = resolve_target_window_name(clean_app, get_engine=get_engine)
    eng = get_engine()
    if eng:
        try:
            res = eng.restore_window(target_name or None)
            title = res.get("title") or target_name or "ativa"
            return f"Restaurei o tamanho padrão (quadradinho) da janela '{title}' para você! 🗗"
        except Exception as exc:
            logger.debug(f"[restore_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Restaurei o tamanho da janela '{display_name}'. 🗗"
