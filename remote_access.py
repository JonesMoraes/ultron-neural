"""Own the protected Cloudflare tunnel and its loopback-only gateway."""
import atexit
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,100}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", re.ASCII)
QUICK_URL = re.compile(r"https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.trycloudflare\.com\b")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_cloudflared():
    executable = shutil.which("cloudflared")
    if executable:
        return executable
    app = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    bundled = app / "mcp-bundle/cloudflared/cloudflared.exe"
    if bundled.is_file():
        return str(bundled)
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            candidate = Path(os.environ[variable]) / "cloudflared/cloudflared.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def find_tailscale():
    executable = shutil.which("tailscale")
    if executable:
        return executable
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(variable):
            candidate = Path(os.environ[variable]) / "Tailscale/tailscale.exe"
            if candidate.is_file():
                return str(candidate)
    return None


class RemoteAccess:
    def __init__(self):
        self.lock = threading.Lock()
        self.tunnel = None
        self.gateway = None
        self.funnel_started = False
        self.revision = 0
        self.status = {"ok": True, "state": "idle"}

    def dispatch(self, body, ports):
        action = body.get("action")
        with self.lock:
            if action == "stop":
                self._stop()
                return self.status.copy()
            if action == "status":
                if self.status["state"] == "ready":
                    tunnel_ok = self.tunnel is None or self.tunnel.poll() is None
                    gateway_ok = self.gateway is not None and self.gateway.poll() is None
                    if not tunnel_ok or not gateway_ok:
                        self._stop()
                        self.status = {"ok": True, "state": "error", "error": "O túnel foi encerrado."}
                return self.status.copy()
            if action != "start":
                return {"ok": False, "error": "Ação de acesso remoto inválida."}
            provider = body.get("provider", "cloudflare")
            if provider not in ("funnel", "cloudflare"):
                return {"ok": False, "error": "Provedor de acesso remoto inválido."}
            email = body.get("email")
            if provider == "cloudflare":
                if not isinstance(email, str) or len(email) > 254 or not EMAIL.fullmatch(email.strip()):
                    return {"ok": False, "error": "Informe um único endereço de e-mail válido."}
                email = email.strip()
            else:
                email = None
            if self.status["state"] in ("starting", "ready"):
                return {"ok": False, "error": "Revogue o acesso atual antes de gerar outro convite."}
            self.revision += 1
            self.status = {"ok": True, "state": "starting"}
            threading.Thread(target=self._run, args=(self.revision, provider, email, ports), daemon=True).start()
            return self.status.copy()

    def _stop(self):
        self.revision += 1
        for process in (self.tunnel, self.gateway):
            if process and process.poll() is None:
                try:
                    process.terminate()
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                except OSError:
                    pass
        self.tunnel = self.gateway = None
        if self.funnel_started:
            self.funnel_started = False
            self._stop_funnel()
        self.status = {"ok": True, "state": "idle"}

    def close(self):
        with self.lock:
            self._stop()

    def _wait_until_public(self, origin, revision):
        """Wait until Cloudflare DNS and the protected edge answer requests."""
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            with self.lock:
                if revision != self.revision:
                    return
                if self.tunnel and self.tunnel.poll() is not None:
                    raise ValueError("O túnel foi encerrado antes de ficar disponível.")
            try:
                with urlopen(origin + "/", timeout=4) as response:
                    if response.status < 500:
                        return
            except HTTPError as error:
                # 401/403 is expected here: it proves the protected edge is online.
                if error.code < 500:
                    return
            except (URLError, TimeoutError, OSError):
                time.sleep(.75)
        raise ValueError("O endereço do túnel ainda não está disponível. Tente novamente.")

    def _start_funnel(self, revision):
        executable = find_tailscale()
        if not executable:
            raise ValueError("Instale o Tailscale para usar o acesso remoto gratuito (https://tailscale.com/download).")
        with self.lock:
            if revision != self.revision:
                return None
            try:
                result = subprocess.run(
                    [executable, "funnel", "--bg", "13028"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=30, creationflags=FLAGS,
                )
            except subprocess.TimeoutExpired as error:
                raise ValueError("O Tailscale não respondeu. Tente novamente.") from error
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "").strip()
                raise ValueError("Não foi possível ativar o Tailscale Funnel. " + detail[:240])
            self.funnel_started = True
        status = subprocess.run(
            [executable, "status", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=20, creationflags=FLAGS,
        )
        if status.returncode != 0 or not status.stdout.strip():
            raise ValueError("Não foi possível obter o endereço do Tailscale.")
        try:
            data = json.loads(status.stdout)
        except (ValueError, json.JSONDecodeError):
            raise ValueError("Resposta inválida do Tailscale.")
        dns_name = str((data.get("Self") or {}).get("DNSName") or "").strip().rstrip(".")
        if not dns_name:
            raise ValueError("Ative o MagicDNS e os certificados HTTPS no Tailscale.")
        origin = "https://" + dns_name
        return origin

    def _stop_funnel(self):
        executable = find_tailscale()
        if not executable:
            return
        try:
            subprocess.run([executable, "funnel", "--https=443", "off"], capture_output=True,
                           timeout=15, creationflags=FLAGS)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def _run(self, revision, provider, email, ports):
        tunnel = None
        origin = None
        try:
            root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
            app = Path(sys.executable).parent if getattr(sys, "frozen", False) else root
            bundled_node = app / "mcp-bundle/node/node.exe"
            node = str(bundled_node) if bundled_node.is_file() else shutil.which("node")
            entry = root / "tools/remote-access/ultron-remote.mjs"
            if not node or not entry.is_file():
                raise ValueError("O Node.js ou o serviço de acesso remoto está ausente.")

            if provider == "cloudflare":
                executable = find_cloudflared()
                if not executable:
                    raise ValueError("Instale o cloudflared para gerar o QR Code.")
                with self.lock:
                    if revision != self.revision:
                        return
                    tunnel = self.tunnel = subprocess.Popen(
                        [executable, "tunnel", "--url", "http://127.0.0.1:13028", "--allowed-mail", email],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                        errors="replace", creationflags=FLAGS,
                    )

                links = Queue(maxsize=1)

                def read_output():
                    with tunnel.stdout:
                        for line in tunnel.stdout:
                            match = QUICK_URL.search(line)
                            if match and links.empty():
                                links.put_nowait(match.group())

                threading.Thread(target=read_output, daemon=True).start()
                try:
                    origin = links.get(timeout=30)
                except Empty:
                    raise ValueError("A Cloudflare não retornou um endereço para o túnel protegido.") from None
            else:
                origin = self._start_funnel(revision)
                if origin is None:
                    return

            http, events, live = ports
            env = {**os.environ, "ULTRON_REMOTE_ORIGIN": origin, "ULTRON_REMOTE_HTTP_PORT": str(http),
                   "ULTRON_REMOTE_EVENTS_PORT": str(events), "ULTRON_REMOTE_LIVE_PORT": str(live),
                   "ULTRON_REMOTE_SESSION_DAYS": "30"}
            if not getattr(sys, "frozen", False):
                executable = Path(sys.executable)
                env["ULTRON_REMOTE_PYTHON"] = str(executable.with_name("python.exe") if executable.name.lower() == "pythonw.exe" else executable)
            with self.lock:
                if revision != self.revision:
                    return
                gateway = self.gateway = subprocess.Popen([node, str(entry)], cwd=root, env=env,
                                                           creationflags=FLAGS, stdout=subprocess.DEVNULL,
                                                           stderr=subprocess.DEVNULL)
            for _ in range(20):
                try:
                    with socket.create_connection(("127.0.0.1", 13027), timeout=.2):
                        break
                except OSError:
                    time.sleep(.15)
            else:
                raise ValueError("O serviço local de acesso remoto não respondeu.")
            self._wait_until_public(origin, revision)
            with self.lock:
                if revision == self.revision:
                    if (tunnel is not None and tunnel.poll() is not None) or gateway.poll() is not None:
                        raise ValueError("O túnel ou o serviço local não iniciou.")
                    self.status = {"ok": True, "state": "ready", "origin": origin, "provider": provider}
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            with self.lock:
                if revision == self.revision:
                    self._stop()
                    message = str(error) if isinstance(error, ValueError) else "Não foi possível iniciar o acesso remoto."
                    self.status = {"ok": True, "state": "error", "error": message}


remote_access = RemoteAccess()
atexit.register(remote_access.close)

