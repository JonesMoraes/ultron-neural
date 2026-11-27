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
import tempfile
import threading
import time
from collections import deque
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

        recent_latencies = [item["latency"] for item in _rolling_history if item.get("latency", 0) > 0]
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
