import importlib.abc
import importlib.util
import json
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

from PyInstaller.archive.readers import CArchiveReader


app = Path(__file__).resolve().parent.parent
pyz = CArchiveReader(str(app/'ULTRON.exe')).open_embedded_archive('PYZ.pyz')
modules = {'ws_server','elo_reasoning','secret_store'}

class InstalledModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in modules:
            return importlib.util.spec_from_file_location(fullname, app/'_internal'/f'{fullname}.py', loader=self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(pyz.extract(module.__name__), module.__dict__)


sys.meta_path.insert(0, InstalledModules())
from ws_server import _APIOnlyHandler

assert {'office_workflows','mcp_runtime'} <= pyz.toc.keys()
dist = app/'_internal/frontend/dist'
index = (dist/'index.html').read_text(encoding='utf8')
assert 'index-HTZ7x6qY-compact-controls-vault.js' in index and 'compact-controls.css' in index
with ThreadingHTTPServer(('127.0.0.1',0),_APIOnlyHandler) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        for provider in ('openrouter','groq'):
            req = Request(base+'/api/config/reasoning/test-key',
                          data=json.dumps({'provider':provider}).encode(),
                          headers={'Content-Type':'application/json','Origin':base})
            with urlopen(req,timeout=25) as response:
                data = json.load(response)
                assert response.status == 200 and data['ok'] and data['models']
                assert set(data) == {'ok','models'}
                assert all(set(item) == {'id','name'} for item in data['models'])
                print(f'{provider}: HTTP {response.status}; {len(data["models"])} modelos.')
    finally:
        server.shutdown()
