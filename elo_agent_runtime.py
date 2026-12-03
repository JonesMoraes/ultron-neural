"""Persistent approval, deduplication, and control state for the 24-hour agent."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

from commercial_paths import get_data_dir

_LOCK = threading.RLock()
_INITIALIZED: set[str] = set()
_AUDIT_ZERO = "0" * 64
_DEFAULT_TTL = 24 * 60 * 60
_MAX_TTL = 7 * 24 * 60 * 60


class CheckpointError(ValueError):
    pass


class ExpiredCheckpoint(CheckpointError):
    pass


def _now() -> float:
    import time
    return time.time()


def _database_path() -> Path:
    path = get_data_dir() / "agent" / "agent.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    path = _database_path()
    key = str(path.resolve())
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    if key not in _INITIALIZED:
        with _LOCK:
            if key not in _INITIALIZED:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS checkpoints (
                        id TEXT PRIMARY KEY,
                        source TEXT NOT NULL,
                        event_id TEXT NOT NULL,
                        recipient TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at REAL NOT NULL,
                        expires_at REAL NOT NULL,
                        status TEXT NOT NULL,
                        approved_by TEXT,
                        started_at REAL,
                        finished_at REAL,
                        result TEXT,
                        error TEXT,
                        UNIQUE(source, event_id)
                    );
                    CREATE INDEX IF NOT EXISTS checkpoints_status_expiry
                        ON checkpoints(status, expires_at, created_at);
                    CREATE TABLE IF NOT EXISTS control (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        paused INTEGER NOT NULL DEFAULT 0,
                        reason TEXT NOT NULL DEFAULT '',
                        updated_at REAL NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS heartbeat (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        last_heartbeat REAL NOT NULL,
                        last_expired_count INTEGER NOT NULL DEFAULT 0
                    );
                    INSERT OR IGNORE INTO control(id, paused, reason, updated_at)
                        VALUES (1, 0, '', 0);
                    CREATE TABLE IF NOT EXISTS audit (
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp REAL NOT NULL,
                        action TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        detail_hash TEXT NOT NULL,
                        previous_hash TEXT NOT NULL,
                        entry_hash TEXT NOT NULL
                    );
                    """
                )
                _INITIALIZED.add(key)
    return conn


def _audit(conn: sqlite3.Connection, action: str, actor: str, subject: str, details: Any = None) -> None:
    last = conn.execute("SELECT entry_hash FROM audit ORDER BY sequence DESC LIMIT 1").fetchone()
    previous = last["entry_hash"] if last else _AUDIT_ZERO
    encoded = json.dumps(details if details is not None else {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    detail_hash = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    timestamp = _now()
    canonical = json.dumps(
        [timestamp, action, actor[:160], subject[:160], detail_hash, previous],
        ensure_ascii=False, separators=(",", ":"),
    )
    entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    conn.execute(
        "INSERT INTO audit(timestamp, action, actor, subject, detail_hash, previous_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (timestamp, action, actor[:160], subject[:160], detail_hash, previous, entry_hash),
    )


def _public(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def propose_reply(source: str, event_id: str, recipient: str, content: str, ttl_seconds: int = _DEFAULT_TTL) -> dict[str, Any]:
    source = str(source or "").strip().lower()
    event_id = str(event_id or "").strip()
    recipient = str(recipient or "").strip()
    content = str(content or "").strip()
    if source not in {"meta", "whatsapp", "telegram"}:
        raise CheckpointError("Canal de origem inválido.")
    if not event_id or len(event_id) > 300:
        raise CheckpointError("ID do evento ausente ou inválido.")
    if not recipient or len(recipient) > 300:
        raise CheckpointError("Destinatário ausente ou inválido.")
    if not content or len(content) > 12000:
        raise CheckpointError("Conteúdo vazio ou acima do limite de 12000 caracteres.")
    try:
        ttl = int(ttl_seconds)
    except (TypeError, ValueError) as exc:
        raise CheckpointError("Expiração inválida.") from exc
    if not 60 <= ttl <= _MAX_TTL:
        raise CheckpointError("A expiração deve ficar entre 60 segundos e 7 dias.")

    now = _now()
    checkpoint_id = uuid.uuid4().hex[:16]
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM checkpoints WHERE source=? AND event_id=?", (source, event_id)
        ).fetchone()
        if existing is not None:
            conn.commit()
            return _public(existing) or {}
        conn.execute(
            "INSERT INTO checkpoints(id, source, event_id, recipient, content, created_at, expires_at, status) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')",
            (checkpoint_id, source, event_id, recipient, content, now, now + ttl),
        )
        _audit(conn, "proposed", "system", checkpoint_id, {"source": source, "content_hash": hashlib.sha256(content.encode()).hexdigest()})
        row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (checkpoint_id,)).fetchone()
        conn.commit()
        return _public(row) or {}


def get_checkpoint(checkpoint_id: str) -> dict[str, Any] | None:
    with closing(_connect()) as conn:
        return _public(conn.execute("SELECT * FROM checkpoints WHERE id=?", (str(checkpoint_id),)).fetchone())


def list_checkpoints(statuses: tuple[str, ...] = ("pending", "approved"), limit: int = 50) -> list[dict[str, Any]]:
    clean_statuses = tuple(status for status in statuses if status in {"pending", "approved", "executing", "done", "dry_run", "failed", "rejected", "cancelled", "expired"})
    if not clean_statuses:
        return []
    placeholders = ",".join("?" for _ in clean_statuses)
    bounded_limit = max(1, min(int(limit), 200))
    with closing(_connect()) as conn:
        rows = conn.execute(
            f"SELECT * FROM checkpoints WHERE status IN ({placeholders}) ORDER BY created_at DESC LIMIT ?",
            (*clean_statuses, bounded_limit),
        ).fetchall()
        return [_public(row) or {} for row in rows]


def approve_checkpoint(checkpoint_id: str, approved_by: str) -> dict[str, Any]:
    ident = str(checkpoint_id or "").strip()
    actor = str(approved_by or "").strip()
    if not ident or not actor:
        raise CheckpointError("Checkpoint e aprovador são obrigatórios.")
    now = _now()
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        updated = conn.execute(
            "UPDATE checkpoints SET status='approved', approved_by=? WHERE id=? AND status='pending' AND expires_at > ?",
            (actor[:160], ident, now),
        ).rowcount
        if not updated:
            row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
            if row is None:
                conn.rollback()
                raise CheckpointError("Checkpoint não encontrado.")
            if row["status"] == "pending" and row["expires_at"] <= now:
                conn.execute("UPDATE checkpoints SET status='expired' WHERE id=? AND status='pending' AND expires_at <= ?", (ident, now))
                _audit(conn, "expired", actor, ident)
                conn.commit()
                raise ExpiredCheckpoint("Este checkpoint expirou e não pode ser aprovado.")
            conn.rollback()
            raise CheckpointError("Checkpoint não está pendente de aprovação.")
        _audit(conn, "approved", actor, ident)
        row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
        conn.commit()
        return _public(row) or {}


def reject_checkpoint(checkpoint_id: str, rejected_by: str) -> dict[str, Any]:
    ident = str(checkpoint_id or "").strip()
    actor = str(rejected_by or "").strip()
    now = _now()
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        changed = conn.execute(
            "UPDATE checkpoints SET status='rejected', finished_at=? WHERE id=? AND status='pending' AND expires_at > ?",
            (now, ident, now),
        ).rowcount
        if not changed:
            row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
            if row is None:
                conn.rollback()
                raise CheckpointError("Checkpoint não encontrado.")
            if row["status"] == "pending" and row["expires_at"] <= now:
                conn.execute("UPDATE checkpoints SET status='expired' WHERE id=? AND status='pending' AND expires_at <= ?", (ident, now))
                _audit(conn, "expired", actor, ident)
                conn.commit()
                raise ExpiredCheckpoint("Este checkpoint expirou.")
            conn.rollback()
            raise CheckpointError("Checkpoint não está pendente de decisão.")
        _audit(conn, "rejected", actor, ident)
        row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
        conn.commit()
        return _public(row) or {}


def cancel_checkpoint(checkpoint_id: str, cancelled_by: str) -> dict[str, Any]:
    ident = str(checkpoint_id or "").strip()
    actor = str(cancelled_by or "").strip()
    now = _now()
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        changed = conn.execute(
            "UPDATE checkpoints SET status='cancelled', finished_at=? WHERE id=? AND status IN ('pending','approved') AND expires_at > ?",
            (now, ident, now),
        ).rowcount
        if not changed:
            row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
            conn.rollback()
            if row is None:
                raise CheckpointError("Checkpoint não encontrado.")
            if row["status"] in {"pending", "approved"} and row["expires_at"] <= now:
                raise ExpiredCheckpoint("Este checkpoint expirou.")
            raise CheckpointError("Checkpoint não pode ser cancelado neste estado.")
        _audit(conn, "cancelled", actor, ident)
        row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
        conn.commit()
        return _public(row) or {}


def claim_approved(checkpoint_id: str | None = None) -> dict[str, Any] | None:
    now = _now()
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        control = conn.execute("SELECT paused FROM control WHERE id=1").fetchone()
        if control and control["paused"]:
            conn.commit()
            return None
        expired_rows = conn.execute("SELECT id FROM checkpoints WHERE status IN ('pending','approved') AND expires_at <= ?", (now,)).fetchall()
        conn.execute("UPDATE checkpoints SET status='expired' WHERE status IN ('pending','approved') AND expires_at <= ?", (now,))
        for expired_row in expired_rows:
            _audit(conn, "expired", "system", expired_row["id"])
        if checkpoint_id:
            row = conn.execute("SELECT * FROM checkpoints WHERE id=? AND status='approved' AND expires_at > ?", (checkpoint_id, now)).fetchone()
        else:
            row = conn.execute("SELECT * FROM checkpoints WHERE status='approved' AND expires_at > ? ORDER BY created_at LIMIT 1", (now,)).fetchone()
        if row is None:
            conn.commit()
            return None
        ident = row["id"]
        if _dry_run_enabled():
            result = "ELO_DRY_RUN: nenhuma mensagem foi enviada."
            conn.execute("UPDATE checkpoints SET status='dry_run', finished_at=?, result=? WHERE id=? AND status='approved' AND expires_at > ?", (now, result, ident, now))
            _audit(conn, "dry_run", "system", ident, {"content_hash": hashlib.sha256(row["content"].encode()).hexdigest()})
            result_row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
            conn.commit()
            return _public(result_row)
        changed = conn.execute("UPDATE checkpoints SET status='executing', started_at=? WHERE id=? AND status='approved' AND expires_at > ?", (now, ident, now)).rowcount
        if not changed:
            conn.commit()
            return None
        _audit(conn, "execution_claimed", row["approved_by"] or "system", ident)
        result_row = conn.execute("SELECT * FROM checkpoints WHERE id=?", (ident,)).fetchone()
        conn.commit()
        return _public(result_row)


def finish_checkpoint(checkpoint_id: str, success: bool, result: str = "", error: str = "") -> bool:
    ident = str(checkpoint_id or "").strip()
    now = _now()
    status = "done" if success else "failed"
    clean_result = str(result or "")[:2000]
    clean_error = str(error or "")[:1000]
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        changed = conn.execute(
            "UPDATE checkpoints SET status=?, finished_at=?, result=?, error=? WHERE id=? AND status='executing'",
            (status, now, clean_result, clean_error, ident),
        ).rowcount
        if changed:
            _audit(conn, status, "system", ident, {"result_hash": hashlib.sha256((clean_result or clean_error).encode()).hexdigest()})
        conn.commit()
        return bool(changed)


def expire_checkpoints() -> int:
    now = _now()
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT id FROM checkpoints WHERE status IN ('pending','approved') AND expires_at <= ?", (now,)).fetchall()
        conn.execute("UPDATE checkpoints SET status='expired' WHERE status IN ('pending','approved') AND expires_at <= ?", (now,))
        for row in rows:
            _audit(conn, "expired", "system", row["id"])
        conn.commit()
        return len(rows)


def recover_interrupted() -> int:
    """Mark previously executing work failed after a process restart; never replay side effects."""
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute("SELECT id FROM checkpoints WHERE status='executing'").fetchall()
        now = _now()
        conn.execute("UPDATE checkpoints SET status='failed', finished_at=?, error='Processo reiniciado durante a execução; ação não repetida.' WHERE status='executing'", (now,))
        for row in rows:
            _audit(conn, "interrupted", "system", row["id"])
        conn.commit()
        return len(rows)


def pause(actor: str, reason: str = "") -> None:
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE control SET paused=1, reason=?, updated_at=? WHERE id=1", (str(reason or "")[:300], _now()))
        _audit(conn, "paused", str(actor), "agent", {"reason_hash": hashlib.sha256(str(reason or "").encode()).hexdigest()})
        conn.commit()


def resume(actor: str) -> None:
    with closing(_connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE control SET paused=0, reason='', updated_at=? WHERE id=1", (_now(),))
        _audit(conn, "resumed", str(actor), "agent")
        conn.commit()


def status() -> dict[str, Any]:
    with closing(_connect()) as conn:
        control = conn.execute("SELECT paused, reason, updated_at FROM control WHERE id=1").fetchone()
        counts = {row["status"]: row["count"] for row in conn.execute("SELECT status, COUNT(*) AS count FROM checkpoints GROUP BY status")}
        return {"paused": bool(control["paused"]), "reason": control["reason"], "updated_at": control["updated_at"], "dry_run": _dry_run_enabled(), "checkpoints": counts}


def record_heartbeat(expired_count: int = 0) -> float:
    now = _now()
    with closing(_connect()) as conn:
        conn.execute(
            "INSERT INTO heartbeat(id, last_heartbeat, last_expired_count) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_heartbeat=excluded.last_heartbeat, last_expired_count=excluded.last_expired_count",
            (now, max(0, int(expired_count))),
        )
        return now


def heartbeat_status() -> dict[str, Any]:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT last_heartbeat, last_expired_count FROM heartbeat WHERE id=1").fetchone()
        if row is None:
            return {"last_heartbeat": None, "last_expired_count": 0}
        return {"last_heartbeat": row["last_heartbeat"], "last_expired_count": row["last_expired_count"]}


def _dry_run_enabled() -> bool:
    return str(os.environ.get("ELO_DRY_RUN", "")).strip().lower() in {"1", "true", "yes", "on"}


def read_audit_log() -> list[dict[str, Any]]:
    with closing(_connect()) as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM audit ORDER BY sequence")]


def verify_audit_log() -> bool:
    previous = _AUDIT_ZERO
    for entry in read_audit_log():
        canonical = json.dumps(
            [entry["timestamp"], entry["action"], entry["actor"], entry["subject"], entry["detail_hash"], previous],
            ensure_ascii=False, separators=(",", ":"),
        )
        calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if entry["previous_hash"] != previous or entry["entry_hash"] != calculated:
            return False
        previous = calculated
    return True


def reset_for_testing() -> None:
    """Clear module connection cache and local test database under ELO_DATA_DIR."""
    path = _database_path()
    key = str(path.resolve())
    with _LOCK:
        _INITIALIZED.discard(key)
        for suffix in ("", "-wal", "-shm"):
            Path(str(path) + suffix).unlink(missing_ok=True)
