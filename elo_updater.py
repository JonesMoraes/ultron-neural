"""Safe fast-forward updates from the official ULTRON Neural repository."""

from __future__ import annotations

import subprocess
from pathlib import Path


OFFICIAL_REMOTE_HTTPS = "https://github.com/JonesMoraes/ultron-neural.git"
OFFICIAL_REMOTE_SSH = "git@github.com:JonesMoraes/ultron-neural.git"


class UpdateError(RuntimeError):
    pass


def _project_root() -> Path:
    return Path(__file__).resolve().parent


def _git(root: Path, *args: str, timeout: int = 90) -> str:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise UpdateError("O Git não está instalado neste computador.") from exc
    except subprocess.TimeoutExpired as exc:
        raise UpdateError("A conexão com o repositório demorou demais. Tente novamente.") from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise UpdateError(detail[-1] if detail else "O Git não conseguiu concluir a operação.")
    return result.stdout.strip()


def _official_upstream(root: Path) -> tuple[str, str]:
    if not (root / ".git").exists():
        raise UpdateError("Esta instalação não contém um repositório Git atualizável.")
    remote = _git(root, "remote", "get-url", "origin")
    if remote.casefold() not in {OFFICIAL_REMOTE_HTTPS.casefold(), OFFICIAL_REMOTE_SSH.casefold()}:
        raise UpdateError("A origem Git não corresponde ao repositório oficial do ULTRON Neural.")
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    remote_name, separator, branch = upstream.partition("/")
    if not separator or remote_name != "origin" or not branch:
        raise UpdateError("A branch atual não acompanha uma branch oficial de origin.")
    return remote, upstream


def check_for_updates() -> dict:
    root = _project_root()
    _official_upstream(root)
    branch = _git(root, "branch", "--show-current")
    _git(root, "fetch", "--quiet", "origin", timeout=120)
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    counts = _git(root, "rev-list", "--left-right", "--count", f"HEAD...{upstream}").split()
    if len(counts) != 2:
        raise UpdateError("O Git retornou uma contagem de atualizações inválida.")
    ahead, behind = (int(value) for value in counts)
    status = _git(root, "status", "--porcelain", "--untracked-files=normal")
    local_changes = sum(1 for line in status.splitlines() if line.strip())
    latest_commit = _git(root, "rev-parse", "--short", upstream)
    can_apply = behind > 0 and ahead == 0 and local_changes == 0
    if local_changes:
        message = "Há alterações locais. O ULTRON não aplicará atualizações para preservá-las."
    elif ahead:
        message = "Esta branch tem commits locais e não pode ser atualizada automaticamente com segurança."
    elif behind:
        message = f"{behind} atualização(ões) oficial(is) disponível(is)."
    else:
        message = "O ULTRON já está atualizado."
    return {
        "ok": True,
        "branch": branch,
        "latest_commit": latest_commit,
        "behind": behind,
        "ahead": ahead,
        "local_changes": local_changes,
        "can_apply": can_apply,
        "updated": False,
        "message": message,
    }


def apply_updates() -> dict:
    result = check_for_updates()
    if not result["can_apply"]:
        return result

    root = _project_root()
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    _git(root, "merge", "--ff-only", upstream, timeout=120)
    result.update(
        {
            "updated": True,
            "can_apply": False,
            "behind": 0,
            "latest_commit": _git(root, "rev-parse", "--short", "HEAD"),
            "message": "Atualização aplicada. Feche e reabra o ULTRON para carregar a nova versão.",
            "restart_required": True,
        }
    )
    return result
