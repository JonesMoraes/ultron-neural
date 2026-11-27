import importlib.abc
import importlib.util
import json
import struct
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pefile
from PyInstaller.archive.readers import CArchiveReader

app = Path(__file__).resolve().parent.parent
pyz = CArchiveReader(str(app/'ULTRON.exe')).open_embedded_archive('PYZ.pyz')

class InstalledModules(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in {'ws_server','installer_packaging'}:
            return importlib.util.spec_from_file_location(fullname, app/'_internal'/f'{fullname}.py', loader=self)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(pyz.extract(module.__name__), module.__dict__)

sys.meta_path.insert(0, InstalledModules())
from ws_server import _APIOnlyHandler

index=(app/'_internal/frontend/dist/index.html').read_text(encoding='utf8')
assert 'settings-installer-generate' in index and 'startup-installer.js' in index
template=(app/'packaging/ultron.iss').read_text(encoding='utf-8-sig')
assert r'DefaultDirName={localappdata}\Programs\UltronNeural' in template
assert 'UsePreviousAppDir=no' in template and 'SetupIconFile=elo.ico' in template

with ThreadingHTTPServer(('127.0.0.1',0),_APIOnlyHandler) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    def request(action, origin=base):
        req=Request(base+'/api/app/installer',data=json.dumps({'action':action}).encode(),
                    headers={'Content-Type':'application/json','Origin':origin})
        try:
            with urlopen(req,timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code,None
    try:
        assert request('start','https://external.example')[0]==403
        assert request('status')==(200,{'ok':True,'state':'idle'})
        assert request('start')==(200,{'ok':True,'state':'running'})
        print('Compilação real iniciada pela API do executável instalado.',flush=True)
        deadline=time.monotonic()+1200
        while True:
            code,result=request('status')
            if code != 200:
                raise RuntimeError('A compilação falhou. Consulte os logs em instaladores.')
            if result['state']=='done':
                break
            if time.monotonic()>deadline:
                raise TimeoutError('A compilação não concluiu no tempo do teste.')
            time.sleep(2)
    finally:
        server.shutdown()

artifact=Path(result['path'])
assert artifact.parent == app/'instaladores' and artifact.stat().st_size==result['size_bytes']
icon=(app/'elo.ico').read_bytes()
images=[]
for i in range(struct.unpack_from('<H',icon,4)[0]):
    length,offset=struct.unpack_from('<II',icon,6+16*i+8)
    images.append(icon[offset:offset+length])
with pefile.PE(str(artifact),fast_load=True) as exe:
    exe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
    matches=set()
    for resource in exe.DIRECTORY_ENTRY_RESOURCE.entries:
        if resource.id!=pefile.RESOURCE_TYPE['RT_ICON']:
            continue
        for part in resource.directory.entries:
            for lang in part.directory.entries:
                entry=lang.data.struct
                data=exe.get_data(entry.OffsetToData,entry.Size)
                if data in images:
                    matches.add(part.id)
    assert matches,'O .exe gerado não contém os recursos de imagem do ícone do ULTRON.'
log=artifact.with_suffix('.log').read_text(encoding='utf-8',errors='replace')
assert 'startup-installer.js' in log and 'Gastos_Mensais.xlsx' not in log
print(json.dumps({'artifact':str(artifact),'size_bytes':artifact.stat().st_size,
                  'matching_icon_resources':len(matches)},ensure_ascii=True),flush=True)
