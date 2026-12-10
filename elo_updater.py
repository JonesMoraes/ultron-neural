"""Safe source updates and verified GitHub Release updates for ULTRON."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


OFFICIAL_REMOTE_HTTPS = "https://github.com/JonesMoraes/ultron-neural.git"
OFFICIAL_REMOTE_SSH = "git@github.com:JonesMoraes/ultron-neural.git"
LATEST_RELEASE_API = "https://api.github.com/repos/JonesMoraes/ultron-neural/releases/latest"
UPDATE_MANIFEST_NAME = "ultron-update.json"
MAX_RELEASE_METADATA_BYTES = 1024 * 1024
MAX_UPDATE_MANIFEST_BYTES = 64 * 1024
MAX_INSTALLER_BYTES = 2 * 1024 * 1024 * 1024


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


def _version_file() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "ultron_version.json"
    return _project_root() / "ultron_version.json"


def _current_version() -> str:
    try:
        payload = json.loads(_version_file().read_text(encoding="utf-8"))
        version = str(payload.get("version", "")).strip()
        if _parse_version(version):
            return version
    except (OSError, ValueError, TypeError):
        pass
    return "2.8.1.0"


def _parse_version(value: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+(?:\.\d+){2,3})", str(value).strip(), flags=re.IGNORECASE)
    if not match:
        return None
    try:
        parts = tuple(int(part) for part in match.group(1).split("."))
    except ValueError:
        return None
    return parts + (0,) * (4 - len(parts))


def _release_json() -> dict:
    request = Request(
        LATEST_RELEASE_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ULTRON-Neural-Updater"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read(MAX_RELEASE_METADATA_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise UpdateError("Não foi possível consultar as versões publicadas no GitHub.") from exc
    if len(raw) > MAX_RELEASE_METADATA_BYTES:
        raise UpdateError("A resposta do GitHub excedeu o limite esperado.")
    try:
        release = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("O GitHub retornou dados de atualização inválidos.") from exc
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        raise UpdateError("Não há uma versão estável publicada para o ULTRON.")
    return release


def _official_asset_url(asset: dict) -> str:
    url = str(asset.get("browser_download_url", ""))
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise UpdateError("O GitHub informou um endereço de download não confiável.")
    expected_prefix = "/JonesMoraes/ultron-neural/releases/download/"
    if not parsed.path.startswith(expected_prefix):
        raise UpdateError("O arquivo não pertence às publicações oficiais do ULTRON.")
    return url


def _release_update_info() -> dict:
    release = _release_json()
    latest_version = str(release.get("tag_name", "")).removeprefix("v")
    latest_parts = _parse_version(latest_version)
    if latest_parts is None:
        raise UpdateError("A publicação mais recente não informa uma versão válida.")

    assets = release.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("A publicação mais recente ainda não contém os arquivos do instalador.")
    manifest_asset = next(
        (asset for asset in assets if isinstance(asset, dict) and asset.get("name") == UPDATE_MANIFEST_NAME),
        None,
    )
    if not manifest_asset:
        raise UpdateError("A publicação mais recente não contém o manifesto de atualização.")
    manifest_url = _official_asset_url(manifest_asset)
    try:
        request = Request(manifest_url, headers={"User-Agent": "ULTRON-Neural-Updater"})
        with urlopen(request, timeout=30) as response:
            raw_manifest = response.read(MAX_UPDATE_MANIFEST_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise UpdateError("Não foi possível obter os dados da atualização no GitHub.") from exc
    if len(raw_manifest) > MAX_UPDATE_MANIFEST_BYTES:
        raise UpdateError("O manifesto da atualização excedeu o limite esperado.")
    try:
        manifest = json.loads(raw_manifest.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("O manifesto publicado está inválido.") from exc
    if not isinstance(manifest, dict) or manifest.get("version") != latest_version:
        raise UpdateError("A versão do manifesto não corresponde à publicação do GitHub.")

    installer_name = str(manifest.get("asset", ""))
    digest = str(manifest.get("sha256", "")).lower()
    if not re.fullmatch(r"Instalar_ULTRON_Neural-[\w.-]+\.exe", installer_name):
        raise UpdateError("O manifesto aponta para um instalador com nome inválido.")
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise UpdateError("O manifesto não contém uma assinatura SHA-256 válida.")
    installer_asset = next(
        (asset for asset in assets if isinstance(asset, dict) and asset.get("name") == installer_name),
        None,
    )
    if not installer_asset:
        raise UpdateError("O instalador indicado não está anexado à publicação.")
    size = installer_asset.get("size")
    if isinstance(size, int) and (size <= 0 or size > MAX_INSTALLER_BYTES):
        raise UpdateError("O tamanho do instalador publicado não é válido.")

    return {
        "version": latest_version,
        "version_parts": latest_parts,
        "installer_name": installer_name,
        "installer_url": _official_asset_url(installer_asset),
        "sha256": digest,
        "size": size if isinstance(size, int) else None,
        "release_url": str(release.get("html_url", "https://github.com/JonesMoraes/ultron-neural/releases")),
    }


def _check_release_updates() -> dict:
    current_version = _current_version()
    current_parts = _parse_version(current_version) or (2, 8, 1, 0)
    release = _release_update_info()
    behind = int(release["version_parts"] > current_parts)
    if behind:
        message = f"A versão {release['version']} está disponível para instalação."
    else:
        message = "O ULTRON já está atualizado."
    return {
        "ok": True,
        "channel": "release",
        "current_version": current_version,
        "latest_version": release["version"],
        "release_url": release["release_url"],
        "behind": behind,
        "can_apply": bool(behind),
        "updated": False,
        "message": message,
    }


def check_for_updates() -> dict:
    if getattr(sys, "frozen", False):
        return _check_release_updates()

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
        "channel": "source",
        "branch": branch,
        "latest_commit": latest_commit,
        "behind": behind,
        "ahead": ahead,
        "local_changes": local_changes,
        "can_apply": can_apply,
        "updated": False,
        "message": message,
    }


def _download_and_launch_installer(release: dict) -> dict:
    if os.name != "nt":
        raise UpdateError("A atualização pelo instalador está disponível somente no Windows.")
    temp_dir = Path(tempfile.gettempdir()) / "ULTRON-Neural-Updates"
    try:
        temp_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f"ultron-{release['version']}-", suffix=".exe.part", dir=temp_dir
        )
        digest = hashlib.sha256()
        total = 0
        request = Request(release["installer_url"], headers={"User-Agent": "ULTRON-Neural-Updater"})
        with os.fdopen(fd, "wb") as output, urlopen(request, timeout=60) as response:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_INSTALLER_BYTES or (release["size"] and total > release["size"]):
                    raise UpdateError("O instalador baixado excedeu o tamanho publicado.")
                output.write(chunk)
                digest.update(chunk)
        if release["size"] and total != release["size"]:
            raise UpdateError("O tamanho do instalador baixado não corresponde ao publicado.")
        if digest.hexdigest() != release["sha256"]:
            raise UpdateError("A verificação de integridade do instalador falhou. Nada foi instalado.")
        installer = Path(temp_name).with_suffix("")
        os.replace(temp_name, installer)
        subprocess.Popen(
            [str(installer), "/SP-"],
            cwd=installer.parent,
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except UpdateError:
        try:
            Path(temp_name).unlink(missing_ok=True)
        except (OSError, UnboundLocalError):
            pass
        raise
    except (HTTPError, URLError, TimeoutError, OSError, subprocess.SubprocessError) as exc:
        try:
            Path(temp_name).unlink(missing_ok=True)
        except (OSError, UnboundLocalError):
            pass
        raise UpdateError("Não foi possível baixar ou abrir o instalador da atualização.") from exc
    return {
        "ok": True,
        "channel": "release",
        "updated": True,
        "restart_required": True,
        "latest_version": release["version"],
        "message": (
            f"O instalador da versão {release['version']} foi aberto. "
            "Siga as etapas; suas chaves, memórias e configurações serão preservadas."
        ),
    }


def apply_updates() -> dict:
    if getattr(sys, "frozen", False):
        result = _check_release_updates()
        if not result["can_apply"]:
            return result
        release = _release_update_info()
        return _download_and_launch_installer(release)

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
