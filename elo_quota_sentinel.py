"""
ULTRON Quota Sentinel (Sentinela de Limites e Cotas de IA).
Rastreia consumo de requisições por minuto (RPM), tokens por minuto (TPM),
consumo acumulado diário e estado de saúde para prevenir erros 429 (Resource Exhausted).
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import deque
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from commercial_paths import get_data_dir

logger = logging.getLogger("elo_quota_sentinel")

_lock = threading.RLock()

# Estrutura rolante em memória para cálculo de RPM / TPM (janela de até 5 minutos)
_rolling_history: deque[Dict[str, Any]] = deque()

# Cache diário em memória
_daily_cache: Dict[str, Any] = {}
_last_loaded_date: str = ""

# Limites de referência padrão da Google Gemini API (Tier Padrão / Pay-As-You-Go / Free)
DEFAULT_RPM_LIMIT = 15  # Limite conservador gratuito para alertar o usuário com segurança
DEFAULT_TPM_LIMIT = 1_000_000
DEFAULT_RPD_LIMIT = 1_500  # Requisições por dia


def _get_storage_path(date_str: str) -> Path:
    """Retorna o caminho do arquivo de telemetria diária."""
    telemetry_dir = get_data_dir() / "telemetry" / "quota"
    telemetry_dir.mkdir(parents=True, exist_ok=True)
    return telemetry_dir / f"quota_{date_str}.json"


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    """Grava JSON em arquivo temporário e substitui atomicamente."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}-",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp.flush()
            tmp_path = Path(tmp.name)
        os.replace(tmp_path, path)
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass


def _get_today_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d")


def _ensure_daily_loaded(date_str: Optional[str] = None) -> str:
    global _daily_cache, _last_loaded_date
    target_date = date_str or _get_today_str()
    if _last_loaded_date == target_date and _daily_cache:
        return target_date

    storage_path = _get_storage_path(target_date)
    if storage_path.exists():
        try:
            with open(storage_path, "r", encoding="utf-8") as f:
                _daily_cache = json.load(f)
                _last_loaded_date = target_date
                return target_date
        except Exception as e:
            logger.warning(f"Falha ao carregar cota diária ({e}); reiniciando cache.")

    _daily_cache = {
        "date": target_date,
        "total_requests": 0,
        "successful_requests": 0,
        "failed_requests": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "total_tokens": 0,
        "by_model": {},
        "updated_at": datetime.datetime.now().isoformat(),
    }
    _last_loaded_date = target_date
    _bootstrap_from_active_memory_if_empty(target_date)
    return target_date


def _bootstrap_from_active_memory_if_empty(target_date: str) -> None:
    """Preenche o histórico diário inicial a partir dos turnos já registrados na memória ativa de hoje."""
    global _daily_cache
    if _daily_cache.get("total_requests", 0) > 0:
        return
    try:
        import elo_memory
        turns = elo_memory.get_current_session_turns()
        if not turns:
            return
        today_turns = [t for t in turns if str(t.get("timestamp", "")).startswith(target_date)]
        if not today_turns:
            return
        
        user_turns = [t for t in today_turns if t.get("role") == "user"]
        assistant_turns = [t for t in today_turns if t.get("role") == "assistant"]
        req_count = max(len(assistant_turns), len(user_turns))
        if req_count <= 0:
            return

        tot_in = sum(int(t.get("tokens", 0) or 0) for t in user_turns)
        tot_out = sum(int(t.get("tokens", 0) or 0) for t in assistant_turns)
        base_ctx = min(1200, max(200, elo_memory.calculate_active_context_tokens()))
        tot_in = max(tot_in + (req_count * base_ctx), req_count * 250)
        tot_out = max(tot_out, req_count * 40)

        _daily_cache["total_requests"] = req_count
        _daily_cache["successful_requests"] = req_count
        _daily_cache["total_input_tokens"] = tot_in
        _daily_cache["total_output_tokens"] = tot_out
        _daily_cache["total_tokens"] = tot_in + tot_out

        model_name = "gemini-3.8-live"
        _daily_cache["by_model"][model_name] = {
            "requests": req_count,
            "input_tokens": tot_in,
            "output_tokens": tot_out,
            "total_tokens": tot_in + tot_out,
        }
        _atomic_write_json(_get_storage_path(target_date), _daily_cache)
        logger.info(f"[quota_sentinel] Cache inicializado da memória ativa: {req_count} reqs, {tot_in + tot_out} tokens.")
    except Exception as exc:
        logger.debug(f"[quota_sentinel] Não foi possível carregar da memória ativa: {exc}")


def record_request(
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: float = 0.0,
    success: bool = True,
    error_code: str = "",
    latency_source: str = "text",
) -> None:
    """Registra uma chamada de API nos contadores rolantes e no acumulador diário."""
    clean_model = str(model or "unknown").strip()
    inp = max(0, int(input_tokens or 0))
    out = max(0, int(output_tokens or 0))
    tot = inp + out
    now_ts = time.time()

    with _lock:
        # 1. Registro na janela rolante
        _rolling_history.append({
            "ts": now_ts,
            "model": clean_model,
            "input": inp,
            "output": out,
            "total": tot,
            "latency": float(latency_ms or 0.0),
            "latency_source": latency_source,
            "success": bool(success),
            "error": str(error_code or ""),
        })

        # Purga itens mais velhos que 300s (5 minutos)
        cutoff = now_ts - 300.0
        while _rolling_history and _rolling_history[0]["ts"] < cutoff:
            _rolling_history.popleft()

        # 2. Registro no acumulador diário
        today = _ensure_daily_loaded()
        _daily_cache["total_requests"] += 1
        if success:
            _daily_cache["successful_requests"] += 1
        else:
            _daily_cache["failed_requests"] += 1

        _daily_cache["total_input_tokens"] += inp
        _daily_cache["total_output_tokens"] += out
        _daily_cache["total_tokens"] += tot
        _daily_cache["updated_at"] = datetime.datetime.now().isoformat()

        model_stats = _daily_cache["by_model"].setdefault(clean_model, {
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
        })
        model_stats["requests"] += 1
        model_stats["input_tokens"] += inp
        model_stats["output_tokens"] += out
        model_stats["total_tokens"] += tot

        # Persiste atomicamente em disco
        _atomic_write_json(_get_storage_path(today), _daily_cache)


def get_rolling_metrics(window_seconds: int = 60) -> Dict[str, Any]:
    """Calcula métricas da janela recente (ex: últimos 60 segundos)."""
    now_ts = time.time()
    cutoff = now_ts - max(1, int(window_seconds))

    with _lock:
        req_count = 0
        input_tokens = 0
        output_tokens = 0
        models_seen: Dict[str, int] = {}

        for item in _rolling_history:
            if item["ts"] >= cutoff:
                req_count += 1
                input_tokens += item["input"]
                output_tokens += item["output"]
                models_seen[item["model"]] = models_seen.get(item["model"], 0) + 1

        total_tokens = input_tokens + output_tokens
        # Normaliza para taxa por minuto caso window_seconds != 60
        factor = 60.0 / float(window_seconds)
        rpm = int(round(req_count * factor))
        tpm = int(round(total_tokens * factor))

        return {
            "window_seconds": window_seconds,
            "requests_in_window": req_count,
            "rpm": rpm,
            "tpm": tpm,
            "total_input_tokens": input_tokens,
            "total_output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "models": models_seen,
        }


def get_daily_usage(date_str: Optional[str] = None) -> Dict[str, Any]:
    """Retorna os dados consolidados do dia."""
    with _lock:
        _ensure_daily_loaded(date_str)
        return dict(_daily_cache)


def get_quota_health(simulated_rpm_limit: Optional[int] = None) -> Dict[str, Any]:
    """Avalia o risco de saturação da cota (healthy, warning, critical)."""
    limit_rpm = simulated_rpm_limit or DEFAULT_RPM_LIMIT
    rolling = get_rolling_metrics(window_seconds=60)
    current_rpm = rolling["rpm"]

    rpm_percent = (current_rpm / float(limit_rpm)) * 100.0 if limit_rpm > 0 else 0.0

    if rpm_percent >= 90.0:
        status = "critical"
        message = f"Alerta crítico: consumo em {rpm_percent:.1f}% do limite de RPM ({current_rpm}/{limit_rpm} req/min)."
    elif rpm_percent >= 75.0:
        status = "warning"
        message = f"Atenção: consumo elevado em {rpm_percent:.1f}% do limite de RPM ({current_rpm}/{limit_rpm} req/min)."
    else:
        status = "healthy"
        message = f"Cotas estáveis: {current_rpm}/{limit_rpm} req/min ({rpm_percent:.1f}%)."

    return {
        "status": status,
        "current_rpm": current_rpm,
        "limit_rpm": limit_rpm,
        "rpm_percent": round(rpm_percent, 1),
        "current_tpm": rolling["tpm"],
        "message": message,
    }


def format_quota_report() -> str:
    """Gera um relatório legível em português brasileiro para o ULTRON falar ou projetar no chat."""
    with _lock:
        daily = get_daily_usage()
        rolling = get_rolling_metrics(window_seconds=60)
        health = get_quota_health()

        tot_req = daily.get("total_requests", 0)
        tot_tok = daily.get("total_tokens", 0)
        models_str = []
        for m, data in daily.get("by_model", {}).items():
            models_str.append(f"  • {m}: {data.get('requests', 0)} reqs ({data.get('total_tokens', 0):,} tokens)")

        lines = [
            "📊 **Telemetria de Consumo de IA (ULTRON Quota Sentinel)**",
            f"• **Status da Cota:** {health['status'].upper()} — {health['message']}",
            f"• **Janela Atual (60s):** {rolling['rpm']} RPM | {rolling['tpm']:,} TPM",
            f"• **Total hoje:** {tot_req} chamadas | {tot_tok:,} tokens totais",
        ]
        if models_str:
            lines.append("• **Detalhamento por Modelo:**")
            lines.extend(models_str)

        return "\n".join(lines)


def get_telemetry_summary() -> Dict[str, Any]:
    """Retorna o consolidado estruturado da telemetria com estimativas financeiras em USD e R$."""
    with _lock:
        daily = get_daily_usage()
        rolling = get_rolling_metrics(60)
        health = get_quota_health()

        inp = daily.get("total_input_tokens", 0)
        out = daily.get("total_output_tokens", 0)
        tot = daily.get("total_tokens", 0)

        # Cálculo separado por modelo para evitar dupla contagem entre texto e áudio Live:
        # Texto (Gemini Flash): Entrada ~$0.10 / 1M tokens, Saída ~$0.40 / 1M tokens
        # Multimodal Live Audio: Entrada ~$0.70 / 1M tokens, Saída ~$2.00 / 1M tokens
        by_model = daily.get("by_model", {})
        if by_model:
            total_cost_usd = 0.0
            for m, mdata in by_model.items():
                m_inp = mdata.get("input_tokens", 0)
                m_out = mdata.get("output_tokens", 0)
                if "live" in m.lower() or "audio" in m.lower():
                    total_cost_usd += (m_inp * 0.00000070) + (m_out * 0.00000200)
                else:
                    total_cost_usd += (m_inp * 0.00000010) + (m_out * 0.00000040)
        else:
            total_cost_usd = (inp * 0.00000010) + (out * 0.00000040)
        total_cost_brl = total_cost_usd * 5.75

        cutoff = time.time() - 300
        samples = {"text": [], "live_text": [], "voice": []}
        for item in _rolling_history:
            source = item.get("latency_source")
            if (source in samples and item["ts"] >= cutoff and item["success"]
                    and item["latency"] > 0):
                samples[source].append(item["latency"])
        latency_by_source = {
            source: round(sum(values) / len(values), 1)
            for source, values in samples.items() if values
        }
        recent_latencies = [value for values in samples.values() for value in values]
        avg_latency_ms = round(sum(recent_latencies) / len(recent_latencies), 1) if recent_latencies else 0.0

        active_key_preview = "Não configurada"
        try:
            import elo_config
            active_id, raw_key = elo_config.get_active_api_key()
            if raw_key and len(raw_key) > 8:
                active_key_preview = raw_key[:4] + "****" + raw_key[-4:]
            else:
                cfg = elo_config.get_config()
                if cfg.get("has_api_key"):
                    active_key_preview = cfg.get("api_key_masked") or "Configurada"
        except Exception:
            pass

        return {
            "health": health,
            "rolling": rolling,
            "daily": daily,
            "cost_usd": round(total_cost_usd, 4),
            "cost_brl": round(total_cost_brl, 2),
            "avg_latency_ms": avg_latency_ms,
            "latency_by_source_ms": latency_by_source,
            "active_key_preview": active_key_preview,
            "formatted_report": format_quota_report(),
        }


def reset_for_testing(clear_disk: bool = True) -> None:
    """Utilitário para testes automatizados."""
    global _rolling_history, _daily_cache, _last_loaded_date
    with _lock:
        _rolling_history.clear()
        _daily_cache = {}
        _last_loaded_date = ""
        if clear_disk:
            try:
                telemetry_dir = get_data_dir() / "telemetry" / "quota"
                if telemetry_dir.exists():
                    for f in telemetry_dir.glob("*.json"):
                        f.unlink(missing_ok=True)
            except Exception:
                pass


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model_name: str
    tier: str
    is_local: bool = False


class QuotaExceededError(RuntimeError):
    """Raised when no model is available within the autonomous daily budget."""


def _detect_ollama_models(base_url: str = 'http://localhost:11434', timeout: float = 1.5) -> list[dict[str, Any]]:
    """Return locally installed Ollama models, smallest first; offline Ollama is normal."""
    request = urllib.request.Request(base_url.rstrip('/') + '/api/tags', headers={'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=max(0.1, min(float(timeout), 5.0))) as response:
            payload = response.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            return []
        models = json.loads(payload.decode('utf-8')).get('models', [])
        valid = [item for item in models if isinstance(item, dict) and isinstance(item.get('name'), str)]
        return sorted(valid, key=lambda item: int(item.get('size') or 0))
    except (OSError, ValueError, TypeError, urllib.error.URLError):
        return []


def build_adaptive_models(
    ollama_url: str | None = None,
    max_triage_size_gb: float = 5.0,
) -> list[ModelSpec]:
    """Use the smallest available local Ollama model for triage, then approved Gemini IDs."""
    from gemini_models import TEXT_MODELS

    url = ollama_url or os.environ.get('OLLAMA_HOST') or 'http://localhost:11434'
    local_models = sorted(
        _detect_ollama_models(url), key=lambda item: int(item.get('size') or 0),
    )
    allowed = tuple(TEXT_MODELS)

    def configured_model(env_name: str, default: str) -> str:
        candidate = str(os.environ.get(env_name, '')).strip()
        return candidate if candidate in allowed else default

    triage_cloud = configured_model('ELO_CLOUD_TRIAGE_MODEL', allowed[0])
    exec_primary = configured_model('ELO_CLOUD_EXEC_MODEL', allowed[0])
    exec_fallback = configured_model(
        'ELO_CLOUD_EXEC_FALLBACK', next((model for model in allowed if model != exec_primary), exec_primary),
    )
    local_triage = next(
        (
            item for item in local_models
            if int(item.get('size') or 0) <= max(0.0, float(max_triage_size_gb)) * 1024 ** 3
        ),
        None,
    )
    specs: list[ModelSpec] = []
    if local_triage:
        specs.append(ModelSpec('ollama', local_triage['name'], 'triage', is_local=True))
    specs.append(ModelSpec('gemini', triage_cloud, 'triage'))
    execution_order = (
        exec_primary, exec_fallback,
        *(model for model in allowed if model not in {exec_primary, exec_fallback}),
    )
    specs.extend(ModelSpec('gemini', model, 'execution') for model in execution_order)
    if local_models:
        strongest_local = local_models[-1]['name']
        if strongest_local != (local_triage or {}).get('name'):
            specs.append(ModelSpec('ollama', strongest_local, 'execution', is_local=True))
    return specs


class AutonomousQuotaSentinel:
    """SQLite-backed token budget and model cooldowns dedicated to unattended work."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        daily_autonomous_token_cap: int = 300_000,
        models: list[ModelSpec] | None = None,
    ):
        self.db_path = Path(db_path) if db_path else get_data_dir() / 'telemetry' / 'quota' / 'autonomous.sqlite3'
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.daily_autonomous_token_cap = max(0, int(daily_autonomous_token_cap))
        self.models = list(models if models is not None else build_adaptive_models())
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA busy_timeout = 10000')
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute('PRAGMA journal_mode = WAL')
            conn.execute('''CREATE TABLE IF NOT EXISTS daily_usage (
                usage_date TEXT NOT NULL, provider TEXT NOT NULL, model_name TEXT NOT NULL,
                is_local INTEGER NOT NULL, input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0, calls INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (usage_date, provider, model_name))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS model_cooldowns (
                model_name TEXT PRIMARY KEY, until_ts REAL NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS budget_reservations (
                id TEXT PRIMARY KEY, usage_date TEXT NOT NULL, reserved_tokens INTEGER NOT NULL,
                expires_at REAL NOT NULL)''')

    @staticmethod
    def _today() -> str:
        return datetime.date.today().isoformat()

    def get_today_cloud_tokens(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute(
                'SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS total FROM daily_usage WHERE usage_date = ? AND is_local = 0',
                (self._today(),),
            ).fetchone()
        return int(row['total'])

    def record_usage(self, spec: ModelSpec, input_tokens: int, output_tokens: int) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute('''INSERT INTO daily_usage
                (usage_date, provider, model_name, is_local, input_tokens, output_tokens, calls)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(usage_date, provider, model_name) DO UPDATE SET
                input_tokens = input_tokens + excluded.input_tokens,
                output_tokens = output_tokens + excluded.output_tokens,
                calls = calls + 1''', (
                    self._today(), spec.provider, spec.model_name, int(spec.is_local),
                    max(0, int(input_tokens)), max(0, int(output_tokens)),
                ))

    def _reserve_budget(self, estimated_tokens: int) -> str | None:
        reservation_id = uuid.uuid4().hex
        now = time.time()
        with closing(self._connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('DELETE FROM budget_reservations WHERE expires_at <= ?', (now,))
            row = conn.execute(
                'SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS used FROM daily_usage WHERE usage_date = ? AND is_local = 0',
                (self._today(),),
            ).fetchone()
            reserved = conn.execute(
                'SELECT COALESCE(SUM(reserved_tokens), 0) AS total FROM budget_reservations WHERE usage_date = ?',
                (self._today(),),
            ).fetchone()
            if int(row['used']) + int(reserved['total']) + max(1, int(estimated_tokens)) > self.daily_autonomous_token_cap:
                return None
            conn.execute(
                'INSERT INTO budget_reservations(id, usage_date, reserved_tokens, expires_at) VALUES (?, ?, ?, ?)',
                (reservation_id, self._today(), max(1, int(estimated_tokens)), now + 10 * 60),
            )
        return reservation_id

    def _record_reserved_usage(self, spec: ModelSpec, input_tokens: int, output_tokens: int, reservation_id: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''INSERT INTO daily_usage
                (usage_date, provider, model_name, is_local, input_tokens, output_tokens, calls)
                VALUES (?, ?, ?, 0, ?, ?, 1)
                ON CONFLICT(usage_date, provider, model_name) DO UPDATE SET
                input_tokens = input_tokens + excluded.input_tokens,
                output_tokens = output_tokens + excluded.output_tokens,
                calls = calls + 1''', (
                    self._today(), spec.provider, spec.model_name,
                    max(0, int(input_tokens)), max(0, int(output_tokens)),
                ))
            conn.execute('DELETE FROM budget_reservations WHERE id = ?', (reservation_id,))

    def _release_reservation(self, reservation_id: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute('DELETE FROM budget_reservations WHERE id = ?', (reservation_id,))

    def report_failure(self, model_name: str, cooldown_seconds: int = 300) -> None:
        until_ts = time.time() + max(1, min(int(cooldown_seconds), 3600))
        with closing(self._connect()) as conn, conn:
            conn.execute('''INSERT INTO model_cooldowns(model_name, until_ts) VALUES (?, ?)
                ON CONFLICT(model_name) DO UPDATE SET until_ts = excluded.until_ts''', (model_name, until_ts))

    def _is_cooled_down(self, model_name: str) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute('SELECT until_ts FROM model_cooldowns WHERE model_name = ?', (model_name,)).fetchone()
        return bool(row and float(row['until_ts']) > time.time())

    def get_candidates(self, tier: str, mode: str = 'autonomous_24h') -> list[ModelSpec]:
        under_cap = mode != 'autonomous_24h' or self.get_today_cloud_tokens() < self.daily_autonomous_token_cap
        return [
            spec for spec in self.models
            if spec.tier == tier and not self._is_cooled_down(spec.model_name)
            and (spec.is_local or under_cap)
        ]

    def can_spend(self, tier: str, mode: str = 'autonomous_24h') -> bool:
        return bool(self.get_candidates(tier, mode))

    def pick_model(self, tier: str, mode: str = 'autonomous_24h') -> ModelSpec:
        candidates = self.get_candidates(tier, mode)
        if not candidates:
            raise QuotaExceededError(f'Nenhum modelo disponível para o nível {tier}; cota esgotada ou modelos em cooldown.')
        return candidates[0]

    async def execute_with_fallback(
        self,
        tier: str,
        call_fn,
        mode: str = 'autonomous_24h',
        estimated_tokens: int = 16000,
    ) -> Any:
        candidates = self.get_candidates(tier, mode)
        if not candidates:
            raise QuotaExceededError(f'Sem modelos disponíveis para o nível {tier}.')
        last_error: Exception | None = None
        for spec in candidates:
            reservation = None
            if not spec.is_local and mode == 'autonomous_24h':
                reservation = self._reserve_budget(estimated_tokens)
                if reservation is None:
                    last_error = QuotaExceededError('O orçamento diário não comporta a próxima chamada estimada.')
                    continue
            try:
                result, input_tokens, output_tokens = await call_fn(spec)
                if reservation:
                    self._record_reserved_usage(spec, input_tokens, output_tokens, reservation)
                else:
                    self.record_usage(spec, input_tokens, output_tokens)
                return result
            except Exception as exc:
                if reservation:
                    self._release_reservation(reservation)
                last_error = exc
                self.report_failure(spec.model_name)
        raise QuotaExceededError(f'Todos os modelos disponíveis para o nível {tier} falharam.') from last_error

    def daily_summary(self) -> dict[str, Any]:
        used = self.get_today_cloud_tokens()
        cap = self.daily_autonomous_token_cap
        return {
            'date': self._today(), 'cloud_tokens_used': used, 'cloud_token_cap': cap,
            'remaining_pct': round(max(0.0, (1 - used / cap) * 100), 1) if cap else 0.0,
        }
