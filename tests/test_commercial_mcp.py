import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

class MCPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.marker = Path(self.temp.name) / 'started.txt'
        self.server = {'id': 'fixture', 'enabled': True, 'command': sys.executable,
                       'args': [str(Path(__file__).with_name('mcp_fixture.py')), str(self.marker)],
                       'env': {'FIXTURE_SECRET': 'private-fixture-value'}}
        self.runtime = None

    def tearDown(self):
        if self.runtime:
            self.runtime.close()
        self.temp.cleanup()

    def make_runtime(self, timeout=10):
        self.assertTrue((APP / 'mcp_runtime.py').exists(), 'MCP configuration has no executable runtime')
        module = importlib.import_module('mcp_runtime')
        self.runtime = module.MCPRuntime(lambda: [self.server], timeout=timeout)
        return self.runtime

    def test_enabled_server_lists_schema_and_executes_real_tool(self):
        runtime = self.make_runtime()
        tools = runtime.list_tools()
        tool = next(t for t in tools if t['name'] == 'fixture::add')
        self.assertEqual(tool['inputSchema']['properties']['a']['type'], 'integer')
        result = runtime.call_tool('fixture::add', {'a': 2, 'b': 3})
        self.assertTrue(result['ok'], result)
        self.assertIn('5', json.dumps(result['content']))

    def test_disabled_server_does_not_start_and_revocation_applies(self):
        runtime = self.make_runtime()
        self.server['enabled'] = False
        self.assertEqual(runtime.list_tools(), [])
        self.assertFalse(runtime.call_tool('fixture::add', {'a': 1, 'b': 1})['ok'])
        self.assertFalse(self.marker.exists())

    def test_error_does_not_expose_server_secret(self):
        result = self.make_runtime().call_tool('fixture::fail', {})
        self.assertFalse(result['ok'])
        self.assertNotIn('private-fixture-value', json.dumps(result))

    def test_successful_content_redacts_configured_secret(self):
        result = self.make_runtime().call_tool('fixture::echo_secret', {})
        self.assertTrue(result['ok'])
        self.assertNotIn('private-fixture-value', json.dumps(result))

    def test_owned_child_exits_after_timeout(self):
        # Stall during the handshake with a lightweight child so SDK import time
        # cannot consume the timeout before the child records its PID.
        self.server['args'] = [
            '-c',
            "import os, sys, time; from pathlib import Path; "
            "Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8'); "
            "time.sleep(60)",
            str(self.marker),
        ]
        result = self.make_runtime(timeout=5).call_tool('fixture::slow', {})
        self.assertEqual(result.get('code'), 'timeout')
        self.assertTrue(self.marker.exists(), 'Fixture did not start; no cleanup was exercised')
        pid = int(self.marker.read_text())
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            api = ctypes.WinDLL('kernel32', use_last_error=True)
            api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            api.OpenProcess.restype = wintypes.HANDLE
            api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            api.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = api.OpenProcess(0x100000, False, pid)
            if handle:
                try:
                    self.assertEqual(api.WaitForSingleObject(handle, 0), 0, 'Owned MCP subprocess leaked')
                finally:
                    api.CloseHandle(handle)
        else:
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_timeout_returns_nonfatal_error(self):
        result = self.make_runtime(timeout=2).call_tool('fixture::slow', {})
        self.assertFalse(result['ok'])
        self.assertIn('tempo', result['error'].lower())

    def test_server_termination_is_nonfatal(self):
        runtime = self.make_runtime()
        self.server['args'] = ['-c', 'raise SystemExit(1)']
        self.assertFalse(runtime.call_tool('fixture::add', {})['ok'])

    def test_listing_reports_unavailable_server_without_hiding_working_tools(self):
        runtime = self.make_runtime()
        broken = {**self.server, 'id': 'broken', 'args': ['-c', 'raise SystemExit(1)']}
        runtime._servers = lambda: [self.server, broken]
        self.assertIn('fixture::add', [t['name'] for t in runtime.list_tools()])
        self.assertTrue(runtime.errors)
        self.assertNotIn('private-fixture-value', json.dumps(runtime.errors))

    def test_close_prevents_new_processes(self):
        runtime = self.make_runtime()
        runtime.close()
        self.assertFalse(runtime.call_tool('fixture::add', {})['ok'])
        self.assertFalse(self.marker.exists())

if __name__ == '__main__':
    unittest.main()
