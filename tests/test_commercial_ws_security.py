import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import asyncio, contextlib, json, logging
import ws_server
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus
logging.getLogger('websockets.server').setLevel(logging.CRITICAL)

async def scenario(live):
    ready=asyncio.Queue()
    real_serve=ws_server.websockets.serve
    @contextlib.asynccontextmanager
    async def capture(*args,**kwargs):
        async with real_serve(*args,**kwargs) as server:
            await ready.put(server)
            yield server
    ws_server.websockets.serve=capture
    ws_server.PORT=ws_server.LIVE_PORT=0
    ws_server.HTTP_PORT=13000
    live_clients=[]
    async def fake_google_boundary(ws):
        live_clients.append(ws)
        await ws.send(json.dumps({'ok':True}))
        await ws.wait_closed()
    ws_server._live_handler=fake_google_boundary
    task=asyncio.create_task(ws_server._serve_live() if live else ws_server._serve())
    server=await asyncio.wait_for(ready.get(),2)
    port=server.sockets[0].getsockname()[1]
    uri=f'ws://127.0.0.1:{port}/?persona=elo'
    try:
        for origin in (None,'null','https://untrusted.example','http://localhost:1'):
            try:
                async with connect(uri,origin=origin) as client:
                    await client.recv()
            except InvalidStatus as error:
                assert error.response.status_code==403
            else:
                raise AssertionError('untrusted origin reached backend')
        try:
            async with connect(uri,origin='http://127.0.0.1:13000',
                               additional_headers={'Host':'untrusted.example'}):
                pass
        except InvalidStatus as error:
            assert error.response.status_code==403
        else:
            raise AssertionError('duplicate/rebinding Host accepted')
        assert not live_clients
        async with connect(uri,origin='http://127.0.0.1:13000') as client:
            result=json.loads(await asyncio.wait_for(client.recv(),2))
            assert result==({'ok':True} if live else {'state':'idle','muted':False})
    finally:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
        ws_server.websockets.serve=real_serve
async def main():
    await scenario(False)
    await scenario(True)
asyncio.run(main())
print('REAL_WS_SECURITY_OK')
'''

class WebSocketSecurityTests(unittest.TestCase):
    def test_production_event_and_live_handshakes_block_external_origins_before_handler(self):
        with tempfile.TemporaryDirectory() as data:
            result=subprocess.run([sys.executable,'-W','ignore::DeprecationWarning','-c',SCENARIO],
                cwd=ROOT,env=dict(os.environ,ELO_DATA_DIR=data),capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(result.stdout.strip(),'REAL_WS_SECURITY_OK')

if __name__ == '__main__':unittest.main()
