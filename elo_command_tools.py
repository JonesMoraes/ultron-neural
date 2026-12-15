"""Execução de comandos e scripts com os limites e verificações do ULTRON."""

import contextlib
import ctypes
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Optional
import uuid


def _subprocess_no_window_kwargs() -> dict[str, Any]:
    """Suprime janela preta do console ao iniciar subprocessos auxiliares no Windows GUI."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_windows_system_exe(relative_under_system32: str, fallback_name: str) -> str:
    """Localiza utilitários nativos do Windows mesmo sem PATH completo."""
    if os.name == "nt":
        sys_root = Path(os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR") or r"C:\Windows")
        cand = sys_root / "System32" / relative_under_system32
        if cand.is_file():
            return str(cand)
    return shutil.which(fallback_name) or fallback_name


def _kill_process_tree(pid: int) -> None:
    """Encerra o processo e todos os filhos herdeiros para não travar pipes no Windows."""
    if not pid:
        return
    if os.name == "nt":
        try:
            taskkill_exe = _resolve_windows_system_exe("taskkill.exe", "taskkill.exe")
            subprocess.run(
                [taskkill_exe, "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                **_subprocess_no_window_kwargs(),
            )
            return
        except Exception:
            pass
    try:
        os.kill(pid, 9)
    except Exception:
        pass


def _run_powershell_impl(command: str, timeout_seconds: int = 60) -> str:
    if not command or not command.strip():
        return "Erro: Comando vazio fornecido."
    import elo_file_guard
    blocked = elo_file_guard.inspect_shell_command(command)
    if blocked:
        return f"Erro de segurança: {blocked}"

    try:
        bounded_timeout = max(1, min(int(timeout_seconds or 60), 90))
    except (TypeError, ValueError):
        bounded_timeout = 60

    out_fp = None
    err_fp = None
    proc = None
    try:
        ps_exe = _resolve_windows_system_exe(r"WindowsPowerShell\v1.0\powershell.exe", "powershell.exe")
        out_fp = tempfile.TemporaryFile(mode="w+b")
        err_fp = tempfile.TemporaryFile(mode="w+b")
        proc = subprocess.Popen(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            stdin=subprocess.DEVNULL,
            stdout=out_fp,
            stderr=err_fp,
            **_subprocess_no_window_kwargs(),
        )
        watchdog_tid = None
        try:
            import elo_process_watchdog
            watchdog_tid = elo_process_watchdog.register_task(
                name=command[:40],
                command=command,
                pid=proc.pid,
                stall_timeout_seconds=bounded_timeout,
            )
        except Exception:
            pass
        try:
            returncode = proc.wait(timeout=bounded_timeout)
        except subprocess.TimeoutExpired:
            if watchdog_tid:
                try:
                    import elo_process_watchdog
                    elo_process_watchdog.mark_task_completed(
                        watchdog_tid,
                        exit_code=-1,
                        final_output=f"Timeout {bounded_timeout}s atingido",
                    )
                except Exception:
                    pass
            _kill_process_tree(proc.pid)
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
            return (
                f"Erro: O comando atingiu o tempo limite de {bounded_timeout}s e foi interrompido. "
                "Evite usar Start-Process -Wait ou aplicativos gráficos bloqueantes no terminal."
            )

        out_fp.seek(0)
        err_fp.seek(0)
        stdout = out_fp.read().decode("utf-8", errors="replace").strip()
        stderr = err_fp.read().decode("utf-8", errors="replace").strip()
        parts: list[str] = []
        if stdout:
            parts.append(stdout)
        if stderr:
            parts.append(f"[stderr]:\n{stderr}")
        if not parts:
            parts.append("Comando executado com sucesso (sem saída de texto).")
        parts.append(f"[Código de retorno: {returncode}]")
        if watchdog_tid:
            try:
                import elo_process_watchdog
                elo_process_watchdog.mark_task_completed(
                    watchdog_tid,
                    exit_code=returncode,
                    final_output=stdout or stderr,
                )
            except Exception:
                pass
        return "\n".join(parts)
    except Exception as exc:
        return f"Erro ao executar comando no sistema: {exc}"
    finally:
        for fp in (out_fp, err_fp):
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass


def _find_external_python_executable() -> Optional[str]:
    """Localiza um interpretador Python externo no sistema sem jamais apontar para o executável congelado ULTRON.exe."""
    try:
        current_exe = Path(sys.executable).resolve()
    except Exception:
        current_exe = None

    for name in ("python", "python3", "py"):
        candidate = shutil.which(name)
        if not candidate:
            continue
        if "WindowsApps" in candidate and os.name == "nt":
            try:
                if Path(candidate).stat().st_size == 0:
                    continue
            except Exception:
                continue
        try:
            resolved = Path(candidate).resolve()
        except Exception:
            continue
        if current_exe is not None and resolved == current_exe:
            continue
        if resolved.is_file():
            return str(resolved)
    return None


def run_embedded_python(clean_code: str, timeout_seconds: int, lock) -> str:
    """Fallback seguro para executável autônomo quando não há Python externo instalado no PC."""
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    rc_holder = {"code": 0}
    exc_holder: dict[str, str] = {}

    def _exec_worker() -> None:
        acquired = lock.acquire(timeout=2.0)
        if not acquired:
            rc_holder["code"] = 1
            exc_holder["tb"] = "Outro script Python já está em execução no momento."
            return
        try:
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                try:
                    compiled = compile(clean_code, "<elo_python>", "exec")
                    exec(compiled, {"__name__": "__main__", "__builtins__": __builtins__})
                except SystemExit as sysex:
                    if isinstance(sysex.code, int):
                        rc_holder["code"] = sysex.code
                    elif sysex.code is None:
                        rc_holder["code"] = 0
                    else:
                        rc_holder["code"] = 1
                        print(sysex.code, file=sys.stderr)
                except KeyboardInterrupt:
                    rc_holder["code"] = 1
                except Exception:
                    import traceback
                    rc_holder["code"] = 1
                    exc_holder["tb"] = traceback.format_exc()
        finally:
            if acquired:
                try:
                    lock.release()
                except RuntimeError:
                    pass

    t_start = time.perf_counter()
    worker = threading.Thread(target=_exec_worker, daemon=True, name="elo-python-runner")
    worker.start()
    worker.join(timeout=max(1, int(timeout_seconds)))
    if worker.is_alive():
        # Interrompe código Python puro; chamadas nativas bloqueantes só recebem a exceção ao retornar.
        for _ in range(3):
            if worker.ident:
                ctypes.pythonapi.PyThreadState_SetAsyncExc(
                    ctypes.c_ulong(worker.ident), ctypes.py_object(KeyboardInterrupt))
            worker.join(timeout=0.5)
            if not worker.is_alive():
                return f"Erro: O script Python atingiu o tempo limite de {timeout_seconds}s e foi interrompido."
        return (f"Erro: O script Python excedeu {timeout_seconds}s e AINDA está em execução "
                "(operação bloqueante). Reinicie o ULTRON para encerrá-lo.")

    elapsed = round(time.perf_counter() - t_start, 3)
    stdout = out_buf.getvalue().strip()
    stderr = (err_buf.getvalue() + ("\n" + exc_holder.get("tb", ""))).strip()
    parts: list[str] = []
    if stdout:
        parts.append(f"=== SAÍDA (STDOUT) ===\n{stdout}")
    if stderr:
        parts.append(f"=== ERRO (STDERR) ===\n{stderr}")
    if not parts:
        parts.append("Código Python executado com sucesso (sem saída de texto).")
    parts.append(f"[Status: Código {rc_holder['code']} em {elapsed}s (runtime embarcado)]")
    return "\n\n".join(parts)


def run_python_code(
    code: str, timeout_seconds: int=60, *,
    desktop: Path, run_embedded: Callable,
) -> str:
    if not code or not code.strip():
        return "Erro: Nenhum código Python fornecido."

    clean_code = code.strip()
    import elo_file_guard
    blocked = elo_file_guard.inspect_python_code(clean_code)
    if blocked:
        return f"Erro de segurança: {blocked}"
    if getattr(sys, "frozen", False):
        py_exe = _find_external_python_executable()
        if not py_exe:
            return run_embedded(clean_code, timeout_seconds)
    else:
        py_exe = sys.executable

    script_id = uuid.uuid4().hex[:8]
    temp_dir = Path(tempfile.gettempdir())
    script_path = temp_dir / f"elo_runner_{script_id}.py"

    try:
        script_path.write_text(clean_code, encoding="utf-8")
    except Exception as exc:
        return f"Erro ao preparar script temporário: {exc}"

    t_start = time.perf_counter()
    try:
        proc = subprocess.run(
            [py_exe, str(script_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            cwd=str(desktop),
            **_subprocess_no_window_kwargs(),
        )
        elapsed = round(time.perf_counter() - t_start, 3)
        stdout = proc.stdout.strip()
        stderr = proc.stderr.strip()
        parts: list[str] = []
        if stdout:
            parts.append(f"=== SAÍDA (STDOUT) ===\n{stdout}")
        if stderr:
            parts.append(f"=== ERRO (STDERR) ===\n{stderr}")
        if not parts:
            parts.append("Código Python executado com sucesso (sem saída de texto).")
        parts.append(f"[Status: Código {proc.returncode} em {elapsed}s]")
        return "\n\n".join(parts)
    except subprocess.TimeoutExpired:
        return f"Erro: O script Python atingiu o tempo limite de {timeout_seconds}s e foi interrompido."
    except Exception as exc:
        return f"Erro ao executar código Python: {exc}"
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except Exception:
            pass
