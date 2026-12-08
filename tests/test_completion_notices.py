import unittest
import tempfile
import threading
from unittest.mock import patch

import elo_memory
import elo_process_watchdog
import elo_subagent_engine
import ws_server


class FileActionNoticeTests(unittest.TestCase):
    def test_approved_operations_announce_the_result_in_the_chat(self):
        text = ws_server._file_action_chat_notice('approve', {
            'ok': True, 'message': '2 opera\u00e7\u00f5es conclu\u00eddas.',
            'history': [{'action': 'move', 'label': 'a.py'}, {'action': 'delete', 'label': 'b.txt'}],
        })
        self.assertIn('Conclu\u00eddo', text)
        self.assertIn('Movido: a.py', text)
        self.assertIn('Exclu\u00eddo: b.txt', text)
        self.assertIn('desfazer', text)

    def test_long_batches_are_summarised(self):
        history = [{'action': 'move', 'label': f'f{index}.py'} for index in range(9)]
        text = ws_server._file_action_chat_notice('approve', {'ok': True, 'message': '9 conclu\u00eddas.', 'history': history})
        self.assertIn('f4.py', text)
        self.assertNotIn('f5.py', text)
        self.assertIn('e mais 4', text)

    def test_failures_and_cancellations_are_announced(self):
        failed = ws_server._file_action_chat_notice('approve', {'ok': False, 'error': 'O destino j\u00e1 existe.'})
        self.assertIn('N\u00e3o foi poss\u00edvel aplicar', failed)
        self.assertIn('O destino j\u00e1 existe.', failed)
        cancelled = ws_server._file_action_chat_notice(
            'cancel', {'ok': True, 'message': 'Opera\u00e7\u00e3o cancelada; nenhum arquivo foi alterado.'})
        self.assertIn('nenhum arquivo foi alterado', cancelled)
        undone = ws_server._file_action_chat_notice('undo', {'ok': False, 'error': 'destino ocupado'})
        self.assertIn('desfazer a opera\u00e7\u00e3o', undone)


class BackgroundTaskNoticeTests(unittest.TestCase):
    def setUp(self):
        elo_process_watchdog.reset_for_testing()
        self.addCleanup(elo_process_watchdog.reset_for_testing)

    def _run(self, exit_code, output):
        events = []
        with patch.object(ws_server, 'send_event', side_effect=events.append):
            ws_server._register_background_task_notices()
            task_id = elo_process_watchdog.register_task(name='Build', command='npm run build', pid=1)
            elo_process_watchdog.mark_task_completed(task_id, exit_code=exit_code, final_output=output)
        return [event for event in events if event.get('type') == 'chat_injected']

    def test_completion_reaches_the_chat(self):
        chat = self._run(0, 'built')
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]['role'], 'assistant')
        self.assertIn('terminou com sucesso', chat[0]['text'])
        self.assertNotIn('built', chat[0]['text'])

    def test_failure_includes_the_last_output(self):
        chat = self._run(2, 'Traceback: boom')
        self.assertEqual(len(chat), 1)
        self.assertIn('falhou', chat[0]['text'])
        self.assertIn('boom', chat[0]['text'])


class SubagentNoticeTests(unittest.TestCase):
    def setUp(self):
        ws_server._subagent_notified_ids.clear()
        self.addCleanup(ws_server._subagent_notified_ids.clear)

    def _emit(self, **overrides):
        payload = {
            'type': 'subagent_hud', 'task_id': 't1', 'prompt': 'Criar um site',
            'agent_type': 'codex', 'status': 'completed', 'output_tail': '',
        }
        payload.update(overrides)
        events = []
        with patch.object(ws_server, 'send_event', side_effect=events.append):
            ws_server._subagent_hud_with_chat_notice(payload)
        return events

    @staticmethod
    def _chat(events):
        return [event for event in events if event.get('type') == 'chat_injected']

    def test_running_updates_only_the_hud(self):
        events = self._emit(status='running')
        self.assertEqual([event['type'] for event in events], ['subagent_hud'])

    def test_completion_reaches_the_chat_once(self):
        chat = self._chat(self._emit())
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]['role'], 'assistant')
        self.assertIn('terminou com sucesso', chat[0]['text'])
        self.assertIn('Criar um site', chat[0]['text'])
        self.assertEqual(self._chat(self._emit()), [])

    def test_failure_includes_the_last_output(self):
        chat = self._chat(self._emit(status='failed', output_tail='Codex offline'))
        self.assertEqual(len(chat), 1)
        self.assertIn('falhou', chat[0]['text'])
        self.assertIn('Codex offline', chat[0]['text'])


class PersonaRoutingTests(unittest.TestCase):
    """Regressao: avisos enviados fora do turno do chat (handler HTTP, threads de segundo plano)
    caiam na persona padrao 'elo' e sumiam para quem usa a JINX."""

    def setUp(self):
        self.seen = []

        def fake_send(event):
            self.seen.append((elo_memory.current_persona(), event))

        patcher = patch.object(ws_server, 'send_event', side_effect=fake_send)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_send_event_as_uses_the_requested_persona(self):
        ws_server._send_event_as('jinx', {'type': 'chat_injected'})
        self.assertEqual(self.seen[0][0], 'jinx')
        self.assertEqual(elo_memory.current_persona(), 'elo')

    def test_send_event_as_without_persona_follows_the_active_screen_persona(self):
        # Caso do clique em "aprovar": o handler HTTP nao tem persona propria.
        with patch.object(ws_server, 'get_active_persona', return_value='jinx'):
            ws_server._send_event_as(None, {'type': 'chat_injected'})
        self.assertEqual(self.seen[0][0], 'jinx')

    def test_watchdog_notice_returns_to_the_persona_that_started_the_task(self):
        elo_process_watchdog.reset_for_testing()
        self.addCleanup(elo_process_watchdog.reset_for_testing)
        ws_server._register_background_task_notices()
        with elo_memory.persona_scope('jinx'):
            task_id = elo_process_watchdog.register_task(name='Build', command='npm run build', pid=1)
        # Conclui fora do escopo da persona, como faria o monitor de travamento.
        elo_process_watchdog.mark_task_completed(task_id, exit_code=0, final_output='ok')
        chat = [(persona, event) for persona, event in self.seen if event.get('type') == 'chat_injected']
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0][0], 'jinx')

    def test_subagent_worker_thread_keeps_the_dispatching_persona(self):
        seen_in_worker = {}
        done = threading.Event()

        def worker(task_id, plan):
            seen_in_worker['persona'] = elo_memory.current_persona()
            done.set()

        with tempfile.TemporaryDirectory() as project_dir, elo_memory.persona_scope('jinx'):
            elo_subagent_engine.dispatch_subagent_task(
                prompt='Teste de persona do subagente', project_dir=project_dir, _worker_fn=worker)
            self.assertTrue(done.wait(5))
        self.assertEqual(seen_in_worker['persona'], 'jinx')


if __name__ == '__main__':
    unittest.main()
