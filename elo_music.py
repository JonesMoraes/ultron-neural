"""elo_music.py — Motor e Gerenciador Interno de Músicas do ULTRON Neural.

Gerencia o diretório local 'musicas/' e bibliotecas autorizadas pelo comprador,
com listagem e busca por artista/título, sem preferências pessoais predefinidas.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import threading
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("elo_music")

from commercial_paths import get_data_dir
ROOT_DIR = get_data_dir()
MUSIC_DIR = ROOT_DIR / "musicas"
CONFIG_FILE = ROOT_DIR / "memory" / "music_library.json"

SUPPORTED_EXTS = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}

BUNDLED_MUSIC_DIR = Path(__file__).resolve().parent / "musicas"
FAVORITE_SONG_FILENAME = "AC DC - Highway to Hell.mp3"
FAVORITE_SONG_TITLE = "Highway to Hell"
FAVORITE_SONG_ARTIST = "AC/DC"
BUNDLED_EXTRA_TRACKS: tuple[dict[str, str], ...] = (
    {
        "filename": "Consciência Digital.mp3",
        "title": "Consciência Digital",
        "artist": "Jones Moraes",
    },
)


def seed_bundled_tracks() -> list[Path]:
    """Garante que todas as faixas oficiais embutidas estejam na biblioteca interna."""
    seeded: list[Path] = []
    try:
        m_dir = ensure_music_dir()
        bundled_names = [FAVORITE_SONG_FILENAME] + [t["filename"] for t in BUNDLED_EXTRA_TRACKS]
        for fname in bundled_names:
            if not fname:
                continue
            dest = m_dir / fname
            if dest.exists() and dest.stat().st_size > 0:
                seeded.append(dest.resolve())
                continue
            src = BUNDLED_MUSIC_DIR / fname
            if src.is_file() and src.resolve() != dest.resolve():
                shutil.copy2(src, dest)
                seeded.append(dest.resolve())
            elif dest.exists():
                seeded.append(dest.resolve())
    except Exception as exc:
        logger.warning("[elo_music] Falha ao preparar faixas embutidas: %s", exc)
    return seeded


def seed_favorite_track() -> Optional[Path]:
    """Garante que a música favorita embutida (e faixas oficiais) do ULTRON estejam na biblioteca interna."""
    if not FAVORITE_SONG_FILENAME:
        return None
    seeded = seed_bundled_tracks()
    for path in seeded:
        if path.name.lower() == FAVORITE_SONG_FILENAME.lower():
            return path
    return None


def _is_junction(path: Path) -> bool:
    """Verifica junction no Windows de forma compatível com Python < 3.12."""
    fn = getattr(path, "is_junction", None)
    return bool(fn()) if callable(fn) else False


def ensure_music_dir() -> Path:
    """Garante que a pasta de músicas exista."""
    if MUSIC_DIR.is_symlink() or _is_junction(MUSIC_DIR):
        raise PermissionError('A biblioteca interna não pode redirecionar para outra pasta.')
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    return MUSIC_DIR


def _load_library_config() -> Dict[str, Any]:
    """Carrega o arquivo de configuração de bibliotecas e pastas externas de música."""
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"external_folders": [], "active_folder": None}


_CONFIG_LOCK = threading.RLock()


def _save_library_config(cfg: Dict[str, Any]) -> None:
    """Salva o arquivo de configuração da biblioteca de forma atômica e thread-safe."""
    tmp_path: Optional[Path] = None
    with _CONFIG_LOCK:
        try:
            CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=CONFIG_FILE.parent,
                prefix=".music_library-",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_file.write(json.dumps(cfg, indent=2, ensure_ascii=False))
                tmp_file.flush()
                tmp_path = Path(tmp_file.name)
            os.replace(tmp_path, CONFIG_FILE)
        except Exception as exc:
            logger.warning("[elo_music] Falha ao salvar music_library.json: %s", exc)
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass


def _normalize_text(text: str) -> str:
    """Normaliza texto removendo acentos e pontuações para comparação flexível."""
    n = unicodedata.normalize("NFKD", str(text)).encode("ASCII", "ignore").decode("ASCII").lower()
    return re.sub(r"[^a-z0-9]", "", n)


def _clean_track_name(filename: str) -> tuple[str, str]:
    """Extrai título e artista a partir do nome do arquivo."""
    stem = Path(filename).stem
    cleaned = re.sub(r"[\(\[\{].*?[\)\]\}]", "", stem).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = stem

    if "-" in cleaned:
        parts = cleaned.split("-", 1)
        artist = parts[0].strip()
        title = parts[1].strip()
        return artist, title
    
    return "Artista Desconhecido", cleaned


def media_enabled() -> bool:
    import elo_config
    return elo_config._read_config_json()['permissions'].get('media') is True


def _media_roots() -> List[Path]:
    """Only the owned library and paths explicitly selected by the buyer."""
    import elo_config
    cfg = elo_config._read_config_json()
    if cfg.get('permissions', {}).get('media') is not True:
        return []
    roots = []
    if not MUSIC_DIR.is_symlink() and not _is_junction(MUSIC_DIR):
        roots.append(MUSIC_DIR.resolve())
    for value in cfg.get('allowed_paths', []):
        root = Path(value).expanduser().resolve()
        if root not in roots:
            roots.append(root)
    return roots


def _authorized_media_path(path: Path | str, roots: Optional[List[Path]] = None) -> Optional[Path]:
    try:
        effective_roots = _media_roots() if roots is None else roots
        if not effective_roots:
            return None
        target = Path(path).expanduser().resolve()
        if any(target.is_relative_to(root) for root in effective_roots):
            return target
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def resolve_folder_path(folder_hint: str) -> Optional[Path]:
    """Discover folders only within the buyer's authorized media roots."""
    if not folder_hint or not folder_hint.strip():
        return None

    clean = folder_hint.strip().strip('"').strip("'")
    p = Path(clean).expanduser()
    target = _authorized_media_path(p)
    if target and target.is_dir():
        return target

    norm_hint = _normalize_text(clean)
    if not norm_hint:
        return None

    for root in _media_roots():
        if not root.is_dir():
            continue
        try:
            if norm_hint == _normalize_text(root.name):
                return root
            for item in root.iterdir():
                target = _authorized_media_path(item)
                if target and target.is_dir():
                    norm_item = _normalize_text(item.name)
                    if norm_hint == norm_item or norm_hint in norm_item or norm_item in norm_hint:
                        return target
                    for child in item.iterdir():
                        authorized_child = _authorized_media_path(child)
                        if authorized_child and authorized_child.is_dir():
                            norm_child = _normalize_text(child.name)
                            if norm_hint == norm_child or norm_hint in norm_child:
                                return authorized_child
        except (PermissionError, OSError):
            continue

    return None


def scan_folder_tracks(folder_path: Path | str) -> List[Dict[str, Any]]:
    """Escaneia um diretório em busca de arquivos de áudio suportados."""
    roots = _media_roots()
    p = _authorized_media_path(folder_path, roots=roots)
    tracks: List[Dict[str, Any]] = []
    if not p or not p.is_dir():
        return tracks

    try:
        files = sorted(p.iterdir(), key=lambda f: f.name.lower())
    except Exception as exc:
        logger.error("[elo_music] Falha ao escanear pasta '%s': %s", p, exc)
        return tracks

    for f in files:
        if f.suffix.lower() not in SUPPORTED_EXTS or not _authorized_media_path(f, roots=roots) or not f.is_file():
            continue

        artist, title = _clean_track_name(f.name)
        is_fav = (
            bool(FAVORITE_SONG_FILENAME) and f.name.lower() == FAVORITE_SONG_FILENAME.lower()
        )

        if is_fav:
            title = FAVORITE_SONG_TITLE
            artist = FAVORITE_SONG_ARTIST
        else:
            bundled_meta = next(
                (entry for entry in BUNDLED_EXTRA_TRACKS if f.name.lower() == entry["filename"].lower()),
                None,
            )
            if bundled_meta and (p.resolve() == MUSIC_DIR.resolve() or artist == "Artista Desconhecido"):
                title = bundled_meta["title"]
                artist = bundled_meta["artist"]

        try:
            size_mb = round(f.stat().st_size / (1024 * 1024), 2)
        except OSError:
            size_mb = 0.0

        tracks.append({
            "filename": f.name,
            "title": title,
            "artist": artist,
            "is_favorite": is_fav,
            "size_mb": size_mb,
            "path": str(f.resolve()),
            "source_folder": p.name,
        })

    return tracks


def load_external_folder(folder_hint: str, copy_to_library: bool = False) -> Dict[str, Any]:
    """Carrega uma pasta externa de músicas, registra no catálogo do ULTRON e opcionalmente copia para a pasta interna."""
    target_folder = resolve_folder_path(folder_hint)
    if not target_folder:
        return {
            "ok": False,
            "error": f"Não foi possível localizar uma pasta de músicas correspondente a '{folder_hint}' no seu computador.",
        }

    if copy_to_library and (MUSIC_DIR.is_symlink() or _is_junction(MUSIC_DIR)):
        return {'ok': False, 'error': 'A biblioteca interna está redirecionada. Não foi realizada cópia.'}

    tracks = scan_folder_tracks(target_folder)
    if not tracks:
        return {
            "ok": False,
            "error": f"A pasta '{target_folder}' foi encontrada, mas não contém arquivos de áudio suportados (.mp3, .wav, .ogg, .flac, .m4a).",
            "folder_path": str(target_folder),
        }

    cfg = _load_library_config()
    existing_folders = cfg.get("external_folders", [])
    folder_str = str(target_folder)
    if folder_str not in existing_folders:
        existing_folders.append(folder_str)
    cfg["external_folders"] = existing_folders
    cfg["active_folder"] = folder_str
    _save_library_config(cfg)

    copied_count = 0
    if copy_to_library:
        ensure_music_dir()
        for t in tracks:
            src = Path(t["path"])
            dest = MUSIC_DIR / src.name
            if not dest.exists():
                try:
                    shutil.copy2(src, dest)
                    copied_count += 1
                except Exception as exc:
                    logger.warning("[elo_music] Falha ao copiar '%s': %s", src.name, exc)

    return {
        "ok": True,
        "folder_path": folder_str,
        "folder_name": target_folder.name,
        "total_tracks": len(tracks),
        "copied_count": copied_count,
        "sample_tracks": [t["title"] for t in tracks[:6]],
        "tracks": tracks,
    }


def list_tracks(include_external: bool = True) -> List[Dict[str, Any]]:
    """Lista todas as músicas disponíveis no ULTRON (pasta 'musicas/' interna + pastas externas ativas)."""
    if not media_enabled():
        return []
    tracks: List[Dict[str, Any]] = []
    seen_paths = set()
    seen_filenames = set()
    if not MUSIC_DIR.is_symlink() and not _is_junction(MUSIC_DIR):
        ensure_music_dir()
        for track in scan_folder_tracks(MUSIC_DIR):
            track['source_folder'] = 'musicas (Interna)'
            seen_paths.add(track['path'].lower())
            seen_filenames.add(track['filename'].lower())
            tracks.append(track)

    if include_external:
        cfg = _load_library_config()
        ext_folders = cfg.get("external_folders", [])
        for f_path in ext_folders:
            p = _authorized_media_path(f_path)
            if not p or not p.is_dir():
                continue
            ext_tracks = scan_folder_tracks(p)
            for t in ext_tracks:
                if t["path"].lower() in seen_paths or t["filename"].lower() in seen_filenames:
                    continue
                seen_paths.add(t["path"].lower())
                seen_filenames.add(t["filename"].lower())
                tracks.append(t)

    return tracks


def get_favorite_track() -> Optional[Dict[str, Any]]:
    """Return an explicitly configured favorite, or the first available track."""
    tracks = list_tracks(include_external=True)
    for t in tracks:
        if t.get("is_favorite"):
            return t
    
    if tracks:
        return tracks[0]
    return None


def find_track(query: str = "", folder_hint: str = "") -> Optional[Dict[str, Any]]:
    """Busca uma faixa por título, artista ou termo 'favorita' (podendo filtrar por pasta)."""
    if folder_hint:
        target_folder = resolve_folder_path(folder_hint)
        if target_folder:
            folder_tracks = scan_folder_tracks(target_folder)
            if folder_tracks:
                q_clean = (query or "").strip().lower()
                if not q_clean:
                    return folder_tracks[0]
                for t in folder_tracks:
                    if q_clean in t["title"].lower() or q_clean in t["artist"].lower() or q_clean in t["filename"].lower():
                        return t
                q_words = [w for w in q_clean.split() if len(w) > 2]
                for t in folder_tracks:
                    searchable = f"{t['title']} {t['artist']} {t['filename']}".lower()
                    if any(w in searchable for w in q_words):
                        return t
                return folder_tracks[0]

    q = (query or "").strip().lower()
    fav_terms = {
        "favorita", "preferida", "sua musica", "sua música", "sua canção",
        "sua favorita", "favorito", "sua", "homem de ferro", "iron man",
        "highway to hell", "ac/dc", "ac dc",
    }

    if not q or any(term in q for term in fav_terms):
        fav = get_favorite_track()
        if fav:
            return fav

    tracks = list_tracks(include_external=True)
    if not tracks:
        return None

    for t in tracks:
        if t["filename"].lower() == q:
            return t

    for t in tracks:
        if q in t["title"].lower() or q in t["artist"].lower() or q in t["filename"].lower():
            return t

    q_words = [w for w in q.split() if len(w) > 2]
    if q_words:
        for t in tracks:
            searchable = f"{t['title']} {t['artist']} {t['filename']}".lower()
            if any(w in searchable for w in q_words):
                return t

    return get_favorite_track() or tracks[0]


def find_matching_track(query: str = "", folder_hint: str = "") -> Optional[Dict[str, Any]]:
    """Busca estrita por faixa; retorna None se a música pedida não existir na biblioteca."""
    if folder_hint:
        target_folder = resolve_folder_path(folder_hint)
        if not target_folder:
            return None
        folder_tracks = scan_folder_tracks(target_folder)
        if not folder_tracks:
            return None
        q_clean = (query or "").strip().lower()
        if not q_clean:
            return folder_tracks[0]
        for t in folder_tracks:
            if q_clean in t["title"].lower() or q_clean in t["artist"].lower() or q_clean in t["filename"].lower():
                return t
        q_words = [w for w in q_clean.split() if len(w) > 2]
        for t in folder_tracks:
            searchable = f"{t['title']} {t['artist']} {t['filename']}".lower()
            if any(w in searchable for w in q_words):
                return t
        return None

    q = (query or "").strip().lower()
    fav_terms = {
        "favorita", "preferida", "sua musica", "sua música", "sua canção",
        "sua favorita", "favorito", "homem de ferro", "iron man",
        "highway to hell", "ac/dc", "ac dc",
    }
    if any(term in q for term in fav_terms):
        return get_favorite_track()

    if not q:
        return None

    tracks = list_tracks(include_external=True)
    if not tracks:
        return None

    for t in tracks:
        if t["filename"].lower() == q:
            return t

    for t in tracks:
        if q in t["title"].lower() or q in t["artist"].lower() or q in t["filename"].lower():
            return t

    norm_q = _normalize_text(q)
    if norm_q:
        for t in tracks:
            if norm_q in _normalize_text(f"{t['title']} {t['artist']} {t['filename']}"):
                return t

    q_words = [w for w in q.split() if len(w) > 2]
    if q_words:
        for t in tracks:
            searchable = f"{t['title']} {t['artist']} {t['filename']}".lower()
            searchable_norm = _normalize_text(searchable)
            if any(w in searchable or _normalize_text(w) in searchable_norm for w in q_words):
                return t

    return None


def _discover_user_folder(folder_hint: str) -> Optional[Path]:
    """Localiza uma pasta indicada pelo usuário no computador (caminho direto ou pastas comuns)."""
    if not folder_hint or not folder_hint.strip():
        return None
    clean = folder_hint.strip().strip('"').strip("'")
    direct = Path(clean).expanduser()
    try:
        if direct.is_dir() and not direct.is_symlink() and not _is_junction(direct):
            return direct.resolve()
    except OSError:
        pass

    home = Path.home()
    norm = _normalize_text(clean)
    aliases = {
        "musicas": [home / "Music", home / "Músicas", home / "Musicas", MUSIC_DIR],
        "musica": [home / "Music", home / "Músicas", home / "Musicas", MUSIC_DIR],
        "music": [home / "Music", home / "Músicas", MUSIC_DIR],
        "minhasmusicas": [home / "Music", home / "Músicas", home / "Musicas"],
        "downloads": [home / "Downloads"],
        "download": [home / "Downloads"],
        "desktop": [home / "Desktop", home / "Área de Trabalho"],
        "areadetrabalho": [home / "Desktop", home / "Área de Trabalho"],
        "documentos": [home / "Documents", home / "Documentos"],
        "documents": [home / "Documents", home / "Documentos"],
    }
    if norm in aliases:
        for cand in aliases[norm]:
            try:
                if cand.is_dir() and not cand.is_symlink() and not _is_junction(cand):
                    return cand.resolve()
            except OSError:
                continue

    search_bases = [
        home,
        home / "Music",
        home / "Músicas",
        home / "Desktop",
        home / "Downloads",
        home / "Documents",
        Path("D:/"),
        Path("C:/"),
    ]
    for base in search_bases:
        try:
            if not base.is_dir():
                continue
            cand = base / clean
            if cand.is_dir() and not cand.is_symlink() and not _is_junction(cand):
                return cand.resolve()
            for item in base.iterdir():
                if item.is_dir() and not item.is_symlink() and not _is_junction(item):
                    n_item = _normalize_text(item.name)
                    if norm and (norm == n_item or norm in n_item):
                        return item.resolve()
        except OSError:
            continue
    return None


def authorize_and_load_folder(folder_hint: str, copy_to_library: bool = False) -> Dict[str, Any]:
    """Autoriza a pasta escolhida pelo usuário nas configurações e indexa suas faixas de áudio."""
    import elo_config
    resolved = _discover_user_folder(folder_hint)
    if not resolved:
        return {
            "ok": False,
            "error": f"Não foi possível localizar a pasta '{folder_hint}' no seu computador.",
        }

    cfg = elo_config._read_config_json()
    perms = dict(cfg.get("permissions") or {})
    perms["media"] = True
    allowed = list(cfg.get("allowed_paths") or [])
    resolved_str = str(resolved)
    if resolved_str not in allowed:
        allowed.append(resolved_str)
    elo_config.save_config({"permissions": perms, "allowed_paths": allowed})
    return load_external_folder(resolved_str, copy_to_library=copy_to_library)


def pick_music_folder_dialog() -> Optional[str]:
    """Abre o seletor nativo de pastas do sistema operacional (Windows/Linux/macOS) em primeiro plano."""
    import subprocess
    import sys
    try:
        if os.name == "nt":
            ps_script = (
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$f = New-Object System.Windows.Forms.Form -Property @{TopMost=$true; ShowInTaskbar=$false; Opacity=0}; "
                "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$d.Description = 'Selecione a pasta onde estão suas músicas para o ULTRON tocar'; "
                "$d.ShowNewFolderButton = $false; "
                "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { "
                "[Console]::Out.Write($d.SelectedPath) "
                "}; "
                "$f.Dispose()"
            )
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Sta", "-Command", ps_script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                creationflags=creationflags,
            )
            chosen = (proc.stdout or "").strip()
            return chosen if chosen else None
        if sys.platform == "darwin":
            proc = subprocess.run(
                ["osascript", "-e", 'POSIX path of (choose folder with prompt "Selecione a pasta onde estão suas músicas:")'],
                capture_output=True,
                text=True,
                timeout=120,
            )
            chosen = (proc.stdout or "").strip()
            return chosen if chosen else None
        for cmd in (
            ["zenity", "--file-selection", "--directory", "--title=Selecione a pasta onde estão suas músicas"],
            ["kdialog", "--getexistingdirectory", str(Path.home())],
        ):
            if shutil.which(cmd[0]):
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                chosen = (proc.stdout or "").strip()
                return chosen if chosen else None
    except Exception as exc:
        logger.warning("[elo_music] Seletor nativo de pasta indisponível ou cancelado: %s", exc)
    return None


_STATE_LOCK = threading.RLock()
_current_track: Optional[Dict[str, Any]] = None
_is_playing: bool = False
_active_client_id: Optional[str] = None


def set_current_track(track: Optional[Dict[str, Any]], playing: Optional[bool] = None) -> None:
    """Define a faixa atualmente ativa no player."""
    global _current_track, _is_playing
    with _STATE_LOCK:
        _current_track = dict(track) if isinstance(track, dict) else None
        if playing is None:
            _is_playing = _current_track is not None
        else:
            _is_playing = bool(playing) and (_current_track is not None)


def clear_current_track() -> None:
    """Limpa a faixa ativa e marca a reprodução como encerrada."""
    global _current_track, _is_playing, _active_client_id
    with _STATE_LOCK:
        _current_track = None
        _is_playing = False
        _active_client_id = None


def set_playing(playing: bool) -> None:
    """Atualiza o estado de reprodução mantendo a faixa carregada."""
    global _is_playing
    with _STATE_LOCK:
        _is_playing = bool(playing) and (get_active_track() is not None)


def get_active_track() -> Optional[Dict[str, Any]]:
    """Retorna exclusivamente a faixa realmente carregada/tocando (sem inventar fallback)."""
    global _current_track, _is_playing, _active_client_id
    with _STATE_LOCK:
        cur = _current_track
        if cur:
            if resolve_track_file(cur.get('path') or cur.get('filename', '')):
                return dict(cur)
            _current_track = None
            _is_playing = False
            _active_client_id = None
        return None


def is_playing() -> bool:
    """Informa se há uma faixa válida efetivamente em reprodução."""
    with _STATE_LOCK:
        return bool(_is_playing and get_active_track() is not None)


def set_playback_state(
    track: Optional[Dict[str, Any]],
    playing: bool,
    *,
    client_id: Optional[str] = None,
    explicit: bool = False,
    from_unload: bool = False,
) -> tuple[bool, Optional[Dict[str, Any]]]:
    """Sincroniza o estado real do player (browser) validando o caminho autorizado."""
    global _active_client_id
    clean_client = str(client_id).strip() if client_id else None

    if track is None:
        if not playing:
            cur = get_active_track()
            if not explicit and cur is not None:
                if from_unload and (not clean_client or clean_client != (_active_client_id or "")):
                    return True, cur
                if clean_client and _active_client_id and clean_client != _active_client_id and _is_playing:
                    return True, cur
            clear_current_track()
            return True, None
        cur = get_active_track()
        if cur:
            set_playing(True)
            if clean_client:
                _active_client_id = clean_client
            return True, cur
        return False, None

    if not isinstance(track, dict):
        return False, None

    if (
        not playing
        and not explicit
        and clean_client
        and _active_client_id
        and clean_client != _active_client_id
        and is_playing()
    ):
        return True, get_active_track()

    raw_path = str(track.get("path") or "").strip()
    raw_file = str(track.get("filename") or "").strip()
    resolved = resolve_track_file(raw_path or raw_file)
    if not resolved:
        return False, None

    resolved_lower = str(resolved).lower()
    canonical: Optional[Dict[str, Any]] = None
    for item in list_tracks(include_external=True):
        if str(item.get("path") or "").lower() == resolved_lower:
            canonical = dict(item)
            break

    if canonical is None:
        artist, title = _clean_track_name(resolved.name)
        is_fav = bool(FAVORITE_SONG_FILENAME) and resolved.name.lower() == FAVORITE_SONG_FILENAME.lower()
        if is_fav:
            title = FAVORITE_SONG_TITLE
            artist = FAVORITE_SONG_ARTIST
        canonical = {
            "filename": resolved.name,
            "title": str(track.get("title") or title),
            "artist": str(track.get("artist") or artist),
            "is_favorite": is_fav,
            "size_mb": round(resolved.stat().st_size / (1024 * 1024), 2) if resolved.exists() else 0.0,
            "path": str(resolved),
            "source_folder": str(track.get("source_folder") or resolved.parent.name),
        }

    set_current_track(canonical, playing=playing)
    if clean_client and (playing or not _active_client_id):
        _active_client_id = clean_client
    return True, canonical


def get_current_track() -> Optional[Dict[str, Any]]:
    """Retorna a faixa atualmente ativa ou em reprodução no player."""
    return get_active_track()


def get_next_track() -> Optional[Dict[str, Any]]:
    """Retorna a próxima música na playlist/biblioteca do ULTRON."""
    tracks = list_tracks(include_external=True)
    if not tracks:
        return None
    active = get_active_track()
    if not active:
        return tracks[0]

    current_path = active.get("path", "").lower()
    current_file = active.get("filename", "").lower()
    current_sig = (str(active.get("title", "")).strip().lower(), str(active.get("artist", "")).strip().lower())

    for idx, t in enumerate(tracks):
        t_sig = (str(t.get("title", "")).strip().lower(), str(t.get("artist", "")).strip().lower())
        if (
            (current_path and t.get("path", "").lower() == current_path)
            or (current_file and t.get("filename", "").lower() == current_file)
            or (current_sig[0] and t_sig == current_sig)
        ):
            next_idx = (idx + 1) % len(tracks)
            return tracks[next_idx]
    return tracks[0]


def get_previous_track() -> Optional[Dict[str, Any]]:
    """Retorna a música anterior na playlist/biblioteca do ULTRON."""
    tracks = list_tracks(include_external=True)
    if not tracks:
        return None
    active = get_active_track()
    if not active:
        return tracks[-1]

    current_path = active.get("path", "").lower()
    current_file = active.get("filename", "").lower()
    current_sig = (str(active.get("title", "")).strip().lower(), str(active.get("artist", "")).strip().lower())

    for idx, t in enumerate(tracks):
        t_sig = (str(t.get("title", "")).strip().lower(), str(t.get("artist", "")).strip().lower())
        if (
            (current_path and t.get("path", "").lower() == current_path)
            or (current_file and t.get("filename", "").lower() == current_file)
            or (current_sig[0] and t_sig == current_sig)
        ):
            prev_idx = (idx - 1) % len(tracks)
            return tracks[prev_idx]
    return tracks[0]


def resolve_track_file(query_or_filename_or_path: str) -> Optional[Path]:
    """Retorna o caminho seguro e verificado de um arquivo de áudio para streaming."""
    if not query_or_filename_or_path or not media_enabled():
        return None

    raw = query_or_filename_or_path.strip().strip('"').strip("'")
    
    p = Path(raw)
    if '..' in p.parts:
        return None
    if p.is_absolute():
        target = _authorized_media_path(p)
        return target if target and target.is_file() and target.suffix.lower() in SUPPORTED_EXTS else None

    ensure_music_dir()
    internal_target = _authorized_media_path(MUSIC_DIR / p)
    if internal_target and internal_target.is_file() and internal_target.suffix.lower() in SUPPORTED_EXTS:
        return internal_target

    cfg = _load_library_config()
    for f_path in cfg.get("external_folders", []):
        folder = _authorized_media_path(f_path)
        if folder and folder.is_dir():
            cand = _authorized_media_path(folder / p)
            if cand and cand.is_file() and cand.suffix.lower() in SUPPORTED_EXTS:
                return cand

    return None


def get_track_file_path(filename: str) -> Optional[Path]:
    """Compatibilidade com endpoints legados."""
    return resolve_track_file(filename)

