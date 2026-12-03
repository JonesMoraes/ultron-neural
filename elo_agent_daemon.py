"""Standalone maintenance daemon for the ULTRON 24-hour agent runtime."""
from __future__ import annotations

import contextlib
import logging
import os
import signal
import threading
from pathlib import Path
from typing import Iterator

from commercial_paths import get_data_dir

logger = logging.getLogger("elo_agent_daemon")
_DEFAULT_INTERVAL = 30
_service_lock = threading.RLock()
_service_thread: threading.Thread | None = None
_service_stop: threading.Event | None = None


@contextlib.contextmanager
def _process_lock() -> Iterator[bool]:
    """Hold a portable OS file lock so only one maintenance daemon can run."""
    lock_path = get_data_dir() / "agent" / "daemon.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    acquired = False
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                acquired = True
            except OSError:
                acquired = False
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                acquired = False
        yield acquired
    finally:
        if acquired:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def run_once() -> dict[str, int | float]:
    """Expire stale approvals and record one liveness heartbeat."""
    import elo_agent_runtime
    expired = elo_agent_runtime.expire_checkpoints()
    timestamp = elo_agent_runtime.record_heartbeat(expired)
    return {"expired": expired, "last_heartbeat": timestamp}


def run_forever(stop_event: threading.Event | None = None, interval: int = _DEFAULT_INTERVAL) -> None:
    import elo_agent_runtime
    stop = stop_event or threading.Event()
    elo_agent_runtime.recover_interrupted()
    wait_seconds = max(5, min(int(interval), 3600))
    while not stop.is_set():
        try:
            run_once()
        except Exception:
            logger.exception("Falha ao atualizar o heartbeat do agente.")
        stop.wait(wait_seconds)


def run_service(stop_event: threading.Event | None = None) -> None:
    """Run maintenance and persisted scheduled jobs in a standalone process."""
    import elo_cron
    scheduler_started = False
    try:
        scheduler_started = elo_cron.start_scheduler()
    except Exception as exc:
        logger.warning("Scheduler de tarefas indisponível (%s).", type(exc).__name__)
    try:
        run_forever(stop_event)
    finally:
        if scheduler_started:
            elo_cron.stop_scheduler()


def start_service() -> bool:
    """Start the maintenance loop as a managed in-process background service."""
    global _service_thread, _service_stop
    with _service_lock:
        if _service_thread and _service_thread.is_alive():
            return True
        stop = threading.Event()
        lock_context = _process_lock()
        if not lock_context.__enter__():
            lock_context.__exit__(None, None, None)
            return False

        def runner() -> None:
            try:
                run_forever(stop)
            except Exception:
                logger.exception("Daemon ULTRON 24h terminou com erro.")
            finally:
                lock_context.__exit__(None, None, None)

        _service_stop = stop
        _service_thread = threading.Thread(target=runner, name="agent-24h-maintenance", daemon=True)
        try:
            _service_thread.start()
        except Exception:
            lock_context.__exit__(None, None, None)
            _service_thread = None
            _service_stop = None
            raise
        return True


def stop_service(timeout: float = 5.0) -> bool:
    """Request graceful shutdown and wait for the maintenance loop."""
    global _service_thread, _service_stop
    with _service_lock:
        thread, stop = _service_thread, _service_stop
        if stop:
            stop.set()
    if thread and thread is not threading.current_thread():
        thread.join(max(0.0, min(float(timeout), 15.0)))
    with _service_lock:
        stopped = not thread or not thread.is_alive()
        if stopped and thread is _service_thread:
            _service_thread = None
            _service_stop = None
        return stopped


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    stop = threading.Event()
    with _process_lock() as acquired:
        if not acquired:
            logger.error("Já existe outra instância do daemon ULTRON 24h.")
            return 2

        def request_stop(_signum: int, _frame: object) -> None:
            stop.set()

        for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            signum = getattr(signal, name, None)
            if signum is not None:
                signal.signal(signum, request_stop)
        logger.info("Daemon ULTRON 24h iniciado (intervalo=%ss).", _DEFAULT_INTERVAL)
        run_service(stop)
    logger.info("Daemon ULTRON 24h encerrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
