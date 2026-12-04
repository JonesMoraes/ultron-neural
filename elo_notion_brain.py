"""Browser OAuth and MCP backed storage for the ULTRON shared memory page."""
from __future__ import annotations

import asyncio
import hmac
import json
import queue
import threading
import urllib.parse
import webbrowser
from typing import Any

from mcp.client.auth import OAuthClientProvider, TokenStorage, OAuthFlowError
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientMetadata, OAuthToken

NOTION_MCP_URL = "https://mcp.notion.com/mcp"
CALLBACK_PATH = "/api/second-brain/oauth-callback"
PAGE_TITLE = "ULTRON Neural — Memórias"
MANAGED_FACTS_START = "<!-- ultron:managed-facts:start -->"
MANAGED_FACTS_END = "<!-- ultron:managed-facts:end -->"
_lock = threading.RLock()
_callback_queue: queue.Queue = queue.Queue(maxsize=1)
_connection = {"status": "disconnected", "error": ""}
_expected_oauth_state = ""


def _vault() -> dict:
    from secret_store import read_secrets
    try:
        return read_secrets()
    except RuntimeError:
        return {}


def _record() -> dict:
    record = _vault().get("notion_second_brain")
    return record if isinstance(record, dict) else {}


def _store(name: str, value: Any) -> None:
    from secret_store import read_secrets, write_secrets
    try:
        secrets = read_secrets()
    except RuntimeError:
        secrets = {}
    if value is None:
        secrets.pop(name, None)
    else:
        secrets[name] = value
    # Remove the former GitHub credential when Notion replaces the old provider.
    old = secrets.get("mcp_env")
    if isinstance(old, dict):
        old.pop("second-brain", None)
        if not old:
            secrets.pop("mcp_env", None)
    write_secrets(secrets)


def status() -> dict:
    remove_legacy_binding()
    record = _record()
    token = record.get("tokens") if isinstance(record.get("tokens"), dict) else {}
    connected = bool(token.get("access_token") or token.get("refresh_token"))
    with _lock:
        job = dict(_connection)
    return {"ok": True, "connected": connected, "status": job.get("status"),
            "error": job.get("error", ""), "page_title": PAGE_TITLE}


class _VaultOAuthStorage(TokenStorage):
    async def get_tokens(self) -> OAuthToken | None:
        raw = _record().get("tokens")
        return OAuthToken.model_validate(raw) if isinstance(raw, dict) else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        record = _record()
        record["tokens"] = tokens.model_dump(mode="json", exclude_none=True)
        _store("notion_second_brain", record)

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        raw = _record().get("client_info")
        return OAuthClientInformationFull.model_validate(raw) if isinstance(raw, dict) else None

    async def set_client_info(self, client_info) -> None:
        record = _record()
        record["client_info"] = client_info.model_dump(mode="json", exclude_none=True)
        _store("notion_second_brain", record)


def callback_uri() -> str:
    import ws_server
    return f"http://127.0.0.1:{ws_server.HTTP_PORT}{CALLBACK_PATH}"


def receive_callback(query: str) -> tuple[int, str]:
    global _expected_oauth_state
    parsed = urllib.parse.parse_qs(query, keep_blank_values=True)
    code = (parsed.get("code") or [""])[0]
    state = (parsed.get("state") or [""])[0]
    error = (parsed.get("error_description") or parsed.get("error") or [""])[0]
    issuer = (parsed.get("iss") or [""])[0]
    if not state or (not code and not error):
        return 400, "Retorno OAuth incompleto. Volte ao ULTRON e tente novamente."
    with _lock:
        if _connection.get("status") not in ("authorizing", "connecting"):
            return 400, "Nenhuma autenticação do Notion está aguardando retorno."
        if not _expected_oauth_state or not hmac.compare_digest(state, _expected_oauth_state):
            return 400, "Retorno OAuth inválido. Volte ao ULTRON e tente novamente."
        _expected_oauth_state = ""
        try:
            _callback_queue.put_nowait((code, state, error, issuer))
        except queue.Full:
            return 409, "A autenticação já foi recebida. Volte ao ULTRON."
    if error:
        return 400, "Autorização cancelada. Você pode fechar esta janela e voltar ao ULTRON."
    return 200, "Notion conectado ao ULTRON. Você pode fechar esta janela."


async def oauth_provider(*, interactive: bool) -> OAuthClientProvider:
    async def open_browser(url: str) -> None:
        global _expected_oauth_state
        state = (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("state") or [""])[0]
        if not state:
            raise OAuthFlowError("O Notion não enviou o estado de segurança da autorização.")
        with _lock:
            _expected_oauth_state = state
        if not interactive or not webbrowser.open(url):
            raise OAuthFlowError("Não foi possível abrir o navegador para autorizar o Notion.")

    async def wait_for_callback() -> AuthorizationCodeResult:
        try:
            code, state, error, issuer = await asyncio.to_thread(_callback_queue.get, True, 300)
        except queue.Empty as exc:
            raise OAuthFlowError("Tempo esgotado aguardando autorização do Notion.") from exc
        if error:
            raise OAuthFlowError("A autorização do Notion foi cancelada.")
        return AuthorizationCodeResult(code=code, state=state, iss=issuer or None)

    metadata = OAuthClientMetadata(
        client_name="ULTRON Neural",
        redirect_uris=[callback_uri()],
        token_endpoint_auth_method="none",
        application_type="native",
        grant_types=["authorization_code", "refresh_token"],
    )
    return OAuthClientProvider(
        server_url=NOTION_MCP_URL,
        client_metadata=metadata,
        storage=_VaultOAuthStorage(),
        redirect_handler=open_browser if interactive else None,
        callback_handler=wait_for_callback if interactive else None,
    )


def start_connection() -> dict:
    global _callback_queue, _expected_oauth_state
    with _lock:
        if _connection.get("status") in ("authorizing", "connecting"):
            return {"ok": True, "status": _connection["status"]}
        _connection.update(status="authorizing", error="")
        _callback_queue = queue.Queue(maxsize=1)
        _expected_oauth_state = ""
    thread = threading.Thread(target=_connect_worker, name="notion-oauth-connect", daemon=True)
    thread.start()
    return {"ok": True, "status": "authorizing"}


def _connect_worker() -> None:
    global _expected_oauth_state
    try:
        from mcp_runtime import MCPRuntime
        server = {"id": "second-brain", "name": "Notion · Segundo Cérebro",
                  "url": NOTION_MCP_URL, "enabled": True, "auth_mode": "oauth"}
        with _lock:
            _connection["status"] = "connecting"
        runtime = MCPRuntime(servers=lambda: [server], timeout=300)
        tools = runtime.list_tools()
        if not tools:
            detail = next((item.get("error", "") for item in runtime.errors), "")
            raise RuntimeError(detail or "O Notion não retornou ferramentas.")
        _save_server(server)
        with _lock:
            _connection.update(status="connected", error="")
            _expected_oauth_state = ""
    except Exception as exc:
        with _lock:
            _connection.update(status="error", error=str(exc)[:260])
            _expected_oauth_state = ""


def _save_server(server: dict | None) -> None:
    import elo_config
    config = elo_config.get_config()
    servers = [item for item in (config.get("mcp_servers") or [])
               if item.get("id") != "second-brain"]
    if server:
        servers.append({**server, "args": [], "command": "", "env": {},
                        "transport": "streamable-http", "auth_header_env": ""})
    elo_config.save_config({"mcp_servers": servers})


def disconnect() -> dict:
    _store("notion_second_brain", None)
    _save_server(None)
    with _lock:
        _connection.update(status="disconnected", error="")
    return status()


def authorize_interactively() -> bool:
    with _lock:
        return _connection.get("status") in ("authorizing", "connecting")


def memory_server() -> dict:
    return {"id": "second-brain", "name": "Notion · Segundo Cérebro",
            "url": NOTION_MCP_URL, "enabled": True, "auth_mode": "oauth",
            "args": [], "command": "", "env": {}, "transport": "streamable-http"}


def remove_legacy_binding() -> None:
    from secret_store import read_secrets
    try:
        secrets = read_secrets()
    except RuntimeError:
        secrets = {}
    mcp_env = secrets.get("mcp_env") if isinstance(secrets.get("mcp_env"), dict) else {}
    legacy_secret = "second-brain" in mcp_env
    if legacy_secret:
        _store("__cleanup__", None)
    import elo_config
    servers = elo_config.get_config().get("mcp_servers") or []
    legacy_server = any(item.get("id") == "second-brain" and
                         item.get("url") != NOTION_MCP_URL for item in servers)
    if legacy_server:
        _save_server(None)


def _extract_text(result: dict) -> str:
    return "\n".join(str(item.get("text", "")) for item in result.get("content", [])
                     if isinstance(item, dict) and item.get("text"))


def _tool_entry(name: str) -> dict:
    from mcp_runtime import MCPRuntime
    server = memory_server()
    runtime = MCPRuntime(servers=lambda: [server], timeout=45)
    tools = runtime._run(server, servers=[server])
    if not isinstance(tools, list):
        raise ValueError(tools.get("error", "Não foi possível acessar as ferramentas do Notion."))
    return next((item for item in tools if item.get("name") == name), {})


def _call(tool: str, arguments: dict) -> dict:
    from mcp_runtime import MCPRuntime
    server = memory_server()
    entry = _tool_entry(tool)
    properties = (entry.get("inputSchema") or {}).get("properties") or {}
    safe_arguments = {key: value for key, value in arguments.items() if key in properties}
    runtime = MCPRuntime(servers=lambda: [server], timeout=45)
    return runtime._run(server, tool, safe_arguments, servers=[server])


def _find_tool(name_part: str) -> str:
    from mcp_runtime import MCPRuntime
    server = memory_server()
    runtime = MCPRuntime(servers=lambda: [server], timeout=45)
    tools = runtime._run(server, servers=[server])
    if not isinstance(tools, list):
        raise ValueError(tools.get("error", "Não foi possível acessar as ferramentas do Notion."))
    tool = next((item for item in tools if name_part in item.get("name", "").casefold()), None)
    if not tool:
        raise ValueError(f"O MCP do Notion não disponibilizou a ferramenta {name_part}.")
    return tool["name"]


def _extract_pages(result: dict) -> list[dict]:
    pages = []
    for item in result.get("content", []):
        text = item.get("text", "") if isinstance(item, dict) else ""
        try:
            payload = json.loads(text)
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            for key in ("results", "pages", "data"):
                if isinstance(payload.get(key), list):
                    pages.extend(row for row in payload[key] if isinstance(row, dict))
            if payload.get("object") == "page" or payload.get("id"):
                pages.append(payload)
        elif isinstance(payload, list):
            pages.extend(row for row in payload if isinstance(row, dict))
    return pages


def _title(page: dict) -> str:
    for value in (page.get("title"), page.get("name")):
        if isinstance(value, str):
            return value
    props = page.get("properties")
    if isinstance(props, dict):
        for key, prop in props.items():
            if key.casefold() == "title" and isinstance(prop, dict):
                for item in prop.get("title", []):
                    if item.get("plain_text"):
                        return item["plain_text"]
    return ""


def _search_page() -> dict | None:
    name = _find_tool("search")
    result = _call(name, {"query": PAGE_TITLE})
    if not result.get("ok"):
        raise ValueError(result.get("error", "Falha ao pesquisar no Notion."))
    return next((page for page in _extract_pages(result)
                 if _title(page).casefold() == PAGE_TITLE.casefold()), None)


def _page_markdown(page: dict) -> str:
    name = _find_tool("fetch")
    page_id = str(page.get("id") or page.get("url") or "")
    result = _call(name, {"id": page_id, "page_id": page_id, "url": page_id})
    if not result.get("ok"):
        raise ValueError(result.get("error", "Falha ao ler a página de memórias no Notion."))
    return _extract_text(result)


def _create_or_replace_page(markdown: str, page: dict | None) -> None:
    if page:
        tool_name = _find_tool("update-page")
        page_id = str(page.get("id") or page.get("url") or "")
        result = _call(tool_name, {"page_id": page_id, "id": page_id,
                                   "markdown": markdown, "content": markdown})
    else:
        tool_name = _find_tool("create-pages")
        tool = _tool_entry(tool_name)
        schema = tool.get("inputSchema") or {}
        props = schema.get("properties") or {}
        title_value = {"title": [{"text": {"content": PAGE_TITLE}}]}
        page_input = {"properties": {"title": title_value}, "markdown": markdown}
        if "pages" in props:
            array_schema = props["pages"]
            item_props = ((array_schema.get("items") or {}).get("properties") or {})
            clean_page = {key: value for key, value in page_input.items() if not item_props or key in item_props}
            pages_value: Any = [clean_page]
            if array_schema.get("type") == "string":
                pages_value = json.dumps(pages_value, ensure_ascii=False)
            result = _call(tool_name, {"pages": pages_value})
        elif "page" in props:
            page_schema = props["page"]
            item_props = page_schema.get("properties") or {}
            clean_page = {key: value for key, value in page_input.items() if not item_props or key in item_props}
            page_value: Any = clean_page
            if page_schema.get("type") == "string":
                page_value = json.dumps(page_value, ensure_ascii=False)
            result = _call(tool_name, {"page": page_value})
        else:
            result = _call(tool_name, {"properties": page_input["properties"], "markdown": markdown})
    if not result.get("ok"):
        raise ValueError(result.get("error", "O Notion não salvou as memórias."))


def pull() -> dict[str, int]:
    import re
    import elo_memory
    page = _search_page()
    if not page:
        return {"imported": 0, "updated": 0, "skipped": 0}
    text = _page_markdown(page)
    items = [{"label": match.group(1).strip(), "value": match.group(2).strip()}
             for match in re.finditer(r"^[-*]\s*\*\*(.+?):\*\*\s*(.+)$", text, re.MULTILINE)]
    imported = updated = skipped = 0
    for persona in ("elo", "jinx"):
        with elo_memory.persona_scope(persona):
            result = elo_memory.import_facts(items)
        imported += result["imported"]
        updated += result["updated"]
        skipped += result["skipped"]
    return {"imported": imported, "updated": updated, "skipped": skipped}


def sync() -> dict[str, int]:
    import re
    import elo_memory
    page = _search_page()
    existing = []
    preserved_facts = []
    original_text = ""
    before_block = after_block = None
    if page:
        original_text = _page_markdown(page)
        if "<!-- ultron:approved-memory -->" not in original_text:
            raise ValueError("A página de memórias encontrada não foi criada pelo ULTRON; ela foi preservada.")
        start = original_text.find(MANAGED_FACTS_START)
        end = original_text.find(MANAGED_FACTS_END, start + len(MANAGED_FACTS_START)) if start >= 0 else -1
        if start >= 0 and end >= 0:
            before_block = original_text[:start]
            managed_text = original_text[start + len(MANAGED_FACTS_START):end]
            after_block = original_text[end + len(MANAGED_FACTS_END):]
            preserved_facts = _memory_facts(re, before_block + after_block)
            existing = _memory_facts(re, managed_text)
        else:
            # Upgrade older ULTRON pages in place: keep all existing text byte-for-byte
            # and append the new managed block after it.
            preserved_facts = _memory_facts(re, original_text)
    merged = list(existing)
    seen = {item["label"].casefold() for item in [*existing, *preserved_facts]}
    for persona in ("elo", "jinx"):
        with elo_memory.persona_scope(persona):
            facts = elo_memory._approved_facts()
        for label, row in facts.items():
            if label.casefold() in seen:
                continue
            value = str(row.get("value") or "").strip()
            if not label.strip() or not value or re.search(r"(?:password|senha|token|api[_ -]?key)\s*[:=]\s*\S+", label + " " + value, re.I):
                continue
            seen.add(label.casefold())
            merged.append({"label": label.strip(), "value": value})
    block_lines = [MANAGED_FACTS_START]
    block_lines.extend(f"- **{item['label'].replace('*', '')}:** {item['value'].replace('*', '')}" for item in merged)
    block_lines.append(MANAGED_FACTS_END)
    block = "\n".join(block_lines)
    if before_block is not None and after_block is not None:
        markdown = before_block + block + after_block
    elif page:
        separator = "" if original_text.endswith(("\n", "\r")) else "\n"
        markdown = original_text + separator + "\n" + block + "\n"
    else:
        header = "\n".join(["<!-- ultron:approved-memory -->", f"# {PAGE_TITLE}",
                             "Memórias aprovadas compartilhadas entre ULTRON e JINX.", ""])
        markdown = header + block + "\n"
    _create_or_replace_page(markdown, page)
    return {"updated": 1, "skipped": 0}


def _memory_facts(re: Any, text: str) -> list[dict[str, str]]:
    return [{"label": match.group(1).strip(), "value": match.group(2).strip()}
            for match in re.finditer(r"^[-*]\s*\*\*(.+?):\*\*\s*(.+)$", text, re.MULTILINE)]
