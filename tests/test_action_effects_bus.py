import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(os.environ.get('ELO_TEST_ROOT', str(Path(__file__).resolve().parents[1])))
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


class ActionEffectsBusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='elo-fx-')
        self.data = Path(self.temp.name) / 'Data'
        self.desktop = Path(self.temp.name) / 'Desktop'
        self.data.mkdir(parents=True, exist_ok=True)
        self.desktop.mkdir(parents=True, exist_ok=True)
        test_env = {'ELO_DATA_DIR': str(self.data)}
        if os.name == 'nt' and os.environ.get('SYSTEMROOT'):
            test_env['SYSTEMROOT'] = os.environ['SYSTEMROOT']
        self.env = patch.dict(os.environ, test_env, clear=True)
        self.env.start()
        self._saved_modules = {
            name: sys.modules.pop(name, None)
            for name in ('elo_config', 'secret_store', 'commercial_paths', 'tool_policy', 'elo_tools')
        }
        import elo_config
        import elo_tools
        self.config = elo_config
        self.tools = elo_tools
        self.tools.DESKTOP_PATH = self.desktop
        self.config.save_config({
            'permissions': {'files': True, 'internet': False, 'browser': False, 'computer': False, 'terminal': False, 'media': False},
            'allowed_paths': [str(self.desktop)],
        })

    def tearDown(self):
        for name, mod in self._saved_modules.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        self.env.stop()
        self.temp.cleanup()

    def test_action_effects_config_defaults_and_persistence(self):
        cfg = self.config.get_config()
        self.assertEqual(cfg['action_effects'], {'enabled': True, 'intensity': 'medium', 'show_filename': True})
        updated = self.config.save_config({'action_effects': {'enabled': False, 'intensity': 'high', 'show_filename': False}})
        self.assertEqual(updated['action_effects'], {'enabled': False, 'intensity': 'high', 'show_filename': False})
        with self.assertRaises(ValueError):
            self.config.save_config({'action_effects': {'intensity': 'extreme'}})

    def test_file_tools_emit_privacy_safe_effects_for_all_operations(self):
        import ws_server
        events = []

        with patch.object(ws_server, 'send_event', side_effect=lambda ev: events.append(ev)):
            res_folder = self.tools.create_folder(str(self.desktop / 'Projetos_Teste'))
            self.assertIn('Sucesso', res_folder)

            res_file = self.tools.create_file(str(self.desktop / 'notas.txt'), 'olá mundo')
            self.assertIn('Sucesso', res_file)

            res_rename = self.tools.move_or_rename(
                str(self.desktop / 'notas.txt'),
                str(self.desktop / 'ata_final.txt'),
            )
            self.assertIn('confirmação', res_rename.lower())
            import elo_file_guard
            pending = elo_file_guard.get_pending_plan()
            self.assertTrue(elo_file_guard.approve_file_action_plan(pending['id'])['ok'])

            res_copy = self.tools.copy_file_or_folder(
                str(self.desktop / 'ata_final.txt'),
                str(self.desktop / 'ata_copia.txt'),
            )
            self.assertIn('Sucesso', res_copy)

            res_move = self.tools.move_or_rename(
                str(self.desktop / 'ata_final.txt'),
                str(self.desktop / 'Projetos_Teste'),
            )
            self.assertIn('confirmação', res_move.lower())
            pending = elo_file_guard.get_pending_plan()
            self.assertTrue(elo_file_guard.approve_file_action_plan(pending['id'])['ok'])

            res_doc = self.tools.create_document('Resumo Executivo', '# Título\nLinha 1', format='html', open_after=False)
            self.assertIn('DOCUMENTO CRIADO', res_doc)

            res_del = self.tools.delete_file_or_folder(str(self.desktop / 'ata_copia.txt'))
            self.assertIn('confirmação', res_del.lower())
            pending = elo_file_guard.get_pending_plan()
            self.assertTrue(elo_file_guard.approve_file_action_plan(pending['id'])['ok'])

            # Falha: mover origem inexistente
            res_fail = self.tools.move_or_rename(
                str(self.desktop / 'nao_existe.txt'),
                str(self.desktop / 'Projetos_Teste'),
            )
            self.assertTrue(res_fail.startswith('Erro'))

        fx_events = [e for e in events if e.get('type') == 'file_action_effect']
        summary = [(e.get('event'), e.get('action'), e.get('name')) for e in fx_events]
        self.assertIn(('action.succeeded', 'create_folder', 'Projetos_Teste'), summary)
        self.assertIn(('action.succeeded', 'create_file', 'notas.txt'), summary)
        self.assertIn(('action.started', 'rename', 'ata_final.txt'), summary)
        self.assertIn(('action.succeeded', 'copy', 'ata_final.txt'), summary)
        self.assertIn(('action.started', 'move', 'ata_final.txt'), summary)
        self.assertIn(('action.started', 'create_document', 'resumo_executivo.html'), summary)
        self.assertIn(('action.succeeded', 'create_document', 'resumo_executivo.html'), summary)
        self.assertIn(('action.started', 'delete', 'ata_copia.txt'), summary)
        self.assertIn(('action.failed', 'move', 'nao_existe.txt'), summary)

        rename_ev = next(e for e in fx_events if e.get('action') == 'rename')
        self.assertEqual(rename_ev.get('old_name'), 'notas.txt')

        # Garante zero vazamento de caminhos completos em qualquer evento de efeito
        for ev in fx_events:
            for field in ('name', 'old_name'):
                val = str(ev.get(field, ''))
                self.assertNotIn('\\', val)
                self.assertNotIn('/', val)
                self.assertNotIn(str(self.desktop), val)
                self.assertNotIn(':', val)

    def test_tool_hook_emits_extended_agent_action_effects_with_privacy_sanitization(self):
        import ws_server
        self.config.save_config({
            'permissions': {'files': True, 'internet': True, 'browser': False, 'computer': True, 'terminal': False, 'media': False},
            'allowed_paths': [str(self.desktop)],
        })
        sample_file = self.desktop / 'relatorio.txt'
        sample_file.write_text('linha 1\nlinha 2\n', encoding='utf-8')
        events = []

        with patch.object(ws_server, 'send_event', side_effect=lambda ev: events.append(ev)):
            read_out = self.tools.read_file(str(sample_file))
            self.assertIn('linha 1', read_out)
            edit_out = self.tools.replace_in_file(str(sample_file), 'linha 2', 'linha 2 editada')
            self.assertIn('Sucesso', edit_out)
            hw_out = self.tools.get_pc_hardware_telemetry(include_servers=False)
            self.assertTrue(len(hw_out) > 0)

        fx_events = [e for e in events if e.get('type') == 'file_action_effect']
        pairs = {(e.get('event'), e.get('action'), e.get('name')) for e in fx_events}
        self.assertIn(('action.started', 'read_file', 'relatorio.txt'), pairs)
        self.assertIn(('action.succeeded', 'read_file', 'relatorio.txt'), pairs)
        self.assertIn(('action.started', 'edit_file', 'relatorio.txt'), pairs)
        self.assertIn(('action.succeeded', 'edit_file', 'relatorio.txt'), pairs)
        self.assertTrue(
            ('action.started', 'hardware_telemetry', 'Hardware do PC') in pairs
            or ('action.started', 'system_diag', 'Hardware do PC') in pairs
        )
        self.assertTrue(
            ('action.succeeded', 'hardware_telemetry', 'Hardware do PC') in pairs
            or ('action.succeeded', 'system_diag', 'Hardware do PC') in pairs
        )

        for ev in fx_events:
            for field in ('name', 'old_name'):
                val = str(ev.get(field, ''))
                self.assertNotIn('\\', val)
                self.assertNotIn('/', val)
                self.assertNotIn(':', val)


if __name__ == '__main__':
    unittest.main()
