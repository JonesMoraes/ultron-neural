"""Estado das conexões do HUD e Live, sem dependência do servidor HTTP."""

import time


class ClientSessions:
    """O servidor protege as transições com o mesmo lock usado pelo estado do HUD."""

    def __init__(self) -> None:
        self.clients: set = set()
        self.personas: dict = {}
        self.active_persona = "elo"
        self.reset_lifecycle()

    def reset_lifecycle(self) -> None:
        self.live_count = 0
        self.last_disconnect = 0.0
        self.closed_beacon = 0.0

    def has_clients(self) -> bool:
        return bool(self.clients) or self.live_count > 0

    def connect_hud(self, ws, persona: str) -> None:
        self.clients.add(ws)
        self.personas[ws] = persona
        self.active_persona = persona
        self.closed_beacon = self.last_disconnect = 0.0

    def disconnect_hud(self, ws) -> None:
        self.clients.discard(ws)
        self.personas.pop(ws, None)
        self._record_last_disconnect()

    def connect_live(self) -> None:
        self.live_count += 1
        self.closed_beacon = self.last_disconnect = 0.0

    def disconnect_live(self) -> None:
        self.live_count = max(0, self.live_count - 1)
        self._record_last_disconnect()

    def _record_last_disconnect(self) -> None:
        if not self.has_clients():
            self.last_disconnect = time.monotonic()

    def record_closed(self) -> None:
        self.closed_beacon = time.monotonic()

    def should_shutdown(self, grace_seconds: float) -> bool:
        if self.has_clients():
            return False
        now = time.monotonic()
        return (
            self.closed_beacon > 0 and now - self.closed_beacon >= grace_seconds
        ) or (
            self.last_disconnect > 0 and now - self.last_disconnect >= max(grace_seconds, 5.0)
        )


class LiveTurnLatency:
    """Track the last input and first audio in one Live session, without storing content."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.source = ""
        self.started = None
        self.first_audio = None

    def mark_input(self, source: str):
        if self.first_audio is None:
            self.source = source
            self.started = time.monotonic()

    def mark_audio(self):
        if self.first_audio is None:
            self.first_audio = time.monotonic()

    def finish(self) -> tuple[str, float]:
        source = self.source
        elapsed = 0.0
        if self.started is not None and self.first_audio is not None:
            elapsed = (self.first_audio - self.started) * 1000
        self.reset()
        return source, elapsed


class PendingPersonaSwitch:
    """Uma solicitação por sessão, consumida no fim do turno, interrupção ou timeout."""

    def __init__(self) -> None:
        self.target: str | None = None
        self.requested_at = 0.0

    def request(self, target: str) -> None:
        self.target = target
        self.requested_at = time.monotonic()

    def take(self, *, only_if_expired: bool = False) -> str | None:
        if only_if_expired and self.target and time.monotonic() - self.requested_at <= 8.0:
            return None
        target = self.target
        self.target = None
        return target
