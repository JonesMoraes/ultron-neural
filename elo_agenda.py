"""
ULTRON Agenda Interna — Sistema autônomo de Agendamentos/Lembretes, Tarefas e Listas.
Opera 100% localmente dentro de get_data_dir() / "agenda" / "<persona>.json",
sem qualquer dependência de serviços ou agendas externas.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import tempfile
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Optional

from commercial_paths import get_data_dir

try:
    from zoneinfo import ZoneInfo
    _BRASILIA_TZ = ZoneInfo("America/Sao_Paulo")
except Exception:
    _BRASILIA_TZ = datetime.timezone(datetime.timedelta(hours=-3))

_AGENDA_LOCK = threading.RLock()
COMPLETED_RETENTION_HOURS = 24


def _now_brasilia(now: Optional[datetime.datetime] = None) -> datetime.datetime:
    if now is not None:
        return now
    try:
        return datetime.datetime.now(_BRASILIA_TZ).replace(tzinfo=None)
    except Exception:
        return datetime.datetime.now()


def _parse_iso_datetime(raw: Any) -> Optional[datetime.datetime]:
    txt = str(raw or "").strip()
    if not txt:
        return None
    try:
        return datetime.datetime.fromisoformat(txt)
    except ValueError:
        return None


def _is_completed_expired(
    item: dict[str, Any],
    ref: datetime.datetime,
    retention_hours: int = COMPLETED_RETENTION_HOURS,
) -> bool:
    if not item.get("completed"):
        return False
    done_dt = _parse_iso_datetime(
        item.get("completed_at") or item.get("notified_at") or item.get("created_at")
    )
    if done_dt is None:
        return False
    if ref.tzinfo is not None and done_dt.tzinfo is None:
        done_dt = done_dt.replace(tzinfo=ref.tzinfo)
    elif ref.tzinfo is None and done_dt.tzinfo is not None:
        done_dt = done_dt.replace(tzinfo=None)
    return (ref - done_dt).total_seconds() >= retention_hours * 3600


def _prune_expired_completed(store: dict[str, Any], ref: datetime.datetime) -> bool:
    rems = store.get("reminders") or []
    tsks = store.get("tasks") or []
    kept_rems = [r for r in rems if not _is_completed_expired(r, ref)]
    kept_tsks = [t for t in tsks if not _is_completed_expired(t, ref)]
    changed = (len(kept_rems) != len(rems)) or (len(kept_tsks) != len(tsks))
    if changed:
        store["reminders"] = kept_rems
        store["tasks"] = kept_tsks
    return changed


def _normalize_text(value: str) -> str:
    txt = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in txt if not unicodedata.combining(ch)).strip().lower()


def _current_persona(persona: Optional[str] = None) -> str:
    if persona in ("elo", "maya"):
        return persona
    try:
        import elo_memory
        cur = elo_memory.current_persona()
        return "maya" if cur == "maya" else "elo"
    except Exception:
        return "elo"


def ensure_agenda_dir() -> Path:
    directory = get_data_dir() / "agenda"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _agenda_file(persona: Optional[str] = None) -> Path:
    _ = persona  # Agenda pessoal é unificada e compartilhada entre ULTRON e JINX
    return ensure_agenda_dir() / "shared_agenda.json"


def _empty_store() -> dict[str, Any]:
    return {"version": 1, "reminders": [], "tasks": [], "lists": []}


def _read_raw_store_file(path: Path) -> Optional[dict[str, Any]]:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        return {
            "version": int(raw.get("version", 1)),
            "reminders": list(raw.get("reminders") or []),
            "tasks": list(raw.get("tasks") or []),
            "lists": list(raw.get("lists") or []),
        }
    except Exception:
        return None


def _load_store(persona: Optional[str] = None) -> dict[str, Any]:
    path = _agenda_file(persona)
    store = _read_raw_store_file(path)
    if store is None:
        store = _empty_store()

    # Migração e unificação automática transparente de arquivos legados elo.json / maya.json
    seen_rem_ids = {str(r.get("id") or "") for r in store.get("reminders", []) if r.get("id")}
    seen_task_ids = {str(t.get("id") or "") for t in store.get("tasks", []) if t.get("id")}
    seen_list_names = {_normalize_text(lst.get("name", "")) for lst in store.get("lists", []) if lst.get("name")}
    found_legacy = False

    for legacy_name in ("elo.json", "maya.json"):
        legacy_path = ensure_agenda_dir() / legacy_name
        legacy_store = _read_raw_store_file(legacy_path)
        if not legacy_store:
            continue
        found_legacy = True
        for r in legacy_store.get("reminders", []):
            rid = str(r.get("id") or "")
            if rid and rid not in seen_rem_ids:
                seen_rem_ids.add(rid)
                store["reminders"].append(r)
        for t in legacy_store.get("tasks", []):
            tid = str(t.get("id") or "")
            if tid and tid not in seen_task_ids:
                seen_task_ids.add(tid)
                store["tasks"].append(t)
        for lst in legacy_store.get("lists", []):
            lname = _normalize_text(lst.get("name", ""))
            if lname and lname not in seen_list_names:
                seen_list_names.add(lname)
                store["lists"].append(lst)

    if found_legacy:
        try:
            _save_store(store, persona)
            for legacy_name in ("elo.json", "maya.json"):
                legacy_file = ensure_agenda_dir() / legacy_name
                if legacy_file.is_file():
                    try:
                        legacy_file.unlink(missing_ok=True)
                    except Exception:
                        pass
        except Exception:
            pass

    return store


def _save_store(data: dict[str, Any], persona: Optional[str] = None) -> None:
    path = _agenda_file(persona)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".agenda_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def parse_date_string(raw: str, now: Optional[datetime.datetime] = None) -> str:
    """Normaliza entradas naturais ou estruturadas de data para YYYY-MM-DD."""
    txt = str(raw or "").strip()
    if not txt:
        return ""
    ref = _now_brasilia(now)
    low = _normalize_text(txt)
    if low in ("hoje", "agora", "hj"):
        return ref.strftime("%Y-%m-%d")
    if low in ("amanha",):
        return (ref + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    if low in ("depois de amanha", "depois d amanha"):
        return (ref + datetime.timedelta(days=2)).strftime("%Y-%m-%d")

    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", txt)
    if m_iso:
        y, mo, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime.date(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            return ""

    m_br = re.match(r"^(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?$", txt)
    if m_br:
        d, mo = int(m_br.group(1)), int(m_br.group(2))
        y_raw = m_br.group(3)
        if y_raw is None:
            y = ref.year
        else:
            y = int(y_raw)
            if y < 100:
                y += 2000
        try:
            return datetime.date(y, mo, d).strftime("%Y-%m-%d")
        except ValueError:
            return ""

    return ""


def parse_time_string(raw: str) -> str:
    """Normaliza horários como '14:30', '14h', '14h30', '9:5' para HH:MM."""
    txt = str(raw or "").strip().lower()
    if not txt:
        return ""
    m = re.match(r"^(\d{1,2})(?::|h)(\d{1,2})?$", txt)
    if not m:
        m = re.match(r"^(\d{1,2})\s*(?:horas?|hrs?)$", txt)
    if not m:
        return ""
    hour = int(m.group(1))
    minute = int(m.group(2) or 0) if len(m.groups()) >= 2 else 0
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return f"{hour:02d}:{minute:02d}"
    return ""


def _dispatch_google_calendar_sync(action: str, reminder: dict[str, Any]) -> None:
    """Gancho não-bloqueante para futura sincronização automática com o Google Agenda."""
    try:
        import elo_google_bridge
        elo_google_bridge.sync_local_reminder_event(action, reminder)
    except Exception:
        pass


def add_reminder(
    title: str,
    date: str = "",
    time: str = "",
    theme: str = "",
    notes: str = "",
    now: Optional[datetime.datetime] = None,
    persona: Optional[str] = None,
) -> dict[str, Any]:
    """Cria um lembrete/agendamento ou solicita os campos faltantes (dia, horário ou tema)."""
    ref = _now_brasilia(now)
    clean_title = str(title or "").strip()
    clean_theme = str(theme or "").strip()
    norm_date = parse_date_string(date, now=ref)
    norm_time = parse_time_string(time)

    missing_fields: list[str] = []
    missing_labels: list[str] = []
    if not clean_title:
        missing_fields.append("title")
        missing_labels.append("o que você quer lembrar (assunto)")
    if not norm_date:
        missing_fields.append("date")
        missing_labels.append("o dia/data exata")
    if not norm_time:
        missing_fields.append("time")
        missing_labels.append("o horário")
    if not clean_theme:
        missing_fields.append("theme")
        missing_labels.append("o tema/categoria (ex.: Trabalho, Saúde, Pessoal)")

    if missing_fields:
        return {
            "status": "missing_info",
            "missing_fields": missing_fields,
            "ask_user": (
                "Para eu registrar esse agendamento certinho na sua agenda interna, "
                f"me confirme por favor: {', '.join(missing_labels)}."
            ),
            "partial": {
                "title": clean_title,
                "date": norm_date or str(date or "").strip(),
                "time": norm_time or str(time or "").strip(),
                "theme": clean_theme,
                "notes": str(notes or "").strip(),
            },
        }

    item = {
        "id": f"rem_{uuid.uuid4().hex[:10]}",
        "title": clean_title,
        "theme": clean_theme,
        "date": norm_date,
        "time": norm_time,
        "notes": str(notes or "").strip(),
        "completed": False,
        "completed_at": "",
        "upcoming_notified_at": "",
        "notified_at": "",
        "created_at": ref.isoformat(timespec="seconds"),
        "google_event_id": "",
        "google_meet_link": "",
        "sync_status": "local_only",
    }
    with _AGENDA_LOCK:
        store = _load_store(persona)
        _prune_expired_completed(store, ref)
        norm_new_title = _normalize_text(clean_title)
        for existing in store["reminders"]:
            if existing.get("completed"):
                continue
            if (
                _normalize_text(existing.get("title", "")) == norm_new_title
                and existing.get("date") == norm_date
                and existing.get("time") == norm_time
            ):
                return {
                    "status": "already_exists",
                    "reminder": existing,
                    "message": "Esse agendamento já está registrado na agenda para este dia e horário.",
                }
        store["reminders"].append(item)
        store["reminders"].sort(key=lambda r: (r.get("date", ""), r.get("time", ""), r.get("created_at", "")))
        _save_store(store, persona)
    _dispatch_google_calendar_sync("created", item)
    return {"status": "created", "reminder": item}


def toggle_reminder(
    reminder_id: str,
    completed: Optional[bool] = None,
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> dict[str, Any]:
    ref = _now_brasilia(now)
    with _AGENDA_LOCK:
        store = _load_store(persona)
        for rem in store["reminders"]:
            if rem.get("id") == reminder_id:
                new_val = (not bool(rem.get("completed"))) if completed is None else bool(completed)
                rem["completed"] = new_val
                rem["completed_at"] = ref.isoformat(timespec="seconds") if new_val else ""
                _prune_expired_completed(store, ref)
                _save_store(store, persona)
                _dispatch_google_calendar_sync("updated", rem)
                return {"status": "updated", "reminder": rem}
    return {"status": "not_found", "id": reminder_id}


def delete_reminder(
    reminder_id: str = "",
    title: str = "",
    date: str = "",
    time: str = "",
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> dict[str, Any]:
    ref = _now_brasilia(now)
    norm_title = _normalize_text(title)
    norm_date = parse_date_string(date, now=ref) if date else ""
    norm_time = parse_time_string(time) if time else ""
    with _AGENDA_LOCK:
        store = _load_store(persona)
        rems = store["reminders"]
        matched_ids: set[str] = set()
        if reminder_id:
            for r in rems:
                if r.get("id") == reminder_id:
                    matched_ids.add(str(r.get("id")))
        elif norm_title:
            candidates = [
                r for r in rems
                if (not norm_date or r.get("date") == norm_date)
                and (not norm_time or r.get("time") == norm_time)
            ]
            exact = [r for r in candidates if _normalize_text(r.get("title", "")) == norm_title]
            chosen = exact if exact else [r for r in candidates if norm_title in _normalize_text(r.get("title", ""))]
            for r in chosen:
                matched_ids.add(str(r.get("id")))
        elif norm_date and norm_time:
            for r in rems:
                if r.get("date") == norm_date and r.get("time") == norm_time:
                    matched_ids.add(str(r.get("id")))
        if matched_ids:
            deleted_items = [r for r in rems if r.get("id") in matched_ids]
            store["reminders"] = [r for r in rems if r.get("id") not in matched_ids]
            _save_store(store, persona)
            for d_item in deleted_items:
                _dispatch_google_calendar_sync("deleted", d_item)
            return {
                "status": "deleted",
                "id": deleted_items[0].get("id"),
                "deleted_count": len(deleted_items),
                "deleted": deleted_items,
            }
    return {"status": "not_found", "id": reminder_id, "title": title}


def manage_reminder(
    action: str = "list",
    reminder_id: str = "",
    title: str = "",
    date: str = "",
    time: str = "",
    completed: Optional[bool] = None,
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> dict[str, Any]:
    """Lista, conclui, reabre ou exclui agendamentos por ID ou título."""
    ref = _now_brasilia(now)
    act = _normalize_text(action or "list")
    if act in ("list", "listar", "get"):
        with _AGENDA_LOCK:
            store = _load_store(persona)
            if _prune_expired_completed(store, ref):
                _save_store(store, persona)
            return {"status": "ok", "reminders": list(store["reminders"])}
    if act in ("delete", "remove", "apagar", "excluir", "remover"):
        return delete_reminder(
            reminder_id=reminder_id,
            title=title,
            date=date,
            time=time,
            persona=persona,
            now=ref,
        )
    if act in ("complete", "conclude", "concluir", "reopen", "reabrir", "toggle", "update"):
        target_state: Optional[bool]
        if act in ("complete", "conclude", "concluir"):
            target_state = True
        elif act in ("reopen", "reabrir"):
            target_state = False
        else:
            target_state = completed
        if reminder_id:
            return toggle_reminder(reminder_id, completed=target_state, persona=persona, now=ref)
        norm_title = _normalize_text(title)
        norm_date = parse_date_string(date, now=ref) if date else ""
        norm_time = parse_time_string(time) if time else ""
        with _AGENDA_LOCK:
            store = _load_store(persona)
            for rem in store["reminders"]:
                if norm_date and rem.get("date") != norm_date:
                    continue
                if norm_time and rem.get("time") != norm_time:
                    continue
                rem_title = _normalize_text(rem.get("title", ""))
                if norm_title and (rem_title == norm_title or norm_title in rem_title):
                    return toggle_reminder(str(rem.get("id")), completed=target_state, persona=persona, now=ref)
        return {"status": "not_found", "id": reminder_id, "title": title}
    return {"status": "error", "message": f"Ação de agendamento desconhecida: {action}"}


def check_due_reminders(
    now: Optional[datetime.datetime] = None,
    persona: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Retorna lembretes cujo dia/horário chegou e os marca como notificados atomicamente."""
    ref = _now_brasilia(now)
    today = ref.strftime("%Y-%m-%d")
    now_hhmm = ref.strftime("%H:%M")
    due: list[dict[str, Any]] = []
    with _AGENDA_LOCK:
        store = _load_store(persona)
        changed = _prune_expired_completed(store, ref)
        for rem in store["reminders"]:
            if rem.get("completed") or rem.get("notified_at"):
                continue
            r_date = str(rem.get("date") or "")
            r_time = str(rem.get("time") or "")
            if not r_date or not r_time:
                continue
            is_due = (r_date < today) or (r_date == today and r_time <= now_hhmm)
            if is_due:
                rem["notified_at"] = ref.isoformat(timespec="seconds")
                due.append(dict(rem))
                changed = True
        if changed:
            _save_store(store, persona)
    return due


def check_upcoming_reminders(
    lead_minutes: int = 15,
    now: Optional[datetime.datetime] = None,
    persona: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Retorna lembretes próximos (entre 1s e lead_minutes antes do horário) uma única vez."""
    ref = _now_brasilia(now)
    lead_secs = max(60, int(lead_minutes) * 60)
    upcoming: list[dict[str, Any]] = []
    with _AGENDA_LOCK:
        store = _load_store(persona)
        changed = _prune_expired_completed(store, ref)
        for rem in store["reminders"]:
            if rem.get("completed") or rem.get("notified_at") or rem.get("upcoming_notified_at"):
                continue
            r_date = str(rem.get("date") or "")
            r_time = str(rem.get("time") or "")
            if not r_date or not r_time:
                continue
            try:
                target_dt = datetime.datetime.strptime(f"{r_date} {r_time}", "%Y-%m-%d %H:%M")
                if ref.tzinfo is not None:
                    target_dt = target_dt.replace(tzinfo=ref.tzinfo)
            except ValueError:
                continue
            delta_secs = (target_dt - ref).total_seconds()
            if 0 < delta_secs <= lead_secs:
                rem["upcoming_notified_at"] = ref.isoformat(timespec="seconds")
                copy_item = dict(rem)
                copy_item["minutes_until"] = max(1, int((delta_secs + 59) // 60))
                upcoming.append(copy_item)
                changed = True
        if changed:
            _save_store(store, persona)
    return upcoming


def manage_task(
    action: str = "list",
    title: str = "",
    priority: str = "",
    due_date: str = "",
    notes: str = "",
    task_id: str = "",
    completed: Optional[bool] = None,
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> dict[str, Any]:
    ref = _now_brasilia(now)
    act = str(action or "list").strip().lower()

    with _AGENDA_LOCK:
        store = _load_store(persona)
        if _prune_expired_completed(store, ref):
            _save_store(store, persona)
        tasks: list[dict[str, Any]] = store["tasks"]

        if act in ("list", "get"):
            return {"status": "ok", "tasks": tasks}

        if act in ("create", "add"):
            clean_title = str(title or "").strip()
            if not clean_title:
                return {
                    "status": "missing_info",
                    "missing_fields": ["title"],
                    "ask_user": "Qual é o título ou descrição da tarefa que devo adicionar?",
                }
            prio_low = _normalize_text(priority or "media")
            if prio_low not in ("alta", "media", "baixa"):
                prio_low = "media"
            norm_due = parse_date_string(due_date, now=ref) if due_date else ""
            task = {
                "id": f"tsk_{uuid.uuid4().hex[:10]}",
                "title": clean_title,
                "priority": prio_low,
                "due_date": norm_due,
                "notes": str(notes or "").strip(),
                "completed": False,
                "completed_at": "",
                "created_at": ref.isoformat(timespec="seconds"),
            }
            tasks.append(task)
            _save_store(store, persona)
            return {"status": "created", "task": task}

        target = None
        for t in tasks:
            if (task_id and t.get("id") == task_id) or (
                title and _normalize_text(t.get("title", "")) == _normalize_text(title)
            ):
                target = t
                break

        if act in ("toggle", "complete", "update"):
            if not target:
                return {"status": "not_found", "task_id": task_id, "title": title}
            prev_completed = bool(target.get("completed"))
            if completed is not None:
                target["completed"] = bool(completed)
            elif act == "complete":
                target["completed"] = True
            elif act == "toggle":
                target["completed"] = not prev_completed
            if target.get("completed"):
                if not prev_completed or not target.get("completed_at"):
                    target["completed_at"] = ref.isoformat(timespec="seconds")
            else:
                target["completed_at"] = ""
            if act == "update" and priority and _normalize_text(priority) in ("alta", "media", "baixa"):
                target["priority"] = _normalize_text(priority)
            if due_date:
                parsed = parse_date_string(due_date, now=ref)
                if parsed:
                    target["due_date"] = parsed
            _save_store(store, persona)
            return {"status": "updated", "task": target}

        if act in ("delete", "remove", "apagar", "excluir", "remover"):
            if not target:
                return {"status": "not_found", "task_id": task_id, "title": title}
            store["tasks"] = [t for t in tasks if t.get("id") != target.get("id")]
            _save_store(store, persona)
            return {"status": "deleted", "id": target.get("id")}

    return {"status": "error", "message": f"Ação de tarefa desconhecida: {action}"}


def _coerce_items(items: Any) -> list[str]:
    if isinstance(items, (list, tuple)):
        return [str(x).strip() for x in items if str(x).strip()]
    if isinstance(items, str):
        raw = items.strip()
        if not raw:
            return []
        if "\n" in raw:
            return [line.strip(" -•\t") for line in raw.splitlines() if line.strip(" -•\t")]
        return [part.strip() for part in raw.split(",") if part.strip()]
    return []


def manage_list(
    action: str = "list_all",
    list_name: str = "",
    list_id: str = "",
    items: Any = None,
    item_text: str = "",
    item_index: Optional[int] = None,
    category: str = "geral",
    allow_empty: bool = False,
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
    checked: Optional[bool] = None,
) -> dict[str, Any]:
    ref = _now_brasilia(now)
    act = str(action or "list_all").strip().lower()

    with _AGENDA_LOCK:
        store = _load_store(persona)
        lists: list[dict[str, Any]] = store["lists"]

        if act in ("list_all", "list"):
            return {"status": "ok", "lists": lists}

        def _find_list() -> Optional[dict[str, Any]]:
            for lst in lists:
                if list_id and lst.get("id") == list_id:
                    return lst
                if list_name and _normalize_text(lst.get("name", "")) == _normalize_text(list_name):
                    return lst
            return None

        if act == "get":
            found = _find_list()
            return {"status": "ok", "list": found} if found else {"status": "not_found", "list_name": list_name}

        if act == "create":
            clean_name = str(list_name or "").strip()
            if not clean_name:
                return {
                    "status": "missing_info",
                    "missing_fields": ["list_name"],
                    "ask_user": "Qual nome você quer dar para essa lista (ex.: Compras, Viagem, Estudos)?",
                }
            parsed_items = _coerce_items(items)
            if item_text and str(item_text).strip():
                parsed_items.append(str(item_text).strip())
            if not parsed_items and not allow_empty:
                return {
                    "status": "needs_items",
                    "list_name": clean_name,
                    "ask_user": (
                        f"Posso criar a lista '{clean_name}' agora. Quais itens você gostaria de colocar nela "
                        "(ou prefere que eu sugira uma base inicial para revisarmos juntos)?"
                    ),
                }
            existing = _find_list()
            if existing is not None:
                for txt in parsed_items:
                    existing["items"].append({"id": f"itm_{uuid.uuid4().hex[:8]}", "text": txt, "checked": False})
                existing["updated_at"] = ref.isoformat(timespec="seconds")
                _save_store(store, persona)
                return {"status": "updated", "list": existing}

            new_list = {
                "id": f"lst_{uuid.uuid4().hex[:10]}",
                "name": clean_name,
                "category": str(category or "geral").strip().lower() or "geral",
                "items": [{"id": f"itm_{uuid.uuid4().hex[:8]}", "text": txt, "checked": False} for txt in parsed_items],
                "created_at": ref.isoformat(timespec="seconds"),
                "updated_at": ref.isoformat(timespec="seconds"),
            }
            lists.append(new_list)
            _save_store(store, persona)
            return {"status": "created", "list": new_list}

        target = _find_list()
        if not target:
            clean_name = str(list_name or "").strip()
            if act in ("add_items", "add_item") and clean_name:
                new_items = _coerce_items(items)
                if item_text and str(item_text).strip():
                    new_items.append(str(item_text).strip())
                if not new_items:
                    return {
                        "status": "missing_info",
                        "missing_fields": ["items"],
                        "ask_user": f"Quais itens você quer adicionar na lista '{clean_name}'?",
                    }
                new_list = {
                    "id": f"lst_{uuid.uuid4().hex[:10]}",
                    "name": clean_name,
                    "category": str(category or "geral").strip().lower() or "geral",
                    "items": [{"id": f"itm_{uuid.uuid4().hex[:8]}", "text": txt, "checked": False} for txt in new_items],
                    "created_at": ref.isoformat(timespec="seconds"),
                    "updated_at": ref.isoformat(timespec="seconds"),
                }
                lists.append(new_list)
                _save_store(store, persona)
                return {"status": "created", "list": new_list}
            return {"status": "not_found", "list_name": list_name, "list_id": list_id}

        if act in ("add_items", "add_item"):
            new_items = _coerce_items(items)
            if item_text and str(item_text).strip():
                new_items.append(str(item_text).strip())
            if not new_items:
                return {
                    "status": "missing_info",
                    "missing_fields": ["items"],
                    "ask_user": f"Quais itens você quer adicionar na lista '{target['name']}'?",
                }
            for txt in new_items:
                target["items"].append({"id": f"itm_{uuid.uuid4().hex[:8]}", "text": txt, "checked": False})
            target["updated_at"] = ref.isoformat(timespec="seconds")
            _save_store(store, persona)
            return {"status": "updated", "list": target}

        if act == "toggle_item":
            idx = _resolve_item_index(target["items"], item_index, item_text)
            if idx is None:
                return {"status": "not_found", "message": "Item não encontrado na lista."}
            target["items"][idx]["checked"] = not bool(target["items"][idx].get("checked"))
            target["updated_at"] = ref.isoformat(timespec="seconds")
            _save_store(store, persona)
            return {"status": "updated", "list": target}

        if act in ("toggle_all", "complete_all"):
            if checked is not None:
                new_checked = bool(checked)
            elif act == "complete_all":
                new_checked = True
            else:
                new_checked = not all(bool(i.get("checked")) for i in target.get("items", []))
            for it in target.get("items", []):
                it["checked"] = new_checked
            target["updated_at"] = ref.isoformat(timespec="seconds")
            _save_store(store, persona)
            return {"status": "updated", "list": target}

        if act in ("remove_item", "delete_item", "apagar_item", "excluir_item"):
            idx = _resolve_item_index(target["items"], item_index, item_text)
            if idx is None:
                return {"status": "not_found", "message": "Item não encontrado na lista."}
            target["items"].pop(idx)
            target["updated_at"] = ref.isoformat(timespec="seconds")
            _save_store(store, persona)
            return {"status": "updated", "list": target}

        if act in ("delete_list", "remove_list", "delete", "remove", "apagar", "excluir"):
            store["lists"] = [lst for lst in lists if lst.get("id") != target.get("id")]
            _save_store(store, persona)
            return {"status": "deleted", "id": target.get("id")}

    return {"status": "error", "message": f"Ação de lista desconhecida: {action}"}


def _resolve_item_index(items: list[dict[str, Any]], item_index: Optional[int], item_text: str) -> Optional[int]:
    if item_index is not None:
        try:
            idx = int(item_index)
            if 0 <= idx < len(items):
                return idx
        except (TypeError, ValueError):
            pass
    if item_text:
        needle = _normalize_text(item_text)
        for idx, it in enumerate(items):
            if _normalize_text(it.get("text", "")) == needle:
                return idx
        if len(needle) >= 2:
            for idx, it in enumerate(items):
                if needle in _normalize_text(it.get("text", "")):
                    return idx
    return None


def get_agenda_overview(
    date: str = "",
    persona: Optional[str] = None,
    now: Optional[datetime.datetime] = None,
) -> dict[str, Any]:
    ref = _now_brasilia(now)
    filter_date = parse_date_string(date, now=ref) if date else ""
    with _AGENDA_LOCK:
        store = _load_store(persona)
        if _prune_expired_completed(store, ref):
            _save_store(store, persona)
    reminders = list(store["reminders"])
    if filter_date:
        reminders = [r for r in reminders if r.get("date") == filter_date]
    today_str = ref.strftime("%Y-%m-%d")
    pending_today = sum(
        1 for r in store["reminders"] if not r.get("completed") and r.get("date") == today_str
    )
    upcoming_count = sum(
        1 for r in store["reminders"] if not r.get("completed") and r.get("date") and r.get("date") > today_str
    )
    return {
        "persona": _current_persona(persona),
        "today": today_str,
        "now_time": ref.strftime("%H:%M"),
        "pending_today_count": pending_today,
        "upcoming_count": upcoming_count,
        "reminders": reminders,
        "tasks": list(store["tasks"]),
        "lists": list(store["lists"]),
    }
