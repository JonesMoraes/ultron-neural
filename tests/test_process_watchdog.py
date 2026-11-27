import time
import unittest


class ProcessWatchdogTests(unittest.TestCase):
    def setUp(self):
        import elo_process_watchdog
        self.watchdog = elo_process_watchdog
        self.watchdog.reset_for_testing()

    def test_register_and_complete_task(self):
        """Verifica se o watchdog registra tarefa e notifica conclusão."""
        notified = []

        def on_notify(msg, task_info):
            notified.append((msg, task_info))

        self.watchdog.set_notification_callback(on_notify)

        task_id = self.watchdog.register_task(
            name="Build Frontend Vite",
            command="npm run build",
            pid=1234,
        )

        active = self.watchdog.get_active_tasks()
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["task_id"], task_id)
        self.assertEqual(active[0]["status"], "running")

        # Completa a tarefa com sucesso
        self.watchdog.mark_task_completed(task_id, exit_code=0, final_output="built in 2.4s")

        active_after = self.watchdog.get_active_tasks()
        self.assertEqual(len(active_after), 0)

        # Confirma notificação
        self.assertEqual(len(notified), 1)
        self.assertIn("terminou com sucesso", notified[0][0])
        self.assertEqual(notified[0][1]["exit_code"], 0)

    def test_task_failure_notification(self):
        """Verifica se o watchdog notifica falha de processo com erro."""
        notified = []
        self.watchdog.set_notification_callback(lambda msg, info: notified.append((msg, info)))

        task_id = self.watchdog.register_task(
            name="Suíte de Testes",
            command="pytest",
        )
        self.watchdog.mark_task_completed(task_id, exit_code=1, final_output="AssertionError: 2 != 1")

        self.assertEqual(len(notified), 1)
        self.assertIn("falhou com código 1", notified[0][0])

    def test_stalled_task_detection(self):
        """Verifica detecção de tarefa travada aguardando confirmação humana."""
        task_id = self.watchdog.register_task(
            name="Deploy Servidor",
            command="ssh deploy.sh",
            stall_timeout_seconds=0.1,  # timeout rápido para teste
        )
        time.sleep(0.15)
        stalled = self.watchdog.check_stalled_tasks()
        self.assertEqual(len(stalled), 1)
        self.assertEqual(stalled[0]["task_id"], task_id)
        self.assertEqual(stalled[0]["status"], "stalled")

    def test_format_watchdog_report(self):
        """Verifica relatório textual formatado para o Elo falar ou projetar no chat."""
        self.watchdog.register_task("Compilador PyInstaller", "pyinstaller ultron.spec")
        report = self.watchdog.format_watchdog_report()
        self.assertIn("Sentinela de Processos", report)
        self.assertIn("Compilador PyInstaller", report)


if __name__ == "__main__":
    unittest.main()
