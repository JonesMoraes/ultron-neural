"""Agendamento em linguagem natural para o ULTRON (APScheduler).

Persiste jobs como dados não-secretos em config.json. O envio é feito via
gateway Telegram (elo_telegram_bot) ou HUD holográfico do desktop (ws_server).
Reutiliza met_weather.py, espn_scores.py e elo_diary.py para buscar conteúdo;
nunca duplica a lógica de busca.
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from commercial_paths import get_data_dir

logger = logging.getLogger(__name__)

_MAX_JOBS = 20
_TZ_BRASILIA = "America/Sao_Paulo"

try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

_APS_AVAILABLE = False
try:
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.date import DateTrigger
    from apscheduler.triggers.interval import IntervalTrigger
    _APS_AVAILABLE = True
except Exception:
    BackgroundScheduler = None
    CronTrigger = None
    DateTrigger = None
    IntervalTrigger = None


def _config_path() -> Path:
    return get_data_dir() / "config.json"


def _load_config() -> dict[str, Any]:
    import json
    path = _config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _save_config(cfg: dict[str, Any]) -> None:
    import json, os
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def _get_jobs(cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    cfg = cfg or _load_config()
    jobs = cfg.get("cron_jobs") or []
    if not isinstance(jobs, list):
        return []
    return jobs


def _save_jobs(jobs: list[dict[str, Any]]) -> None:
    cfg = _load_config()
    cfg["cron_jobs"] = jobs
    _save_config(cfg)


def _tz_for(name: str | None) -> Any:
    if not name:
        name = _TZ_BRASILIA
    if ZoneInfo is None:
        return None
    try:
        return ZoneInfo(name)
    except Exception:
        try:
            return ZoneInfo(_TZ_BRASILIA)
        except Exception:
            return None


_cron_scheduler: Any = None
_scheduler_lock = threading.Lock()


def _scheduler() -> Any:
    global _cron_scheduler
    with _scheduler_lock:
        if _cron_scheduler is None:
            if not _APS_AVAILABLE or BackgroundScheduler is None:
                return None
            _cron_scheduler = BackgroundScheduler(daemon=True)
            _cron_scheduler.start()
        return _cron_scheduler


def parse_schedule(
    text: str,
    timezone_name: str | None = None,
) -> dict[str, Any]:
    """Converte linguagem natural em descrição de schedule APScheduler.

    Suporta:
      - 'todos os dias às 7h' -> cron hour=7 minute=0
      - 'toda segunda às 9h30' -> cron day_of_week=mon hour=9 minute=30
      - 'a cada 30 minutos' -> interval minutes=30
      - 'daqui a 10 minutos' -> date (offset relativo)
    Retorna dict com trigger_type, trigger_args, description, next_run.
    """
    clean = str(text or "").strip()
    if not clean:
        raise ValueError("Informe o horário ou frequência da agenda.")

    import unicodedata
    clean = unicodedata.normalize("NFC", clean)
    tz = _tz_for(timezone_name)
    low = clean.lower()

    # 0. Expressão cron bruta (5 campos): '0 7 * * 1' (segunda-feira às 7h)
    # Formato: minuto hora dia_mês dia_semana [ano]
    m = re.fullmatch(
        r"\s*(\d{1,2})\s+(\d{1,2})\s+([*0-9,\-\\/]+)\s+([*0-9,\-\\/]+)\s+([*0-9,\-\\/]+)\s*",
        low,
    )
    if m:
        minute_s, hour_s, dom_s, month_s, dow_s = m.groups()
        try:
            minute_i = int(minute_s)
            hour_i = int(hour_s)
        except ValueError:
            raise ValueError("Expressão cron inválida.")
        if not (0 <= minute_i <= 59 and 0 <= hour_i <= 23):
            raise ValueError("Expressão cron inválida. Minuto 0-59, hora 0-23.")
        # Normalizar day_of_week para valores APScheduler
        dow_map = {
            "0": "mon", "1": "tue", "2": "wed", "3": "thu", "4": "fri",
            "5": "sat", "6": "sun",
            "mon": "mon", "tue": "tue", "wed": "wed", "thu": "thu",
            "fri": "fri", "sat": "sat", "sun": "sun",
        }
        dow_normalized = dow_map.get(dow_s.lower(), dow_s.lower())
        if CronTrigger is not None:
            try:
                CronTrigger.from_crontab(low, timezone=tz)
            except Exception as exc:
                raise ValueError(f"Expressão cron inválida: {low}") from exc
        return {
            "trigger_type": "cron",
            "trigger_args": {
                "minute": minute_i,
                "hour": hour_i,
                "day_of_month": dom_s,
                "month": month_s,
                "day_of_week": dow_normalized,
            },
            "description": f"cron: {low}",
            "next_run": datetime.now(tz or timezone.utc).isoformat(),
        }

    # 1. Intervalo: 'a cada X minutos/horas/dias'
    m = re.search(r"a cada\s+(\d+)\s+(minuto|minutos|min|hora|horas|h|dia|dias|d)\b", low)
    if m:
        value = int(m.group(1))
        unit = m.group(2)
        if unit in ("minuto", "minutos", "min"):
            args = {"minutes": value}
        elif unit in ("hora", "horas", "h"):
            args = {"hours": value}
        else:
            args = {"days": value}
        if IntervalTrigger is not None:
            IntervalTrigger(**args, timezone=tz)
        return {
            "trigger_type": "interval",
            "trigger_args": args,
            "description": f"a cada {value} {unit}",
            "next_run": datetime.now(tz or timezone.utc).isoformat(),
        }

    # 2. Data relativa: 'daqui a X minutos/horas'
    m = re.search(r"daqui a\s+(\d+)\s+(minuto|minutos|min|hora|horas|h)\b", low)
    if m:
        value = int(m.group(1))
        unit = m.group(2)
        now = datetime.now(tz or timezone.utc)
        if unit in ("minuto", "minutos", "min"):
            run_at = now + timedelta(minutes=value)
        else:
            run_at = now + timedelta(hours=value)
        if DateTrigger is not None:
            DateTrigger(run_date=run_at, timezone=tz)
        return {
            "trigger_type": "date",
            "trigger_args": {},
            "description": f"daqui a {value} {unit}",
            "next_run": run_at.isoformat(),
        }

    # 3. Cron diário: 'todos os dias às HHhMM'
    m = re.search(r"todos os dias\s+às\s+(\d{1,2})(?:h|:)?(\d{2})?", low)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("Horário inválido. Use 0-23 para hora e 0-59 para minuto.")
        args = {"hour": hour, "minute": minute}
        if CronTrigger is not None:
            CronTrigger(**args, timezone=tz)
        return {
            "trigger_type": "cron",
            "trigger_args": args,
            "description": f"todos os dias às {hour:02d}:{minute:02d}",
            "next_run": datetime.now(tz or timezone.utc).isoformat(),
        }

    # 4. Cron semanal: 'toda segunda às HHhMM'
    dias_semana = {
        "segunda": "mon", "terça": "tue", "terca": "tue",
        "quarta": "wed", "quinta": "thu", "sexta": "fri",
        "sábado": "sat", "sabado": "sat", "domingo": "sun",
    }
    for dia_pt, dia_cron in dias_semana.items():
        dia_nfc = unicodedata.normalize("NFC", dia_pt)
        pattern = "toda\\s+" + dia_nfc + "\\s+\u00e0s\\s+(\\d{1,2})(?:h|:)?(\\d{2})?"
        m = re.search(pattern, low)
        if m:
            hour = int(m.group(1))
            minute = int(m.group(2) or 0)
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError("Horário inválido. Use 0-23 para hora e 0-59 para minuto.")
            args = {"day_of_week": dia_cron, "hour": hour, "minute": minute}
            if CronTrigger is not None:
                CronTrigger(**args, timezone=tz)
            return {
                "trigger_type": "cron",
                "trigger_args": args,
                "description": f"toda {dia_pt} às {hour:02d}:{minute:02d}",
                "next_run": datetime.now(tz or timezone.utc).isoformat(),
            }

    # 5. Fim de semana
    m = re.search(r"todo\s+(?:final\s+de\s+semana|fim\s+de\s+semana)\s+às\s+(\d{1,2})(?:h|:)?(\d{2})?", low)
    if m:
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        args = {"day_of_week": "sat,sun", "hour": hour, "minute": minute}
        if CronTrigger is not None:
            CronTrigger(**args, timezone=tz)
        return {
            "trigger_type": "cron",
            "trigger_args": args,
            "description": f"todo fim de semana às {hour:02d}:{minute:02d}",
            "next_run": datetime.now(tz or timezone.utc).isoformat(),
        }

    raise ValueError(
        "Não consegui interpretar a agenda. Exemplos: "
        "'todos os dias às 7h', 'toda segunda às 9h30', "
        "'a cada 30 minutos', 'daqui a 10 minutos'."
    )


def add_job(
    schedule: dict[str, Any],
    delivery: str,
    payload: dict[str, Any],
    cron_expression: str | None = None,
    tz_name: str | None = None,
) -> str:
    """Cadastra um job agendado e o agenda no APScheduler se disponível.

    Args:
        schedule: dict retornado por parse_schedule().
        delivery: 'telegram', 'hud' ou nome de gateway registrado em elo_gateway.
        payload: dados não-secretos a serem entregues.
        cron_expression: expressão cron bruta (5 campos), opcional. Quando fornecida,
            substitui schedule para fins de disparo no APScheduler.
        tz_name: fuso horário deste job (ex: 'America/Sao_Paulo', 'UTC').
    Returns:
        ID do job criado.
    """
    import uuid

    if delivery not in ("telegram", "hud"):
        raise ValueError("delivery deve ser 'telegram' ou 'hud'.")

    tz = tz_name or _TZ_BRASILIA
    trigger_type = schedule.get("trigger_type")
    trigger_args = dict(schedule.get("trigger_args", {}) or {})

    sched = _scheduler()
    job_id = f"cron-{uuid.uuid4().hex[:8]}"

    job_record = {
        "id": job_id,
        "schedule": schedule,
        "delivery": delivery,
        "payload": payload,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "enabled": True,
        "timezone": tz,
    }
    if cron_expression:
        job_record["cron_expression"] = cron_expression

    if cron_expression and CronTrigger is not None:
        try:
            CronTrigger.from_crontab(cron_expression, timezone=_tz_for(tz))
        except Exception as exc:
            raise ValueError(f"Expressão cron inválida: {cron_expression}") from exc

    jobs = _get_jobs()
    if len(jobs) >= _MAX_JOBS:
        raise ValueError(f"Limite máximo de {_MAX_JOBS} jobs agendados atingido.")
    jobs.append(job_record)
    _save_jobs(jobs)

    if sched is not None:
        try:
            trigger = None
            if cron_expression and CronTrigger is not None:
                trigger = CronTrigger.from_crontab(cron_expression, timezone=_tz_for(tz))
            elif trigger_type == "cron" and CronTrigger is not None:
                trigger = CronTrigger(**trigger_args, timezone=_tz_for(tz))
            elif trigger_type == "interval" and IntervalTrigger is not None:
                trigger = IntervalTrigger(**trigger_args, timezone=_tz_for(tz))
            elif trigger_type == "date" and DateTrigger is not None:
                trigger = DateTrigger(**trigger_args, timezone=_tz_for(tz))
            if trigger is not None:
                sched.add_job(
                    _dispatch_job,
                    trigger=trigger,
                    id=job_id,
                    args=[job_id],
                    replace_existing=True,
                )
        except Exception as exc:
            logger.warning("[cron] Falha ao agendar job %s no APScheduler: %s", job_id, type(exc).__name__)

    return job_id


def remove_job(job_id: str) -> bool:
    """Remove um job agendado pelo ID."""
    sched = _scheduler()
    if sched is not None:
        try:
            sched.remove_job(job_id)
        except Exception:
            pass

    jobs = _get_jobs()
    filtered = [j for j in jobs if j.get("id") != job_id]
    if len(filtered) == len(jobs):
        return False
    _save_jobs(filtered)
    return True


def list_jobs() -> list[dict[str, Any]]:
    """Lista todos os jobs agendados (sem segredos)."""
    return _get_jobs()


def _dispatch_job(job_id: str) -> None:
    """Executa o job: busca conteúdo (se necessário) e entrega via delivery."""
    jobs = _get_jobs()
    job = next((j for j in jobs if j.get("id") == job_id and j.get("enabled")), None)
    if not job:
        return

    delivery = job.get("delivery", "hud")
    payload = dict(job.get("payload") or {})
    schedule = job.get("schedule") or {}
    desc = schedule.get("description", "agendado")

    content_parts: list[str] = []
    job_type = payload.get("type", "generic")

    try:
        if job_type == "weather" or payload.get("weather"):
            import met_weather
            city = payload.get("city") or "São Paulo"
            state = payload.get("state") or "SP"
            try:
                report = met_weather.get_weather_and_project(location=city, state=state)
                content_parts.append(f"☀️ Previsão para {city}/{state}: {report[:400]}")
            except Exception as exc:
                logger.warning("[cron] Falha ao buscar clima: %s", type(exc).__name__)
                content_parts.append(f"☀️ Previsão para {city}/{state}: não foi possível buscar no momento.")

        if job_type == "sports" or payload.get("sports"):
            import espn_scores
            try:
                scores = espn_scores.get_sports_scoreboard()
                content_parts.append(f"🏀 Placares esportivos: {scores[:400]}")
            except Exception as exc:
                logger.warning("[cron] Falha ao buscar placares: %s", type(exc).__name__)
                content_parts.append("🏀 Placares esportivos: não foi possível buscar no momento.")

        if job_type == "diary" or payload.get("diary"):
            import elo_diary
            try:
                notes = elo_diary.search_diary_notes(payload.get("query", "")) if payload.get("query") else []
                if notes:
                    content_parts.append("📓 Notas do diário encontradas:\n" + "\n".join(
                        f"- {n.get('title', '')}: {n.get('snippet', '')[:120]}" for n in notes[:3]
                    ))
            except Exception as exc:
                logger.warning("[cron] Falha ao buscar diário: %s", type(exc).__name__)

        if not content_parts:
            content_parts.append(payload.get("message", f"Lembrete agendado: {desc}"))

        message = "\n".join(content_parts)

    except Exception as exc:
        logger.warning("[cron] Erro ao montar conteúdo do job %s: %s", job_id, type(exc).__name__)
        message = f"Lembrete agendado ({desc}): não foi possível completar a execução."

    try:
        delivered = False
        # 1. Tenta entregar via gateway abstrato (Fase 3), se disponível.
        try:
            import elo_gateway

            gw = elo_gateway.get_gateway(delivery)
            if gw is not None and gw.is_configured():
                gw.send_message(message)
                delivered = True
            elif delivery == "telegram":
                # fallback: tenta qualquer gateway configurado
                for name in elo_gateway.list_gateways():
                    g2 = elo_gateway.get_gateway(name)
                    if g2 is not None and g2.is_configured():
                        g2.send_message(message)
                        delivered = True
                        break
        except Exception:
            pass

        # 2. Fallback para entrega direta (telegram/hud) se o gateway não estiver disponível.
        if not delivered:
            if delivery == "telegram":
                import elo_telegram_bot

                token_ok = bool(elo_telegram_bot._credentials()[0])
                if token_ok:
                    for uid in elo_telegram_bot._credentials()[1]:
                        try:
                            import asyncio

                            asyncio.run(elo_telegram_bot._send_direct_message(uid, message))
                        except Exception:
                            pass
                    delivered = True
                else:
                    logger.warning(
                        "[cron] Telegram não configurado; entregando somente no HUD."
                    )
                    _deliver_hud(message)
                    delivered = True
            else:
                _deliver_hud(message)
                delivered = True
    except Exception as exc:
        logger.warning("[cron] Falha na entrega do job %s: %s", job_id, type(exc).__name__)


def _deliver_hud(message: str) -> None:
    """Projeta mensagem no HUD holográfico do desktop via ws_server."""
    try:
        import ws_server
        ws_server.send_event({
            "type": "cron_notification",
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    except Exception:
        logger.debug("[cron] HUD delivery silencioso (sem sessão ws_server ativa).")


def start_scheduler() -> bool:
    """Inicia o scheduler APScheduler e re-hidrata jobs salvos."""
    if not _APS_AVAILABLE:
        logger.info("[cron] APScheduler não instalado; jobs não serão executados automaticamente.")
        return False
    sched = _scheduler()
    if sched is None:
        return False
    for job in _get_jobs():
        if not job.get("enabled", True):
            continue
        schedule = job.get("schedule") or {}
        trigger_type = schedule.get("trigger_type")
        trigger_args = schedule.get("trigger_args", {}) or {}
        job_tz = job.get("timezone") or _TZ_BRASILIA
        try:
            trigger = None
            cron_expr = job.get("cron_expression")
            if cron_expr and CronTrigger is not None:
                trigger = CronTrigger.from_crontab(cron_expr, timezone=_tz_for(job_tz))
            elif trigger_type == "cron" and CronTrigger is not None:
                trigger = CronTrigger(**trigger_args, timezone=_tz_for(job_tz))
            elif trigger_type == "interval" and IntervalTrigger is not None:
                trigger = IntervalTrigger(**trigger_args, timezone=_tz_for(job_tz))
            elif trigger_type == "date" and DateTrigger is not None:
                trigger = DateTrigger(**trigger_args, timezone=_tz_for(job_tz))
            else:
                continue
            sched.add_job(
                _dispatch_job,
                trigger=trigger,
                id=job["id"],
                args=[job["id"]],
                replace_existing=True,
            )
        except Exception as exc:
            logger.warning("[cron] Falha ao re-hidratar job %s: %s", job.get("id"), type(exc).__name__)
    return True


def stop_scheduler() -> None:
    global _cron_scheduler
    with _scheduler_lock:
        if _cron_scheduler is not None:
            try:
                _cron_scheduler.shutdown(wait=False)
            except Exception:
                pass
            _cron_scheduler = None


__all__ = [
    "parse_schedule", "add_job", "remove_job", "list_jobs",
    "start_scheduler", "stop_scheduler", "_dispatch_job", "reset_for_testing",
]


def reset_for_testing() -> None:
    """Limpa jobs e scheduler para testes unitários."""
    global _cron_scheduler
    with _scheduler_lock:
        if _cron_scheduler is not None:
            try:
                _cron_scheduler.shutdown(wait=False)
            except Exception:
                pass
            _cron_scheduler = None
    _save_jobs([])
