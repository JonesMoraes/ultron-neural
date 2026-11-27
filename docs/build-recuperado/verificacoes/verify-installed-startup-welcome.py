from PyInstaller.archive.readers import CArchiveReader
from pathlib import Path
import importlib.abc
import importlib.util
import marshal
import sys
import unittest

app = Path(__file__).resolve().parent.parent
archive = CArchiveReader(str(app/'ULTRON.exe'))
pyz = archive.open_embedded_archive('PYZ.pyz')
class InstalledModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {'startup_welcome','ws_server'}:
            return importlib.util.spec_from_file_location(fullname, app/'_internal'/f'{fullname}.py', loader=self)
    def create_module(self, spec):
        return None
    def exec_module(self, module):
        exec(pyz.extract(module.__name__),module.__dict__)
sys.meta_path.insert(0,InstalledModules())
namespace={'__name__':'ultron_desktop_smoke','__file__':str(app/'_internal/elo_desktop_app.py')}
exec(marshal.loads(archive.extract('elo_desktop_app')),namespace)
assert '--autoplay-policy=no-user-gesture-required' in namespace['build_browser_launch_args']('chrome.exe','http://127.0.0.1:13000',app)
assert 'index-HTZ7x6qY-compact-controls-vault-mcp-startup.js' in (app/'_internal/frontend/dist/index.html').read_text(encoding='utf8')
assert {'office_workflows','mcp_runtime','elo_reasoning'} <= pyz.toc.keys()
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_startup_welcome'))
raise SystemExit(not result.wasSuccessful())
