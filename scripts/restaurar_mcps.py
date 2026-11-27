"""Import the previous ULTRON profile's MCP connections into a local source profile."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import elo_config
import secret_store

PROFILE = "ULTRON-Neural-Recuperado"
WHATSAPP_BRIDGE_CLIENTS = {"whatsapp-mcp", "whatsapp-lukashaas"}


def read_profile(directory: Path) -> tuple[list[dict], dict]:
    os.environ["ELO_DATA_DIR"] = str(directory)
    config_path = directory / "config.json"
    config = json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.is_file() else {}
    return config.get("mcp_servers", []), secret_store.read_secrets().get("mcp_env", {})


def bundled_path(value: str) -> str:
    path = Path(value)
    if path.is_absolute() and "mcp-bundle" in path.parts:
        bundle = path.parts.index("mcp-bundle")
        candidate = ROOT.joinpath(*path.parts[bundle:])
        if candidate.is_file():
            return str(candidate)
    return value


def rebind(server: dict, origin: Path) -> None:
    server["command"] = bundled_path(server["command"])
    server["args"] = [bundled_path(arg) for arg in server["args"]]
    if server["id"] == "openai-codex":
        server["command"] = sys.executable
        server["args"][0:1] = [str(ROOT / "tools/codex-bridge/mcp_server.py")]
    elif server["id"] == "browser-agent-chrome":
        server["args"][0:1] = [str(ROOT / "tools/browser-agent/mcp-server.mjs")]
    elif server["id"] in WHATSAPP_BRIDGE_CLIENTS:
        # Look up the existing authenticated bridge in the original profile.
        server["env"].setdefault("ELO_DATA_DIR", str(origin))
    command = server["command"]
    if not (Path(command).is_file() or shutil.which(command)):
        raise ValueError(f"Executável indisponível para o MCP {server['id']}.")


def import_connections(origin: Path, destination: Path) -> tuple[int, int]:
    if origin == destination:
        raise ValueError("Escolha pastas diferentes para a origem e o destino.")
    if not (origin / "config.json").is_file():
        raise ValueError("A configuração da instalação anterior não foi encontrada.")

    previous, previous_env = read_profile(origin)
    current, current_env = read_profile(destination)
    known = {server["id"] for server in current}
    imported = []
    for definition in previous:
        ident = definition["id"]
        if ident in known:
            continue
        server = {**definition, "env": dict(previous_env.get(ident, {}))}
        rebind(server, origin)
        imported.append(server)
    if not imported:
        return 0, len(current)

    merged = [
        {**server, "env": dict(current_env.get(server["id"], {}))}
        for server in current
    ] + imported

    # A retry starts from the unchanged profile if either write fails.
    files = [destination / "config.json", destination / "secrets.dpapi"]
    snapshot = {path: path.read_bytes() if path.exists() else None for path in files}
    try:
        elo_config.save_config({"mcp_servers": merged})
        if elo_config.get_runtime_mcp_servers() != merged:
            raise RuntimeError("A verificação das conexões restauradas falhou.")
    except Exception:
        for path, content in snapshot.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                with tempfile.NamedTemporaryFile(dir=destination, delete=False) as temporary:
                    temporary.write(content)
                os.replace(temporary.name, path)
        raise

    return len(imported), len(merged)


def main() -> int:
    if sys.platform != "win32":
        print("Esta restauração usa o cofre DPAPI da instalação Windows.", file=sys.stderr)
        return 1
    local = Path(os.environ["LOCALAPPDATA"])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origem", type=Path, default=local / "EloCommercial")
    parser.add_argument("--destino", type=Path, default=local / PROFILE)
    options = parser.parse_args()
    try:
        imported, total = import_connections(options.origem.resolve(), options.destino.resolve())
    except (ValueError, RuntimeError, OSError) as error:
        print(f"Não foi possível restaurar os MCPs ({type(error).__name__}). Verifique os perfis e os executáveis locais.", file=sys.stderr)
        return 1
    print(f"MCPs importados: {imported}. Total no perfil: {total}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

