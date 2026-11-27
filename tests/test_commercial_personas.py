import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

class PersonaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, {'ELO_DATA_DIR':self.temp.name}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        saved = {
            name: sys.modules.pop(name, None)
            for name in ('elo_config', 'commercial_paths', 'personas')
        }
        def _restore():
            for name, mod in saved.items():
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod
        self.addCleanup(_restore)
        self.assertTrue((ROOT / 'personas.py').exists(), 'Adaptador de personas ainda não implementado')
        self.personas = importlib.import_module('personas')

    def test_maya_voice_uses_saved_configuration(self):
        import elo_config
        elo_config.save_config({'maya_voice':'Aoede'})
        self.assertEqual(self.personas.persona_voice('maya', 'Enceladus'), 'Aoede')

    def test_maya_prompt_uses_edited_soul(self):
        import elo_config
        elo_config.save_config({'maya_soul':'Sou a assistente personalizada deste comprador.'})
        self.assertIn('assistente personalizada', self.personas.persona_prompt())

    def test_switch_accepts_custom_name_only_after_explicit_request(self):
        import elo_config
        elo_config.save_config({'maya_name':'Aurora'})
        self.assertEqual(self.personas.requested_persona('Troque para Aurora'), 'maya')
        self.assertIsNone(self.personas.requested_persona('Não troque para Aurora'))
        self.assertIsNone(self.personas.requested_persona('Vi a Aurora ontem'))

    def test_persona_route_does_not_accept_arbitrary_files(self):
        self.assertEqual(self.personas.persona_from_path('/?persona=maya'), 'maya')
        self.assertEqual(self.personas.persona_from_path('/?persona=../../private'), 'elo')

    def test_maya_system_prompt_enforces_soft_calm_jovial_voice_across_all_timbres(self):
        import chatbot_gemini_text
        import elo_config
        import json

        voices = json.loads((ROOT / 'voices.json').read_text(encoding='utf-8'))
        elo_config.save_config({'maya_soul': 'Texto livre personalizado pelo usuário.'})
        for sample_voice in ('Kore', 'Zephyr', 'Aoede', voices[-1]['id']):
            elo_config.save_config({'maya_voice': sample_voice})
            prompt = chatbot_gemini_text.load_system_prompt('maya')
            low = prompt.lower()
            self.assertIn('suave', low)
            self.assertIn('calma', low)
            self.assertIn('jovial', low)
            self.assertIn('doce', low)
            self.assertIn('acolhedora', low)
            self.assertIn('aconchegante', low)
            self.assertIn('jovem', low)
            self.assertIn('carinhosa', low)
            self.assertIn('amiga', low)
            self.assertIn('companheira', low)
            self.assertIn(sample_voice.lower(), low)

        maya_soul_disk = (ROOT / 'MAYA_SOUL.md').read_text(encoding='utf-8').lower()
        self.assertIn('suave', maya_soul_disk)
        self.assertIn('jovial', maya_soul_disk)
        self.assertIn('tranquila', maya_soul_disk)
        self.assertIn('jovem', maya_soul_disk)
        self.assertIn('carinhosa', maya_soul_disk)
        self.assertIn('companheira', maya_soul_disk)

    def test_elo_system_prompt_and_soul_convey_natural_youthful_voice_keeping_defaults(self):
        import chatbot_gemini_text
        import elo_config

        cfg = elo_config.get_config()
        self.assertEqual(cfg['voice'], 'Enceladus')
        self.assertEqual(cfg['maya_voice'], 'Zephyr')

        prompt = chatbot_gemini_text.load_system_prompt('elo').lower()
        for word in ('brother', 'parceiro', 'amigo', 'leal', 'timbre natural', 'jovem', 'carismático'):
            self.assertIn(word, prompt)
        self.assertNotIn('voz masculina potente', prompt)

        elo_soul_disk = (ROOT / 'ULTRON_SOUL.md').read_text(encoding='utf-8').lower()
        for word in ('brother', 'parceiro', 'leal', 'timbre natural', 'jovem', 'carismático'):
            self.assertIn(word, elo_soul_disk)

    def test_core_essence_sits_above_editable_soul_with_contagious_voice_no_repetition_and_on_demand_creator(self):
        import chatbot_gemini_text
        import elo_config

        custom_marker = 'SOUL_PERSONALIZADO_PELO_COMPRADOR_XYZ'
        for persona in ('elo', 'maya'):
            field = 'maya_soul' if persona == 'maya' else 'soul'
            elo_config.save_config({field: custom_marker})
            prompt = chatbot_gemini_text.load_system_prompt(persona)
            low = prompt.lower()

            soul_pos = prompt.find(custom_marker)
            vocal_pos = prompt.find('DIRETRIZ VOCAL')
            identity_pos = prompt.find('DIRETRIZES FUNDAMENTAIS DE IDENTIDADE')

            self.assertGreater(soul_pos, 0, f'SOUL editável não encontrado no prompt de {persona}')
            self.assertGreaterEqual(vocal_pos, 0)
            self.assertGreaterEqual(identity_pos, 0)
            self.assertLess(vocal_pos, soul_pos, f'Diretriz vocal deve ficar ACIMA do SOUL editável em {persona}')
            self.assertLess(identity_pos, soul_pos, f'Essência de identidade deve ficar ACIMA do SOUL editável em {persona}')

            self.assertIn('contagiante', low)
            self.assertIn('alegre', low)
            self.assertIn('extrovertid', low)
            self.assertIn('nunca repita', low)
            self.assertIn('somente quando', low)

if __name__ == '__main__':
    unittest.main()
