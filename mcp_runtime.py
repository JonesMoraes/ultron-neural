"""Opt-in stdio MCP, short-lived sessions; never starts a server at import."""
import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit


NOTION_MCP_URL = 'https://mcp.notion.com/mcp'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Nunca segue redirecionamentos: o token só pode ir para o endereço salvo."""

    def redirect_request(self, *args, **kwargs):
        return None


def probe_remote_endpoint(url, token='', timeout=10):
    """Descobre o status HTTP real de um MCP remoto.

    O SDK MCP esconde 401/404/5xx atrás de um erro genérico; esta sonda faz o
    mesmo POST de inicialização para o ULTRON poder explicar a causa verdadeira.
    Retorna o código HTTP ou None quando não há resposta (DNS, rede, TLS).
    """
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
        'protocolVersion': '2025-03-26', 'capabilities': {},
        'clientInfo': {'name': 'ultron-probe', 'version': '1'}}}).encode('utf-8')
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    request = urllib.request.Request(url, data=body, headers=headers, method='POST')
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return None


def mcp_process_dirs(ident: str) -> tuple[Path, Path]:
    """Separa arquivos relativos e temporários por servidor, sem criar uma sandbox do SO."""
    from commercial_paths import get_data_dir

    root = get_data_dir().resolve()
    key = hashlib.sha256(ident.encode('utf-8')).hexdigest()
    parent = root
    for part in ('mcp-processes', key):
        parent = parent / part
        parent.mkdir(mode=0o700, exist_ok=True)
        if parent.resolve() != parent:
            raise PermissionError('Diretório MCP redirecionado.')
    work, temp = parent / 'work', parent / 'tmp'
    for folder in (work, temp):
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.resolve() != folder:
            raise PermissionError('Diretório MCP redirecionado.')
    return work, temp


def _stdio_parameters(server, args, env):
    """Mantém os scripts relativos existentes sem usar o projeto como diretório de trabalho."""
    from mcp.client.stdio import StdioServerParameters

    work, temp = mcp_process_dirs(server['id'])
    command = server['command']
    if os.path.dirname(command) and not os.path.isabs(command):
        command = os.path.abspath(command)
    if args and args[0].lower().endswith(('.py', '.js', '.mjs', '.cjs', '.ps1')) and os.path.isfile(args[0]):
        args = [os.path.abspath(args[0]), *args[1:]]
    child_env = {k: v for k, v in env.items() if k.upper() not in {'TEMP', 'TMP', 'TMPDIR'}}
    child_env.update(dict.fromkeys(('TEMP', 'TMP', 'TMPDIR'), str(temp)))
    return StdioServerParameters(command=command, args=args, env=child_env, cwd=work)


def validate_mcp_endpoint(ident, url, auth_mode, auth_header_env):
    """Valida o destino ao salvar e antes de iniciar qualquer transporte."""
    if auth_mode not in ('', 'oauth') or (auth_mode == 'oauth' and (
            ident != 'second-brain' or url != NOTION_MCP_URL or auth_header_env)):
        raise ValueError('Modo de autenticação MCP inválido.')
    if not url:
        return
    try:
        parsed = urlsplit(url)
        invalid = (parsed.scheme != 'https' or not parsed.hostname
                   or parsed.username is not None or parsed.password is not None
                   or parsed.fragment or parsed.port == 0 or len(url) > 512
                   or '\\' in url or any(c.isspace() or not c.isprintable() for c in url))
    except ValueError:
        invalid = True
    if invalid:
        raise ValueError('URL MCP remoto inválida. Use um endereço HTTPS válido.')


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

    async def _operation(self, server, tool=None, arguments=None, stderr_file=None):
        from mcp import Client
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
            auth = None
            if server.get('auth_mode') == 'oauth' and server.get('id') == 'second-brain':
                import elo_notion_brain
                auth = await elo_notion_brain.oauth_provider(
                    interactive=elo_notion_brain.authorize_interactively())

            @asynccontextmanager
            async def remote_transport():
                async with httpx2.AsyncClient(headers=headers, auth=auth) as http_client:
                    async with streamable_http_client(url, http_client=http_client) as streams:
                        yield streams

            transport_context = remote_transport()
            stderr_context = None
        else:
            params = _stdio_parameters(server, args, env)
            stderr_context = (open(os.devnull, 'w', encoding='utf-8')
                              if stderr_file is None else None)
            transport_context = None

        if url:
            async with asyncio.timeout(self.timeout):
                async with Client(transport_context, **client_options) as client:
                    return await self._use_client(client, tool, arguments)
        if stderr_context is not None:
            with stderr_context as errlog:
                return await self._stdio_operation(params, client_options, tool, arguments, errlog)
        return await self._stdio_operation(params, client_options, tool, arguments, stderr_file)

    async def _stdio_operation(self, params, client_options, tool, arguments, errlog):
        async with asyncio.timeout(self.timeout):
            from mcp import Client
            from mcp.client.stdio import stdio_client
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
        url = str(server.get('url') or '').strip()
        try:
            validate_mcp_endpoint(server.get('id'), url, server.get('auth_mode') or '',
                                  server.get('auth_header_env'))
        except ValueError as exc:
            return {'ok': False, 'code': 'invalid_endpoint', 'error': str(exc)}
        is_stdio = not url
        stderr = tempfile.TemporaryFile(mode='w+t', encoding='utf-8') if is_stdio else None
        try:
            # Worker also supports callers already running an asyncio loop (Live).
            with ThreadPoolExecutor(max_workers=1) as worker:
                result = worker.submit(
                    lambda: asyncio.run(self._operation(server, tool, arguments, stderr_file=stderr))
                ).result()
                return self._redact(result, servers=servers)
        except TimeoutError:
            return {'ok': False, 'code': 'timeout', 'error': 'O servidor MCP excedeu o tempo limite. Confira a inicialização do processo e aumente o limite se o primeiro uso ainda baixa dependências.'}
        except Exception as exc:
            # Keep process output private; classify only known failure patterns.
            details = ''
            if stderr is not None:
                try:
                    stderr.seek(0)
                    details = stderr.read(24000)
                except Exception:
                    pass
            else:
                pending = [exc]
                while pending:
                    failure = pending.pop()
                    status = getattr(getattr(failure, 'response', None), 'status_code', None)
                    if status in (401, 403):
                        details = 'unauthorized'
                        break
                    if isinstance(failure, BaseExceptionGroup):
                        pending.extend(failure.exceptions)
                if not details:
                    return self._classify_remote_failure(server)
            return self._connection_error(details)
        finally:
            if stderr is not None:
                stderr.close()

    @staticmethod
    def _classify_remote_failure(server):
        """Troca o erro genérico do SDK pela causa real, medida com uma sonda HTTP."""
        url = str(server.get('url') or '').strip()
        env = server.get('env') if isinstance(server.get('env'), dict) else {}
        auth_env = str(server.get('auth_header_env') or '')
        token = env.get(auth_env, '') if auth_env else ''
        status = probe_remote_endpoint(url, token if isinstance(token, str) else '')
        if status in (401, 403):
            if token:
                error = (f'O servidor recusou a credencial salva (HTTP {status}). '
                         'Atualize o token no cofre do ULTRON.')
            else:
                error = (f'Este servidor remoto exige login (HTTP {status}) e não há credencial configurada. '
                         'O ULTRON só faz login automático (OAuth) no Notion. Use a versão local deste MCP '
                         'ou informe um token de acesso na engrenagem do cartão.')
            return {'ok': False, 'code': 'authentication_failed', 'error': error}
        if status in (404, 405, 410):
            return {'ok': False, 'code': 'endpoint_not_found',
                    'error': f'O endereço respondeu HTTP {status}: o caminho MCP parece incorreto ou o servidor foi desativado.'}
        if status is None:
            return {'ok': False, 'code': 'unreachable',
                    'error': 'Não foi possível alcançar o servidor remoto (rede, DNS ou certificado). Confira a conexão e o endereço HTTPS.'}
        if status >= 500:
            return {'ok': False, 'code': 'connection_failed',
                    'error': f'O servidor remoto está com erro interno (HTTP {status}). Tente novamente mais tarde.'}
        return {'ok': False, 'code': 'connection_failed',
                'error': 'O servidor MCP remoto não respondeu. Confira o endereço HTTPS e a conexão.'}

    @staticmethod
    def _connection_error(details):
        lowered = str(details or '').lower()
        if 'could not read package.json' in lowered and 'enoent' in lowered:
            return {'ok': False, 'code': 'dependency_install_failed',
                    'error': 'O npm não concluiu a instalação temporária deste MCP (cache incompleto). Tente novamente; se persistir, repare o cache npm e reinstale o MCP.'}
        if 'module_not_found' in lowered or 'modulenotfounderror' in lowered:
            return {'ok': False, 'code': 'dependency_missing',
                    'error': 'Falta uma dependência do servidor MCP. Reinstale o pacote pelo Marketplace e teste de novo.'}
        if re.search(r'\b(401|unauthorized|not authenticated|invalid token)\b', lowered):
            return {'ok': False, 'code': 'authentication_failed',
                    'error': 'O servidor recusou a autenticação. Confira ou atualize a credencial salva no cofre do ULTRON.'}
        if 'e404' in lowered or 'etarget' in lowered or 'notarget' in lowered:
            return {'ok': False, 'code': 'package_unavailable',
                    'error': 'O pacote ou a versão configurada não está disponível no npm. Reinstale o preset atualizado pelo Marketplace.'}
        return {'ok': False, 'code': 'connection_failed',
                'error': 'O processo encerrou antes do handshake MCP. Confira o comando, os argumentos e as dependências instaladas.'}

    @staticmethod
    def _required_credentials(server):
        required = []
        try:
            import mcp_presets
            preset = mcp_presets.find_preset(str(server.get('id') or ''))
            if preset:
                required.extend(preset.get('secret_env') or [])
        except Exception:
            pass
        auth_env = str(server.get('auth_header_env') or '').strip()
        if auth_env:
            required.append(auth_env)
        env = server.get('env') if isinstance(server.get('env'), dict) else {}
        return list(dict.fromkeys(name for name in required if not str(env.get(name) or '').strip()))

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
            missing_credentials = self._required_credentials(server)
            if missing_credentials:
                return {'ok': False, 'code': 'credentials_missing',
                        'error': 'Credenciais necessárias: ' + ', '.join(missing_credentials) + '. Configure-as no Marketplace MCP.',
                        'missing_credentials': missing_credentials}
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


def _remote_url_candidates(server) -> list[str]:
    """Endereços alternativos plausíveis: barra final e URL atual do diretório oficial."""
    current = str(server.get("url") or "").strip()
    found: list[str] = []

    def add(value):
        value = str(value or "").strip()
        if value and value != current and value not in found:
            found.append(value)

    add(current.rstrip("/") if current.endswith("/") else current + "/")
    ident = str(server.get("id") or "")
    name = str(server.get("name") or "")
    if ident.startswith("mcp-registry-") and len(name) >= 3:
        try:
            import mcp_registry
            for entry in mcp_registry.search_servers(name).get("servers", []):
                if entry.get("name") == name and entry.get("transport") == "streamable-http":
                    add(entry.get("url"))
        except Exception:
            pass  # Sem rede ou diretório indisponível: segue só com as variações locais.
    return found[:4]


def _repair_remote_connection(ident: str, server: dict, result: dict) -> dict:
    """Repara um MCP remoto: testa endereços alternativos e só salva o que responder."""
    import elo_config

    if result.get("ok") or result.get("code") not in {
        "connection_failed", "endpoint_not_found", "unreachable", "timeout",
    }:
        return result  # Falhas de login/credencial não se resolvem trocando o endereço.
    env = server.get("env") if isinstance(server.get("env"), dict) else {}
    if any(isinstance(value, str) and value for value in env.values()):
        return {**result, "repair_error": "Este MCP usa credenciais salvas; por segurança o ULTRON não troca o "
                                          "endereço sozinho. Revise o endereço na engrenagem do cartão."}
    candidates = []
    for url in _remote_url_candidates(server):
        try:
            validate_mcp_endpoint(ident, url, server.get("auth_mode") or "", server.get("auth_header_env"))
        except ValueError:
            continue
        candidates.append(url)
    for url in candidates:
        candidate = {**server, "url": url}
        tested = MCPRuntime(lambda: [candidate]).test_connection(ident)
        if not tested.get("ok"):
            continue
        with elo_config.LOCK:
            latest = next((item for item in elo_config.get_runtime_mcp_servers() if item.get("id") == ident), None)
            if latest != server:
                return {"ok": False, "code": "configuration_changed",
                        "error": "A configuração mudou durante o reparo. Teste novamente."}
            public = elo_config.get_config()["mcp_servers"]
            for item in public:
                if item.get("id") == ident:
                    item["url"] = url
                    break
            saved = elo_config.save_config({"mcp_servers": public})
        return {**tested, "repaired": True, "config": saved}
    tried = len(candidates)
    return {**result, "repair_error": (
        f"Testei o endereço salvo e {tried} alternativa{'s' if tried != 1 else ''} conhecida{'s' if tried != 1 else ''}; "
        "nenhuma respondeu. O problema parece estar no servidor ou na sua conexão.")}


def repair_mcp_connection(ident: str) -> dict:
    """Diagnose, try a known launcher repair, and save only after it responds."""
    import elo_config
    import mcp_presets

    servers = elo_config.get_runtime_mcp_servers()
    server = next((item for item in servers if item.get("id") == ident and item.get("enabled")), None)
    result = MCPRuntime(lambda: servers).test_connection(ident)
    code = result.get("code")
    if server is not None and server.get("url"):
        return _repair_remote_connection(ident, server, result)
    if server is None or code not in {
        "command_missing", "dependency_missing", "dependency_install_failed", "package_unavailable",
    }:
        return result

    original = server.get("command", "").strip()
    command = original.strip('"')
    args = list(server.get("args") or [])
    replacement = None
    try:
        if command != original and os.path.isfile(command):
            replacement = command, args
        else:
            replacement = mcp_presets.repair_managed_launcher(server, code)
        if replacement is None and code == "command_missing":
            basename = Path(command).name.lower()
            if basename in {"node", "node.exe", "npx", "npx.cmd", "npx.exe",
                            "python", "python.exe", "python3", "python3.exe"}:
                local = shutil.which(basename)
                if local:
                    replacement = local, args
    except (RuntimeError, OSError, ValueError):
        return {**result, "repair_error": "Não foi possível restaurar o executável gerenciado."}
    if replacement is None:
        return result

    command, args = replacement
    candidate = {**server, "command": command, "args": args}
    tested = MCPRuntime(lambda: [candidate]).test_connection(ident)
    if not tested["ok"]:
        return {**tested, "repair_error": "O executável alternativo também falhou no teste."}

    with elo_config.LOCK:
        latest = next((item for item in elo_config.get_runtime_mcp_servers() if item.get("id") == ident), None)
        if latest != server:
            return {"ok": False, "code": "configuration_changed",
                    "error": "A configuração mudou durante o reparo. Teste novamente."}
        public = elo_config.get_config()["mcp_servers"]
        for item in public:
            if item.get("id") == ident:
                item.update(command=command, args=args)
                break
        saved = elo_config.save_config({"mcp_servers": public}, _verified_launcher=(ident, command, args))
    return {**tested, "repaired": True, "config": saved}
