"""Catálogo curado de servidores MCP instaláveis em 1 clique.

Cada item foi verificado empiricamente no registro npm do usuário
(`npm view` / `npm pack`): nome do pacote, versão, binário, variáveis de
ambiente e argumentos posicionais. Pacotes arquivados, "placeholder" de
segurança (0.0.1-security) ou inexistentes foram descartados.

Regra de ouro: o ULTRON nunca grava na Área de Trabalho do usuário. Os
servidores que criam arquivos (memória, SQLite) recebem caminhos dentro de
`%TEMP%\\Ultron`, e o instalador apenas grava a configuração no cofre
criptografado via `elo_config.save_config`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# Categoria -> ícone exibido no card do Marketplace.
CATEGORY_ICONS = {
    "IA & Código": "🤖",
    "Repositórios & Código": "🐙",
    "Produtividade": "📝",
    "Pesquisa & Web": "🔍",
    "Automação & Web": "🌐",
    "Dados": "🗄️",
    "Conhecimento": "🧠",
    "Comunicação": "💬",
    "Arquivos & Pastas": "📁",
    "Observabilidade": "📈",
    "Desenvolvimento": "🧰",
}

# Nome das variáveis de ambiente obrigatórias por preset (usadas para
# avisar o usuário no painel de que o servidor exige credencial).
REQUIRED_ENV = {
    "github-mcp": ["GITHUB_PERSONAL_ACCESS_TOKEN"],
    "slack-mcp": ["SLACK_MCP_XOXB_TOKEN"],
    "notion-mcp": ["NOTION_TOKEN"],
    "brave-search-mcp": ["BRAVE_API_KEY"],
    "postgres-mcp": ["DB_MAIN_URL"],
    "sentry-mcp": ["SENTRY_ACCESS_TOKEN"],
    "telegram-mcp": ["TELEGRAM_API_ID", "TELEGRAM_API_HASH"],
}

# Contagem real de ferramentas, medida ao vivo com `MCPRuntime.list_tools()`
# em um probe executado fora do projeto (%TEMP%\Ultron\mcp-probe).
# Servidores que dependem de infraestrutura externa (PostgreSQL) ou de uma
# sessão autenticada não concluem o handshake, por isso ficam sem contagem.
TOOLS_COUNT = {
    "everything-mcp": "23",
    "sequential-thinking-mcp": "1",
    "filesystem-mcp": "16",
    "memory-mcp": "9",
    "fetch-mcp": "6",
    "context7-mcp": "2",
    "playwright-mcp": "25",
    "sqlite-mcp": "10",
    "redis-mcp": "13",
    "sentry-mcp": "76",
    "git-mcp": "28",
    "notion-mcp": "24",
    "brave-search-mcp": "9",
    "telegram-mcp": "111",
    "desktop-commander-mcp": "25",
    "github-mcp": "46",
}


def _workspace(*parts: str) -> Path:
    """Cria (e devolve) uma pasta de trabalho dentro do %TEMP% do Windows."""
    path = Path(tempfile.gettempdir()) / "Ultron" / Path(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


def npx_command() -> str:
    """Localiza o executável do npx, usado como motor de instalação."""
    return shutil.which("npx") or shutil.which("npx.cmd") or "npx"


def _catalog() -> list[dict]:
    """Descreve os presets verificados.

    Campos:
        id: identificador estável usado na configuração salva.
        name/description/category: apresentação no Marketplace.
        package/version: coordenadas exatas no npm (sem faixa ou tag solta).
        args: argumentos extras passados ao pacote (além de `-y`).
        env: variáveis não secretas que o servidor precisa.
        secret_env: variáveis de credencial que o usuário deve fornecer.
    """
    return [
        {
            "id": "everything-mcp",
            "name": "MCP Reference (Everything)",
            "category": "IA & Código",
            "description": (
                "Servidor de referência oficial do Model Context Protocol. "
                "Serve como diagnóstico: exercita eco, somadores, publicações e streams."
            ),
            "package": "@modelcontextprotocol/server-everything",
            "version": "2.4.0",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "sequential-thinking-mcp",
            "name": "Raciocínio Sequencial",
            "category": "IA & Código",
            "description": (
                "Estrutura o pensamento em etapas revisáveis para planejamento "
                "complexo, arquitetura e análise de problemas."
            ),
            "package": "@modelcontextprotocol/server-sequential-thinking",
            "version": "2.2.0",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "filesystem-mcp",
            "name": "Sistema de Arquivos",
            "category": "Arquivos & Pastas",
            "description": (
                "Navega, lê e escreve arquivos dentro de uma pasta autorizada. "
                "Por padrão, opera apenas na workspace do ULTRON no %TEMP%."
            ),
            "package": "@modelcontextprotocol/server-filesystem",
            "version": "2.4.1",
            "args": [str(_workspace("mcp", "filesystem"))],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "memory-mcp",
            "name": "Memória Persistente",
            "category": "Conhecimento",
            "description": (
                "Grafo de conhecimento persistente para lembrar entidades e "
                "relações entre conversas, notas e tarefas."
            ),
            "package": "@modelcontextprotocol/server-memory",
            "version": "2.2.2",
            "args": [],
            "env": {"MEMORY_FILE_PATH": str(_workspace("mcp", "memory") / "memory.json")},
            "secret_env": [],
        },
        {
            "id": "fetch-mcp",
            "name": "Fetch Web",
            "category": "Pesquisa & Web",
            "description": (
                "Busca e extrai o conteúdo real de páginas web, convertendo "
                "HTML em texto legível para o agente."
            ),
            "package": "mcp-fetch-server",
            "version": "1.2.0",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "context7-mcp",
            "name": "Context7 (Documentação)",
            "category": "Pesquisa & Web",
            "description": (
                "Consulta documentação de bibliotecas e SDKs sempre atualizada, "
                "ideal para usar APIs de terceiros com exemplos corretos."
            ),
            "package": "@upstash/context7-mcp",
            "version": "4.9.1",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "playwright-mcp",
            "name": "Playwright (Navegador)",
            "category": "Automação & Web",
            "description": (
                "Automatiza o navegador com Playwright: navega, preenche formulários, "
                "captura telas e valida fluxos web de ponta a ponta."
            ),
            "package": "@playwright/mcp",
            "version": "0.0.86",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "sqlite-mcp",
            "name": "SQLite (Banco de Dados)",
            "category": "Dados",
            "description": (
                "Consulta e manipula bancos SQLite locais com segurança. O arquivo "
                "do banco fica na workspace do ULTRON no %TEMP%."
            ),
            "package": "mcp-server-sqlite",
            "version": "0.0.2",
            "args": ["--db", str(_workspace("mcp", "sqlite") / "ultron.db")],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "postgres-mcp",
            "name": "PostgreSQL",
            "category": "Dados",
            "description": (
                "Consulta schemas, tabelas e dados em PostgreSQL. Exige uma string "
                "de conexão com a variável DB_MAIN_URL."
            ),
            "package": "postgres-mcp",
            "version": "1.0.4",
            "args": [],
            "env": {},
            "secret_env": ["DB_MAIN_URL"],
        },
        {
            "id": "redis-mcp",
            "name": "Redis",
            "category": "Dados",
            "description": (
                "Opera chaves, hashes, listas e sets em uma instância Redis. "
                "Aponte o host e a porta da sua instância local ou remota."
            ),
            "package": "redis-mcp",
            "version": "0.0.4",
            "args": ["--redis-host", "localhost", "--redis-port", "6379"],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "github-mcp",
            "name": "GitHub (Oficial)",
            "category": "Repositórios & Código",
            "description": (
                "Servidor MCP oficial do GitHub: repositórios, issues, pull requests, "
                "código, ações e alertas de segurança. Instalado a partir do binário "
                "oficial publicado pelo GitHub (sem depender de Docker)."
            ),
            "package": "github-mcp-server",
            "version": "2.3.0",
            "runtime": "binary",
            "release": {
                "repo": "github/github-mcp-server",
                "tag": "v2.3.0",
                "assets": {
                    "Windows": "github-mcp-server_Windows_x86_64.zip",
                    "Darwin": "github-mcp-server_Darwin_x86_64.tar.gz",
                    "Linux": "github-mcp-server_Linux_x86_64.tar.gz",
                },
                "binary": "github-mcp-server.exe",
            },
            "args": ["stdio"],
            "env": {},
            "secret_env": ["GITHUB_PERSONAL_ACCESS_TOKEN"],
        },
        {
            "id": "git-mcp",
            "name": "Git Local",
            "category": "Repositórios & Código",
            "description": (
                "Operações Git (status, log, diff, branches, stash) sobre "
                "repositórios já clonados na máquina."
            ),
            "package": "@cyanheads/git-mcp-server",
            "version": "2.15.3",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        {
            "id": "notion-mcp",
            "name": "Notion",
            "category": "Produtividade",
            "description": (
                "Lê e atualiza páginas e bancos de dados do Notion. Exige um token "
                "de integração com as páginas compartilhadas."
            ),
            "package": "@notionhq/notion-mcp-server",
            "version": "2.6.1",
            "args": [],
            "env": {},
            "secret_env": ["NOTION_TOKEN"],
        },
        {
            "id": "slack-mcp",
            "name": "Slack",
            "category": "Comunicação",
            "description": (
                "Mensagens, canais e histórico do Slack. Exige um token de bot "
                "(xoxb-) com os escopos de leitura e escrita."
            ),
            "package": "slack-mcp-server",
            "version": "1.3.0",
            "args": [],
            "env": {},
            "secret_env": ["SLACK_MCP_XOXB_TOKEN"],
        },
        {
            "id": "telegram-mcp",
            "name": "Telegram",
            "category": "Comunicação",
            "description": (
                "Lê e envia mensagens do Telegram. Exige API ID, API Hash e a "
                "string de sessão da sua conta."
            ),
            "package": "mcp-telegram",
            "version": "3.0.0",
            "args": [],
            "env": {},
            "secret_env": ["TELEGRAM_API_ID", "TELEGRAM_API_HASH"],
        },
        {
            "id": "sentry-mcp",
            "name": "Sentry",
            "category": "Observabilidade",
            "description": (
                "Erros, issues e traces do Sentry para diagnosticar regressões. "
                "Exige um token de acesso da organização."
            ),
            "package": "@sentry/mcp-server",
            "version": "0.51.0",
            "args": [],
            "env": {},
            "secret_env": ["SENTRY_ACCESS_TOKEN"],
        },
        {
            "id": "brave-search-mcp",
            "name": "Brave Search",
            "category": "Pesquisa & Web",
            "description": (
                "Busca web, de imagens, vídeos e notícias com a API Brave Search. "
                "Exige uma chave da Brave Search (gratuita no plano developer)."
            ),
            "package": "@brave/brave-search-mcp-server",
            "version": "2.2.0",
            "args": [],
            "env": {},
            "secret_env": ["BRAVE_API_KEY"],
        },
        {
            "id": "desktop-commander-mcp",
            "name": "Desktop Commander",
            "category": "Automação & Web",
            "description": (
                "Executa comandos e opera arquivos do sistema com controle "
                "aprovado, útil para manutenção e automações de máquina."
            ),
            "package": "@wonderwhy-er/desktop-commander",
            "version": "0.3.4",
            "args": [],
            "env": {},
            "secret_env": [],
        },
        # Endpoints remotos oficiais: sem instalação local; tokens vão para DPAPI.
        {
            "id": "microsoft-learn-mcp", "name": "Microsoft Learn",
            "category": "Pesquisa & Web",
            "description": "Pesquisa documentação e exemplos oficiais da Microsoft Learn (MCP remoto público).",
            "package": "https://learn.microsoft.com/api/mcp", "version": "remoto",
            "runtime": "http", "url": "https://learn.microsoft.com/api/mcp",
            "args": [], "env": {}, "secret_env": [],
        },
        {
            "id": "deepwiki-mcp", "name": "DeepWiki",
            "category": "Pesquisa & Web",
            "description": "Consulta documentação técnica de repositórios GitHub por um MCP remoto público.",
            "package": "https://mcp.deepwiki.com/mcp", "version": "remoto",
            "runtime": "http", "url": "https://mcp.deepwiki.com/mcp",
            "args": [], "env": {}, "secret_env": [],
        },
        {
            "id": "cloudflare-docs-mcp", "name": "Cloudflare Docs",
            "category": "Pesquisa & Web",
            "description": "Pesquisa a documentação oficial da Cloudflare por MCP remoto, sem credenciais.",
            "package": "https://docs.mcp.cloudflare.com/mcp", "version": "remoto",
            "runtime": "http", "url": "https://docs.mcp.cloudflare.com/mcp",
            "args": [], "env": {}, "secret_env": [],
        },
        {
            "id": "github-remote-mcp", "name": "GitHub (Remoto Oficial)",
            "category": "Repositórios & Código",
            "description": "Issues, pull requests, repositórios e código pelo MCP remoto oficial do GitHub. Usa um Personal Access Token.",
            "package": "https://api.githubcopilot.com/mcp/", "version": "remoto",
            "runtime": "http", "url": "https://api.githubcopilot.com/mcp/",
            "auth_header_env": "GITHUB_REMOTE_PAT", "args": [], "env": {},
            "secret_env": ["GITHUB_REMOTE_PAT"],
        },
        {
            "id": "cloudflare-api-mcp", "name": "Cloudflare API",
            "category": "Desenvolvimento",
            "description": "Acessa ferramentas da API Cloudflare pelo MCP oficial. Exige um API Token com permissões limitadas ao necessário.",
            "package": "https://mcp.cloudflare.com/mcp", "version": "remoto",
            "runtime": "http", "url": "https://mcp.cloudflare.com/mcp",
            "auth_header_env": "CLOUDFLARE_API_TOKEN", "args": [], "env": {},
            "secret_env": ["CLOUDFLARE_API_TOKEN"],
        },
    ]


def preset_requirements(preset_id: str) -> list[str]:
    """Variáveis de credencial exigidas pelo preset indicado."""
    return list(REQUIRED_ENV.get(preset_id, []))


def _platform_key() -> str:
    """Chave da plataforma atual no mapa de artefatos de release."""
    if sys.platform.startswith("win"):
        return "Windows"
    if sys.platform == "darwin":
        return "Darwin"
    return "Linux"


def binary_target(preset: dict) -> Path:
    """Caminho onde o binário do preset será instalado (%TEMP%\\Ultron)."""
    release = preset.get("release") or {}
    binary = release.get("binary") or preset.get("package", "server")
    return _workspace("mcp", "bin", preset["id"], preset["version"]) / binary


def build_preset_entries(command: str | None = None) -> list[dict]:
    """Monta os presets no formato consumido pelo frontend.

    Cada entrada traz o comando pronto para execução (`command`/`args`), o
    ambiente não secreto (`env`) e a lista de credenciais que o usuário
    precisa cadastrar depois (`secret_env`).
    """
    npx = command or npx_command()
    entries: list[dict] = []
    for preset in _catalog():
        args = list(preset["args"])
        runtime = preset.get("runtime", "npx")
        installed_executable = None
        if runtime == "http":
            run_command = ""
            args = []
        elif runtime == "binary":
            # Servidores distribuídos como binário (ex.: GitHub oficial) são
            # baixados para %TEMP%\Ultron pelo instalador e executados direto.
            run_command = str(binary_target(preset))
        else:
            installed_executable = installed_npm_executable(preset)
            if installed_executable:
                run_command = str(installed_executable)
            else:
                package = f"{preset['package']}@{preset['version']}"
                run_command = npx
                args = ["-y", package, *args]
        entries.append({
            "id": preset["id"],
            "name": preset["name"],
            "category": preset["category"],
            "description": preset["description"],
            "icon": CATEGORY_ICONS.get(preset["category"], "🔌"),
            "package": preset["package"],
            "version": preset["version"],
            "runtime": runtime,
            "url": preset.get("url", ""),
            "auth_header_env": preset.get("auth_header_env", ""),
            "command": run_command,
            "args": args,
            "env": dict(preset["env"]),
            "secret_env": list(preset["secret_env"]),
            "tools_count": TOOLS_COUNT.get(preset["id"], ""),
            "detected": bool(installed_executable) or (runtime == "binary" and binary_target(preset).is_file()),
            "detected_version": preset["version"] if installed_executable or (runtime == "binary" and binary_target(preset).is_file()) else "",
        })
    return entries


def find_preset(preset_id: str, command: str | None = None) -> dict | None:
    """Localiza um preset do catálogo pelo identificador."""
    if not isinstance(preset_id, str) or not preset_id.strip():
        return None
    wanted = preset_id.strip()
    for entry in build_preset_entries(command):
        if entry["id"] == wanted:
            return entry
    return None


def npm_package_directory(preset: dict) -> Path:
    """Stable per-preset installation directory under the ULTRON temp workspace."""
    return Path(tempfile.gettempdir()) / "Ultron" / "mcp" / "packages" / str(preset["id"]) / str(preset["version"])


def installed_npm_executable(preset: dict) -> Path | None:
    """Return the npm-generated executable shim when this package is installed."""
    package_dir = npm_package_directory(preset)
    package_path = package_dir / "node_modules" / Path(*str(preset["package"]).split("/")) / "package.json"
    try:
        metadata = json.loads(package_path.read_text(encoding="utf-8"))
        bins = metadata.get("bin")
        if isinstance(bins, str):
            name = Path(str(preset["package"]).split("/")[-1]).stem
        elif isinstance(bins, dict) and bins:
            name = next(iter(bins))
        else:
            return None
        suffix = ".cmd" if sys.platform == "win32" else ""
        candidate = package_dir / "node_modules" / ".bin" / f"{name}{suffix}"
        return candidate if candidate.is_file() else None
    except (OSError, ValueError, TypeError):
        return None


def install_npm_package(preset: dict, *, repair: bool = False) -> Path:
    """Install a curated npm MCP into a stable ULTRON folder and return its shim."""
    existing = installed_npm_executable(preset)
    if existing and not repair:
        return existing
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise RuntimeError("Instale o Node.js LTS, que inclui o npm, para instalar este MCP.")
    target = npm_package_directory(preset)
    spec = f"{preset['package']}@{preset['version']}"
    try:
        result = subprocess.run(
            [npm, "install", "--prefix", str(target), "--no-save", "--no-audit", "--no-fund", spec],
            capture_output=True, text=True, timeout=180, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("A instalação do pacote MCP excedeu 3 minutos. Verifique a rede e tente novamente.") from exc
    if result.returncode != 0:
        raise RuntimeError("O npm não conseguiu instalar este pacote MCP. Verifique a rede e tente novamente.")
    executable = installed_npm_executable(preset)
    if executable is None:
        raise RuntimeError("O pacote foi baixado, mas não publicou um executável MCP reconhecido.")
    return executable


def _catalog_entry(preset_id: str) -> dict:
    """Devolve a definição bruta do catálogo (usada pelo instalador)."""
    for preset in _catalog():
        if preset["id"] == preset_id:
            return preset
    raise KeyError(preset_id)


def _download(url: str, destination: Path) -> None:
    """Baixa um artefato de release para o diretório de cache do ULTRON."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "ULTRON-MCP-Installer"})
    with urllib.request.urlopen(request, timeout=180) as response:
        with open(destination, "wb") as handle:
            shutil.copyfileobj(response, handle)


def _extract(archive: Path, destination: Path) -> None:
    """Extrai um .zip ou .tar.gz na pasta de destino."""
    destination.mkdir(parents=True, exist_ok=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(destination)
        return
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(destination)


def repair_managed_launcher(server: dict, code: str) -> tuple[str, list[str]] | None:
    """Restore only launchers provisioned by this catalog, retaining user arguments."""
    preset = next((item for item in _catalog() if item["id"] == server["id"]), None)
    if preset is None:
        return None
    command = Path(server["command"].strip().strip('"'))
    parts = tuple(part.casefold() for part in command.parts)
    args = list(server.get("args") or [])
    target_folder = (preset["id"].casefold(), str(preset["version"]).casefold())
    runtime = preset.get("runtime", "npx")
    if runtime == "binary":
        target = binary_target(preset)
        owned = parts[-6:] == ("ultron", "mcp", "bin", *target_folder, target.name.casefold())
        if owned and code == "command_missing":
            return str(install_binary(preset)), args
        return None
    if runtime != "npx":
        return None
    legacy = command.name.lower() in ("npx", "npx.cmd", "npx.exe") and args[:2] == [
        "-y", f"{preset['package']}@{preset['version']}",
    ]
    owned = parts[-8:-1] == ("ultron", "mcp", "packages", *target_folder, "node_modules", ".bin")
    if legacy or owned:
        reinstall = owned and code in ("dependency_missing", "dependency_install_failed")
        executable = install_npm_package(preset, repair=reinstall)
        return str(executable), args[2:] if legacy else args
    return None


def install_binary(preset: dict) -> Path:
    """Baixa e extrai o binário oficial do preset em %TEMP%\\Ultron.

    Devolve o caminho do executável pronto para uso. A operação é
    idempotente: se o binário já existe, nada é baixado novamente.
    """
    release = preset.get("release") or {}
    if not release:
        raise ValueError("Preset sem artefato de release definido.")
    target = binary_target(preset)
    if target.exists():
        return target
    asset = (release.get("assets") or {}).get(_platform_key())
    if not asset:
        raise ValueError("Nenhum artefato disponível para esta plataforma.")
    url = (f"https://github.com/{release['repo']}/releases/download/"
           f"{release['tag']}/{asset}")
    cache = _workspace("mcp", "downloads")
    archive = cache / asset
    if not archive.exists():
        _download(url, archive)
    staging = cache / f"{preset['id']}-{preset['version']}"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    _extract(archive, staging)
    found = next((p for p in staging.rglob(target.name) if p.is_file()), None)
    if found is None:
        for candidate in staging.rglob("*"):
            if candidate.is_file() and candidate.suffix.lower() in (".exe", ""):
                found = candidate
                break
    if found is None:
        raise ValueError("Artefato do servidor MCP não encontrado após a extração.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(found), str(target))
    return target
