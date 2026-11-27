from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader
import importlib.abc
import importlib.util
import sys
import unittest

app=Path(__file__).resolve().parent.parent
pyz=CArchiveReader(str(app/'ULTRON.exe')).open_embedded_archive('PYZ.pyz')
modules={'extra_skills','elo_tools','startup_welcome','tool_policy'}
class InstalledModules(importlib.abc.MetaPathFinder,importlib.abc.Loader):
    def find_spec(self,fullname,path=None,target=None):
        if fullname in modules:
            return importlib.util.spec_from_file_location(fullname,app/'_internal'/f'{fullname}.py',loader=self)
    def create_module(self,spec):
        return None
    def exec_module(self,module):
        exec(pyz.extract(module.__name__),module.__dict__)
sys.meta_path.insert(0,InstalledModules())

from google import genai
from google.genai.types import FunctionDeclaration
import elo_tools
tool_names={'preparar_revisao_texto','iniciar_plano_tarefa','atualizar_plano_tarefa','retomar_plano_tarefa','converter_office_para_pdf'}
tools={tool.__name__:tool for tool in elo_tools.get_all_tools()}
assert tool_names <= tools.keys()
client=genai.Client(api_key='schema-local-only')
try:
    for name in tool_names:
        declaration=FunctionDeclaration.from_callable(client=client,callable=tools[name],use_json_schema=True)
        assert declaration.name==name and declaration.parameters_json_schema
finally:
    client.close()
assert {'installer_packaging','office_workflows','mcp_runtime','elo_reasoning','win32com.client'} <= pyz.toc.keys()
print('Cinco ferramentas registradas para chat e voz. Esquemas validados sem chamada externa.',flush=True)
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_extra_skills'))
raise SystemExit(not result.wasSuccessful())
