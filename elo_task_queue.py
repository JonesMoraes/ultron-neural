"""Persistent local background queue. Only registered application tasks run here."""
from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from datetime import datetime
from pathlib import Path

import elo_memory
from commercial_paths import get_data_dir

_ACTIVE = {"queued", "running", "cancelling"}
_LOG = logging.getLogger(__name__)


class TaskCancelled(Exception):
    pass


class TaskQueueFull(ValueError):
    pass


class TaskQueue:
    def __init__(self, path: Path, run_task):
        self._path = path
        self._run_task = run_task
        self._lock = threading.RLock()
        self._worker = None
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        # Earlier versions saved the task rows directly as a JSON list.
        self._tasks = state if isinstance(state, list) else state["tasks"]
        self._routines = [] if isinstance(state, list) else state.get("routines", [])
        interrupted = [row for row in self._tasks if row["status"] in _ACTIVE]
        for row in interrupted:
            row["status"] = "interrupted"
        if interrupted:
            self._save(self._tasks)

    def _save(self, rows, routines=None):
        state = {"tasks": rows, "routines": self._routines if routines is None else routines}
        elo_memory._atomic_write_text(self._path, json.dumps(state, ensure_ascii=False, indent=2))

    def _update(self, task_id, **changes):
        rows = [dict(row, **changes) if row["id"] == task_id else row for row in self._tasks]
        self._save(rows)
        self._tasks = rows

    def list(self, persona):
        with self._lock:
            return [row.copy() for row in reversed(self._tasks) if row["persona"] == persona]

    @staticmethod
    def _validate_query(query):
        query = query.strip()
        if not 1 <= len(query) <= 200:
            raise ValueError("Informe um termo de busca com até 200 caracteres.")
        return query

    def enqueue(self, persona, query):
        return self._enqueue(persona, self._validate_query(query))

    def _enqueue(self, persona, query, routine=None, scheduled_date=None):
        with self._lock:
            own = [row for row in self._tasks if row["persona"] == persona]
            if sum(row["status"] in _ACTIVE for row in own) >= 8:
                raise TaskQueueFull("Há oito tarefas em andamento ou na fila desta persona.")
            task_id = uuid.uuid4().hex
            task = {"id": task_id, "persona": persona, "query": query, "status": "queued", "progress": 0}
            routines = self._routines
            if routine is not None:
                task["routine_name"] = routine["name"]
                changes = {"last_run": datetime.now().astimezone().isoformat(timespec="seconds")}
                if scheduled_date is not None:
                    changes["last_date"] = scheduled_date
                routines = [dict(row, **changes) if row is routine else row for row in routines]
            prune = {row["id"] for row in own if row["status"] not in _ACTIVE}
            keep = {row["id"] for row in own[-19:]}
            rows = [row for row in self._tasks if row["id"] not in prune or row["id"] in keep] + [task]
            self._save(rows, routines)
            self._tasks = rows
            self._routines = routines
            if self._worker is None:
                self._worker = threading.Thread(target=self._drain, daemon=True, name="elo-task-queue")
                self._worker.start()
            return task_id

    def list_routines(self, persona):
        with self._lock:
            return [row.copy() for row in self._routines if row["persona"] == persona]

    def _find_routine(self, persona, routine_id):
        routine = next((row for row in self._routines if row["id"] == routine_id and row["persona"] == persona), None)
        if routine is None:
            raise ValueError("Rotina não encontrada nesta persona.")
        return routine

    def _replace_routines(self, rows):
        self._save(self._tasks, rows)
        self._routines = rows

    def _validate_routine(self, name, query, schedule, frequency, weekday):
        name = name.strip()
        query = self._validate_query(query)
        if not 1 <= len(name) <= 80:
            raise ValueError("Informe um nome com até 80 caracteres.")
        if schedule and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", schedule):
            raise ValueError("Informe um horário no formato HH:MM.")
        if frequency is None:
            frequency = "daily" if schedule else "manual"
        if frequency not in ("manual", "daily", "weekdays", "weekly") or (frequency == "manual") == bool(schedule):
            raise ValueError("Informe uma frequência compatível com o horário da rotina.")
        if frequency == "weekly":
            if type(weekday) is not int or not 0 <= weekday <= 6:
                raise ValueError("Escolha um dia da semana.")
        else:
            weekday = None
        return {"name": name, "query": query, "schedule": schedule, "frequency": frequency, "weekday": weekday}

    def create_routine(self, persona, name, query, schedule, frequency=None, weekday=None):
        fields = self._validate_routine(name, query, schedule, frequency, weekday)
        with self._lock:
            if sum(row["persona"] == persona for row in self._routines) >= 20:
                raise ValueError("Limite de 20 rotinas por persona.")
            routine_id = uuid.uuid4().hex
            self._replace_routines(self._routines + [{
                "id": routine_id, "persona": persona, **fields, "enabled": True, "last_date": "",
            }])
            return routine_id

    def update_routine(self, persona, routine_id, name, query, schedule, frequency=None, weekday=None):
        changes = self._validate_routine(name, query, schedule, frequency, weekday)
        with self._lock:
            routine = self._find_routine(persona, routine_id)
            self._replace_routines([dict(row, **changes) if row is routine else row for row in self._routines])

    def run_routine(self, persona, routine_id):
        with self._lock:
            routine = self._find_routine(persona, routine_id)
            return self._enqueue(persona, routine["query"], routine)

    def set_routine_enabled(self, persona, routine_id, enabled):
        with self._lock:
            routine = self._find_routine(persona, routine_id)
            self._replace_routines([dict(row, enabled=enabled) if row is routine else row for row in self._routines])

    def remove_routine(self, persona, routine_id):
        with self._lock:
            routine = self._find_routine(persona, routine_id)
            self._replace_routines([row for row in self._routines if row is not routine])

    def run_due_routines(self, now):
        clock = now.strftime("%H:%M")
        today = now.date().isoformat()
        started = 0
        with self._lock:
            for routine in self._routines:
                if not routine["enabled"] or routine["schedule"] != clock or routine["last_date"] >= today:
                    continue
                frequency = routine.get("frequency", "daily")
                if frequency == "weekdays" and now.weekday() >= 5:
                    continue
                if frequency == "weekly" and routine.get("weekday") != now.weekday():
                    continue
                try:
                    self._enqueue(routine["persona"], routine["query"], routine, scheduled_date=today)
                except TaskQueueFull:
                    continue
                started += 1
        return started

    def cancel(self, persona, task_id):
        with self._lock:
            task = next((row for row in self._tasks if row["id"] == task_id and row["persona"] == persona), None)
            if task is None:
                raise ValueError("Tarefa não encontrada nesta persona.")
            if task["status"] == "queued":
                self._update(task_id, status="cancelled")
            elif task["status"] == "running":
                self._update(task_id, status="cancelling")
            elif task["status"] not in {"cancelling", "cancelled"}:
                raise ValueError("Esta tarefa já terminou.")

    def _progress(self, task_id, percent):
        with self._lock:
            row = next(row for row in self._tasks if row["id"] == task_id)
            if row["status"] == "cancelling":
                raise TaskCancelled()
            row["progress"] = max(row["progress"], min(99, percent))

    def _drain(self):
        while True:
            with self._lock:
                task = next((row for row in self._tasks if row["status"] == "queued"), None)
                if task is None:
                    self._worker = None
                    return
                task_id = task["id"]
                # The persisted queued state already maps to interrupted on restart.
                task["status"] = "running"
            try:
                result = self._run_task(task["persona"], task["query"], lambda percent: self._progress(task_id, percent))
                outcome = {"status": "completed", "progress": 100, "result": result[:6000]}
            except TaskCancelled:
                outcome = {"status": "cancelled"}
            except Exception:
                outcome = {"status": "failed", "error": "Não foi possível concluir a pesquisa na memória."}
            with self._lock:
                current = next(row for row in self._tasks if row["id"] == task_id)
                if current["status"] == "cancelling":
                    outcome = {"status": "cancelled"}
                try:
                    self._update(task_id, **outcome)
                except OSError:
                    _LOG.exception("Falha ao gravar o resultado da fila de tarefas")
                    current.update(status="failed", error="Não foi possível salvar o resultado da tarefa.")


def _search(persona, query, progress):
    with elo_memory.persona_scope(persona):
        return elo_memory.search_memory_in_background(query, progress)


_queues = {}
_queues_lock = threading.Lock()


def get_task_queue():
    path = get_data_dir() / "tasks" / "memory-search.json"
    with _queues_lock:
        if path not in _queues:
            _queues[path] = TaskQueue(path, _search)
        return _queues[path]
