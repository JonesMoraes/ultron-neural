"""
Módulo de Integração com o Spotify Desktop via CLI Oficial nativa do Windows Store.
Localização típica: %LOCALAPPDATA%\\Microsoft\\WindowsApps\\spotify_cli.exe
"""
import json
import logging
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from typing import Any, Optional

logger = logging.getLogger(__name__)

SPOTIFY_CLI_DEFAULT_PATH = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\spotify_cli.exe")


def get_spotify_cli_path() -> Optional[str]:
    """Localiza o binário spotify_cli.exe no PATH ou na pasta do WindowsApps."""
    which_path = shutil.which("spotify_cli.exe")
    if which_path and os.path.isfile(which_path):
        return which_path
    which_no_ext = shutil.which("spotify_cli")
    if which_no_ext and os.path.isfile(which_no_ext):
        return which_no_ext
    if os.path.isfile(SPOTIFY_CLI_DEFAULT_PATH):
        return SPOTIFY_CLI_DEFAULT_PATH
    return None


def is_cli_available() -> bool:
    """Retorna True se spotify_cli.exe estiver instalado e acessível no sistema."""
    return get_spotify_cli_path() is not None


def run_cli_command(args: list[str], timeout_s: float = 3.5) -> tuple[int, str, Optional[Any]]:
    """Executa um comando no spotify_cli.exe garantindo saída estruturada em JSON."""
    cli_path = get_spotify_cli_path()
    if not cli_path:
        return -1, "spotify_cli.exe não encontrado no sistema.", None

    cmd = [cli_path] + args + ["--format", "json"]
    env = os.environ.copy()
    if "SPOTIFY_CLI_PORT" not in env:
        env["SPOTIFY_CLI_PORT"] = "7768"

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env=env,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        parsed_json = None
        if out:
            try:
                parsed_json = json.loads(out)
            except Exception:
                pass
        return proc.returncode, out or err, parsed_json
    except subprocess.TimeoutExpired:
        logger.warning("[spotify_cli] Timeout de %.1fs ao executar: %s", timeout_s, args)
        return -2, "Timeout ao comunicar com spotify_cli", None
    except Exception as exc:
        logger.warning("[spotify_cli] Erro de execução: %s", exc)
        return -3, str(exc), None


def get_status(*, timeout_s: float = 3.5) -> dict[str, Any]:
    """Verifica se o Spotify Desktop está em execução e se o usuário está logado."""
    code, msg, data = run_cli_command(["status"], timeout_s=timeout_s)
    if code == 0 and isinstance(data, dict):
        return data
    return {"running": False, "logged_in": False, "error": msg}


def get_me() -> Optional[dict[str, Any]]:
    """Obtém os dados do perfil do usuário atualmente conectado ao Spotify Desktop."""
    code, msg, data = run_cli_command(["me"])
    if code == 0 and isinstance(data, dict):
        return data
    return None


def get_now_playing(*, timeout_s: float = 3.5) -> Optional[dict[str, Any]]:
    """Obtém metadados exatos da faixa em reprodução no Spotify Desktop via CLI."""
    code, msg, data = run_cli_command(["now-playing"], timeout_s=timeout_s)
    if code == 0 and isinstance(data, dict):
        cp = data.get("currently_playing")
        if isinstance(cp, dict):
            desc = cp.get("description", "")
            title = desc
            artist = "Spotify"
            if " — " in desc:
                parts = desc.split(" — ", 1)
                title, artist = parts[0].strip(), parts[1].strip()
            elif " - " in desc:
                parts = desc.split(" - ", 1)
                title, artist = parts[0].strip(), parts[1].strip()
            return {
                "title": title,
                "artist": artist,
                "description": desc,
                "uri": cp.get("uri", ""),
                "is_playing": bool(cp.get("is_playing", False)),
                "context": cp.get("context_description", ""),
            }
    return None


def wait_for_playback(
    matches: Callable[[dict[str, Any]], bool],
    *,
    timeout_s: float = 4.0,
) -> Optional[dict[str, Any]]:
    """Confirma uma mudança lendo o estado do Spotify, com tentativas limitadas."""
    deadline = time.monotonic() + max(0.5, float(timeout_s))
    for attempt in range(8):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if attempt:
            delay = min(0.2, remaining)
            time.sleep(delay)
            remaining -= delay
        if remaining <= 0:
            break
        current = get_now_playing(timeout_s=min(remaining, 2.0))
        if current and matches(current):
            return current
    return None


def play_uri(uri: str = "") -> tuple[bool, str]:
    """Inicia ou retoma reprodução de uma URI oficial do Spotify (música, álbum, playlist)."""
    args = ["play"]
    if uri:
        args.append(uri)
    code, msg, _ = run_cli_command(args)
    return code == 0, msg


def pause() -> tuple[bool, str]:
    """Pausa a reprodução no Spotify Desktop."""
    code, msg, _ = run_cli_command(["pause"])
    return code == 0, msg


def resume() -> tuple[bool, str]:
    """Retoma a reprodução pausada no Spotify Desktop."""
    code, msg, _ = run_cli_command(["resume"])
    return code == 0, msg


def next_track() -> tuple[bool, str]:
    """Pula para a próxima faixa no Spotify Desktop."""
    code, msg, _ = run_cli_command(["next"])
    return code == 0, msg


def previous_track() -> tuple[bool, str]:
    """Retorna para a faixa anterior no Spotify Desktop."""
    code, msg, _ = run_cli_command(["previous"])
    return code == 0, msg


def seek(position_ms: int, relative: bool = False) -> tuple[bool, str]:
    """Avança ou retrocede para uma posição na faixa (em milissegundos)."""
    args = ["seek", str(position_ms)]
    if relative:
        args.append("--relative")
    code, msg, _ = run_cli_command(args)
    return code == 0, msg


def set_volume(level: float, *, local_only: bool = False) -> tuple[bool, str]:
    """Ajusta o volume do Spotify Desktop (entre 0.0 e 1.0)."""
    level = max(0.0, min(1.0, float(level)))
    if local_only and not any(
        dev.get("is_active") and (dev.get("is_self") or dev.get("is_local"))
        for dev in _playback_devices()
    ):
        return False, "O Spotify deste computador não é o dispositivo ativo."
    code, msg, _ = run_cli_command(["volume", f"{level:.2f}"])
    return code == 0, msg


def _playback_devices() -> list[dict[str, Any]]:
    code, _, data = run_cli_command(["devices", "list"])
    if code == 0 and isinstance(data, dict) and isinstance(data.get("devices"), list):
        return [dev for dev in data["devices"] if isinstance(dev, dict)]
    return []


def get_current_volume(*, local_only: bool = False) -> Optional[int]:
    """Obtém o volume reportado pelo dispositivo Spotify selecionado."""
    devices = _playback_devices()
    local = [dev for dev in devices if dev.get("is_self") or dev.get("is_local")]
    candidates = [dev for dev in devices if dev.get("is_active")] + local
    if local_only:
        candidates = [dev for dev in local if dev.get("is_active")] + local
    for dev in candidates:
        volume = dev.get("volume")
        if type(volume) is int and 0 <= volume <= 100:
            return volume
    return None


def like_track(uri: str = "") -> tuple[bool, str]:
    """Salva a faixa especificada (ou a faixa em reprodução) nas Músicas Curtidas do usuário."""
    return _set_track_liked(uri, True)


def unlike_track(uri: str = "") -> tuple[bool, str]:
    """Remove a faixa das Músicas Curtidas do usuário."""
    return _set_track_liked(uri, False)


def _set_track_liked(uri: str, liked: bool) -> tuple[bool, str]:
    target = uri or (get_now_playing() or {}).get("uri", "")
    if not target.startswith("spotify:track:"):
        return False, "Nenhuma faixa do Spotify disponível para alterar nos favoritos."
    if is_track_liked(target) is liked:
        return True, ""
    code, msg, _ = run_cli_command(["library", "add" if liked else "remove", target])
    if code != 0 and code != -2:
        return False, msg
    for attempt in range(3):
        if attempt:
            time.sleep(0.15)
        if is_track_liked(target) is liked:
            return True, ""
    return False, "O Spotify ainda não confirmou a alteração nos favoritos."


def is_track_liked(uri: str) -> Optional[bool]:
    """Verifica se a faixa (URI) já está salva nas Músicas Curtidas."""
    if not uri:
        return None
    code, _, data = run_cli_command(["library", "contains", uri])
    if code != 0:
        return None
    if isinstance(data, dict) and isinstance(data.get("contains"), dict):
        answer = data["contains"].get(uri)
        return answer if isinstance(answer, bool) else None
    if isinstance(data, list) and data and isinstance(data[0], bool):
        return data[0]
    return None


def _extract_search_items(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        items = value.get("items", [])
        if isinstance(items, list):
            return items
    return []


def search_catalog(query: str, type_: str = "track", limit: int = 5) -> list[dict[str, Any]]:
    """Pesquisa no catálogo do Spotify por faixas, artistas ou playlists."""
    clean_q = (query or "").strip()
    if not clean_q:
        return []
    args = ["search", clean_q, "--limit", str(limit)]
    if type_:
        args.extend(["--type", type_])
    code, msg, data = run_cli_command(args)
    if code == 0 and isinstance(data, dict):
        raw_list: list[Any] = []
        selected_type = ""
        if type_:
            key = f"{type_}s" if not type_.endswith("s") else type_
            raw_list = _extract_search_items(data.get(key))
            selected_type = key[:-1] if key.endswith("s") else key
        else:
            ordered_cats: list[str] = []
            raw_order = data.get("categories_order")
            if isinstance(raw_order, list):
                for cat in raw_order:
                    if isinstance(cat, str) and cat not in ordered_cats:
                        ordered_cats.append(cat)
            for fallback_cat in ("tracks", "playlists", "artists", "albums"):
                if fallback_cat not in ordered_cats:
                    ordered_cats.append(fallback_cat)
            for cat in ordered_cats:
                sub = _extract_search_items(data.get(cat))
                if sub:
                    raw_list = sub
                    selected_type = cat[:-1] if cat.endswith("s") else cat
                    break
        normalized = []
        for it in raw_list:
            if isinstance(it, dict):
                item_copy = dict(it)
                if "title" not in item_copy and "name" in item_copy:
                    item_copy["title"] = item_copy["name"]
                if "artist" not in item_copy:
                    if isinstance(item_copy.get("artists"), list):
                        item_copy["artist"] = ", ".join(
                            str(a.get("name") or "").strip() if isinstance(a, dict) else str(a).strip()
                            for a in item_copy["artists"]
                            if a
                        ).strip(", ")
                    elif item_copy.get("author"):
                        item_copy["artist"] = item_copy["author"]
                if selected_type and "type" not in item_copy:
                    item_copy["type"] = selected_type
                normalized.append(item_copy)
        return normalized
    return []


def list_user_playlists(limit: int = 200) -> list[dict[str, Any]]:
    """Lista as playlists salvas na biblioteca do usuário."""
    code, msg, data = run_cli_command(["library", "list", "--type", "playlist", "--limit", str(limit)])
    if code == 0 and isinstance(data, dict):
        items = data.get("items")
        return items if isinstance(items, list) else []
    elif code == 0 and isinstance(data, list):
        return data
    return []


def get_playlist(uri: str, *, include_tracks: bool = False, limit: int = 20) -> Optional[dict[str, Any]]:
    """Obtém os metadados (e opcionalmente as faixas) de uma playlist."""
    clean_uri = (uri or "").strip()
    if not clean_uri:
        return None
    args = ["playlist", "get", clean_uri]
    if include_tracks:
        args.extend(["--limit", str(max(1, min(100, int(limit))))])
    else:
        args.append("--no-tracks")
    code, _, data = run_cli_command(args)
    return data if code == 0 and isinstance(data, dict) else None


def add_tracks_to_playlist(playlist_uri: str, track_uris: list[str]) -> tuple[bool, str]:
    """Adiciona uma ou mais faixas (URIs) a uma playlist do usuário."""
    clean_playlist = (playlist_uri or "").strip()
    clean_tracks = [u.strip() for u in (track_uris or []) if u and u.strip()]
    if not clean_playlist or not clean_tracks:
        return False, "Informe a URI da playlist e ao menos uma URI de faixa."
    code, msg, _ = run_cli_command(["playlist", "add", clean_playlist] + clean_tracks)
    return code == 0, msg


def remove_tracks_from_playlist(playlist_uri: str, positions: list[int]) -> tuple[bool, str]:
    """Remove faixas nas posições 0-based informadas de uma playlist."""
    clean_playlist = (playlist_uri or "").strip()
    pos_list = [str(int(p)) for p in (positions or []) if int(p) >= 0]
    if not clean_playlist or not pos_list:
        return False, "Informe a URI da playlist e as posições (0-based) a remover."
    code, msg, _ = run_cli_command(["playlist", "remove", clean_playlist, "--positions", ",".join(pos_list)])
    return code == 0, msg


def get_queue() -> Optional[dict[str, Any]]:
    """Retorna a fila de reprodução atual no Spotify Desktop."""
    code, _, data = run_cli_command(["queue", "list"])
    return data if code == 0 and isinstance(data, dict) else None


def add_to_queue(uri: str) -> tuple[bool, str]:
    """Adiciona uma faixa (URI) à fila de reprodução do Spotify."""
    clean_uri = (uri or "").strip()
    if not clean_uri:
        return False, "URI inválida para adicionar à fila."
    code, msg, _ = run_cli_command(["queue", "add", clean_uri])
    return code == 0, msg


def set_shuffle(enabled: bool) -> tuple[bool, str]:
    """Ativa ou desativa o modo aleatório (shuffle)."""
    code, msg, _ = run_cli_command(["shuffle", "on" if enabled else "off"])
    return code == 0, msg


def set_repeat(mode: str = "off") -> tuple[bool, str]:
    """Define o modo de repetição ('off', 'context' ou 'track')."""
    clean_mode = (mode or "off").strip().lower()
    if clean_mode not in ("off", "context", "track"):
        return False, "Modo de repetição inválido. Use 'off', 'context' ou 'track'."
    code, msg, _ = run_cli_command(["repeat", clean_mode])
    return code == 0, msg


def get_history(kind: str = "recent", item_type: str = "", limit: int = 10) -> Optional[Any]:
    """Consulta histórico recente ('recent') ou itens mais tocados ('top')."""
    sub = "top" if (kind or "").strip().lower() == "top" else "recent"
    args = ["history", sub, "--limit", str(max(1, min(50, int(limit))))]
    if item_type and item_type.strip():
        args.extend(["--type", item_type.strip().lower()])
    code, _, data = run_cli_command(args)
    return data if code == 0 else None


def lookup_uris(uris: list[str], fields: str = "") -> Optional[Any]:
    """Resolve uma ou mais URIs do Spotify para metadados detalhados."""
    clean_uris = [u.strip() for u in (uris or []) if u and u.strip()]
    if not clean_uris:
        return None
    args = ["lookup"] + clean_uris
    if fields and fields.strip():
        args.extend(["--fields", fields.strip()])
    code, _, data = run_cli_command(args)
    return data if code == 0 else None


def get_taste() -> Optional[Any]:
    """Retorna o perfil de gosto musical da conta conectada no Spotify."""
    code, _, data = run_cli_command(["taste"])
    return data if code == 0 else None


def list_devices() -> list[dict[str, Any]]:
    """Lista dispositivos Spotify conectados e seus respectivos volumes."""
    return _playback_devices()


def navigate_uri(uri: str, *, play: bool = False) -> tuple[bool, str]:
    """Navega no aplicativo Spotify Desktop até a URI especificada."""
    clean_uri = (uri or "").strip()
    if not clean_uri:
        return False, "URI inválida para navegação."
    args = ["navigate", clean_uri]
    if play:
        args.append("--play")
    code, msg, _ = run_cli_command(args)
    return code == 0, msg


def create_playlist(name: str, public: bool = False) -> tuple[bool, str, Optional[str]]:
    """Cria uma nova playlist diretamente na conta do usuário."""
    clean_name = (name or "").strip()
    if not clean_name:
        return False, "Nome de playlist inválido.", None
    args = ["playlist", "create", clean_name]
    if public:
        args.append("--public")
    code, msg, data = run_cli_command(args)
    uri = data.get("uri") if isinstance(data, dict) else None
    if not uri and code == 0:
        match = re.search(r"\bspotify:playlist:[A-Za-z0-9]{22}\s*$", msg)
        uri = match.group().strip() if match else None
    return code == 0, msg, uri
