"""Opt-in stdio MCP, short-lived sessions; never starts a server at import."""
import asyncio
import os
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor


class MCPRuntime:
    def __init__(self, servers=None, timeout=20):
        if servers is None:
            from elo_config import get_runtime_mcp_servers
            servers = get_runtime_mcp_servers
        self._servers = servers
        self.timeout = timeout
        self._closed = False
        self._lock = threading.Lock()
        self.errors = []

    def _snapshot_servers(self):
        if self._closed:
            return []
        try:
            servers = self._servers()
            return [s for s in servers if isinstance(s, dict)] if isinstance(servers, list) else []
        except Exception:
            return []

    def _enabled(self, servers=None):
        if self._closed:
            return []
        source = self._snapshot_servers() if servers is None else servers
        return [s for s in source if s.get('enabled') is True]

    async def _operation(self, server, tool=None, arguments=None):
        from mcp import Client
        from mcp.client.stdio import StdioServerParameters, stdio_client
        args = server.get('args') if isinstance(server.get('args'), list) else []
        env = dict(server.get('env') if isinstance(server.get('env'), dict) else {})
        client_options = {'mode': 'legacy'} if env.pop('ELO_MCP_LEGACY_INIT', '') == 'true' else {}
        url = str(server.get('url') or '').strip()
        if url:
            from contextlib import asynccontextmanager
            import httpx2
            from mcp.client.streamable_http import streamable_http_client
            headers = {}
            auth_env = str(server.get('auth_header_env') or '')
            token = env.get(auth_env, '') if auth_env else ''
            if token:
                headers['Authorization'] = f'Bearer {token}'

            @asynccontextmanager
            async def remote_transport():
                async with httpx2.AsyncClient(headers=headers) as http_client:
                    async with streamable_http_client(url, http_client=http_client) as streams:
                        yield streams

            transport_context = remote_transport()
            stderr_context = None
        else:
            params = StdioServerParameters(command=server['command'], args=args, env=env)
            stderr_context = open(os.devnull, 'w', encoding='utf-8')
            transport_context = None

        if stderr_context is None:
            async with asyncio.timeout(self.timeout):
                async with Client(transport_context, **client_options) as client:
                    return await self._use_client(client, tool, arguments)
        with stderr_context as errlog:
            async with asyncio.timeout(self.timeout):
                async with Client(stdio_client(params, errlog=errlog), **client_options) as client:
                    return await self._use_client(client, tool, arguments)

    async def _use_client(self, client, tool=None, arguments=None):
        cursor = None
        tools = []
        for _ in range(100):
            page = await client.list_tools(cursor=cursor)
            tools.extend(page.tools)
            cursor = page.next_cursor
            if not cursor:
                break
        else:
            raise ValueError('Too many tool pages')
        if tool is None:
            return [t.model_dump(by_alias=True, exclude_none=True) for t in tools]
        if not any(t.name == tool for t in tools):
            return {'ok': False, 'error': 'Ferramenta MCP não encontrada.'}
        result = await client.call_tool(tool, arguments or {})
        if result.is_error:
            err_parts = [
                str(getattr(c, 'text', '') or '').strip()
                for c in (getattr(result, 'content', None) or [])
                if getattr(c, 'text', None)
            ]
            detail = ' | '.join(p for p in err_parts if p)[:320]
            if detail:
                return {'ok': False, 'error': f'Erro na ferramenta MCP: {detail}'}
            return {'ok': False, 'error': 'O servidor MCP recusou a ferramenta.'}
        return {'ok': True, 'content': [c.model_dump(by_alias=True, exclude_none=True)
                                        for c in result.content]}

    def _run(self, server, tool=None, arguments=None, servers=None):
        try:
            # Worker also supports callers already running an asyncio loop (Live).
            with ThreadPoolExecutor(max_workers=1) as worker:
                result = worker.submit(lambda: asyncio.run(self._operation(server, tool, arguments))).result()
                return self._redact(result, servers=servers)
        except TimeoutError:
            return {'ok': False, 'code': 'timeout', 'error': 'O servidor MCP excedeu o tempo limite.'}
        except Exception:
            # Never include raw exception, command, environment or server stderr.
            return {'ok': False, 'code': 'connection_failed', 'error': 'Falha ao conectar. Confira os argumentos, as dependências e a autenticação.'}

    def _redact(self, value, servers=None):
        source = self._snapshot_servers() if servers is None else servers
        secrets = sorted(
            {
                text
                for server in source
                for text in (server.get('env') if isinstance(server.get('env'), dict) else {}).values()
                if isinstance(text, str) and text
            },
            key=len,
            reverse=True,
        )
        def clean(item):
            if isinstance(item, str):
                for secret in secrets:
                    item = item.replace(secret, '[redigido]')
                return item
            if isinstance(item, list):
                return [clean(v) for v in item]
            if isinstance(item, dict):
                return {clean(k): clean(v) for k, v in item.items()}
            return item
        return clean(value)

    def test_connection(self, ident):
        with self._lock:
            servers = self._snapshot_servers()
            server = next((s for s in self._enabled(servers) if s.get('id') == ident), None)
            if server is None:
                return {'ok': False, 'code': 'not_enabled',
                        'error': 'MCP não encontrado ou desativado na configuração salva.'}
            url = str(server.get('url') or '').strip()
            command = server.get('command', '').strip()
            if not url and not command:
                return {'ok': False, 'code': 'command_missing', 'error': 'Salve um comando para este MCP.'}
            env = server.get('env') or {}
            search_path = next((value for name, value in env.items() if name.upper() == 'PATH'), None)
            if not url and not os.path.isfile(command) and not shutil.which(command, path=search_path):
                return {'ok': False, 'code': 'command_missing',
                        'error': 'Executável não encontrado. Confira o campo Comando ou o PATH.'}
            result = self._run(server, servers=servers)
            return {'ok': True, 'tool_count': len(result)} if isinstance(result, list) else result

    def list_tools(self):
        result = []
        with self._lock:
            self.errors = []
            servers = self._snapshot_servers()
            for server in self._enabled(servers):
                tools = self._run(server, servers=servers)
                if isinstance(tools, list):
                    for tool in tools:
                        tool['name'] = f"{server['id']}::{tool['name']}"
                        result.append(tool)
                else:
                    self.errors.append(self._redact({'server': server.get('id', ''), **tools}, servers=servers))
        return result

    def call_tool(self, name, arguments):
        if not isinstance(name, str) or '::' not in name or not isinstance(arguments, dict):
            return {'ok': False, 'error': 'Nome ou argumentos MCP inválidos.'}
        ident, tool = name.split('::', 1)
        with self._lock:
            servers = self._snapshot_servers()
            server = next((s for s in self._enabled(servers) if s.get('id') == ident), None)
            if server is None:
                return {'ok': False, 'error': 'MCP desabilitado ou encerrado.'}
            return self._run(server, tool, arguments, servers=servers)

    def close(self):
        # No persistent children: each operation closes the SDK's owned subprocess.
        with self._lock:
            self._closed = True
