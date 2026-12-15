"""Informações de faixas, biblioteca e controles de mídia do Windows."""

import ctypes
from ctypes import wintypes
import logging
import re
import sys
import threading
import time
from typing import Any, Callable, Optional

logger = logging.getLogger("elo_tools")


def _detect_external_playing_music() -> Optional[dict[str, str]]:
    """Detecta música em reprodução no navegador no Windows."""
    if getattr(sys.modules.get("elo_tools", None), "_mock_mode", False):
        return None
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return None
        u32 = ctypes.WinDLL("user32")
        u32.IsWindowVisible.argtypes = [wintypes.HWND]
        u32.IsWindowVisible.restype = wintypes.BOOL
        u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u32.GetWindowTextW.restype = ctypes.c_int
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD

        k32 = ctypes.WinDLL("kernel32")
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL

        results: list[dict[str, str]] = []

        def enum_cb(hwnd, lparam):
            if not u32.IsWindowVisible(hwnd):
                return True
            title = ctypes.create_unicode_buffer(512)
            u32.GetWindowTextW(hwnd, title, 512)
            t = title.value.strip()
            if not t:
                return True

            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            hp = k32.OpenProcess(0x1000, False, pid.value)
            pname = ""
            if hp:
                try:
                    buf = ctypes.create_unicode_buffer(512)
                    sz = wintypes.DWORD(512)
                    if k32.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(sz)):
                        pname = buf.value.lower()
                finally:
                    k32.CloseHandle(hp)

            # 2. Navegadores Web (Chrome, Edge, Brave, Firefox, Opera)
            if any(b in pname for b in ("chrome", "msedge", "brave", "firefox", "opera")):
                clean = re.sub(r"\s*[-—]\s*(Google Chrome|Microsoft Edge|Brave|Firefox|Mozilla Firefox|Opera).*$", "", t, flags=re.IGNORECASE).strip()
                clean = re.sub(r"\s+e mais \d+ páginas.*$", "", clean, flags=re.IGNORECASE).strip()
                clean = re.sub(r"^\(\d+\)\s*", "", clean)  # limpa badges tipo (1) ou (2)
                if " - YouTube Music" in clean:
                    ytm = clean.replace(" - YouTube Music", "").strip()
                    parts = ytm.split(" - ", 1)
                    if len(parts) == 2:
                        results.append({"source": "YouTube Music", "status": "playing", "title": parts[0].strip(), "artist": parts[1].strip()})
                    else:
                        results.append({"source": "YouTube Music", "status": "playing", "title": ytm, "artist": "YouTube Music"})
                elif " - YouTube" in clean:
                    yt = clean.replace(" - YouTube", "").strip()
                    results.append({"source": "YouTube", "status": "playing", "title": yt, "artist": "YouTube"})

            return True

        u32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(enum_cb), 0)

        # Prioriza faixas que estejam ativamente tocando ('playing')
        playing = [r for r in results if r.get("status") == "playing"]
        if playing:
            return playing[0]
        # Se só encontrou paused
        paused = [r for r in results if r.get("status") == "paused"]
        if paused:
            return paused[0]

        return None
    except Exception as e:
        logger.warning("[get_current_song_info] Falha ao consultar mídias do Windows: %s", e)
        return None


def get_current_song_info(
    *,
    detect_external: Callable, on_hud: Callable | None,
) -> str:
    import elo_music

    # 1. Se o player nativo do ULTRON estiver tocando, prioriza ele
    if elo_music.is_playing():
        track = elo_music.get_active_track()
        if track:
            if on_hud:
                try:
                    on_hud({
                        "type": "song_title_hud",
                        "title": track['title'],
                        "artist": track['artist'],
                        "source_folder": track.get("source_folder", ""),
                    })
                except Exception:
                    pass
            return f"usuário, a música que está tocando agora no seu player é '{track['title']}' do artista {track['artist']}. Projetei a identificação holográfica no centro do seu visor."

    # Consulta a mídia em reprodução no navegador.
    ext = detect_external()
    if ext:
        paused = ext.get("status") == "paused"
        if paused and not ext.get("title"):
            return f"usuário, o {ext['source']} está aberto, mas a reprodução está pausada no momento. Quer que eu dê play?"
        if on_hud:
            try:
                on_hud({
                    "type": "song_title_hud",
                    "title": ext['title'],
                    "artist": ext['artist'],
                    "source_folder": ext.get("source", "player externo"),
                })
            except Exception:
                pass
        if paused:
            return f"A faixa carregada no {ext['source']} é '{ext['title']}', de {ext['artist']}. A reprodução está pausada."
        return f"usuário, a música que está tocando agora no {ext['source']} é '{ext['title']}' do artista {ext['artist']}. Projetei a identificação holográfica no centro do seu visor."

    # 3. Caso o player nativo esteja pausado com faixa carregada
    track = elo_music.get_active_track()
    if track:
        if on_hud:
            try:
                on_hud({
                    "type": "song_title_hud",
                    "title": track['title'],
                    "artist": track['artist'],
                    "source_folder": track.get("source_folder", ""),
                })
            except Exception:
                pass
        return (
            f"usuário, a faixa carregada atualmente no player (pausada no momento) é "
            f"'{track['title']}' do artista {track['artist']}. Projetei a identificação holográfica no centro do seu visor."
        )

    return "usuário, nenhuma música está sendo reproduzida no momento (nem no player interno ou no navegador)."


def list_available_songs(
    folder_hint: str='', *,
    on_hud: Callable | None,
) -> str:
    import elo_music
    elo_music.seed_bundled_tracks()
    tracks = elo_music.list_tracks(include_external=True)
    if on_hud:
        try:
            on_hud({
                "type": "music_hud",
                "action": "open_browser",
                "query": (folder_hint or "").strip(),
                "tracks": tracks,
            })
        except Exception:
            pass
    if not tracks:
        return (
            "usuário, projetei na sua tela o Buscador e Seletor de Pastas de Música! "
            "Clique em 'Escolher Pasta no Computador' na tela ou me diga em qual pasta do seu computador estão suas músicas."
        )

    lines = []
    for t in tracks[:35]:
        source = f" ({t.get('source_folder')})" if t.get("source_folder") and "Interna" not in t.get("source_folder", "") else ""
        lines.append(f"• {t['title']} — {t['artist']}{source} ({t.get('size_mb', 0)} MB)")

    more_str = f"\n... e mais {len(tracks) - 35} faixas adicionais registradas na sua biblioteca." if len(tracks) > 35 else ""

    return (
        f"=== DISCOGRAFIA E MÚSICAS DISPONÍVEIS NO ULTRON ({len(tracks)} faixa(s)) ===\n"
        + "\n".join(lines)
        + more_str
        + f"\n\nResumo para o usuário: Temos {len(tracks)} faixas disponíveis na biblioteca."
    )


def load_music_folder(
    folder_name_or_path: str='playlist pessoal', copy_to_library: bool=False, *,
    on_hud: Callable | None,
) -> str:
    import elo_music

    elo_music.seed_bundled_tracks()
    clean_hint = (folder_name_or_path or "").strip()
    if not clean_hint or clean_hint.lower() in ("escolher", "selecionar", "buscador", "abrir", "procurar"):
        tracks = elo_music.list_tracks(include_external=True)
        if on_hud:
            try:
                on_hud({
                    "type": "music_hud",
                    "action": "open_browser",
                    "query": "",
                    "tracks": tracks,
                })
            except Exception:
                pass
        return (
            "Projetei na sua tela o Buscador e Seletor de Pastas de Música, usuário! "
            "Clique em 'Escolher Pasta no Computador' na tela para selecionar sua pasta de músicas ou me diga o nome/caminho da pasta."
        )

    res = elo_music.load_external_folder(clean_hint, copy_to_library=copy_to_library)
    if not res.get("ok"):
        res = elo_music.authorize_and_load_folder(clean_hint, copy_to_library=copy_to_library)
    if not res.get("ok"):
        tracks = elo_music.list_tracks(include_external=True)
        if on_hud:
            try:
                on_hud({
                    "type": "music_hud",
                    "action": "open_browser",
                    "query": "",
                    "tracks": tracks,
                })
            except Exception:
                pass
        return (
            f"usuário, {res.get('error', 'não consegui localizar essa pasta automaticamente.')} "
            "Projetei na sua tela o Seletor de Pastas de Música: basta clicar em 'Escolher Pasta no Computador' na tela para selecionar a pasta onde estão suas músicas!"
        )

    folder_name = res.get("folder_name", folder_name_or_path)
    total = res.get("total_tracks", 0)
    samples = res.get("sample_tracks", [])
    valid_samples = [s for s in samples if s and s.strip()]
    sample_str = ", ".join(f"'{s}'" for s in valid_samples[:4]) if valid_samples else "faixas locais de áudio"
    copy_str = f" Todas as {res.get('copied_count')} músicas foram copiadas para a sua pasta interna do ULTRON." if copy_to_library else " Faixas indexadas para streaming direto e instantâneo no seu player."

    # Notifica o HUD de música com a lista atualizada
    if on_hud:
        try:
            on_hud({
                "type": "music_hud",
                "action": "library_updated",
                "total": total,
                "folder": folder_name,
                "tracks": elo_music.list_tracks(include_external=True),
            })
        except Exception:
            pass

    return (
        f"Excelente, usuário! Localizei no seu computador a pasta '{folder_name}' com {total} faixas de áudio prontas para tocar.{copy_str} "
        f"Entre as faixas carregadas temos: {sample_str}. "
        f"Basta me dizer qual música você deseja ouvir que inicio a reprodução imediatamente no seu player holográfico!"
    )


def get_active_music_context_hint() -> str:
    """Informa ao modelo o estado do player interno."""
    try:
        import elo_music
        if elo_music.is_playing():
            tr = elo_music.get_active_track() or {}
            title = str(tr.get("title") or "faixa local").strip()
            return (
                f"[MÍDIA ATIVA AGORA: Player Interno do ULTRON tocando '{title}'. "
                "Comandos de controle de música (pular, pausar, voltar, volume) pertencem diretamente ao player interno.]"
            )
    except Exception:
        pass

    return "Para tocar uma música da biblioteca local, use play_music."


def _send_windows_media_key(vk_code: int, repeat: int = 1, delay: float = 0.12) -> bool:
    """Envia uma tecla multimídia global ao Windows."""
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return False

        u32 = user32.user32

        h_desk = None
        try:
            h_desk = u32.OpenInputDesktop(0, False, 0x01FF)
            if not h_desk:
                h_desk = u32.OpenDesktopW("Default", 0, False, 0x01FF)
            if h_desk:
                u32.SetThreadDesktop(h_desk)
        except Exception:
            pass

        KEYEVENTF_EXTENDEDKEY = 0x0001
        KEYEVENTF_KEYUP = 0x0002
        scan = u32.MapVirtualKeyW(vk_code, 0)

        for i in range(repeat):
            u32.keybd_event(vk_code, scan, KEYEVENTF_EXTENDEDKEY, 0)
            time.sleep(0.03)
            u32.keybd_event(vk_code, scan, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
            if i < repeat - 1:
                time.sleep(delay)

        if h_desk:
            try:
                u32.CloseDesktop(h_desk)
            except Exception:
                pass
        return True
    except Exception as e:
        logger.warning("[media_control] Falha ao enviar tecla virtual 0x%X: %s", vk_code, e)
        return False


_media_transport_lock = threading.Lock()
_MEDIA_TRANSPORT_COOLDOWN_SEC = 2.5
_last_media_transport_state: dict[str, Any] = {"action": "", "ts": 0.0, "msg": ""}
_media_transport_actions = {
    **dict.fromkeys(("next", "proxima", "próxima", "pular", "avancar", "avançar", "skip"), "next"),
    **dict.fromkeys(("previous", "prev", "anterior", "voltar", "retroceder"), "previous"),
    **dict.fromkeys(("restart", "reiniciar"), "restart"),
    **dict.fromkeys(("pause", "pausar"), "pause"),
    **dict.fromkeys(("play", "resume", "continuar", "despausar"), "play"),
    "play_pause": "play_pause",
}


def _reset_media_transport_cooldown() -> None:
    """Reseta o controle de idempotência temporal de transporte de mídia (usado em testes)."""
    with _media_transport_lock:
        _last_media_transport_state["action"] = ""
        _last_media_transport_state["ts"] = 0.0
        _last_media_transport_state["msg"] = ""


def _check_recent_media_transport(canonical_action: str, sender: Callable) -> Optional[str]:
    """Impede duplo pulo/retrocesso acidental quando o modelo dispara duas chamadas em < 2.5s."""
    if not canonical_action:
        return None
    now = time.monotonic()
    ctx_tok = id(sender)
    with _media_transport_lock:
        last_act = _last_media_transport_state.get("action") or ""
        last_ts = float(_last_media_transport_state.get("ts") or 0.0)
        last_msg = str(_last_media_transport_state.get("msg") or "")
        last_tok = _last_media_transport_state.get("token")
        if (
            last_act == canonical_action
            and last_tok == ctx_tok
            and (now - last_ts) < _MEDIA_TRANSPORT_COOLDOWN_SEC
            and last_msg
        ):
            logger.info(
                "[control_media_playback] Chamada duplicada de '%s' bloqueada (%.2fs após a anterior).",
                canonical_action,
                now - last_ts,
            )
            return f"{last_msg} (Ação já executada agora há pouco — não repita a chamada.)"
    return None


def _record_media_transport(canonical_action: str, msg: str, sender: Callable) -> None:
    if not canonical_action:
        return
    ctx_tok = id(sender)
    with _media_transport_lock:
        _last_media_transport_state["action"] = canonical_action
        _last_media_transport_state["ts"] = time.monotonic()
        _last_media_transport_state["msg"] = msg
        _last_media_transport_state["token"] = ctx_tok


def _control_windows_volume(action: str, percent: int) -> str:
    if action not in ("volume_status", "volume_max") and (type(percent) is not int or not 0 <= percent <= 100):
        return "Informe uma porcentagem inteira entre 0 e 100."
    try:
        import pythoncom
        from pycaw.pycaw import AudioUtilities

        pythoncom.CoInitialize()
        try:
            endpoint = AudioUtilities.GetSpeakers().EndpointVolume
            current = endpoint.GetMasterVolumeLevelScalar()
            if action != "volume_status":
                level = percent / 100
                if action == "volume_max":
                    level = 1.0
                elif action == "volume_increase":
                    level = current + level
                elif action == "volume_decrease":
                    level = current - level
                endpoint.SetMasterVolumeLevelScalar(max(0.0, min(1.0, level)), None)
                current = endpoint.GetMasterVolumeLevelScalar()
            mute = " (silenciado)" if endpoint.GetMute() else ""
            return f"Volume do Windows: {round(current * 100)}%{mute}."
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        return "Não consegui acessar a saída de áudio padrão do Windows."


def control_media_playback(
    action: str='play_pause', target: str='', volume_percent: int=-1, *,
    send_key: Callable, on_hud: Callable | None, get_volume: Callable,
) -> str:
    act = (action or "").strip().lower()
    if act in ("volume_set", "volume_increase", "volume_decrease", "volume_max", "volume_status"):
        return _control_windows_volume(act, volume_percent)
    if any(k in act for k in ("get_vol", "status_vol", "info_vol", "qual_vol", "nivel_vol")) or (act == "volume" and not any(k in act for k in ("up", "down", "aument", "diminu"))):
        return get_volume()

    canonical_transport = _media_transport_actions.get(act, "")
    dedup_msg = _check_recent_media_transport(canonical_transport, send_key)
    if dedup_msg is not None:
        return dedup_msg

    act = canonical_transport or act
    media_key_map = {
        "next": (0xB0, 1, "Próxima faixa acionada no reprodutor de mídia."),
        "proxima": (0xB0, 1, "Próxima faixa acionada no reprodutor de mídia."),
        "pular": (0xB0, 1, "Próxima faixa acionada no reprodutor de mídia."),
        "avancar": (0xB0, 1, "Próxima faixa acionada no reprodutor de mídia."),
        "previous": (0xB1, 2, "Faixa anterior acionada no reprodutor de mídia."),
        "anterior": (0xB1, 2, "Faixa anterior acionada no reprodutor de mídia."),
        "voltar": (0xB1, 2, "Faixa anterior acionada no reprodutor de mídia."),
        "retroceder": (0xB1, 2, "Faixa anterior acionada no reprodutor de mídia."),
        "restart": (0xB1, 1, "Música reiniciada do início."),
        "reiniciar": (0xB1, 1, "Música reiniciada do início."),
        "play_pause": (0xB3, 1, "Alternando reprodução e pausa de mídia."),
        "pause": (0xB3, 1, "Mídia pausada com sucesso."),
        "pausar": (0xB3, 1, "Mídia pausada com sucesso."),
        "play": (0xB3, 1, "Reprodução de mídia retomada com sucesso."),
        "resume": (0xB3, 1, "Reprodução de mídia retomada com sucesso."),
        "continuar": (0xB3, 1, "Reprodução de mídia retomada com sucesso."),
        "despausar": (0xB3, 1, "Reprodução de mídia retomada com sucesso."),
        "stop": (0xB2, 1, "Reprodução de mídia interrompida."),
        "parar": (0xB2, 1, "Reprodução de mídia interrompida."),
        "volume_up": (0xAF, 1, "Volume do sistema aumentado."),
        "aumentar_volume": (0xAF, 1, "Volume do sistema aumentado."),
        "aumentar": (0xAF, 1, "Volume do sistema aumentado."),
        "subir_volume": (0xAF, 1, "Volume do sistema aumentado."),
        "volume_down": (0xAE, 1, "Volume do sistema reduzido."),
        "abaixar_volume": (0xAE, 1, "Volume do sistema reduzido."),
        "diminuir": (0xAE, 1, "Volume do sistema reduzido."),
        "baixar_volume": (0xAE, 1, "Volume do sistema reduzido."),
        "mute": (0xAD, 1, "Modo mudo do sistema alternado."),
        "mutar": (0xAD, 1, "Modo mudo do sistema alternado."),
        "mudo": (0xAD, 1, "Modo mudo do sistema alternado."),
    }

    if act not in media_key_map:
        return f"Ação de mídia '{action}' não reconhecida. Use: 'next', 'previous', 'play_pause', 'volume_up', 'volume_down' ou 'mute'."

    vk_code, repeat_count, msg = media_key_map[act]

    sent = send_key(vk_code, repeat=repeat_count)
    if not sent:
        return "Não consegui enviar o comando ao reprodutor de mídia."
    _record_media_transport(canonical_transport, msg, send_key)

    if on_hud:
        try:
            on_hud({
                "type": "music_hud",
                "action": "media_key",
                "media_action": act,
                "vk_code": hex(vk_code),
            })
        except Exception:
            pass

    return msg
