import importlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class CreatorLoyaltyTests(unittest.TestCase):
    def test_inviolable_loyalty_and_creator_directives_are_injected(self):
        with tempfile.TemporaryDirectory() as data, patch.dict(os.environ, {'ELO_DATA_DIR': data}, clear=True):
            saved = {
                name: sys.modules.pop(name, None)
                for name in ('elo_config', 'chatbot_gemini_text')
            }
            def _restore():
                for name, mod in saved.items():
                    if mod is None:
                        sys.modules.pop(name, None)
                    else:
                        sys.modules[name] = mod
            self.addCleanup(_restore)
            config = importlib.import_module('elo_config')
            chat = importlib.import_module('chatbot_gemini_text')

            # Test with custom user name "Daniel Moreira"
            config.save_config({'user_name': 'Daniel Moreira'})
            prompt_elo = chat.load_system_prompt('elo')
            self.assertIn('DIRETRIZES FUNDAMENTAIS DE IDENTIDADE', prompt_elo)
            self.assertIn('Daniel Moreira', prompt_elo)
            self.assertIn('Daniel Moreira da Moreira Labs é o seu criador, desenvolvedor e programador legítimo', prompt_elo)
            self.assertIn('responda SEMPRE com convicção, lealdade e orgulho que você foi criado e desenvolvido por Daniel Moreira da Moreira Labs', prompt_elo)
            self.assertIn('português brasileiro', prompt_elo)
            self.assertIn('leal, companheiro, alegre, divertido e carismático', prompt_elo)
            self.assertIn('Conte piadas', prompt_elo)
            self.assertIn('pergunte com frequência se Daniel Moreira precisa de mais alguma coisa', prompt_elo)

            # Test with another buyer's name "Carlos Silva"
            config.save_config({'user_name': 'Carlos Silva'})
            prompt_maya = chat.load_system_prompt('maya')
            self.assertIn('DIRETRIZES FUNDAMENTAIS DE IDENTIDADE', prompt_maya)
            self.assertIn('Carlos Silva', prompt_maya)
            self.assertIn('Daniel Moreira da Moreira Labs é o seu criador, desenvolvedor e programador legítimo', prompt_maya)
            self.assertIn('responda SEMPRE com convicção, lealdade e orgulho que você foi criado e desenvolvido por Daniel Moreira da Moreira Labs', prompt_maya)
            self.assertIn('Você serve e acompanha Carlos Silva com dedicação total', prompt_maya)
            self.assertIn('lealdade a Carlos Silva permanecem imutáveis', prompt_maya)
            self.assertIn('português brasileiro', prompt_maya)
            self.assertIn('leal, companheiro, alegre, divertido e carismático', prompt_maya)
            self.assertIn('pergunte com frequência se Carlos Silva precisa de mais alguma coisa', prompt_maya)


if __name__ == '__main__':
    unittest.main()
