import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class ExtraSkillTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_text_review_preserves_reference_and_tracks_mode(self):
        from extra_skills import preparar_revisao_texto
        original = 'Ana paga R$ 250 até 15/12. "Confirme", escreveu a cliente.'
        for mode in ('reescrever','revisar'):
            result = json.loads(preparar_revisao_texto(original,mode))
            self.assertEqual(result['texto'],original)
            self.assertEqual(result['modo'],mode)
            self.assertIn('datas',result['orientacao'])

    def test_plan_can_be_resumed_and_has_next_step(self):
        from extra_skills import iniciar_plano_tarefa, atualizar_plano_tarefa, retomar_plano_tarefa
        plan = self.root/'task_plan.md'
        with patch('tool_policy.authorize_path', side_effect=lambda value:Path(value).resolve()), patch('elo_memory.get_data_dir', return_value=self.root):
            iniciar_plano_tarefa(str(plan),'Organizar arquivos','["Separar anexos","Conferir documentos"]')
            atualizar_plano_tarefa(str(plan),1,True,'Anexos separados','Havia dois PDFs.')
            info=json.loads(retomar_plano_tarefa())
            self.assertEqual(info['proxima_etapa'], {'numero':2,'descricao':'Conferir documentos'})
            self.assertIn('Anexos separados',info['progresso'])
            self.assertIn('dois PDFs',info['descobertas'])
            self.assertIn('- [x] Separar anexos',plan.read_text(encoding='utf8'))

    def test_conversion_publishes_only_valid_pdf(self):
        from extra_skills import converter_office_para_pdf
        import pymupdf
        source,out=self.root/'source.docx',self.root/'output.pdf'
        source.write_bytes(b'source')
        def render(source,out):
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((50,50),'Converted')
                pdf.save(out)
        with patch('tool_policy.authorize_path',side_effect=lambda value:Path(value).resolve()), patch('extra_skills._find_libreoffice',return_value=None), patch('extra_skills._convert_microsoft',side_effect=render):
            converter_office_para_pdf(str(source),str(out))
            with pymupdf.open(out) as pdf:
                self.assertIn('Converted',pdf[0].get_text())
            with self.assertRaises(FileExistsError):
                converter_office_para_pdf(str(source),str(out))

    def test_pending_plan_is_mentioned_in_startup(self):
        import datetime as dt
        import startup_welcome
        from extra_skills import iniciar_plano_tarefa
        plan = self.root/'pending.md'
        with patch('tool_policy.authorize_path',side_effect=lambda value:Path(value).resolve()), patch('elo_memory.get_data_dir',return_value=self.root), patch('startup_welcome.get_data_dir',return_value=self.root), patch('elo_memory.get_current_session_turns',return_value=[]):
            iniciar_plano_tarefa(str(plan),'Revisar o contrato','["Conferir cláusulas"]')
            startup_welcome.prepare(dt.datetime(2026,11,25,22))
            prompt=startup_welcome.claim('elo')
            self.assertIn('Revisar o contrato',prompt)
            self.assertIn('Conferir cláusulas',prompt)
