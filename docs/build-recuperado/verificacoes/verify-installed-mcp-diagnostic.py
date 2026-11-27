from PyInstaller.archive.readers import CArchiveReader
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch
import importlib.abc
import importlib.util
import json
import sys
import unittest

app = Path(__file__).resolve().parent.parent
pyz = CArchiveReader(str(app/'ULTRON.exe')).open_embedded_archive('PYZ.pyz')
names = {'mcp_runtime','ws_server'}
class InstalledModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in names:
            return importlib.util.spec_from_file_location(fullname, app/'_internal'/f'{fullname}.py', loader=self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(pyz.extract(module.__name__), module.__dict__)

sys.meta_path.insert(0, InstalledModules())
import ws_server

d = app/'_internal/frontend/dist'
html = (d/'index.html').read_text(encoding='utf8')
assert 'mcp-diagnostic.css' in html and 'compact-controls-vault-mcp.js' in html
assert {'elo_reasoning','office_workflows'} <= pyz.toc.keys()

python = sys.executable
command = 'ultron-diagnostic-installed-missing-362'
fixture = 'from mcp.server import MCPServer\nmcp=MCPServer("Diagnostic fixture")\n@mcp.tool()\ndef ping() -> str: return "pong"\nmcp.run()'
servers = [{'enabled':True,'id':'healthy','command':python,'args':['-c',fixture]},
           {'enabled':True,'id':'missing','command':command},
           {'enabled':True,'id':'failure','command':python,'args':['-c','raise SystemExit(1)']}]
with ThreadingHTTPServer(('127.0.0.1',0),ws_server._APIOnlyHandler) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with patch('elo_config.get_runtime_mcp_servers',return_value=servers):
            req = Request(base+'/api/mcp/test',data=b'{"id":"healthy"}',
                          headers={'Content-Type':'application/json','Origin':base})
            with urlopen(req, timeout=25) as response:
                assert response.status == 200 and json.load(response) == {'ok': True, 'tool_count': 1}
            for ident, expected in [('missing','command_missing'),('failure','connection_failed')]:
                req=Request(base+'/api/mcp/test',data=json.dumps({'id':ident}).encode(),
                            headers={'Content-Type':'application/json','Origin':base})
                try:
                    urlopen(req,timeout=25)
                except HTTPError as error:
                    data=json.load(error)
                    assert error.code == 400 and data['code'] == expected and command not in str(data)
                else:
                    raise AssertionError('expected failed response')
    finally:
        server.shutdown()
print('API do executável instalado distinguiu comando ausente e falha de conexão.')

result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_mcp_diagnostics'))
raise SystemExit(not result.wasSuccessful())
