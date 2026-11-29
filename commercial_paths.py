"""Dados do usuário separados da instalação e do código distribuído."""
import os
from pathlib import Path
import sys

def persona_data_path(parent: Path, persona: str) -> Path:
    """Retorna o diretório de dados da persona vigente."""
    return parent / persona


def get_data_dir() -> Path:
    override = os.environ.get('ELO_DATA_DIR')
    if override:
        root = Path(override).expanduser().resolve()
    elif os.name == 'nt':
        root = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'EloCommercial'
    elif sys.platform == 'darwin':
        root = Path.home() / 'Library/Application Support/EloCommercial'
    else:
        root = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'elo-commercial'
    root.mkdir(parents=True, exist_ok=True)
    if os.name != 'nt':
        root.chmod(0o700)
    return root
