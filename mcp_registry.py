"""Read-only discovery and strict normalization for the official MCP Registry."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlsplit

REGISTRY_BASE = "https://registry.modelcontextprotocol.io"
OFFICIAL_META_KEY = "io.modelcontextprotocol.registry/official"
PAGE_SIZE = 50
MAX_RESPONSE_BYTES = 2_000_000
_ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]{0,79}$")
_NPM_PACKAGE = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$")
_VERSION = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


class RegistryError(ValueError):
    """An actionable, safe-to-display Registry error."""


def _request_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "ULTRON-Neural"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            if getattr(response, "status", 200) != 200:
                raise RegistryError("O Diretório MCP respondeu com erro. Tente novamente mais tarde.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 422:
            raise RegistryError("Digite pelo menos 3 caracteres para pesquisar no Diretório MCP.") from None
        raise RegistryError("Não foi possível consultar o Diretório MCP. Tente novamente mais tarde.") from None
    except (OSError, TimeoutError) as exc:
        raise RegistryError("O Diretório MCP está indisponível no momento. Verifique sua conexão e tente novamente.") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise RegistryError("A resposta do Diretório MCP excedeu o limite permitido.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise RegistryError("O Diretório MCP retornou uma resposta inválida.") from None
    if not isinstance(payload, dict):
        raise RegistryError("O Diretório MCP retornou uma resposta inválida.")
    return payload


def _safe_remote_url(value: object, *, check_dns: bool = False) -> bool:
    if not isinstance(value, str) or len(value) > 512:
        return False
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if parsed.scheme != "https" or not host or parsed.username or parsed.password or parsed.fragment:
            return False
        host = host.rstrip(".").lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return False
        try:
            address = ipaddress.ip_address(host)
            if not address.is_global:
                return False
        except ValueError:
            pass
        # Resolve only for the exact pre-install validation request; discovery
        # can return 50 entries and must not perform 50 serial DNS lookups.
        if check_dns:
            try:
                resolved = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
                if not resolved or any(not ipaddress.ip_address(item[4][0].split("%", 1)[0]).is_global for item in resolved):
                    return False
            except OSError:
                return False
        return True
    except (ValueError, UnicodeError):
        return False


def _normalize_record(record: object, *, check_remote_dns: bool = False) -> dict | None:
    if not isinstance(record, dict) or not isinstance(record.get("server"), dict):
        return None
    metadata = record.get("_meta")
    official = metadata.get(OFFICIAL_META_KEY) if isinstance(metadata, dict) else None
    server = record["server"]
    if not isinstance(official, dict) or official.get("status") != "active" or official.get("isLatest") is not True:
        return None
    name = server.get("name")
    version = server.get("version")
    if not isinstance(name, str) or not name.strip() or not isinstance(version, str) or not _VERSION.fullmatch(version):
        return None
    description = server.get("description")
    if not isinstance(description, str):
        description = "Servidor MCP publicado no Diretório oficial."
    categories = server.get("categories")
    category = next((item.strip()[:80] for item in categories
                     if isinstance(item, str) and item.strip()), "Outros") if isinstance(categories, list) else "Outros"
    base = {"id": "mcp-registry-" + __import__("hashlib").sha256(name.encode()).hexdigest()[:16],
            "name": name[:180], "version": version, "description": description[:1200], "category": category,
            "source_label": "Diretório oficial · não verificado pelo ULTRON", "status": "active",
            "install_supported": False, "unsupported_reason": "Formato de instalação ainda não compatível com o ULTRON.",
            "transport": "unsupported", "package": "", "url": "", "required_env": [],
            "secret_env": [], "args": []}

    for package in server.get("packages", []) if isinstance(server.get("packages"), list) else []:
        if not isinstance(package, dict):
            continue
        transport = package.get("transport")
        if (package.get("registryType") != "npm" or not isinstance(transport, dict)
                or transport.get("type") != "stdio"):
            continue
        package_name = package.get("identifier")
        package_version = package.get("version")
        registry_base = package.get("registryBaseUrl", "https://registry.npmjs.org")
        if (not isinstance(package_name, str) or not _NPM_PACKAGE.fullmatch(package_name)
                or not isinstance(package_version, str) or not _VERSION.fullmatch(package_version)
                or registry_base != "https://registry.npmjs.org"):
            continue
        variables = package.get("environmentVariables", [])
        if not isinstance(variables, list):
            variables = []
        required, secrets = [], []
        valid_env = True
        for variable in variables:
            if not isinstance(variable, dict) or not isinstance(variable.get("name"), str) or not _ENV_NAME.fullmatch(variable["name"]):
                valid_env = False
                break
            env_name = variable["name"]
            if variable.get("isRequired") is True and env_name not in required:
                required.append(env_name)
            if variable.get("isSecret") is True and env_name not in secrets:
                secrets.append(env_name)
        args = []
        runtime_args_supported = True
        for argument in package.get("runtimeArguments", []) if isinstance(package.get("runtimeArguments"), list) else []:
            if (not isinstance(argument, dict) or argument.get("type") != "positional"
                    or not isinstance(argument.get("value"), str) or len(argument["value"]) > 240):
                valid_env = False
                break
            # Runtime hints commonly describe flags for npx itself, not the MCP
            # executable. Only ignore the confirmation flags we do not need
            # when ULTRON invokes the pinned npm shim directly.
            if argument["value"] not in ("-y", "--yes"):
                runtime_args_supported = False
        if not valid_env or not runtime_args_supported:
            continue
        base.update({"transport": "stdio", "package": package_name, "package_version": package_version,
                     "required_env": required, "secret_env": secrets, "args": args,
                     "install_supported": True, "unsupported_reason": "",
                     "runtime_hint": package.get("runtimeHint", "")})
        break

    if not base["install_supported"]:
        for remote in server.get("remotes", []) if isinstance(server.get("remotes"), list) else []:
            if not isinstance(remote, dict):
                continue
            remote_type = remote.get("type")
            if remote_type in ("streamable-http", "http") and _safe_remote_url(remote.get("url"), check_dns=check_remote_dns):
                variables = remote.get("headers", [])
                env_names = []
                supported_headers = not variables
                if isinstance(variables, list) and len(variables) == 1 and isinstance(variables[0], dict):
                    header = variables[0]
                    header_name = header.get("name")
                    if isinstance(header_name, str) and header_name.lower() == "authorization" and header.get("isSecret") is True:
                        env_names = ["MCP_REGISTRY_AUTHORIZATION"]
                        supported_headers = True
                if not supported_headers:
                    continue
                base.update({"transport": "streamable-http", "url": remote["url"],
                             "required_env": env_names, "secret_env": env_names,
                             "auth_header_env": env_names[0] if env_names else "",
                             "install_supported": True, "unsupported_reason": ""})
                break
    return base


def search_servers(query: str, cursor: str = "") -> dict:
    if not isinstance(query, str) or len(query.strip()) < 3:
        raise RegistryError("Digite pelo menos 3 caracteres para pesquisar no Diretório MCP.")
    params = {"search": query.strip(), "version": "latest", "limit": str(PAGE_SIZE)}
    if cursor:
        if not isinstance(cursor, str) or len(cursor) > 2048:
            raise RegistryError("Cursor de paginação inválido. Faça uma nova pesquisa.")
        params["cursor"] = cursor
    payload = _request_json(f"{REGISTRY_BASE}/v0.1/servers?{urllib.parse.urlencode(params)}")
    records = payload.get("servers")
    if not isinstance(records, list):
        raise RegistryError("O Diretório MCP retornou uma lista inválida.")
    servers = []
    for record in records:
        normalized = _normalize_record(record)
        if normalized:
            servers.append(normalized)
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    next_cursor = metadata.get("nextCursor")
    return {"servers": servers, "next_cursor": next_cursor if isinstance(next_cursor, str) and len(next_cursor) <= 2048 else ""}


def fetch_server(name: str, version: str) -> dict:
    if not isinstance(name, str) or not name or len(name) > 240 or not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise RegistryError("Servidor ou versão inválidos para instalação.")
    path = f"/v0.1/servers/{urllib.parse.quote(name, safe='')}/versions/{urllib.parse.quote(version, safe='')}"
    payload = _request_json(REGISTRY_BASE + path)
    normalized = _normalize_record(payload, check_remote_dns=True)
    if not normalized or not normalized.get("install_supported"):
        raise RegistryError("Esta versão não está ativa, atualizada ou não tem um formato compatível.")
    if normalized["name"] != name or normalized["version"] != version:
        raise RegistryError("O Diretório MCP retornou um servidor diferente do solicitado.")
    return normalized
