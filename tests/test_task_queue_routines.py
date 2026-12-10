import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from elo_task_queue import TaskQueue


class RoutineScheduleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tasks.json"
        self.queue = TaskQueue(self.path, None)

    @patch("elo_task_queue.threading.Thread")
    def test_due_routines_respect_frequency_and_only_run_once_per_day(self, _thread):
        self.path.write_text(json.dumps({"tasks": [], "routines": [{
            "id": "legacy", "persona": "elo", "name": "Diária antiga", "query": "termo",
            "schedule": "08:00", "enabled": True, "last_date": "",
        }]}), encoding="utf-8")
        self.queue = TaskQueue(self.path, None)
        self.queue.create_routine("elo", "Dias úteis", "termo", "08:00", "weekdays")
        self.queue.create_routine("elo", "Aos sábados", "termo", "08:00", "weekly", 5)
        self.queue.create_routine("elo", "Manual", "termo", "")

        saturday = datetime(2026, 12, 12, 8, 0)
        self.assertEqual(self.queue.run_due_routines(saturday), 2)
        self.assertEqual(self.queue.run_due_routines(saturday), 0)
        self.assertEqual(self.queue.run_due_routines(datetime(2026, 12, 14, 8, 0)), 2)
        self.assertEqual(
            [row["routine_name"] for row in self.queue.list("elo")],
            ["Dias úteis", "Diária antiga", "Aos sábados", "Diária antiga"],
        )

    def test_edit_preserves_pause_and_keeps_personas_isolated(self):
        routine_id = self.queue.create_routine("jinx", "Antes", "termo", "08:00")
        self.queue.set_routine_enabled("jinx", routine_id, False)
        with self.assertRaises(ValueError):
            self.queue.update_routine("elo", routine_id, "Depois", "busca", "09:00", "weekly", 0)
        with self.assertRaises(ValueError):
            self.queue.update_routine("jinx", routine_id, "Depois", "busca", "09:00", "weekly", True)

        self.queue.update_routine("jinx", routine_id, "Depois", "busca", "09:00", "weekly", 0)
        routine, = TaskQueue(self.path, None).list_routines("jinx")
        self.assertEqual((routine["name"], routine["frequency"], routine["weekday"]), ("Depois", "weekly", 0))
        self.assertFalse(routine["enabled"])
