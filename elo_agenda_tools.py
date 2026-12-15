"""Operações da agenda e notificações de alterações confirmadas."""

import json
from typing import Any, Callable, Optional


def schedule_agenda_reminder(
    title: str,
    date: str = "",
    time: str = "",
    theme: str = "",
    notes: str = "",
    *,
    notify: Callable,
) -> str:
    import elo_agenda

    result = elo_agenda.add_reminder(
        title=title,
        date=date,
        time=time,
        theme=theme,
        notes=notes,
    )
    if result.get("status") == "created":
        notify("reminder_created", {"reminder": result["reminder"]})
    return json.dumps(result, ensure_ascii=False)


def manage_agenda_reminder(
    action: str = "list",
    reminder_id: str = "",
    title: str = "",
    date: str = "",
    time: str = "",
    completed: Optional[bool] = None,
    *,
    notify: Callable,
) -> str:
    import elo_agenda

    result = elo_agenda.manage_reminder(
        action=action,
        reminder_id=reminder_id,
        title=title,
        date=date,
        time=time,
        completed=completed,
    )
    if result.get("status") in ("deleted", "updated"):
        notify("reminders_updated", result)
    return json.dumps(result, ensure_ascii=False)


def manage_agenda_tasks(
    action: str = "list",
    title: str = "",
    priority: str = "",
    due_date: str = "",
    notes: str = "",
    task_id: str = "",
    completed: Optional[bool] = None,
    *,
    notify: Callable,
) -> str:
    import elo_agenda

    result = elo_agenda.manage_task(
        action=action,
        title=title,
        priority=priority,
        due_date=due_date,
        notes=notes,
        task_id=task_id,
        completed=completed,
    )
    if result.get("status") in ("created", "updated", "deleted"):
        notify("tasks_updated", result)
    return json.dumps(result, ensure_ascii=False)


def manage_user_list(
    action: str = "list_all",
    list_name: str = "",
    items: Any = None,
    item_text: str = "",
    item_index: Optional[int] = None,
    category: str = "geral",
    *,
    notify: Callable,
) -> str:
    import elo_agenda

    result = elo_agenda.manage_list(
        action=action,
        list_name=list_name,
        items=items,
        item_text=item_text,
        item_index=item_index,
        category=category,
    )
    if result.get("status") in ("created", "updated", "deleted"):
        notify("lists_updated", result)
    return json.dumps(result, ensure_ascii=False)


def list_agenda_overview(date: str = "") -> str:
    import elo_agenda

    overview = elo_agenda.get_agenda_overview(date=date)
    return json.dumps(overview, ensure_ascii=False)


def open_agenda_panel(open_drawer: bool = True, tab: str = "calendar", *, on_hud: Callable | None) -> str:
    clean_tab = str(tab or "calendar").strip().lower()
    if clean_tab not in ("calendar", "tasks", "lists"):
        clean_tab = "calendar"
    if on_hud is not None:
        try:
            on_hud(bool(open_drawer), clean_tab)
        except Exception:
            pass
    return json.dumps(
        {
            "ok": True,
            "open": bool(open_drawer),
            "tab": clean_tab,
            "message": "Painel de Lembranças e Calendário atualizado na interface.",
        },
        ensure_ascii=False,
    )
