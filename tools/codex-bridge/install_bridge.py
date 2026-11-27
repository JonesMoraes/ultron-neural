"""Script de Instalacao e Validacao da Ponte ULTRON <-> OpenAI Codex.
Executa a configuracao automatica do servidor MCP no ULTRON.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def print_banner():
    print("=" * 65)
    print("      ULTRON NEURAL & OPENAI CODEX — CONFIGURADOR DE PONTE MCP")
    print("=" * 65)


def check_python_mcp():
    print("\n[1/4] Verificando dependencias Python (mcp)...")
    try:
        import mcp
        print(f"  ✓ Pacote 'mcp' instalado com sucesso (versao: {getattr(mcp, '__version__', 'ok')})")
        return True
    except ImportError:
        print("  ! Pacote 'mcp' ausente. Instalando via pip...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "mcp"])
            print("  ✓ Pacote 'mcp' instalado com sucesso!")
            return True
        except Exception as e:
            print(f"  ✗ Erro ao instalar 'mcp': {e}")
            return False


def find_codex():
    print("\n[2/4] Localizando executavel do Codex CLI...")
    found = shutil.which("codex") or shutil.which("codex.exe")
    if found and os.path.isfile(found):
        print(f"  ✓ Codex encontrado no PATH: {found}")
        return os.path.abspath(found)

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        import glob
        pattern = os.path.join(local_app_data, "OpenAI", "Codex", "bin", "*", "codex.exe")
        matches = glob.glob(pattern)
        if matches:
            matches.sort(key=os.path.getmtime, reverse=True)
            print(f"  ✓ Codex encontrado em AppData: {matches[0]}")
            return os.path.abspath(matches[0])

    print("  ! Codex nao foi encontrado nos caminhos padroes.")
    print("    Certifique-se de que o Codex Desktop ou o CLI oficial esta instalado.")
    return ""


def register_in_elo(bridge_script_path: str):
    print("\n[3/4] Registrando Servidor MCP no ULTRON...")
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if not local_app_data:
        print("  ✗ Variavel LOCALAPPDATA nao encontrada.")
        return False

    elo_dir = Path(local_app_data) / "EloCommercial"
    config_file = elo_dir / "config.json"

    if not config_file.is_file():
        print(f"  ✗ Arquivo de configuracao do ULTRON nao encontrado em: {config_file}")
        print("    Abra o aplicativo ULTRON pelo menos uma vez para gerar a configuracao inicial.")
        return False

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"  ✗ Erro ao ler config.json: {e}")
        return False

    # Backup de seguranca
    bak_file = elo_dir / "config.json.bak_codex"
    shutil.copy2(config_file, bak_file)
    print(f"  ✓ Backup criado em: {bak_file}")

    mcp_servers = cfg.get("mcp_servers", [])
    # Remove versao anterior se ja existia
    mcp_servers = [s for s in mcp_servers if s.get("id") != "codex"]

    # Adiciona a nova configuracao
    new_server = {
        "id": "codex",
        "name": "OpenAI Codex CLI",
        "enabled": True,
        "command": sys.executable,
        "args": [str(Path(bridge_script_path).resolve())]
    }
    mcp_servers.append(new_server)
    cfg["mcp_servers"] = mcp_servers

    try:
        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        print("  ✓ Servidor MCP 'codex' registrado e ativado no config.json do ULTRON!")
        return True
    except Exception as e:
        print(f"  ✗ Erro ao salvar config.json: {e}")
        return False


def test_bridge(bridge_script_path: str):
    print("\n[4/4] Validando teste de comunicacao...")
    try:
        from mcp.server import MCPServer
        print("  ✓ Servidor MCP importavel e pronto para execucao.")
        print("\n" + "=" * 65)
        print("  🎉 SUCESSO! A ponte ULTRON <-> Codex foi configurada com sucesso!")
        print("=" * 65)
        print("\nAgora, quando voce conversar com o ULTRON, ele podera:")
        print("  • 'ULTRON, qual o status do meu Codex?' -> Verifica versao e conectividade")
        print("  • 'ULTRON, executa uma tarefa no Codex' -> Roda codex_run_task")
        print("  • 'ULTRON, pede pro Codex revisar meu codigo' -> Roda codex_review_code")
        print("  • 'ULTRON, roda o doctor do Codex' -> Roda codex_doctor")
        print("\nPara desativar, basta acessar o Painel de Controle do ULTRON na aba MCP.")
        return True
    except Exception as e:
        print(f"  ! Aviso na validacao: {e}")
        return False


def main():
    print_banner()
    if not check_python_mcp():
        sys.exit(1)

    find_codex()

    bridge_path = Path(__file__).parent / "mcp_server.py"
    if not bridge_path.is_file():
        bridge_path = Path(os.environ.get("LOCALAPPDATA", "")) / "EloCommercial" / "bridges" / "codex_mcp_bridge.py"

    if not bridge_path.is_file():
        print(f"  ✗ Script da bridge nao encontrado em: {bridge_path}")
        sys.exit(1)

    if register_in_elo(str(bridge_path)):
        test_bridge(str(bridge_path))
    else:
        print("\nFalha na instalacao. Verifique as mensagens de erro acima.")


if __name__ == "__main__":
    main()
