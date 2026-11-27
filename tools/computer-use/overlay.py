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

def _get_runner():
    return os.path.join(os.path.dirname(__file__), "overlay_runner.py")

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
