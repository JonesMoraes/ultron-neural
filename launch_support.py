"""Read-only startup diagnostics; no provider calls, user config or process killing."""
import importlib.util
import http.client
import json
from pathlib import Path
import socket
import time

DEPENDENCIES = ('google.genai', 'websockets', 'psutil', 'requests', 'PIL',
                'duckduckgo_search', 'fitz', 'pypdf', 'docx', 'openpyxl',
                'mcp', 'certifi')


def dependency_problems():
    missing = []
    for name in DEPENDENCIES:
        try:
            if name == 'duckduckgo_search':
                if importlib.util.find_spec('duckduckgo_search') is None and importlib.util.find_spec('ddgs') is None:
                    missing.append('duckduckgo_search/ddgs')
                continue
            if importlib.util.find_spec(name) is None:
                missing.append(name)
        except (ImportError, ValueError, AttributeError):
            missing.append(name)
    if not missing:
        return []
    return ['Dependências ausentes: ' + ', '.join(missing) +
            '. Execute python -m pip install -r requirements-lock-windows.txt no ambiente do kit.']


def preflight(root: Path, ports, *, check_dependencies=True):
    problems = []
    if not (root / 'frontend' / 'dist' / 'index.html').is_file():
        problems.append('Interface não compilada. Na pasta frontend execute npm ci e npm run build.')
    if check_dependencies:
        problems.extend(dependency_problems())
    if any(type(port) is not int or not 0 <= port <= 65535 for port in ports):
        return problems + ['Porta inválida; use números entre 1 e 65535.']
    nonzero = [port for port in ports if port]
    if len(nonzero) != len(set(nonzero)):
        return problems + ['As portas HTTP, eventos e Live precisam ser diferentes.']
    # Hold all sockets until the complete check finishes, then release them.
    # This detects existing conflicts, not an atomic reservation for ws_server.
    held = []
    try:
        for port in ports:
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            held.append(listener)
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                listener.bind(('127.0.0.1', port))
            except OSError:
                problems.append(f'Porta {port} ocupada ou indisponível. Feche apenas sua outra instância ou escolha outra porta; nenhum processo foi encerrado.')
    finally:
        for listener in held:
            listener.close()
    return problems


def _ports_are_listening(ports) -> bool:
    """Confirm that every local service owns a LISTEN socket without connecting to it."""
    try:
        import psutil
        listening = {
            connection.laddr.port
            for connection in psutil.net_connections(kind="tcp")
            if connection.status == "LISTEN" and connection.laddr
        }
    except (ImportError, OSError, PermissionError):
        return False
    return all(port in listening for port in ports)


def wait_ready(ports, *, timeout=8, http_port=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            for port in ports:
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=0.3)
                try:
                    # No Origin/upgrade: WS must reject BEFORE its Live handler,
                    # so readiness never opens a Google session or requests audio.
                    connection.request('GET', '/api/status' if port == http_port else '/')
                    response = connection.getresponse()
                    body = response.read(8192)
                    if port == http_port:
                        status = json.loads(body)
                        if response.status != 200 or not isinstance(status, dict) or 'state' not in status:
                            raise ValueError()
                    elif response.status != 403:
                        raise ValueError()
                finally:
                    connection.close()
            return True
        except PermissionError as exc:
            # Some Windows security policies deny loopback probes with 10013 even
            # though the server sockets are healthy and already in LISTEN state.
            if (getattr(exc, "winerror", None) == 10013 and len(tuple(ports)) >= 3
                    and _ports_are_listening(ports)):
                return True
            time.sleep(0.05)
        except (OSError, ValueError, http.client.HTTPException):
            time.sleep(0.05)
    return False
