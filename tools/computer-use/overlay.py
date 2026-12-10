"""
SOL COMPUTER USE - OVERLAY VISUAL & CURSOR AURA (V5.0 - FOCUSED SMOKY PURPLE AURA)
Desenvolvido por Sol para usuário (usuário).

Cria uma camada visual flutuante e translúcida (click-through) que mostra:
1. Uma aura roxa defumada focada exclusivamente na tela/monitor onde a ação ocorre (preferência do usuário).
2. Suporte opcional a iluminação panorâmica em todos os monitores (--all).
3. Processo nativo Win32 desacoplado com suporte a 32-bit ARGB per-pixel alpha para degradê perfeito.
"""

import os
import sys
import subprocess
import importlib.util
import threading

def _get_runner():
    return os.path.join(os.path.dirname(__file__), "overlay_runner.py")


_CONTROL_BORDER_LOCK = threading.RLock()
_CONTROL_BORDER_THREAD = None
_CONTROL_BORDER_STOP = None
_CONTROL_BORDER_TIMER = None
_CONTROL_BORDER_RUNNER = None
_CONTROL_BORDER_ACTIVE_CALLS = 0


def _load_overlay_runner():
    global _CONTROL_BORDER_RUNNER
    if _CONTROL_BORDER_RUNNER is not None:
        return _CONTROL_BORDER_RUNNER
    runner_path = _get_runner()
    if not os.path.isfile(runner_path):
        return None
    spec = importlib.util.spec_from_file_location("ultron_computer_use_overlay_runner", runner_path)
    if not spec or not spec.loader:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _CONTROL_BORDER_RUNNER = module
    return module


def _stop_computer_control_border():
    global _CONTROL_BORDER_THREAD, _CONTROL_BORDER_STOP, _CONTROL_BORDER_TIMER, _CONTROL_BORDER_ACTIVE_CALLS
    with _CONTROL_BORDER_LOCK:
        if _CONTROL_BORDER_ACTIVE_CALLS > 0:
            _CONTROL_BORDER_TIMER = None
            return
        stop_event = _CONTROL_BORDER_STOP
        thread = _CONTROL_BORDER_THREAD
        _CONTROL_BORDER_STOP = None
        _CONTROL_BORDER_THREAD = None
        _CONTROL_BORDER_TIMER = None
        _CONTROL_BORDER_ACTIVE_CALLS = 0
    if stop_event is not None:
        stop_event.set()
    if thread is not None and thread is not threading.current_thread():
        thread.join(timeout=1.0)


def set_computer_control_border(active, release_delay=0.75):
    """Mantém uma moldura de foco visível durante ações Computer Use consecutivas."""
    global _CONTROL_BORDER_THREAD, _CONTROL_BORDER_STOP, _CONTROL_BORDER_TIMER, _CONTROL_BORDER_ACTIVE_CALLS
    if os.name != "nt":
        return

    with _CONTROL_BORDER_LOCK:
        if _CONTROL_BORDER_TIMER is not None:
            _CONTROL_BORDER_TIMER.cancel()
            _CONTROL_BORDER_TIMER = None

        if active:
            _CONTROL_BORDER_ACTIVE_CALLS += 1
            if _CONTROL_BORDER_THREAD is not None and _CONTROL_BORDER_THREAD.is_alive():
                return
            runner = _load_overlay_runner()
            if runner is None:
                return
            stop_event = threading.Event()

            def _show_border():
                global _CONTROL_BORDER_STOP, _CONTROL_BORDER_THREAD, _CONTROL_BORDER_ACTIVE_CALLS
                try:
                    runner.show_smooth_smoky_aura(
                        duration_sec=None,
                        all_screens=True,
                        stop_event=stop_event,
                        control_border=True,
                    )
                except Exception:
                    pass
                finally:
                    with _CONTROL_BORDER_LOCK:
                        if _CONTROL_BORDER_STOP is stop_event:
                            if _CONTROL_BORDER_ACTIVE_CALLS == 0:
                                _CONTROL_BORDER_STOP = None
                                _CONTROL_BORDER_THREAD = None

            _CONTROL_BORDER_STOP = stop_event
            _CONTROL_BORDER_THREAD = threading.Thread(
                target=_show_border,
                name="ultron-computer-use-border",
                daemon=True,
            )
            _CONTROL_BORDER_THREAD.start()
            return

        _CONTROL_BORDER_ACTIVE_CALLS = max(0, _CONTROL_BORDER_ACTIVE_CALLS - 1)
        if _CONTROL_BORDER_ACTIVE_CALLS == 0 and _CONTROL_BORDER_THREAD is not None and _CONTROL_BORDER_THREAD.is_alive():
            timer = threading.Timer(max(0.0, float(release_delay)), _stop_computer_control_border)
            timer.daemon = True
            _CONTROL_BORDER_TIMER = timer
            timer.start()

def trigger_screen_aura(duration=3.0, hwnd=None, x=None, y=None, all_screens=False, label=""):
    """
    Dispara a aura roxa defumada.
    Por padrão, foca exclusivamente na tela onde a Sol vai interagir (preferência do usuário).
    """
    if getattr(sys, "frozen", False):
        return
    runner = _get_runner()
    if os.path.exists(runner):
        cmd = [sys.executable, runner, "--screen", str(duration)]
        if all_screens:
            cmd.append("--all")
        elif hwnd:
            cmd.extend(["--hwnd", str(hwnd)])
        elif x is not None and y is not None:
            cmd.extend(["--point", str(int(x)), str(int(y))])

        try:
            popen_kwargs = {
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.Popen(cmd, **popen_kwargs)
        except Exception:
            pass

def trigger_aura(x, y, w, h, duration=2.0, label=""):
    """Dispara a aura roxa defumada focada na tela do alvo."""
    trigger_screen_aura(duration=duration, x=x, y=y)

def trigger_click_pulse(x, y, duration=0.25):
    """Mostra um pulso roxo no ponto clicado."""
    trigger_screen_aura(duration=duration, x=x, y=y)
