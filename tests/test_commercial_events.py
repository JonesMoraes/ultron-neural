"""Real loopback sockets, isolated subprocess so SDK stubs cannot hide integration bugs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r'''
import asyncio, json
import elo_memory, ws_server
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect

async def main():
    ws_server._loop = asyncio.get_running_loop()
    async with serve(ws_server._handler, '127.0.0.1', 0) as server:
        port = server.sockets[0].getsockname()[1]
        base = f'ws://127.0.0.1:{port}/?persona='
        async with connect(base+'elo') as elo, connect(base+'jinx') as jinx:
            await elo.recv(); await jinx.recv()  # initial hardware state
            with elo_memory.persona_scope('jinx'):
                ws_server.send_event({'type':'diary_hud','entry':{'title':'jinx-private'}})
            with elo_memory.persona_scope('elo'):
                ws_server.send_event({'type':'diary_updated'})
            assert json.loads(await asyncio.wait_for(elo.recv(), 2)) == {'type':'diary_updated','persona':'elo'}
            result = json.loads(await asyncio.wait_for(jinx.recv(), 2))
            assert result['entry']['title'] == 'jinx-private' and result['persona'] == 'jinx'
            for client in (elo, jinx):
                try:
                    await asyncio.wait_for(client.recv(), .1)
                except TimeoutError:
                    pass
                else:
                    raise AssertionError('another persona payload leaked')
        await asyncio.sleep(.01)
        assert not ws_server._clients and not ws_server._client_personas
    ws_server._loop = None
asyncio.run(main())
print('REAL_WEBSOCKET_ISOLATION_OK')
'''

class EventIntegrationTests(unittest.TestCase):
    def test_two_real_clients_receive_only_their_persona_and_disconnect_cleanly(self):
        with tempfile.TemporaryDirectory() as data:
            env = dict(os.environ, ELO_DATA_DIR=data)
            result = subprocess.run([sys.executable, '-W', 'ignore::DeprecationWarning', '-c', SCENARIO],
                                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'REAL_WEBSOCKET_ISOLATION_OK')

if __name__ == '__main__':
    unittest.main()
