"""
ULTRON Tools - Motor de execução nativa de sistema para o Agente ULTRON (Estilo Bionic).
Permite ao ULTRON manipular arquivos, criar pastas, mover itens, inspecionar a Área de Trabalho,
executar comandos PowerShell, rodar código Python e injetar texto diretamente no chat de tela.
"""

import base64
import concurrent.futures
import contextlib
import ctypes
from ctypes import wintypes
import datetime
import functools
import html
import inspect
import io
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from tool_policy import authorize_path
logger = logging.getLogger("elo_tools")

_INPROCESS_PYTHON_LOCK = threading.Lock()


def _subprocess_no_window_kwargs() -> dict[str, Any]:
    """Suprime janela preta do console ao iniciar subprocessos auxiliares no Windows GUI."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _create_ddgs_client():
    """Retorna cliente DDGS suportando tanto pacote 'ddgs' quanto 'duckduckgo_search'."""
    import warnings
    try:
        from ddgs import DDGS
        return DDGS()
    except Exception:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                from duckduckgo_search import DDGS
                return DDGS()
        except Exception:
            return None


# ── Caminhos Canônicos do Sistema ────────────────────────────────────────────

def _get_windows_shell_folder(csidl: int) -> str:
    """Consulta uma pasta especial do usuário registrada no Shell do Windows (inclui redirecionamento OneDrive)."""
    if sys.platform != "win32":
        return ""
    try:
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        rc = ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        if rc == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return ""


def _get_windows_shell_desktop() -> str:
    """Consulta a pasta Área de Trabalho real registrada no Shell do Windows (inclui OneDrive)."""
    return _get_windows_shell_folder(0x0010)


def _detect_desktop_path(
    user_home: Optional[Path] = None,
    shell_desktop: Optional[str] = None,
) -> Path:
    """Detecta a Área de Trabalho real (Desktop padrão ou OneDrive\\Área de Trabalho)."""
    home = (user_home or Path(os.path.expanduser("~"))).resolve()
    raw_shell = _get_windows_shell_desktop() if (shell_desktop is None and user_home is None) else (shell_desktop or "")
    if raw_shell:
        shell_path = Path(raw_shell).expanduser()
        if shell_path.is_dir():
            return shell_path.resolve()

    candidates = [
        home / "Desktop",
        home / "OneDrive" / "Área de Trabalho",
        home / "OneDrive" / "Desktop",
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand.resolve()
    return (home / "Desktop").resolve()


def _detect_user_known_folder(
    kind: str,
    user_home: Optional[Path] = None,
    shell_folder: Optional[str] = None,
) -> Path:
    """Detecta a pasta real do usuário (Downloads, Documentos, Imagens, Músicas, Vídeos), respeitando OneDrive."""
    home = (user_home or Path(os.path.expanduser("~"))).resolve()
    specs: dict[str, tuple[Optional[int], tuple[str, ...]]] = {
        "downloads": (None, ("Downloads",)),
        "documents": (0x0005, ("Documents", "Documentos", "OneDrive/Documentos", "OneDrive/Documents")),
        "pictures": (0x0027, ("Pictures", "Imagens", "OneDrive/Imagens", "OneDrive/Pictures")),
        "music": (0x000D, ("Music", "Músicas", "OneDrive/Músicas", "OneDrive/Music")),
        "videos": (0x000E, ("Videos", "Vídeos", "OneDrive/Vídeos", "OneDrive/Videos")),
    }
    csidl, rel_candidates = specs[kind]
    raw_shell = (
        _get_windows_shell_folder(csidl)
        if (csidl is not None and shell_folder is None and user_home is None)
        else (shell_folder or "")
    )
    if raw_shell:
        sp = Path(raw_shell).expanduser()
        if sp.is_dir():
            return sp.resolve()
    for rel in rel_candidates:
        cand = home.joinpath(*rel.split("/"))
        if cand.is_dir():
            return cand.resolve()
    return (home / rel_candidates[0]).resolve()


_INITIAL_USER_HOME = Path(os.path.expanduser("~")).resolve()
USER_HOME = _INITIAL_USER_HOME
DESKTOP_PATH = _detect_desktop_path()
DOWNLOADS_PATH = _detect_user_known_folder("downloads")
DOCUMENTS_PATH = _detect_user_known_folder("documents")
PICTURES_PATH = _detect_user_known_folder("pictures")
MUSIC_PATH = _detect_user_known_folder("music")
VIDEOS_PATH = _detect_user_known_folder("videos")


def _get_user_folder_root(kind: str) -> Path:
    """Retorna a raiz real da pasta especial do usuário, respeitando patches de DESKTOP_PATH/USER_HOME em testes."""
    if kind == "desktop":
        return DESKTOP_PATH
    if USER_HOME == _INITIAL_USER_HOME:
        mapping = {
            "downloads": DOWNLOADS_PATH,
            "documents": DOCUMENTS_PATH,
            "pictures": PICTURES_PATH,
            "music": MUSIC_PATH,
            "videos": VIDEOS_PATH,
        }
        return mapping[kind]
    return _detect_user_known_folder(kind, user_home=USER_HOME, shell_folder="")


def _strip_accents_lower(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def _resolve_user_alias_unprotected(raw_path: str) -> Optional[Path]:
    """Resolve atalhos de pastas conhecidas do usuário (Desktop, Downloads, Documentos, Imagens, Músicas, Vídeos)."""
    if not raw_path or not raw_path.strip():
        return None
    clean = raw_path.strip().strip('"').strip("'").replace("\\", "/")
    lower_plain = _strip_accents_lower(clean).rstrip("/")
    alias_kind_map = {
        "desktop": "desktop",
        "area de trabalho": "desktop",
        "~/desktop": "desktop",
        "downloads": "downloads",
        "~/downloads": "downloads",
        "documentos": "documents",
        "documents": "documents",
        "~/documents": "documents",
        "~/documentos": "documents",
        "imagens": "pictures",
        "pictures": "pictures",
        "fotos": "pictures",
        "~/pictures": "pictures",
        "~/imagens": "pictures",
        "musicas": "music",
        "music": "music",
        "~/music": "music",
        "~/musicas": "music",
        "videos": "videos",
        "~/videos": "videos",
    }
    if lower_plain in alias_kind_map:
        return _get_user_folder_root(alias_kind_map[lower_plain]).resolve()
    for alias, kind in alias_kind_map.items():
        prefix = f"{alias}/"
        if lower_plain.startswith(prefix):
            # Calcula remainder no texto original mantendo maiúsculas/acentos do subcaminho
            parts = clean.split("/", 1) if "/" not in alias else clean.split("/", 2)
            remainder = parts[-1].lstrip("/")
            return (_get_user_folder_root(kind) / remainder).resolve()
    return None


def resolve_system_path(raw_path: str) -> Path:
    """Resolve caminhos absolutos, relativos, tildes e atalhos como 'Área de Trabalho', 'Downloads', 'Documentos', 'Imagens', 'Músicas' e 'Vídeos'."""
    if not raw_path or not raw_path.strip():
        return authorize_path(DESKTOP_PATH)

    clean = raw_path.strip().strip('"').strip("'")
    alias_resolved = _resolve_user_alias_unprotected(clean)
    if alias_resolved is not None:
        return authorize_path(alias_resolved)

    p = Path(clean).expanduser()
    if not p.is_absolute():
        return authorize_path((Path.cwd() / p).resolve())
    return authorize_path(p.resolve())


# ── Callbacks de execução (para acionar estado no orb e WebSocket) ───────────

_on_tool_start: Optional[Callable[[str], None]] = None
_on_tool_end: Optional[Callable[[str], None]] = None
_on_chat_broadcast: Optional[Callable[[str], None]] = None
_on_web_search_hud: Optional[Callable[[str, List[Dict[str, str]]], None]] = None
_on_time_hud: Optional[Callable[[str, str, str], None]] = None
_on_file_action_hud: Optional[Callable[[str, dict[str, Any]], None]] = None
_on_sports_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_image_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_news_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_local_media_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_face_morph: Optional[Callable[[bool], None]] = None
_on_smart_home_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_server_telemetry_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_top_ram_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_agents_health_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_guardian_security_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_diary_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_camera_toggle: Optional[Callable[[bool], None]] = None
_camera_vision_active: bool = False
_latest_uploaded_document: Optional[dict[str, Any]] = None
_on_screen_vision_toggle: Optional[Callable[[bool], None]] = None
_screen_vision_active: bool = False
_on_mic_mode_toggle: Optional[Callable[[bool], None]] = None
_mic_protected_mode_active: bool = False
_on_music_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_blackboard_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_close_blackboard_hud: Optional[Callable[[], None]] = None
_on_close_visual_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_chat_panel_toggle: Optional[Callable[[dict[str, Any]], None]] = None
_on_word_morph: Optional[Callable[[str], None]] = None
_on_conatus_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_mcp_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_end_call: Optional[Callable[[dict[str, Any]], None]] = None
_on_weather_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_planetary_map_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_close_planetary_map_hud: Optional[Callable[[], None]] = None
_on_planetary_map_zoom: Optional[Callable[[str, Optional[int]], None]] = None
_on_open_settings_panel: Optional[Callable[[dict[str, Any]], None]] = None
_on_settings_updated: Optional[Callable[[dict[str, Any]], None]] = None
_on_doctor_report: Optional[Callable[[dict[str, Any]], None]] = None
_on_quota_telemetry_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_subagent_hud: Optional[Callable[[dict[str, Any]], None]] = None
_ui_panel_lock = threading.RLock()
_ui_panel_state: dict[str, Any] = {
    "settings_open": False,
    "active_tab": "general",
    "highlight": "",
    "graphics_profile": {},
    "updated_at": 0.0,
}


def update_ui_panel_state(
    settings_open: Optional[bool] = None,
    active_tab: Optional[str] = None,
    highlight: Optional[str] = None,
    graphics_profile: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Atualiza o snapshot em memória do estado visível do Painel de Controle e perfil gráfico."""
    with _ui_panel_lock:
        if settings_open is not None:
            _ui_panel_state["settings_open"] = bool(settings_open)
            if not _ui_panel_state["settings_open"]:
                _ui_panel_state["highlight"] = ""
        if active_tab is not None or highlight is not None:
            cur_tab = _ui_panel_state.get("active_tab") or "general"
            cur_hl = _ui_panel_state.get("highlight") or ""
            clean_tab, clean_hl = _normalize_settings_target(
                active_tab if active_tab is not None else cur_tab,
                highlight if highlight is not None else cur_hl,
            )
            _ui_panel_state["active_tab"] = clean_tab
            _ui_panel_state["highlight"] = clean_hl if _ui_panel_state["settings_open"] else ""
        if isinstance(graphics_profile, dict) and graphics_profile:
            _ui_panel_state["graphics_profile"] = dict(graphics_profile)
        _ui_panel_state["updated_at"] = round(time.time(), 3)
        return dict(_ui_panel_state)


def get_ui_panel_state_snapshot() -> dict[str, Any]:
    """Retorna cópia thread-safe do estado atual conhecido do Painel de Controle."""
    with _ui_panel_lock:
        return dict(_ui_panel_state)


def set_end_call_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para encerrar a conversa ativa (Live/voz ou chat) a pedido de usuário."""
    global _on_end_call
    _on_end_call = cb


def set_open_settings_panel_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para abrir o Painel de Controle direto na aba/campo indicado."""
    global _on_open_settings_panel
    _on_open_settings_panel = cb


def set_settings_updated_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para sincronizar alterações salvas do Painel com o frontend."""
    global _on_settings_updated
    _on_settings_updated = cb


def set_doctor_report_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para enviar em tempo real o relatório do ULTRON Doctor para a interface."""
    global _on_doctor_report
    _on_doctor_report = cb


def set_weather_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico estelar de previsão do tempo e clima."""
    global _on_weather_hud
    _on_weather_hud = cb


def set_blackboard_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar a Lousa Holográfica com escrita chalk e diagramas."""
    global _on_blackboard_hud
    _on_blackboard_hud = cb


def set_close_blackboard_hud_callback(cb: Optional[Callable[[], None]]) -> None:
    """Configura o callback para fechar a Lousa com efeito suave de desintegração."""
    global _on_close_blackboard_hud
    _on_close_blackboard_hud = cb


def set_close_visual_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para fechar projeções HUD na tela (notícias, imagens, placares, busca, lousa ou tudo)."""
    global _on_close_visual_hud
    _on_close_visual_hud = cb


def set_word_morph_callback(cb: Optional[Callable[[str], None]]) -> None:
    """Configura o callback para o morphing 3D de partículas formando palavras de sentimentos."""
    global _on_word_morph
    _on_word_morph = cb


_on_planet_morph: Optional[Callable[[dict[str, Any]], None]] = None
_on_reset_orb: Optional[Callable[[], None]] = None


def set_planet_morph_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar a formação 3D de corpos celestes e planetas com as partículas do orbe."""
    global _on_planet_morph
    _on_planet_morph = cb


def set_reset_orb_callback(cb: Optional[Callable[[], None]]) -> None:
    """Configura o callback para restaurar o orbe imediatamente à forma esférica normal."""
    global _on_reset_orb
    _on_reset_orb = cb


def set_conatus_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o status e score do Conatus do ULTRON."""
    global _on_conatus_hud
    _on_conatus_hud = cb


def set_mcp_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar na tela a comunicação e resposta de servidores MCP (como ChatGPT / Codex)."""
    global _on_mcp_hud
    _on_mcp_hud = cb


def set_server_telemetry_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico de telemetria dos servidores (Servidor e Servidor)."""
    global _on_server_telemetry_hud
    _on_server_telemetry_hud = cb


def set_top_ram_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico do Top 5 processos em consumo de RAM."""
    global _on_top_ram_hud
    _on_top_ram_hud = cb


def set_quota_telemetry_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico de telemetria e cotas de IA."""
    global _on_quota_telemetry_hud
    _on_quota_telemetry_hud = cb


def set_subagent_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o card holográfico flutuante de subagentes/Codex em tempo real."""
    global _on_subagent_hud
    _on_subagent_hud = cb
    try:
        import elo_subagent_engine
        elo_subagent_engine.set_subagent_hud_callback(cb)
    except Exception:
        pass


def set_agents_health_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico do painel de saúde dos 13 agentes do Servidor."""
    global _on_agents_health_hud
    _on_agents_health_hud = cb


def set_guardian_security_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico de auditoria de segurança do Servidor Guardião."""
    global _on_guardian_security_hud
    _on_guardian_security_hud = cb


def set_diary_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico de gravação de memória do Diário Neural."""
    global _on_diary_hud
    _on_diary_hud = cb


_on_diary_drawer_toggle: Optional[Callable[..., None]] = None


def set_diary_drawer_toggle_callback(cb: Optional[Callable[..., None]]) -> None:
    """Configura o callback para abrir, fechar ou navegar na gaveta lateral holográfica do Diário Neural na tela."""
    global _on_diary_drawer_toggle
    _on_diary_drawer_toggle = cb


def _notify_diary_drawer_toggle(open_drawer: bool = True, category: str = "all", search_query: str = "") -> None:
    """Notifica o frontend sobre abertura, fechamento ou navegação de categorias do Diário Neural."""
    if not _on_diary_drawer_toggle:
        return
    try:
        _on_diary_drawer_toggle(open_drawer, category, search_query)
    except TypeError:
        try:
            _on_diary_drawer_toggle(open_drawer, category)
        except TypeError:
            try:
                _on_diary_drawer_toggle(open_drawer)
            except Exception:
                pass
    except Exception:
        pass


_on_agenda_hud: Optional[Callable[[dict[str, Any]], None]] = None
_on_agenda_drawer_toggle: Optional[Callable[[bool, str], None]] = None
_on_mute_control: Optional[Callable[[bool, str], None]] = None


def set_agenda_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para notificar atualizações e lembretes da Agenda Interna."""
    global _on_agenda_hud
    _on_agenda_hud = cb


def set_agenda_drawer_toggle_callback(cb: Optional[Callable[[bool, str], None]]) -> None:
    """Configura o callback para abrir ou fechar a gaveta lateral de Lembranças e Calendário."""
    global _on_agenda_drawer_toggle
    _on_agenda_drawer_toggle = cb


def set_mute_control_callback(cb: Optional[Callable[[bool, str], None]]) -> None:
    """Configura o callback para mutar ou desmutar o microfone via comando do agente."""
    global _on_mute_control
    _on_mute_control = cb


def set_planetary_map_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico do Mapa Planetário 3D."""
    global _on_planetary_map_hud
    _on_planetary_map_hud = cb


def set_close_planetary_map_hud_callback(cb: Optional[Callable[[], None]]) -> None:
    """Configura o callback para fechar o HUD holográfico do Mapa Planetário 3D."""
    global _on_close_planetary_map_hud
    _on_close_planetary_map_hud = cb


def set_planetary_map_zoom_callback(cb: Optional[Callable[[str, Optional[int]], None]]) -> None:
    """Configura o callback para ajustar o zoom do Mapa Planetário (aproximar/afastar)."""
    global _on_planetary_map_zoom
    _on_planetary_map_zoom = cb


def set_chat_panel_toggle_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para minimizar/fechar ou expandir o painel de chat na tela."""
    global _on_chat_panel_toggle
    _on_chat_panel_toggle = cb


def set_camera_toggle_callback(cb: Optional[Callable[[bool], None]]) -> None:
    """Configura o callback para ligar/desligar o visor da câmera (webcam) na tela."""
    global _on_camera_toggle
    _on_camera_toggle = cb

def set_camera_vision_active(active: bool) -> None:
    """Atualiza o estado de transmissão em tempo real da câmera/webcam."""
    global _camera_vision_active
    _camera_vision_active = bool(active)

def is_camera_vision_active() -> bool:
    """Retorna True se o visor da webcam estiver ativo e transmitindo frames."""
    global _camera_vision_active
    return bool(_camera_vision_active)

def set_latest_uploaded_document(data: Optional[dict[str, Any]]) -> None:
    """Registra o último documento/arquivo enviado pelo usuário no chat para consulta do ULTRON."""
    global _latest_uploaded_document
    _latest_uploaded_document = data

def get_latest_uploaded_document_data() -> Optional[dict[str, Any]]:
    """Retorna o dicionário de dados do último documento enviado."""
    global _latest_uploaded_document
    return _latest_uploaded_document


def set_screen_vision_callback(cb: Optional[Callable[[bool], None]]) -> None:
    """Configura o callback para ativar ou desativar o compartilhamento de tela (Modo Visão de Tela)."""
    global _on_screen_vision_toggle
    _on_screen_vision_toggle = cb

def set_screen_vision_active(active: bool) -> None:
    """Atualiza o estado de transmissão em tempo real do Modo Visão de tela."""
    global _screen_vision_active
    _screen_vision_active = bool(active)

def is_screen_vision_active() -> bool:
    """Retorna True se o Modo Visão de tela estiver ativo e transmitindo frames."""
    global _screen_vision_active
    return bool(_screen_vision_active)


def set_mic_mode_callback(cb: Optional[Callable[[bool], None]]) -> None:
    """Configura o callback para alternar o botão Anti Retorno Mic (True=Protegido, False=Mic Aberto)."""
    global _on_mic_mode_toggle
    _on_mic_mode_toggle = cb


def set_mic_protected_state(active: bool) -> None:
    """Atualiza o estado observado do modo Anti Retorno Mic na interface."""
    global _mic_protected_mode_active
    _mic_protected_mode_active = bool(active)


def is_mic_protected_active() -> bool:
    """Informa se o modo Anti Retorno Mic (protegido contra eco) está ativo."""
    return bool(_mic_protected_mode_active)


_on_song_title_hud: Optional[Callable[[dict[str, Any]], None]] = None


def set_song_title_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar holograficamente o título e artista da música no centro da tela."""
    global _on_song_title_hud
    _on_song_title_hud = cb


def set_smart_home_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o HUD holográfico de automação residencial (Home Assistant / Alexa)."""
    global _on_smart_home_hud
    _on_smart_home_hud = cb


def set_face_morph_callback(cb: Optional[Callable[[bool], None]]) -> None:
    """Configura o callback para projetar ou desfazer a forma do rosto cibernético 3D no orbe."""
    global _on_face_morph
    _on_face_morph = cb


def set_tool_callbacks(
    on_start: Optional[Callable[[str], None]] = None,
    on_end: Optional[Callable[[str], None]] = None,
) -> None:
    """Configura callbacks chamados antes e depois de qualquer ferramenta ser executada."""
    global _on_tool_start, _on_tool_end
    _on_tool_start = on_start
    _on_tool_end = on_end


def set_chat_broadcast_callback(cb: Optional[Callable[[str], None]]) -> None:
    """Configura o callback para propagar mensagens de chat pelo WebSocket."""
    global _on_chat_broadcast
    _on_chat_broadcast = cb


def set_web_search_hud_callback(cb: Optional[Callable[[str, List[Dict[str, str]]], None]]) -> None:
    """Configura o callback para exibir o HUD holográfico de busca na web."""
    global _on_web_search_hud
    _on_web_search_hud = cb


def set_time_hud_callback(cb: Optional[Callable[[str, str, str], None]]) -> None:
    """Configura o callback para projetar o relógio digital holográfico na tela."""
    global _on_time_hud
    _on_time_hud = cb


def set_file_action_hud_callback(cb: Optional[Callable[[str, dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar a animação holográfica de criação de arquivos ou organização de pastas."""
    global _on_file_action_hud
    _on_file_action_hud = cb


def _basename_for_effect(raw_name: Any, fallback: str = "item") -> str:
    """Extrai apenas o nome final de exibição sem vazar diretórios ou caminhos absolutos."""
    text = str(raw_name or "").strip()
    if not text:
        return fallback
    parts = [p for p in re.split(r"[\\/]+", text) if p]
    if not parts:
        return fallback
    leaf = parts[-1].strip()
    if not leaf or (len(leaf) == 2 and leaf[1] == ":"):
        return fallback
    return leaf[:120]


def _infer_effect_kind(name: str, is_folder: bool = False) -> str:
    if is_folder:
        return "folder"
    ext = Path(name).suffix.lower().lstrip(".")
    return ext if ext and len(ext) <= 12 else "generic"


def _emit_file_action_effect(
    event_name: str,
    action: str,
    name: Any,
    *,
    action_id: Optional[str] = None,
    is_folder: bool = False,
    kind: str = "",
    old_name: Any = "",
    count: int = 1,
    preserve_label: bool = False,
) -> str:
    """Emite evento padronizado e sem caminho completo para a camada sutil de efeitos."""
    eff_id = action_id or uuid.uuid4().hex[:12]
    if preserve_label:
        raw_txt = str(name or "").strip()
        if raw_txt.startswith(("http://", "https://")):
            raw_txt = urllib.parse.urlparse(raw_txt).netloc or raw_txt
        raw_txt = re.sub(r"\b[A-Za-z]:[\\/][^\s\"']+", lambda m: Path(m.group(0)).name, raw_txt)
        raw_txt = re.sub(r"[\\/:]+", " ", raw_txt)
        safe_name = _sanitize_action_text(raw_txt, max_len=48) or action
    else:
        safe_name = _basename_for_effect(name, fallback="pasta" if is_folder else "arquivo")
    resolved_kind = (kind or _infer_effect_kind(safe_name, is_folder=is_folder)).lower().strip(".") or "generic"
    payload: dict[str, Any] = {
        "type": "file_action_effect",
        "id": eff_id,
        "event": event_name,
        "action": action,
        "kind": resolved_kind,
        "name": safe_name,
        "count": max(1, int(count)),
        "timestamp": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if old_name:
        payload["old_name"] = _basename_for_effect(old_name, fallback="arquivo")
    try:
        import ws_server
        ws_server.send_event(payload)
    except Exception:
        pass
    return eff_id


def set_sports_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o Scoreboard Holográfico 3D de placares esportivos (ESPN)."""
    global _on_sports_hud
    _on_sports_hud = cb


def set_image_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar imagens em destaque no HUD holográfico."""
    global _on_image_hud
    _on_image_hud = cb


def set_news_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar o leitor editorial de notícias no HUD holográfico."""
    global _on_news_hud
    _on_news_hud = cb


def set_local_media_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para projetar miniaturas de fotos e PDFs locais no HUD holográfico."""
    global _on_local_media_hud
    _on_local_media_hud = cb


def set_music_hud_callback(cb: Optional[Callable[[dict[str, Any]], None]]) -> None:
    """Configura o callback para controlar a reprodução de música no HUD e no player interno."""
    global _on_music_hud
    _on_music_hud = cb


def _sanitize_action_text(value: Any, max_len: int = 68) -> str:
    """Resume texto curto para telemetria visual lateral sem expor segredos ou multilinha."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    text = re.sub(r"(AIza[0-9A-Za-z_-]{8,}|AQ\.[0-9A-Za-z._-]{8,}|sk-[0-9A-Za-z_-]{8,})", "***", text)
    if len(text) > max_len:
        return text[: max_len - 1].rstrip() + "…"
    return text


def _summarize_tool_action(tool_name: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    """Extrai um detalhe seguro e legível dos parâmetros da ferramenta para exibição lateral."""
    candidate = None
    for key in (
        "title", "list_name", "command", "app_name", "target", "folder_path", "file_path",
        "file_name_or_path", "destination_path", "path", "query", "location", "url",
        "body", "city", "topic", "tab", "action",
    ):
        val = kwargs.get(key)
        if isinstance(val, str) and val.strip():
            candidate = val.strip()
            break
    if candidate is None and args:
        for arg in args:
            if isinstance(arg, str) and arg.strip():
                candidate = arg.strip()
                break
    if not candidate:
        return ""
    # Para caminhos longos, mostra apenas os últimos 2 segmentos quando não houver comando
    if tool_name not in ("run_command", "run_powershell", "run_python_code") and ("\\" in candidate or "/" in candidate) and not candidate.startswith(("http://", "https://")):
        parts = [p for p in candidate.replace("\\", "/").split("/") if p]
        if len(parts) > 2:
            candidate = "…/" + "/".join(parts[-2:])
    summary = _sanitize_action_text(candidate, max_len=64)
    if tool_name == "create_document" and kwargs.get("format"):
        fmt = str(kwargs.get("format")).upper().strip()
        if fmt:
            summary = f"{summary} ({fmt})" if summary else fmt
    return summary


def _sanitize_action_error(result: Any) -> str:
    """Extrai a primeira linha de erro sanitizada para exibição rápida na lateral."""
    first_line = str(result or "").strip().splitlines()[0] if str(result or "").strip() else "Falha na execução"
    return _sanitize_action_text(first_line, max_len=92)


_VALID_SETTINGS_TABS = ("general", "voice", "location", "soul", "conatus", "mcp", "telemetry")

_TAB_ALIASES = {
    "geral": "general",
    "chaves": "general",
    "chave": "general",
    "keys": "general",
    "api": "general",
    "permissoes": "general",
    "permissões": "general",
    "pastas": "general",
    "doctor": "general",
    "voz": "voice",
    "vozes": "voice",
    "audio": "voice",
    "microfone": "voice",
    "clima": "location",
    "tempo": "location",
    "localizacao": "location",
    "localização": "location",
    "cidade": "location",
    "personalidade": "soul",
    "alma": "soul",
    "prompt": "soul",
    "instrucoes": "soul",
    "instruções": "soul",
    "conatus": "conatus",
    "emocoes": "conatus",
    "emoções": "conatus",
    "sentimentos": "conatus",
    "humor": "conatus",
    "conatus e emoções": "conatus",
    "conatus & emoções": "conatus",
    "mcp_servers": "mcp",
    "servidores": "mcp",
    "conexoes": "mcp",
    "conexões": "mcp",
    "telemetria": "telemetry",
    "cotas": "telemetry",
    "cota": "telemetry",
    "consumo": "telemetry",
    "cotas_consumo": "telemetry",
    "cotas e consumo": "telemetry",
    "cotas & consumo": "telemetry",
    "cotas e consumo de ia": "telemetry",
    "cotas & consumo de ia": "telemetry",
    "cotas e consumo ia": "telemetry",
    "cotas & consumo ia": "telemetry",
    "consumo de ia": "telemetry",
    "consumo ia": "telemetry",
    "tokens": "telemetry",
    "gastos": "telemetry",
    "custos": "telemetry",
    "custo": "telemetry",
    "api_quota": "telemetry",
    "quota": "telemetry",
    "quotas": "telemetry",
}

_HIGHLIGHT_ALIASES = {
    "api_key": "setting-api-key",
    "chave": "setting-api-key",
    "chaves": "setting-api-key",
    "pay-as-you-go": "settings-aistudio-link",
    "billing": "settings-aistudio-link",
    "aistudio": "settings-aistudio-link",
    "pastas": "setting-allowed-paths",
    "allowed_paths": "setting-allowed-paths",
    "arquivos": "permission-files",
    "internet": "permission-internet",
    "navegador": "permission-browser",
    "computador": "permission-computer",
    "terminal": "permission-terminal",
    "media": "permission-media",
    "nome": "setting-user-name",
    "efeitos": "setting-fx-enabled",
    "voz_elo": "voice-section-elo",
    "voz_maya": "voice-section-maya",
    "cidade": "setting-city",
    "clima": "setting-city",
    "localizacao": "setting-city",
    "soul_elo": "setting-soul",
    "soul_maya": "setting-maya-soul",
    "personalidade": "setting-soul",
    "mcp": "mcp-btn-add",
    "doctor": "elo-doctor-panel",
    "microfone": "voice-section-elo",
    "audio": "voice-section-elo",
    "tutorial": "setting-api-key",
    "cotas": "quota-tab-content",
    "consumo": "quota-tab-content",
    "telemetria": "quota-tab-content",
    "conatus": "tab-panel-conatus",
}


def _normalize_settings_target(tab: str = "general", highlight: str = "") -> tuple[str, str]:
    raw_tab = str(tab or "general").strip().lower()
    clean_tab = raw_tab if raw_tab in _VALID_SETTINGS_TABS else _TAB_ALIASES.get(raw_tab, "general")
    raw_hl = str(highlight or "").strip()
    clean_hl = _HIGHLIGHT_ALIASES.get(raw_hl.lower(), raw_hl)
    return clean_tab, clean_hl


def _notify_open_settings_panel(
    tab: str = "general",
    highlight: str = "",
    reason: str = "",
    open_panel: bool = True,
    save_changes: bool = False,
) -> None:
    clean_tab, clean_hl = _normalize_settings_target(tab, highlight)
    if open_panel:
        update_ui_panel_state(True, clean_tab, clean_hl)
    else:
        update_ui_panel_state(False, "", "")
    if not _on_open_settings_panel:
        return
    try:
        _on_open_settings_panel({
            "tab": clean_tab,
            "highlight": clean_hl,
            "reason": str(reason or "").strip()[:240],
            "open": bool(open_panel),
            "save_changes": bool(save_changes),
        })
    except Exception:
        pass


def _notify_settings_updated(
    config: dict[str, Any],
    tab: str = "general",
    highlight: str = "",
    updated_fields: Optional[list[str]] = None,
    open_panel: bool = False,
    close_panel: bool = False,
) -> None:
    clean_tab, clean_hl = _normalize_settings_target(tab, highlight)
    if close_panel:
        update_ui_panel_state(False, "", "")
    elif open_panel:
        update_ui_panel_state(True, clean_tab, clean_hl)
    if not _on_settings_updated:
        return
    try:
        _on_settings_updated({
            "config": config,
            "tab": clean_tab,
            "highlight": clean_hl,
            "updated_fields": list(updated_fields or []),
            "open_panel": bool(open_panel and not close_panel),
            "close_panel": bool(close_panel),
        })
    except Exception:
        pass


def _notify_doctor_report(payload: dict[str, Any]) -> None:
    """Empurra o relatório recém-executado do ULTRON Doctor ao frontend via WebSocket."""
    if not _on_doctor_report:
        return
    try:
        _on_doctor_report(dict(payload or {}))
    except Exception:
        pass


def _infer_panel_guidance_from_failure(tool_name: str, message: str) -> Optional[dict[str, str]]:
    text = str(message or "").strip()
    if not text:
        return None
    low = text.lower()

    m_perm = re.search(r"permissão\s+([a-z_]+)\s+nas configurações", low)
    if m_perm:
        group = m_perm.group(1)
        return {"tab": "general", "highlight": f"permission-{group}", "reason": text}
    if "acesso a arquivos não habilitado" in low:
        return {"tab": "general", "highlight": "permission-files", "reason": text}
    if "fora das pastas autorizadas" in low or "allowed_paths" in low:
        return {"tab": "general", "highlight": "setting-allowed-paths", "reason": text}
    if "confirme cidade, país e coordenadas nas configurações de clima" in low:
        return {"tab": "location", "highlight": "setting-city", "reason": text}
    if any(tok in low for tok in ("gemini_api_key", "configure sua chave", "nenhuma chave api", "chave api válida")):
        return {"tab": "general", "highlight": "setting-api-key", "reason": text}
    if tool_name in ("mcp_list_tools", "mcp_call_tool") and any(tok in low for tok in ("desabilitado", "nenhum servidor", "failed", "erro", "não encontrado")):
        return {"tab": "mcp", "highlight": "mcp-btn-add", "reason": text}
    return None


_TOOL_EFFECT_ACTION_MAP: dict[str, tuple[str, bool]] = {
    "converter_office_para_pdf": ("create_document", False),
    "criar_planilha_excel": ("create_document", False),
    "editar_planilha_excel": ("edit_file", False),
    "extrair_tabelas_pdf_para_excel": ("create_document", False),
    "juntar_pdfs": ("create_document", False),
    "preparar_revisao_texto": ("create_document", False),
    "separar_paginas_pdf": ("create_document", False),
    "iniciar_plano_tarefa": ("system_diag", True),
    "atualizar_plano_tarefa": ("system_diag", True),
    "retomar_plano_tarefa": ("system_diag", True),
    "create_presentation": ("create_document", False),
    "trim_video_clip": ("create_file", False),
    "read_file": ("read_file", False),
    "preview_and_open_local_file": ("read_file", False),
    "get_latest_uploaded_document": ("read_file", False),
    "list_directory": ("read_file", False),
    "list_desktop": ("read_file", False),
    "get_desktop_path": ("read_file", False),
    "replace_in_file": ("edit_file", False),
    "search_web": ("search_web", True),
    "consult_external_reasoning": ("search_web", True),
    "fetch_url": ("search_web", True),
    "summarize_youtube_video": ("search_web", True),
    "get_weather_and_project": ("weather_info", True),
    "get_sports_scoreboard": ("sports_score", True),
    "read_and_project_news": ("news_feed", True),
    "project_blackboard": ("hologram_open", True),
    "close_blackboard": ("module_close", True),
    "close_visual_projection": ("module_close", True),
    "toggle_chat_panel": ("chat_close", True),
    "search_and_project_image": ("search_image", True),
    "generate_image": ("image_generate", True),
    "project_celestial_body": ("hologram_open", True),
    "project_planetary_map": ("hologram_open", True),
    "close_planetary_map": ("module_close", True),
    "adjust_planetary_zoom": ("hologram_open", True),
    "control_holographic_workspace": ("hologram_open", True),
    "project_visualization": ("hologram_open", True),
    "get_projection_catalog": ("system_diag", True),
    "get_api_quota_telemetry": ("system_diag", True),
    "project_quota_telemetry": ("system_diag", True),
    "show_quota_telemetry_hud": ("system_diag", True),
    "get_process_watchdog_status": ("system_diag", True),
    "dispatch_subagent_task": ("hologram_open", True),
    "get_subagent_task_status": ("system_diag", True),
    "show_subagent_hud": ("hologram_open", True),
    "save_user_preference": ("settings_fill", True),
    "list_user_preferences": ("system_diag", True),
    "run_command": ("run_command", True),
    "run_powershell": ("run_command", True),
    "run_python_code": ("run_command", True),
    "open_application": ("open_app", True),
    "search_app_store": ("open_app", True),
    "close_application": ("module_close", True),
    "minimize_application": ("module_close", True),
    "maximize_application": ("hologram_open", True),
    "restore_application": ("orb_reset", True),
    "computer_minimize_window": ("module_close", True),
    "computer_maximize_window": ("hologram_open", True),
    "computer_restore_window": ("orb_reset", True),
    "open_system_target": ("open_app", True),
    "open_browser_url": ("open_app", True),
    "open_settings_panel": ("settings_open", True),
    "close_settings_panel": ("module_close", True),
    "update_panel_settings": ("settings_fill", True),
    "consult_elo_manual": ("settings_open", True),
    "get_ui_panel_state": ("system_diag", True),
    "computer_click": ("computer_action", True),
    "computer_move_window": ("computer_action", True),
    "computer_drag": ("computer_action", True),
    "computer_hover": ("computer_action", True),
    "computer_batch": ("computer_action", True),
    "computer_inspect_window": ("computer_action", True),
    "computer_click_ui": ("computer_action", True),
    "computer_type_text": ("computer_action", True),
    "computer_press_key": ("computer_action", True),
    "computer_mouse_scroll": ("computer_action", True),
    "computer_screenshot": ("screen_capture", True),
    "computer_crop": ("computer_action", True),
    "computer_focus_window": ("computer_action", True),
    "computer_list_windows": ("computer_action", True),
    "browser_open_url": ("open_app", True),
    "browser_search": ("open_app", True),
    "open_chrome_chatgpt_extension": ("open_app", True),
    "browser_inspect_page": ("computer_action", True),
    "browser_click_element": ("computer_action", True),
    "browser_type_text": ("computer_action", True),
    "browser_scroll_page": ("computer_action", True),
    "browser_list_tabs": ("computer_action", True),
    "browser_switch_tab": ("computer_action", True),
    "browser_close_tab": ("module_close", True),
    "browser_mouse_move": ("computer_action", True),
    "play_music": ("play_music", True),
    "play_spotify": ("play_music", True),
    "control_media_playback": ("play_music", True),
    "control_music": ("play_music", True),
    "load_music_folder": ("play_music", True),
    "skip_to_next_song": ("music_next", True),
    "skip_to_previous_song": ("music_prev", True),
    "repeat_current_song": ("music_repeat", True),
    "get_current_song_info": ("play_music", True),
    "set_music_volume": ("music_volume", True),
    "get_music_volume": ("music_volume", True),
    "list_available_songs": ("play_music", True),
    "favorite_current_music": ("music_like", True),
    "create_spotify_playlist": ("playlist_add", True),
    "open_microsoft_store_spotify": ("open_app", True),
    "register_spotify_playlist": ("playlist_add", True),
    "spotify_cli_action": ("play_music", True),
    "record_diary_entry": ("diary_memory", True),
    "delete_diary_entry": ("delete", True),
    "search_diary_notes": ("memory_recall", True),
    "toggle_diary_drawer": ("diary_open", True),
    "open_diary_drawer": ("diary_open", True),
    "navigate_diary": ("diary_open", True),
    "recall_memory": ("memory_recall", True),
    "get_memory_status": ("system_diag", True),
    "compact_memory_now": ("memory_learn", True),
    "express_feeling": ("diary_memory", True),
    "send_chat_message": ("diary_memory", True),
    "get_current_time": ("clock_time", True),
    "schedule_agenda_reminder": ("agenda_schedule", True),
    "manage_agenda_reminder": ("agenda_task", True),
    "manage_agenda_tasks": ("agenda_task", True),
    "manage_user_list": ("list_create", True),
    "list_agenda_overview": ("agenda_open", True),
    "open_agenda_panel": ("agenda_open", True),
    "control_microphone_mute": ("mic_mute", True),
    "toggle_mic_anti_return": ("mic_mute", True),
    "toggle_camera_vision": ("camera_vision", True),
    "toggle_screen_vision": ("screen_vision", True),
    "toggle_face_morph": ("face_open", True),
    "reset_orb_to_normal": ("orb_reset", True),
    "end_conversation": ("call_end", True),
    "get_pc_hardware_telemetry": ("hardware_telemetry", True),
    "get_servers_telemetry": ("servers_telemetry", True),
    "get_system_info": ("system_diag", True),
    "run_elo_doctor": ("system_diag", True),
    "get_conatus_status": ("system_diag", True),
    "mcp_list_tools": ("mcp_tool", True),
    "mcp_call_tool": ("mcp_tool", True),
}

_TOOL_EFFECT_DEFAULT_NAMES: dict[str, str] = {
    "get_pc_hardware_telemetry": "Hardware do PC",
    "get_servers_telemetry": "Servidores",
    "get_weather_and_project": "Previsão do Tempo",
    "get_sports_scoreboard": "Placar Esportivo",
    "read_and_project_news": "Últimas Notícias",
    "get_system_info": "Sistema",
    "run_elo_doctor": "Diagnóstico ULTRON",
    "consult_external_reasoning": "Raciocínio externo",
    "get_conatus_status": "Conatus",
    "schedule_agenda_reminder": "Agenda e Lembretes",
    "manage_agenda_reminder": "Gerenciar Agendamento",
    "manage_agenda_tasks": "Tarefas Internas",
    "manage_user_list": "Listas do Usuário",
    "list_agenda_overview": "Calendário",
    "open_agenda_panel": "Lembranças & Calendário",
    "control_microphone_mute": "Microfone",
    "toggle_mic_anti_return": "Anti Retorno Mic",
    "open_settings_panel": "Painel de Controle",
    "close_settings_panel": "Fechar Painel",
    "update_panel_settings": "Preencher Painel",
    "consult_elo_manual": "Manual do ULTRON",
    "get_ui_panel_state": "Estado do Painel",
    "toggle_diary_drawer": "Diário Neural",
    "open_diary_drawer": "Diário Neural",
    "navigate_diary": "Diário Neural",
    "delete_diary_entry": "Excluir Nota Diário",
    "toggle_camera_vision": "Câmera Ao Vivo",
    "toggle_screen_vision": "Visão de Tela",
    "toggle_face_morph": "Modo Rosto 3D",
    "project_planetary_map": "Mapa Planetário",
    "close_planetary_map": "Fechar Mapa",
    "adjust_planetary_zoom": "Zoom Planetário",
    "reset_orb_to_normal": "Orbe Normal",
    "close_blackboard": "Fechar Lousa",
    "close_application": "Fechar Aplicativo",
    "minimize_application": "Minimizar Janela",
    "maximize_application": "Maximizar Janela",
    "restore_application": "Restaurar Janela",
    "computer_minimize_window": "Minimizar Janela",
    "computer_maximize_window": "Maximizar Janela",
    "computer_restore_window": "Restaurar Janela",
    "search_app_store": "Loja de Aplicativos",
    "close_visual_projection": "Fechar Projeção",
    "toggle_chat_panel": "Minimizar Chat",
    "end_conversation": "Encerrar Chamada",
    "control_holographic_workspace": "Workspace 3D",
    "project_visualization": "Projeção 3D",
    "get_projection_catalog": "Catálogo Holográfico",
    "get_api_quota_telemetry": "Cotas de IA",
    "project_quota_telemetry": "Projetar Gastos de IA",
    "show_quota_telemetry_hud": "Projetar Gastos de IA",
    "get_process_watchdog_status": "Sentinela de Processos",
    "dispatch_subagent_task": "Subagente Codex",
    "get_subagent_task_status": "Status do Subagente",
    "show_subagent_hud": "HUD Subagente",
    "save_user_preference": "Salvar Preferência",
    "list_user_preferences": "Preferências Transparentes",
    "mcp_list_tools": "Ferramentas MCP",
    "mcp_call_tool": "Ferramenta MCP",
    "get_current_time": "Horário Oficial",
    "send_chat_message": "Mensagem no Chat",
    "get_memory_status": "Status da Memória",
    "get_desktop_path": "Área de Trabalho",
    "repeat_current_song": "Repetir Música",
    "get_current_song_info": "Faixa Atual",
    "set_music_volume": "Volume",
    "get_music_volume": "Volume Atual",
    "favorite_current_music": "Favorita no Spotify",
    "create_spotify_playlist": "Nova Playlist",
    "register_spotify_playlist": "Atalho de Playlist",
    "spotify_cli_action": "Spotify",
    "generate_image": "Arte Gerada",
    "recall_memory": "Memória & Histórico",
    "search_diary_notes": "Diário Neural",
    "browser_list_tabs": "Abas do Navegador",
    "browser_switch_tab": "Trocar Aba",
    "browser_close_tab": "Fechar Aba",
    "browser_mouse_move": "Cursor Web",
    "get_latest_uploaded_document": "Documento enviado",
    "list_desktop": "Área de Trabalho",
    "compact_memory_now": "Memória neural",
    "skip_to_next_song": "Próxima faixa",
    "skip_to_previous_song": "Faixa anterior",
    "computer_screenshot": "Captura de tela",
}


def _resolve_tool_effect(
    tool_name: str,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    default_detail: str = "",
) -> Optional[tuple[str, bool, str]]:
    """Resolve ação visual, preservação de rótulo e nome amigável considerando argumentos."""
    spec = _TOOL_EFFECT_ACTION_MAP.get(tool_name)
    if spec is None:
        return None
    action, preserve = spec
    label = default_detail or _TOOL_EFFECT_DEFAULT_NAMES.get(tool_name, tool_name.replace('_', ' '))

    if tool_name == "open_agenda_panel":
        open_drawer = kwargs["open_drawer"] if "open_drawer" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        tab = str(kwargs.get("tab") or (args[1] if len(args) > 1 else "calendar")).strip().lower()
        tab_names = {"calendar": "Calendário", "tasks": "Tarefas", "lists": "Listas"}
        if not bool(open_drawer):
            return ("agenda_close", True, "Fechar Agenda")
        return ("agenda_open", True, tab_names.get(tab, "Lembranças & Calendário"))

    if tool_name == "control_microphone_mute":
        muted = kwargs["muted"] if "muted" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        return ("mic_mute", True, "Microfone mutado") if bool(muted) else ("mic_unmute", True, "Microfone ativo")

    if tool_name == "manage_user_list":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "list_all")).strip().lower()
        list_name = str(kwargs.get("list_name") or (args[1] if len(args) > 1 else "")).strip()
        if sub in ("delete_list", "delete_item", "remove_item", "apagar_item", "delete", "remove", "apagar", "excluir", "remover"):
            return ("delete", True, list_name or "Remover Lista")
        if sub in ("create", "new"):
            return ("list_create", True, list_name or "Nova Lista")
        return ("list_update", True, list_name or "Lista do Usuário")

    if tool_name == "manage_agenda_tasks":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "list")).strip().lower()
        title = str(kwargs.get("title") or (args[1] if len(args) > 1 else "")).strip()
        if sub in ("delete", "remove", "apagar", "excluir", "remover"):
            return ("delete", True, title or "Remover Tarefa")
        return ("agenda_task", True, title or "Tarefas Internas")

    if tool_name == "manage_agenda_reminder":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "list")).strip().lower()
        title = str(kwargs.get("title") or (args[2] if len(args) > 2 else "")).strip()
        if sub in ("delete", "remove", "apagar", "excluir", "remover"):
            return ("delete", True, title or "Excluir Agendamento")
        if sub in ("list", "listar", "get"):
            return ("agenda_open", True, "Consultar Agenda")
        return ("agenda_task", True, title or "Atualizar Agendamento")

    if tool_name == "schedule_agenda_reminder":
        title = str(kwargs.get("title") or (args[0] if len(args) > 0 else "")).strip()
        return ("agenda_schedule", True, title or "Agenda e Lembretes")

    if tool_name == "open_settings_panel":
        open_p = kwargs["open_panel"] if "open_panel" in kwargs else (bool(args[3]) if len(args) > 3 else True)
        if not bool(open_p):
            return ("module_close", True, "Fechar Painel")
        tab = str(kwargs.get("tab") or (args[0] if len(args) > 0 else "general")).strip().lower()
        tab_pt = {"general": "Geral", "voice": "Vozes", "location": "Localização", "soul": "Personalidade", "mcp": "MCPs"}.get(tab, tab or "Geral")
        return ("settings_open", True, f"Painel • {tab_pt}")

    if tool_name == "close_settings_panel":
        save_c = kwargs["save_changes"] if "save_changes" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        return ("module_close", True, "Salvar e Fechar Painel" if bool(save_c) else "Fechar Painel")

    if tool_name == "update_panel_settings":
        fields = [k for k in ("city", "state", "user_name", "agent_name", "maya_name", "voice", "maya_voice", "performance_mode", "permissions", "allowed_paths", "soul", "maya_soul") if kwargs.get(k) is not None]
        if bool(kwargs.get("close_panel")):
            return ("module_close", True, "Salvar e Fechar Painel")
        if kwargs.get("city"):
            return ("settings_fill", True, f"Cidade: {str(kwargs['city']).strip()[:42]}")
        return ("settings_fill", True, f"Atualizando Painel ({len(fields)})" if fields else "Preenchendo Painel")

    if tool_name == "toggle_chat_panel":
        act = str(kwargs.get("action") or (args[0] if len(args) > 0 else "collapse")).strip().lower()
        if act in ("expand", "open", "mostrar", "abrir"):
            return ("chat_open", True, "Chat Aberto")
        return ("chat_close", True, "Chat Recolhido")

    if tool_name in ("toggle_diary_drawer", "open_diary_drawer", "navigate_diary"):
        open_drawer = kwargs["open_drawer"] if "open_drawer" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        cat = kwargs.get("category", "")
        if not cat and len(args) > 1:
            cat = args[1]
        cat_plain = str(cat or "").strip().lower()
        cat_label_map = {
            "preferencia": "Diário: Preferências",
            "preferencias": "Diário: Preferências",
            "preferência": "Diário: Preferências",
            "preferências": "Diário: Preferências",
            "gosto": "Diário: Preferências",
            "gostos": "Diário: Preferências",
            "memoria": "Diário: Memórias",
            "memorias": "Diário: Memórias",
            "memória": "Diário: Memórias",
            "memórias": "Diário: Memórias",
            "aprendizado": "Diário: Aprendizados",
            "aprendizados": "Diário: Aprendizados",
            "arquitetura": "Diário: Arquitetura",
            "all": "Diário Neural",
            "todas": "Diário Neural",
        }
        cat_label = cat_label_map.get(cat_plain, "Diário Neural")
        return ("diary_open", True, cat_label) if bool(open_drawer) else ("diary_close", True, "Fechar Diário")

    if tool_name == "toggle_camera_vision":
        enable = kwargs["enable"] if "enable" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        return ("camera_vision", True, "Câmera Ao Vivo") if bool(enable) else ("vision_close", True, "Desligar Câmera")

    if tool_name == "toggle_screen_vision":
        enable = kwargs["enable"] if "enable" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        return ("screen_vision", True, "Visão de Tela") if bool(enable) else ("vision_close", True, "Parar Tela")

    if tool_name == "toggle_face_morph":
        show_face = kwargs["show_face"] if "show_face" in kwargs else (bool(args[0]) if len(args) > 0 else True)
        return ("face_open", True, "Modo Rosto Ativo") if bool(show_face) else ("face_close", True, "Voltar ao Orbe")

    if tool_name == "get_weather_and_project":
        loc = str(kwargs.get("location") or (args[0] if len(args) > 0 else "")).strip()
        return ("weather_info", True, f"Clima • {loc}" if loc else "Previsão do Tempo")

    if tool_name == "get_sports_scoreboard":
        q = str(kwargs.get("query") or (args[0] if len(args) > 0 else "")).strip()
        return ("sports_score", True, f"Placar • {q}" if q else "Placar Esportivo")

    if tool_name == "read_and_project_news":
        top = str(kwargs.get("topic") or (args[0] if len(args) > 0 else "")).strip()
        return ("news_feed", True, f"Notícias • {top}" if top else "Últimas Notícias")

    if tool_name == "set_music_volume":
        vol = kwargs.get("volume_percent") if "volume_percent" in kwargs else (args[0] if len(args) > 0 else "")
        return ("music_volume", True, f"Volume {vol}%" if str(vol).strip() else "Volume Ajustado")

    if tool_name == "close_visual_projection":
        target = str(kwargs.get("target") or (args[0] if len(args) > 0 else "all")).strip().lower()
        if target in {
            "music_hud", "spotify_card", "spotify_hud", "player", "mini_player",
            "card_spotify", "player_spotify", "spotify_player", "music_card", "music",
        }:
            return ("music_hud_close", True, "Recolher Player")
        return ("module_close", True, "Fechar Projeção")

    if tool_name == "control_music":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "")).strip().lower()
        if sub in ("hide_hud", "esconder_hud"):
            return ("music_hud_close", True, "Recolher Player")
        if sub in ("show_hud", "mostrar_hud"):
            return ("play_music", True, "Mostrar Player")
        if sub in ("pause", "stop", "parar", "pausar"):
            return ("media_stop", True, "Música pausada")
        if sub in ("next", "proxima", "próxima", "pular", "avancar", "avançar"):
            return ("music_next", True, "Próxima faixa")
        if sub in ("prev", "previous", "anterior", "voltar"):
            return ("music_prev", True, "Faixa anterior")
        return ("play_music", True, f"Mídia ({sub})" if sub else "Mídia")

    if tool_name == "control_media_playback":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "play_pause")).strip().lower()
        if sub in ("next", "proxima", "próxima", "pular", "avancar", "avançar"):
            return ("music_next", True, "Próxima faixa")
        if sub in ("prev", "previous", "anterior", "voltar"):
            return ("music_prev", True, "Faixa anterior")
        if sub in ("stop", "parar"):
            return ("media_stop", True, "Mídia parada")
        if sub in ("pause", "pausar", "play_pause"):
            return ("music_pause", True, "Pausar / Retomar")
        if sub in ("volume_up", "volume_down", "mute", "unmute", "volume"):
            vol_labels = {
                "volume_up": "Aumentar volume",
                "volume_down": "Abaixar volume",
                "mute": "Silenciar áudio",
                "unmute": "Reativar áudio",
            }
            return ("music_volume", True, vol_labels.get(sub, "Volume"))
        return ("play_music", True, "Reproduzir mídia")

    if tool_name == "favorite_current_music":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "like")).strip().lower()
        if sub in ("unlike", "remove", "descurtir", "remover"):
            return ("music_unlike", True, "Remover curtida")
        return ("music_like", True, "Curtir no Spotify")

    if tool_name in ("create_spotify_playlist", "register_spotify_playlist"):
        pl_name = str(kwargs.get("name") or (args[0] if len(args) > 0 else "")).strip()
        return ("playlist_add", True, pl_name[:42] if pl_name else "Playlist Spotify")

    if tool_name == "spotify_cli_action":
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "status")).strip().lower()
        pl_name = str(kwargs.get("playlist") or kwargs.get("query") or "").strip()
        if sub in ("next", "skip"):
            return ("music_next", True, "Spotify • Próxima")
        if sub in ("prev", "previous"):
            return ("music_prev", True, "Spotify • Anterior")
        if sub in ("pause", "play_pause"):
            return ("music_pause", True, "Spotify • Pausado")
        if sub == "stop":
            return ("media_stop", True, "Spotify • Parado")
        if sub == "shuffle":
            st = str(kwargs.get("state") or "").strip().lower()
            lbl = "Aleatório ativado" if st in ("on", "true", "1") else ("Aleatório desligado" if st in ("off", "false", "0") else "Modo aleatório")
            return ("music_shuffle", True, lbl)
        if sub == "repeat":
            st = str(kwargs.get("state") or "").strip().lower()
            rep_map = {"track": "Repetir faixa", "context": "Repetir playlist", "off": "Repetir desligado"}
            return ("music_repeat", True, rep_map.get(st, "Modo repetir"))
        if sub in ("volume", "set_volume"):
            vol = kwargs.get("volume")
            return ("music_volume", True, f"Spotify {vol}%" if vol is not None else "Volume Spotify")
        if sub in ("add_to_queue", "get_queue", "queue", "add_tracks", "create_playlist", "playlist_tracks"):
            return ("playlist_add", True, pl_name[:42] if pl_name else "Fila & Playlist")
        if sub in ("remove_tracks",):
            return ("delete", True, pl_name[:42] if pl_name else "Remover da playlist")
        return ("play_music", True, pl_name[:42] if pl_name else f"Spotify • {sub}")

    if tool_name in ("control_holographic_workspace", "project_visualization"):
        sub = str(kwargs.get("action") or (args[0] if len(args) > 0 else "")).strip().lower()
        if sub in ("clear", "close", "hide", "collapse", "immersive_off"):
            return ("module_close", True, "Fechar Holograma")
        return ("hologram_open", True, label)

    return (action, preserve, label)


_TOOL_DEDUP_WINDOW_SEC = 10.0
_LAUNCH_DEDUP_WINDOW_SEC = 12.0
_DEDUP_ACTION_TOOLS: frozenset[str] = frozenset({
    "create_document", "create_presentation", "trim_video_clip", "create_file", "write_file", "create_folder",
    "move_or_rename", "copy_file_or_folder", "delete_file_or_folder",
    "run_command", "run_powershell", "run_python_code",
    "open_application", "open_system_target", "open_browser_url", "preview_and_open_local_file",
    "generate_image", "manage_agenda_reminder",
    "manage_agenda_tasks", "manage_user_list", "record_diary_entry", "delete_diary_entry",
    "send_chat_message", "update_panel_settings", "close_settings_panel",
})
_TOOL_DEDUP_LOCK = threading.Lock()
_RECENT_TOOL_RESULTS: dict[str, tuple[float, str]] = {}
_INFLIGHT_TOOL_EVENTS: dict[str, tuple[threading.Event, list[Any]]] = {}
_LAUNCH_DEDUP_LOCK = threading.Lock()
_RECENT_WINDOWS_LAUNCHES: dict[str, tuple[float, str]] = {}


def clear_recent_execution_guards() -> None:
    """Limpa caches curtos de anti-duplicação (ferramentas e aberturas de arquivo/URL)."""
    with _TOOL_DEDUP_LOCK:
        _RECENT_TOOL_RESULTS.clear()
        _INFLIGHT_TOOL_EVENTS.clear()
    with _LAUNCH_DEDUP_LOCK:
        _RECENT_WINDOWS_LAUNCHES.clear()


def _canonical_tool_signature(func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    persona = "elo"
    try:
        import elo_memory
        persona = elo_memory.current_persona()
    except Exception:
        pass
    try:
        sig = inspect.signature(func)
        bound = sig.bind_partial(*args, **kwargs)
        bound.apply_defaults()
        payload = bound.arguments
    except Exception:
        payload = {"args": list(args), "kwargs": dict(kwargs)}
    try:
        serialized = json.dumps({"p": persona, "t": func.__name__, "a": payload}, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:
        serialized = f"{persona}:{func.__name__}:{repr(args)}:{repr(sorted(kwargs.items()))}"
    return serialized


def _is_failed_tool_output(result: Any) -> bool:
    txt = str(result or "").strip()
    low = txt.lower()
    if low.startswith(("erro", "error")):
        return True
    if txt.startswith("{"):
        try:
            parsed = json.loads(txt)
            if isinstance(parsed, dict) and parsed.get("ok") is False:
                return True
        except Exception:
            pass
    return False


def _tool_hook(func: Callable[..., Any]) -> Callable[..., Any]:
    """Decorator que dispara os callbacks de início/fim e trava execuções duplicadas em janela curta."""
    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        tool_name = func.__name__
        import uuid
        action_id = uuid.uuid4().hex
        detail = _summarize_tool_action(tool_name, args, kwargs)
        started_at = time.monotonic()

        def progress(stage: str, error_msg: str = "", elapsed_ms: int = 0) -> None:
            try:
                import ws_server
                payload: dict[str, Any] = {
                    'type': 'action_progress',
                    'id': action_id,
                    'name': tool_name,
                    'stage': stage,
                }
                if detail:
                    payload['detail'] = detail
                if elapsed_ms > 0:
                    payload['duration_ms'] = elapsed_ms
                if error_msg:
                    payload['error'] = error_msg
                ws_server.send_event(payload)
            except Exception:
                pass

        from tool_policy import check_tool
        denied = check_tool(tool_name)
        if denied:
            guidance = _infer_panel_guidance_from_failure(tool_name, denied)
            if guidance:
                _notify_open_settings_panel(**guidance)
            progress('failed', _sanitize_action_error(denied), 0)
            return denied

        dedup_key = ""
        inflight_entry: Optional[tuple[threading.Event, list[Any]]] = None
        is_owner = False
        if tool_name in _DEDUP_ACTION_TOOLS:
            dedup_key = _canonical_tool_signature(func, args, kwargs)
            now_mono = time.monotonic()
            wait_entry: Optional[tuple[threading.Event, list[Any]]] = None
            cached_res: Optional[str] = None
            with _TOOL_DEDUP_LOCK:
                stale = [k for k, (ts, _) in _RECENT_TOOL_RESULTS.items() if (now_mono - ts) > _TOOL_DEDUP_WINDOW_SEC]
                for k in stale:
                    _RECENT_TOOL_RESULTS.pop(k, None)
                hit = _RECENT_TOOL_RESULTS.get(dedup_key)
                if hit and (now_mono - hit[0]) <= _TOOL_DEDUP_WINDOW_SEC:
                    cached_res = hit[1]
                elif dedup_key in _INFLIGHT_TOOL_EVENTS:
                    wait_entry = _INFLIGHT_TOOL_EVENTS[dedup_key]
                else:
                    ev = threading.Event()
                    inflight_entry = (ev, [])
                    _INFLIGHT_TOOL_EVENTS[dedup_key] = inflight_entry
                    is_owner = True

            if cached_res is not None:
                logger.info("[dedup] Ignorando repetição imediata de '%s' dentro da janela de %.0fs.", tool_name, _TOOL_DEDUP_WINDOW_SEC)
                return cached_res
            if wait_entry is not None:
                wait_entry[0].wait(timeout=15.0)
                if wait_entry[1]:
                    return wait_entry[1][0]

        outcome = 'finished'
        error_hint = ''
        progress('started')
        fx_resolved = _resolve_tool_effect(tool_name, args, kwargs, default_detail=detail)
        fx_id = f'tool-{action_id[:12]}'
        if fx_resolved is not None:
            _emit_file_action_effect(
                'action.started',
                fx_resolved[0],
                fx_resolved[2],
                action_id=fx_id,
                kind=fx_resolved[0],
                preserve_label=fx_resolved[1],
            )
        if _on_tool_start:
            try:
                _on_tool_start(tool_name)
            except Exception:
                pass
        try:
            result = func(*args, **kwargs)
            result_str = str(result)
            if result_str.lower().startswith(('erro', 'error')):
                outcome = 'failed'
                error_hint = _sanitize_action_error(result)
                guidance = _infer_panel_guidance_from_failure(tool_name, result_str)
                if guidance:
                    _notify_open_settings_panel(**guidance)
            else:
                if tool_name in ('mcp_list_tools', 'mcp_call_tool'):
                    try:
                        parsed = json.loads(result_str)
                        mcp_err = ''
                        if isinstance(parsed, dict):
                            if parsed.get('ok') is False and parsed.get('error'):
                                mcp_err = str(parsed['error'])
                            elif parsed.get('errors') and not parsed.get('tools'):
                                mcp_err = str(parsed['errors'])
                        if mcp_err:
                            guidance = _infer_panel_guidance_from_failure(tool_name, mcp_err)
                            if guidance:
                                _notify_open_settings_panel(**guidance)
                    except Exception:
                        pass
                outcome = 'finished'
            if is_owner and dedup_key:
                with _TOOL_DEDUP_LOCK:
                    if not _is_failed_tool_output(result):
                        _RECENT_TOOL_RESULTS[dedup_key] = (time.monotonic(), result_str)
                    if inflight_entry is not None:
                        inflight_entry[1].append(result)
            return result
        except Exception as exc:
            outcome = 'failed'
            error_hint = _sanitize_action_text(type(exc).__name__, max_len=64)
            guidance = _infer_panel_guidance_from_failure(tool_name, str(exc))
            if guidance:
                _notify_open_settings_panel(**guidance)
            raise
        finally:
            if is_owner and dedup_key:
                with _TOOL_DEDUP_LOCK:
                    _INFLIGHT_TOOL_EVENTS.pop(dedup_key, None)
                    if inflight_entry is not None:
                        inflight_entry[0].set()
            elapsed_ms = max(0, int((time.monotonic() - started_at) * 1000))
            progress(outcome, error_hint, elapsed_ms)
            if fx_resolved is not None:
                _emit_file_action_effect(
                    'action.succeeded' if outcome == 'finished' else 'action.failed',
                    fx_resolved[0],
                    fx_resolved[2],
                    action_id=fx_id,
                    kind=fx_resolved[0],
                    preserve_label=fx_resolved[1],
                )
            if _on_tool_end:
                try:
                    _on_tool_end(tool_name)
                except Exception:
                    pass
    return wrapper


# ── Ferramentas de Mensagens & Interface ─────────────────────────────────────

@_tool_hook
def send_chat_message(message: str) -> str:
    """Envia uma mensagem de texto formatada diretamente para o painel de chat na tela do usuário.
    Use esta ferramenta sempre que usuário pedir: 'me envie isso por texto', 'escreva no chat para eu anotar',
    ou quando quiser exibir listas, mandamentos, códigos ou anotações detalhadas na tela.
    
    Args:
        message: O texto completo a ser exibido no chat na tela do usuário.
    
    Returns:
        Confirmação de que o texto foi injetado na interface do chat.
    """
    if not message or not message.strip():
        return "Erro: Mensagem vazia fornecida para o chat."

    clean_msg = message.strip()
    
    if _on_chat_broadcast:
        try:
            _on_chat_broadcast(clean_msg)
        except Exception as exc:
            return f"Texto registrado, mas houve falha ao enviar para o WebSocket da tela: {exc}"

    try:
        import elo_memory
        elo_memory.record_turn("assistant", f"[Nota no Chat] {clean_msg}")
    except Exception:
        pass

    return f"Sucesso: Mensagem de texto injetada diretamente no chat do painel de usuário ({len(clean_msg)} caracteres)."


# ── Ferramentas de Arquivos e Pastas (Motor de SO Bionic) ────────────────────

@_tool_hook
def get_desktop_path() -> str:
    """Retorna o caminho absoluto da Área de Trabalho (Desktop) de usuário no Windows."""
    return str(DESKTOP_PATH)


@_tool_hook
def list_desktop(subfolder: str = "") -> str:
    """Lista todos os arquivos e pastas presentes na Área de Trabalho de usuário, com tamanhos e tipos.
    
    Args:
        subfolder: Subpasta opcional dentro do Desktop para inspecionar.
    
    Returns:
        Lista detalhada dos arquivos e pastas na Área de Trabalho.
    """
    target = (DESKTOP_PATH / subfolder).resolve() if subfolder else DESKTOP_PATH
    if not target.exists():
        return f"Erro: Caminho na Área de Trabalho não existe: '{target}'"
    return list_directory(str(target), max_depth=1)


@_tool_hook
def create_file(file_path: str, content: str, overwrite: bool = True) -> str:
    """Cria um novo arquivo de texto ou documento no sistema com codificação UTF-8 limpa.
    Cria automaticamente quaisquer pastas intermediárias que não existam.
    
    Args:
        file_path: Caminho do arquivo (ex: 'Desktop/Dez Mandamentos.txt' ou caminho absoluto).
        content: O conteúdo de texto completo a ser gravado no arquivo.
        overwrite: Se True, substitui o arquivo caso já exista (padrão: True).
    
    Returns:
        Relatório de sucesso com o caminho gravado e contagem de linhas e bytes.
    """
    try:
        path = resolve_system_path(file_path)
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "create_file", file_path)
        return f"Erro: {exc}"
    if path.exists() and path.is_file() and not overwrite:
        return f"Aviso: O arquivo '{path}' já existe e overwrite está definido como False."

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        lines_count = len(content.splitlines())
        bytes_count = len(content.encode("utf-8"))

        _emit_file_action_effect("action.succeeded", "create_file", path.name)

        if _on_file_action_hud:
            try:
                ext = path.suffix.lower() or ".txt"
                _on_file_action_hud("create_document", {
                    "filename": path.name,
                    "extension": ext,
                    "path": str(path),
                    "lines": lines_count,
                    "bytes": bytes_count,
                })
            except Exception:
                pass

        return f"Sucesso: Arquivo criado em '{path}' ({lines_count} linhas, {bytes_count} bytes)."
    except Exception as exc:
        _emit_file_action_effect("action.failed", "create_file", file_path)
        return f"Erro ao criar arquivo '{file_path}': {exc}"


@_tool_hook
def write_file(file_path: str, content: str, overwrite: bool = True) -> str:
    """Escreve ou sobrescreve conteúdo em um arquivo no sistema operacional."""
    return create_file(file_path, content, overwrite)


def _markdown_to_document_html(text: str) -> str:
    """Converte markdown simples ou preserva blocos semânticos de HTML para documentos executivos."""
    if not text:
        return "<p></p>"

    if any(tag in text for tag in ("<div", "<section", "<article", "<p>", "<h1", "<h2", "<table")):
        return text

    lines = text.strip().split("\n")
    out = []
    in_list = False
    list_type = "ul"
    in_table = False
    in_code = False
    code_buf = []

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                in_code = False
                code_content = html.escape("\n".join(code_buf))
                out.append(f"<pre><code>{code_content}</code></pre>")
                code_buf = []
            else:
                in_code = True
                code_buf = []
            continue

        if in_code:
            code_buf.append(line)
            continue

        if "|" in stripped and stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(set(c).issubset({"-", ":", " "}) for c in cells):
                continue
            if not in_table:
                in_table = True
                out.append("<table class=\"styled-table\"><thead><tr>")
                for c in cells:
                    out.append(f"<th>{html.escape(c)}</th>")
                out.append("</tr></thead><tbody>")
            else:
                out.append("<tr>")
                for c in cells:
                    out.append(f"<td>{html.escape(c)}</td>")
                out.append("</tr>")
            continue
        elif in_table:
            in_table = False
            out.append("</tbody></table>")

        if stripped.startswith("#### "):
            out.append(f"<h4>{html.escape(stripped[5:])}</h4>")
            continue
        elif stripped.startswith("### "):
            out.append(f"<h3>{html.escape(stripped[4:])}</h3>")
            continue
        elif stripped.startswith("## "):
            out.append(f"<h2>{html.escape(stripped[3:])}</h2>")
            continue
        elif stripped.startswith("# "):
            out.append(f"<h1>{html.escape(stripped[2:])}</h1>")
            continue

        if stripped in ("---", "***", "___"):
            out.append("<hr class=\"doc-divider\" />")
            continue

        if stripped.startswith(">"):
            quote_text = stripped.lstrip(">").strip()
            out.append(f"<blockquote>{html.escape(quote_text)}</blockquote>")
            continue

        if stripped.startswith(("- ", "* ", "• ")):
            if not in_list or list_type != "ul":
                if in_list:
                    out.append(f"</{list_type}>")
                in_list = True
                list_type = "ul"
                out.append("<ul>")
            item_text = stripped[2:].strip()
            item_text = html.escape(item_text)
            item_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', item_text)
            item_text = re.sub(r'`(.+?)`', r'<code>\1</code>', item_text)
            out.append(f"<li>{item_text}</li>")
            continue
        elif re.match(r'^\d+\.\s', stripped):
            if not in_list or list_type != "ol":
                if in_list:
                    out.append(f"</{list_type}>")
                in_list = True
                list_type = "ol"
                out.append("<ol>")
            item_text = re.sub(r'^\d+\.\s', '', stripped).strip()
            item_text = html.escape(item_text)
            item_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', item_text)
            item_text = re.sub(r'`(.+?)`', r'<code>\1</code>', item_text)
            out.append(f"<li>{item_text}</li>")
            continue
        else:
            if in_list:
                in_list = False
                out.append(f"</{list_type}>")

        if not stripped:
            continue

        p_text = html.escape(stripped)
        p_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', p_text)
        p_text = re.sub(r'\*(.+?)\*', r'<em>\1</em>', p_text)
        p_text = re.sub(r'`(.+?)`', r'<code>\1</code>', p_text)
        out.append(f"<p>{p_text}</p>")

    if in_list:
        out.append(f"</{list_type}>")
    if in_table:
        out.append("</tbody></table>")

    return "\n".join(out)


def _build_professional_docx(
    docx_path: Path,
    title: str,
    content: str,
    author: str,
    recipient: str,
    location: str,
    data_formatada: str,
    theme: str = "executive",
) -> None:
    """Gera documento Word (.docx) profissional via python-docx (empacotado no instalador, sem dependências externas)."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Cm, Pt, RGBColor

    palette_map = {
        "executive": (RGBColor(15, 23, 42), RGBColor(180, 83, 9), "0F172A", "FEF3C7"),
        "modern": (RGBColor(15, 23, 42), RGBColor(2, 132, 199), "0369A1", "E0F2FE"),
        "minimalist": (RGBColor(17, 24, 39), RGBColor(55, 65, 81), "1F2937", "F3F4F6"),
        "dark": (RGBColor(15, 23, 42), RGBColor(124, 58, 237), "3B0764", "F3E8FF"),
    }
    primary_rgb, accent_rgb, tbl_hdr_hex, callout_hex = palette_map.get(
        (theme or "executive").lower().strip(),
        palette_map["executive"],
    )

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.4)
        section.right_margin = Cm(2.4)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)
    normal_style.paragraph_format.space_after = Pt(6)
    normal_style.paragraph_format.line_spacing = 1.22

    # Cabeçalho institucional
    eyebrow = doc.add_paragraph()
    eyebrow.paragraph_format.space_after = Pt(2)
    run_eye = eyebrow.add_run(f"DOCUMENTO OFICIAL  •  {author.upper()}")
    run_eye.bold = True
    run_eye.font.size = Pt(8.5)
    run_eye.font.color.rgb = accent_rgb

    h_title = doc.add_paragraph()
    h_title.paragraph_format.space_before = Pt(0)
    h_title.paragraph_format.space_after = Pt(4)
    r_title = h_title.add_run(title)
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = primary_rgb

    meta_p = doc.add_paragraph()
    meta_p.paragraph_format.space_after = Pt(10)
    r_meta = meta_p.add_run(f"Preparado para: {recipient}   |   {data_formatada}   |   {location}")
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = RGBColor(100, 116, 139)

    # Linha divisória elegante sob o cabeçalho
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="6" w:color="{tbl_hdr_hex}"/></w:pBdr>')
    meta_p._p.get_or_add_pPr().append(pBdr)

    def _add_inline_runs(paragraph, raw_text: str, base_color=None) -> None:
        # Suporta **negrito**, *itálico* e `código`
        tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", raw_text)
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
                r = paragraph.add_run(tok[2:-2])
                r.bold = True
            elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
                r = paragraph.add_run(tok[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt(10)
            elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
                r = paragraph.add_run(tok[1:-1])
                r.italic = True
            else:
                r = paragraph.add_run(tok)
            if base_color is not None:
                r.font.color.rgb = base_color

    def _shade_cell(cell, hex_color: str) -> None:
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
        cell._tc.get_or_add_tcPr().append(shd)

    def _flush_table(rows_raw: list[list[str]]) -> None:
        if not rows_raw:
            return
        num_cols = max(len(r) for r in rows_raw)
        tbl = doc.add_table(rows=len(rows_raw), cols=num_cols)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        for r_idx, row_vals in enumerate(rows_raw):
            row_cells = tbl.rows[r_idx].cells
            for c_idx in range(num_cols):
                val = row_vals[c_idx].strip() if c_idx < len(row_vals) else ""
                cell = row_cells[c_idx]
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)
                if r_idx == 0:
                    _shade_cell(cell, tbl_hdr_hex)
                    r = p.add_run(re.sub(r"\*\*|\*|`|__", "", val))
                    r.bold = True
                    r.font.size = Pt(10)
                    r.font.color.rgb = RGBColor(255, 255, 255)
                else:
                    if r_idx % 2 == 0:
                        _shade_cell(cell, "F8FAFC")
                    _add_inline_runs(p, val)
                    for run in p.runs:
                        run.font.size = Pt(10)
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    # Normaliza caso o modelo tenha enviado HTML em vez de Markdown
    text_src = content.strip()
    if re.search(r"<(h[1-3]|p|ul|ol|li|table|tr|div|br)\b", text_src, re.IGNORECASE):
        text_src = re.sub(r"<br\s*/?>", "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h1)[^>]*>", lambda m: "\n# " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h2)[^>]*>", lambda m: "\n## " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h3)[^>]*>", lambda m: "\n### " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"<li[^>]*>", "\n- ", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</(p|div|li|tr)>", "\n", text_src, flags=re.IGNORECASE)
        text_src = html.unescape(re.sub(r"<[^>]+>", "", text_src))

    lines = text_src.splitlines()
    table_buf: list[list[str]] = []

    for raw_line in lines:
        line = raw_line.strip()
        # Detecção de tabela Markdown (| col1 | col2 |)
        if line.startswith("|") and line.endswith("|") and line.count("|") >= 2:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells if c):
                continue
            table_buf.append(cells)
            continue
        elif table_buf:
            _flush_table(table_buf)
            table_buf = []

        if not line:
            continue
        if re.match(r"^[-_*]{3,}$", line):
            hr = doc.add_paragraph()
            hr.paragraph_format.space_before = Pt(4)
            hr.paragraph_format.space_after = Pt(6)
            hr._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="4" w:color="CBD5E1"/></w:pBdr>')
            )
            continue
        if line.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[4:].strip()))
            r.bold = True
            r.font.size = Pt(12.5)
            r.font.color.rgb = primary_rgb
        elif line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[3:].strip()))
            r.bold = True
            r.font.size = Pt(14.5)
            r.font.color.rgb = accent_rgb
        elif line.startswith("# "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(16)
            p.paragraph_format.space_after = Pt(5)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[2:].strip()))
            r.bold = True
            r.font.size = Pt(16.5)
            r.font.color.rgb = primary_rgb
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="3" w:color="E2E8F0"/></w:pBdr>')
            )
        elif line.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.7)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:shd {nsdecls("w")} w:fill="{callout_hex}"/>')
            )
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:left w:val="single" w:sz="18" w:space="8" w:color="{tbl_hdr_hex}"/></w:pBdr>')
            )
            _add_inline_runs(p, line[2:].strip(), base_color=primary_rgb)
        elif re.match(r"^[-*•]\s+", line):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            _add_inline_runs(p, re.sub(r"^[-*•]\s+", "", line))
        elif re.match(r"^\d+[.)]\s+", line):
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(3)
            _add_inline_runs(p, re.sub(r"^\d+[.)]\s+", "", line))
        else:
            p = doc.add_paragraph()
            _add_inline_runs(p, line)

    if table_buf:
        _flush_table(table_buf)

    # Rodapé institucional em todas as páginas
    footer = doc.sections[0].footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rf = fp.add_run(f"Gerado localmente por {author}  •  {recipient}  •  {location}")
    rf.font.size = Pt(8.5)
    rf.font.color.rgb = RGBColor(148, 163, 184)

    doc.save(str(docx_path))


@_tool_hook
def create_document(
    title: str,
    content: str,
    format: str = "html",
    file_name: str = "",
    theme: str = "executive",
    open_after: bool = True,
) -> str:
    """Cria documentos profissionais e bem estruturados em HTML, PDF (via HTML) e/ou Word (.docx) no computador do usuário, sem depender de instalações externas.

    Args:
        title: Título principal do documento (ex: 'Relatório Executivo', 'Proposta Comercial', 'Contrato').
        content: Conteúdo do documento em Markdown (títulos #, ##, ###, listas, **negrito**, citações >, tabelas | ... |) ou HTML.
        format: Formato de saída: 'pdf' (PDF vetorial via HTML), 'docx' (documento Microsoft Word nativo), 'html' (página pronta para impressão), 'both' (HTML + PDF) ou 'all' (HTML + PDF + Word .docx).
        file_name: Nome do arquivo opcional (ex: 'proposta.pdf' ou 'contrato.docx'). Se omitido, é gerado a partir do título.
        theme: Tema visual do documento ('executive', 'modern', 'minimalist', 'dark').
        open_after: Se True, abre o documento gerado imediatamente para conferência do usuário (padrão: True).

    Returns:
        Relatório detalhado dos arquivos gerados, caminhos gravados e status de abertura.
    """
    if not title or not title.strip():
        return "Erro: O título do documento é obrigatório."
    if not content or not content.strip():
        return "Erro: O conteúdo do documento não pode ser vazio."

    clean_title = title.strip()
    clean_format = (format or "html").lower().strip()
    if clean_format in ("word", "doc", ".docx"):
        clean_format = "docx"
    elif clean_format == ".pdf":
        clean_format = "pdf"
    if clean_format not in ("html", "pdf", "docx", "both", "all"):
        clean_format = "html"

    # Define nome de arquivo seguro
    if file_name and file_name.strip():
        raw_name = Path(file_name.strip()).stem
    else:
        raw_name = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ_-]+', '_', clean_title.lower()).strip('_')
        if not raw_name:
            raw_name = f"documento_{int(time.time())}"

    # Pasta de destino canônica: Desktop\\Documentos_Elo (respeitando allowed_paths quando configurado)
    doc_fx_id = uuid.uuid4().hex[:12]
    preview_ext = "docx" if clean_format == "docx" else ("pdf" if clean_format in ("pdf", "both", "all") else "html")
    try:
        docs_dir = authorize_path(DESKTOP_PATH / "Documentos_Elo")
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "create_document", f"{raw_name}.{preview_ext}", action_id=doc_fx_id, kind=preview_ext)
        return f"Erro: {exc}"
    docs_dir.mkdir(parents=True, exist_ok=True)

    html_path = docs_dir / f"{raw_name}.html"
    pdf_path = docs_dir / f"{raw_name}.pdf"
    docx_path = docs_dir / f"{raw_name}.docx"
    _emit_file_action_effect(
        "action.started",
        "create_document",
        docx_path.name if preview_ext == "docx" else (pdf_path.name if preview_ext == "pdf" else html_path.name),
        action_id=doc_fx_id,
        kind=preview_ext,
    )

    # Metadados dinâmicos das Configurações (escapados para HTML)
    doc_author = "ULTRON"
    doc_recipient = "Usuário"
    doc_location = "Brasil"
    try:
        import elo_config
        cfg = elo_config.get_config(mask_secrets=True)
        persona = "elo"
        try:
            import elo_memory
            persona = elo_memory.current_persona()
        except Exception:
            persona = "elo"
        doc_author = (cfg.get("maya_name") if persona == "maya" else cfg.get("agent_name")) or doc_author
        doc_recipient = cfg.get("user_name") or doc_recipient
        loc = cfg.get("location") if isinstance(cfg.get("location"), dict) else {}
        city = str(loc.get("city") or "").strip()
        state = str(loc.get("state") or "").strip()
        if city and state:
            doc_location = f"{city} - {state}"
        elif city or state:
            doc_location = city or state
    except Exception:
        pass
    safe_author = html.escape(str(doc_author))
    safe_recipient = html.escape(str(doc_recipient))
    safe_location = html.escape(str(doc_location))

    # Data e hora formatadas
    now = datetime.datetime.now()
    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    data_formatada = f"{dias[now.weekday()]}, {now.day} de {meses[now.month - 1]} de {now.year}"

    body_html = _markdown_to_document_html(content)

    html_full = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(clean_title)}</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      background-color: #f8fafc;
      color: #1e293b;
      line-height: 1.65;
      padding: 40px 20px;
    }}
    .doc-container {{
      max-width: 860px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 14px;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.04);
      padding: 56px 64px;
    }}
    .floating-bar {{
      position: fixed;
      top: 24px;
      right: 24px;
      display: flex;
      gap: 10px;
      z-index: 1000;
      background: rgba(15, 23, 42, 0.82);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.15);
      border-radius: 30px;
      padding: 6px 14px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.25);
    }}
    .btn-action {{
      background: #d97706;
      color: #ffffff;
      border: none;
      padding: 8px 16px;
      border-radius: 20px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 6px;
      transition: all 0.2s ease;
      font-family: inherit;
    }}
    .btn-action:hover {{
      background: #b45309;
      transform: translateY(-1px);
    }}
    .doc-header {{ border-bottom: 2px solid #f1f5f9; padding-bottom: 24px; margin-bottom: 36px; }}
    .doc-badge {{
      display: inline-block;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      color: #b45309;
      background: #fef3c7;
      border: 1px solid #fde68a;
      padding: 4px 10px;
      border-radius: 6px;
      margin-bottom: 14px;
    }}
    .doc-title {{ font-size: 28px; font-weight: 800; color: #0f172a; line-height: 1.25; margin-bottom: 14px; }}
    .doc-meta {{ display: flex; flex-wrap: wrap; gap: 18px; font-size: 13px; color: #64748b; }}
    .doc-meta span strong {{ color: #334155; }}
    h1 {{ font-size: 24px; font-weight: 700; color: #0f172a; margin: 32px 0 16px; }}
    h2 {{ font-size: 20px; font-weight: 700; color: #1e293b; margin: 28px 0 14px; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; }}
    h3 {{ font-size: 17px; font-weight: 600; color: #334155; margin: 22px 0 10px; }}
    h4 {{ font-size: 15px; font-weight: 600; color: #475569; margin: 18px 0 8px; }}
    p {{ margin-bottom: 16px; color: #334155; font-size: 15px; }}
    ul, ol {{ margin: 14px 0 18px 24px; color: #334155; font-size: 15px; }}
    li {{ margin-bottom: 6px; }}
    blockquote {{
      border-left: 4px solid #d97706;
      background: #fffbeb;
      padding: 14px 20px;
      border-radius: 0 8px 8px 0;
      font-style: italic;
      color: #92400e;
      margin: 22px 0;
    }}
    table.styled-table {{
      width: 100%;
      border-collapse: collapse;
      margin: 24px 0;
      border-radius: 8px;
      overflow: hidden;
      border: 1px solid #e2e8f0;
      font-size: 14px;
    }}
    table.styled-table th {{
      background: #0f172a;
      color: #ffffff;
      font-weight: 600;
      padding: 12px 16px;
      text-align: left;
    }}
    table.styled-table td {{
      padding: 12px 16px;
      border-bottom: 1px solid #f1f5f9;
      color: #334155;
    }}
    table.styled-table tr:nth-child(even) {{ background: #f8fafc; }}
    pre {{
      background: #0f172a;
      color: #e2e8f0;
      padding: 16px 20px;
      border-radius: 8px;
      overflow-x: auto;
      font-family: Consolas, Monaco, monospace;
      font-size: 13.5px;
      margin: 20px 0;
    }}
    code {{
      background: #f1f5f9;
      color: #b45309;
      padding: 2px 6px;
      border-radius: 4px;
      font-family: Consolas, Monaco, monospace;
      font-size: 0.9em;
    }}
    pre code {{ background: transparent; color: inherit; padding: 0; }}
    hr.doc-divider {{ border: none; border-top: 1px solid #e2e8f0; margin: 32px 0; }}
    .doc-footer {{
      margin-top: 48px;
      padding-top: 24px;
      border-top: 1px solid #e2e8f0;
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      font-size: 12px;
      color: #64748b;
    }}
    .doc-signature-line {{
      width: 220px;
      border-top: 1px solid #94a3b8;
      margin-top: 40px;
      padding-top: 6px;
      font-weight: 600;
      color: #1e293b;
    }}
    @media print {{
      @page {{ margin: 14mm; size: A4; }}
      body {{ background: #ffffff !important; padding: 0 !important; color: #000000 !important; }}
      .no-print {{ display: none !important; }}
      .doc-container {{ box-shadow: none !important; border: none !important; padding: 0 !important; max-width: 100% !important; }}
      h1, h2, h3, tr, blockquote {{ page-break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="floating-bar no-print">
    <button onclick="window.print()" class="btn-action" title="Imprimir documento ou salvar em PDF">
      🖨️ Imprimir / Salvar PDF
    </button>
  </div>
  <div class="doc-container">
    <header class="doc-header">
      <div class="doc-badge">Documento Gerado • {safe_author}</div>
      <h1 class="doc-title">{html.escape(clean_title)}</h1>
      <div class="doc-meta">
        <span><strong>Data:</strong> {data_formatada}</span>
        <span><strong>Autor:</strong> {safe_author}</span>
        <span><strong>Destinatário:</strong> {safe_recipient}</span>
        <span><strong>Status:</strong> Documento Oficial</span>
      </div>
    </header>
    <main class="doc-body">
      {body_html}
    </main>
    <footer class="doc-footer">
      <div>
        <div class="doc-signature-line">{safe_recipient}</div>
        <span>Documento local • {safe_author}</span>
      </div>
      <div style="text-align: right;">
        <div>Gerado localmente por {safe_author}</div>
        <div>{safe_location}</div>
      </div>
    </footer>
  </div>
</body>
</html>"""

    # 1. Salva HTML (quando pedido html/pdf/both/all)
    html_created = False
    if clean_format in ("html", "pdf", "both", "all"):
        try:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(html_full)
            html_created = True
        except Exception as exc:
            _emit_file_action_effect("action.failed", "create_document", html_path.name, action_id=doc_fx_id, kind=preview_ext)
            return f"Erro ao gravar arquivo HTML '{html_path}': {exc}"

    # 1.5 Se formato for DOCX ou ALL, gera documento Microsoft Word (.docx) nativo via python-docx
    docx_created = False
    docx_err = ""
    if clean_format in ("docx", "all"):
        try:
            _build_professional_docx(
                docx_path=docx_path,
                title=clean_title,
                content=content,
                author=str(doc_author),
                recipient=str(doc_recipient),
                location=str(doc_location),
                data_formatada=data_formatada,
                theme=theme,
            )
            if docx_path.exists() and docx_path.stat().st_size > 0:
                docx_created = True
        except Exception as exc:
            docx_err = str(exc)
            logger.warning("[create_document] Falha ao gerar DOCX: %s", type(exc).__name__)
            if clean_format == "docx":
                _emit_file_action_effect("action.failed", "create_document", docx_path.name, action_id=doc_fx_id, kind="docx")
                return f"Erro ao gerar arquivo Word (.docx) '{docx_path}': {docx_err}"

    pdf_created = False
    # 2. Se formato for PDF, BOTH ou ALL, renderiza PDF via Edge/Chrome headless (com fallback entre navegadores)
    if clean_format in ("pdf", "both", "all"):
        browser_candidates = []
        for exe in (find_edge_executable(), find_chrome_executable()):
            if exe and exe not in browser_candidates:
                browser_candidates.append(exe)
        for browser_exe in browser_candidates:
            headless_profile = None
            try:
                headless_profile = tempfile.mkdtemp(prefix="elo-pdf-prof-")
                cmd = [
                    browser_exe,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-pdf-header-footer",
                    "--allow-file-access-from-files",
                    f"--user-data-dir={headless_profile}",
                    f"--print-to-pdf={pdf_path}",
                    html_path.resolve().as_uri(),
                ]
                subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=18,
                    **_subprocess_no_window_kwargs(),
                )
                if pdf_path.exists() and pdf_path.stat().st_size > 0:
                    pdf_created = True
                    break
            except Exception:
                logger.warning("[create_document] Falha na conversão para PDF; confira a dependência de conversão.")
            finally:
                if headless_profile:
                    shutil.rmtree(headless_profile, ignore_errors=True)

    primary_path = (
        docx_path
        if (clean_format == "docx" and docx_created)
        else (pdf_path if (clean_format in ("pdf", "both", "all") and pdf_created) else (docx_path if docx_created else html_path))
    )
    final_doc_name = primary_path.name
    final_doc_kind = primary_path.suffix.lstrip(".") or "html"
    _emit_file_action_effect("action.succeeded", "create_document", final_doc_name, action_id=doc_fx_id, kind=final_doc_kind)

    # Notifica o HUD de arquivos da interface
    if _on_file_action_hud:
        try:
            _on_file_action_hud("create_document", {
                "filename": primary_path.name,
                "extension": primary_path.suffix,
                "path": str(primary_path),
                "lines": len(content.splitlines()),
                "bytes": primary_path.stat().st_size if primary_path.exists() else 0,
            })
        except Exception:
            pass

    # Abre para o usuário se solicitado
    opened_file = None
    if open_after:
        global _LAST_LOCAL_MEDIA_PATH
        target_to_open = primary_path
        _LAST_LOCAL_MEDIA_PATH = target_to_open
        ok, msg = launch_file_on_windows(target_to_open)
        if ok:
            opened_file = str(target_to_open)

    res_lines = [
        "=== DOCUMENTO CRIADO COM SUCESSO ===",
        f"• Título: {clean_title}",
        f"• Formato Solicitado: {clean_format.upper()}",
    ]
    if html_created:
        res_lines.append(f"• Arquivo HTML: {html_path}")
    if docx_created:
        res_lines.append(f"• Arquivo Word (.docx): {docx_path} ({docx_path.stat().st_size} bytes)")
    if pdf_created:
        res_lines.append(f"• Arquivo PDF: {pdf_path} ({pdf_path.stat().st_size} bytes)")
    elif clean_format in ("pdf", "both", "all"):
        res_lines.append("• Aviso: O PDF direto não pôde ser compilado no momento, mas o HTML possui botão integrado 'Imprimir / Salvar PDF'.")

    if opened_file:
        res_lines.append("• Visualização: Aberto automaticamente na tela do usuário para conferência.")

    return "\n".join(res_lines)


@_tool_hook
def create_presentation(
    title: str, slides_json: str, slide_count: int, file_name: str = "", open_after: bool = True,
) -> str:
    """Cria um PowerPoint .pptx editável quando o usuário pede slides ou uma apresentação PowerPoint.

    Args:
        title: Título geral da apresentação.
        slides_json: Lista JSON de objetos com title, bullets (1 a 6 tópicos curtos) e notes opcional.
        slide_count: Número exato de slides, incluindo a capa se solicitada, de 1 a 30.
        file_name: Nome opcional do arquivo .pptx, sem diretórios.
        open_after: Se verdadeiro, tenta abrir o arquivo no aplicativo padrão após gerar.
    """
    from elo_presentation import parse_outline, write_presentation

    try:
        clean_title, outline = parse_outline(title, slides_json, slide_count)
        stem = Path(file_name.strip()).stem if file_name.strip() else clean_title.lower()
        stem = re.sub(r'[^\w-]+', '_', stem).strip('_')[:80] or 'apresentacao'
        directory = authorize_path(DESKTOP_PATH / "Documentos_Elo")
        path = authorize_path(directory / f"{stem}.pptx")
        directory.mkdir(parents=True, exist_ok=True)
        write_presentation(path, clean_title, outline)
    except FileExistsError:
        return "Erro: já existe uma apresentação com este nome. Escolha outro nome."
    except (ValueError, PermissionError) as exc:
        return f"Erro: {exc}"
    except ImportError:
        return "Erro: a dependência de PowerPoint está ausente. Atualize as dependências do aplicativo."
    except OSError as exc:
        logger.warning("[create_presentation] Falha na gravação: %s", type(exc).__name__)
        return "Erro: não foi possível gravar ou validar o arquivo PowerPoint."

    if _on_file_action_hud:
        try:
            _on_file_action_hud("create_document", {
                "filename": path.name, "extension": ".pptx", "path": str(path),
                "lines": slide_count, "bytes": path.stat().st_size,
            })
        except Exception:
            pass
    result = f"Apresentação PowerPoint criada com {slide_count} slide(s): {path}"
    if open_after:
        opened, _ = launch_file_on_windows(path)
        if not opened:
            result += "\nO arquivo foi salvo. Abra-o no PowerPoint ou em outro aplicativo compatível."
    return result


@_tool_hook
def summarize_youtube_video(url: str) -> str:
    """Resume um vídeo do YouTube usando apenas legendas públicas disponíveis.

    Args:
        url: Link HTTPS completo do vídeo, Short ou transmissão gravada do YouTube.
    """
    from elo_youtube import CaptionsUnavailable, SummaryUnavailable, fetch_captions, summarize_captions, video_id

    try:
        identifier = video_id(url)
        captions, language, truncated = fetch_captions(identifier)
        summary = summarize_captions(captions)
    except (ValueError, CaptionsUnavailable, SummaryUnavailable) as exc:
        return f"Erro: {exc}"
    except ImportError:
        return "Erro: leitor de legendas indisponível. Atualize as dependências do aplicativo."

    scope = "Resumo parcial das legendas" if truncated else "Resumo das legendas"
    notice = "\nO texto das legendas ultrapassou o limite de análise." if truncated else ""
    source = f"https://www.youtube.com/watch?v={identifier}"
    return f"{scope} ({language})\n\n{summary}\n\nFonte: {source}{notice}"


@_tool_hook
def trim_video_clip(source_path: str, start: str, end: str, output_name: str = "") -> str:
    """Recorta um trecho de um arquivo de vídeo local e salva um novo MP4 ao lado do original.

    Args:
        source_path: Caminho completo do vídeo local que o usuário quer cortar.
        start: Início do trecho em segundos ou HH:MM:SS, com milissegundos opcionais.
        end: Fim do trecho em segundos ou HH:MM:SS, com milissegundos opcionais.
        output_name: Nome opcional do novo MP4, sem pastas. O padrão acrescenta _corte.
    """
    from elo_video_editor import clip_filename, parse_timestamp, trim_clip

    try:
        source = authorize_path(source_path.strip().strip('"'))
        if not source.is_file():
            return "Erro: o arquivo de vídeo não foi encontrado."
        start_seconds, end_seconds = parse_timestamp(start), parse_timestamp(end)
        output = authorize_path(source.parent / clip_filename(source, output_name))
        if output.exists():
            return "Erro: já existe um arquivo com esse nome. Escolha outro nome para o corte."
        duration = trim_clip(source, output, start_seconds, end_seconds)
    except FileExistsError:
        return "Erro: já existe um arquivo com esse nome. Escolha outro nome para o corte."
    except (PermissionError, ValueError) as exc:
        return f"Erro: {exc}"
    except (ImportError, RuntimeError):
        return "Erro: FFmpeg indisponível. Atualize as dependências do aplicativo."
    except subprocess.TimeoutExpired:
        return "Erro: o corte excedeu o tempo de processamento. Tente um trecho mais curto."
    except (OSError, subprocess.CalledProcessError):
        return "Erro: não foi possível processar ou salvar o corte de vídeo."

    return f"Corte de vídeo salvo ({duration:.2f} s): {output}"


def _is_protected_directory(target: Path) -> bool:
    """Impede exclusão ou movimentação acidental de pastas-raiz do sistema ou diretórios base do usuário."""
    try:
        res = target.resolve()
    except Exception:
        return True
    if res == res.parent:
        return True

    protected = {
        DESKTOP_PATH.resolve(),
        USER_HOME.resolve(),
        _get_user_folder_root("downloads").resolve(),
        _get_user_folder_root("documents").resolve(),
        _get_user_folder_root("pictures").resolve(),
        _get_user_folder_root("music").resolve(),
        _get_user_folder_root("videos").resolve(),
        (USER_HOME / "Desktop").resolve(),
        (USER_HOME / "Downloads").resolve(),
        (USER_HOME / "Documents").resolve(),
        (USER_HOME / "Documentos").resolve(),
        (USER_HOME / "Pictures").resolve(),
        (USER_HOME / "Imagens").resolve(),
        (USER_HOME / "Videos").resolve(),
        (USER_HOME / "Vídeos").resolve(),
        (USER_HOME / "Music").resolve(),
        (USER_HOME / "Músicas").resolve(),
        (USER_HOME / "OneDrive").resolve(),
        (USER_HOME / "OneDrive" / "Desktop").resolve(),
        (USER_HOME / "OneDrive" / "Área de Trabalho").resolve(),
        (USER_HOME / "OneDrive" / "Documents").resolve(),
        (USER_HOME / "OneDrive" / "Documentos").resolve(),
        (USER_HOME / "OneDrive" / "Pictures").resolve(),
        (USER_HOME / "OneDrive" / "Imagens").resolve(),
    }
    if sys.platform == "win32":
        for sys_dir in (
            os.environ.get("WINDIR", r"C:\Windows"),
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("PROGRAMDATA", r"C:\ProgramData"),
            r"C:\Users",
        ):
            if sys_dir:
                try:
                    protected.add(Path(sys_dir).resolve())
                except Exception:
                    pass
    return res in protected


def _paths_refer_to_same_entry(a: Path, b: Path) -> bool:
    """Verifica com segurança (inclusive em sistema de arquivos case-insensitive do Windows) se dois caminhos apontam para o mesmo item."""
    try:
        if a.exists() and b.exists():
            return os.path.samefile(a, b)
    except Exception:
        pass
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except Exception:
        return False


def _is_same_or_descendant(candidate: Path, ancestor: Path) -> bool:
    """Retorna True se candidate for igual a ancestor ou estiver dentro de ancestor."""
    try:
        cand_norm = Path(os.path.normcase(str(candidate.resolve())))
        anc_norm = Path(os.path.normcase(str(ancestor.resolve())))
        return cand_norm == anc_norm or cand_norm.is_relative_to(anc_norm)
    except Exception:
        return False


@_tool_hook
def create_folder(folder_path: str) -> str:
    """Cria uma nova pasta ou diretório no sistema.
    
    Args:
        folder_path: Caminho da pasta a criar (ex: 'Desktop/Projetos' ou caminho absoluto).
    
    Returns:
        Confirmação da criação da pasta.
    """
    try:
        path = resolve_system_path(folder_path)
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "create_folder", folder_path, is_folder=True)
        return f"Erro: {exc}"
    try:
        if path.exists():
            if path.is_dir():
                return f"A pasta '{path}' já existe."
            _emit_file_action_effect("action.failed", "create_folder", path.name, is_folder=True)
            return f"Erro: '{path}' já existe como um arquivo, não como diretório."

        path.mkdir(parents=True, exist_ok=True)
        _emit_file_action_effect("action.succeeded", "create_folder", path.name, is_folder=True)

        if _on_file_action_hud:
            try:
                _on_file_action_hud("create_folder", {
                    "foldername": path.name,
                    "path": str(path),
                })
            except Exception:
                pass

        return f"Sucesso: Pasta criada em '{path}'."
    except Exception as exc:
        _emit_file_action_effect("action.failed", "create_folder", folder_path, is_folder=True)
        return f"Erro ao criar pasta '{folder_path}': {exc}"


@_tool_hook
def move_or_rename(source_path: str, destination_path: str, overwrite: bool = True) -> str:
    """Move ou renomeia um arquivo ou pasta no sistema (ideal para organizar a Área de Trabalho e pastas do usuário).
    
    Args:
        source_path: Caminho do item de origem (arquivo ou pasta).
        destination_path: Caminho de destino ou novo nome.
        overwrite: Se True e o destino for um arquivo existente, substitui-o.
    
    Returns:
        Confirmação da movimentação ou renomeação.
    """
    try:
        src = resolve_system_path(source_path)
        dst = resolve_system_path(destination_path)
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "move", source_path)
        return f"Erro: {exc}"

    if not src.exists():
        _emit_file_action_effect("action.failed", "move", src.name)
        return f"Erro: Origem não encontrada: '{src}'"

    if _is_protected_directory(src):
        _emit_file_action_effect("action.failed", "move", src.name, is_folder=True)
        return f"Erro de segurança: não é permitido mover ou renomear a pasta base do sistema '{src}'."

    try:
        src_is_dir = src.is_dir()

        # Proteção contra auto-destruição: origem e destino são exatamente o mesmo item (inclui rename só de caixa no Windows)
        if dst.exists() and _paths_refer_to_same_entry(src, dst):
            if src.name == dst.name:
                return f"Aviso: Origem e destino apontam para o mesmo item '{src}'. Nenhuma alteração foi feita."
            src.rename(dst)
            _emit_file_action_effect("action.succeeded", "rename", dst.name, old_name=src.name, is_folder=src_is_dir)
            if _on_file_action_hud:
                try:
                    _on_file_action_hud("organize_folder", {
                        "action": "rename",
                        "item": dst.name,
                        "source": str(src),
                        "destination": str(dst),
                    })
                except Exception:
                    pass
            return f"Sucesso: '{src}' renomeado para '{dst}'."

        if src_is_dir and _is_same_or_descendant(dst, src):
            _emit_file_action_effect("action.failed", "move", src.name, is_folder=True)
            return f"Erro: Não é possível mover a pasta '{src.name}' para dentro dela mesma."

        if dst.exists() and dst.is_dir():
            target_file = dst / src.name
            if target_file.exists():
                if _paths_refer_to_same_entry(src, target_file):
                    return f"Aviso: '{src.name}' já está localizado na pasta '{dst}'. Nenhuma alteração foi feita."
                if not overwrite:
                    _emit_file_action_effect("action.failed", "move", src.name, is_folder=src_is_dir)
                    return f"Erro: O arquivo de destino '{target_file}' já existe."
                if target_file.is_file():
                    target_file.unlink()
                else:
                    shutil.rmtree(target_file)
            shutil.move(str(src), str(dst))
            _emit_file_action_effect("action.succeeded", "move", src.name, is_folder=src_is_dir)

            if _on_file_action_hud:
                try:
                    _on_file_action_hud("organize_folder", {
                        "action": "move",
                        "item": src.name,
                        "source": str(src),
                        "destination": str(dst),
                    })
                except Exception:
                    pass

            return f"Sucesso: '{src.name}' movido para a pasta '{dst}'."

        is_rename = (src.parent.resolve() == dst.parent.resolve()) and (src.name != dst.name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            if not overwrite:
                _emit_file_action_effect("action.failed", "move", dst.name, is_folder=src_is_dir)
                return f"Erro: O destino '{dst}' já existe."
            if dst.is_file():
                dst.unlink()
            else:
                shutil.rmtree(dst)

        shutil.move(str(src), str(dst))
        if is_rename:
            _emit_file_action_effect("action.succeeded", "rename", dst.name, old_name=src.name, is_folder=src_is_dir)
        else:
            _emit_file_action_effect("action.succeeded", "move", dst.name, is_folder=src_is_dir)

        if _on_file_action_hud:
            try:
                _on_file_action_hud("organize_folder", {
                    "action": "rename" if is_rename else "move_rename",
                    "item": dst.name if is_rename else src.name,
                    "source": str(src),
                    "destination": str(dst),
                })
            except Exception:
                pass

        return f"Sucesso: '{src}' movido/renomeado para '{dst}'."
    except Exception as exc:
        _emit_file_action_effect("action.failed", "move", destination_path or source_path)
        return f"Erro ao mover/renomear de '{source_path}' para '{destination_path}': {exc}"


@_tool_hook
def copy_file_or_folder(source_path: str, destination_path: str) -> str:
    """Copia um arquivo ou pasta para um novo local no sistema.
    
    Args:
        source_path: Caminho do item de origem.
        destination_path: Caminho de destino.
    
    Returns:
        Confirmação da cópia.
    """
    try:
        src = resolve_system_path(source_path)
        dst = resolve_system_path(destination_path)
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "copy", source_path)
        return f"Erro: {exc}"

    if not src.exists():
        _emit_file_action_effect("action.failed", "copy", src.name)
        return f"Erro: Origem não encontrada: '{src}'"

    try:
        src_is_dir = src.is_dir()
        if dst.exists() and _paths_refer_to_same_entry(src, dst):
            _emit_file_action_effect("action.failed", "copy", src.name, is_folder=src_is_dir)
            return f"Erro: Origem e destino apontam para o mesmo item '{src}'. Informe um nome ou pasta diferente para copiar."

        if src_is_dir:
            if _is_same_or_descendant(dst, src):
                _emit_file_action_effect("action.failed", "copy", src.name, is_folder=True)
                return f"Erro: Não é possível copiar a pasta '{src.name}' para dentro dela mesma."
            if dst.exists():
                dst = dst / src.name
            if _is_same_or_descendant(dst, src):
                _emit_file_action_effect("action.failed", "copy", src.name, is_folder=True)
                return f"Erro: Não é possível copiar a pasta '{src.name}' para dentro dela mesma."
            shutil.copytree(str(src), str(dst))
            _emit_file_action_effect("action.succeeded", "copy", src.name, is_folder=True)
            return f"Sucesso: Pasta '{src.name}' copiada para '{dst}'."
        else:
            if dst.exists() and dst.is_dir():
                dst = dst / src.name
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and _paths_refer_to_same_entry(src, dst):
                _emit_file_action_effect("action.failed", "copy", src.name, is_folder=False)
                return f"Erro: Origem e destino apontam para o mesmo arquivo '{src}'."
            shutil.copy2(str(src), str(dst))
            _emit_file_action_effect("action.succeeded", "copy", src.name, is_folder=False)
            return f"Sucesso: Arquivo '{src.name}' copiado para '{dst}'."
    except Exception as exc:
        _emit_file_action_effect("action.failed", "copy", source_path)
        return f"Erro ao copiar de '{source_path}' para '{destination_path}': {exc}"


@_tool_hook
def delete_file_or_folder(path: str) -> str:
    """Exclui um arquivo ou pasta do sistema de forma controlada.
    
    Args:
        path: Caminho do arquivo ou pasta a ser excluído.
    
    Returns:
        Confirmação da exclusão.
    """
    try:
        target = resolve_system_path(path)
    except PermissionError as exc:
        _emit_file_action_effect("action.failed", "delete", path)
        return f"Erro: {exc}"
    if _is_protected_directory(target):
        _emit_file_action_effect("action.failed", "delete", target.name, is_folder=True)
        return f"Erro de segurança: não é permitido excluir a pasta base do sistema '{target}'."
    if not target.exists():
        return f"Aviso: O item '{target}' não existe."

    try:
        is_folder = target.is_dir()
        item_name = target.name
        ext = target.suffix.lower().lstrip(".") if not is_folder else "PASTA"

        if is_folder:
            shutil.rmtree(target)
            msg = f"Sucesso: Pasta '{target}' e todo seu conteúdo foram excluídos."
        else:
            target.unlink()
            msg = f"Sucesso: Arquivo '{target}' excluído."

        _emit_file_action_effect("action.succeeded", "delete", item_name, is_folder=is_folder)

        if _on_file_action_hud:
            try:
                _on_file_action_hud("delete_item", {
                    "item_name": item_name,
                    "is_folder": is_folder,
                    "extension": ext.upper() if ext else "DEL",
                    "path": str(target),
                })
            except Exception:
                pass

        return msg
    except Exception as exc:
        _emit_file_action_effect("action.failed", "delete", path)
        return f"Erro ao excluir '{path}': {exc}"


@_tool_hook
def delete_file(file_path: str) -> str:
    """Exclui um arquivo do sistema operacional."""
    return delete_file_or_folder(file_path)


def _extract_pdf_lines(pdf_path: Path) -> tuple[list[str], int, str]:
    """Extrai texto estruturado de PDF com PyMuPDF (fitz) ou pypdf."""
    raw_pdf = pdf_path.read_bytes()
    text_chunks: list[str] = []
    total_pages = 0
    engine_used = "pymupdf"

    try:
        try:
            import pymupdf as _fitz
        except ImportError:
            import fitz as _fitz  # type: ignore

        doc = _fitz.open(stream=raw_pdf, filetype="pdf")
        try:
            total_pages = len(doc)
            for idx, page in enumerate(doc):
                txt = (page.get_text("text") or "").strip()
                if txt:
                    text_chunks.append(f"--- [Página {idx + 1} de {total_pages}] ---")
                    text_chunks.extend(txt.splitlines())
                    text_chunks.append("")
        finally:
            doc.close()
    except Exception:
        text_chunks = []

    if not text_chunks:
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(raw_pdf))
            total_pages = len(reader.pages)
            engine_used = "pypdf"
            for idx, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if txt:
                    text_chunks.append(f"--- [Página {idx + 1} de {total_pages}] ---")
                    text_chunks.extend(txt.splitlines())
                    text_chunks.append("")
        except Exception:
            pass

    return text_chunks, total_pages, engine_used


@_tool_hook
def read_file(file_path: str, start_line: int = 1, end_line: int = 250) -> str:
    """Lê o conteúdo completo de qualquer arquivo ou pasta no computador: documentos PDF (.pdf), arquivos Word (.docx, .doc), planilhas Excel (.xlsx, .xlsm, .csv), textos e Markdown (.txt, .md, .rtf), códigos (.py, .json, .html, etc.), imagens (.png, .jpg) e diretórios/pastas.
    
    Args:
        file_path: Caminho relativo, absoluto ou nome do arquivo/pasta a ser lido (ex: 'relatorio.pdf', 'tabela.xlsx', 'Área de Trabalho/documento.docx').
        start_line: Linha inicial para leitura (1-indexed, padrão: 1).
        end_line: Linha final para leitura (1-indexed, padrão: 250).
    
    Returns:
        O texto completo extraído do arquivo no intervalo solicitado, conteúdo da pasta ou mensagem clara de status.
    """
    try:
        path = resolve_system_path(file_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    except Exception:
        path = None

    if path is None or not path.exists():
        found = find_file_in_user_dirs(file_path, include_dirs=True)
        if found and found.exists():
            path = found

    if path is None or not path.exists():
        return f"Erro: Arquivo ou pasta '{file_path}' não encontrado no sistema."

    # 1. Tratamento para Pastas / Diretórios
    if path.is_dir():
        try:
            entries = sorted(list(path.iterdir()), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return f"Erro: Sem permissão para ler o diretório '{path}'."
        except Exception as exc:
            return f"Erro ao acessar diretório '{path}': {exc}"

        total_items = len(entries)
        folders = [e for e in entries if e.is_dir()]
        files = [e for e in entries if e.is_file()]

        lines_dir = [
            f"=== Pasta: '{path.name}' ({total_items} itens: {len(folders)} subpastas, {len(files)} arquivos) ===",
            f"Caminho: {path}\n",
        ]
        for f in folders[:40]:
            lines_dir.append(f"📁 [PASTA] {f.name}")
        for f in files[:80]:
            try:
                sz = f.stat().st_size
                sz_str = f"{round(sz / 1024, 1)} KB" if sz >= 1024 else f"{sz} bytes"
            except Exception:
                sz_str = ""
            lines_dir.append(f"📄 {f.name} ({sz_str})")
        if total_items > 120:
            lines_dir.append(f"... (+ {total_items - 120} itens adicionais)")
        return "\n".join(lines_dir)

    # 2. Tratamento para Imagens (.png, .jpg, .jpeg, .webp, .bmp, .gif, .ico, .tiff)
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".tiff"}
    if path.suffix.lower() in image_exts:
        try:
            from PIL import Image
            with Image.open(path) as img:
                w, h = img.size
                fmt = (img.format or path.suffix.lstrip(".")).upper()
                file_size_kb = round(path.stat().st_size / 1024, 1)
                try:
                    preview_and_open_local_file(str(path), open_file=False)
                    preview_note = "A miniatura visual foi projetada na tela (HUD holográfico)."
                except Exception:
                    preview_note = ""
                return (
                    f"=== Imagem: '{path.name}' ({fmt} • {w}x{h} px • {file_size_kb} KB) ===\n"
                    f"Caminho: {path}\n"
                    f"{preview_note}\n"
                    f"Para abrir a imagem em tamanho real no visualizador do Windows, peça 'abra a imagem'."
                )
        except Exception as exc:
            return f"Erro ao inspecionar imagem '{path.name}': {exc}"

    # 3. Tratamento para Documentos PDF (.pdf)
    if path.suffix.lower() == ".pdf":
        try:
            pdf_lines, total_pages, engine = _extract_pdf_lines(path)
            file_size_kb = round(path.stat().st_size / 1024, 1)
            if not pdf_lines:
                try:
                    preview_and_open_local_file(str(path), open_file=False)
                except Exception:
                    pass
                return (
                    f"=== Documento PDF: '{path.name}' ({total_pages} páginas • {file_size_kb} KB) ===\n"
                    f"[Aviso: Este PDF não possui texto selecionável ou é composto por páginas escaneadas/imagens. "
                    f"A miniatura da primeira página foi projetada na tela no HUD holográfico.]"
                )
            lines = pdf_lines
            used_enc = f"pdf-text ({engine}, {total_pages} pág)"
        except Exception as exc:
            return f"Erro ao extrair texto do PDF '{path.name}': {exc}"

    # 4. Tratamento para Documentos Office (.docx, .xlsx, .xlsm, .rtf, .doc, .xls)
    elif path.suffix.lower() in {".docx", ".xlsx", ".xlsm", ".rtf", ".doc", ".xls"}:
        try:
            import office_extractor
            if office_extractor.is_office_extension_supported(path.name):
                raw_bytes = path.read_bytes()
                _, extracted = office_extractor.extract_office_attachment(raw_bytes, filename=path.name)
                lines = extracted.splitlines()
                used_enc = "rtf-text" if path.suffix.lower() == ".rtf" else "office-openxml"
            else:
                lines = None
                used_enc = "utf-8"
        except PermissionError:
            return f"Erro: Sem permissão de leitura no arquivo '{path.name}'."
        except Exception as exc:
            lines = None
            used_enc = "utf-8"

    # 5. Tratamento para Arquivos de Texto, Markdown e Código (.txt, .md, .py, .csv, .json, etc.)
    else:
        lines = None
        used_enc = "utf-8"

    # Fallback de decodificação de texto puro
    if lines is None:
        encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
        for enc in encodings:
            try:
                with open(path, "r", encoding=enc) as f:
                    lines = f.readlines()
                used_enc = enc
                break
            except (UnicodeDecodeError, PermissionError):
                continue

    if lines is None:
        return f"Erro: Não foi possível decodificar o arquivo '{path.name}' com as codificações suportadas."

    total_lines = len(lines)
    if total_lines == 0:
        return f"Arquivo '{path.name}' está vazio (0 linhas)."

    start = max(1, start_line)
    end = min(total_lines, max(start, end_line))

    output: List[str] = [f"=== {path.name} (linhas {start} a {end} de {total_lines}, formato: {used_enc}) ==="]
    for idx in range(start - 1, end):
        line_content = lines[idx]
        if hasattr(line_content, "rstrip"):
            line_content = line_content.rstrip()
        output.append(f"{idx + 1:4d} | {line_content}")

    return "\n".join(output)


@_tool_hook
def replace_in_file(file_path: str, target_text: str, replacement_text: str) -> str:
    """Substitui um trecho exato de texto dentro de um arquivo existente.
    
    Args:
        file_path: Caminho do arquivo a ser modificado.
        target_text: O trecho literal de texto a ser localizado e substituído.
        replacement_text: O novo conteúdo que substituirá o trecho localizado.
    
    Returns:
        Relatório da substituição com quantidade de ocorrências alteradas.
    """
    try:
        path = resolve_system_path(file_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    if not path.exists() or not path.is_file():
        return f"Erro: Arquivo '{file_path}' não encontrado para edição."

    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
    content = None
    used_enc = "utf-8"
    for enc in encodings:
        try:
            with open(path, "r", encoding=enc) as f:
                content = f.read()
            used_enc = enc
            break
        except (UnicodeDecodeError, PermissionError):
            continue

    if content is None:
        return f"Erro: Não foi possível abrir '{file_path}' para leitura."

    occurrences = content.count(target_text)
    if occurrences == 0:
        return f"Aviso: O trecho procurado não foi encontrado dentro de '{path.name}'."

    new_content = content.replace(target_text, replacement_text, 1)
    try:
        with open(path, "w", encoding=used_enc, newline="\n") as f:
            f.write(new_content)
        return f"Sucesso: 1 ocorrência substituída com precisão em '{path.name}' (total prévio era {occurrences})."
    except Exception as exc:
        return f"Erro ao salvar alterações em '{file_path}': {exc}"


@_tool_hook
def list_directory(directory_path: str = ".", max_depth: int = 2) -> str:
    """Lista arquivos e subpastas de um diretório com tamanho e tipo.
    
    Args:
        directory_path: Caminho do diretório a inspecionar (padrão: "." - diretório atual).
        max_depth: Profundidade máxima de navegação recursiva (padrão: 2).
    
    Returns:
        Árvore formatada com diretórios e arquivos.
    """
    try:
        root = resolve_system_path(directory_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    if not root.exists():
        return f"Erro: Diretório '{directory_path}' não existe no caminho: {root}"
    if not root.is_dir():
        return f"Erro: '{directory_path}' não é um diretório."

    entries: List[str] = [f"=== Conteúdo de: {root} ==="]
    
    def _walk(current: Path, depth: int, prefix: str = "") -> None:
        if depth > max_depth:
            return
        try:
            items = sorted(list(current.iterdir()), key=lambda x: (not x.is_dir(), x.name.lower()))
        except PermissionError:
            entries.append(f"{prefix}[Acesso negado]")
            return

        for idx, item in enumerate(items):
            is_last = idx == len(items) - 1
            connector = "└── " if is_last else "├── "
            child_prefix = "    " if is_last else "│   "

            if item.is_dir():
                if item.name in {".git", "node_modules", "__pycache__", ".venv", ".venv-gemini"}:
                    entries.append(f"{prefix}{connector}📁 {item.name}/ [conteúdo ocultado]")
                else:
                    entries.append(f"{prefix}{connector}📁 {item.name}/")
                    _walk(item, depth + 1, prefix + child_prefix)
            else:
                try:
                    size = item.stat().st_size
                    if size < 1024:
                        size_str = f"{size} B"
                    elif size < 1024 * 1024:
                        size_str = f"{size / 1024:.1f} KB"
                    else:
                        size_str = f"{size / (1024 * 1024):.1f} MB"
                except Exception:
                    size_str = "? B"
                entries.append(f"{prefix}{connector}📄 {item.name} ({size_str})")

    _walk(root, 1)
    return "\n".join(entries)


# ── Execução de Código e Terminal (Motor de Execução) ────────────────────────

def _resolve_windows_system_exe(relative_under_system32: str, fallback_name: str) -> str:
    """Localiza utilitários nativos do Windows mesmo sem PATH completo."""
    if os.name == "nt":
        sys_root = Path(os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR") or r"C:\Windows")
        cand = sys_root / "System32" / relative_under_system32
        if cand.is_file():
            return str(cand)
    return shutil.which(fallback_name) or fallback_name


def _kill_process_tree(pid: int) -> None:
    """Encerra o processo e todos os filhos herdeiros para não travar pipes no Windows."""
    if not pid:
        return
    if os.name == "nt":
        try:
            taskkill_exe = _resolve_windows_system_exe("taskkill.exe", "taskkill.exe")
            subprocess.run(
                [taskkill_exe, "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                **_subprocess_no_window_kwargs(),
            )
            return
        except Exception:
            pass
    try:
        os.kill(pid, 9)
    except Exception:
        pass


def _run_powershell_impl(command: str, timeout_seconds: int = 60) -> str:
    if not command or not command.strip():
        return "Erro: Comando vazio fornecido."

    try:
        bounded_timeout = max(1, min(int(timeout_seconds or 60), 90))
    except (TypeError, ValueError):
        bounded_timeout = 60

    out_fp = None
    err_fp = None
    proc = None
    try:
        ps_exe = _resolve_windows_system_exe(r"WindowsPowerShell\v1.0\powershell.exe", "powershell.exe")
        out_fp = tempfile.TemporaryFile(mode="w+b")
        err_fp = tempfile.TemporaryFile(mode="w+b")
        proc = subprocess.Popen(
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            stdin=subprocess.DEVNULL,
            stdout=out_fp,
            stderr=err_fp,
            **_subprocess_no_window_kwargs(),
        )
        watchdog_tid = None
        try:
            import elo_process_watchdog
            watchdog_tid = elo_process_watchdog.register_task(
                name=command[:40],
                command=command,
                pid=proc.pid,
                stall_timeout_seconds=bounded_timeout,
            )
        except Exception:
            pass
        try:
            returncode = proc.wait(timeout=bounded_timeout)
        except subprocess.TimeoutExpired:
            if watchdog_tid:
                try:
                    import elo_process_watchdog
                    elo_process_watchdog.mark_task_completed(
                        watchdog_tid,
                        exit_code=-1,
                        final_output=f"Timeout {bounded_timeout}s atingido",
                    )
                except Exception:
                    pass
            _kill_process_tree(proc.pid)
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
            return (
                f"Erro: O comando atingiu o tempo limite de {bounded_timeout}s e foi interrompido. "
                "Evite usar Start-Process -Wait ou aplicativos gráficos bloqueantes no terminal."
            )

        out_fp.seek(0)
        err_fp.seek(0)
        stdout = out_fp.read().decode("utf-8", errors="replace").strip()
        stderr = err_fp.read().decode("utf-8", errors="replace").strip()
        parts: List[str] = []
        if stdout:
            parts.append(stdout)
        if stderr:
            parts.append(f"[stderr]:\n{stderr}")
        if not parts:
            parts.append("Comando executado com sucesso (sem saída de texto).")
        parts.append(f"[Código de retorno: {returncode}]")
        if watchdog_tid:
            try:
                import elo_process_watchdog
                elo_process_watchdog.mark_task_completed(
                    watchdog_tid,
                    exit_code=returncode,
                    final_output=stdout or stderr,
                )
            except Exception:
                pass
        return "\n".join(parts)
    except Exception as exc:
        return f"Erro ao executar comando no sistema: {exc}"
    finally:
        for fp in (out_fp, err_fp):
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass


@_tool_hook
def run_command(command: str, timeout_seconds: int = 60) -> str:
    """Executa um comando no terminal PowerShell do Windows de forma segura.
    Não use para abrir aplicativos gráficos com Start-Process -Wait (prefira open_application) nem para criar PDFs (prefira create_document).
    
    Args:
        command: O comando completo a ser executado (ex: 'dir', 'git status', 'mkdir', 'type').
        timeout_seconds: Tempo limite em segundos antes de cancelar (1 a 90s, padrão: 60).
    
    Returns:
        A saída padrão (stdout) e/ou erros (stderr) com o código de retorno.
    """
    return _run_powershell_impl(command, timeout_seconds)


@_tool_hook
def run_powershell(command: str, timeout_seconds: int = 60) -> str:
    """Alias explícito para executar comandos PowerShell no Windows."""
    return _run_powershell_impl(command, timeout_seconds)


def _find_external_python_executable() -> Optional[str]:
    """Localiza um interpretador Python externo no sistema sem jamais apontar para o executável congelado ULTRON.exe."""
    try:
        current_exe = Path(sys.executable).resolve()
    except Exception:
        current_exe = None

    for name in ("python", "python3", "py"):
        candidate = shutil.which(name)
        if not candidate:
            continue
        if "WindowsApps" in candidate and os.name == "nt":
            try:
                if Path(candidate).stat().st_size == 0:
                    continue
            except Exception:
                continue
        try:
            resolved = Path(candidate).resolve()
        except Exception:
            continue
        if current_exe is not None and resolved == current_exe:
            continue
        if resolved.is_file():
            return str(resolved)
    return None


def _run_python_inprocess(clean_code: str, timeout_seconds: int) -> str:
    """Fallback seguro para executável autônomo quando não há Python externo instalado no PC."""
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    rc_holder = {"code": 0}
    exc_holder: dict[str, str] = {}

    def _exec_worker() -> None:
        acquired = _INPROCESS_PYTHON_LOCK.acquire(timeout=2.0)
        if not acquired:
            rc_holder["code"] = 1
            exc_holder["tb"] = "Outro script Python já está em execução no momento."
            return
        try:
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                try:
                    compiled = compile(clean_code, "<elo_python>", "exec")
                    exec(compiled, {"__name__": "__main__", "__builtins__": __builtins__})
                except SystemExit as sysex:
                    if isinstance(sysex.code, int):
                        rc_holder["code"] = sysex.code
                    elif sysex.code is None:
                        rc_holder["code"] = 0
                    else:
                        rc_holder["code"] = 1
                        print(sysex.code, file=sys.stderr)
                except Exception:
                    import traceback
                    rc_holder["code"] = 1
                    exc_holder["tb"] = traceback.format_exc()
        finally:
            if acquired:
                try:
                    _INPROCESS_PYTHON_LOCK.release()
                except RuntimeError:
                    pass

    t_start = time.perf_counter()
    worker = threading.Thread(target=_exec_worker, daemon=True, name="elo-python-runner")
    worker.start()
    worker.join(timeout=max(1, int(timeout_seconds)))
    if worker.is_alive():
        return f"Erro: O script Python atingiu o tempo limite de {timeout_seconds}s e foi interrompido."

    elapsed = round(time.perf_counter() - t_start, 3)
    stdout = out_buf.getvalue().strip()
    stderr = (err_buf.getvalue() + ("\n" + exc_holder.get("tb", ""))).strip()
    parts: List[str] = []
    if stdout:
        parts.append(f"=== SAÍDA (STDOUT) ===\n{stdout}")
    if stderr:
        parts.append(f"=== ERRO (STDERR) ===\n{stderr}")
    if not parts:
        parts.append("Código Python executado com sucesso (sem saída de texto).")
    parts.append(f"[Status: Código {rc_holder['code']} em {elapsed}s (runtime embarcado)]")
    return "\n\n".join(parts)


@_tool_hook
def run_python_code(code: str, timeout_seconds: int = 60) -> str:
    """Executa código Python no ambiente do sistema com suporte a bibliotecas instaladas e scripts completos.
    Use esta ferramenta quando usuário pedir para:
    - Executar cálculos, scripts matemáticos, processamento de dados ou automações em Python;
    - Criar ou testar soluções de código como um agente de IA desenvolvedor;
    - Processar arquivos, textos, APIs ou interagir com o ecossistema Windows via Python;
    - Diagnosticar ou manipular elementos do sistema que exijam código Python.
    
    Args:
        code: O código Python completo a ser executado.
        timeout_seconds: Tempo limite em segundos (padrão: 60).
    
    Returns:
        Saída padrão (stdout), mensagens de erro (stderr), tempo de execução e código de retorno.
    """
    if not code or not code.strip():
        return "Erro: Nenhum código Python fornecido."

    clean_code = code.strip()
    if getattr(sys, "frozen", False):
        py_exe = _find_external_python_executable()
        if not py_exe:
            return _run_python_inprocess(clean_code, timeout_seconds)
    else:
        py_exe = sys.executable

    script_id = uuid.uuid4().hex[:8]
    temp_dir = Path(tempfile.gettempdir())
    script_path = temp_dir / f"elo_runner_{script_id}.py"

    try:
        script_path.write_text(clean_code, encoding="utf-8")
    except Exception as exc:
        return f"Erro ao preparar script temporário: {exc}"

    t_start = time.perf_counter()
    try:
        proc = subprocess.run(
            [py_exe, str(script_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            cwd=str(DESKTOP_PATH),
            **_subprocess_no_window_kwargs(),
        )
        elapsed = round(time.perf_counter() - t_start, 3)
        stdout = proc.stdout.strip()
        stderr = proc.stderr.strip()
        parts: List[str] = []
        if stdout:
            parts.append(f"=== SAÍDA (STDOUT) ===\n{stdout}")
        if stderr:
            parts.append(f"=== ERRO (STDERR) ===\n{stderr}")
        if not parts:
            parts.append("Código Python executado com sucesso (sem saída de texto).")
        parts.append(f"[Status: Código {proc.returncode} em {elapsed}s]")
        return "\n\n".join(parts)
    except subprocess.TimeoutExpired:
        return f"Erro: O script Python atingiu o tempo limite de {timeout_seconds}s e foi interrompido."
    except Exception as exc:
        return f"Erro ao executar código Python: {exc}"
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except Exception:
            pass


# ── Ferramentas Auxiliares do Sistema e Memória ──────────────────────────────

_LAST_LOCAL_MEDIA_PATH: Optional[Path] = None


def find_chrome_executable() -> str | None:
    """Localiza o executável real do Google Chrome instalado no Windows."""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    which_chrome = shutil.which("chrome.exe") or shutil.which("chrome")
    if which_chrome and os.path.isfile(which_chrome):
        return which_chrome
    return None


def find_edge_executable() -> str | None:
    """Localiza o executável do Microsoft Edge no Windows."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    which_edge = shutil.which("msedge.exe") or shutil.which("msedge")
    if which_edge and os.path.isfile(which_edge):
        return which_edge
    return None


def _resolve_lnk_details(lnk_path: Path | str) -> tuple[str, str, str]:
    """Extrai TargetPath, WorkingDirectory e Arguments de um atalho .lnk do Windows com segurança para apóstrofos e UTF-8."""
    p = Path(lnk_path).resolve()
    if not p.exists() or p.suffix.lower() != ".lnk":
        return str(p), str(p.parent if p.is_file() else p), ""

    safe_p = str(p).replace("'", "''")
    ps_code = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut('{safe_p}'); "
        "[PSCustomObject]@{Target=$s.TargetPath; WorkDir=$s.WorkingDirectory; Args=$s.Arguments} | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_code],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            **_subprocess_no_window_kwargs(),
        )
        raw = (res.stdout or "").strip()
        if raw.startswith("{"):
            data = json.loads(raw)
            target = str(data.get("Target") or "").strip() or str(p)
            workdir = str(data.get("WorkDir") or "").strip() or (
                str(Path(target).parent) if os.path.exists(target) else str(p.parent)
            )
            arguments = str(data.get("Args") or "").strip()
            return target, workdir, arguments
    except Exception:
        pass
    return str(p), str(p.parent), ""


def resolve_lnk_target(lnk_path: Path | str) -> tuple[str, str]:
    """Extrai de forma segura o executável de destino e a pasta de trabalho (WorkingDirectory) de um atalho .lnk do Windows."""
    target, workdir, _ = _resolve_lnk_details(lnk_path)
    return target, workdir


def _resolve_user_shortcut_path(query: str) -> Optional[Path]:
    """Resolve atalhos comuns do usuário (Desktop, Área de Trabalho, Downloads, Documentos, Imagens, Músicas, Vídeos) sem exigir permissão files."""
    return _resolve_user_alias_unprotected(query)


def find_file_in_user_dirs(query: str, include_dirs: bool = False) -> Optional[Path]:
    """Localiza inteligentemente um arquivo (ou pasta quando include_dirs=True) nas pastas principais do usuário."""
    if not query or not query.strip():
        return None
    clean = query.strip().strip('"').strip("'")

    def _matches_kind(p: Path) -> bool:
        return p.exists() and (p.is_file() or (include_dirs and p.is_dir()))

    # 0. Atalho direto (Desktop/..., Área de Trabalho, Downloads/..., etc.)
    alias_target = _resolve_user_shortcut_path(clean)
    if alias_target is not None and _matches_kind(alias_target):
        return alias_target

    # 1. Caminho direto ou relativo autorizado ao Desktop
    try:
        direct = resolve_system_path(clean)
        if _matches_kind(direct):
            return direct
    except Exception:
        pass

    # 2. Busca nas pastas habituais (inclui variações OneDrive se existirem, sem duplicar)
    raw_dirs = [
        DESKTOP_PATH,
        USER_HOME / "Downloads",
        USER_HOME / "Documents",
        USER_HOME / "Pictures",
        USER_HOME / "OneDrive" / "Documents",
        USER_HOME / "OneDrive" / "Documentos",
        USER_HOME / "OneDrive" / "Pictures",
        USER_HOME / "OneDrive" / "Imagens",
    ]
    search_dirs: list[Path] = []
    seen_dirs: set[Path] = set()
    for sdir in raw_dirs:
        try:
            r = sdir.resolve()
        except Exception:
            continue
        if r not in seen_dirs:
            seen_dirs.add(r)
            search_dirs.append(r)

    # Tentativa de nome exato
    for sdir in search_dirs:
        cand = sdir / clean
        if _matches_kind(cand):
            return cand

    clean_lower = clean.lower()

    # Se usuário mencionou genericamente 'pdf'
    if clean_lower in ("pdf", "o pdf", "esse pdf"):
        for sdir in search_dirs:
            if not sdir.exists():
                continue
            for item in sdir.iterdir():
                if item.is_file() and item.suffix.lower() == ".pdf":
                    return item

    # Se mencionou foto/imagem
    if clean_lower in ("foto", "a foto", "imagem", "a imagem"):
        img_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
        for sdir in search_dirs:
            if not sdir.exists():
                continue
            for item in sdir.iterdir():
                if item.is_file() and item.suffix.lower() in img_exts:
                    return item

    # Substring ou stem match (arquivos e, opcionalmente, pastas)
    clean_norm = clean_lower.replace("_", " ").replace("-", " ")
    for sdir in search_dirs:
        if not sdir.exists():
            continue
        try:
            for item in sdir.iterdir():
                if _matches_kind(item):
                    name_lower = item.name.lower()
                    stem_lower = item.stem.lower()
                    name_norm = name_lower.replace("_", " ").replace("-", " ")
                    stem_norm = stem_lower.replace("_", " ").replace("-", " ")
                    if (
                        clean_lower == stem_lower
                        or clean_lower in name_lower
                        or stem_lower.startswith(clean_lower)
                        or clean_norm == stem_norm
                        or clean_norm in name_norm
                        or stem_norm.startswith(clean_norm)
                    ):
                        return item
        except Exception:
            pass

    # Busca semântica por tokens (ex: 'Mini_Pack_de_Trilhas_2026.pdf' -> 'Mini Pack de Trilhas 2026-2027')
    p_q = Path(clean)
    req_ext = p_q.suffix.lower()
    stop_words = {"de", "da", "do", "em", "um", "uma", "para", "o", "a", "os", "as", "que", "e"}
    stem_clean = p_q.stem.lower().replace("_", " ").replace("-", " ")
    tokens = [t for t in stem_clean.split() if len(t) > 1 and t not in stop_words]

    if tokens:
        best_cand: Optional[Path] = None
        best_score = 0
        for sdir in search_dirs:
            if not sdir.exists():
                continue
            try:
                for item in sdir.iterdir():
                    if not _matches_kind(item):
                        continue
                    item_name_norm = item.name.lower().replace("_", " ").replace("-", " ")
                    matched_count = sum(1 for tok in tokens if tok in item_name_norm)
                    score = matched_count
                    if req_ext and item.suffix.lower() == req_ext:
                        score += 3
                    if matched_count >= len(tokens) and score > best_score:
                        best_score = score
                        best_cand = item
            except Exception:
                pass
        if best_cand is not None:
            return best_cand

    return None


class _STARTUPINFO(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.c_char_p),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


def launch_on_user_desktop(cmd: str, cwd: Optional[str] = None) -> tuple[bool, str]:
    """Inicia um processo diretamente no desktop interativo visível do usuário (winsta0\\default),
    garantindo que janelas gráficas apareçam fisicamente na tela do usuário mesmo quando chamadas pelo backend."""
    try:
        si = _STARTUPINFO()
        si.cb = ctypes.sizeof(_STARTUPINFO)
        si.lpDesktop = "winsta0\\default"
        si.dwFlags = 0x00000001  # STARTF_USESHOWWINDOW
        si.wShowWindow = 1  # SW_SHOWNORMAL

        pi = _PROCESS_INFORMATION()
        k32 = ctypes.windll.kernel32
        k32.CreateProcessW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.BOOL,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(_STARTUPINFO),
            ctypes.POINTER(_PROCESS_INFORMATION),
        ]
        k32.CreateProcessW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        k32.GetLastError.restype = wintypes.DWORD

        cmd_buf = ctypes.create_unicode_buffer(cmd)
        ok = k32.CreateProcessW(
            None,
            cmd_buf,
            None,
            None,
            False,
            0x00000010,  # CREATE_NEW_CONSOLE
            None,
            cwd,
            ctypes.byref(si),
            ctypes.byref(pi),
        )

        if ok:
            pid = pi.dwProcessId
            k32.CloseHandle(pi.hProcess)
            k32.CloseHandle(pi.hThread)
            return True, f"Processo iniciado com sucesso (PID {pid})."
        else:
            err = k32.GetLastError()
            return False, f"Erro Win32 {err} ao chamar CreateProcessW."
    except Exception as exc:
        return False, f"Falha ao lançar processo no desktop do usuário: {exc}"


def _normalize_launch_target_key(raw_target: Path | str) -> str:
    txt = str(raw_target or "").strip()
    if txt.lower().startswith("file://"):
        try:
            parsed = urllib.parse.urlparse(txt)
            local_path = urllib.request.url2pathname(parsed.path or "")
            if local_path:
                txt = local_path
        except Exception:
            pass
    if txt.lower().startswith(("http://", "https://")):
        try:
            parsed = urllib.parse.urlparse(txt)
            netloc = parsed.netloc.lower()
            if netloc.startswith("www."):
                netloc = netloc[4:]
            path = parsed.path.rstrip("/")
            if parsed.query:
                q_dict = urllib.parse.parse_qs(parsed.query)
                clean_query = urllib.parse.urlencode({k: sorted(v) for k, v in q_dict.items()}, doseq=True)
                return f"url:{parsed.scheme.lower()}://{netloc}{path}?{clean_query}"
            return f"url:{parsed.scheme.lower()}://{netloc}{path}"
        except Exception:
            return f"url:{txt.rstrip('/')}"
    try:
        return f"file:{os.path.normcase(str(Path(txt).resolve()))}"
    except Exception:
        return f"raw:{os.path.normcase(txt)}"


def _check_recent_launch_guard(raw_target: Path | str) -> Optional[str]:
    key = _normalize_launch_target_key(raw_target)
    now_mono = time.monotonic()
    with _LAUNCH_DEDUP_LOCK:
        stale = [k for k, (ts, _) in _RECENT_WINDOWS_LAUNCHES.items() if (now_mono - ts) > _LAUNCH_DEDUP_WINDOW_SEC]
        for k in stale:
            _RECENT_WINDOWS_LAUNCHES.pop(k, None)
        hit = _RECENT_WINDOWS_LAUNCHES.get(key)
        if hit and (now_mono - hit[0]) <= _LAUNCH_DEDUP_WINDOW_SEC:
            return hit[1]
    return None


def _record_launch_guard(raw_target: Path | str, message: str) -> None:
    key = _normalize_launch_target_key(raw_target)
    with _LAUNCH_DEDUP_LOCK:
        _RECENT_WINDOWS_LAUNCHES[key] = (time.monotonic(), message)


def _ensure_window_raised(
    process_hints: tuple[str, ...] = ("chrome.exe", "msedge.exe"),
    title_hint: str = "",
    delay_sec: float = 0.35,
) -> None:
    """Garante que a janela do navegador/aplicativo seja restaurada (desminimizada)
    e trazida para o primeiro plano físico na tela do usuário, contornando a trava
    do Windows (Foreground Lock) que apenas faz a barra de tarefas piscar."""
    def _worker() -> None:
        h_desk = None
        user32 = None
        try:
            if delay_sec > 0:
                time.sleep(delay_sec)

            import psutil

            user32 = ctypes.windll.user32
            k32 = ctypes.windll.kernel32

            user32.OpenDesktopW.restype = wintypes.HANDLE
            user32.CloseDesktop.argtypes = [wintypes.HANDLE]

            # Garante acesso ao desktop interativo Default
            h_desk = user32.OpenDesktopW("Default", 0, False, 0x01FF)
            if h_desk:
                user32.SetThreadDesktop(h_desk)

            # Autoriza qualquer processo a assumir o primeiro plano
            user32.AllowSetForegroundWindow(0xFFFFFFFF)

            user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowThreadProcessId.restype = wintypes.DWORD

            candidates: list[tuple[int, int]] = []
            lower_hints = [h.lower().strip() for h in process_hints if h]
            clean_title_hint = title_hint.lower().strip() if title_hint else ""

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def enum_cb(hwnd: int, _: Any) -> bool:
                if not (user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd)):
                    return True

                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True

                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                wtitle = buf.value.strip()

                if not wtitle or wtitle in ("Default IME", "MSCTFIME UI", "Program Manager"):
                    return True

                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                pname = ""
                try:
                    pname = psutil.Process(pid.value).name().lower()
                except Exception:
                    pass

                match_title = bool(clean_title_hint and clean_title_hint in wtitle.lower())
                match_proc = any(h in pname for h in lower_hints) if lower_hints else False

                if match_title:
                    candidates.insert(0, (hwnd, 1))
                elif match_proc:
                    priority = 2 if user32.IsIconic(hwnd) else 3
                    candidates.append((hwnd, priority))
                return True

            user32.EnumDesktopWindows(h_desk or 0, WNDENUMPROC(enum_cb), 0)

            if not candidates:
                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

            if candidates:
                candidates.sort(key=lambda x: x[1])
                target_hwnd = candidates[0][0]

                # 1. Se estiver minimizada, restaura para o tamanho normal
                if user32.IsIconic(target_hwnd):
                    user32.ShowWindow(target_hwnd, 9)  # SW_RESTORE
                else:
                    user32.ShowWindow(target_hwnd, 5)  # SW_SHOW

                # 2. Alterna e traz para o topo
                user32.SwitchToThisWindow(target_hwnd, True)
                user32.BringWindowToTop(target_hwnd)

                # 3. Supera a restrição de foco do Windows usando AttachThreadInput
                fore = user32.GetForegroundWindow()
                if fore and fore != target_hwnd:
                    fore_tid = user32.GetWindowThreadProcessId(fore, None)
                    target_tid = user32.GetWindowThreadProcessId(target_hwnd, None)
                    cur_tid = k32.GetCurrentThreadId()
                    try:
                        if fore_tid and fore_tid != cur_tid:
                            user32.AttachThreadInput(fore_tid, cur_tid, True)
                        if target_tid and target_tid != cur_tid:
                            user32.AttachThreadInput(target_tid, cur_tid, True)
                        user32.SetForegroundWindow(target_hwnd)
                    finally:
                        if fore_tid and fore_tid != cur_tid:
                            user32.AttachThreadInput(fore_tid, cur_tid, False)
                        if target_tid and target_tid != cur_tid:
                            user32.AttachThreadInput(target_tid, cur_tid, False)
                else:
                    user32.SetForegroundWindow(target_hwnd)
        except Exception as exc:
            logger.debug("[_ensure_window_raised] Exceção segura ao restaurar janela: %s", exc)
        finally:
            if h_desk and user32 is not None:
                try:
                    user32.CloseDesktop(h_desk)
                except Exception:
                    pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()


def launch_file_on_windows(file_path: Path | str) -> tuple[bool, str]:
    """Abre com robustez qualquer arquivo ou atalho local no Windows,
    garantindo que a janela seja criada fisicamente no desktop visível do usuário (winsta0\\default).
    Para PDFs e formatos de leitura/web (.pdf, .html, .svg, .json, .txt, .xml), utiliza prioritariamente o Google Chrome com file URI.
    Para atalhos (.lnk), resolve o destino real e a pasta de trabalho (WorkingDirectory).
    Para outros arquivos, tenta o programa padrão do sistema e faz fallback para Chrome ou Edge.
    """
    p = Path(file_path) if isinstance(file_path, str) else file_path
    if not p.exists():
        return False, f"Arquivo '{p}' não existe no disco."

    recent_msg = _check_recent_launch_guard(p)
    if recent_msg:
        logger.info("[dedup] Evitando reabrir '%s' no Windows/Chrome em menos de %.0fs.", p.name, _LAUNCH_DEDUP_WINDOW_SEC)
        return True, f"Arquivo '{p.name}' já está aberto no navegador/sistema."

    ext = p.suffix.lower()
    path_str = str(p.resolve())
    chrome_bin = find_chrome_executable()
    edge_bin = find_edge_executable()

    # 1. Atalhos do Windows (.lnk): resolver TargetPath, WorkingDirectory e Arguments para execução limpa
    if ext == ".lnk":
        target_exe, working_dir, lnk_args = _resolve_lnk_details(p)
        if target_exe and os.path.isfile(target_exe):
            cmd = f'"{target_exe}" {lnk_args}'.strip() if lnk_args else f'"{target_exe}"'
            ok, _ = launch_on_user_desktop(cmd, cwd=working_dir)
            if ok:
                msg = f"Aplicativo '{p.stem}' iniciado no Windows com sucesso."
                _record_launch_guard(p, msg)
                return True, msg
        ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" /d "{p.parent}" "{path_str}"', cwd=str(p.parent))
        if ok:
            msg = f"Atalho '{p.name}' executado no Windows."
            _record_launch_guard(p, msg)
            return True, msg

    # 2. Formatos web/documentos (especialmente PDF): abrir prioritariamente pelo Google Chrome usando file URI
    chrome_direct_exts = {".pdf", ".html", ".htm", ".svg", ".json", ".xml", ".txt", ".md", ".csv", ".log"}
    if ext in chrome_direct_exts:
        file_url = p.resolve().as_uri()
        if chrome_bin and os.path.isfile(chrome_bin):
            ok, _ = launch_on_user_desktop(f'"{chrome_bin}" "{file_url}"')
            if ok:
                msg = f"Arquivo '{p.name}' aberto no Google Chrome com sucesso."
                _record_launch_guard(p, msg)
                _ensure_window_raised(process_hints=("chrome.exe",), title_hint=p.stem)
                return True, msg
        if edge_bin and os.path.isfile(edge_bin):
            ok, _ = launch_on_user_desktop(f'"{edge_bin}" "{file_url}"')
            if ok:
                msg = f"Arquivo '{p.name}' aberto no Microsoft Edge com sucesso."
                _record_launch_guard(p, msg)
                _ensure_window_raised(process_hints=("msedge.exe",), title_hint=p.stem)
                return True, msg

    # 3. Tentativa via cmd.exe /c start diretamente em winsta0\default
    ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" "{path_str}"', cwd=str(p.parent))
    if ok:
        msg = f"Arquivo '{p.name}' aberto via Windows."
        _record_launch_guard(p, msg)
        _ensure_window_raised(process_hints=(), title_hint=p.stem)
        return True, msg

    # 4. Fallback final para documentos: tentar abrir no Chrome ou Edge com file_url
    try:
        file_url = p.resolve().as_uri()
        browser_bin = chrome_bin or edge_bin
        if browser_bin and os.path.isfile(browser_bin):
            ok, _ = launch_on_user_desktop(f'"{browser_bin}" "{file_url}"')
            if ok:
                msg = f"Arquivo '{p.name}' aberto no navegador do sistema."
                _record_launch_guard(p, msg)
                _ensure_window_raised(process_hints=("chrome.exe", "msedge.exe"), title_hint=p.stem)
                return True, msg
    except Exception as exc:
        return False, f"Falha ao abrir arquivo '{p.name}': {exc}"

    return False, f"Não foi possível abrir o arquivo '{p.name}' no sistema."


@_tool_hook
def open_system_target(target: str) -> str:
    """Abre um aplicativo, arquivo, pasta ou URL no Windows com o programa padrão do sistema.
    
    Args:
        target: Nome do app (ex: 'notepad', 'calc', 'code'), caminho de pasta/arquivo, nome de arquivo (ex: 'SETEMBRO', 'foto.png') ou URL ('https://...').
    
    Returns:
        Status da tentativa de abertura.
    """
    global _LAST_LOCAL_MEDIA_PATH
    if not target or not target.strip():
        if _LAST_LOCAL_MEDIA_PATH and _LAST_LOCAL_MEDIA_PATH.exists():
            ok, msg = launch_file_on_windows(_LAST_LOCAL_MEDIA_PATH)
            return msg if ok else f"Erro ao abrir arquivo recente: {msg}"
        return "Erro: Alvo para abertura não especificado."

    clean = target.strip().strip('"').strip("'")

    # 1. URL
    if clean.startswith(("http://", "https://")):
        return open_browser_url(url=clean)

    # 2. Arquivo recente ou palavra-chave
    clean_lower = clean.lower()
    if clean_lower in ("pdf", "o pdf", "esse pdf", "arquivo", "o arquivo", "foto", "a foto", "imagem", "documento", "ultimo", "último"):
        if _LAST_LOCAL_MEDIA_PATH and _LAST_LOCAL_MEDIA_PATH.exists():
            ok, msg = launch_file_on_windows(_LAST_LOCAL_MEDIA_PATH)
            return msg if ok else f"Erro: {msg}"

    # 2.5 Caminho direto ou atalho de pasta/arquivo no sistema (Desktop, Área de Trabalho, Downloads, etc.)
    try:
        alias_direct = _resolve_user_shortcut_path(clean)
        p_direct = alias_direct if alias_direct is not None else Path(clean).expanduser().resolve()
        if p_direct.exists():
            if p_direct.is_file():
                _LAST_LOCAL_MEDIA_PATH = p_direct
                ok, msg = launch_file_on_windows(p_direct)
                return msg if ok else f"Erro: {msg}"
            elif p_direct.is_dir():
                ok, err_msg = launch_on_user_desktop(f'explorer.exe "{p_direct}"')
                if ok:
                    return f"Sucesso: Pasta aberta no Windows: '{p_direct}'"
                return f"Erro ao abrir pasta '{p_direct}': {err_msg}"
    except Exception:
        pass

    # 3. Busca de arquivo ou pasta local (exato, Desktop, Downloads, Documentos, etc.)
    found_item = find_file_in_user_dirs(clean, include_dirs=True)
    if found_item and found_item.is_file():
        _LAST_LOCAL_MEDIA_PATH = found_item
        ok, msg = launch_file_on_windows(found_item)
        return msg if ok else f"Erro: {msg}"
    elif found_item and found_item.is_dir():
        try:
            ok, err_msg = launch_on_user_desktop(f'explorer.exe "{found_item}"')
            if ok:
                return f"Sucesso: Pasta aberta no Windows: '{found_item}'"
            return f"Erro ao abrir pasta '{found_item}': {err_msg}"
        except Exception as exc:
            return f"Erro ao abrir pasta: {exc}"

    # 4. Tenta abrir como aplicativo instalado
    app_res = open_application(clean)
    if not app_res.startswith("Erro:"):
        return app_res

    return f"Erro: Não foi possível localizar arquivo ou aplicativo para '{target}'."


def _find_app_in_registry(name: str) -> Optional[str]:
    """Busca executáveis registrados no App Paths do Registro do Windows (HKCU e HKLM)."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
    except ImportError:
        return None

    clean = name.strip()
    keys_to_check = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
    ]
    suffixes = ["", ".exe"]
    for root, subkey in keys_to_check:
        for suffix in suffixes:
            target = f"{clean}{suffix}"
            try:
                with winreg.OpenKey(root, f"{subkey}\\{target}") as reg_key:
                    val, _ = winreg.QueryValueEx(reg_key, "")
                    if val and os.path.exists(val):
                        return val
            except Exception:
                pass
    return None


_START_APPS_CACHE_LOCK = threading.Lock()
_START_APPS_CACHE: list[tuple[str, str]] = []
_START_APPS_CACHE_TS: float = 0.0
_START_APPS_TTL_SEC: float = 300.0

_AUXILIARY_APP_TOKENS: frozenset[str] = frozenset({
    "uninstall", "uninstaller", "desinstalar", "desinstalador",
    "remover", "remove", "unregister",
    "readme", "leia", "help", "ajuda", "manual", "manuals",
    "documentation", "documentacao", "license", "licenca",
    "changelog", "website", "homepage", "support", "suporte",
    "faq", "buy", "register",
})
_AUXILIARY_TARGET_EXTS: tuple[str, ...] = (".chm", ".hlp", ".pdf", ".txt", ".url", ".html", ".htm")


def _normalize_app_token(text: str) -> str:
    """Normaliza nome de aplicativo removendo acentos, pontuações redundantes e espaços extras."""
    plain = _strip_accents_lower(text or "")
    plain = re.sub(r"[_\-./\\]+", " ", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain


def _is_auxiliary_shortcut_name(candidate_name: str, query_tokens: set[str], target_hint: str = "") -> bool:
    """Impede que atalhos auxiliares (desinstaladores, manuais, ajuda, readme) sejam abertos no lugar do programa real."""
    cand_norm = _normalize_app_token(candidate_name)
    cand_tokens = set(cand_norm.split())
    user_wants_aux = bool(query_tokens & _AUXILIARY_APP_TOKENS)
    if not user_wants_aux:
        if cand_tokens & _AUXILIARY_APP_TOKENS:
            return True
        hint_low = (target_hint or "").strip().lower()
        if hint_low:
            if hint_low.endswith(_AUXILIARY_TARGET_EXTS):
                return True
            hint_base = os.path.basename(hint_low.replace("\\", "/"))
            if hint_base.startswith("unins") or "uninstall" in hint_base or "desinstalar" in hint_base:
                return True
    return False


def _score_app_match(query: str, candidate_name: str, target_hint: str = "") -> int:
    """Pontua a aderência entre o nome pedido pelo usuário e um atalho/app instalado (0 = descartado)."""
    q = _normalize_app_token(query)
    c = _normalize_app_token(candidate_name)
    if not q or not c:
        return 0
    q_tokens = set(q.split())
    c_tokens = set(c.split())
    if _is_auxiliary_shortcut_name(candidate_name, q_tokens, target_hint=target_hint):
        return 0

    q_compact = re.sub(r"[^a-z0-9]+", "", q)
    c_compact = re.sub(r"[^a-z0-9]+", "", c)
    if q == c or (len(q_compact) >= 2 and q_compact == c_compact):
        return 1000
    if c.startswith(q + " "):
        return 860 - min(40, max(0, len(c) - len(q)))
    if q_tokens and q_tokens.issubset(c_tokens):
        extra = max(0, len(c_tokens) - len(q_tokens))
        return 760 - min(40, extra * 10)
    if len(q) >= 3 and c.startswith(q):
        return 620 - min(40, max(0, len(c) - len(q)))
    if len(q) >= 4 and (q in c or (len(q_compact) >= 4 and q_compact in c_compact)):
        return 500 - min(40, max(0, len(c) - len(q)))
    if (
        len(c) >= 4
        and c_tokens
        and c_tokens.issubset(q_tokens)
        and len(c_compact) >= max(4, int(len(q_compact) * 0.6))
    ):
        return 360
    return 0


def _get_start_menu_dirs() -> list[Path]:
    """Retorna os diretórios do Menu Iniciar do Windows (Sistema e Usuário)."""
    return [
        Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"),
        USER_HOME / r"AppData\Roaming\Microsoft\Windows\Start Menu\Programs",
    ]


def _get_windows_start_apps(force_refresh: bool = False) -> list[tuple[str, str]]:
    """Lista aplicativos instalados no Windows (Store/UWP + Win32) via Get-StartApps com cache de 5 minutos."""
    global _START_APPS_CACHE, _START_APPS_CACHE_TS
    if sys.platform != "win32":
        return []
    now = time.monotonic()
    with _START_APPS_CACHE_LOCK:
        if not force_refresh and _START_APPS_CACHE and (now - _START_APPS_CACHE_TS) < _START_APPS_TTL_SEC:
            return list(_START_APPS_CACHE)

    ps_cmd = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
    )
    apps: list[tuple[str, str]] = []
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
            **_subprocess_no_window_kwargs(),
        )
        raw = (res.stdout or "").strip()
        if raw:
            parsed = json.loads(raw)
            items = [parsed] if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("Name") or "").strip()
                app_id = str(entry.get("AppID") or "").strip()
                if name and app_id:
                    apps.append((name, app_id))
    except Exception:
        return list(_START_APPS_CACHE)

    with _START_APPS_CACHE_LOCK:
        if apps:
            _START_APPS_CACHE = apps
            _START_APPS_CACHE_TS = time.monotonic()
        return list(_START_APPS_CACHE)


def _is_windows_protocol_registered(proto: str) -> bool:
    """Verifica no Registro do Windows se um protocolo URI (ex: 'whatsapp:', 'spotify:') está realmente registrado."""
    if sys.platform != "win32":
        return False
    scheme = (proto or "").strip().rstrip(":").lower()
    if not scheme or any(c in scheme for c in '\\/&|<>^%"\r\n '):
        return False
    if scheme in ("ms-settings", "ms-windows-store", "ms-photos", "ms-clock", "ms-screenclip", "microsoft.windows.camera"):
        return True
    try:
        import winreg
    except ImportError:
        return False
    for root, prefix in (
        (winreg.HKEY_CURRENT_USER, r"Software\Classes"),
        (winreg.HKEY_CLASSES_ROOT, ""),
    ):
        subkey = f"{prefix}\\{scheme}" if prefix else scheme
        try:
            with winreg.OpenKey(root, subkey) as key:
                try:
                    winreg.QueryValueEx(key, "URL Protocol")
                    return True
                except OSError:
                    pass
                try:
                    with winreg.OpenKey(key, r"shell\open\command"):
                        return True
                except OSError:
                    pass
        except OSError:
            continue
    return False


def _is_shell_appsfolder_installed(shell_uri: str) -> bool:
    """Confirma se um AppID de 'shell:AppsFolder\\<AppID>' está de fato instalado neste computador."""
    low = (shell_uri or "").strip().lower()
    prefix = "shell:appsfolder\\"
    if not low.startswith(prefix):
        return False
    target_id = low[len(prefix):]
    if not target_id:
        return False
    for _, app_id in _get_windows_start_apps():
        if app_id.strip().lower() == target_id:
            return True
    return False


def _resolve_ranked_installed_app_candidates(app_name: str) -> list[tuple[int, str, str, Any]]:
    """Coleta e ranqueia candidatos de aplicativos no Desktop, Menu Iniciar e StartApps (Store/UWP)."""
    ranked: list[tuple[int, str, str, Any]] = []

    # 1. Área de Trabalho (Usuário e Pública)
    desktop_dirs = [DESKTOP_PATH]
    pub_desktop = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"
    if pub_desktop.exists() and pub_desktop.resolve() != DESKTOP_PATH.resolve():
        desktop_dirs.append(pub_desktop)
    for d_dir in desktop_dirs:
        if not d_dir.exists():
            continue
        try:
            desktop_cands = list(d_dir.glob("*.lnk")) + list(d_dir.glob("*.exe")) + list(d_dir.glob("*.bat"))
            for item in desktop_cands:
                score = _score_app_match(app_name, item.stem, target_hint=item.name)
                if score > 0:
                    ranked.append((score + 20, "desktop", item.stem, item))
        except Exception:
            pass

    # 2. Menu Iniciar (.lnk)
    for sm_dir in _get_start_menu_dirs():
        if not sm_dir.exists():
            continue
        try:
            for lnk in sm_dir.rglob("*.lnk"):
                score = _score_app_match(app_name, lnk.stem, target_hint=lnk.name)
                if score > 0:
                    ranked.append((score + 10, "start_menu", lnk.stem, lnk))
        except Exception:
            pass

    # 3. Aplicativos registrados do Windows / Microsoft Store (Get-StartApps)
    for sa_name, sa_appid in _get_windows_start_apps():
        score = _score_app_match(app_name, sa_name, target_hint=sa_appid)
        if score > 0:
            ranked.append((score, "start_app", sa_name, sa_appid))

    ranked.sort(key=lambda row: (-row[0], len(row[2])))
    return ranked


def _build_known_apps() -> dict[str, list[str]]:
    chrome_bin = find_chrome_executable()
    chrome_list = [chrome_bin] if chrome_bin else ["chrome.exe"]

    edge_candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "msedge.exe",
    ]
    edge_bin = next((e for e in edge_candidates if os.path.isfile(e)), "msedge.exe")

    raw_apps = {
        "spotify": [
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\Spotify.exe"),
            r"shell:AppsFolder\SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify",
            str(USER_HOME / "AppData" / "Roaming" / "Spotify" / "Spotify.exe"),
            r"C:\Program Files\Spotify\Spotify.exe",
            r"C:\Program Files (x86)\Spotify\Spotify.exe",
            "spotify:",
            "spotify.exe",
            "Spotify",
        ],
        "discord": ["discord.exe", "Discord.exe"],
        "whatsapp": ["whatsapp:", "WhatsApp.exe"],
        "calc": ["calc.exe"],
        "calculadora": ["calc.exe"],
        "bloco de notas": ["notepad.exe"],
        "notepad": ["notepad.exe"],
        "paint": ["mspaint.exe"],
        "mspaint": ["mspaint.exe"],
        "vscode": [
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Microsoft VS Code" / "Code.exe"),
            "code.cmd",
            "code.exe",
            "code",
        ],
        "visual studio code": [
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Microsoft VS Code" / "Code.exe"),
            "code.cmd",
            "code.exe",
            "code",
        ],
        "code": [
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Microsoft VS Code" / "Code.exe"),
            "code.cmd",
            "code.exe",
            "code",
        ],
        "terminal": ["wt.exe", "powershell.exe", "cmd.exe"],
        "powershell": ["powershell.exe"],
        "cmd": ["cmd.exe"],
        "chrome": chrome_list,
        "google chrome": chrome_list,
        "edge": [edge_bin],
        "microsoft edge": [edge_bin],
        "firefox": [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            "firefox.exe",
        ],
        "mozilla firefox": [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
            "firefox.exe",
        ],
        "brave": [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            str(USER_HOME / "AppData" / "Local" / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"),
            "brave.exe",
        ],
        "opera": [
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Opera GX" / "opera.exe"),
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Opera" / "opera.exe"),
            "opera.exe",
        ],
        "opera gx": [
            str(USER_HOME / "AppData" / "Local" / "Programs" / "Opera GX" / "opera.exe"),
            "opera.exe",
        ],
        "navegador": chrome_list + [edge_bin],
        "word": ["winword.exe"],
        "excel": ["excel.exe"],
        "powerpoint": ["powerpnt.exe"],
        "steam": [r"C:\Program Files (x86)\Steam\steam.exe", "steam.exe", "steam:"],
        "epic games": [r"C:\Program Files (x86)\Epic Games\Launcher\Portal\Binaries\Win32\EpicGamesLauncher.exe", "com.epicgames.launcher:"],
        "explorer": ["explorer.exe"],
        "arquivos": ["explorer.exe"],
        "explorador de arquivos": ["explorer.exe"],
        "gerenciador de tarefas": ["taskmgr.exe"],
        "taskmgr": ["taskmgr.exe"],
        "configuracoes": ["ms-settings:"],
        "settings": ["ms-settings:"],
        "ajustes": ["ms-settings:"],
        "microsoft store": [r"shell:AppsFolder\Microsoft.WindowsStore_8wekyb3d8bbwe!App", "ms-windows-store:"],
        "loja": [r"shell:AppsFolder\Microsoft.WindowsStore_8wekyb3d8bbwe!App", "ms-windows-store:"],
        "camera": [r"shell:AppsFolder\Microsoft.WindowsCamera_8wekyb3d8bbwe!App", "microsoft.windows.camera:"],
        "fotos": [r"shell:AppsFolder\Microsoft.Windows.Photos_8wekyb3d8bbwe!App", "ms-photos:"],
        "relogio": [r"shell:AppsFolder\Microsoft.WindowsAlarms_8wekyb3d8bbwe!App", "ms-clock:"],
        "captura de tela": ["ms-screenclip:", "snippingtool.exe"],
        "ferramenta de captura": ["ms-screenclip:", "snippingtool.exe"],
        "snipping tool": ["ms-screenclip:", "snippingtool.exe"],
        "obs": [r"C:\Program Files\obs-studio\bin\64bit\obs64.exe", "obs64.exe"],
        "obs studio": [r"C:\Program Files\obs-studio\bin\64bit\obs64.exe", "obs64.exe"],
        "vlc": [r"C:\Program Files\VideoLAN\VLC\vlc.exe", r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe", "vlc.exe"],
        "capcut": [str(USER_HOME / "AppData" / "Local" / "CapCut" / "Apps" / "CapCut.exe"), "CapCut.exe"],
        "canva": [str(USER_HOME / "AppData" / "Local" / "Programs" / "Canva" / "Canva.exe"), "Canva.exe"],
        "notion": [str(USER_HOME / "AppData" / "Local" / "Programs" / "Notion" / "Notion.exe"), "Notion.exe"],
        "audacity": [r"C:\Program Files\Audacity\Audacity.exe", r"C:\Program Files (x86)\Audacity\Audacity.exe", "Audacity.exe"],
        "blender": ["blender.exe"],
        "gimp": ["gimp.exe"],
        "zoom": [str(USER_HOME / "AppData" / "Roaming" / "Zoom" / "bin" / "Zoom.exe"), "zoommtg:"],
        "teams": ["ms-teams.exe", "msteams:"],
        "microsoft teams": ["ms-teams.exe", "msteams:"],
        "xbox": ["xbox:"],
        "winrar": ["winrar.exe", r"C:\Program Files\WinRAR\WinRAR.exe"],
        "filmora": [
            r"C:\Program Files\Wondershare\Wondershare Filmora\Wondershare Filmora 13.exe",
            "Filmora.exe",
        ],
        "wondershare filmora": [
            r"C:\Program Files\Wondershare\Wondershare Filmora\Wondershare Filmora 13.exe",
        ],
        "sound forge": [r"C:\Program Files (x86)\Sony\Sound Forge Pro 10.0\Forge100.exe", "Forge100.exe"],
        "samplitude": ["Samplitude.exe"],
        "proton vpn": ["ProtonVPN.exe"],
        "protonvpn": ["ProtonVPN.exe"],
        "idm": ["IDMan.exe"],
        "internet download manager": ["IDMan.exe"],
        "telegram": [str(USER_HOME / "AppData" / "Roaming" / "Telegram Desktop" / "Telegram.exe"), "Telegram.exe", "tg:"],
        "photoshop": ["Photoshop.exe"],
        "af downloader": ["AF Downloader.exe"],
        "af": ["AF Downloader.exe"],
        "moreira turbo downloader": ["Moreira Turbo Downloader.exe"],
        "moreira optimizer": ["Moreira Optimizer.exe"],
        "antigravity": ["antigravity.exe", "antigravity"],
        "bionic": ["Bionic.exe", "bionic"],
        "chatgpt": ["chatgpt.exe", "https://chatgpt.com"],
        "universal control": ["Universal Control.exe"],
    }
    return {k: [item for item in v if item] for k, v in raw_apps.items() if v}


WINDOWS_KNOWN_APPS: dict[str, list[str]] = _build_known_apps()

URL_SHORTCUTS: dict[str, str] = {
    "x": "https://x.com",
    "twitter": "https://x.com",
    "x.com": "https://x.com",
    "twitter.com": "https://x.com",
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "reddit": "https://www.reddit.com",
    "github": "https://github.com",
    "whatsapp": "https://web.whatsapp.com",
    "whatsapp web": "https://web.whatsapp.com",
    "chatgpt": "https://chatgpt.com",
    "gmail": "https://mail.google.com",
    "globo": "https://www.globo.com",
    "g1": "https://g1.globo.com",
    "espn": "https://www.espn.com.br",
    "moreira labs": "https://moreiralabs.com.br",
    "moreiralabs": "https://moreiralabs.com.br",
}


@_tool_hook
def open_application(app_name: str) -> str:
    """Abre qualquer programa, jogo, atalho ou aplicativo instalado no computador de usuário (Win32, Desktop, Menu Iniciar e Microsoft Store/UWP).
    Garante inicialização com foco de janela, argumentos de atalho e diretório de trabalho correto no Windows.
    Também abre arquivos e documentos locais caso o usuário se refira a eles.
    Projeta simultaneamente um card holográfico na tela confirmando o início do software.
    
    Args:
        app_name: Nome do aplicativo (ex: 'Spotify', 'Discord', 'Calculadora', 'Bloco de Notas', 'VS Code', 'Chrome', 'OBS', 'CapCut', 'Câmera', 'Configurações', 'Filmora', 'Photoshop') ou nome de arquivo.
        
    Returns:
        Confirmação de execução do programa ou abertura no Windows.
    """
    global _LAST_LOCAL_MEDIA_PATH
    if not app_name or not app_name.strip():
        return "Erro: Nome do aplicativo não informado."

    clean_name = app_name.strip().lower()
    norm_name = _normalize_app_token(app_name)

    # 1. Se for menção a arquivo recente ou tipo de mídia (ex: 'pdf', 'arquivo', 'foto')
    if clean_name in ("pdf", "o pdf", "esse pdf", "arquivo", "o arquivo", "foto", "imagem", "documento"):
        if _LAST_LOCAL_MEDIA_PATH and _LAST_LOCAL_MEDIA_PATH.exists():
            ok, msg = launch_file_on_windows(_LAST_LOCAL_MEDIA_PATH)
            if ok:
                if _on_file_action_hud:
                    try:
                        _on_file_action_hud("open_file", {"target": _LAST_LOCAL_MEDIA_PATH.name, "path": str(_LAST_LOCAL_MEDIA_PATH)})
                    except Exception:
                        pass
                return msg
        found = find_file_in_user_dirs(clean_name)
        if found and found.is_file():
            _LAST_LOCAL_MEDIA_PATH = found
            ok, msg = launch_file_on_windows(found)
            if ok:
                if _on_file_action_hud:
                    try:
                        _on_file_action_hud("open_file", {"target": found.name, "path": str(found)})
                    except Exception:
                        pass
                return msg

    # 1.1 Se for menção a pasta ou diretório do usuário (ex: 'pasta Downloads', 'Documentos', 'Imagens', 'Músicas')
    folder_raw = app_name.strip()
    folder_clean = re.sub(r'^(a\s+)?(pasta(\s+de)?|diret[óo]rio(\s+de)?)\s+', '', folder_raw, flags=re.IGNORECASE).strip()
    is_explicit_folder = bool(re.match(r'^(a\s+)?(pasta(\s+de)?|diret[óo]rio(\s+de)?)\s+', folder_raw, flags=re.IGNORECASE))

    user_standard_folders = {
        "downloads": USER_HOME / "Downloads",
        "download": USER_HOME / "Downloads",
        "documentos": USER_HOME / "Documents",
        "documento": USER_HOME / "Documents",
        "documents": USER_HOME / "Documents",
        "imagens": USER_HOME / "Pictures",
        "imagem": USER_HOME / "Pictures",
        "fotos": USER_HOME / "Pictures",
        "foto": USER_HOME / "Pictures",
        "pictures": USER_HOME / "Pictures",
        "musicas": USER_HOME / "Music",
        "músicas": USER_HOME / "Music",
        "musica": USER_HOME / "Music",
        "música": USER_HOME / "Music",
        "music": USER_HOME / "Music",
        "videos": USER_HOME / "Videos",
        "vídeos": USER_HOME / "Videos",
        "video": USER_HOME / "Videos",
        "vídeo": USER_HOME / "Videos",
        "desktop": DESKTOP_PATH,
        "área de trabalho": DESKTOP_PATH,
        "area de trabalho": DESKTOP_PATH,
    }

    target_folder_path = None
    query_folder_key = folder_clean.lower()
    if query_folder_key in user_standard_folders:
        target_folder_path = user_standard_folders[query_folder_key]
    elif is_explicit_folder:
        dir_found = find_file_in_user_dirs(folder_clean, include_dirs=True)
        if dir_found and dir_found.is_dir():
            target_folder_path = dir_found
        elif os.path.isdir(folder_clean):
            target_folder_path = Path(folder_clean)

    if target_folder_path:
        ok, msg = launch_file_on_windows(target_folder_path)
        if not ok:
            ok, _ = launch_on_user_desktop(f'explorer.exe "{target_folder_path}"')
        if ok:
            folder_display = folder_clean.capitalize() if folder_clean else (target_folder_path.name or "Downloads")
            if _on_file_action_hud:
                try:
                    _on_file_action_hud("open_folder", {"target": folder_display, "path": str(target_folder_path)})
                except Exception:
                    pass
            return f"Abri a pasta '{folder_display}' no Explorador de Arquivos para você! 📂"

    # 2. Aplicativos mapeados no dicionário de alta prioridade (com verificação real de instalação/protocolo)
    launched = False
    target_exec = ""
    known_key = clean_name if clean_name in WINDOWS_KNOWN_APPS else (norm_name if norm_name in WINDOWS_KNOWN_APPS else "")
    if known_key:
        candidates = [c for c in WINDOWS_KNOWN_APPS[known_key] if c]
        if candidates:
            target_exec = candidates[0]
            for cand in candidates:
                try:
                    if cand.startswith("http://") or cand.startswith("https://"):
                        open_browser_url(cand)
                        launched = True
                        target_exec = cand
                        break
                    elif cand.lower().startswith("shell:appsfolder\\"):
                        if _is_shell_appsfolder_installed(cand):
                            ok, _ = launch_on_user_desktop(f'explorer.exe "{cand}"')
                            if ok:
                                launched = True
                                target_exec = cand
                                break
                    elif cand.startswith("shell:"):
                        ok, _ = launch_on_user_desktop(f'explorer.exe "{cand}"')
                        if ok:
                            launched = True
                            target_exec = cand
                            break
                    elif cand.endswith(":"):
                        if _is_windows_protocol_registered(cand):
                            ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" "{cand}"')
                            if ok:
                                launched = True
                                target_exec = cand
                                break
                    elif cand.lower().endswith(".lnk") and os.path.isfile(cand):
                        ok, _ = launch_file_on_windows(cand)
                        if ok:
                            launched = True
                            target_exec = cand
                            break
                    elif os.path.isfile(cand):
                        workdir = str(Path(cand).parent)
                        ok, _ = launch_on_user_desktop(f'"{cand}"', cwd=workdir)
                        if not ok:
                            ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" /d "{workdir}" "{cand}"', cwd=workdir)
                        if ok:
                            launched = True
                            target_exec = cand
                            break
                    else:
                        which = shutil.which(cand)
                        if which and os.path.isfile(which):
                            workdir = str(Path(which).parent)
                            ok, _ = launch_on_user_desktop(f'"{which}"', cwd=workdir)
                            if not ok:
                                ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" /d "{workdir}" "{which}"', cwd=workdir)
                            if ok:
                                launched = True
                                target_exec = which
                                break
                        if cand.lower() in ("calc.exe", "notepad.exe", "explorer.exe", "taskmgr.exe", "cmd.exe", "powershell.exe", "wt.exe", "mspaint.exe", "snippingtool.exe"):
                            ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" {cand}')
                            if ok:
                                launched = True
                                target_exec = cand
                                break
                except Exception:
                    continue

    # 3. Busca no Registro do Windows (App Paths - cobre programas instalados)
    if not launched:
        reg_exe = _find_app_in_registry(clean_name)
        if not reg_exe and norm_name != clean_name:
            reg_exe = _find_app_in_registry(norm_name)
        if reg_exe and os.path.isfile(reg_exe):
            workdir = str(Path(reg_exe).parent)
            ok, _ = launch_on_user_desktop(f'"{reg_exe}"', cwd=workdir)
            if not ok:
                ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" /d "{workdir}" "{reg_exe}"', cwd=workdir)
            if ok:
                launched = True
                target_exec = reg_exe

    # 4. Busca direta no PATH via shutil.which
    if not launched:
        for cand_name in (clean_name, f"{clean_name}.exe"):
            which = shutil.which(cand_name)
            if which and os.path.isfile(which):
                workdir = str(Path(which).parent)
                ok, _ = launch_on_user_desktop(f'"{which}"', cwd=workdir)
                if not ok:
                    ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" /d "{workdir}" "{which}"', cwd=workdir)
                if ok:
                    launched = True
                    target_exec = which
                    break

    # 5. Busca unificada e ranqueada em Área de Trabalho, Menu Iniciar (.lnk) e Windows StartApps (Store/UWP)
    #    Sempre bloqueia desinstaladores/manuais/ajuda e prioriza correspondência exata antes de substring.
    if not launched:
        ranked_candidates = _resolve_ranked_installed_app_candidates(app_name)
        for _score, kind, disp_name, payload in ranked_candidates:
            try:
                if kind in ("desktop", "start_menu"):
                    ok, _ = launch_file_on_windows(payload)
                    if ok:
                        launched = True
                        target_exec = payload.name
                        break
                elif kind == "start_app":
                    ok, _ = launch_on_user_desktop(f'explorer.exe "shell:AppsFolder\\{payload}"')
                    if ok:
                        launched = True
                        target_exec = f"shell:AppsFolder\\{payload}"
                        break
            except Exception:
                continue

    # 6. Fallback para arquivo local nas pastas de usuário (só depois de buscar todos os aplicativos instalados!)
    if not launched:
        local_f = find_file_in_user_dirs(app_name.strip())
        if local_f and local_f.is_file():
            _LAST_LOCAL_MEDIA_PATH = local_f
            ok, msg = launch_file_on_windows(local_f)
            if ok:
                if _on_file_action_hud:
                    try:
                        _on_file_action_hud("open_file", {"target": local_f.name, "path": str(local_f)})
                    except Exception:
                        pass
                return msg

    # 7. Fallback via shell do Windows (protocolos registrados e comandos internos conhecidos do Windows)
    if not launched:
        if not any(c in clean_name for c in '&|<>^%"\r\n'):
            if "://" in clean_name:
                scheme = clean_name.split("://", 1)[0]
                if _is_windows_protocol_registered(scheme):
                    try:
                        ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" "{clean_name}"')
                        if ok:
                            launched = True
                            target_exec = clean_name
                    except Exception:
                        pass
            elif clean_name in ("calc", "notepad", "mspaint", "explorer", "taskmgr", "control"):
                try:
                    ok, _ = launch_on_user_desktop(f'cmd.exe /c start "" "{clean_name}"')
                    if ok:
                        launched = True
                        target_exec = clean_name
                except Exception:
                    pass

    if not launched:
        if clean_name == "spotify":
            try:
                os.startfile(SPOTIFY_MSSTORE_URI)
            except Exception:
                open_browser_url("https://apps.microsoft.com/detail/9ncbcszsjrsb", browser="chrome")
            return (
                "O aplicativo oficial do Spotify não foi localizado instalado neste computador. "
                "Abri a página oficial na Microsoft Store para você baixar gratuitamente! "
                "Dica importante: após instalar o Spotify e fazer login pela primeira vez, o aplicativo precisa de alguns instantes "
                "para carregar as integrações internas e a biblioteca CLI. Se o ULTRON não responder aos comandos de música de imediato, "
                "basta fechar e abrir o Spotify (ou reiniciar o ULTRON), aguardar alguns segundos e tentar novamente! 💙"
            )
        return (
            f"Erro: O aplicativo '{app_name}' não foi localizado instalado no seu computador. "
            "Se quiser, posso pesquisar e abrir ele para você na Microsoft Store ou na Google Play Store! Basta me dizer."
        )

    if _on_file_action_hud:
        try:
            _on_file_action_hud("open_app", {
                "app_name": app_name.title(),
                "target": str(target_exec),
            })
        except Exception:
            pass

    global _LAST_OPENED_DESKTOP_APP
    _LAST_OPENED_DESKTOP_APP = (app_name.strip().lower(), time.monotonic())
    return f"Sucesso: Aplicativo '{app_name.title()}' iniciado no Windows do usuário."


@_tool_hook
def open_browser_url(url: str, query: str = "", browser: str = "chrome") -> str:
    """Abre uma página web, pesquisa ou serviço diretamente no navegador pessoal do usuário (Google Chrome / Edge).
    Utiliza a sessão ativa, perfil, contas salvas e credenciais reais do usuário.
    Projeta simultaneamente um card holográfico na tela confirmando a navegação.
    
    Args:
        url: Link ou domínio a ser aberto (ex: 'https://x.com', 'x', 'twitter', 'https://youtube.com', 'google.com').
        query: Opcional, termo de pesquisa a ser buscado caso não passe uma URL direta.
        browser: Navegador de preferência ('chrome' ou 'edge', padrão: 'chrome').
        
    Returns:
        Confirmação de abertura no navegador.
    """
    raw_target = (url or "").strip()
    clean_lower = raw_target.lower()
    
    if clean_lower in ("maps", "google maps", "mapa", "mapas"):
        loc = _last_projected_location or "Brasil"
        target = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(loc)}"
    elif clean_lower in URL_SHORTCUTS:
        target = URL_SHORTCUTS[clean_lower]
    elif not raw_target and query:
        encoded = urllib.parse.quote(query.strip())
        target = f"https://www.google.com/search?q={encoded}"
    elif not raw_target or clean_lower in ("chrome", "google chrome", "navegador", "browser", "abrir chrome", "abrir navegador", "novo", "nova aba"):
        if _last_projected_location:
            target = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(_last_projected_location)}"
        else:
            target = "https://www.google.com"
    elif raw_target.startswith(("http://", "https://", "file://")):
        target = raw_target
    elif "." in raw_target and " " not in raw_target:
        target = f"https://{raw_target}"
    else:
        encoded = urllib.parse.quote(raw_target)
        target = f"https://www.google.com/search?q={encoded}"

    recent_msg = _check_recent_launch_guard(target)
    if recent_msg:
        return f"Sucesso: '{target}' já foi aberta no navegador há instantes (evitando aba duplicada)."

    chrome_bin = find_chrome_executable()
    edge_bin = find_edge_executable()
    launched_with = "Navegador Padrão"
    
    try:
        if browser.lower() in ("chrome", "google chrome", "") and chrome_bin and os.path.isfile(chrome_bin):
            launch_on_user_desktop(f'"{chrome_bin}" "{target}"')
            launched_with = "Google Chrome"
            _ensure_window_raised(process_hints=("chrome.exe",), title_hint="")
        elif edge_bin and os.path.isfile(edge_bin):
            launch_on_user_desktop(f'"{edge_bin}" "{target}"')
            launched_with = "Microsoft Edge"
            _ensure_window_raised(process_hints=("msedge.exe",), title_hint="")
        else:
            launch_on_user_desktop(f'cmd.exe /c start "" "{target}"')
            launched_with = "Navegador do Sistema"
            _ensure_window_raised(process_hints=(), title_hint="")
        _record_launch_guard(target, f"Sucesso: Página '{target}' aberta no {launched_with}.")
            
        if _on_file_action_hud:
            try:
                _on_file_action_hud("open_url", {
                    "url": target,
                    "target": target,
                    "browser": launched_with,
                })
            except Exception:
                pass
                
        return f"Sucesso: Página '{target}' aberta no {launched_with} com seu perfil e credenciais salvas."
    except Exception as exc:
        return f"Erro ao abrir URL '{target}': {exc}"


def _is_protected_elo_window(hwnd: int) -> bool:
    """Verifica se a janela indicada por HWND pertence ao ULTRON Neural, à JINX ou ao processo atual para impedir auto-fechamento."""
    if not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        import os
        import psutil

        user32 = ctypes.windll.user32
        length = user32.GetWindowTextLengthW(hwnd)
        title = ""
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value.strip().lower()

        if any(p in title for p in ("elo neural", "maya neural", "moreira labs", "sol 2.0")) or bool(re.search(r"(?:^|[\s\-–—|])(?:ultron|jinx|elo|maya)(?:$|[\s\-–—|])", title)):
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        my_pid = os.getpid()
        if pid.value and pid.value == my_pid:
            return True

        try:
            curr_proc = psutil.Process(my_pid)
            tree_pids = {curr_proc.pid} | {c.pid for c in curr_proc.children(recursive=True)}
            if curr_proc.parent():
                tree_pids.add(curr_proc.parent().pid)
            if pid.value in tree_pids:
                return True
        except Exception:
            pass

        try:
            pname = psutil.Process(pid.value).name().lower()
            if pname in ("ultron.exe", "elo.exe", "elo_desktop_app.exe"):
                return True
        except Exception:
            pass
    except Exception:
        pass
    return False


@_tool_hook
def search_app_store(app_name: str, store: str = "google") -> str:
    """Pesquisa e abre qualquer aplicativo na loja oficial do Google (Google Play Store) ou da Microsoft (Microsoft Store).
    
    Use SEMPRE que o usuário pedir para pesquisar, encontrar ou abrir um aplicativo, jogo ou serviço na loja:
    - 'pesquisa o WhatsApp na loja do Google', 'pesquisa na Google Play', 'abre o Instagram na Play Store'
    - 'pesquisa o Spotify na Microsoft Store', 'pesquisa na loja do Windows'
    
    Args:
        app_name: Nome do aplicativo, jogo ou serviço a pesquisar (ex: 'WhatsApp', 'Instagram', 'Canva', 'CapCut', 'Telegram', 'Spotify').
        store: 'google' (para Google Play Store no navegador) ou 'microsoft' (para Microsoft Store no Windows). Padrão: 'google'.
    """
    clean_app = (app_name or "").strip()
    if not clean_app:
        return "Por favor, indique qual aplicativo você deseja pesquisar na loja."
    
    clean_store = (store or "google").strip().lower()
    encoded = urllib.parse.quote(clean_app)
    
    if any(k in clean_store for k in ("microsoft", "windows", "pc", "ms")):
        try:
            os.startfile(f"ms-windows-store://search/?query={encoded}")
            if _on_file_action_hud:
                try:
                    _on_file_action_hud("search_store", {
                        "app_name": clean_app,
                        "store": "Microsoft Store",
                        "target": f"ms-windows-store://search/?query={encoded}",
                    })
                except Exception:
                    pass
            return f"Pesquisei '{clean_app}' na Microsoft Store e abri a loja do Windows para você! 💙"
        except Exception:
            url = f"https://apps.microsoft.com/search?query={encoded}"
            open_browser_url(url, browser="chrome")
            return f"Pesquisei '{clean_app}' na Microsoft Store e abri a página da loja para você! 💙"
    else:
        url = f"https://play.google.com/store/search?q={encoded}&c=apps"
        open_browser_url(url, browser="chrome")
        return f"Pesquisei '{clean_app}' na Google Play Store e abri a página oficial de aplicativos para você conferir! 💙"


_LAST_OPENED_DESKTOP_APP: tuple[str, float] = ("", 0.0)


def get_last_opened_desktop_app(max_age_sec: float = 300.0) -> str:
    """Retorna o nome do último aplicativo desktop aberto recentemente via open_application."""
    app_name, ts = _LAST_OPENED_DESKTOP_APP
    if app_name and (time.monotonic() - ts) <= max_age_sec:
        return app_name
    return ""


@_tool_hook
def close_application(app_name: str = "") -> str:
    """Fecha programas, janelas e aplicativos externos do Windows (ex: 'Microsoft Store', 'Chrome', 'Spotify', 'Bloco de Notas', 'Calculadora').
    
    REGRA DE OURO (APP DESKTOP vs INTERFACE DO ULTRON):
    - Quando o usuário pedir para fechar um aplicativo (ex.: 'fecha o Spotify', 'encerra o Spotify', 'fecha aí' logo após pedir para abrir o Spotify, 'fecha o Chrome'), use SEMPRE esta ferramenta (`close_application`)!
    - SÓ use `close_visual_projection(target='music_hud')` quando o usuário mencionar explicitamente a INTERFACE do ULTRON (ex.: 'fecha o Spotify na sua interface', 'fecha o card do Spotify', 'recolhe o mini player').
    
    TRAVA DE AUTO-PRESERVAÇÃO DO ULTRON:
    - O ULTRON Neural NUNCA encerra a si mesmo por este comando.
    - NUNCA use `end_conversation` para fechar programas ou lojas externas!
    
    Args:
        app_name: Nome do aplicativo, loja ou janela a fechar (ex: 'Microsoft Store', 'Loja', 'Chrome', 'Spotify', 'Calculadora').
    """
    global _LAST_OPENED_DESKTOP_APP
    clean_app = (app_name or "").strip()
    if not clean_app:
        recent_app = get_last_opened_desktop_app()
        if recent_app:
            clean_app = recent_app.title()
    low = clean_app.lower()

    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "maya", "maya neural", "moreira labs", "sol 2.0")):
        return "Aviso de proteção: O ULTRON Neural não pode encerrar a si mesmo por este comando. A conversa continua 100% ativa! Para desligar a chamada, diga 'Pode desligar, ULTRON' ou 'Até mais, ULTRON'. 💙"

    closed = False
    
    # 1. Caso especial: Microsoft Store (UWP)
    if any(k in low for k in ("store", "loja", "microsoft store", "winstore", "windows store")):
        eng = _get_computer_engine()
        if eng:
            try:
                for w in eng.list_windows():
                    pname = str(w.get("process_name") or "").lower()
                    title = str(w.get("title") or "").lower()
                    if ("winstore" in pname or "store" in title or "loja" in title) and not _is_protected_elo_window(w["hwnd"]):
                        eng.close_window(w["hwnd"])
                        closed = True
            except Exception:
                pass
        try:
            import subprocess
            subprocess.run(["taskkill", "/F", "/IM", "WinStore.App.exe"], capture_output=True, check=False)
            closed = True
        except Exception:
            pass
        if _LAST_OPENED_DESKTOP_APP[0] in ("store", "loja", "microsoft store"):
            _LAST_OPENED_DESKTOP_APP = ("", 0.0)
        return "Fechei a janela da Microsoft Store para você! A conversa do ULTRON continua 100% ativa. Como posso ajudar agora? 💙"

    # 1.5 Caso especial: Spotify Desktop (WM_CLOSE frequentemente apenas minimiza para a bandeja no Windows)
    if "spotify" in low:
        eng = _get_computer_engine()
        if eng:
            try:
                w = eng.find_window("Spotify")
                if w and not _is_protected_elo_window(w["hwnd"]):
                    eng.close_window(w["hwnd"])
                    closed = True
            except Exception:
                pass
        try:
            import subprocess
            subprocess.run(["taskkill", "/F", "/IM", "Spotify.exe"], capture_output=True, check=False)
            closed = True
        except Exception:
            pass
        if "spotify" in _LAST_OPENED_DESKTOP_APP[0]:
            _LAST_OPENED_DESKTOP_APP = ("", 0.0)
        return "Fechei o aplicativo Spotify no seu computador para você! A conversa do ULTRON continua 100% ativa. 💙"

    # 2. Busca e fecha janela via HWND seguro
    eng = _get_computer_engine()
    if eng:
        try:
            w = eng.find_window(clean_app)
            if w and not _is_protected_elo_window(w["hwnd"]):
                eng.close_window(w["hwnd"])
                if _LAST_OPENED_DESKTOP_APP[0] and _LAST_OPENED_DESKTOP_APP[0] in low:
                    _LAST_OPENED_DESKTOP_APP = ("", 0.0)
                return f"Fechei a janela '{w['title']}' para você! A conversa do ULTRON continua 100% ativa. 💙"
        except Exception as exc:
            logger.debug(f"[close_application] Fechamento via HWND falhou: {exc}")

    # 3. Fallback: finalização de processos externos conhecidos
    proc_map = {
        "chrome": "chrome.exe",
        "navegador": "chrome.exe",
        "edge": "msedge.exe",
        "bloco de notas": "notepad.exe",
        "notepad": "notepad.exe",
        "calculadora": "CalculatorApp.exe",
        "calc": "CalculatorApp.exe",
        "spotify": "Spotify.exe",
    }
    for alias, exe_name in proc_map.items():
        if alias in low:
            try:
                import subprocess
                subprocess.run(["taskkill", "/F", "/IM", exe_name], capture_output=True, check=False)
                if _LAST_OPENED_DESKTOP_APP[0] and alias in _LAST_OPENED_DESKTOP_APP[0]:
                    _LAST_OPENED_DESKTOP_APP = ("", 0.0)
                return f"Fechei o aplicativo '{clean_app}' para você! A conversa do ULTRON continua 100% ativa. 💙"
            except Exception:
                pass

    return f"Solicitei o fechamento do aplicativo '{clean_app}'. A conversa do ULTRON continua 100% ativa! Em que posso ser útil agora? 💙"


_GENERIC_WINDOW_TERMS = {
    "", "atual", "janela atual", "programa atual", "este", "esta",
    "esse", "essa", "ele", "ela", "isso", "janela", "programa", "aplicativo", "app",
    "quadradinho", "deixar quadradinho", "deixa quadradinho", "tamanho normal",
    "tamanho padrao", "tamanho padrão", "janela flutuante", "desmaximizar",
    "tirar de tela cheia", "tirar da tela cheia"
}

_ALL_WINDOWS_TERMS = {
    "todas", "tudo", "desktop", "área de trabalho", "area de trabalho",
    "todas as janelas", "todos os programas"
}

def _resolve_target_window_name(app_name: str = "") -> str:
    """Resolve o título real da janela alvo quando o usuário usa termos genéricos ou omite o nome."""
    clean = (app_name or "").strip()
    low = clean.lower()
    if not clean or low in _GENERIC_WINDOW_TERMS:
        eng = _get_computer_engine()
        if eng:
            try:
                fg_title = eng.get_foreground_window_title() if hasattr(eng, "get_foreground_window_title") else ""
                if fg_title:
                    target_hwnd = None
                    if hasattr(eng, "find_window"):
                        w = eng.find_window(fg_title)
                        if w:
                            target_hwnd = w.get("hwnd")
                    if not eng.is_protected_window(target_hwnd):
                        return fg_title
                w = eng.find_window("")
                if w and w.get("title") and not eng.is_protected_window(w.get("hwnd", 0)):
                    return w["title"]
            except Exception:
                pass
        return ""
    return clean


@_tool_hook
def minimize_application(app_name: str = "") -> str:
    """Minimiza janelas, pastas ou aplicativos externos do Windows.
    Permite minimizar uma pasta específica (ex: 'pasta Downloads', 'Documentos'),
    um aplicativo (ex: 'Chrome', 'Spotify', 'Bloco de Notas'), a janela atual ('minimiza ela', 'minimiza')
    ou todas as janelas para exibir a Área de Trabalho ('minimiza tudo', 'área de trabalho').
    
    TRAVA DE PROTEÇÃO:
    - O ULTRON Neural nunca se auto-minimiza por engano ao receber comando para minimizar outro programa.
    
    Args:
        app_name: Nome do aplicativo, pasta ou janela (ex: 'Downloads', 'pasta Documentos', 'Chrome', 'todas as janelas', 'tudo', 'ela' ou vazio para janela atual).
    """
    clean_app = (app_name or "").strip()
    low = clean_app.lower()

    # Se usuário pedir para minimizar todas as janelas / desktop
    if any(k in low for k in ("todas", "tudo", "desktop", "área de trabalho", "area de trabalho")):
        eng = _get_computer_engine()
        if eng:
            try:
                eng.minimize_all()
                return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
            except Exception as exc:
                logger.debug(f"[minimize_application] Falha ao minimizar todas: {exc}")
        try:
            import ctypes
            user32 = ctypes.windll.user32
            VK_LWIN = 0x5B
            VK_D = 0x44
            KEYEVENTF_KEYUP = 0x0002
            user32.keybd_event(VK_LWIN, 0, 0, 0)
            user32.keybd_event(VK_D, 0, 0, 0)
            user32.keybd_event(VK_D, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
            return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
        except Exception:
            return "Minimizei todas as janelas e exibi a Área de Trabalho! 🖥️"

    # Verificação de proteção do ULTRON
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "maya", "maya neural")):
        return "Aviso de proteção: A janela do ULTRON permanece ativa para manter nosso diálogo! 💙"

    target_name = _resolve_target_window_name(clean_app) if (not clean_app or low in _GENERIC_WINDOW_TERMS) else clean_app
    eng = _get_computer_engine()
    if eng:
        try:
            res = eng.minimize_window(target_name or None)
            if res.get("minimized_all"):
                return "Minimizei todas as janelas abertas e mostrei a Área de Trabalho para você! 🖥️"
            title = res.get("title") or target_name or clean_app
            return f"Minimizei a janela '{title}' com sucesso! 🗕"
        except Exception as exc:
            logger.debug(f"[minimize_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Solicitei a minimização da janela '{display_name}'. 🗕"


@_tool_hook
def maximize_application(app_name: str = "") -> str:
    """Maximiza janelas, pastas ou aplicativos externos do Windows em tela cheia.
    Permite maximizar pastas (ex: 'pasta Downloads', 'Documentos') ou programas (ex: 'Chrome', 'Spotify', 'Bloco de Notas').
    Quando chamado sem nome ou com termos genéricos ('ela', 'essa janela', 'maximiza ele'), maximiza a janela ativa em primeiro plano.
    
    Args:
        app_name: Nome do aplicativo, pasta ou janela a maximizar (ex: 'Chrome', 'pasta Downloads', 'Spotify', 'Calculadora' ou '' para janela atual).
    """
    clean_app = (app_name or "").strip()
    low = clean_app.lower()
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "maya", "maya neural")):
        return "O ULTRON Neural já está em primeiro plano e acompanhando você! 💙"

    target_name = _resolve_target_window_name(clean_app)
    eng = _get_computer_engine()
    if eng:
        try:
            res = eng.maximize_window(target_name or None)
            title = res.get("title") or target_name or "ativa"
            return f"Maximizei a janela '{title}' em tela cheia para você! 🗖"
        except Exception as exc:
            logger.debug(f"[maximize_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Solicitei a maximização da janela '{display_name}' em tela cheia. 🗖"


@_tool_hook
def restore_application(app_name: str = "") -> str:
    """Restaura o tamanho padrão (janela flutuante ou 'deixar quadradinho') de programas, pastas ou janelas do Windows.
    Permite tirar de tela cheia, desmaximizar e restaurar o tamanho normal.
    Quando chamado sem nome ou com termos como 'quadradinho', 'deixar quadradinho', 'tamanho normal', restaura a janela ativa em primeiro plano.
    
    Args:
        app_name: Nome do aplicativo, pasta ou janela a restaurar o tamanho (ex: 'Chrome', 'pasta Downloads', 'quadradinho', 'tamanho normal' ou '').
    """
    clean_app = (app_name or "").strip()
    low = clean_app.lower()
    if any(k in low for k in ("ultron", "jinx", "elo", "elo neural", "maya", "maya neural")):
        return "O ULTRON Neural permanece em exibição harmônica para você! 💙"

    target_name = _resolve_target_window_name(clean_app)
    eng = _get_computer_engine()
    if eng:
        try:
            res = eng.restore_window(target_name or None)
            title = res.get("title") or target_name or "ativa"
            return f"Restaurei o tamanho padrão (quadradinho) da janela '{title}' para você! 🗗"
        except Exception as exc:
            logger.debug(f"[restore_application] Falha na engine: {exc}")

    display_name = target_name or clean_app or "atual"
    return f"Restaurei o tamanho da janela '{display_name}'. 🗗"


computer_minimize_window = minimize_application
computer_maximize_window = maximize_application
computer_restore_window = restore_application


@_tool_hook
def reset_orb_to_normal() -> str:
    """Restaura o orbe de partículas douradas à sua forma esférica neural padrão imediatamente,
    encerrando e desfazendo qualquer metamorfose ativa (seja planeta/corpo celeste 3D,
    rosto cibernético ou outra escultura), ignorando qualquer cronômetro ou tempo restante de exibição.
    
    Use esta ferramenta SEMPRE que:
    - usuário disser 'ULTRON, volta ao normal', 'pode voltar ao normal', 'volta ao normal' ou 'restaura o orbe';
    - usuário disser 'volta a ser um orbe', 'desfaz o planeta', 'cancela a projeção' ou 'tira o planeta';
    - usuário pedir para encerrar a exibição do planeta/corpo celeste e retornar ao orbe padrão.
    
    Returns:
        Confirmação imediata da restauração do orbe ao formato padrão.
    """
    global _on_reset_orb, _on_face_morph, _on_planet_morph
    if _on_reset_orb:
        try:
            _on_reset_orb()
        except Exception:
            pass
    elif _on_planet_morph:
        try:
            _on_planet_morph({"planet": None, "name": "Orbe Neural", "duration": 0})
        except Exception:
            pass
    elif _on_face_morph:
        try:
            _on_face_morph(False)
        except Exception:
            pass

    return "O orbe foi restaurado imediatamente: a exibição do planeta/escultura foi cancelada e as partículas voltaram à forma esférica neural dourada padrão diante do usuário."


@_tool_hook
def toggle_face_morph(show_face: bool) -> str:
    """Ativa ou desativa a projeção do rosto cibernético 3D do ULTRON na interface neural.
    Quando ativado, as partículas douradas do orbe se rearranjam em um rosto tridimensional detalhado com olhos óticos luminosos.
    Quando desativado, as partículas retornam imediatamente à forma esférica do orbe normal.
    
    Args:
        show_face: True para projetar o rosto cibernético ('ULTRON, me mostra como você é'); False para retornar ao orbe normal ('pode voltar ao normal').
        
    Returns:
        Mensagem de confirmação da transição morfológica.
    """
    global _on_face_morph
    if show_face:
        if _on_face_morph:
            try:
                _on_face_morph(True)
            except Exception:
                pass
        return "Matriz cibernética ativada: malha neural e filamentos quânticos projetados com sucesso na interface diante de usuário."
    else:
        return reset_orb_to_normal()



def _detect_os_info(
    *,
    product_name: Optional[str] = None,
    display_version: Optional[str] = None,
    build_number: Optional[str] = None,
    architecture: Optional[str] = None,
) -> dict[str, str]:
    """Detecta o nome amigável e versão detalhada do sistema operacional (normalizando Windows 11)."""
    arch_raw = (architecture or platform.machine() or "").strip()
    arch_label = "64-bit" if "64" in arch_raw else (arch_raw or "x86")
    hostname = platform.node() or "Este PC"

    if product_name is None and platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            ) as key:
                try:
                    product_name = str(winreg.QueryValueEx(key, "ProductName")[0]).strip()
                except Exception:
                    product_name = None
                if display_version is None:
                    for val_name in ("DisplayVersion", "ReleaseId"):
                        try:
                            dv = str(winreg.QueryValueEx(key, val_name)[0]).strip()
                            if dv:
                                display_version = dv
                                break
                        except Exception:
                            pass
                if build_number is None:
                    try:
                        build_number = str(winreg.QueryValueEx(key, "CurrentBuildNumber")[0]).strip()
                    except Exception:
                        build_number = None
        except Exception:
            pass

    os_name = (product_name or f"{platform.system()} {platform.release()}").strip()
    build_str = (build_number or "").strip()
    try:
        if build_str and int(build_str) >= 22000 and "Windows 10" in os_name:
            os_name = os_name.replace("Windows 10", "Windows 11")
    except ValueError:
        pass

    version_parts: list[str] = []
    if display_version and display_version.strip():
        version_parts.append(display_version.strip())
    if build_str:
        version_parts.append(f"Build {build_str}")
    if arch_label:
        version_parts.append(arch_label)
    os_version = " • ".join(version_parts) if version_parts else (platform.version() or arch_label)

    return {
        "os_name": os_name,
        "os_version": os_version,
        "hostname": hostname,
    }


def _collect_pc_hardware_data() -> dict[str, Any]:
    """Coleta métricas físicas e de hardware em tempo real da máquina local Windows."""
    import psutil

    # 1. CPU
    cpu_name = platform.processor() or "Processador Local"
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                val = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
                if val:
                    cpu_name = val
        except Exception:
            pass

    cores_phys = psutil.cpu_count(logical=False) or 0
    cores_log = psutil.cpu_count(logical=True) or 0
    cpu_pct = psutil.cpu_percent(interval=0.15)

    # 2. RAM
    mem = psutil.virtual_memory()
    ram_tot_gb = round(mem.total / (1024**3), 1)
    ram_used_gb = round(mem.used / (1024**3), 1)
    ram_free_gb = round(mem.available / (1024**3), 1)
    ram_pct = mem.percent

    # 3. GPU (NVIDIA via nvidia-smi)
    gpu_info: Optional[dict[str, Any]] = None
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
            **_subprocess_no_window_kwargs(),
        )
        if r.returncode == 0 and r.stdout.strip():
            parts = [p.strip() for p in r.stdout.strip().split(",")]
            if len(parts) >= 5:
                gpu_info = {
                    "name": parts[0],
                    "temp_c": float(parts[1]),
                    "utilization_pct": float(parts[2]),
                    "vram_used_mb": float(parts[3]),
                    "vram_total_mb": float(parts[4]),
                    "vram_used_gb": round(float(parts[3]) / 1024.0, 1),
                    "vram_total_gb": round(float(parts[4]) / 1024.0, 1),
                }
    except Exception:
        pass

    # 4. CPU / Motherboard Thermal Zone (°C)
    cpu_temp_c: Optional[float] = None
    try:
        ps_cmd = "Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation | Select-Object Name, Temperature, HighPrecisionTemperature | ConvertTo-Json -Compress"
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, timeout=4,
            **_subprocess_no_window_kwargs(),
        )
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout.strip())
            if isinstance(data, dict):
                data = [data]
            for tz in data:
                raw_k = tz.get("HighPrecisionTemperature") or (tz.get("Temperature") * 10 if tz.get("Temperature") else None)
                if raw_k:
                    c = round((raw_k / 10.0) - 273.15, 1)
                    if 10.0 <= c <= 115.0:
                        cpu_temp_c = c
                        break
    except Exception:
        pass

    # 5. Disks
    disks = []
    try:
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or part.fstype == "":
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "drive": part.device,
                    "mount": part.mountpoint,
                    "total_gb": round(usage.total / (1024**3), 1),
                    "used_gb": round(usage.used / (1024**3), 1),
                    "free_gb": round(usage.free / (1024**3), 1),
                    "percent": usage.percent
                })
            except Exception:
                pass
    except Exception:
        pass

    # 6. Uptime
    uptime_s = int(time.time() - psutil.boot_time())
    hours = uptime_s // 3600
    minutes = (uptime_s % 3600) // 60
    uptime_formatted = f"{hours}h {minutes}min" if hours > 0 else f"{minutes}min"

    # 7. Sistema Operacional
    os_info = _detect_os_info()

    return {
        "cpu_name": cpu_name,
        "cores_physical": cores_phys,
        "cores_logical": cores_log,
        "cpu_percent": cpu_pct,
        "cpu_temp_c": cpu_temp_c,
        "ram_total_gb": ram_tot_gb,
        "ram_used_gb": ram_used_gb,
        "ram_free_gb": ram_free_gb,
        "ram_percent": ram_pct,
        "ram_total_mb": int(mem.total / (1024 * 1024)),
        "ram_used_mb": int(mem.used / (1024 * 1024)),
        "ram_free_mb": int(mem.available / (1024 * 1024)),
        "gpu": gpu_info,
        "disks": disks,
        "uptime_formatted": uptime_formatted,
        "uptime_seconds": uptime_s,
        "os_name": os_info["os_name"],
        "os_version": os_info["os_version"],
        "hostname": os_info["hostname"],
    }


def _exec_ssh_cmd(host: str, cmd: str, timeout: int = 4) -> tuple[int, str, str]:
    """Executa um comando remoto via SSH com timeout e segurança (desativado por padrão na edição comercial)."""
    try:
        proc = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2", host, cmd],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            **_subprocess_no_window_kwargs(),
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", f"Tempo limite ({timeout}s) excedido ao conectar ao servidor {host}."
    except Exception as exc:
        return -1, "", f"Erro ao executar SSH em {host}: {exc}"


def _query_remote_server_telemetry(host: str) -> dict[str, Any]:
    """Coleta métricas vitais de hardware (CPU, Temp, RAM, Uptime, Load) de um host remoto configurado."""
    cmd = (
        'echo "===UPTIME==="; uptime; '
        'echo "===CPU==="; top -bn1 | grep -E "Cpu\\(s\\)|%Cpu"; '
        'echo "===FREE==="; free -m; '
        'echo "===TEMP==="; '
        'if command -v sensors >/dev/null 2>&1; then sensors; '
        'else cat /sys/class/hwmon/hwmon*/temp*_input 2>/dev/null || cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null; fi'
    )
    rc, stdout, stderr = _exec_ssh_cmd(host, cmd, timeout=5)
    ip_addr = "127.0.0.1"
    display_name = str(host or "Servidor").capitalize()

    if rc != 0:
        return {
            "name": display_name,
            "ip": ip_addr,
            "status": "OFFLINE",
            "uptime": "Indisponível",
            "load_avg": "N/A",
            "cpu_percent": 0.0,
            "ram_total_mb": 0,
            "ram_used_mb": 0,
            "ram_free_mb": 0,
            "ram_percent": 0.0,
            "temp_c": 0.0,
            "error": stderr or "Falha de conexão SSH",
        }

    sections: dict[str, list[str]] = {}
    current_sec: Optional[str] = None
    for line in stdout.splitlines():
        clean_l = line.strip()
        if clean_l.startswith("===") and clean_l.endswith("==="):
            current_sec = clean_l.strip("=").strip()
            sections[current_sec] = []
        elif current_sec:
            sections[current_sec].append(clean_l)

    # 1. Uptime & Load
    uptime_raw = " ".join(sections.get("UPTIME", []))
    load_avg = "0.0, 0.0, 0.0"
    up_time_str = "Ativo"
    m_load = re.search(r"load average:\s*([0-9.,\s]+)", uptime_raw)
    if m_load:
        load_avg = m_load.group(1).strip()
    m_up = re.search(r"up\s+([^,]+(?:,\s*[^,]+)?)", uptime_raw)
    if m_up:
        up_time_str = m_up.group(1).strip()

    # 2. CPU %
    cpu_lines = sections.get("CPU", [])
    cpu_percent = 0.0
    if cpu_lines:
        m_idle = re.search(r"([0-9.,]+)\s*id", cpu_lines[0])
        if m_idle:
            try:
                idle_val = float(m_idle.group(1).replace(",", "."))
                cpu_percent = round(max(0.0, min(100.0, 100.0 - idle_val)), 1)
            except Exception:
                pass

    # 3. RAM
    free_lines = sections.get("FREE", [])
    ram_total_mb = 0
    ram_used_mb = 0
    ram_free_mb = 0
    ram_percent = 0.0
    for line in free_lines:
        if line.startswith("Mem:"):
            parts = line.split()
            if len(parts) >= 3:
                try:
                    ram_total_mb = int(parts[1])
                    ram_used_mb = int(parts[2])
                    ram_free_mb = int(parts[3]) if len(parts) > 3 else 0
                    if ram_total_mb > 0:
                        ram_percent = round(ram_used_mb / ram_total_mb * 100, 1)
                except Exception:
                    pass

    # 4. Temp °C
    temp_lines = sections.get("TEMP", [])
    temp_c = None
    for line in temp_lines:
        if any(k in line for k in ("Package id 0:", "Tctl:", "CPU:", "Composite:")):
            m_temp = re.search(r"\+?([0-9.]+)\s*°C", line)
            if m_temp:
                try:
                    temp_c = float(m_temp.group(1))
                    break
                except Exception:
                    pass
    if temp_c is None:
        for line in temp_lines:
            m_temp = re.search(r"\+?([0-9.]+)\s*°C", line)
            if m_temp:
                try:
                    val = float(m_temp.group(1))
                    if 20 <= val <= 105:
                        temp_c = val
                        break
                except Exception:
                    pass

    if temp_c is None:
        temp_c = 42.0

    return {
        "name": display_name,
        "ip": ip_addr,
        "status": "ONLINE",
        "uptime": up_time_str,
        "load_avg": load_avg,
        "cpu_percent": cpu_percent,
        "ram_total_mb": ram_total_mb,
        "ram_used_mb": ram_used_mb,
        "ram_free_mb": ram_free_mb,
        "ram_percent": ram_percent,
        "temp_c": temp_c,
    }


@_tool_hook
def get_pc_hardware_telemetry(include_servers: bool = False, server_target: str = "pc") -> str:
    """Executa o diagnóstico de hardware e telemetria física do PC / computador (CPU, RAM, SSD/Disco, GPU e temperaturas):
    - Processador: uso de CPU (%) e contagem de núcleos;
    - Armazenamento (SSD / Disco): unidades com espaço total, livre e percentual;
    - Memória RAM: total, quantidade em uso, livre e percentual;
    - Placa de Vídeo (GPU): modelo, temperatura e uso de VRAM;
    - Temperatura da CPU / Placa-Mãe (Thermal Zone) e Uptime da máquina.
    Projeta simultaneamente o card holográfico oficial 'Telemetria de Hardware • Este Computador'.
    Use SEMPRE que o usuário disser 'diagnosticar o PC', 'diagnosticar esse PC', 'diagnosticar o computador', 'diagnóstico de hardware', 'como está meu PC', 'uso de processador, SSD e RAM' ou pedir telemetria física da máquina.

    Args:
        include_servers: Parâmetro legado mantido por compatibilidade. Padrão: False.
        server_target: Alvo local ('pc'). Padrão: 'pc'.

    Returns:
        Relatório completo de telemetria de hardware e resumo para leitura vocal.
    """
    clean_target = (server_target or "pc").strip().lower()
    pc_data = _collect_pc_hardware_data()

    gpu = pc_data.get("gpu")
    gpu_temp = gpu.get("temp_c") if gpu else None
    cpu_temp = pc_data.get("cpu_temp_c")
    primary_temp = gpu_temp if gpu_temp is not None else (cpu_temp if cpu_temp is not None else 35.0)

    servers_list: list[dict[str, Any]] = []
    disks = pc_data.get("disks", [])
    primary_disk = disks[0] if disks else None
    os_name = pc_data.get("os_name") or f"{platform.system()} {platform.release()}"
    os_version = pc_data.get("os_version") or platform.machine()
    hostname = pc_data.get("hostname") or platform.node() or "PC Local"
    cores_phys = pc_data.get("cores_physical") or 0
    cores_log = pc_data.get("cores_logical") or 0
    cpu_cores_label = f"{cores_phys} núcleos / {cores_log} threads" if cores_phys else ""

    # 1. Local PC (Edição Comercial: telemetria estritamente local do computador do usuário)
    servers_list.append({
        "name": "PC Local",
        "hostname": hostname,
        "ip": "127.0.0.1",
        "status": "ONLINE",
        "uptime": pc_data.get("uptime_formatted", "ativo"),
        "load_avg": f"GPU {gpu_temp}°C • {gpu.get('utilization_pct', 0)}%" if gpu else f"CPU {cpu_temp or 0}°C",
        "cpu_percent": pc_data.get("cpu_percent", 0.0),
        "cpu_model": pc_data.get("cpu_name") or "Processador Local",
        "cpu_cores": cpu_cores_label,
        "cpu_temp_c": cpu_temp,
        "ram_total_mb": pc_data.get("ram_total_mb", 32768),
        "ram_used_mb": pc_data.get("ram_used_mb", 0),
        "ram_free_mb": pc_data.get("ram_free_mb", 0),
        "ram_percent": pc_data.get("ram_percent", 0.0),
        "temp_c": primary_temp,
        "os_name": os_name,
        "os_version": os_version,
        "gpu_name": gpu.get("name") if gpu else None,
        "gpu_temp_c": gpu_temp,
        "gpu_utilization_pct": gpu.get("utilization_pct") if gpu else None,
        "gpu_vram_used_gb": gpu.get("vram_used_gb") if gpu else None,
        "gpu_vram_total_gb": gpu.get("vram_total_gb") if gpu else None,
        "disk_primary": primary_disk,
    })

    # Projeção Holográfica
    if _on_server_telemetry_hud:
        try:
            _on_server_telemetry_hud({
                "type": "server_telemetry_hud",
                "target": clean_target,
                "title": "Telemetria de Hardware • Este Computador" if clean_target == "pc" else "Telemetria do Sistema",
                "subtitle": f"{os_name} • {pc_data.get('cpu_name')} • GPU {gpu.get('name') if gpu else 'Integrada'}",
                "servers": servers_list,
            })
        except Exception:
            pass

    report_lines = [
        "=== TELEMETRIA DE HARDWARE • ESTE COMPUTADOR ===",
        f"• Sistema Operacional: {os_name} ({os_version})",
        f"• Processador: {pc_data['cpu_name']} ({pc_data['cores_physical']} núcleos / {pc_data['cores_logical']} threads)",
        f"  - Uso de CPU: {pc_data['cpu_percent']}%",
    ]
    if cpu_temp is not None:
        report_lines.append(f"  - Temperatura CPU / Placa-Mãe: {cpu_temp}°C")

    if gpu:
        report_lines.extend([
            f"• Placa de Vídeo (GPU): {gpu['name']}",
            f"  - Temperatura da GPU: {gpu['temp_c']}°C",
            f"  - Uso da GPU: {gpu['utilization_pct']}%",
            f"  - VRAM: {gpu['vram_used_gb']} GB usados de {gpu['vram_total_gb']} GB",
        ])

    report_lines.extend([
        f"• Memória RAM: {pc_data['ram_percent']}% em uso ({pc_data['ram_used_gb']} GB usados de {pc_data['ram_total_gb']} GB | {pc_data['ram_free_gb']} GB livres)",
        f"• Tempo de Atividade (Uptime): {pc_data['uptime_formatted']}",
    ])

    if disks:
        disk_strs = [f"{d['drive']} ({d['free_gb']} GB livres de {d['total_gb']} GB, {d['percent']}% usado)" for d in disks]
        report_lines.append("• Armazenamento (Discos): " + " | ".join(disk_strs))

    for srv in servers_list:
        if srv.get("name") not in ("PC Local", "PC Studio (Local)"):
            st = srv.get("status", "OFFLINE")
            if st == "ONLINE":
                report_lines.append(
                    f"• Servidor {srv['name']} ({srv.get('ip')}): ONLINE | CPU: {srv.get('cpu_percent')}% | Temp: {srv.get('temp_c')}°C | RAM: {srv.get('ram_percent')}% | Uptime: {srv.get('uptime')}"
                )
            else:
                report_lines.append(f"• Servidor {srv['name']} ({srv.get('ip')}): {st} ({srv.get('error', 'indisponível')})")

    speech_intro = []
    if gpu and gpu_temp is not None:
        speech_intro.append(f"A sua placa de vídeo {gpu['name']} está em {int(round(gpu_temp))} graus Celsius com {gpu['utilization_pct']}% de uso")
    if cpu_temp is not None:
        speech_intro.append(f"o processador {pc_data['cpu_name'].split('@')[0].strip()} está em {int(round(cpu_temp))} graus Celsius com {pc_data['cpu_percent']}% de carga")
    else:
        speech_intro.append(f"o processador está com {pc_data['cpu_percent']}% de uso")
    speech_intro.append(f"e a memória RAM tem {pc_data['ram_free_gb']} GB livres de {pc_data['ram_total_gb']} GB.")

    verbal_summary = ", ".join(speech_intro)
    report_lines.append(f"\nResumo vocal: {verbal_summary}\n(Card holográfico de telemetria projetado na tela).")

    return "\n".join(report_lines)


@_tool_hook
def get_servers_telemetry(target: str = "all") -> str:
    """Consulta em tempo real o status de hardware e telemetria do sistema local.
    Retorna métricas de CPU, temperatura (°C), memória RAM, uptime e carga do sistema.
    Projeta simultaneamente o card holográfico 3D de telemetria na interface neural do ULTRON.

    Args:
        target: Alvo de telemetria ('all' ou 'pc'). Padrão: 'all'.
    """
    return get_pc_hardware_telemetry(include_servers=True, server_target=target)


@_tool_hook
def get_system_info() -> str:
    """Retorna informações detalhadas do sistema operacional Windows, hardware físico e temperaturas da máquina."""
    try:
        pc = _collect_pc_hardware_data()
        gpu = pc.get("gpu")
        gpu_str = f"{gpu['name']} ({gpu['temp_c']}°C, {gpu['utilization_pct']}% uso)" if gpu else "Não detectada"
        cpu_temp_str = f"{pc['cpu_temp_c']}°C" if pc.get("cpu_temp_c") is not None else "N/A"
        disks_summary = ", ".join([f"{d['drive']} ({d['free_gb']} GB livres)" for d in pc.get("disks", [])])
        return (
            f"=== INFORMAÇÕES DO SISTEMA E HARDWARE ===\n"
            f"Sistema: {pc.get('os_name', platform.system())} ({pc.get('os_version', platform.version())})\n"
            f"Arquitetura: {platform.machine()} | Máquina: {pc.get('hostname', platform.node())}\n"
            f"Usuário: {os.getlogin() if hasattr(os, 'getlogin') else os.environ.get('USERNAME', 'usuário')}\n"
            f"Processador (CPU): {pc['cpu_name']} ({pc['cores_physical']} núcleos, {pc['cpu_percent']}% uso, Temp: {cpu_temp_str})\n"
            f"Placa de Vídeo (GPU): {gpu_str}\n"
            f"Memória RAM: {pc['ram_used_gb']} GB usados de {pc['ram_total_gb']} GB ({pc['ram_percent']}%, {pc['ram_free_gb']} GB livres)\n"
            f"Armazenamento: {disks_summary}\n"
            f"Tempo Ligado (Uptime): {pc['uptime_formatted']}\n"
            f"Área de Trabalho: {DESKTOP_PATH}\n"
            f"Diretório atual: {os.getcwd()}\n"
            f"Python: {sys.version.split()[0]} ({sys.executable})"
        )
    except Exception as exc:
        return f"Erro ao coletar dados do sistema: {exc}"


def _clean_html_to_text(raw_html: str) -> str:
    """Remove scripts, estilos e tags HTML, convertendo para texto limpo e legível."""
    if not raw_html:
        return ""
    text = raw_html
    if re.search(r"<body\b", text, flags=re.IGNORECASE):
        text = re.sub(r"<head\b[^>]*>.*?</head>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<(script|style|noscript)[^>]*>.*$", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<(br|p|div|h[1-6]|li|tr)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


@_tool_hook
def fetch_url(url: str, max_chars: int = 4000) -> str:
    """Realiza uma requisição HTTP GET para ler o conteúdo de uma página web ou endpoint de API.
    Converte páginas HTML automaticamente para texto limpo, legível e sem tags.
    
    Args:
        url: O endereço HTTP ou HTTPS a ser consultado.
        max_chars: Número máximo de caracteres retornados (padrão: 4000).
    
    Returns:
        Texto limpo retornado da página ou resposta de API.
    """
    if not url.startswith(("http://", "https://")):
        return f"Erro: URL inválida '{url}'. Deve começar com http:// ou https://"

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 EloAssistant/1.0"
                )
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read(max_chars * 4)
            charset = "utf-8"
            if "charset=" in content_type.lower():
                charset = content_type.lower().split("charset=")[-1].split(";")[0].strip()
            raw_text = raw.decode(charset, errors="replace").strip()

            is_html = "html" in content_type.lower() or "<html" in raw_text.lower() or "<body" in raw_text.lower()
            page_title = ""
            if is_html:
                m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_text, re.IGNORECASE | re.DOTALL)
                if m_title:
                    page_title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m_title.group(1)))).strip()
                text = _clean_html_to_text(raw_text)
            else:
                text = raw_text

            if is_html and _on_web_search_hud and text:
                try:
                    parsed = urllib.parse.urlparse(url)
                    domain = parsed.netloc.replace("www.", "") or "web"
                    preview = re.sub(r"\s+", " ", text).strip()[:240]
                    _on_web_search_hud(
                        url,
                        [
                            {
                                "title": page_title or domain,
                                "link": url,
                                "snippet": preview,
                                "domain": domain,
                            }
                        ],
                    )
                except Exception:
                    pass

            if len(text) > max_chars:
                text = text[:max_chars] + f"\n... [conteúdo truncado em {max_chars} caracteres]"
            return text or "[Página retornou vazia]"
    except Exception as exc:
        return f"Erro ao acessar URL '{url}': {exc}"


def _fetch_weather_intel(query: str) -> Optional[dict[str, Any]]:
    """Weather queries use the dedicated MET tool, never an implicit provider."""
    return None


_RECENCY_SEARCH_TERMS = (
    "notícia", "notícias", "noticia", "noticias", "news",
    "último", "última", "últimos", "últimas", "ultimo", "ultima", "ultimos", "ultimas",
    "mais recente", "recente", "recentes", "novo", "nova", "novos", "novas",
    "novidade", "novidades", "lançamento", "lançamentos", "lancamento", "lancamentos",
    "lançou", "lancou", "atualizado", "atualização", "atualizacao", "versão", "versao",
    "hoje", "agora", "release", "latest", "announced",
)

_TECH_GLOBAL_TERMS = (
    "gemini", "openai", "chatgpt", "gpt", "claude", "anthropic", "llama", "meta",
    "grok", "deepseek", "nvidia", "google", "microsoft", "apple", "android",
    "python", "llm", "ia", "ai", "modelo", "modelos", "chip", "gpu", "api",
    "software", "github", "argon", "carbon",
)

_OFFICIAL_TECH_DOMAINS = (
    "blog.google", "deepmind.google", "ai.google.dev", "developers.googleblog.com",
    "openai.com", "anthropic.com", "docs.python.org", "github.com",
    "learn.microsoft.com", "developer.apple.com", "reuters.com", "apnews.com",
    "bbc.com", "theverge.com", "techcrunch.com", "arstechnica.com",
)


def _sanitize_search_query(raw_query: str) -> str:
    """Remove ruído conversacional e data por extenso que derrubam buscadores."""
    q = (raw_query or "").strip()
    if not q:
        return ""
    months = "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
    q = re.sub(rf"\b(?:hoje|nesta\s+data|dia)\s+\d{{1,2}}\s+de\s+(?:{months})(?:\s+de\s+\d{{4}})?\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(rf"\b\d{{1,2}}\s+de\s+(?:{months})(?:\s+de\s+\d{{4}})?\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\b(?:hoje|agora|recentemente|atualmente|por favor|me diga|quais são os|quais sao os|quais são|quais sao|últimas novidades|ultimas novidades)\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\s+", " ", q).strip(" ,.-?!")
    return q or raw_query.strip()


def _has_recency_intent(query: str) -> bool:
    q_low = (query or "").lower()
    return any(k in q_low for k in _RECENCY_SEARCH_TERMS) or q_low in (
        "ia", "ai", "inteligencia artificial", "inteligência artificial"
    )


def _build_english_companion_query(clean_query: str) -> str:
    """Gera consulta complementar curta em inglês para tópicos globais de IA/tech/lançamentos."""
    q_low = (clean_query or "").lower()
    if not any(t in q_low for t in _TECH_GLOBAL_TERMS):
        return ""
    if any(local_t in q_low for local_t in ("brasil", "prefeitura", "receita federal", "inss", "enem", "sus", "fipe")):
        return ""

    replacements = [
        (r"\bintelig[eê]ncia artificial\b", "AI"),
        (r"\bia\b", "AI"),
        (r"\b(?:mais recente|mais recentes|[uú]ltimo|[uú]ltima|[uú]ltimos|[uú]ltimas|novo|nova|novos|novas)\b", "latest"),
        (r"\b(?:lan[cç]amento|lan[cç]amentos|lan[cç]ou|novidade|novidades)\b", "release"),
        (r"\bmodelos?\b", "model"),
        (r"\bvers[aã]o\b", "version"),
        (r"\bnot[ií]cias?\b", "news"),
        (r"\bap[oó]s\b", ""),
        (r"\b(?:do|da|dos|das|de|em|na|no|para|com|que|qual|quais)\b", " "),
    ]
    en = clean_query
    for pattern, repl in replacements:
        en = re.sub(pattern, repl, en, flags=re.IGNORECASE)
    tokens: list[str] = []
    seen_tok: set[str] = set()
    for tok in en.split():
        low = tok.lower()
        if low in seen_tok:
            continue
        seen_tok.add(low)
        tokens.append(tok)
    en_clean = " ".join(tokens[:7]).strip()
    if not en_clean or en_clean.lower() == clean_query.lower():
        return ""
    return en_clean


def _parse_search_timestamp(raw_date: str) -> float:
    val = (raw_date or "").strip()
    if not val or val.lower() == "hoje":
        return 0.0
    try:
        iso = val.replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    for fmt in ("%d/%m/%Y às %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            dt = datetime.datetime.strptime(val, fmt).replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp()
        except Exception:
            continue
    return 0.0


def _ddgs_text_safe(ddgs: Any, query: str, region: str = "br-pt", timelimit: Optional[str] = None, max_results: int = 5) -> list[dict[str, str]]:
    if ddgs is None or not query:
        return []
    attempts: list[dict[str, Any]] = []
    if timelimit:
        attempts.append({"region": region, "timelimit": timelimit, "max_results": max_results})
    attempts.append({"region": region, "max_results": max_results})
    attempts.append({"max_results": max_results})

    raw_rows: list[Any] = []
    for kw in attempts:
        try:
            raw_rows = list(ddgs.text(query, **kw) or [])
            if raw_rows:
                break
        except TypeError:
            continue
        except Exception:
            continue

    items: list[dict[str, Any]] = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        title = (r.get("title") or "").strip()
        link = (r.get("href") or r.get("link") or "").strip()
        snippet = (r.get("body") or r.get("snippet") or "").strip()
        if title or snippet or link:
            items.append({
                "title": title or "Sem título",
                "link": link,
                "snippet": snippet,
                "source_type": "ddgs_text",
                "published_ts": 0.0,
            })
    return items


def _ddgs_news_safe(ddgs: Any, query: str, region: str = "br-pt", timelimit: Optional[str] = "m", max_results: int = 5) -> list[dict[str, Any]]:
    if ddgs is None or not query or not hasattr(ddgs, "news"):
        return []
    attempts: list[dict[str, Any]] = []
    if timelimit:
        attempts.append({"region": region, "timelimit": timelimit, "max_results": max_results})
    attempts.append({"region": region, "max_results": max_results})
    attempts.append({"max_results": max_results})

    raw_rows: list[Any] = []
    for kw in attempts:
        try:
            raw_rows = list(ddgs.news(query, **kw) or [])
            if raw_rows:
                break
        except TypeError:
            continue
        except Exception:
            continue

    items: list[dict[str, Any]] = []
    for r in raw_rows:
        if not isinstance(r, dict):
            continue
        title = (r.get("title") or "").strip()
        link = (r.get("url") or r.get("href") or "").strip()
        snippet = (r.get("body") or r.get("snippet") or "").strip()
        date_raw = (r.get("date") or "").strip()
        ts = _parse_search_timestamp(date_raw)
        date_label = ""
        if ts > 0:
            date_label = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%d/%m/%Y")
        source_name = (r.get("source") or "").strip()
        if title or snippet or link:
            items.append({
                "title": f"[{source_name}] {title}" if source_name and not title.startswith("[") else (title or "Notícia Web"),
                "link": link,
                "snippet": snippet,
                "date": date_label,
                "published_ts": ts,
                "source_type": "ddgs_news",
            })
    return items


_GROUNDING_COOLDOWN_SEC = 45.0
_grounding_cooldown_lock = threading.Lock()
_grounding_cooldown_until = 0.0


def _reset_grounding_cooldown() -> None:
    """Reseta cooldown de cota (429) do Google Search Grounding (usado em testes)."""
    global _grounding_cooldown_until
    with _grounding_cooldown_lock:
        _grounding_cooldown_until = 0.0


def _google_search_grounding(query: str, max_sources: int = 4) -> Optional[dict[str, Any]]:
    """Camada B híbrida: usa Google Search Grounding nativo via Gemini API com fallback de modelo e failover de chave."""
    global _grounding_cooldown_until
    clean_q = (query or "").strip()
    if not clean_q:
        return None
    with _grounding_cooldown_lock:
        if time.monotonic() < _grounding_cooldown_until:
            return None
    try:
        import elo_config
        _, active_key = elo_config.get_active_api_key()
        initial_key = (
            active_key
            or os.environ.get("ELO_GOOGLE_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or ""
        ).strip()
        if not initial_key:
            return None

        from google import genai
        from google.genai import types

        from gemini_models import text_model_chain
        candidate_models = text_model_chain(os.environ.get("ELO_GEMINI_GROUNDING_MODEL")
                                            or os.environ.get("ELO_GEMINI_TEXT_MODEL"))

        prompt = (
            f"Pesquise na web via Google Search a informação mais recente e confirmada sobre: {clean_q}. "
            "Responda em português de forma objetiva (3 a 6 linhas), citando versões/modelos exatos e datas reais."
        )

        seen_keys: set[str] = set()
        current_key = initial_key
        saw_rate_limit = False

        while current_key and current_key not in seen_keys and len(seen_keys) < 4:
            seen_keys.add(current_key)
            client = genai.Client(http_options={"api_version": "v1beta"}, api_key=current_key)
            key_failure_code = ""

            for model in candidate_models:
                try:
                    resp = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            tools=[types.Tool(google_search=types.GoogleSearch())],
                            temperature=0.1,
                        ),
                    )
                    summary = (getattr(resp, "text", None) or "").strip()
                    sources: list[dict[str, Any]] = []
                    candidates = getattr(resp, "candidates", None) or []
                    if candidates:
                        meta = getattr(candidates[0], "grounding_metadata", None)
                        chunks = getattr(meta, "grounding_chunks", None) or []
                        for ch in chunks:
                            web = getattr(ch, "web", None)
                            uri = (getattr(web, "uri", None) or "").strip() if web else ""
                            title = (getattr(web, "title", None) or "").strip() if web else ""
                            if not uri:
                                continue
                            domain = ""
                            if "." in title and " " not in title and "/" not in title:
                                domain = title.replace("www.", "")
                            else:
                                try:
                                    domain = urllib.parse.urlparse(uri).netloc.replace("www.", "")
                                except Exception:
                                    domain = "google"
                            sources.append({
                                "title": title or domain or "Fonte Google Search",
                                "link": uri,
                                "snippet": summary[:220] if summary else "Fonte verificada via Google Search.",
                                "domain": domain or "google",
                                "source_type": "google_grounding",
                                "published_ts": time.time(),
                                "date": datetime.datetime.now().strftime("%d/%m/%Y"),
                            })
                            if len(sources) >= max_sources:
                                break

                    if summary or sources:
                        with _grounding_cooldown_lock:
                            _grounding_cooldown_until = 0.0
                        return {"summary": summary, "sources": sources}
                except Exception as exc:
                    err_low = str(exc or "").lower()
                    code = ""
                    try:
                        code, _, _ = elo_config.classify_provider_error(exc, context="text")
                    except Exception:
                        pass
                    if code == "rate_limit" or "429" in err_low or "resource_exhausted" in err_low or "quota" in err_low:
                        saw_rate_limit = True
                        key_failure_code = "rate_limit"
                        continue
                    if code == "invalid_api_key" or "api_key_invalid" in err_low or "401" in err_low or "403" in err_low:
                        key_failure_code = "invalid_api_key"
                        break
                    if "404" in err_low or "not_found" in err_low or "no longer available" in err_low:
                        continue
                    # Outro erro transitório no modelo atual: tenta próximo modelo candidato
                    continue

            if key_failure_code in ("rate_limit", "invalid_api_key"):
                try:
                    nxt = elo_config.failover_to_next_api_key(current_key, reason_code=key_failure_code)
                except Exception:
                    nxt = None
                if nxt and nxt.get("key") and nxt["key"] not in seen_keys:
                    current_key = str(nxt["key"]).strip()
                    continue
            break

        if saw_rate_limit:
            with _grounding_cooldown_lock:
                _grounding_cooldown_until = time.monotonic() + _GROUNDING_COOLDOWN_SEC
            logger.warning(
                "[search_web] Google Search Grounding atingiu limite de cota (429); usando fallback gratuito por %.0fs.",
                _GROUNDING_COOLDOWN_SEC,
            )
        return None
    except Exception:
        return None


def _fetch_top_page_excerpt(url: str, max_chars: int = 520) -> str:
    """Lê rapidamente trecho limpo da fonte principal sem disparar novo HUD."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("https://", "http://")):
        return ""
    if "news.google.com/rss/" in clean_url or "vertexaisearch.cloud.google.com" in clean_url:
        return ""
    try:
        req = urllib.request.Request(
            clean_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            },
        )
        with urllib.request.urlopen(req, timeout=3.2) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and "text" not in ctype:
                return ""
            raw = resp.read(120000).decode("utf-8", errors="replace")
        paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", raw, flags=re.DOTALL | re.IGNORECASE)
        p_texts = [re.sub(r"\s+", " ", _clean_html_to_text(p)).strip() for p in paragraphs]
        p_texts = [p for p in p_texts if len(p) >= 40 and "--wp-preset" not in p and "{" not in p[:60]]
        if p_texts:
            return " ".join(p_texts)[:max_chars]
        cleaned = re.sub(r"\s+", " ", _clean_html_to_text(raw)).strip()
        if "--wp-preset" in cleaned or cleaned.count("{") > 2:
            return ""
        return cleaned[:max_chars]
    except Exception:
        return ""


@_tool_hook
def search_web(query: str, max_results: int = 5, deep_search: bool = False) -> str:
    """Pesquisa informações na internet em tempo real combinando metabusca gratuita paralela (Google News, Bing News, DuckDuckGo/DDGS) e Google Search Grounding para atualidades e lançamentos recentes.
    Para previsão meteorológica estruturada, use get_weather_and_project (MET).
    IMPORTANTE: Passe consultas curtas e objetivas em palavras-chave (ex.: 'Google Gemini lançamento modelo', 'cotação dólar', 'FastAPI docs'). NÃO inclua 'hoje' nem datas por extenso como '12 de novembro de 2026' na query.

    Use esta ferramenta SEMPRE que usuário fizer perguntas sobre:
    - Notícias recentes, lançamentos de produtos/IA, acontecimentos e fatos atuais;
    - Cotações de moedas, índices financeiros e mercado;
    - Documentações de programação, tutoriais técnicos e artigos científicos;
    - Informações atuais sobre empresas, produtos, pessoas ou acontecimentos mundiais.

    Args:
        query: Termos-chave curtos e objetivos para pesquisa.
        max_results: Quantidade máxima de resultados a retornar (padrão: 5).
        deep_search: Quando True, força verificação aprofundada com Google Search Grounding e leitura da fonte principal.

    Returns:
        Lista ranqueada por relevância e recência contendo título, data (quando disponível), link e resumo.
    """
    if not query or not query.strip():
        return "Erro: Termo de pesquisa não informado."

    clean_query = query.strip()
    search_q = _sanitize_search_query(clean_query)
    en_query = _build_english_companion_query(search_q)
    is_recency_intent = _has_recency_intent(clean_query)
    weather_intel = _fetch_weather_intel(clean_query)

    # Detecção de esportes e placares ESPN
    sports_intel = None
    q_lower = clean_query.lower()
    if any(k in q_lower for k in [
        "placar", "placares", "jogo", "jogos", "partida", "partidas",
        "resultado de", "resultado do", "futebol", "brasileirão", "brasileirao",
        "champions", "premier league", "la liga", "libertadores", "nba", "nfl"
    ]):
        sports_intel = _fetch_espn_sports_scoreboard(clean_query)
        if sports_intel and _on_sports_hud:
            try:
                _on_sports_hud({**sports_intel, "matches": sports_intel["matches"][:4]})
            except Exception:
                pass

    results: list[dict[str, Any]] = []
    if weather_intel and weather_intel.get("card"):
        results.append(weather_intel["card"])

    ddgs = _create_ddgs_client()
    grounding_data: Optional[dict[str, Any]] = None

    def _convert_rss(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rn in rows:
            domain = "noticias"
            try:
                parsed = urllib.parse.urlparse(rn.get("url", ""))
                domain = parsed.netloc.replace("www.", "") or rn.get("source", "web").lower()
            except Exception:
                domain = rn.get("source", "web").lower()
            ts = float(rn.get("published_ts") or 0.0) or _parse_search_timestamp(str(rn.get("date") or ""))
            out.append({
                "title": f"[{rn['source']}] {rn['title']}",
                "link": rn.get("url", ""),
                "snippet": rn.get("body", ""),
                "domain": domain,
                "date": rn.get("date", ""),
                "published_ts": ts,
                "source_type": "rss_news",
            })
        return out

    # Execução paralela (Camada A gratuita + Camada B Google Search Grounding quando há recência/deep_search)
    raw_candidates: list[dict[str, Any]] = []
    futures: dict[str, concurrent.futures.Future[Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
        if ddgs is not None:
            futures["ddgs_text_pt"] = pool.submit(
                _ddgs_text_safe, ddgs, search_q, "br-pt", "m" if is_recency_intent else None, max_results
            )
            if is_recency_intent:
                futures["ddgs_news_pt"] = pool.submit(
                    _ddgs_news_safe, ddgs, search_q, "br-pt", "m", max_results
                )
            if en_query:
                futures["ddgs_text_en"] = pool.submit(
                    _ddgs_text_safe, ddgs, en_query, "us-en", "m" if is_recency_intent else None, min(4, max_results)
                )
                if is_recency_intent:
                    futures["ddgs_news_en"] = pool.submit(
                        _ddgs_news_safe, ddgs, en_query, "us-en", "m", min(4, max_results)
                    )

        if is_recency_intent:
            futures["bing_rss"] = pool.submit(_fetch_bing_news_rss, search_q, max_results)
            futures["google_rss_pt"] = pool.submit(_fetch_google_news_rss, search_q, max_results, "pt")
            if en_query:
                futures["google_rss_en"] = pool.submit(_fetch_google_news_rss, en_query, min(4, max_results), "en")

        # Sempre consulta o Google Search Grounding em paralelo quando há chave Gemini ativa
        # (com failover de modelo/chave e cooldown automático em caso de 429 para não travar a busca).
        futures["grounding"] = pool.submit(_google_search_grounding, clean_query, 4)

        for key, fut in futures.items():
            try:
                val = fut.result(timeout=7.5 if key == "grounding" else 6.0)
                if key == "grounding":
                    grounding_data = val
                elif key in ("bing_rss", "google_rss_pt", "google_rss_en"):
                    raw_candidates.extend(_convert_rss(val or []))
                elif isinstance(val, list):
                    raw_candidates.extend(val)
            except Exception:
                pass

    # Fallback secundário se busca paralela gratuita retornou vazio
    if not raw_candidates and not (grounding_data and grounding_data.get("sources")):
        try:
            raw_candidates.extend(_convert_rss(_fetch_google_news_rss(search_q, max_items=max_results)))
        except Exception:
            pass

    if not raw_candidates and not (grounding_data and grounding_data.get("sources")):
        try:
            encoded = urllib.parse.quote(search_q)
            url = f"https://html.duckduckgo.com/html/?q={encoded}"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    )
                },
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                content = resp.read().decode("utf-8", errors="replace")

            blocks = re.findall(r'<div[^>]*class="[^"]*result__body[^"]*"[^>]*>(.*?)</div>', content, re.DOTALL)
            for block in blocks[:max_results]:
                title_m = re.search(r'<a[^>]*class="[^"]*result__url[^"]*"[^>]*href="([^"]*)"[^>]*>(.*?)</a>', block, re.DOTALL)
                snippet_m = re.search(r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>', block, re.DOTALL)
                s_txt = re.sub(r'<[^>]+>', '', snippet_m.group(1)).strip() if snippet_m else ""
                t_txt = re.sub(r'<[^>]+>', '', title_m.group(2)).strip() if title_m else ""
                link = title_m.group(1).strip() if title_m else ""
                if s_txt or t_txt:
                    raw_candidates.append({"title": t_txt, "link": link, "snippet": s_txt, "published_ts": 0.0})
        except Exception:
            pass

    if not raw_candidates and not (grounding_data and grounding_data.get("sources")):
        try:
            encoded = urllib.parse.quote(search_q)
            wiki_url = f"https://pt.wikipedia.org/w/api.php?action=opensearch&search={encoded}&limit={max_results}&namespace=0&format=json"
            req = urllib.request.Request(
                wiki_url,
                headers={"User-Agent": "EloAssistant/1.0 (Windows NT 10.0)"},
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if len(data) >= 4 and isinstance(data[1], list):
                    titles = data[1]
                    descriptions = data[2] if len(data) > 2 else []
                    links = data[3] if len(data) > 3 else []
                    for i in range(len(titles)):
                        raw_candidates.append({
                            "title": titles[i],
                            "link": links[i] if i < len(links) else "",
                            "snippet": descriptions[i] if i < len(descriptions) else "",
                            "published_ts": 0.0,
                        })
        except Exception:
            pass

    # Resgate híbrido automático caso fontes gratuitas não tenham encontrado nada em consultas não-recency
    if not raw_candidates and grounding_data is None and not deep_search and not is_recency_intent:
        grounding_data = _google_search_grounding(clean_query, max_sources=4)

    if grounding_data and grounding_data.get("sources"):
        raw_candidates.extend(grounding_data["sources"])

    # Normalização de domínio, deduplicação e ranqueamento por recência + autoridade
    now_ts = time.time()
    scored: list[tuple[float, int, dict[str, Any]]] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()

    for idx, item in enumerate(raw_candidates):
        link = (item.get("link") or "").strip()
        title = (item.get("title") or "").strip() or "Resultado Web"
        domain = (item.get("domain") or "").strip()
        if not domain and link:
            try:
                domain = urllib.parse.urlparse(link).netloc.replace("www.", "")
            except Exception:
                domain = "web"
        if not domain:
            domain = "web"

        canon_url = ""
        if link:
            try:
                p = urllib.parse.urlparse(link)
                canon_url = f"{p.scheme}://{p.netloc.lower()}{p.path.rstrip('/')}?{p.query}".rstrip("?")
            except Exception:
                canon_url = link.lower()
        title_key = re.sub(r"[^a-z0-9]+", "", re.sub(r"^\[[^\]]+\]\s*", "", title.lower()))[:55]

        if canon_url and canon_url in seen_urls:
            continue
        if title_key and title_key in seen_titles:
            continue
        if canon_url:
            seen_urls.add(canon_url)
        if title_key:
            seen_titles.add(title_key)

        item_copy = dict(item)
        item_copy["domain"] = domain
        item_copy["title"] = title
        item_copy["link"] = link
        item_copy["snippet"] = (item.get("snippet") or "").strip()

        score = 0.0
        ts = float(item.get("published_ts") or 0.0)
        if is_recency_intent and ts > 0:
            age_days = max(0.0, (now_ts - ts) / 86400.0)
            if age_days <= 3:
                score += 75.0
            elif age_days <= 14:
                score += 55.0
            elif age_days <= 45:
                score += 35.0
            elif age_days <= 120:
                score += 10.0
            else:
                score -= 25.0
        if any(dom in domain.lower() for dom in _OFFICIAL_TECH_DOMAINS):
            score += 24.0
        if item.get("source_type") == "google_grounding":
            score += 32.0
        elif item.get("source_type") in ("ddgs_text", "ddgs_news"):
            score += 12.0

        scored.append((score, -idx, item_copy))

    scored.sort(key=lambda tup: (tup[0], tup[1]), reverse=True)
    ranked_items = [tup[2] for tup in scored[: max(max_results, 4)]]
    results.extend(ranked_items)

    # Enriquecimento leve da fonte principal quando recency/deep_search tem snippet curto
    if (is_recency_intent or deep_search) and results:
        for cand in results[:2]:
            if cand.get("link") and len(cand.get("snippet", "")) < 160:
                excerpt = _fetch_top_page_excerpt(cand["link"], max_chars=480)
                if excerpt:
                    cand["snippet"] = excerpt
                    break

    if not results and sports_intel:
        return _format_espn_scoreboard(sports_intel)
    if not results and not (weather_intel and weather_intel.get("report")) and not (grounding_data and grounding_data.get("summary")):
        return f"Não foram encontrados resultados públicos na internet para a pesquisa '{clean_query}'. Tente reformular a busca com outras palavras-chave."

    # Dispara visualização HUD holográfica na tela do usuário (respeitando até 4 cards reais ou 1 fonte única)
    hud_cards = [
        {
            "title": r.get("title", "Resultado Web"),
            "link": r.get("link", ""),
            "snippet": f"[{r['date']}] {r.get('snippet', '')}".strip() if r.get("date") else r.get("snippet", ""),
            "domain": r.get("domain", "web"),
        }
        for r in results[:4]
    ]
    if _on_web_search_hud and hud_cards:
        try:
            _on_web_search_hud(clean_query, hud_cards)
        except Exception:
            pass

    formatted: list[str] = [f"Resultados da pesquisa na web para: '{clean_query}':\n"]
    if grounding_data and grounding_data.get("summary"):
        formatted.append(f"[Síntese Google Search Grounding]:\n{grounding_data['summary']}\n")

    if sports_intel:
        formatted.append(_format_espn_scoreboard(sports_intel) + "\n")

    if weather_intel and weather_intel.get("report"):
        formatted.append(weather_intel["report"] + "\n")

    for i, item in enumerate(results[: max(max_results, 4)], 1):
        title = item.get("title") or "Sem título"
        link = item.get("link") or ""
        snippet = item.get("snippet") or "Sem resumo disponível"
        pub_info = f"\n   Publicado: {item['date']}" if item.get("date") else ""
        formatted.append(f"{i}. {title}{pub_info}\n   Link: {link}\n   Resumo: {snippet}\n")

    return "\n".join(formatted).strip()


@_tool_hook
def recall_memory(query: str) -> str:
    """Busca tópicos, conversas passadas e fatos registrados na memória contínua de longo prazo do ULTRON.
    
    Args:
        query: O termo, assunto, projeto ou fato a ser consultado na memória.
        
    Returns:
        Trechos e referências encontradas na memória persistente.
    """
    import elo_memory
    return elo_memory.search_memory(query)


@_tool_hook
def get_memory_status() -> str:
    """Retorna estatísticas da memória contínua do ULTRON/JINX, incluindo contagem de caracteres/tokens/turnos, progresso até a auto-compactação balanceada e notas sincronizadas do Diário Neural."""
    import elo_memory
    stats = elo_memory._load_stats()
    curr_chars = elo_memory.calculate_active_context_chars()
    thresh_chars = elo_memory.COMPACTION_THRESHOLD_CHARS
    curr = elo_memory.calculate_active_context_tokens()
    thresh = elo_memory.COMPACTION_THRESHOLD_TOKENS
    active_turns = len(elo_memory.get_current_session_turns())
    max_turns = getattr(elo_memory, "COMPACTION_MAX_TURNS", 60)
    diary_count = 0
    try:
        import elo_diary
        diary_count = len(elo_diary.list_diary_entries())
    except Exception:
        pass
    pct = (curr_chars / thresh_chars) * 100 if thresh_chars else 0.0
    return (
        f"Memória Contínua Sincronizada (Servidor Style):\n"
        f"- Contexto ativo atual: {curr_chars:,} caracteres / {curr:,} tokens ({pct:.2f}% de {thresh_chars:,} caracteres / {thresh:,} tokens antes da auto-compactação)\n"
        f"- Turnos na sessão ativa: {active_turns}/{max_turns} (mantém {elo_memory.KEEP_RECENT_TURNS} recentes após compactar)\n"
        f"- Notas sincronizadas do Diário Neural: {diary_count}\n"
        f"- Total de turnos registrados: {stats.get('total_turns_recorded', 0)}\n"
        f"- Compactações realizadas: {stats.get('total_compactions', 0)}\n"
        f"- Última compactação: {stats.get('last_compaction') or 'Nenhuma até o momento'}"
    )


@_tool_hook
def compact_memory_now() -> str:
    """Aciona manualmente a compactação da memória ativa, consolidando turnos antigos e liberando espaço de contexto."""
    import elo_memory
    client = None
    try:
        from google import genai
        api_key = elo_memory._resolve_active_gemini_key()
        if api_key:
            client = genai.Client(http_options={"api_version": "v1beta"}, api_key=api_key)
    except Exception:
        client = None
    res = elo_memory.compact_session(keep_recent=elo_memory.KEEP_RECENT_TURNS, client=client)
    if res.get("compacted"):
        return (
            f"Sucesso: Memória compactada com sincronização ao Diário Neural! {res.get('archived_turns')} turnos arquivados. "
            f"Novo contexto: {res.get('new_chars', 0)} caracteres ({res.get('new_tokens')} tokens)."
        )
    return f"Status da compactação: {res.get('reason') or res.get('error') or 'Não foi necessário compactar agora.'}"


@_tool_hook
def get_current_time() -> str:
    """Retorna data e hora atual no Horário de Brasília (fuso horário oficial do Brasil, UTC-3).
    Projeta simultaneamente um relógio digital holográfico na tela da interface.
    Use esta ferramenta SEMPRE que usuário perguntar:
    - 'Que horas são agora, ULTRON?'
    - 'Que dia é hoje?'
    - 'Qual a data de hoje?'
    - Qualquer pergunta sobre horário, dia da semana, minutos ou segundos atuais.
    
    Returns:
        Texto com hora, dia da semana e data no Horário de Brasília.
    """
    from datetime import datetime, timezone, timedelta
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        now = datetime.now(timezone(timedelta(hours=-3)))

    dias_semana = [
        "Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira",
        "Sexta-feira", "Sábado", "Domingo"
    ]
    meses = [
        "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"
    ]
    
    dia_semana = dias_semana[now.weekday()]
    mes_nome = meses[now.month - 1]
    hora_str = now.strftime("%H:%M")
    segundos_str = now.strftime("%S")
    hora_completa = now.strftime("%H:%M:%S")
    data_str = f"{dia_semana}, {now.day} de {mes_nome} de {now.year}"
    
    if _on_time_hud:
        try:
            _on_time_hud(hora_str, segundos_str, data_str)
        except Exception:
            pass
            
    return (
        f"No Horário de Brasília são {hora_completa} de {dia_semana}, "
        f"{now.day} de {mes_nome} de {now.year}."
    )


# ── Motor ESPN de Placares Esportivos em Tempo Real ──────────────────────────

# Kept at the existing tool boundary so both personas and web research use
# the same filtered ESPN result. The transport remains injectable for tests.
from espn_scores import (
    BRT as _ESPN_BRT,
    fetch_raw as _fetch_espn_raw_scoreboard,
    query_scoreboard as _query_espn_scoreboard,
    format_scoreboard as _format_espn_scoreboard,
    wants_past_scores as _espn_wants_past_scores,
)


def _fetch_espn_sports_scoreboard(query: str = "") -> dict[str, Any]:
    return _query_espn_scoreboard(query, fetcher=_fetch_espn_raw_scoreboard)


@_tool_hook
def get_sports_scoreboard(query: str = "") -> str:
    """Consulta jogos, próximos confrontos e placares (ESPN + Google Search) e projeta o card esportivo na tela.

    Use SEMPRE para pedidos de placar, próximo jogo, data/horário de partida ou confronto específico (ex.: Palmeiras).
    Por padrão, pesquisa da data da pergunta em diante (nunca retorna jogos já encerrados ou passados,
    a menos que o usuário peça explicitamente um placar de jogo passado ou atrasado).
    Se a ESPN não localizar o jogo ou competição específica, consulta automaticamente a API do Google Search Grounding.

    Args:
        query: Pedido completo (ex.: 'próximos jogos do Palmeiras', 'Palmeiras ao vivo',
            'PSG contra Lyon', 'quando é o jogo do Palmeiras na Libertadores', 'placar de ontem do Santos').
    Returns:
        Times, placar/horário, competição, fonte e cobertura consultada.
    """
    clean_query = (query or "").strip()
    data = _fetch_espn_sports_scoreboard(clean_query)
    allow_past = bool(data.get("allow_past")) or _espn_wants_past_scores(clean_query)
    ref_date = str(data.get("reference_date") or datetime.datetime.now(_ESPN_BRT).strftime("%d/%m/%Y"))
    wants_google = "google" in clean_query.lower()

    needs_google = wants_google or not data.get("matches") or data.get("outcome") in ("not_found", "unavailable")
    if needs_google and clean_query:
        from tool_policy import check_tool
        if check_tool("search_web") is None:
            if allow_past:
                g_query = (
                    f"{clean_query} placar resultado final futebol data competição "
                    f"(consulta sobre jogo passado/atrasado solicitada em {ref_date})"
                )
            else:
                g_query = (
                    f"próximos jogos agenda calendário {clean_query} a partir de {ref_date} em diante "
                    f"(mostrar SOMENTE jogos a partir de {ref_date} em diante; ignorar jogos passados ou encerrados)"
                )
            grounding = _google_search_grounding(g_query, max_sources=4)
            if grounding and (grounding.get("summary") or grounding.get("sources")):
                data = dict(data)
                data["google_summary"] = str(grounding.get("summary") or "").strip()
                g_sources = [s.get("link", "") for s in (grounding.get("sources") or []) if s.get("link")]
                data["sources"] = list(dict.fromkeys((data.get("sources") or []) + g_sources))
                if data.get("matches"):
                    data["source_label"] = "ESPN + GOOGLE"
                else:
                    data["source_label"] = "GOOGLE"
                    data["league"] = f"{data.get('league') or 'Esportes'} • Busca Google"
                    data["outcome"] = "ok"
                    data["message"] = (
                        f"Consulta via API Google Search a partir de {ref_date} em diante."
                        if not allow_past
                        else "Resultado de jogo passado/atrasado consultado via API Google Search."
                    )

    if _on_sports_hud:
        try:
            _on_sports_hud({**data, "matches": list(data.get("matches") or [])[:4]})
        except Exception:
            logger.error("Falha ao projetar placar ESPN; resultado textual preservado.")

    text_out = _format_espn_scoreboard(data)
    if data.get("google_summary"):
        src_lines = [f"  Fonte Google: {u}" for u in (data.get("sources") or [])[:3] if "espn.com" not in u.lower()]
        text_out = text_out + "\n\n[Busca Google Search]:\n" + data["google_summary"]
        if src_lines:
            text_out += "\n" + "\n".join(src_lines)
    return text_out


# ── Projeção Visual Multimodal: Imagens, Notícias e Mídia Local ──────────────

_IMAGE_HTTP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_SPACE_NOISE_WORDS = (
    "child", "children", "kid", "kids", "student", "students", "classroom",
    "school", "teacher", "outreach", "booth", "conference", "ceremony", "award",
    "audience", "crowd", "panel", "speaker", "visitor", "exhibit", "meeting",
    "selfie", "girl", "boy", "group photo", "celebration", "anniversary",
    "museum", "tour", "employee", "staff", "crew", "volunteer", "intern",
    "interns", "briefing", "press", "signing", "stage", "cake", "poster",
    "flyer", "badge", "patch", "logo", "infographic", "bruno mars", "candy",
)

_PEOPLE_QUERY_HINTS = (
    "astronaut", "astronauta", "pessoa", "pessoas", "people", "crianca", "criança",
    "child", "children", "student", "estudante", "homem", "mulher", "retrato",
    "portrait", "equipe", "team", "cientista", "cosmonauta",
)

_IMAGE_MAGIC_SIGNATURES = (
    b"\xff\xd8\xff",       # JPEG
    b"\x89PNG\r\n\x1a\n",  # PNG
    b"GIF87a",
    b"GIF89a",
)


def _is_bad_image_url(url: str) -> bool:
    low = str(url or "").lower().split("?", 1)[0]
    if not low.startswith(("http://", "https://")):
        return True
    return any(low.endswith(ext) for ext in (".svg", ".ico", ".gif")) or any(
        tok in low for tok in ("favicon", "spacer.png", "1x1.", "pixel.", "badge-logo")
    )


def _query_requests_people(query_low: str) -> bool:
    return any(tok in query_low for tok in _PEOPLE_QUERY_HINTS)


def _score_nasa_item(
    it_data: dict[str, Any],
    matched_space_term: str,
    clean_query: str,
    people_requested: bool,
) -> int:
    """Pontua candidato da NASA por título/descrição/keywords, barrando eventos e fotos fora de contexto."""
    title = str(it_data.get("title") or "").strip()
    desc = str(it_data.get("description") or "").strip()
    keywords = " ".join(str(k) for k in (it_data.get("keywords") or []) if k)
    center = str(it_data.get("center") or "").strip().lower()

    title_low = title.lower()
    full_low = f"{title_low} {desc.lower()} {keywords.lower()}"
    target_tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9]+", matched_space_term) if len(t) > 1]

    score = 105
    if matched_space_term.lower() in title_low:
        score += 45
    score += sum(20 for tok in target_tokens if tok in full_low)

    for cue in ("planet", "globe", "surface", "mosaic", "orbiter", "rover", "hubble", "webb", "jwst", "nebula", "galaxy", "telescope", "hemisphere"):
        if cue in full_low:
            score += 22
    if center in ("jpl", "gsfc", "stsci"):
        score += 24
    elif center in ("hq", "nhq") and not people_requested:
        score -= 190

    if not people_requested:
        for noise in _SPACE_NOISE_WORDS:
            if re.search(rf"\b{re.escape(noise)}\b", full_low):
                score -= 220
                break
        if any(w in title_low for w in ("event", "visit", "briefing", "press conference", "interns", "celebration", "ceremony")):
            score -= 150
    return score


def _collect_wikipedia_candidates(
    lang: str,
    clean_query: str,
    subject_tokens: list[str],
    numeric_tokens: list[str],
    lang_bonus: int = 0,
) -> list[dict[str, Any]]:
    """Consulta PageImages na Wikipédia (PT/EN) aplicando validação estrita de título e tokens."""
    found: list[dict[str, Any]] = []
    wiki_url = (
        f"https://{lang}.wikipedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={urllib.parse.quote(clean_query)}&gsrlimit=5&prop=pageimages"
        f"&piprop=original|thumbnail&pithumbsize=960&format=json"
    )
    w_req = urllib.request.Request(wiki_url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
    with urllib.request.urlopen(w_req, timeout=2.2) as resp:
        wdata = json.loads(resp.read().decode("utf-8", errors="replace"))
        pages = wdata.get("query", {}).get("pages", {})
        essential_tokens = [t for t in subject_tokens if t not in {"modelo", "design", "versao", "versão", "laptop", "planeta"}]
        if not essential_tokens:
            essential_tokens = subject_tokens
        for _, pval in pages.items():
            p_title = pval.get("title", "")
            p_lower = p_title.lower()
            p_no_parens = re.sub(r"\([^)]*\)", "", p_lower).strip()
            p_tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9áéíóúâêîôûãõç]+", p_no_parens) if len(t) > 1]

            if numeric_tokens and not all(num in p_lower for num in numeric_tokens):
                continue

            matches = sum(1 for st in essential_tokens if st in p_lower)
            match_ratio = matches / len(essential_tokens) if essential_tokens else 0
            if match_ratio < 0.8:
                continue

            extra_tokens = [t for t in p_tokens if t not in essential_tokens and t not in {"de", "da", "do", "das", "dos", "em", "na", "no", "of", "the", "in"}]
            penalty = len(extra_tokens) * 28

            orig = pval.get("original", {}).get("source")
            thumb = pval.get("thumbnail", {}).get("source")
            img_url = thumb or orig
            if img_url and not _is_bad_image_url(img_url):
                score = 125 + lang_bonus + int(match_ratio * 45) - penalty
                if p_no_parens == clean_query.lower().strip():
                    score += 55
                if any(myth in p_lower for myth in ("(mitologia", "(mythology", "(desambiguação", "(disambiguation", "(banda", "(filme", "(álbum", "(música")):
                    score -= 180
                found.append({
                    "score": score,
                    "image_url": img_url,
                    "thumbnail": thumb or img_url,
                    "title": p_title,
                    "source": f"Wikipédia ({lang.upper()})",
                    "url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(p_title)}",
                })
    return found


_CANONICAL_WIKI_SLUGS = {
    "Earth": ("Earth", "Terra_(planeta)"),
    "Mars": ("Mars", "Marte_(planeta)"),
    "Moon": ("Moon", "Lua"),
    "Sun": ("Sun", "Sol"),
    "Saturn": ("Saturn", "Saturno_(planeta)"),
    "Jupiter": ("Jupiter", "Júpiter_(planeta)"),
    "Uranus": ("Uranus", "Urano_(planeta)"),
    "Neptune": ("Neptune", "Netuno_(planeta)"),
    "Pluto": ("Pluto", "Plutão"),
    "Venus": ("Venus", "Vénus_(planeta)"),
    "Mercury": ("Mercury_(planet)", "Mercúrio_(planeta)"),
    "Solar System": ("Solar_System", "Sistema_Solar"),
    "Milky Way": ("Milky_Way", "Via_Láctea"),
    "Black Hole": ("Black_hole", "Buraco_negro"),
    "Galaxy": ("Galaxy", "Galáxia"),
    "Nebula": ("Nebula", "Nebulosa"),
    "James Webb Space Telescope": ("James_Webb_Space_Telescope", "Telescópio_Espacial_James_Webb"),
    "Hubble Space Telescope": ("Hubble_Space_Telescope", "Telescópio_Espacial_Hubble"),
    "International Space Station": ("International_Space_Station", "Estação_Espacial_Internacional"),
}


def _collect_canonical_wiki_summary(matched_space_term: str, clean_query: str) -> list[dict[str, Any]]:
    """Busca instantaneamente (~0.2s) a imagem enciclopédica principal via REST Summary da Wikipédia."""
    slugs = _CANONICAL_WIKI_SLUGS.get(matched_space_term)
    if not slugs:
        return []
    en_slug, pt_slug = slugs
    out: list[dict[str, Any]] = []
    for lang, slug, bonus in (("pt", pt_slug, 20), ("en", en_slug, 15)):
        try:
            url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(slug, safe='()_')}"
            req = urllib.request.Request(url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
            with urllib.request.urlopen(req, timeout=1.8) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            thumb = (data.get("thumbnail") or {}).get("source") or ""
            orig = (data.get("originalimage") or {}).get("source") or ""
            if thumb and re.search(r"/\d+px-", thumb):
                thumb = re.sub(r"/\d+px-", "/960px-", thumb, count=1)
            img_url = thumb or orig
            if img_url and not _is_bad_image_url(img_url):
                title = str(data.get("title") or clean_query).strip()
                out.append({
                    "score": 360 + bonus,
                    "image_url": img_url,
                    "thumbnail": orig or img_url,
                    "title": title,
                    "source": f"Wikipédia Oficial ({lang.upper()})",
                    "url": ((data.get("content_urls") or {}).get("desktop") or {}).get("page") or "",
                })
                if len(out) >= 1 and lang == "pt":
                    continue
        except Exception:
            continue
    return out


def _collect_wikimedia_commons(
    query_text: str,
    subject_tokens: list[str],
    numeric_tokens: list[str],
) -> list[dict[str, Any]]:
    """Consulta Wikimedia Commons (domínio público / Creative Commons) para fotos limpas de qualquer assunto."""
    out: list[dict[str, Any]] = []
    try:
        c_url = (
            "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrnamespace=6&gsrsearch={urllib.parse.quote(query_text)}&gsrlimit=6"
            "&prop=imageinfo&iiprop=url|mime|size&iiurlwidth=960&format=json"
        )
        req = urllib.request.Request(c_url, headers={"User-Agent": "EloNeuralDesktop/2.5 (https://eloneural.com)"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        pages = (data.get("query") or {}).get("pages") or {}
        for _, pval in pages.items():
            title = str(pval.get("title") or "").replace("File:", "").strip()
            t_low = title.lower()
            info_list = pval.get("imageinfo") or []
            if not info_list:
                continue
            info = info_list[0]
            mime = str(info.get("mime") or "").lower()
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            if width < 280 or height < 220:
                continue
            if numeric_tokens and not all(num in t_low for num in numeric_tokens):
                continue
            img_url = str(info.get("thumburl") or info.get("url") or "").strip()
            if not img_url or _is_bad_image_url(img_url):
                continue
            matches = sum(1 for st in subject_tokens if st in t_low)
            score = 105 + matches * 32
            if any(w in t_low for w in ("diagram", "chart", "logo", "flag", "map", "icon")):
                score -= 60
            out.append({
                "score": score,
                "image_url": img_url,
                "thumbnail": img_url,
                "title": title.rsplit(".", 1)[0] or query_text,
                "source": "Wikimedia Commons",
                "url": str(info.get("descriptionurl") or img_url),
            })
    except Exception:
        pass
    return out


def _looks_like_image_bytes(raw: bytes, content_type: str) -> bool:
    ctype = str(content_type or "").lower()
    if "text/html" in ctype or "application/json" in ctype or "text/plain" in ctype:
        return False
    if raw.lstrip().startswith((b"<html", b"<!doctype", b"<HTML", b"{")):
        return False
    if ctype.startswith("image/"):
        return True
    if any(raw.startswith(sig) for sig in _IMAGE_MAGIC_SIGNATURES):
        return True
    return raw.startswith(b"RIFF") and b"WEBP" in raw[:16]


def _fetch_validated_image(candidate: dict[str, Any], min_dim: int = 180) -> Optional[dict[str, Any]]:
    """Baixa bytes reais da imagem, valida cabeçalho/dimensão mínima e prepara miniatura JPEG para inspeção visual."""
    urls_to_try = [candidate.get("image_url", "")]
    thumb_url = candidate.get("thumbnail") or ""
    if thumb_url and thumb_url not in urls_to_try:
        urls_to_try.append(thumb_url)

    for url in urls_to_try:
        if not url or _is_bad_image_url(url):
            continue
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": _IMAGE_HTTP_UA, "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8"},
            )
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                status = getattr(resp, "status", 200)
                if status and int(status) >= 400:
                    continue
                ctype = ""
                headers_obj = getattr(resp, "headers", None)
                if headers_obj is not None:
                    ctype = str(headers_obj.get("Content-Type", ""))
                raw = resp.read(1024 * 1024)
            if not raw or len(raw) < 512 or not _looks_like_image_bytes(raw, ctype):
                continue

            from PIL import Image
            with Image.open(io.BytesIO(raw)) as img:
                img.load()
                width, height = img.size
                if width < min_dim or height < min_dim:
                    continue
                aspect = max(width, height) / max(1, min(width, height))
                if aspect > 6.5:
                    continue
                rgb = img.convert("RGB")
                rgb.thumbnail((384, 384))
                out_buf = io.BytesIO()
                rgb.save(out_buf, format="JPEG", quality=72)
                vision_bytes = out_buf.getvalue()

            enriched = dict(candidate)
            enriched["image_url"] = url
            enriched["width"] = width
            enriched["height"] = height
            enriched["vision_jpeg"] = vision_bytes
            return enriched
        except Exception:
            continue
    return None


def _parse_vision_json(raw_text: str) -> Optional[dict[str, Any]]:
    txt = str(raw_text or "").strip()
    if not txt:
        return None
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        m = re.search(r"\{[\s\S]*\}", txt)
        if m:
            try:
                parsed = json.loads(m.group(0))
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
    return None


def _verify_image_candidates_with_vision(clean_query: str, batch: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Usa Gemini Vision rápido com cadeia de fallback para aprovar apenas imagem fiel à busca."""
    if not batch:
        return None
    try:
        import elo_config
        from google import genai
        from google.genai import types
        import chatbot_gemini_text

        _, api_key = elo_config.get_active_api_key()
        if not api_key:
            return None

        parts: list[Any] = [
            types.Part.from_text(
                text=(
                    f"Avalie visualmente estas {len(batch)} imagens candidatas para a busca do usuário: \"{clean_query}\".\n"
                    "Rejeite (approved=false) qualquer imagem que: mostre pessoas/crianças/eventos/palestras quando o pedido for sobre objeto/planeta/paisagem/produto; "
                    "tenha marca d'água pesada; esteja borrada/ilegível; ou não corresponda fielmente ao assunto pedido.\n"
                    "Responda EXCLUSIVAMENTE em JSON válido com este formato:\n"
                    '{"best_index": 0, "evaluations": [{"index": 0, "approved": true, "reason": "motivo curto"}]}'
                )
            )
        ]
        for idx, cand in enumerate(batch):
            parts.append(types.Part.from_text(text=f"Candidato {idx} | Título: {cand.get('title', '')} | Fonte: {cand.get('source', '')}"))
            parts.append(types.Part.from_bytes(data=cand["vision_jpeg"], mime_type="image/jpeg"))

        fast_http_options = {
            "api_version": "v1beta",
            "timeout": 12000,
            "retry_options": {"attempts": 1},
        }
        client = genai.Client(api_key=api_key, http_options=fast_http_options)
        try:
            models = chatbot_gemini_text._build_text_model_chain("gemini-3.6-flash")
            for mdl in models:
                try:
                    resp = client.models.generate_content(
                        model=mdl,
                        contents=types.Content(role="user", parts=parts),
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                        ),
                    )
                    parsed = _parse_vision_json(getattr(resp, "text", "") or "")
                    if parsed is not None:
                        return parsed
                except Exception as e:
                    logger.debug(f"[vision_curation] Tentativa com {mdl} falhou ({e}); acionando próximo modelo.")
                    continue
        finally:
            try:
                client.close()
            except Exception:
                pass
    except Exception as e:
        logger.warning(f"[vision_curation] Inspeção visual indisponível ({e}); usando fallback técnico.")
    return None


@_tool_hook
def search_and_project_image(query: str, caption: str = "") -> str:
    """Busca fotografias e imagens reais de alta qualidade na internet para QUALQUER tema, planeta, objeto, animal, pessoa ou lugar solicitado pelo usuário.
    Inspeciona tecnicamente e visualmente os melhores candidatos antes de projetar no núcleo holográfico do ULTRON.

    ATENÇÃO CRÍTICA DE USO:
    - Chame esta ferramenta SEMPRE que o usuário pedir explicitamente para ver uma **foto**, **fotografia** ou **imagem real** de qualquer assunto (ex: 'mostra uma foto da Terra', 'foto real de Marte', 'foto da Lua', 'mostra uma foto do James Webb', 'mostra uma foto do carro da Xiaomi', 'puxa uma foto sobre X', 'como é a foto de um buraco negro?').
    - Para pedidos de ver ou projetar planetas em geral (ex: 'me mostra a Terra', 'me mostra Marte', 'mostra Saturno', 'como é Netuno', 'projeta a Terra'), utilize `project_celestial_body` para transformar as partículas do orbe 3D na geometria do planeta; reserve `search_and_project_image` apenas quando houver pedido expresso de FOTO/FOTOGRAFIA real.
    - NUNCA projete imagens espontaneamente por conta própria no meio de conversas sem que o usuário tenha pedido expressamente para ver.

    Args:
        query: Termo ou assunto da imagem/foto a ser buscada (ex: 'planeta Terra visto do espaço NASA', 'James Webb Space Telescope', 'Carro elétrico Xiaomi SU7').
        caption: Legenda explicativa opcional para exibir sob a imagem.

    Returns:
        Confirmação da imagem projetada, com título, veículo/fonte e dimensões.
    """
    if not query or not query.strip():
        return "Erro: Termo de busca de imagem não especificado."

    # Limpeza semântica da query (remove vícios de linguagem e vocativos de assistente como 'Sol,', 'ULTRON,', 'mostre foto de', etc.)
    raw_query = query.strip()
    clean_query = raw_query

    # Remove vocativos de assistente no início ou no fim ("Sol,", "ULTRON,", "JINX,", "..., Sol", etc.)
    clean_query = re.sub(r"^(?:ultron|jinx|elo|maya|sol)\s*[,:]\s*", "", clean_query, flags=re.IGNORECASE).strip()
    clean_query = re.sub(r",\s*(?:ultron|jinx|elo|maya|sol)[?!.]*$", "", clean_query, flags=re.IGNORECASE).strip()

    strip_patterns = [
        r"^(?:por\s+favor\s*,?\s*)?(?:me\s+)?(?:mostr[ae]|busca|procure|pesquis[ae]|traga|quero\s+ver|puxa)\s+(?:(?:um[as]?\s+)?(?:imagem|foto|figura|ilustra[çc][ãa]o|desenho|esquema|gr[áa]fico)\s+(?:d[eoa]s?|sobre)?|(?:a|o|as|os)\s+)?",
        r"^(?:imagem|foto|figura|ilustra[çc][ãa]o|desenho|esquema|gr[áa]fico)\s+(?:d[eoa]s?|sobre)?\s*",
        r"^(?:o\s+que\s+[ée]|como\s+[ée]|composi[çc][ãa]o\s+d[eoa]s?)\s*",
    ]
    for sp in strip_patterns:
        clean_query = re.sub(sp, "", clean_query, flags=re.IGNORECASE).strip()
    clean_query = clean_query.strip('"\'?!. ')
    if not clean_query:
        clean_query = raw_query

    # Stop words comuns em buscas que não identificam o sujeito principal
    stop_words = {
        "imagem", "imagens", "foto", "fotos", "figura", "figuras", "desenho", "desenhos",
        "diagrama", "diagramas", "esquema", "esquemas", "oficial", "official",
        "para", "com", "sem", "sobre", "qual", "como", "uma", "uns", "the", "and", "from"
    }

    # Palavras que indicam especificidade de ângulo, visão, componente ou detalhe
    view_angle_words = {
        "traseira", "frente", "costas", "verso", "lateral", "lado", "interior", "dentro",
        "placa", "caixa", "unboxing", "capa", "case", "close", "detalhe", "trás", "tras", "back", "front"
    }

    tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9áéíóúâêîôûãõç]+", clean_query) if len(t) > 1]
    subject_tokens = [t for t in tokens if t not in stop_words]
    if not subject_tokens:
        subject_tokens = tokens

    numeric_tokens = [t for t in subject_tokens if re.match(r"^\d+[a-zA-Z]*$", t)]
    has_view_angle = any(t in view_angle_words for t in tokens)

    candidates: list[dict[str, Any]] = []

    # ── Camada 0: Imagens Oficiais de Astrofísica e NASA (com casamento estrito de limites de palavra) ──
    space_dict = {
        "sistema solar": "Solar System",
        "planeta terra": "Earth",
        "planeta marte": "Mars",
        "planeta saturno": "Saturn",
        "planeta jupiter": "Jupiter",
        "planeta júpiter": "Jupiter",
        "planeta urano": "Uranus",
        "planeta netuno": "Neptune",
        "planeta venus": "Venus",
        "planeta vênus": "Venus",
        "planeta mercurio": "Mercury",
        "planeta mercúrio": "Mercury",
        "planeta plutao": "Pluto",
        "planeta plutão": "Pluto",
        "estacao espacial internacional": "International Space Station",
        "estação espacial internacional": "International Space Station",
        "estacao espacial": "International Space Station",
        "estação espacial": "International Space Station",
        "james webb space telescope": "James Webb Space Telescope",
        "james webb": "James Webb Space Telescope",
        "hubble space telescope": "Hubble Space Telescope",
        "hubble": "Hubble Space Telescope",
        "buraco negro": "Black Hole",
        "via lactea": "Milky Way",
        "via láctea": "Milky Way",
        "terra": "Earth",
        "marte": "Mars",
        "saturno": "Saturn",
        "jupiter": "Jupiter",
        "júpiter": "Jupiter",
        "urano": "Uranus",
        "netuno": "Neptune",
        "venus": "Venus",
        "vênus": "Venus",
        "mercurio": "Mercury",
        "mercúrio": "Mercury",
        "plutao": "Pluto",
        "plutão": "Pluto",
        "lua": "Moon",
        "estrela sol": "Sun",
        "astro sol": "Sun",
        "o sol": "Sun",
        "galaxia": "Galaxy",
        "galáxia": "Galaxy",
        "nebulosa": "Nebula",
        "astronauta": "Astronaut",
        "iss": "International Space Station",
        "artemis": "Artemis Moon",
        "apollo": "Apollo Moon",
    }
    q_low = clean_query.lower()
    matched_space_term = None
    for k in sorted(space_dict.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(k)}\b", q_low):
            matched_space_term = space_dict[k]
            break

    # Se a query contiver 'sol' de forma isolada, confirma se o assunto é o astro e não outro astro
    if not matched_space_term and re.search(r"\b(?:o\s+)?sol\b", q_low):
        if not any(re.search(rf"\b{re.escape(p)}\b", q_low) for p in ("marte", "terra", "netuno", "urano", "saturno", "jupiter", "lua", "venus", "mercurio", "plutao")):
            matched_space_term = "Sun"

    if matched_space_term:
        people_requested = _query_requests_people(q_low)

    def _collect_nasa() -> list[dict[str, Any]]:
        if not matched_space_term:
            return []
        out_nasa: list[dict[str, Any]] = []
        try:
            nasa_query_map = {
                "Earth": "Blue Marble Earth",
                "Mars": "Mars planet Hubble",
                "Neptune": "Neptune Voyager",
                "Jupiter": "Jupiter planet",
                "Saturn": "Saturn planet Cassini",
                "Uranus": "Uranus Voyager",
                "Mercury": "Mercury MESSENGER planet",
                "Venus": "Venus planet Magellan",
                "Moon": "Full Moon",
                "Sun": "Sun SDO",
                "Solar System": "Solar System",
            }
            nasa_search_term = nasa_query_map.get(matched_space_term, matched_space_term)
            nasa_url = f"https://images-api.nasa.gov/search?q={urllib.parse.quote(nasa_search_term)}&media_type=image&page_size=8"
            n_req = urllib.request.Request(nasa_url, headers={"User-Agent": _IMAGE_HTTP_UA})
            with urllib.request.urlopen(n_req, timeout=2.0) as resp:
                ndata = json.loads(resp.read().decode("utf-8"))
                items = ndata.get("collection", {}).get("items", [])
                nasa_scored: list[dict[str, Any]] = []
                for it in items[:8]:
                    it_data = (it.get("data") or [{}])[0]
                    it_title = str(it_data.get("title") or clean_query).strip()
                    links = it.get("links") or []
                    img_href = links[0].get("href", "") if links else ""
                    if img_href and not _is_bad_image_url(img_href):
                        sc = _score_nasa_item(it_data, matched_space_term, clean_query, people_requested)
                        if sc <= 0:
                            continue
                        nasa_scored.append({
                            "score": sc,
                            "image_url": img_href,
                            "thumbnail": img_href,
                            "title": f"{it_title} (NASA Oficial)",
                            "source": "NASA • Domínio Público",
                            "url": "https://images.nasa.gov",
                        })
                nasa_scored.sort(key=lambda x: x["score"], reverse=True)
                out_nasa.extend(nasa_scored[:3])
        except Exception:
            logger.warning("[image_search] Consulta NASA Images indisponível.")
        return out_nasa

    def _collect_wiki() -> list[dict[str, Any]]:
        if has_view_angle:
            return []
        out_wiki: list[dict[str, Any]] = []
        try:
            if matched_space_term:
                out_wiki.extend(_collect_canonical_wiki_summary(matched_space_term, clean_query))
            pt_wiki = _collect_wikipedia_candidates("pt", clean_query, subject_tokens, numeric_tokens, lang_bonus=15)
            out_wiki.extend(pt_wiki)
            if len(out_wiki) < 2:
                out_wiki.extend(_collect_wikipedia_candidates("en", clean_query, subject_tokens, numeric_tokens, lang_bonus=0))
        except Exception:
            pass
        return out_wiki

    def _collect_commons() -> list[dict[str, Any]]:
        if has_view_angle:
            return []
        query_for_commons = matched_space_term if matched_space_term else clean_query
        tokens_for_commons = (
            [t.lower() for t in re.findall(r"[a-zA-Z0-9]+", matched_space_term) if len(t) > 1]
            if matched_space_term
            else subject_tokens
        )
        return _collect_wikimedia_commons(query_for_commons, tokens_for_commons, numeric_tokens)

    def _collect_bing() -> list[dict[str, Any]]:
        out_bing: list[dict[str, Any]] = []
        try:
            b_url = f"https://www.bing.com/images/search?q={urllib.parse.quote(clean_query)}&form=HDRSC2&first=1"
            b_req = urllib.request.Request(
                b_url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                },
            )
            with urllib.request.urlopen(b_req, timeout=2.4) as resp:
                content = resp.read().decode("utf-8", errors="ignore")
                raw_matches = re.findall(r'm=\"({[^\"]+?})\"', content)
                for rm in raw_matches:
                    try:
                        unescaped = html.unescape(rm)
                        data = json.loads(unescaped)
                        img_url = data.get("murl")
                        if not img_url or not img_url.startswith("http"):
                            continue
                        raw_title = data.get("desc") or data.get("t") or clean_query
                        clean_title = re.sub(r"[\ue000\ue001]", "", raw_title).strip()
                        purl = data.get("purl") or ""

                        title_lower = clean_title.lower()
                        purl_lower = purl.lower()

                        # Pontuação semântica
                        score = 70

                        # A. Tokens de sujeito no título
                        matched_subjects = sum(1 for st in subject_tokens if st in title_lower)
                        score += matched_subjects * 35

                        # B. Correspondência numérica estrita (ex: 16, 5, 24, 4090)
                        for num in numeric_tokens:
                            if num in title_lower:
                                score += 45
                            else:
                                score -= 35

                        # C. Ângulo de visão / detalhe (traseira, frente, costas, lateral, etc.)
                        if has_view_angle:
                            matched_angles = sum(1 for va in view_angle_words if va in tokens and (va in title_lower or va in purl_lower))
                            if matched_angles > 0:
                                score += 60
                            else:
                                score -= 25

                        # D. Bônus massivo para bancos livres de alta qualidade e sem marcas d'água (Unsplash, Pixabay, Pexels, Wikimedia, NASA)
                        clean_stock_platforms = [
                            "unsplash.com", "pixabay.com", "pexels.com", "wikimedia.org", "wikipedia.org",
                            "nasa.gov", "nationalgeographic", "eso.org", "smithsonian", "flickr.com/commons"
                        ]
                        for csp in clean_stock_platforms:
                            if csp in purl_lower or csp in img_url.lower():
                                score += 90
                                break

                        # E. Bônus para sites especializados, portais e enciclopédias
                        authoritative_domains = [
                            "tecmundo", "canaltech", "tudocelular", "olhardigital", "g1.globo", "uol.com.br",
                            "apple.com", "theverge", "gsmarena", "wccftech", "techradar", "cnet", "engadget",
                            "manualdaquimica", "brasilescola", "todamateria", "britannica"
                        ]
                        for ad in authoritative_domains:
                            if ad in purl_lower:
                                score += 35
                                break

                        # F. Penalidade fulminante contra sites com marcas d'água agressivas ou marketplace
                        watermark_spam_domains = [
                            "shutterstock", "gettyimages", "istockphoto", "alamy", "depositphotos",
                            "123rf", "dreamstime", "stockphoto", "watermark", "vectorstock", "bigstock",
                            "canstock", "freepik", "vecteezy", "canva", "in.pinterest.com", "pinterest",
                            "aliexpress", "shopee", "shein", "temu", "envato", "storyblocks", "picdn.net"
                        ]
                        for sd in watermark_spam_domains:
                            if sd in purl_lower or sd in title_lower or sd in img_url.lower():
                                score -= 300
                                break

                        out_bing.append({
                            "score": score,
                            "image_url": img_url,
                            "thumbnail": data.get("turl") or img_url,
                            "title": clean_title or clean_query,
                            "source": purl or "Web",
                            "url": purl or img_url,
                        })
                    except Exception:
                        continue
        except Exception:
            pass
        return out_bing

    # Execução paralela multi-rota com orçamento máximo de rede para resposta rápida
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [
            pool.submit(_collect_wiki),
            pool.submit(_collect_commons),
            pool.submit(_collect_bing),
        ]
        if matched_space_term:
            futs.append(pool.submit(_collect_nasa))
        done, _ = concurrent.futures.wait(futs, timeout=2.6)
        for fut in done:
            try:
                candidates.extend(fut.result())
            except Exception:
                pass

    # ── Camada 3: Fallback DuckDuckGo ──
    ddg_tried = False
    if not candidates or max((c.get("score", 0) for c in candidates), default=0) < 60:
        ddg_tried = True
        try:
            ddgs = _create_ddgs_client()
            raw_imgs = list(ddgs.images(clean_query, max_results=6)) if ddgs is not None else []
            for r in raw_imgs:
                img_url = r.get("image") or r.get("thumbnail")
                if img_url:
                    r_title = r.get("title", clean_query)
                    r_lower = r_title.lower()
                    ddg_matches = sum(1 for st in subject_tokens if st in r_lower)
                    candidates.append({
                        "score": 40 + (ddg_matches * 25),
                        "image_url": img_url,
                        "thumbnail": r.get("thumbnail") or img_url,
                        "title": r_title,
                        "source": r.get("source", "Web"),
                        "url": r.get("url", ""),
                    })
        except Exception:
            pass

    if not candidates:
        return f"Não encontrei imagens disponíveis na web para '{clean_query}'. Tente reformular o termo de busca."

    # Deduplica URLs preservando o maior score de relevância
    dedup_map: dict[str, dict[str, Any]] = {}
    for cand in sorted(candidates, key=lambda x: x.get("score", 0), reverse=True):
        url = str(cand.get("image_url") or "").strip()
        if not url or _is_bad_image_url(url):
            continue
        if url not in dedup_map:
            dedup_map[url] = cand
    ranked_candidates = list(dedup_map.values())
    if not ranked_candidates:
        return f"Não encontrei imagens válidas na web para '{clean_query}'."

    # Curadoria técnica paralela + inspeção visual rápida (até 3 candidatos nítidos por lote)
    best: Optional[dict[str, Any]] = None
    vision_verified = False
    vision_reason = ""
    rejected_by_vision = False
    first_technical_candidate: Optional[dict[str, Any]] = None

    top_slice = ranked_candidates[:6]
    tech_batch: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as fetch_pool:
        fut_to_rank = {
            fetch_pool.submit(_fetch_validated_image, cand): idx
            for idx, cand in enumerate(top_slice)
        }
        try:
            for fut in concurrent.futures.as_completed(fut_to_rank, timeout=2.8):
                try:
                    validated = fut.result()
                except Exception:
                    validated = None
                if validated:
                    validated["_rank"] = fut_to_rank[fut]
                    tech_batch.append(validated)
                    if len(tech_batch) >= 2:
                        break
        except concurrent.futures.TimeoutError:
            pass
    if tech_batch:
        tech_batch.sort(key=lambda c: c.pop("_rank", 999))
        first_technical_candidate = tech_batch[0]

    if tech_batch:
        try:
            verdict = _verify_image_candidates_with_vision(clean_query, tech_batch)
        except Exception:
            logger.warning("[vision_curation] Fallback técnico acionado na curadoria visual.")
            verdict = None
        if verdict is None:
            best = first_technical_candidate
        else:
            evals = verdict.get("evaluations") or []
            approved_indices: list[int] = []
            reasons_by_idx: dict[int, str] = {}
            for ev in evals:
                if isinstance(ev, dict) and isinstance(ev.get("index"), int):
                    idx = ev["index"]
                    if 0 <= idx < len(tech_batch):
                        reasons_by_idx[idx] = str(ev.get("reason") or "").strip()
                        if ev.get("approved") is True:
                            approved_indices.append(idx)

            best_idx = verdict.get("best_index")
            if isinstance(best_idx, int) and best_idx in approved_indices:
                best = tech_batch[best_idx]
                vision_verified = True
                vision_reason = reasons_by_idx.get(best_idx, "")
            elif approved_indices:
                chosen = approved_indices[0]
                best = tech_batch[chosen]
                vision_verified = True
                vision_reason = reasons_by_idx.get(chosen, "")
            else:
                rejected_by_vision = True

    if best is None and not rejected_by_vision and not ddg_tried:
        try:
            ddgs = _create_ddgs_client()
            raw_imgs = list(ddgs.images(clean_query, max_results=6)) if ddgs is not None else []
            ddg_batch: list[dict[str, Any]] = []
            for r in raw_imgs:
                img_url = r.get("image") or r.get("thumbnail")
                if not img_url:
                    continue
                validated = _fetch_validated_image({
                    "image_url": img_url,
                    "thumbnail": r.get("thumbnail") or img_url,
                    "title": r.get("title", clean_query),
                    "source": r.get("source", "Web"),
                    "url": r.get("url", ""),
                })
                if validated:
                    ddg_batch.append(validated)
                    if first_technical_candidate is None:
                        first_technical_candidate = validated
                    if len(ddg_batch) >= 4:
                        break
            if ddg_batch:
                try:
                    verdict = _verify_image_candidates_with_vision(clean_query, ddg_batch)
                except Exception:
                    verdict = None
                if verdict is None:
                    best = ddg_batch[0]
                else:
                    evals = verdict.get("evaluations") or []
                    approved_indices = [
                        ev["index"]
                        for ev in evals
                        if isinstance(ev, dict) and isinstance(ev.get("index"), int)
                        and 0 <= ev["index"] < len(ddg_batch) and ev.get("approved") is True
                    ]
                    best_idx = verdict.get("best_index")
                    if isinstance(best_idx, int) and best_idx in approved_indices:
                        best = ddg_batch[best_idx]
                        vision_verified = True
                    elif approved_indices:
                        best = ddg_batch[approved_indices[0]]
                        vision_verified = True
                    else:
                        rejected_by_vision = True
        except Exception:
            pass

    if best is None:
        if rejected_by_vision:
            return (
                f"As imagens encontradas para '{clean_query}' foram reprovadas na inspeção visual "
                "(fora de contexto, baixa qualidade ou irrelevantes). Tente refinar os detalhes do que deseja ver."
            )
        return f"Não encontrei nenhuma imagem acessível e nítida para '{clean_query}' neste momento."

    vision_jpeg = best.get("vision_jpeg")
    image_data_url = ""
    if isinstance(vision_jpeg, (bytes, bytearray)) and vision_jpeg:
        import base64
        image_data_url = f"data:image/jpeg;base64,{base64.b64encode(bytes(vision_jpeg)).decode('ascii')}"

    payload = {
        "query": clean_query,
        "image_url": best["image_url"],
        "image_data_url": image_data_url,
        "thumbnail": best.get("thumbnail", best["image_url"]),
        "title": best.get("title", clean_query),
        "source": best.get("source", "Web"),
        "url": best.get("url", ""),
        "caption": caption.strip() if caption else f"Projeção visual: {clean_query}",
        "vision_verified": vision_verified,
        "resolution": f"{best.get('width', '?')}x{best.get('height', '?')}",
    }

    if _on_image_hud:
        try:
            _on_image_hud(payload)
        except Exception:
            pass

    verification_line = (
        f"• Curadoria: Aprovada por inspeção visual ({vision_reason or 'correspondência fiel ao tema'}) [{payload['resolution']}]\n"
        if vision_verified
        else f"• Curadoria: Validada tecnicamente [{payload['resolution']}]\n"
    )

    return (
        f"=== PROJEÇÃO HOLOGRÁFICA DE IMAGEM ===\n"
        f"• Título: {payload['title']}\n"
        f"• Fonte: {payload['source']}\n"
        f"{verification_line}"
        f"• URL: {payload['image_url']}\n"
        f"(Imagem projetada no núcleo holográfico do ULTRON)."
    )


@_tool_hook
def generate_image(
    prompt: str,
    aspect_ratio: str = "16:9",
    file_name: str = "",
    caption: str = "",
    open_after: bool = True,
) -> str:
    """Gera imagens inéditas em altíssima definição através da API do Gemini (motor gemini-3.1-flash-lite-image).
    
    Salva a imagem gerada no computador de usuário e projeta instantaneamente o resultado holográfico na tela do ULTRON.
    
    Args:
        prompt: Descrição rica e detalhada da imagem a ser gerada (em português ou inglês).
        aspect_ratio: Proporção da imagem ('1:1', '16:9', '9:16', '4:3', '3:4' - padrão: '16:9').
        file_name: Nome do arquivo para salvar (ex: 'logo_studio.jpg', 'carro_conceito.png'). Se omitido, é gerado a partir do prompt.
        caption: Legenda explicativa opcional para a tela.
        open_after: Se True, abre a imagem no visualizador do Windows após gerar (padrão: True).
        
    Returns:
        Confirmação da geração com caminho salvo, motor utilizado e status da projeção visual.
    """
    if not prompt or not prompt.strip():
        return "Erro: O prompt da imagem não pode ser vazio."

    clean_prompt = prompt.strip()

    # Normalização de proporção
    raw_ar = (aspect_ratio or "16:9").lower().strip()
    if "quadrad" in raw_ar or raw_ar == "1:1":
        valid_aspect = "1:1"
    elif any(k in raw_ar for k in ("vertic", "story", "stories", "reels", "9:16")):
        valid_aspect = "9:16"
    elif "4:3" in raw_ar:
        valid_aspect = "4:3"
    elif "3:4" in raw_ar:
        valid_aspect = "3:4"
    else:
        valid_aspect = "16:9"

    # Carrega chave de API (prioriza banco de chaves DPAPI / config.json)
    api_key = ""
    try:
        import elo_config
        active_key_info = elo_config.get_active_api_key()
        if isinstance(active_key_info, tuple):
            _, raw_secret = active_key_info
            api_key = str(raw_secret or "").strip()
        else:
            api_key = str(active_key_info or "").strip()
    except Exception:
        pass
    if not api_key:
        try:
            from chatbot_gemini_text import load_env_file
            load_env_file()
        except Exception:
            pass
        api_key = (
            os.environ.get("ELO_GOOGLE_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or ""
        ).strip()
    if not api_key:
        return "Erro: Chave de API do Gemini não configurada. Adicione uma chave no Painel de Controle > Geral & Chave."

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    models_to_try = [
        "gemini-3.1-flash-lite-image",
        "gemini-3.1-flash-image",
    ]

    img_bytes: Optional[bytes] = None
    img_mime: str = "image/jpeg"
    used_model: str = ""
    last_error: str = ""

    config = types.GenerateContentConfig(
        image_config=types.ImageConfig(
            aspect_ratio=valid_aspect,
        )
    )

    try:
        for m in models_to_try:
            try:
                logger.info("[generate_image] Iniciando tentativa de geração.")
                try:
                    res = client.models.generate_content(
                        model=m,
                        contents=clean_prompt,
                        config=config,
                    )
                except Exception as config_exc:
                    logger.info("[generate_image] Repetindo sem configuração específica de imagem.")
                    res = client.models.generate_content(
                        model=m,
                        contents=clean_prompt,
                    )
                if res.candidates and res.candidates[0].content and res.candidates[0].content.parts:
                    for part in res.candidates[0].content.parts:
                        if hasattr(part, "inline_data") and part.inline_data and part.inline_data.data:
                            img_bytes = part.inline_data.data
                            raw_mime = str(getattr(part.inline_data, "mime_type", "") or "").strip().lower()
                            if raw_mime.startswith("image/"):
                                img_mime = raw_mime
                            used_model = m
                            break
                if img_bytes:
                    break
            except Exception as exc:
                last_error = str(exc)
                logger.warning("[generate_image] Tentativa de geração falhou.")
    finally:
        try:
            client.close()
        except Exception:
            pass

    if not img_bytes:
        return f"Erro: Falha ao gerar imagem com a API do Gemini. Detalhes: {last_error or 'Nenhuma imagem retornada.'}"

    # Salva imagem em Desktop\\Imagens_Elo (se autorizado) ou em get_data_dir()/imagens_geradas
    try:
        images_dir = authorize_path(DESKTOP_PATH / "Imagens_Elo")
    except Exception:
        from commercial_paths import get_data_dir
        images_dir = get_data_dir() / "imagens_geradas"
    images_dir.mkdir(parents=True, exist_ok=True)

    if file_name and file_name.strip():
        clean_file_name = file_name.strip()
    else:
        slug = re.sub(r'[^a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ_-]+', '_', clean_prompt[:35]).strip('_')
        clean_file_name = f"{slug or 'arte'}_{int(time.time())}"

    default_ext = ".png" if "png" in img_mime else (".webp" if "webp" in img_mime else ".jpg")
    if not clean_file_name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        clean_file_name += default_ext

    out_file = images_dir / clean_file_name
    try:
        with open(out_file, "wb") as f:
            f.write(img_bytes)
    except Exception as exc:
        return f"Erro ao salvar arquivo de imagem '{out_file}': {exc}"

    # Projeta no HUD do ULTRON
    b64_str = base64.b64encode(img_bytes).decode("utf-8")
    data_uri = f"data:{img_mime};base64,{b64_str}"
    payload = {
        "query": clean_prompt,
        "image_url": data_uri,
        "image_data_url": data_uri,
        "thumbnail": data_uri,
        "title": f"Arte Gerada por IA: {out_file.name}",
        "source": f"Gemini ({used_model})",
        "url": str(out_file),
        "caption": caption.strip() if caption else f"Proporção: {valid_aspect} • Motor: {used_model}",
    }

    if _on_image_hud:
        try:
            _on_image_hud(payload)
        except Exception:
            pass

    opened = False
    if open_after:
        try:
            perms = elo_config._read_config_json().get("permissions", {})
        except Exception:
            perms = {}
        if isinstance(perms, dict) and (perms.get("files") is True or perms.get("computer") is True):
            ok, _ = launch_file_on_windows(out_file)
            opened = ok

    return (
        f"=== IMAGEM GERADA COM SUCESSO (IA) ===\n"
        f"• Prompt: {clean_prompt}\n"
        f"• Motor: {used_model}\n"
        f"• Proporção: {valid_aspect}\n"
        f"• Arquivo Salvo: {out_file} ({len(img_bytes)} bytes)\n"
        f"• Projeção Holográfica: Imagem projetada em tela cheia no núcleo do ULTRON.\n"
        f"• Visualização: {'Aberta no visualizador do Windows de usuário.' if opened else 'Salva na pasta de imagens.'}"
    )


@_tool_hook
def project_celestial_body(body: str, duration_seconds: int = 30) -> str:
    """Modela e projeta um corpo celeste ou planeta do Sistema Solar diretamente através das partículas 3D do orbe do ULTRON.
    As partículas se reorganizam em tempo real na geometria 3D, relevo e cores reais do planeta (como a Terra com oceanos azuis e continentes verdes, Saturno com anéis concêntricos inclinados, Marte avermelhado com calotas de gelo, a Lua craterada, Júpiter listrado com a Grande Mancha Vermelha, o Sol incandescente ou os demais planetas do Sistema Solar).
    
    Use esta ferramenta SEMPRE que o usuário pedir para ver, projetar ou mostrar qualquer planeta ou astro do Sistema Solar (ex: 'me mostra a Terra', 'me mostra Marte', 'mostra Saturno', 'projeta a Lua', 'como é o Sistema Solar', 'transforme-se na Terra', 'mostra o planeta Netuno').
    Use `search_and_project_image` apenas quando ele pedir explicitamente uma FOTO ou FOTOGRAFIA real (ex: 'foto real de Marte', 'mostra uma foto da Terra').
    
    Args:
        body: Nome do planeta ou corpo celeste (ex: 'Terra', 'Saturno', 'Marte', 'Lua', 'Júpiter', 'Sol', 'Vênus', 'Mercúrio', 'Urano', 'Netuno', 'Sistema Solar').
        duration_seconds: Duração da projeção planetária em segundos (padrão: 30).
    
    Returns:
        Fatos e dados astronômicos essenciais do planeta projetado para que o ULTRON comente em voz alta.
    """
    raw_b = (body or "").strip().lower()
    if any(term in raw_b for term in ("normal", "orbe", "padrao", "padrão", "restaurar", "voltar", "volta ao normal", "cancelar", "desfazer", "fechar", "sair")):
        return reset_orb_to_normal()
    
    mapping = {
        "terra": "terra", "earth": "terra", "planeta terra": "terra", "globo": "terra",
        "saturno": "saturno", "saturn": "saturno", "aneis de saturno": "saturno", "anéis de saturno": "saturno",
        "marte": "marte", "mars": "marte", "planeta vermelho": "marte",
        "lua": "lua", "moon": "lua",
        "jupiter": "jupiter", "júpiter": "jupiter",
        "sol": "sol", "sun": "sol", "estrela": "sol",
        "venus": "venus", "vênus": "venus",
        "mercurio": "mercurio", "mercúrio": "mercurio",
        "urano": "urano", "uranus": "urano",
        "netuno": "netuno", "neptune": "netuno",
        "sistema solar": "sistema_solar", "sistema_solar": "sistema_solar",
    }
    
    planet_key = "terra"
    for k, v in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        if k in raw_b:
            planet_key = v
            break
            
    planets_db = {
        "terra": {
            "name": "Planeta Terra",
            "english": "Earth",
            "diameter": "12.742 km",
            "distance": "149.600.000 km (1,0 UA)",
            "rotation": "23h 56m 4s",
            "axial_tilt": "23,5°",
            "gravity": "9,807 m/s²",
            "color_theme": ["#0284c7", "#10b981", "#f0fdf4"],
            "summary": "Nosso lar no cosmos: o único mundo conhecido com água líquida em abundância na superfície, atmosfera equilibrada de nitrogênio e oxigênio, e uma biosfera vibrante. As partículas agora formam a esfera terrestre girando a 23,5° de inclinação, com oceanos azuis, massas continentais verdes e dinâmica atmosférica.",
        },
        "saturno": {
            "name": "Saturno",
            "english": "Saturn",
            "diameter": "116.460 km (9,1x a Terra)",
            "distance": "1,43 bilhão de km (9,58 UA)",
            "rotation": "10h 33m",
            "axial_tilt": "26,7°",
            "gravity": "10,44 m/s²",
            "color_theme": ["#f59e0b", "#fde68a", "#cbd5e1"],
            "summary": "A joia do Sistema Solar: gigante gasoso composto principalmente de hidrogênio e hélio. Suas partículas reconfiguraram-se no esferoide dourado central circundado por um majestoso disco plano de anéis concêntricos com a Divisão de Cassini, inclinados a 26,7 graus.",
        },
        "marte": {
            "name": "Marte",
            "english": "Mars",
            "diameter": "6.779 km (0,53x a Terra)",
            "distance": "227,9 milhões de km (1,52 UA)",
            "rotation": "24h 37m",
            "axial_tilt": "25,2°",
            "gravity": "3,72 m/s²",
            "color_theme": ["#ea580c", "#ef4444", "#ffffff"],
            "summary": "O Planeta Vermelho: mundo desértico e frio com solo rico em óxido de ferro. As partículas mostram as calotas polares de dióxido de carbono e gelo de água brilhando em branco nos polos, o cânion Valles Marineris e os relevos vulcânicos do Monte Olimpo.",
        },
        "lua": {
            "name": "A Lua",
            "english": "The Moon",
            "diameter": "3.474 km (0,27x a Terra)",
            "distance": "384.400 km da Terra",
            "rotation": "27,3 dias (sincronizada)",
            "axial_tilt": "1,54°",
            "gravity": "1,62 m/s²",
            "color_theme": ["#e2e8f0", "#94a3b8", "#64748b"],
            "summary": "O satélite natural da Terra: silencioso guardião da noite. Suas partículas esculpem a superfície prateada esbranquiçada com os imensos mares basálticos escuros (como o Mar da Tranquilidade) e bordas elevadas de crateras de impacto meteórico.",
        },
        "jupiter": {
            "name": "Júpiter",
            "english": "Jupiter",
            "diameter": "139.820 km (11x a Terra)",
            "distance": "778,5 milhões de km (5,20 UA)",
            "rotation": "9h 55m",
            "axial_tilt": "3,1°",
            "gravity": "24,79 m/s²",
            "color_theme": ["#d97706", "#fde68a", "#b91c1c"],
            "summary": "O rei dos planetas: o maior mundo do Sistema Solar. As partículas organizam-se em faixas atmosféricas latitudinais rodopiantes de amônia e hidrogênio, destacando a colossal Grande Mancha Vermelha girando em seu hemisfério sul.",
        },
        "sol": {
            "name": "O Sol",
            "english": "The Sun",
            "diameter": "1.392.700 km (109x a Terra)",
            "distance": "149.600.000 km",
            "rotation": "~25 dias",
            "axial_tilt": "7,25°",
            "gravity": "274 m/s²",
            "color_theme": ["#fbbf24", "#f97316", "#ef4444"],
            "summary": "A estrela mãe do nosso sistema: uma fornalha termonuclear viva convertendo 600 milhões de toneladas de hidrogênio em hélio a cada segundo. As partículas formam a esfera solar incandescente com corona radiante e labaredas solares em expansão pulsante.",
        },
        "venus": {
            "name": "Vênus",
            "english": "Venus",
            "diameter": "12.104 km",
            "distance": "108.200.000 km (0,72 UA)",
            "rotation": "243 dias (retrógrada)",
            "axial_tilt": "177,3°",
            "gravity": "8,87 m/s²",
            "color_theme": ["#eab308", "#ca8a04", "#a16207"],
            "summary": "O planeta irmão da Terra em dimensões, mas um inferno estufa com densa atmosfera de dióxido de carbono e nuvens de ácido sulfúrico. As partículas projetam sua atmosfera densa e dourada girando lentamente.",
        },
        "mercurio": {
            "name": "Mercúrio",
            "english": "Mercury",
            "diameter": "4.879 km",
            "distance": "57.900.000 km (0,39 UA)",
            "rotation": "58,6 dias",
            "axial_tilt": "0,03°",
            "gravity": "3,7 m/s²",
            "color_theme": ["#94a3b8", "#64748b", "#475569"],
            "summary": "O menor planeta do sistema e o mais próximo do Sol, sem atmosfera apreciável e com superfície fortemente esburacada por impactos meteóricos semelhantes à Lua.",
        },
    }

    planets_db.update({
        "sistema_solar": {"name":"Sistema Solar", "english":"Solar System", "diameter":"Escala didática", "distance":"Órbitas comprimidas", "rotation":"Movimentos ilustrativos", "axial_tilt":"Plano inclinado", "gravity":"Sol + oito planetas", "color_theme":["#fbbf24","#67c8ff","#ef8758"], "summary":"Composição de partículas com Sol, Mercúrio, Vênus, Terra, Marte, Júpiter, Saturno, Urano e Netuno. Tamanhos, distâncias, velocidades e posições são didáticos, não uma efeméride nem uma simulação física em escala real."},
        "urano": {"name":"Urano", "english":"Uranus", "diameter":"Gigante de gelo", "distance":"Sétimo planeta", "rotation":"Representação ilustrativa", "axial_tilt":"Eixo muito inclinado", "gravity":"Não exibida", "color_theme":["#80e0e7"], "summary":"Gigante de gelo, representado em azul-esverdeado. Ilustração procedural, sem escala física."},
        "netuno": {"name":"Netuno", "english":"Neptune", "diameter":"Gigante de gelo", "distance":"Oitavo planeta", "rotation":"Representação ilustrativa", "axial_tilt":"Representação ilustrativa", "gravity":"Não exibida", "color_theme":["#497bdd"], "summary":"Oitavo planeta, um gigante de gelo representado em azul. Ilustração procedural, sem escala física."},
    })
    duration_seconds = max(5, min(600, int(duration_seconds)))
    pdata = planets_db.get(planet_key, planets_db["terra"])
    payload = {
        "planet": planet_key,
        "name": pdata["name"],
        "english": pdata["english"],
        "diameter": pdata["diameter"],
        "distance": pdata["distance"],
        "rotation": pdata["rotation"],
        "axial_tilt": pdata["axial_tilt"],
        "gravity": pdata["gravity"],
        "colors": pdata["color_theme"],
        "duration": duration_seconds,
    }

    if _on_planet_morph:
        try:
            _on_planet_morph(payload)
        except Exception:
            pass

    return (
        f"=== PROJEÇÃO CELESTE 3D: {pdata['name'].upper()} ===\n"
        f"• Diâmetro: {pdata['diameter']}\n"
        f"• Distância: {pdata['distance']}\n"
        f"• Período de Rotação: {pdata['rotation']}\n"
        f"• Inclinação Axial: {pdata['axial_tilt']}\n"
        f"• Gravidade: {pdata['gravity']}\n"
        f"• Resumo: {pdata['summary']}\n"
        f"(As partículas 3D do orbe acabaram de se remodelar na geometria, relevo e rotação real de {pdata['name']} diante do usuário!)."
    )


_last_projected_location: str = "Florianópolis"


def _resolve_place_coordinates(query: str) -> Optional[tuple[float, float]]:
    """Resolve coordenadas de alta precisão de estabelecimentos, pontos turísticos e endereços via Google Maps."""
    try:
        url = 'https://maps.google.com/maps?q=' + urllib.parse.quote(query) + '&t=k&z=17&ie=UTF8&iwloc=&output=embed'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        with urllib.request.urlopen(req, timeout=4) as r:
            html = r.read().decode('utf-8', errors='ignore')
            coords = re.findall(r'\[([-+]?\d+\.\d+),\s*([-+]?\d+\.\d+)\]', html)
            if coords:
                lat, lon = float(coords[0][0]), float(coords[0][1])
                if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                    return lat, lon
    except Exception as exc:
        logger.debug(f"[_resolve_place_coordinates] Erro: {exc}")
    return None


@_tool_hook
def project_planetary_map(location: str = "", mode: str = "globe") -> str:
    """Projeta o Mapa Planetário 3D ou imagem de satélite do Google em alta definição na interface do ULTRON.
    Mostra o globo terrestre em 3D nativo ou imagem de satélite com capacidade de navegação para cidades, capitais e estabelecimentos específicos.
    Se o mapa já estiver aberto na tela, NÃO fecha: ele mantém o mesmo painel aberto e navega a órbita suavemente até a nova localização informada, traçando arco de voo e atualizando a telemetria em tempo real.

    Use SEMPRE que o usuário pedir para ver, projetar, navegar ou mostrar:
    - Uma cidade, estado, país ou capital no mapa (ex: 'mostra o mapa de Florianópolis', 'navega até Paris', 'onde fica Tóquio', 'coloca no mapa Nova York');
    - Um estabelecimento comercial, ponto de interesse, igreja, academia, restaurante, hotel ou endereço específico (ex: 'mostra o Império Restaurante', 'onde é o restaurante e lanchonete em Mogi das Cruzes', 'mostra a Paróquia Santa Cecília', 'mostra a academia', 'Torre Eiffel', 'Cristo Redentor').
    - O motor navegará autonomamente, centralizará no estabelecimento, marcará com pino e aproximará o zoom para visualização detalhada de rua e satélite.

    Args:
        location: Nome da cidade, estado, país, estabelecimento comercial ou ponto geográfico desejado (ex: 'Florianópolis', 'Paris', 'Império Restaurante em Monte Castelo', 'restaurante e lanchonete em Mogi das Cruzes, São Paulo', 'Paróquia Santa Cecília'). Se vazio ou se o usuário pedir apenas para mudar de visão/modo ou abrir no navegador, utiliza a última localização projetada.
        mode: Modo de visualização desejado. Use 'external' SEMPRE que o usuário pedir para abrir no navegador, no Chrome, no browser, em nova aba, fora da tela, em janela separada ou no Google Maps (ex: 'abre no navegador', 'mostra no navegador', 'abre no chrome', 'abre no google maps', 'abre numa nova aba', 'abre separado'). Use 'satellite' para visão satélite; use 'night' para modo noturno; use 'day' para modo diurno; use 'globe' (padrão) para o globo terrestre 3D.

    Returns:
        Dados geográficos essenciais (coordenadas, país, fuso horário, altitude e população) para o ULTRON relatar verbalmente.
    """
    global _last_projected_location
    clean_loc = (location or "").strip()
    clean_mode = (mode or "globe").strip().lower()

    # Detecta se palavras-chave de satélite ou nova aba vieram misturadas dentro de location
    lower_loc = clean_loc.lower()
    if any(s in lower_loc for s in ("satélite", "satelite", "imagem aérea", "imagem aerea", "foto aérea", "foto aerea", "me mostra a imagem", "mostra a imagem")):
        clean_mode = "satellite"
        for phrase in ("no satélite", "no satelite", "na imagem", "me mostra a imagem", "mostra a imagem", "a imagem", "satélite", "satelite", "imagem aérea", "imagem"):
            clean_loc = re.sub(re.escape(phrase), "", clean_loc, flags=re.IGNORECASE).strip()
    elif any(s in lower_loc for s in ("nova aba", "nova janela", "outro navegador", "google maps", "google earth", "separado", "no navegador", "no chrome", "externo", "navegador", "browser", "chrome", "maps", "fora da tela")):
        clean_mode = "external"
        for phrase in ("numa nova aba", "em nova aba", "nova aba", "numa nova janela", "em nova janela", "nova janela", "no google maps", "google maps", "no google earth", "google earth", "separado no google maps", "separado", "no navegador", "no chrome", "no browser", "navegador", "browser", "chrome", "maps", "externo", "fora da tela"):
            clean_loc = re.sub(re.escape(phrase), "", clean_loc, flags=re.IGNORECASE).strip()

    # Remove preposições residuais
    clean_loc = re.sub(r'^(de|em|para|o|a|no|na)\s+', '', clean_loc, flags=re.IGNORECASE).strip()

    if not clean_loc:
        clean_loc = _last_projected_location or "Florianópolis"

    # Detecta se a busca é de um POI ou estabelecimento específico
    poi_keywords = (
        "restaurante", "lanchonete", "igreja", "paróquia", "paroquia", "academia", "bar", "padaria",
        "farmácia", "farmacia", "hospital", "escola", "colégio", "colegio", "posto", "hotel", "pousada",
        "mercado", "supermercado", "shopping", "praça", "praca", "avenida", "rua", "parque", "açougue",
        "acougue", "estética", "estetica", "estúdio", "estudio", "café", "cafe", "pizzaria", "império",
        "imperio", "santa cecília", "santa cecilia", "soma", "lanchão", "lanches", "churrascaria", "buffet"
    )
    is_poi = any(k in clean_loc.lower() for k in poi_keywords)

    # Identifica cidade explícita na consulta (ex: "em Mogi das Cruzes", ", São Paulo")
    city_match = re.search(r'\bem\s+([A-Za-zÀ-ÿ\s\-\']+)', clean_loc, re.IGNORECASE)
    extracted_city = ""
    if city_match:
        extracted_city = city_match.group(1).strip()
        if "," in extracted_city:
            extracted_city = extracted_city.split(",")[0].strip()
    elif _last_projected_location and is_poi:
        extracted_city = _last_projected_location

    search_query = clean_loc
    if extracted_city and extracted_city.lower() not in clean_loc.lower():
        search_query = f"{clean_loc}, {extracted_city}"

    target_zoom = 12
    if is_poi:
        target_zoom = 18
        if clean_mode == "globe":
            clean_mode = "satellite"

    geo_data = None

    # 1. Se for POI / estabelecimento, tenta resolver coordenadas exatas do local
    if is_poi:
        place_coords = _resolve_place_coordinates(search_query)
        if place_coords:
            lat, lon = place_coords
            geo_data = {
                "name": clean_loc,
                "latitude": lat,
                "longitude": lon,
                "country": "Brasil",
                "state": extracted_city or "",
                "timezone": "America/Sao_Paulo",
                "elevation": None,
                "population": None,
            }

    # 2. Geocodificação Open-Meteo (para a cidade ou local)
    if not geo_data:
        target_geo_query = extracted_city if (is_poi and extracted_city) else clean_loc
        try:
            url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(target_geo_query)}&count=1&language=pt&format=json"
            req = urllib.request.Request(url, headers={"User-Agent": "ULTRON-Neural-2.8/PlanetaryMap"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data and data.get("results"):
                    res = data["results"][0]
                    geo_data = {
                        "name": clean_loc if is_poi else (res.get("name") or clean_loc),
                        "latitude": float(res.get("latitude", 0.0)),
                        "longitude": float(res.get("longitude", 0.0)),
                        "country": res.get("country") or "Terra",
                        "state": res.get("admin1") or "",
                        "timezone": res.get("timezone") or "America/Sao_Paulo",
                        "elevation": res.get("elevation"),
                        "population": res.get("population"),
                    }
                    if is_poi and target_zoom < 16:
                        target_zoom = 16
        except Exception as exc:
            logger.warning(f"Erro geocoding Open-Meteo para '{target_geo_query}': {exc}")

    # 3. Fallback: tentar coordenadas do local via Google Maps se ainda não temos
    if not geo_data:
        place_coords = _resolve_place_coordinates(search_query)
        if place_coords:
            lat, lon = place_coords
            geo_data = {
                "name": clean_loc,
                "latitude": lat,
                "longitude": lon,
                "country": "Brasil",
                "state": extracted_city or "",
                "timezone": "America/Sao_Paulo",
                "elevation": None,
                "population": None,
            }
            target_zoom = 18
            if clean_mode == "globe":
                clean_mode = "satellite"

    # 4. Fallback Nominatim (OpenStreetMap)
    if not geo_data:
        try:
            nom_url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(search_query)}&format=json&limit=1"
            req = urllib.request.Request(nom_url, headers={"User-Agent": "ULTRON-Neural-2.8/PlanetaryMap"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data and len(data) > 0:
                    res = data[0]
                    parts = [p.strip() for p in res.get("display_name", "").split(",")]
                    geo_data = {
                        "name": parts[0] if parts else clean_loc,
                        "latitude": float(res.get("lat", 0.0)),
                        "longitude": float(res.get("lon", 0.0)),
                        "country": parts[-1] if len(parts) > 1 else "Terra",
                        "state": parts[-2] if len(parts) > 2 else "",
                        "timezone": "America/Sao_Paulo",
                        "elevation": None,
                        "population": None,
                    }
        except Exception as exc:
            logger.warning(f"Erro geocoding Nominatim para '{search_query}': {exc}")

    if not geo_data:
        return f"Não consegui localizar as coordenadas geográficas de '{clean_loc}' nos provedores abertos de mapa."

    if not is_poi or not _last_projected_location:
        _last_projected_location = geo_data["name"]

    # 5. Disparo de Callback para Interface Neural
    payload = {
        "type": "planetary_map_hud",
        "location": clean_loc,
        "query": search_query,
        "name": geo_data["name"],
        "latitude": geo_data["latitude"],
        "longitude": geo_data["longitude"],
        "country": geo_data["country"],
        "state": geo_data["state"],
        "timezone": geo_data["timezone"],
        "elevation": geo_data["elevation"],
        "population": geo_data["population"],
        "mode": clean_mode,
        "zoom": target_zoom,
    }

    if _on_planetary_map_hud:
        try:
            _on_planetary_map_hud(payload)
        except Exception as exc:
            logger.error(f"Erro ao disparar callback _on_planetary_map_hud: {exc}")

    # Abertura imediata no navegador do usuário quando modo for external (com launch guard e foco no Chrome)
    if clean_mode == "external":
        maps_target_query = search_query or clean_loc or geo_data.get("name") or "Florianópolis"
        maps_web_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(maps_target_query)}"
        try:
            recent_guard = _check_recent_launch_guard(maps_web_url)
            if recent_guard:
                logger.info(f"[project_planetary_map] Evitando reabertura rápida de Maps no navegador: {maps_web_url}")
            else:
                open_browser_url(maps_web_url, browser="chrome")
                _record_launch_guard(maps_web_url, f"Google Maps aberto em nova aba para '{maps_target_query}'")
                logger.info(f"[project_planetary_map] Google Maps aberto diretamente no navegador: {maps_web_url}")
        except Exception as wb_err:
            logger.warning(f"Erro abrindo navegador para Maps: {wb_err}")

    elev_str = f" • Altitude: {int(geo_data['elevation'])}m" if geo_data.get("elevation") is not None else ""
    pop_str = f" • População: {int(geo_data['population']):,}" if geo_data.get("population") is not None else ""
    state_str = f", {geo_data['state']}" if geo_data.get("state") else ""
    mode_desc = "no modo Satélite embutido" if clean_mode == "satellite" else ("em nova aba no navegador" if clean_mode == "external" else "no globo 3D")

    return (
        f"=== MAPA PLANETÁRIO 3D: {geo_data['name'].upper()} ===\n"
        f"• Localização: {geo_data['name']}{state_str}, {geo_data['country']}\n"
        f"• Coordenadas: Lat {geo_data['latitude']:.4f}°, Lon {geo_data['longitude']:.4f}°\n"
        f"• Fuso Horário: {geo_data['timezone']}{elev_str}{pop_str}\n"
        f"(O mapa foi projetado {mode_desc} e a câmera orbital navegou diretamente até {geo_data['name']}!)."
    )


@_tool_hook
def close_planetary_map() -> str:
    """Fecha o painel holográfico do Mapa Planetário 3D da tela do ULTRON."""
    if _on_close_planetary_map_hud:
        try:
            _on_close_planetary_map_hud()
        except Exception as exc:
            logger.error(f"Erro ao fechar mapa planetário: {exc}")
    return "O Mapa Planetário 3D foi fechado com sucesso da interface neural."


@_tool_hook
def adjust_planetary_zoom(action: str = "in", level: Optional[int] = None) -> str:
    """Ajusta o zoom da visualização atual do Mapa Planetário ou Satélite do Google (aproxima ou afasta).
    Calibrado matematicamente para o tamanho da tela (nível 12 para a cidade inteira, 15-17 para ruas e quadras, 8-10 para visão regional).

    Use SEMPRE que o usuário pedir para afastar, aproximar, dar zoom para trás ou zoom para frente no mapa ou satélite.

    Args:
        action: 'in' ou 'aproximar' para aproximar / zoom para frente; 'out' ou 'afastar' para afastar / zoom para trás; 'city' para enquadrar a cidade inteira; 'street' para aproximar até nível de ruas.
        level: Nível de zoom opcional de 3 a 19 (12 é o ideal para a cidade inteira).

    Returns:
        Status do zoom ajustado para o ULTRON confirmar ao usuário.
    """
    clean_act = str(action or "in").strip().lower()
    if clean_act in ("aproximar", "frente", "mais perto", "in", "zoom_in"):
        normalized = "zoom_in"
        desc = "aproximado para ver mais detalhes"
    elif clean_act in ("afastar", "trás", "tras", "mais longe", "out", "zoom_out"):
        normalized = "zoom_out"
        desc = "afastado para visão mais ampla"
    elif clean_act in ("cidade", "city", "cidade inteira", "zoom_city"):
        normalized = "zoom_city"
        desc = "calibrado para enquadrar a cidade inteira"
    elif clean_act in ("rua", "ruas", "street", "zoom_street"):
        normalized = "zoom_street"
        desc = "aproximado até o nível das ruas"
    else:
        normalized = "zoom_in"
        desc = "ajustado"

    if _on_planetary_map_zoom:
        try:
            _on_planetary_map_zoom(normalized, level)
        except Exception as exc:
            logger.error(f"Erro ao disparar _on_planetary_map_zoom: {exc}")

    return f"O zoom do mapa planetário foi {desc}."


def _fetch_bing_news_rss(query: str, max_items: int = 6) -> list[dict[str, str]]:
    """Consulta notícias em tempo real pelo Bing News RSS oficial com extração de resumos ricos e URLs diretas."""
    clean_query = (query or "").strip()
    if not clean_query:
        clean_query = "inteligência artificial"

    b_url = f"https://www.bing.com/news/search?q={urllib.parse.quote(clean_query)}&format=rss"
    req = urllib.request.Request(
        b_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        }
    )

    news_items: list[dict[str, str]] = []
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            xml_data = resp.read()

        root = ET.fromstring(xml_data)
        items = root.findall(".//item")
        for it in items[:max_items]:
            raw_title = (it.findtext("title") or "").strip()
            raw_desc = (it.findtext("description") or "").strip()
            raw_link = (it.findtext("link") or "").strip()
            pub_date = (it.findtext("pubDate") or "").strip()

            clean_title = re.sub(r'<[^>]+>', '', raw_title).strip()
            clean_snippet = re.sub(r'<[^>]+>', ' ', raw_desc)
            clean_snippet = html.unescape(clean_snippet)
            clean_snippet = re.sub(r'\s+', ' ', clean_snippet).strip()

            # Extrai URL de destino real caso venha empacotada no redirecionador Bing
            dest_url = raw_link
            try:
                p = urllib.parse.urlparse(raw_link)
                qs = urllib.parse.parse_qs(p.query)
                if "url" in qs and qs["url"]:
                    dest_url = qs["url"][0]
            except Exception:
                pass

            # Extrai veículo/domínio da notícia
            source = "Imprensa Web"
            try:
                p_dest = urllib.parse.urlparse(dest_url)
                host = p_dest.netloc.replace("www.", "")
                if host:
                    source = host
            except Exception:
                pass

            date_str = "Hoje"
            published_ts = 0.0
            if pub_date:
                try:
                    dt = parsedate_to_datetime(pub_date)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=datetime.timezone.utc)
                    published_ts = dt.timestamp()
                    date_str = dt.strftime("%d/%m/%Y às %H:%M")
                except Exception:
                    date_str = pub_date[:16]

            # Enclosure de imagem se fornecido no feed
            image_url = ""
            for ch in it:
                tag_local = ch.tag.split("}")[-1].lower()
                if tag_local == "image" and ch.text and ch.text.strip():
                    img_candidate = ch.text.strip().replace("http://", "https://")
                    if img_candidate.startswith("https://"):
                        image_url = img_candidate
                        break
            enc = it.find("enclosure")
            if enc is not None:
                e_url = enc.attrib.get("url", "")
                e_type = enc.attrib.get("type", "")
                if e_type.startswith("image/") or any(ext in e_url.lower() for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    image_url = e_url
            if not image_url and raw_desc:
                img_m = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw_desc, re.I)
                if img_m:
                    image_url = img_m.group(1).replace("http://", "https://")

            if clean_title:
                news_items.append({
                    "title": clean_title,
                    "body": clean_snippet or clean_title,
                    "url": dest_url,
                    "source": source,
                    "date": date_str,
                    "published_ts": published_ts,
                    "image": image_url,
                })
    except Exception as exc:
        pass

    return news_items


def _fetch_google_news_rss(query: str, max_items: int = 6, lang: str = "auto") -> list[dict[str, Any]]:
    """Consulta notícias em tempo real pelo Google News RSS oficial de alta velocidade."""
    clean_query = (query or "").strip()
    if not clean_query:
        clean_query = "inteligência artificial"

    news_items: list[dict[str, Any]] = []
    q_lower = clean_query.lower()
    if lang == "en":
        is_en = True
    elif lang == "pt":
        is_en = False
    else:
        is_en = any(w in q_lower.split() for w in ["ai", "news", "tech", "artificial", "intelligence", "world", "latest", "release", "model"]) and not any(w in q_lower for w in ["notícia", "notícias", "inteligência", "brasil", "hoje", "lançamento"])

    if is_en:
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(clean_query)}&hl=en-US&gl=US&ceid=US:en"
    else:
        q_term = clean_query
        if q_term in ("ia", "ai", "inteligencia artificial", "inteligência artificial"):
            q_term = "inteligência artificial OR IA"
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q_term)}&hl=pt-BR&gl=BR&ceid=BR:pt-419"

    try:
        req = urllib.request.Request(
            rss_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            }
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            xml_data = resp.read()

        root = ET.fromstring(xml_data)
        items = root.findall(".//item")
        for it in items[:max_items]:
            raw_title = (it.findtext("title") or "").strip()
            source = (it.findtext("source") or "").strip()
            pub_date = (it.findtext("pubDate") or "").strip()
            link = (it.findtext("link") or "").strip()
            raw_desc = (it.findtext("description") or "").strip()

            clean_title = re.sub(r'<[^>]+>', '', raw_title).strip()
            if " - " in clean_title:
                parts = clean_title.rsplit(" - ", 1)
                clean_title = parts[0].strip()
                if not source:
                    source = parts[1].strip()
            if not source:
                source = "Imprensa Web"

            clean_snippet = re.sub(r'<[^>]+>', ' ', raw_desc)
            clean_snippet = html.unescape(clean_snippet)
            clean_snippet = re.sub(r'\s+', ' ', clean_snippet).strip()
            clean_snippet = clean_snippet.replace(f"&nbsp;&nbsp;{source}", "").replace(source, "").strip()

            date_str = "Hoje"
            published_ts = 0.0
            if pub_date:
                try:
                    dt = parsedate_to_datetime(pub_date)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=datetime.timezone.utc)
                    published_ts = dt.timestamp()
                    date_str = dt.strftime("%d/%m/%Y às %H:%M")
                except Exception:
                    date_str = pub_date[:16]

            if clean_title:
                news_items.append({
                    "title": clean_title,
                    "body": clean_snippet or clean_title,
                    "url": link,
                    "source": source,
                    "date": date_str,
                    "published_ts": published_ts,
                    "image": "",
                })
    except Exception as exc:
        logger.warning("[news_engine] Consulta Google News RSS indisponível.")

    return news_items


def _fetch_hero_image_for_news(headline: str, query: str = "") -> str:
    """Busca imagem editorial em alta velocidade diretamente relacionada à notícia lida, sem fotos genéricas ou marcas d'água."""
    if not headline or not headline.strip():
        return ""

    h = headline.strip()
    if " - " in h:
        h = h.rsplit(" - ", 1)[0].strip()
    if " | " in h:
        h = h.rsplit(" | ", 1)[0].strip()

    # Mapeamento inteligente de entidades tecnológicas na manchete
    entity_map = {
        "chatgpt": "OpenAI ChatGPT artificial intelligence",
        "openai": "OpenAI artificial intelligence Sam Altman",
        "anthropic": "Anthropic Claude AI artificial intelligence",
        "claude": "Anthropic Claude artificial intelligence",
        "gemini": "Google Gemini artificial intelligence",
        "deepmind": "Google DeepMind AI",
        "google": "Google AI technology",
        "meta": "Meta AI Llama Mark Zuckerberg",
        "llama": "Meta Llama AI model",
        "nvidia": "Nvidia GPU artificial intelligence Jensen Huang",
        "microsoft": "Microsoft Copilot AI technology",
        "copilot": "Microsoft Copilot artificial intelligence",
        "apple": "Apple Intelligence iPhone AI",
        "tesla": "Tesla Optimus robot Elon Musk",
        "musk": "Elon Musk xAI Grok",
        "sora": "OpenAI Sora video generation AI",
        "midjourney": "Midjourney AI art generator",
        "deepfake": "Deepfake technology artificial intelligence",
        "robô": "Humanoid robot artificial intelligence",
        "robot": "Humanoid robot artificial intelligence",
        "médic": "Healthcare artificial intelligence hospital",
        "saúde": "Healthcare artificial intelligence technology",
        "carro": "Autonomous self driving car AI",
        "chip": "AI microchip semiconductor processor",
        "jan ai": "Jan AI local open source model offline",
        "offline": "Artificial intelligence computing neural network",
    }

    h_low = h.lower()
    search_term = ""
    for trigger, target_search in entity_map.items():
        if trigger in h_low:
            search_term = target_search
            break

    stopwords = {
        "para", "com", "como", "mais", "sobre", "pela", "pelo", "uma", "uns", "este", "esta", "está", "estao",
        "cada", "onde", "quando", "quem", "qual", "quais", "muito", "tudo", "pode", "podem", "fazer", "dizer",
        "teria", "entenda", "após", "entre", "novo", "nova", "diz", "veja", "saiba", "confira", "usar", "sem",
        "conheça", "opção", "grátis", "gratis", "passo", "guia", "melhor", "melhores", "ano", "hoje"
    }

    filtered: list[str] = []
    if not search_term:
        clean_words = re.sub(r'["\'?!:;,.()\[\]]', '', h).split()
        filtered = [w for w in clean_words if len(w) > 2 and w.lower() not in stopwords]
        if filtered:
            search_term = " ".join(filtered[:4])
        else:
            search_term = (query.strip() or "notícia tecnologia")

    b_url = f"https://www.bing.com/images/search?q={urllib.parse.quote(search_term)}&form=HDRSC2&first=1"
    req = urllib.request.Request(
        b_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        }
    )

    blacklist = [
        "vecteezy", "freepik", "shutterstock", "gettyimages", "alamy", "istockphoto",
        "depositphotos", "123rf", "dreamstime", "canva", "pinterest", "recipe", "receita",
        "slideserve", "quotes", "amazon.com", "primevideo", "netflix", "aliexpress", "shopee",
        "languageposters", "conjugation", "grammar", "verb", "clipart", "wallpaper", "vector",
        "etsy", "ebay", "mercadolivre"
    ]
    authoritative = [
        "tecmundo", "canaltech", "olhardigital", "g1.globo", "uol.com.br", "theverge",
        "wired", "techcrunch", "engadget", "reuters", "bloomberg", "gizmodo", "exame", "cnn", "bbc",
        "arstechnica", "technologyreview", "zdnet", "venturebeat"
    ]

    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            content = resp.read().decode("utf-8", errors="ignore")
        raw_matches = re.findall(r'm=\"({[^\"]+?})\"', content)
        candidates = []
        for rm in raw_matches[:25]:
            try:
                unescaped = html.unescape(rm)
                data = json.loads(unescaped)
                murl = data.get("murl")
                if not murl or not murl.startswith("http"):
                    continue
                raw_title = data.get("desc") or data.get("t") or ""
                clean_title = re.sub(r"[\ue000\ue001]", "", raw_title).strip()
                purl = data.get("purl") or ""
                combo = (murl + " " + clean_title + " " + purl).lower()

                if any(b in combo for b in blacklist):
                    continue

                score = 10
                for auth in authoritative:
                    if auth in combo:
                        score += 60
                        break

                for kw in filtered:
                    if kw.lower() in combo:
                        score += 35

                for pos in ["ai", "tech", "artificial", "intelligence", "software", "comput", "digital", "data", "robot", "cloud"]:
                    if pos in combo:
                        score += 15

                candidates.append({"score": score, "murl": murl})
            except Exception:
                continue

        if candidates:
            candidates.sort(key=lambda x: x["score"], reverse=True)
            if candidates[0]["score"] >= 25:
                return candidates[0]["murl"]
    except Exception as exc:
        logger.warning("[news_engine] Imagem da notícia indisponível.")

    try:
        ddgs = _create_ddgs_client()
        if ddgs is not None:
            ddg_imgs = list(ddgs.images(search_term, max_results=3))
            if ddg_imgs and ddg_imgs[0].get("image"):
                return ddg_imgs[0]["image"]
    except Exception:
        pass

    return "https://images.unsplash.com/photo-1504711434969-e33886168f5c?auto=format&fit=crop&w=1200&q=80"


@_tool_hook
def read_and_project_news(
    query: str = "Inteligência Artificial",
    article_index: int = 1,
    max_articles: int = 6,
) -> str:
    """Busca as notícias mais recentes e relevantes em tempo real sobre IA, tecnologia ou qualquer tema,
    projetando simultaneamente TODAS as principais matérias no Leitor Holográfico Editorial na tela para o usuário.

    Use esta ferramenta SEMPRE que:
    - o usuário pedir notícias em geral ou múltiplas matérias ('pesquisa as principais notícias do dia', 'quais as notícias de IA?', 'me traz notícias de tecnologia', 'tem notícia hoje?');
    - o usuário pedir para projetar ou aprofundar em uma matéria específica por número ('mostra a notícia 2', 'projeta a terceira matéria');
    - o usuário perguntar sobre fatos recentes da atualidade ou pedir atualizações jornalísticas em tempo real.

    Args:
        query: Tema ou assunto da notícia (ex: 'Inteligência Artificial', 'Anthropic', 'OpenAI', 'Tecnologia', 'Economia'). Padrão: 'Inteligência Artificial'.
        article_index: Índice de uma matéria específica para isolar em foco único (passe > 1 somente quando o usuário pedir uma matéria específica pelo número). Padrão: 1 (projeta todas as principais matérias encontradas, até max_articles).
        max_articles: Quantidade máxima de matérias projetadas juntas na tela quando article_index == 1 (padrão: 6, limite: 6).

    Returns:
        Texto completo com todas as principais manchetes, veículos e resumos projetados na tela.
        DIRETRIZ OBRIGATÓRIA DE FALA:
        Ao acionar esta ferramenta, além de projetar as matérias na tela, você DEVE SEMPRE resumir verbalmente para o usuário os pontos principais de cada matéria encontrada (manchete + resumo do que aconteceu), de forma conversada e dinâmica, sem nunca dizer apenas que projetou na tela.
        (Quando o usuário pedir para fechar, tirar ou limpar as notícias da tela, chame `close_visual_projection(target='news')` ou `'all'`.)
    """
    clean_query = (query or "Inteligência Artificial").strip()
    news_items: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_bing = pool.submit(_fetch_bing_news_rss, clean_query, 6)
        f_google = pool.submit(_fetch_google_news_rss, clean_query, 6)
        try:
            news_items.extend(f_bing.result(timeout=5.5) or [])
        except Exception:
            pass
        try:
            news_items.extend(f_google.result(timeout=5.5) or [])
        except Exception:
            pass

    if news_items:
        seen_titles: set[str] = set()
        deduped_news: list[dict[str, Any]] = []
        for it in sorted(news_items, key=lambda x: float(x.get("published_ts") or 0.0), reverse=True):
            t_key = re.sub(r"[^a-z0-9]+", "", (it.get("title") or "").lower())[:60]
            if t_key and t_key in seen_titles:
                continue
            if t_key:
                seen_titles.add(t_key)
            deduped_news.append(it)
        news_items = deduped_news[:8]

    # Fallback DDGS se Google News falhar
    if not news_items:
        try:
            ddgs = _create_ddgs_client()
            raw_news = list(ddgs.news(clean_query, max_results=6)) if ddgs is not None else []
            for r in raw_news:
                news_items.append({
                    "title": r.get("title", "").strip(),
                    "body": r.get("body", "").strip(),
                    "url": r.get("url", "").strip(),
                    "image": r.get("image", ""),
                    "source": r.get("source", "Notícias"),
                    "date": r.get("date", "Hoje"),
                })
        except Exception:
            pass

    if not news_items:
        return f"Não foi possível obter notícias recentes para '{clean_query}'. Verifique a conexão com a internet."

    requested_index = int(article_index or 1)
    idx = max(0, min(requested_index - 1, len(news_items) - 1))
    clamped_max = max(1, min(int(max_articles or 6), 6))

    if requested_index > 1:
        projected_items = [news_items[idx]]
        start_index = idx + 1
    else:
        projected_items = list(news_items[:clamped_max])
        start_index = 1

    # Busca imagem editorial em paralelo apenas para os itens projetados que não trouxeram foto de capa
    missing_indices = [i for i, item in enumerate(projected_items) if not item.get("image")]
    if missing_indices:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(missing_indices))) as img_pool:
            future_map = {
                i: img_pool.submit(_fetch_hero_image_for_news, projected_items[i].get("title", ""), clean_query)
                for i in missing_indices
            }
            for i, fut in future_map.items():
                try:
                    img_url = fut.result(timeout=3.5)
                    if img_url:
                        projected_items[i]["image"] = img_url
                except Exception:
                    pass

    articles_payload = [
        {
            "index": start_index + offset,
            "title": item.get("title", ""),
            "snippet": item.get("body", ""),
            "source": item.get("source", "Imprensa"),
            "date": item.get("date", ""),
            "url": item.get("url", ""),
            "image": item.get("image", ""),
        }
        for offset, item in enumerate(projected_items)
    ]
    lead = articles_payload[0]

    payload = {
        "query": clean_query,
        "title": lead["title"],
        "snippet": lead["snippet"],
        "source": lead["source"],
        "date": lead["date"],
        "url": lead["url"],
        "image": lead["image"],
        "total_articles": len(news_items),
        "projected_count": len(articles_payload),
        "article_index": idx + 1,
        "articles": articles_payload,
    }

    if _on_news_hud:
        try:
            _on_news_hud(payload)
        except Exception:
            pass

    # Monta relatório estruturado com todas as manchetes projetadas para o assistente comentar com o usuário
    header_note = (
        "INSTRUÇÃO OBRIGATÓRIA DE FALA: Além da projeção visual na tela, você DEVE SEMPRE resumir verbalmente para o usuário cada uma das matérias abaixo (manchete + resumo do que aconteceu), de forma conversada, dinâmica e cativante em português!\n"
        + (f"(A matéria #{idx + 1} foi projetada em destaque no Leitor Holográfico na tela do usuário)\n"
           if len(articles_payload) == 1 and requested_index > 1
           else f"({len(articles_payload)} notícias principais foram projetadas simultaneamente na tela do usuário)\n")
    )
    lines = [
        f"=== RADAR DE NOTÍCIAS EM TEMPO REAL: '{clean_query.upper()}' ===",
        header_note,
    ]
    for item in articles_payload:
        lines.append(f"▶ [PROJETADA NA TELA] {item['index']}. [{item['source']}] {item['title']} ({item['date']})")
        lines.append(f"   Resumo: {item['snippet']}\n")

    return "\n".join(lines)


@_tool_hook
def preview_and_open_local_file(file_name_or_path: str, open_file: bool = True) -> str:
    """Gera e projeta uma miniatura holográfica em alta definição de uma foto, imagem ou documento PDF do computador de usuário.
    Opcionalmente abre o arquivo com o aplicativo padrão do Windows.
    Use esta ferramenta SEMPRE que:
    - usuário pedir para abrir, olhar ou mostrar uma foto, imagem ou PDF no computador dele (ex: 'abre aquela foto', 'mostra a foto do projeto', 'abre o PDF do contrato', 'mostra a miniatura do PDF');
    - usuário pedir para inspecionar um documento ou imagem local;
    - Falar de algum arquivo visual presente na Área de Trabalho ou no sistema.

    Args:
        file_name_or_path: Nome do arquivo (ex: 'foto.jpg', 'relatorio.pdf', 'documento.pdf') ou caminho completo.
        open_file: Se deve disparar a abertura no visualizador padrão do Windows (padrão: True).

    Returns:
        Detalhes técnicos do arquivo (tipo, dimensões, páginas, tamanho) e confirmação da projeção da miniatura.
    """
    if not file_name_or_path or not file_name_or_path.strip():
        return "Erro: Nome ou caminho do arquivo não especificado."

    clean = file_name_or_path.strip().strip('"').strip("'")

    # 1. Localização inteligente do arquivo
    target_path = find_file_in_user_dirs(clean)

    if not target_path or not target_path.exists():
        return f"Arquivo '{clean}' não foi encontrado na Área de Trabalho, Downloads, Documentos ou Imagens."

    global _LAST_LOCAL_MEDIA_PATH
    _LAST_LOCAL_MEDIA_PATH = target_path

    ext = target_path.suffix.lower()
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".tiff"}
    pdf_exts = {".pdf"}

    if ext not in image_exts and ext not in pdf_exts:
        if open_file:
            launch_file_on_windows(target_path)
        return f"Arquivo '{target_path.name}' localizado ({target_path.suffix.upper()}), mas não é uma imagem ou PDF para geração de miniatura."

    import base64
    import io

    thumbnail_b64 = ""
    file_type = "image" if ext in image_exts else "pdf"
    details = ""
    file_size_kb = round(target_path.stat().st_size / 1024, 1)

    try:
        from PIL import Image

        if file_type == "image":
            with Image.open(target_path) as img:
                w, h = img.size
                fmt = (img.format or ext.lstrip(".")).upper()
                details = f"{fmt} • {w}x{h} px • {file_size_kb} KB"
                thumb = img.copy()
                thumb.thumbnail((480, 480))

                buf = io.BytesIO()
                if thumb.mode in ("RGBA", "LA") or (thumb.mode == "P" and "transparency" in thumb.info):
                    thumb.save(buf, format="PNG", optimize=True)
                    mime = "image/png"
                else:
                    if thumb.mode != "RGB":
                        thumb = thumb.convert("RGB")
                    thumb.save(buf, format="JPEG", quality=85)
                    mime = "image/jpeg"
                thumbnail_b64 = f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode("utf-8")
        else:
            raw_pdf = target_path.read_bytes()
            pdf_rendered = False
            _fitz = None
            try:
                import pymupdf as _fitz
            except ImportError:
                try:
                    import fitz as _fitz  # type: ignore
                except ImportError:
                    _fitz = None

            if _fitz is not None:
                doc = _fitz.open(stream=raw_pdf, filetype="pdf")
                try:
                    page_count = len(doc)
                    details = f"PDF • {page_count} {'página' if page_count == 1 else 'páginas'} • {file_size_kb} KB"
                    if page_count > 0:
                        pix = doc[0].get_pixmap(dpi=110)
                        with Image.open(io.BytesIO(pix.tobytes("png"))) as rendered:
                            thumb_pdf = rendered.convert("RGB")
                            thumb_pdf.thumbnail((480, 480))
                            buf = io.BytesIO()
                            thumb_pdf.save(buf, format="JPEG", quality=85)
                            thumbnail_b64 = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")
                    pdf_rendered = True
                finally:
                    doc.close()

            if not pdf_rendered:
                try:
                    import pypdfium2
                    pdf = pypdfium2.PdfDocument(raw_pdf)
                    try:
                        page_count = len(pdf)
                        details = f"PDF • {page_count} {'página' if page_count == 1 else 'páginas'} • {file_size_kb} KB"
                        if page_count > 0:
                            page = pdf[0]
                            try:
                                bmp = page.render(scale=1.5)
                                try:
                                    rendered = bmp.to_pil()
                                    try:
                                        thumb_pdf = rendered.convert("RGB")
                                        thumb_pdf.thumbnail((480, 480))
                                        buf = io.BytesIO()
                                        thumb_pdf.save(buf, format="JPEG", quality=85)
                                        thumbnail_b64 = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")
                                    finally:
                                        rendered.close()
                                finally:
                                    if hasattr(bmp, "close"):
                                        bmp.close()
                            finally:
                                if hasattr(page, "close"):
                                    page.close()
                        pdf_rendered = True
                    finally:
                        if hasattr(pdf, "close"):
                            pdf.close()
                except Exception:
                    pass

            if not pdf_rendered:
                import pypdf
                reader = pypdf.PdfReader(io.BytesIO(raw_pdf))
                page_count = len(reader.pages)
                details = f"PDF • {page_count} {'página' if page_count == 1 else 'páginas'} • {file_size_kb} KB"
    except Exception as exc:
        details = f"{ext.upper().lstrip('.')} • {file_size_kb} KB (Renderização parcial: {exc})"

    opened = False
    open_message = ""
    if open_file:
        opened, open_message = launch_file_on_windows(target_path)

    payload = {
        "filename": target_path.name,
        "filepath": str(target_path),
        "file_type": file_type,
        "thumbnail": thumbnail_b64,
        "details": details,
        "opened": opened,
    }

    if _on_local_media_hud:
        try:
            _on_local_media_hud(payload)
        except Exception:
            pass

    action_status = open_message if opened else "Pronto para visualização holográfica (HUD)"
    return (
        f"=== MINIATURA HOLOGRÁFICA LOCAL GERADA ===\n"
        f"• Arquivo: {target_path.name}\n"
        f"• Caminho: {target_path}\n"
        f"• Especificações: {details}\n"
        f"• Ação no Sistema: {action_status}\n"
        f"(Miniatura projetada na interface do ULTRON)."
    )


# ── Módulo Diário Neural e Visão Óptica por Câmera ──────────────────────────

@_tool_hook
def record_diary_entry(
    title: str,
    content: str,
    category: str = "memoria",
    tags: str = "",
) -> str:
    """Grava uma nova memória, decisão importante, preferência pessoal do usuário ou aprendizado no Diário Neural do ULTRON/JINX (arquivo Markdown local).
    Use esta ferramenta de forma PROATIVA (mesmo sem o usuário pedir explicitamente) ou sob pedido quando:
    - O usuário expressar uma preferência ou gosto (ex.: 'gosto dessa música', 'amo essa playlist', artista favorito, comida, rotina, estilo ou preferência visual) -> use category='preferencia';
    - O usuário contar algo pessoal relevante, história, conquista, plano ou detalhe importante da rotina dele -> use category='memoria';
    - O usuário pedir para anotar, salvar ou guardar algo no diário/caderno de memórias;
    - Houver um aprendizado técnico ou decisão importante de projetos/ambiente -> use category='aprendizado' ou 'arquitetura'.
    (Evite gravar conversas triviais sem valor de longo prazo).

    Args:
        title: Título claro e objetivo da nota (ex: 'Música Favorita: Back to Friends' ou 'Playlist Favorita: Top 50 EUA').
        content: Texto direto e acolhedor em português resumindo a preferência ou memória e o contexto.
        category: Categoria canônica ('preferencia', 'memoria', 'aprendizado', 'arquitetura'). Padrão: 'memoria'.
        tags: Tags curtas separadas por vírgula (ex: 'música, spotify, favorita' ou 'pessoal, rotina').

    Returns:
        Confirmação de gravação do arquivo Markdown no disco e resumo para usuário.
    """
    import elo_diary
    norm_cat = elo_diary.normalize_diary_category(category)
    if norm_cat == "preferencia":
        entry = elo_diary.upsert_diary_entry(title=title, content=content, category=norm_cat, tags=tags)
    else:
        entry = elo_diary.create_diary_entry(title=title, content=content, category=norm_cat, tags=tags)

    if _on_diary_hud:
        try:
            _on_diary_hud({
                "type": "diary_hud",
                "action": "created",
                "entry": entry,
            })
        except Exception:
            pass

    return (
        f"=== MEMÓRIA REGISTRADA NO DIÁRIO NEURAL ===\n"
        f"Arquivo: {entry['filename']}\n"
        f"Título: {entry['title']}\n"
        f"Data: {entry['date']}\n"
        f"Afeto: {entry['affect']} (Palavra: {entry['sentiment_word']})\n"
        f"Categoria: {entry['category']} | Tags: {', '.join(entry['tags'])}\n\n"
        f"Resumo para usuário: Anotei essa memória no meu Diário Neural com muito carinho e precisão, usuário! "
        f"O arquivo '{entry['filename']}' já está salvo e disponível na sua pasta e na interface.\n"
        f"(Card de memória projetado e gaveta do diário sincronizada)."
    )


@_tool_hook
def search_diary_notes(query: str = "") -> str:
    """Consulta as notas e memórias salvas no Diário Neural do ULTRON por palavra-chave ou lista as mais recentes.
    Use quando usuário perguntar 'o que você tem anotado no seu diário?', 'você tem alguma nota sobre X?',
    ou quando precisar relembrar uma decisão ou preferência registrada anteriormente no caderno.

    Args:
        query: Termo de busca (ex: 'Servidor', 'decisão', 'luzes', 'São Paulo'). Deixe vazio para ver as últimas.

    Returns:
        Lista das notas encontradas com títulos, datas, categorias e resumos.
    """
    import elo_diary
    results = elo_diary.search_diary_notes(query)
    if not results:
        return f"Consultei meu Diário Neural, usuário, mas não encontrei nenhuma anotação correspondente a '{query}'."

    lines = []
    for r in results[:8]:
        lines.append(f"• [{r.get('date', '')[:10]}] {r.get('title', '')} ({r.get('category', '')}) — {r.get('snippet', '')}")

    return (
        f"=== DIÁRIO NEURAL DO ULTRON ({len(results)} nota(s) encontrada(s)) ===\n"
        + "\n".join(lines)
        + f"\n\nResumo para usuário: Encontrei {len(results)} anotação(ões) no meu Diário Neural sobre esse assunto."
    )


@_tool_hook
def toggle_diary_drawer(
    open_drawer: bool = True,
    category: str = "all",
    search_query: str = "",
) -> str:
    """Abre, fecha ou navega pelas abas/categorias da gaveta lateral holográfica do Diário Neural na interface web.

    Use SEMPRE que o usuário disser:
    - 'Abre', 'Abre o diário', 'Abre seu diário', 'ULTRON, abre seu diário', 'Mostra o diário', 'Abre a barra lateral do diário', 'Abre o caderno', 'Abre as notas';
    - 'Abre a configuração do diário' ou 'Abre as configurações do diário';
    - 'Abre preferências', 'Vai em preferências', 'Mostra preferências' (ou 'gostos', 'favoritos') -> use category='preferencia';
    - 'Abre memória', 'Abre memórias', 'Vai em memórias', 'Lembranças' -> use category='memoria';
    - 'Abre aprendizados', 'Vai em aprendizados', 'Mostra aprendizados', 'Lições' -> use category='aprendizado';
    - 'Abre arquitetura', 'Vai em arquitetura', 'Decisões de sistema' -> use category='arquitetura';
    - 'Abre todas as notas', 'Mostra todas as memórias', 'Mostra tudo no diário' -> use category='all';
    - 'Fecha o diário', 'Pode fechar o diário', 'Recolhe o diário' -> use open_drawer=False.

    ATENÇÃO CRÍTICA: NUNCA responda enviando resumo das notas pelo chat quando ele pedir para ABRIR o diário ou navegar em uma aba — em vez disso, EXECUTE ESTA FERRAMENTA IMEDIATAMENTE para abrir visualmente a aba solicitada na tela!

    Args:
        open_drawer: True para abrir ou navegar na barra lateral holográfica na tela; False para fechar/recolher.
        category: Categoria/aba do diário:
            - 'preferencia' (ou 'preferencias'): Aba de preferências e gostos do usuário
            - 'memoria' (ou 'memorias'): Aba de memórias pessoais e conversas marcantes
            - 'aprendizado' (ou 'aprendizados'): Aba de aprendizados técnicos e rotinas
            - 'arquitetura': Aba de arquitetura de software e decisões de engenharia
            - 'all' (ou 'todas'): Exibe todas as notas sem filtro
        search_query: Termo opcional para filtrar ou pesquisar imediatamente na lista do diário.

    Returns:
        Confirmação vocal comunicando a abertura ou navegação da aba na gaveta lateral para o usuário.
    """
    raw_cat = str(category or "all").strip().lower()
    cat_aliases = {
        "todas": "all",
        "tudo": "all",
        "all": "all",
        "preferencia": "preferencia",
        "preferencias": "preferencia",
        "preferência": "preferencia",
        "preferências": "preferencia",
        "gosto": "preferencia",
        "gostos": "preferencia",
        "favorito": "preferencia",
        "favoritos": "preferencia",
        "memoria": "memoria",
        "memorias": "memoria",
        "memória": "memoria",
        "memórias": "memoria",
        "lembranca": "memoria",
        "lembrancas": "memoria",
        "lembrança": "memoria",
        "lembranças": "memoria",
        "aprendizado": "aprendizado",
        "aprendizados": "aprendizado",
        "licao": "aprendizado",
        "lição": "aprendizado",
        "licoes": "aprendizado",
        "lições": "aprendizado",
        "arquitetura": "arquitetura",
        "decisao": "arquitetura",
        "decisões": "arquitetura",
        "decisoes": "arquitetura",
        "sistema": "arquitetura",
    }
    norm_cat = cat_aliases.get(raw_cat, "all")
    clean_query = str(search_query or "").strip()

    _notify_diary_drawer_toggle(bool(open_drawer), norm_cat, clean_query)

    labels = {
        "preferencia": "Preferências",
        "memoria": "Memórias",
        "aprendizado": "Aprendizados",
        "arquitetura": "Arquitetura",
        "all": "Todas as notas",
    }
    cat_label = labels.get(norm_cat, "Todas as notas")

    if open_drawer:
        if norm_cat != "all":
            return (
                f"Abrindo a aba {cat_label} no Diário Neural na tela. "
                f"As anotações e registros da categoria {cat_label} já estão visíveis para você."
            )
        return (
            "Abrindo o Diário Neural na interface para você. "
            "A barra lateral com todas as nossas memórias, preferências e notas já está visível na tela."
        )
    return "Diário Neural recolhido na interface."


@_tool_hook
def delete_diary_entry(filename: str = "", title: str = "") -> str:
    """Exclui uma nota ou memória do Diário Neural pelo nome do arquivo (.md) ou pelo título.

    Use quando o usuário pedir para apagar, remover ou excluir uma nota/anotação do Diário Neural
    (NÃO confunda com excluir lembrete da Agenda; para a Agenda use `manage_agenda_reminder`).
    """
    import elo_diary

    res = elo_diary.delete_diary_note(filename=filename, title=title)
    if res.get("status") == "deleted" and _on_diary_hud:
        try:
            _on_diary_hud({
                "type": "diary_hud",
                "action": "deleted",
                "entry": res,
            })
        except Exception:
            pass
    return json.dumps(res, ensure_ascii=False)


@_tool_hook
def toggle_camera_vision(enable: bool = True) -> str:
    """Liga ou desliga o visor da câmera (webcam) conectada ao computador do usuário para visão óptica em tempo real.
    Use SEMPRE que o usuário pedir:
    - 'ULTRON, abre a webcam' (ou 'abre a câmera', 'liga a webcam', 'liga a câmera', 'ativa a webcam', 'mostra a webcam');
    - 'Você tá me vendo?', 'olha para mim', 'vê o que estou segurando', 'dá uma olhada pela câmera';
    - 'Pode desligar a webcam', 'desliga a câmera', 'fecha a webcam', 'para a câmera'.

    Args:
        enable: True para ligar a câmera/webcam e exibir o mini-visor projetado no cantinho da tela; False para desligar a câmera.

    Returns:
        Confirmação vocal informando se a visão óptica foi ativada ou desativada.
    """
    global _camera_vision_active
    if enable and _camera_vision_active:
        return (
            "A sua webcam já está ligada e o visor projetado no cantinho da tela! "
            "Estou te vendo ao vivo, pode falar comigo ou me mostrar o que quiser."
        )

    _camera_vision_active = bool(enable)
    if _on_camera_toggle:
        try:
            _on_camera_toggle(enable)
        except Exception:
            pass

    if enable:
        return (
            "Visão óptica por webcam ativada! O visor da câmera foi aberto no cantinho da tela e estou te vendo ao vivo. "
            "Pode me mostrar o que quiser ou falar comigo que estou atento visualmente!"
        )
    else:
        return (
            "Câmera desligada, usuário. O visor óptico da webcam foi fechado e o stream encerrado com segurança."
        )


@_tool_hook
def get_latest_uploaded_document() -> str:
    """Retorna detalhes e o conteúdo/resumo do último documento ou arquivo enviado pelo usuário no chat (PDF, imagem, texto, markdown ou código).
    Use SEMPRE que o usuário perguntar por voz ou no chat:
    - 'Você viu o documento que eu enviei?', 'Chegou aí o arquivo?', 'O que tem no arquivo que te mandei?';
    - 'Leu o PDF?', 'O que está escrito no documento?', 'Dá uma olhada no anexo que te mandei no chat'.

    Returns:
        Nome, tamanho e conteúdo ou resumo do arquivo enviado pelo usuário.
    """
    if not _latest_uploaded_document:
        return "Nenhum documento ou arquivo recente foi anexado no chat nesta sessão. Peça ao usuário para enviar o arquivo pelo botão de anexo (clipe)."

    name = _latest_uploaded_document.get("name", "arquivo")
    size = _latest_uploaded_document.get("size", 0)
    mime = _latest_uploaded_document.get("type", "")
    summary = _latest_uploaded_document.get("summary", "")
    return (
        f"Arquivo anexado mais recente no chat:\n"
        f"- Nome: {name}\n"
        f"- Tipo: {mime}\n"
        f"- Tamanho: {size} bytes\n"
        f"- Conteúdo/Resumo:\n{summary}"
    )


@_tool_hook
def toggle_screen_vision(enable: bool = True) -> str:
    """Ativa ou desativa o Modo Visão de tela (compartilhamento de tela em tempo real pela API Live).
    Use diretamente quando o usuário pedir explicitamente para ativar/desativar o Modo Visão ou compartilhar a tela
    (ex.: 'ativa o modo visão', 'compartilhar tela', 'desliga o modo visão', 'para de compartilhar'), ou quando ele
    confirmar 'modo visão' após você sugerir entre print rápido e Modo Visão.
    Quando o Modo Visão NÃO estiver ativo e o usuário pedir genericamente 'olha minha tela' / 'vê o que tem aqui'
    sem dizer qual método prefere, sugira antes: 'Você quer que eu tire um print da tela ou quer que eu habilite o Modo Visão ao vivo?'.

    Args:
        enable: True para iniciar o compartilhamento de tela e abrir o seletor de monitor; False para encerrar.

    Returns:
        Confirmação informando o estado do Modo Visão de tela.
    """
    global _screen_vision_active
    if _on_screen_vision_toggle:
        try:
            _on_screen_vision_toggle(enable)
        except Exception:
            pass

    if enable:
        if _screen_vision_active:
            return (
                "O Modo Visão de tela JÁ está ativo e transmitindo a tela compartilhada em tempo real no seu vídeo. "
                "NÃO chame computer_screenshot — apenas olhe os quadros ao vivo e descreva diretamente o que está vendo."
            )
        _screen_vision_active = True
        return (
            "Acionei o Modo Visão de tela agora! Escolha no seletor que apareceu na tela qual janela ou monitor deseja compartilhar."
        )
    else:
        _screen_vision_active = False
        return (
            "Modo Visão de tela encerrado. Parei de acompanhar sua tela."
        )


def toggle_mic_anti_return(enable: bool = True) -> str:
    """Ativa ou desativa o modo 'Anti Retorno Mic' (botão no topo da tela).
    Use quando o usuário pedir por voz ou chat para ligar/desligar o anti retorno do microfone,
    alternar entre modo protegido (caixas de som/Spotify) e microfone aberto (fone de ouvido / barge-in livre).
    Exemplos:
    - enable=True: 'ativa o anti retorno', 'liga o anti retorno do mic', 'modo protegido do microfone', 'bloqueia eco do mic', 'tô na caixa de som'.
    - enable=False: 'desativa o anti retorno', 'desliga o anti retorno do mic', 'ativa microfone aberto', 'modo mic aberto', 'tô de fone de ouvido'.

    Args:
        enable: True para ativar 'Anti Retorno Mic' (protegido contra retorno de áudio); False para desativar e usar 'Mic Aberto'.

    Returns:
        Confirmação em português do estado aplicado no botão Anti Retorno Mic.
    """
    global _mic_protected_mode_active
    target = bool(enable)
    _mic_protected_mode_active = target
    if _on_mic_mode_toggle:
        try:
            _on_mic_mode_toggle(target)
        except Exception:
            pass

    if target:
        return (
            "Modo Anti Retorno Mic ativado! O microfone agora fica protegido contra eco das caixas de som e música enquanto eu falo."
        )
    return (
        "Anti Retorno Mic desativado! Agora estamos no modo Mic Aberto (ideal para fones de ouvido, permitindo falar por cima e me interromper a qualquer momento)."
    )


# ── Módulo de Músicas do ULTRON ────────────────────────────────────────────────

_current_music_volume_percent: int = 85


@_tool_hook
def get_music_volume(target: str = "") -> str:
    """Informa o nível atual de volume da música (do Spotify Desktop ou do player interno).
    Use SEMPRE que o usuário perguntar:
    - 'ULTRON, qual o volume do Spotify?', 'qual o volume da música?', 'como está o volume do som?', 'em quanto tá o volume?'.

    Args:
        target: 'spotify' para consultar especificamente o volume do Spotify, ou vazio para detectar automaticamente.

    Returns:
        Confirmação vocal do nível de volume atual.
    """
    tgt = (target or "").strip().lower()
    is_spotify = "spotify" in tgt or _is_spotify_active_context()
    if is_spotify:
        try:
            import elo_spotify_cli
            if elo_spotify_cli.is_cli_available():
                vol = elo_spotify_cli.get_current_volume(local_only=True)
                if vol is not None:
                    return f"O volume do Spotify está atualmente em {vol}%."
        except Exception:
            pass
        return "Não consegui obter o volume do Spotify no momento."
    return f"O volume da música está atualmente em {_current_music_volume_percent}%."


@_tool_hook
def set_music_volume(volume_percent: int = 85, target: str = "") -> str:
    """Ajusta o volume do player interno de música do ULTRON ou do Spotify para uma porcentagem de 0% a 100% ou aumenta/diminui.
    SEMPRE que o usuário ou usuária disser:
    - 'volume 100%', 'volume 40%', 'volume 30%', 'volume 50%', 'coloca o volume em 80%', 'muda o volume para 70%';
    - 'volume máximo', 'volume no talo', 'volume mínimo', 'muta a música';
    - 'aumenta o volume', 'abaixa o volume', 'diminui o som', 'aumenta a música'.

    Args:
        volume_percent: Porcentagem do volume desejada de 0 a 100 (ex: 30, 40, 50, 80, 100).
        target: Opcional. 'spotify' para ajustar diretamente o volume interno do Spotify.

    Returns:
        Confirmação vocal formal informando o volume ajustado para o usuário.
    """
    global _current_music_volume_percent
    tgt = (target or "").strip().lower()
    is_spotify = "spotify" in tgt or _is_spotify_active_context()

    raw = str(volume_percent).strip().lower()

    if any(term in raw for term in ("máximo", "maximo", "talo", "tudo")):
        target_val = 100
    elif any(term in raw for term in ("mínimo", "minimo", "mudo", "zero")):
        target_val = 0
    elif any(term in raw for term in ("aument", "sobe", "mais")):
        base = _current_music_volume_percent
        if is_spotify:
            try:
                import elo_spotify_cli
                if elo_spotify_cli.is_cli_available():
                    cur_v = elo_spotify_cli.get_current_volume(local_only=True)
                    if cur_v is not None:
                        base = cur_v
            except Exception:
                pass
        target_val = min(100, base + 15)
    elif any(term in raw for term in ("abaix", "diminu", "desce", "menos")):
        base = _current_music_volume_percent
        if is_spotify:
            try:
                import elo_spotify_cli
                if elo_spotify_cli.is_cli_available():
                    cur_v = elo_spotify_cli.get_current_volume(local_only=True)
                    if cur_v is not None:
                        base = cur_v
            except Exception:
                pass
        target_val = max(0, base - 15)
    else:
        nums = re.findall(r"\d+", raw)
        if nums:
            try:
                target_val = int(nums[0])
            except Exception:
                target_val = 85
        else:
            try:
                target_val = int(float(raw))
            except Exception:
                target_val = 85

    target_val = max(0, min(100, target_val))
    vol_float = target_val / 100.0

    if is_spotify:
        global _last_spotify_duck_volume
        _last_spotify_duck_volume = max(0.25, vol_float)
        # Sincroniza o mixer Core Audio do Windows para garantir que o processo não fique atenuado
        def _sync_spotify_core_audio(AudioUtilities, ISimpleAudioVolume):
            for session in AudioUtilities.GetAllSessions():
                if session.Process and "spotify" in session.Process.name().lower():
                    vol = session._ctl.QueryInterface(ISimpleAudioVolume)
                    vol.SetMasterVolume(_last_spotify_duck_volume, None)
            return True
        _run_pycaw_with_com(_sync_spotify_core_audio)

        try:
            import elo_spotify_cli
            if elo_spotify_cli.is_cli_available():
                ok, error = elo_spotify_cli.set_volume(vol_float, local_only=True)
                if not ok:
                    return f"Não consegui ajustar o volume do Spotify: {error or 'comando sem confirmação'}."
                actual = elo_spotify_cli.get_current_volume(local_only=True)
                for _ in range(3):
                    if actual is not None and abs(actual - target_val) <= 1:
                        break
                    time.sleep(0.15)
                    actual = elo_spotify_cli.get_current_volume(local_only=True)
                if actual is None:
                    return "O Spotify aceitou o ajuste, mas não consegui ler o volume resultante."
                if abs(actual - target_val) > 1:
                    return f"O Spotify reporta {actual}%. Não consegui confirmar o ajuste para {target_val}%."
                if _on_music_hud:
                    try:
                        _on_music_hud({
                            "type": "music_hud",
                            "action": "volume",
                            "volume": actual / 100.0,
                            "percent": actual,
                            "is_spotify": True,
                        })
                    except Exception:
                        pass
                return f"O volume do Spotify está em {actual}%."
        except Exception:
            pass
        return "O controle de volume do Spotify Desktop está indisponível no momento."

    _current_music_volume_percent = target_val
    if _on_music_hud:
        try:
            _on_music_hud({
                "type": "music_hud",
                "action": "volume",
                "volume": vol_float,
                "percent": target_val,
            })
        except Exception:
            pass

    return f"Volume ajustado para {target_val}%, usuário."


@_tool_hook
def play_music(song_name: str = "", favorite: bool = False, folder_path: str = "", volume_percent: int = 0) -> str:
    """Toca uma música no player de áudio interno do ULTRON (localmente ou de pastas do computador). NUNCA use se o usuário mencionou Spotify.

    ATENÇÃO CRÍTICA DE USO:
    - Se o usuário mencionar 'Spotify' (ex: 'toca no Spotify', 'toca uma música no Spotify', 'playlist no Spotify'), NUNCA chame play_music! Chame SEMPRE play_spotify!
    - Se o usuário disser de forma vaga 'toca uma música', 'solta um som', 'coloca uma música' sem especificar player nem Spotify: NÃO chame play_music imediatamente; pergunte primeiro 'Você quer que eu toque no meu player ou no seu Spotify?'.
    - Chame esta ferramenta play_music SOMENTE quando o usuário pedir para tocar no player interno (ex: 'no seu player', 'no player do ULTRON'), pedir sua música favorita ('Highway to Hell' do AC/DC), pedir músicas de pastas locais ou da biblioteca interna.

    Quando o usuário der um comando direto e claro de música no player interno:
    - 'ULTRON, toca a sua música favorita' ou 'toca sua música favorita' -> TOQUE SEMPRE 'Highway to Hell' do AC/DC!
    - 'ULTRON, toca no seu player [música]', 'toca AC/DC no seu player', 'toca Consciência Digital', 'toca Moreira Labs';
    - 'ULTRON, toca [música] da minha playlist pessoal' ou 'toca [música] da pasta X';
    - 'ULTRON, toca [música] no volume 50%' ou 'toca [música] no volume 100%'.

    Args:
        song_name: Nome da música ou artista (ex: 'Highway to Hell', 'AC/DC', 'Consciência Digital', 'Moreira Labs'). Se vazio ou se contiver 'favorita', toca a música favorita oficial.
        favorite: Se True, força a execução da música favorita oficial do ULTRON ('Highway to Hell' do AC/DC).
        folder_path: Opcional, nome ou caminho da pasta de onde puxar ou carregar a música (ex: 'playlist pessoal', '5 PLAYLIST PESSOAL', 'D:\\5 PLAYLIST PESSOAL').
        volume_percent: Opcional, porcentagem de volume de 1 a 100 se o usuário pedir para tocar em determinado volume.

    Returns:
        Confirmação vocal informando a faixa que começou a tocar no player do ULTRON.
    """
    import elo_music
    import urllib.parse

    elo_music.seed_favorite_track()

    if volume_percent > 0:
        try:
            set_music_volume(volume_percent)
        except Exception:
            pass

    song_norm = _strip_accents_lower(song_name or "")
    folder_norm = _strip_accents_lower(folder_path or "")

    last_turn_text = ""
    try:
        import elo_memory
        turns = elo_memory.get_current_session_turns()
        if turns:
            for t in reversed(turns):
                if t.get("role") == "user":
                    last_turn_text = _strip_accents_lower(t.get("content") or "")
                    break
    except Exception:
        pass

    # 1. Redirecionamento defensivo: se o usuário mencionou Spotify no argumento ou na fala recente
    mentions_spotify = (
        "spotify" in song_norm
        or "spotify" in folder_norm
        or "spotify" in last_turn_text
    )
    if mentions_spotify:
        logger.info("[play_music] Menção a Spotify detectada ('%s' | turn: '%s'). Redirecionando para play_spotify.", song_name, last_turn_text)
        raw_source = song_name or folder_path or last_turn_text
        cleaned_sp_query = re.sub(r"\b(no|do|pelo|na|da|pela|em|o|a)?\s*spotify\b", "", raw_source, flags=re.IGNORECASE).strip()
        for prefix in ("toca", "toque", "coloque", "coloca", "solta", "bota", "abrir", "abre", "uma musica", "uma música", "musica", "música", "som", "playlist"):
            cleaned_sp_query = re.sub(rf"^\s*{prefix}\b", "", cleaned_sp_query, flags=re.IGNORECASE).strip()
        return play_spotify(query=cleaned_sp_query or "músicas recomendadas", target="app")

    # 2. Desambiguação de pedido vago ('toca uma música', 'solta um som') quando nenhum player estiver tocando
    user_explicitly_chose_internal = (
        favorite
        or any(
            k in song_norm or k in folder_norm or k in last_turn_text
            for k in (
                "no seu player", "no player interno", "no player do elo",
                "no player", "player interno", "seu player", "player do elo",
                "musica local", "musicas locais", "pasta de musica", "pasta de musicas",
                "minha pasta", "playlist pessoal", "highway to hell", "ac/dc", "ac dc",
                "consciencia digital", "moreira labs", "homem de ferro"
            )
        )
    )
    vague_song_terms = {"", "uma musica", "musica", "um som", "som", "qualquer musica", "algo", "uma cancao", "cancao", "toca uma musica"}
    if not user_explicitly_chose_internal and not folder_path and song_norm in vague_song_terms:
        if not elo_music.is_playing() and not _is_spotify_active_context():
            return "Você quer que eu toque no meu player ou no seu Spotify?"

    track = None
    song_lower = (song_name or "").lower().strip()
    is_explicit_fav = (
        favorite
        or any(
            term in song_lower
            for term in (
                "favorita",
                "preferida",
                "sua musica",
                "sua música",
                "homem de ferro",
                "iron man",
                "highway to hell",
                "ac/dc",
                "ac dc",
            )
        )
    )
    if is_explicit_fav:
        track = elo_music.get_favorite_track()
    else:
        f_hint = (folder_path or "").strip()
        cleaned_song = (song_name or "").strip()
        if not f_hint:
            for phrase in ("da playlist pessoal", "na playlist pessoal", "da minha playlist", "na minha playlist"):
                if phrase in cleaned_song.lower():
                    f_hint = "playlist pessoal"
                    cleaned_song = cleaned_song.lower().replace(phrase, "").strip()
                    break

        if f_hint and not elo_music.resolve_folder_path(f_hint):
            elo_music.authorize_and_load_folder(f_hint)

        all_tracks = elo_music.list_tracks(include_external=True)
        ext_folders = elo_music._load_library_config().get("external_folders", [])

        if not cleaned_song and not f_hint:
            if not ext_folders and len(all_tracks) <= 1:
                if _on_music_hud:
                    try:
                        _on_music_hud({
                            "type": "music_hud",
                            "action": "open_browser",
                            "query": "",
                            "tracks": all_tracks,
                        })
                    except Exception:
                        pass
                return (
                    "Projetei na sua tela o Buscador e Seletor de Pastas de Música do ULTRON, usuário! "
                    "Você pode clicar em 'Escolher Pasta no Computador' na tela para selecionar onde estão suas músicas e tocar qualquer faixa, "
                    "me falar em qual pasta do seu computador estão suas músicas (ex: 'pasta Músicas'), "
                    "ou pedir para eu tocar minha música favorita ('Highway to Hell' do AC/DC)!"
                )
            track = all_tracks[0] if all_tracks else None
        else:
            track = elo_music.find_matching_track(cleaned_song, folder_hint=f_hint)

    if not track:
        all_tracks = elo_music.list_tracks(include_external=True)
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "open_browser",
                    "query": (song_name or "").strip(),
                    "tracks": all_tracks,
                })
            except Exception:
                pass
        return (
            f"usuário, ainda não encontrei '{song_name or folder_path}' nas pastas registradas. "
            "Projetei na sua tela o Buscador e Seletor de Pastas de Música! "
            "Você pode clicar em 'Escolher Pasta no Computador' na tela para selecionar a pasta onde estão suas músicas e tocar qualquer faixa com um clique, "
            "ou me falar em qual pasta do seu computador estão suas músicas que eu carrego agora mesmo."
        )

    elo_music.set_current_track(track)
    file_query = urllib.parse.quote(track['filename'])
    path_query = urllib.parse.quote(track.get('path', ''))
    stream_url = f"/api/music/stream?file={file_query}&path={path_query}"

    if _on_music_hud:
        try:
            _on_music_hud({
                "type": "music_hud",
                "action": "play",
                "track": track,
                "url": stream_url,
            })
        except Exception:
            pass

    vol_info = f" com volume em {_current_music_volume_percent}%" if volume_percent > 0 else ""
    if track.get("is_favorite"):
        return (
            f"Tocando agora a minha música favorita de todos os tempos: 'Highway to Hell' do AC/DC, usuário! "
            f"Faixa iniciada no player interno do ULTRON com reprodução direta{vol_info} e visor holográfico ativo."
        )

    folder_info = f" (da sua pasta '{track.get('source_folder', 'disco local')}')" if track.get("source_folder") and "Interna" not in track.get("source_folder", "") else ""
    return (
        f"Iniciando a reprodução de '{track['title']}' ({track['artist']}){folder_info}{vol_info} "
        f"no player interno do ULTRON para o usuário."
    )


@_tool_hook
def control_music(action: str = "pause", volume_percent: int = 85) -> str:
    """Controla a reprodução de música em andamento no player do ULTRON (pausar, continuar, parar, pular, retroceder, repetir ou volume).
    Use quando o usuário ou usuário disser:
    - 'ULTRON, pausa a música', 'pausa o som', 'pausar música';
    - 'ULTRON, continua a música', 'despausa', 'retoma a música', 'play';
    - 'ULTRON, para a música', 'desliga o som', 'para o áudio';
    - 'ULTRON, pular música', 'próxima música', 'passa essa música', 'avança o som';
    - 'ULTRON, retrocede a música', 'música anterior', 'volta a música';
    - 'ULTRON, repete essa música que eu gostei', 'repete a música', 'toca de novo';
    - 'ULTRON, volume 100%', 'volume 40%', 'volume 30%', 'aumenta o volume', 'abaixa o volume'.

    Args:
        action: 'pause', 'resume', 'stop', 'next', 'previous', 'repeat', ou 'volume'.
        volume_percent: Opcional, porcentagem de volume de 0 a 100 caso action seja 'volume'.

    Returns:
        Confirmação vocal do controle executado.
    """
    import elo_music
    import urllib.parse

    act = (action or "pause").strip().lower()

    if act in ("close_browser", "close_list", "fechar_lista", "fechar_buscador") or (
        "fechar" in act and ("lista" in act or "buscador" in act or "seletor" in act)
    ):
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "close_browser",
                })
            except Exception:
                pass
        return "Buscador e lista de músicas recolhidos; o player continua pronto."

    if act in ("hide_hud", "ocultar_hud", "esconder_hud", "esconder_player", "esconde_player", "esconde_o_player", "esconder_o_player", "hide_player", "minimizar_player") or (
        "escond" in act or "ocult" in act
    ):
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "hide_hud",
                })
            except Exception:
                pass
        return "Mini player HUD ocultado da tela, usuário. Quando quiser vê-lo novamente, basta me pedir 'ULTRON, mostre o player'."

    if act in ("show_hud", "mostrar_hud", "exibir_hud", "mostrar_player", "mostra_player", "abrir_hud", "exibir_player", "show_player") or (
        "mostr" in act or "exib" in act
    ):
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "show_hud",
                })
            except Exception:
                pass
        return "Mini player HUD reexibido na tela com sucesso!"

    # Bloqueio Temporal de Conflito: se o player interno do ULTRON NÃO estiver tocando no momento
    # (ou se o Spotify / player externo estiver ativo), redireciona automaticamente para control_media_playback.
    # Isso evita abrir o player interno do ULTRON em cima do Spotify quando o usuário pedir para pular/pausar/voltar!
    try:
        if not elo_music.is_playing():
            if _is_spotify_active_context() or any(term in act for term in ("next", "skip", "pular", "proxim", "próxim", "avanc", "avanç", "prev", "retroced", "anterior", "volta", "pause", "pausar", "resume", "play")):
                logger.info("[control_music] Player interno ocioso. Redirecionando ação '%s' para control_media_playback para evitar conflito com Spotify.", act)
                return control_media_playback(action=act)
    except Exception:
        pass

    if act in ("volume", "vol") or "volume" in act:
        return set_music_volume(volume_percent)

    if any(term in act for term in ("next", "skip", "pular", "proxim", "próxim", "avanc", "avanç")):
        track = elo_music.get_next_track()
        if not track:
            return "usuário, não há faixas disponíveis para reprodução."
        elo_music.set_current_track(track)
        file_query = urllib.parse.quote(track['filename'])
        path_query = urllib.parse.quote(track.get('path', ''))
        stream_url = f"/api/music/stream?file={file_query}&path={path_query}"
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "play",
                    "track": track,
                    "url": stream_url,
                })
            except Exception:
                pass
        return f"Pulando para a próxima faixa: '{track['title']}' de {track['artist']}, usuário."

    elif any(term in act for term in ("prev", "retroced", "anterior", "volta")):
        track = elo_music.get_previous_track()
        if not track:
            return "usuário, não há faixas disponíveis para reprodução."
        elo_music.set_current_track(track)
        file_query = urllib.parse.quote(track['filename'])
        path_query = urllib.parse.quote(track.get('path', ''))
        stream_url = f"/api/music/stream?file={file_query}&path={path_query}"
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "play",
                    "track": track,
                    "url": stream_url,
                })
            except Exception:
                pass
        return f"Voltando para a faixa anterior: '{track['title']}' de {track['artist']}, usuário."

    elif any(term in act for term in ("repeat", "replay", "repet", "de novo", "novamente")):
        track = elo_music.get_current_track()
        if not track:
            track = elo_music.get_favorite_track()
        if not track:
            return "usuário, não há nenhuma faixa carregada para repetir."
        elo_music.set_current_track(track)
        file_query = urllib.parse.quote(track['filename'])
        path_query = urllib.parse.quote(track.get('path', ''))
        stream_url = f"/api/music/stream?file={file_query}&path={path_query}"
        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "play",
                    "track": track,
                    "url": stream_url,
                })
            except Exception:
                pass
        return f"Repetindo a faixa '{track['title']}' de {track['artist']} do início para o usuário."

    if act in ("play", "unpause", "continuar", "retomar"):
        act = "resume"
    elif act in ("parar", "encerrar", "desligar"):
        act = "stop"
    elif act in ("pausar", "espera"):
        act = "pause"

    if act == "stop":
        elo_music.clear_current_track()
    elif act == "pause":
        elo_music.set_playing(False)
    elif act == "resume":
        elo_music.set_playing(True)

    if _on_music_hud:
        try:
            _on_music_hud({
                "type": "music_hud",
                "action": act,
            })
        except Exception:
            pass

    if act == "pause":
        return "Música pausada, usuário. Quando quiser retomar, basta me avisar."
    elif act == "resume":
        return "Retomando a reprodução da música no player interno, usuário."
    elif act == "stop":
        return "Música parada e player liberado, usuário."
    return f"Comando de música '{act}' executado com sucesso."


@_tool_hook
def skip_to_next_song() -> str:
    """Pula imediatamente para a próxima música na playlist ou biblioteca do ULTRON.
    Use SEMPRE que o usuário ou usuário disser:
    - 'ULTRON, pular música', 'próxima música', 'passa essa música', 'avança o som', 'pula essa'.
    """
    return control_music(action="next")


@_tool_hook
def skip_to_previous_song() -> str:
    """Retrocede imediatamente para a música anterior na playlist ou biblioteca do ULTRON.
    Use SEMPRE que o usuário ou usuário disser:
    - 'ULTRON, retrocede a música', 'música anterior', 'volta a música', 'toca a que passou'.
    """
    return control_music(action="previous")


@_tool_hook
def repeat_current_song() -> str:
    """Repete a música atual do início.
    Use SEMPRE que o usuário ou usuário disser:
    - 'ULTRON, repete essa música que eu gostei', 'repete a música', 'toca de novo', 'repete essa faixa'.
    """
    return control_music(action="repeat")


def _detect_external_playing_music() -> Optional[dict[str, str]]:
    """Detecta a música e artista tocando em reprodutores externos (Spotify Desktop, Spotify Web, YouTube, etc.) no Windows."""
    if getattr(sys.modules.get("elo_tools", None), "_mock_mode", False):
        return None
    try:
        import elo_spotify_cli
        if elo_spotify_cli.is_cli_available():
            np = elo_spotify_cli.get_now_playing()
            if np and np.get("description"):
                desc = np["description"].strip()
                t_title = np.get("title") or desc
                t_artist = np.get("artist") or "Spotify"
                is_p = bool(np.get("is_playing", False))
                return {
                    "source": "Spotify Desktop",
                    "status": "playing" if is_p else "paused",
                    "title": t_title,
                    "artist": t_artist,
                    "uri": np.get("uri", ""),
                    "is_spotify": True,
                }
    except Exception:
        pass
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

            # 1. Spotify Desktop (UWP ou Win32)
            if "spotify" in pname:
                if t in ("Spotify Free", "Spotify Premium", "Spotify", "Default IME", "MSCTFIME UI", "—"):
                    if t in ("Spotify Free", "Spotify Premium", "Spotify"):
                        results.append({"source": "Spotify Desktop", "status": "paused", "title": "", "artist": ""})
                else:
                    parts = t.split(" - ", 1)
                    if len(parts) == 2:
                        results.append({"source": "Spotify Desktop", "status": "playing", "artist": parts[0].strip(), "title": parts[1].strip()})
                    else:
                        results.append({"source": "Spotify Desktop", "status": "playing", "artist": "Spotify", "title": t})

            # 2. Navegadores Web (Chrome, Edge, Brave, Firefox, Opera)
            elif any(b in pname for b in ("chrome", "msedge", "brave", "firefox", "opera")):
                clean = re.sub(r"\s*[-—]\s*(Google Chrome|Microsoft Edge|Brave|Firefox|Mozilla Firefox|Opera).*$", "", t, flags=re.IGNORECASE).strip()
                clean = re.sub(r"\s+e mais \d+ páginas.*$", "", clean, flags=re.IGNORECASE).strip()
                clean = re.sub(r"^\(\d+\)\s*", "", clean)  # limpa badges tipo (1) ou (2)
                if " • " in clean:
                    # Formato Spotify Web: 'Faixa • Artista'
                    parts = clean.split(" • ", 1)
                    results.append({"source": "Spotify Web", "status": "playing", "title": parts[0].strip(), "artist": parts[1].strip()})
                elif " - YouTube Music" in clean:
                    ytm = clean.replace(" - YouTube Music", "").strip()
                    parts = ytm.split(" - ", 1)
                    if len(parts) == 2:
                        results.append({"source": "YouTube Music", "status": "playing", "title": parts[0].strip(), "artist": parts[1].strip()})
                    else:
                        results.append({"source": "YouTube Music", "status": "playing", "title": ytm, "artist": "YouTube Music"})
                elif " - YouTube" in clean:
                    yt = clean.replace(" - YouTube", "").strip()
                    results.append({"source": "YouTube", "status": "playing", "title": yt, "artist": "YouTube"})
                elif clean.lower() in ("spotify", "spotify – web player", "spotify - web player", "spotify: web player"):
                    results.append({"source": "Spotify Web", "status": "paused", "title": "", "artist": ""})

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


@_tool_hook
def get_current_song_info() -> str:
    """Identifica e projeta holograficamente na tela o nome e artista da música que está tocando agora (seja no player interno, no Spotify Desktop ou no Navegador Web).
    Use SEMPRE que o usuário perguntar:
    - 'ULTRON, qual o nome dessa música?', 'que música é essa?', 'qual música está tocando agora?', 'me diz o nome dessa faixa', 'o que está tocando?', 'quem canta essa música?'.

    Returns:
        Resposta vocal informando título, artista e dispara a projeção holográfica central.
    """
    import elo_music

    # 1. Se o player nativo do ULTRON estiver tocando, prioriza ele
    if elo_music.is_playing():
        track = elo_music.get_active_track()
        if track:
            if _on_song_title_hud:
                try:
                    _on_song_title_hud({
                        "type": "song_title_hud",
                        "title": track['title'],
                        "artist": track['artist'],
                        "is_favorite": bool(track.get("is_favorite")),
                        "source_folder": track.get("source_folder", ""),
                    })
                except Exception:
                    pass
            return f"usuário, a música que está tocando agora no seu player é '{track['title']}' do artista {track['artist']}. Projetei a identificação holográfica no centro do seu visor."

    # 2. Consulta reprodutores externos ativos no Windows (Spotify Desktop, Spotify Web, YouTube, etc.)
    ext = _detect_external_playing_music()
    if ext:
        paused = ext.get("status") == "paused"
        if paused and not ext.get("title"):
            return f"usuário, o {ext['source']} está aberto, mas a reprodução está pausada no momento. Quer que eu dê play?"
        if _on_song_title_hud:
            try:
                _on_song_title_hud({
                    "type": "song_title_hud",
                    "title": ext['title'],
                    "artist": ext['artist'],
                    "is_favorite": False,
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
        if _on_song_title_hud:
            try:
                _on_song_title_hud({
                    "type": "song_title_hud",
                    "title": track['title'],
                    "artist": track['artist'],
                    "is_favorite": bool(track.get("is_favorite")),
                    "source_folder": track.get("source_folder", ""),
                })
            except Exception:
                pass
        return (
            f"usuário, a faixa carregada atualmente no player (pausada no momento) é "
            f"'{track['title']}' do artista {track['artist']}. Projetei a identificação holográfica no centro do seu visor."
        )

    return "usuário, nenhuma música está sendo reproduzida no momento (nem no player interno, Spotify ou navegador)."


@_tool_hook
def list_available_songs(folder_hint: str = "") -> str:
    """Lista todas as músicas disponíveis na discografia do ULTRON (pasta 'musicas/' interna e pastas locais como a 'playlist pessoal').
    Use quando o usuário ou usuário perguntar:
    - 'ULTRON, quais músicas você tem?', 'o que tem na sua pasta de música?', 'quais faixas você pode tocar?'.

    Args:
        folder_hint: Opcional, filtrar ou listar músicas de uma pasta específica (ex: 'playlist pessoal' ou 'musicas').

    Returns:
        Lista com títulos, artistas e destaque para a música favorita do ULTRON.
    """
    import elo_music
    elo_music.seed_favorite_track()
    tracks = elo_music.list_tracks(include_external=True)
    if _on_music_hud:
        try:
            _on_music_hud({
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
        star = " [FAVORITA DO ULTRON]" if t.get("is_favorite") else ""
        source = f" ({t.get('source_folder')})" if t.get("source_folder") and "Interna" not in t.get("source_folder", "") else ""
        lines.append(f"• {t['title']} — {t['artist']}{star}{source} ({t.get('size_mb', 0)} MB)")

    more_str = f"\n... e mais {len(tracks) - 35} faixas adicionais registradas na sua biblioteca." if len(tracks) > 35 else ""

    return (
        f"=== DISCOGRAFIA E MÚSICAS DISPONÍVEIS NO ULTRON ({len(tracks)} faixa(s)) ===\n"
        + "\n".join(lines)
        + more_str
        + f"\n\nResumo para o usuário: Temos {len(tracks)} faixas disponíveis no total, com destaque absoluto para minha favorita: Highway to Hell do AC/DC!"
    )


@_tool_hook
def load_music_folder(folder_name_or_path: str = "playlist pessoal", copy_to_library: bool = False) -> str:
    """Descobre de forma agêntica e carrega qualquer pasta de músicas do computador do usuário para o player do ULTRON.
    Use SEMPRE que o usuário ou usuário disser:
    - 'No meu disco local tem uma pasta playlist pessoal';
    - 'Carrega as músicas da pasta playlist pessoal' ou 'carrega a pasta de músicas X';
    - 'Importa minhas músicas para a sua pasta' ou 'copia a playlist pessoal para o seu player';
    - 'ULTRON, escaneia as músicas do disco D'.

    Args:
        folder_name_or_path: Nome aproximado ou caminho da pasta (ex: 'playlist pessoal', '5 PLAYLIST PESSOAL', 'D:\\5 PLAYLIST PESSOAL', 'minhas musicas', 'D:\\...'). Padrão: 'playlist pessoal'.
        copy_to_library: Se True, copia fisicamente os arquivos de áudio para a pasta interna 'musicas/' do ULTRON. Se False (padrão), indexa para reprodução direta instantânea sem duplicar espaço em disco.

    Returns:
        Relatório vocal detalhado com a pasta encontrada, quantidade de faixas carregadas e os principais destaques.
    """
    import elo_music

    elo_music.seed_favorite_track()
    clean_hint = (folder_name_or_path or "").strip()
    if not clean_hint or clean_hint.lower() in ("escolher", "selecionar", "buscador", "abrir", "procurar"):
        tracks = elo_music.list_tracks(include_external=True)
        if _on_music_hud:
            try:
                _on_music_hud({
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
        if _on_music_hud:
            try:
                _on_music_hud({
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
    if _on_music_hud:
        try:
            _on_music_hud({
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


_last_spotify_activity_timestamp: float = 0.0


def _record_spotify_activity() -> None:
    """Registra atividade recente em comandos direcionados ao Spotify."""
    global _last_spotify_activity_timestamp
    _last_spotify_activity_timestamp = time.time()


def _is_spotify_active_context() -> bool:
    """Verifica se o Spotify é o reprodutor ativo atual (reprodução em andamento, janela aberta ou comando recente)."""
    try:
        import elo_music
        if elo_music.is_playing():
            return False
    except Exception:
        pass
    try:
        ext = _detect_external_playing_music()
        ext_label = f"{(ext or {}).get('player', '')} {(ext or {}).get('source', '')}".lower()
        if ext and any(s in ext_label for s in ("spotify", "web", "youtube")):
            return True
        if _get_spotify_desktop_hwnd() is not None:
            return True
        if time.time() - _last_spotify_activity_timestamp < 1200:
            return True
    except Exception:
        pass
    return False


def get_active_music_context_hint() -> str:
    """Retorna um contexto curto do player ativo agora (Spotify vs Player Interno) para o modelo nunca perguntar à toa."""
    try:
        import elo_music
        if elo_music.is_playing():
            st = elo_music.get_playback_state() or {}
            tr = st.get("track") if isinstance(st.get("track"), dict) else {}
            title = str(tr.get("title") or "faixa local").strip()
            return (
                f"[MÍDIA ATIVA AGORA: Player Interno do ULTRON tocando '{title}'. "
                "Comandos de controle de música (pular, pausar, voltar, volume) pertencem diretamente ao player interno.]"
            )
    except Exception:
        pass

    if _is_spotify_active_context():
        track_desc = ""
        try:
            ext = _detect_external_playing_music()
            if isinstance(ext, dict) and ext.get("title"):
                art = str(ext.get("artist") or "").strip()
                track_desc = f" — faixa atual: '{ext['title']}" + (f" ({art})'" if art else "'")
        except Exception:
            pass
        return (
            f"[MÍDIA ATIVA AGORA: Spotify está ABERTO e ATIVO na interface{track_desc}. "
            "QUALQUER comando de música (pular, próxima, passar, voltar, pausar, continuar, curtir, volume ou tocar outra música) "
            "DEVE ir DIRETAMENTE para o Spotify via control_media_playback(..., target='spotify') ou play_spotify(...). "
            "NUNCA pergunte se o usuário prefere Spotify ou player interno!]"
        )
    return (
        "[MÍDIA ATIVA AGORA: Nenhum player tocando no momento. "
        "Se o usuário pedir música no Spotify ('no Spotify', 'playlist no Spotify'), use SEMPRE play_spotify(target='app'). "
        "Se o pedido for vago ('toca uma música', 'solta um som'), pergunte: 'Você quer que eu toque no meu player ou no seu Spotify?'. "
        "Se pedir no player interno ('no seu player', 'músicas locais', 'favorita'), use play_music.]"
    )


def _get_spotify_web_hwnd():
    """Localiza o identificador de janela (HWND) do navegador onde o Spotify Web está aberto."""
    target = None
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return None
        u32 = user32.user32
        k32 = getattr(ctypes, "windll", None).kernel32

        def cb(hwnd, _):
            nonlocal target
            if u32.IsWindowVisible(hwnd):
                pid = ctypes.wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                hp = k32.OpenProcess(0x1000, False, pid.value)
                pname = ""
                if hp:
                    pbuf = ctypes.create_unicode_buffer(512)
                    sz = ctypes.wintypes.DWORD(512)
                    if k32.QueryFullProcessImageNameW(hp, 0, pbuf, ctypes.byref(sz)):
                        pname = pbuf.value.lower()
                    k32.CloseHandle(hp)
                if any(b in pname for b in ("chrome", "msedge", "brave", "firefox", "opera")):
                    buf = ctypes.create_unicode_buffer(512)
                    u32.GetWindowTextW(hwnd, buf, 512)
                    t = buf.value.strip().lower()
                    if "spotify" in t or " • " in t:
                        target = hwnd
                        return False
            return True

        u32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)(cb), 0)
    except Exception:
        pass
    return target


def _send_windows_media_key(vk_code: int, repeat: int = 1, delay: float = 0.12) -> bool:
    """Envia uma tecla virtual de controle multimídia global no Windows com suporte estendido, desktop interativo e WM_APPCOMMAND direto."""
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return False

        u32 = user32.user32

        # Ativação direta via WM_APPCOMMAND para o Spotify Desktop caso esteja em execução
        # VK_MEDIA_NEXT_TRACK (0xB0) -> 11 (APPCOMMAND_MEDIA_NEXTTRACK)
        # VK_MEDIA_PREV_TRACK (0xB1) -> 12 (APPCOMMAND_MEDIA_PREVIOUSTRACK)
        # VK_MEDIA_STOP (0xB2)       -> 13 (APPCOMMAND_MEDIA_STOP)
        # VK_MEDIA_PLAY_PAUSE (0xB3)  -> 14 (APPCOMMAND_MEDIA_PLAY_PAUSE)
        appcmd_map = {0xB0: 11, 0xB1: 12, 0xB2: 13, 0xB3: 14}
        sent_to_spotify = False
        if vk_code in appcmd_map:
            try:
                cmd_code = appcmd_map[vk_code]
                hwnd = _get_spotify_desktop_hwnd()
                if hwnd:
                    for i in range(repeat):
                        u32.SendMessageW(hwnd, 0x0319, hwnd, cmd_code << 16)
                        if i < repeat - 1:
                            time.sleep(delay)
                    sent_to_spotify = True
            except Exception as ex:
                logger.debug("[media_key] Erro ao enviar WM_APPCOMMAND para Spotify: %s", ex)

        # Se já foi entregue diretamente ao Spotify Desktop via SendMessageW, NÃO disparar keybd_event global
        # para não duplicar o comando e fazer a música pular/voltar duas vezes!
        if sent_to_spotify:
            _record_spotify_activity()
            return True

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
        _record_spotify_activity()
        return True
    except Exception as e:
        logger.warning("[media_control] Falha ao enviar tecla virtual 0x%X: %s", vk_code, e)
        return False


_last_spotify_duck_volume: float = 1.0


def _cleanup_zombie_spotify_processes() -> int:
    """Finaliza qualquer processo órfão de protocolo 'Spotify.exe --protocol-uri' ou processo congelado/zumbi do Spotify."""
    cleaned = 0
    try:
        import psutil
        for p in psutil.process_iter(['pid', 'name', 'cmdline', 'status']):
            try:
                name = (p.info['name'] or '').lower()
                if 'spotify' in name:
                    cmd = ' '.join(p.info['cmdline'] or [])
                    status = p.info.get('status', '')
                    if '--protocol-uri' in cmd or status == 'stopped':
                        p.kill()
                        cleaned += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except Exception as e:
        logger.debug("[_cleanup_zombie_spotify_processes] Erro: %s", e)
    return cleaned


_spotify_duck_lock = threading.Lock()
_PYCAW_SPEC_CHECKED: Optional[bool] = None


def _is_pycaw_available() -> bool:
    global _PYCAW_SPEC_CHECKED
    if _PYCAW_SPEC_CHECKED is None:
        try:
            import importlib.util
            _PYCAW_SPEC_CHECKED = importlib.util.find_spec("pycaw") is not None
        except Exception:
            _PYCAW_SPEC_CHECKED = False
    return bool(_PYCAW_SPEC_CHECKED)


def _run_pycaw_with_com(worker) -> bool:
    """Executa callback pycaw sob COM seguro (STA): só inicializa COM se pycaw existir,
    verifica HRESULT antes de CoUninitialize e libera wrappers COM antes de desmontar o apartment."""
    if os.name != "nt" or not _is_pycaw_available():
        return False
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None

    co_hr = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    should_uninit = co_hr in (0, 1)  # S_OK ou S_FALSE
    try:
        from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
        return bool(worker(AudioUtilities, ISimpleAudioVolume))
    except Exception as e:
        logger.debug("[_run_pycaw_with_com] Ignorado ou indisponível: %s", e)
        return False
    finally:
        if should_uninit:
            try:
                import gc
                gc.collect()
            except Exception:
                pass
            try:
                ole32.CoUninitialize()
            except Exception:
                pass


def duck_spotify(duck: bool = True) -> bool:
    """Ajusta o volume do processo do Spotify no mixer de áudio do Windows (Core Audio).
    Quando duck=True, abaixa para 20% (0.20) para dar prioridade à voz do usuário ou do ULTRON.
    Quando duck=False, restaura suavemente para o volume anterior (ou 100%).
    """
    global _last_spotify_duck_volume
    with _spotify_duck_lock:
        def _apply_duck(AudioUtilities, ISimpleAudioVolume) -> bool:
            global _last_spotify_duck_volume
            found = False
            sessions = AudioUtilities.GetAllSessions()
            for session in sessions:
                if session.Process and "spotify" in session.Process.name().lower():
                    vol = session._ctl.QueryInterface(ISimpleAudioVolume)
                    if duck:
                        cur = vol.GetMasterVolume()
                        if cur > 0.25:
                            _last_spotify_duck_volume = cur
                        vol.SetMasterVolume(0.20, None)
                        logger.info(f"[duck_spotify] 🔉 Spotify atenuado para 20% (anterior: {int(_last_spotify_duck_volume*100)}%)")
                    else:
                        target = _last_spotify_duck_volume if _last_spotify_duck_volume > 0.25 else 1.0
                        vol.SetMasterVolume(target, None)
                        logger.info(f"[duck_spotify] 🔊 Spotify restaurado para {int(target*100)}%")
                    found = True
            return found

        return _run_pycaw_with_com(_apply_duck)


def _adjust_spotify_app_volume(direction: str = "up", steps: int = 2) -> tuple[bool, str]:
    """Ajusta o volume interno ou mudo do Spotify (Desktop ou Web) sem alterar o volume mestre do computador.
    Desktop:
      - Volume: Ctrl + Up / Ctrl + Down (com scan code e KEYEVENTF_EXTENDEDKEY)
      - Mute: Ctrl + Shift + Down (volume a 0 isolado)
      - Unmute: Ctrl + Up 4x (restaura volume audível ~40%)
    Web (Chrome/Edge):
      - Volume: Shift + Up / Shift + Down
      - Mute / Unmute: Tecla 'M' (0x4D) nativa do player Spotify Web
    """
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return False, "Recursos de controle do Windows indisponíveis."
        u32 = user32.user32
        k32 = getattr(ctypes, "windll", None).kernel32

        # 1. Prioriza o aplicativo oficial Desktop
        target_hwnd = _get_spotify_desktop_hwnd()
        target_type = "desktop" if target_hwnd else None

        # 2. Se Desktop não estiver rodando, procura por aba do player Web no navegador
        if not target_hwnd:
            target_hwnd = _get_spotify_web_hwnd()
            if target_hwnd:
                target_type = "web"

        if not target_hwnd:
            return False, "Nenhum player ativo do Spotify (Desktop ou Web) foi encontrado."

        h_desk = None
        try:
            h_desk = u32.OpenInputDesktop(0, False, 0x01FF)
            if not h_desk:
                h_desk = u32.OpenDesktopW("Default", 0, False, 0x01FF)
            if h_desk:
                u32.SetThreadDesktop(h_desk)
        except Exception:
            pass

        fg = u32.GetForegroundWindow()
        cur_thread = k32.GetCurrentThreadId()
        target_thread = u32.GetWindowThreadProcessId(target_hwnd, None)
        u32.AttachThreadInput(cur_thread, target_thread, True)
        u32.BringWindowToTop(target_hwnd)
        u32.SetForegroundWindow(target_hwnd)
        u32.AttachThreadInput(cur_thread, target_thread, False)
        time.sleep(0.08)

        VK_CONTROL = 0x11
        VK_SHIFT = 0x10
        VK_UP = 0x26
        VK_DOWN = 0x28
        VK_M = 0x4D
        KEYEVENTF_EXTENDEDKEY = 0x0001
        KEYEVENTF_KEYUP = 0x0002

        scan_up = u32.MapVirtualKeyW(VK_UP, 0)
        scan_down = u32.MapVirtualKeyW(VK_DOWN, 0)
        scan_m = u32.MapVirtualKeyW(VK_M, 0)

        try:
            dir_clean = direction.lower().strip()
            is_mute_action = any(m in dir_clean for m in ("mute", "mutar", "mudo"))
            is_unmute_action = any(m in dir_clean for m in ("unmute", "desmutar", "desmuta"))

            if target_type == "desktop":
                if is_unmute_action:
                    for _ in range(4):
                        u32.keybd_event(VK_CONTROL, 0, 0, 0)
                        u32.keybd_event(VK_UP, scan_up, KEYEVENTF_EXTENDEDKEY, 0)
                        time.sleep(0.03)
                        u32.keybd_event(VK_UP, scan_up, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
                        u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
                        time.sleep(0.04)
                    msg = "Spotify Desktop desmutado com sucesso (volume restaurado)."
                elif is_mute_action:
                    u32.keybd_event(VK_CONTROL, 0, 0, 0)
                    u32.keybd_event(VK_SHIFT, 0, 0, 0)
                    u32.keybd_event(VK_DOWN, scan_down, KEYEVENTF_EXTENDEDKEY, 0)
                    time.sleep(0.06)
                    u32.keybd_event(VK_DOWN, scan_down, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
                    u32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
                    u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
                    time.sleep(0.05)
                    msg = "Spotify Desktop colocado no modo mudo (volume zerado isoladamente)."
                else:
                    vk_arrow = VK_UP if any(k in dir_clean for k in ("up", "aument", "sub")) else VK_DOWN
                    scan_arrow = scan_up if vk_arrow == VK_UP else scan_down
                    for _ in range(steps):
                        u32.keybd_event(VK_CONTROL, 0, 0, 0)
                        u32.keybd_event(vk_arrow, scan_arrow, KEYEVENTF_EXTENDEDKEY, 0)
                        time.sleep(0.03)
                        u32.keybd_event(vk_arrow, scan_arrow, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
                        u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
                        time.sleep(0.04)
                    action_str = "aumentado" if vk_arrow == VK_UP else "reduzido"
                    msg = f"Volume interno do Spotify Desktop {action_str} em {steps * 10}% (sem alterar o som do PC)."
            else:  # web
                if is_mute_action or is_unmute_action:
                    u32.keybd_event(VK_M, scan_m, 0, 0)
                    time.sleep(0.04)
                    u32.keybd_event(VK_M, scan_m, KEYEVENTF_KEYUP, 0)
                    time.sleep(0.04)
                    msg = "Modo mudo do Spotify Web alternado com sucesso."
                else:
                    vk_arrow = VK_UP if any(k in dir_clean for k in ("up", "aument", "sub")) else VK_DOWN
                    scan_arrow = scan_up if vk_arrow == VK_UP else scan_down
                    for _ in range(steps):
                        u32.keybd_event(VK_SHIFT, 0, 0, 0)
                        u32.keybd_event(vk_arrow, scan_arrow, KEYEVENTF_EXTENDEDKEY, 0)
                        time.sleep(0.03)
                        u32.keybd_event(vk_arrow, scan_arrow, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
                        u32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
                        time.sleep(0.04)
                    action_str = "aumentado" if vk_arrow == VK_UP else "reduzido"
                    msg = f"Volume interno do Spotify Web {action_str} em {steps * 10}% (sem alterar o som do PC)."

            _record_spotify_activity()
            return True, msg
        finally:
            if h_desk:
                try:
                    u32.CloseDesktop(h_desk)
                except Exception:
                    pass
            if fg and fg != target_hwnd:
                time.sleep(0.08)
                u32.SetForegroundWindow(fg)
    except Exception as e:
        logger.warning("[_adjust_spotify_app_volume] Falha: %s", e)
        return False, f"Falha ao ajustar volume do Spotify: {e}"


def _resolve_spotify_query(query: str) -> dict:
    """Resolve uma consulta textual para a URL e URI direta mais relevante do Spotify via SpotAPI rápida ou fallback."""
    clean_q = re.sub(r"\b(no\s+spotify|spotify|tocar|ouvir|reproduzir|musica|faixa|artista)\b", "", query, flags=re.IGNORECASE).strip()
    if not clean_q:
        clean_q = query.strip()
    if not clean_q:
        return {}

    # 0. Verifica se bate com playlist pessoal indexada localmente
    norm_local = re.sub(r"[^\w\s]", "", clean_q.lower())
    norm_local = re.sub(r"\s+", " ", norm_local).strip()
    norm_no_pl = re.sub(r"\b(playlist|a playlist|minha playlist)\b", "", norm_local).strip()
    try:
        auto_pl = _auto_discover_spotify_playlists()
        for cand_key in (norm_local, norm_no_pl):
            if cand_key and cand_key in auto_pl:
                p = auto_pl[cand_key]
                m = re.search(r'spotify:(playlist):([a-zA-Z0-9]+)', p["uri"])
                item_id = m.group(2) if m else ""
                return {
                    "kind": "playlist",
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/playlist/{item_id}",
                    "app_uri": p["uri"],
                    "title": p["name"],
                }
    except Exception:
        pass

    # 1. Resolução ultrarrápida via SpotAPI (catálogo oficial público do Spotify sem chave de API)
    try:
        import asyncio
        is_playlist_query = any(k in query.lower() for k in ("playlist", "top 50", "as melhores", "coletanea", "hits", "mix", "top brasil", "top mundo"))
        spot_search_term = re.sub(r"\b(playlist|a playlist|minha playlist)\b", "", clean_q, flags=re.IGNORECASE).strip() or clean_q

        async def _spotapi_search():
            from spotapi import Public
            return await Public.search(spot_search_term)

        loop = asyncio.new_event_loop()
        try:
            res = loop.run_until_complete(asyncio.wait_for(_spotapi_search(), timeout=3.5))
        finally:
            loop.close()

        if res:
            # Prioriza playlist se usuário pediu playlist / top
            if is_playlist_query and getattr(res, "playlists", None):
                p = res.playlists[0]
                uri = getattr(p, "uri", "") or f"spotify:playlist:{getattr(p, 'id', '')}"
                m = re.search(r'spotify:(playlist):([a-zA-Z0-9]+)', uri)
                item_id = m.group(2) if m else ""
                return {
                    "kind": "playlist",
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/playlist/{item_id}",
                    "app_uri": uri,
                    "title": getattr(p, "name", clean_q)
                }

            # Prioriza faixa individual se existir
            if getattr(res, "tracks", None):
                t = res.tracks[0]
                uri = getattr(t, "uri", "") or f"spotify:track:{getattr(t, 'id', '')}"
                m = re.search(r'spotify:(track):([a-zA-Z0-9]+)', uri)
                item_id = m.group(2) if m else ""
                return {
                    "kind": "track",
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/track/{item_id}",
                    "app_uri": uri,
                    "title": getattr(t, "name", clean_q)
                }

            # Fallback para playlist se não houver faixa
            if getattr(res, "playlists", None):
                p = res.playlists[0]
                uri = getattr(p, "uri", "")
                m = re.search(r'spotify:(playlist):([a-zA-Z0-9]+)', uri)
                item_id = m.group(2) if m else ""
                return {
                    "kind": "playlist",
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/playlist/{item_id}",
                    "app_uri": uri,
                    "title": getattr(p, "name", clean_q)
                }

            # Fallback para artista
            if getattr(res, "artists", None):
                a = res.artists[0]
                uri = getattr(a, "uri", "")
                m = re.search(r'spotify:(artist):([a-zA-Z0-9]+)', uri)
                item_id = m.group(2) if m else ""
                return {
                    "kind": "artist",
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/artist/{item_id}",
                    "app_uri": uri,
                    "title": getattr(a, "name", clean_q)
                }
    except Exception as ex_spot:
        logger.debug("[_resolve_spotify_query] SpotAPI não retornou, tentando fallback DuckDuckGo: %s", ex_spot)

    # 2. Fallback secundário por busca pública DuckDuckGo
    try:
        search_query = f"site:open.spotify.com {clean_q}"
        url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(search_query)}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        hrefs = re.findall(r'<a\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)
        for h, text in hrefs:
            unquoted = urllib.parse.unquote(h)
            m = re.search(r'https?://open\.spotify\.com/(artist|track|album|playlist)/([a-zA-Z0-9]+)', unquoted)
            if m:
                kind, item_id = m.group(1), m.group(2)
                clean_title = re.sub(r'<[^>]+>', '', text).strip()
                clean_title = re.sub(r'\s*[-|]\s*Spotify.*$', '', clean_title, flags=re.IGNORECASE).strip()
                return {
                    "kind": kind,
                    "id": item_id,
                    "web_url": f"https://open.spotify.com/{kind}/{item_id}",
                    "app_uri": f"spotify:{kind}:{item_id}",
                    "title": clean_title or clean_q
                }
    except Exception as e:
        logger.debug("[_resolve_spotify_query] Fallback DuckDuckGo não retornou: %s", e)
    return {}


_spotify_transport_lock = threading.Lock()
_MEDIA_TRANSPORT_COOLDOWN_SEC = 2.5
_last_media_transport_state: dict[str, Any] = {"action": "", "ts": 0.0, "msg": ""}
_spotify_transport_actions = {
    **dict.fromkeys(("next", "proxima", "próxima", "pular", "avancar", "avançar", "skip"), "next"),
    **dict.fromkeys(("previous", "prev", "anterior", "voltar", "retroceder"), "previous"),
    **dict.fromkeys(("restart", "reiniciar"), "restart"),
    **dict.fromkeys(("pause", "pausar"), "pause"),
    **dict.fromkeys(("play", "resume", "continuar", "despausar"), "play"),
    "play_pause": "play_pause",
}


def _reset_media_transport_cooldown() -> None:
    """Reseta o controle de idempotência temporal de transporte de mídia (usado em testes)."""
    with _spotify_transport_lock:
        _last_media_transport_state["action"] = ""
        _last_media_transport_state["ts"] = 0.0
        _last_media_transport_state["msg"] = ""


def _current_transport_context_token() -> tuple[int, ...]:
    """Identifica o conjunto de dispatchers atuais para isolar mocks entre testes distintos."""
    try:
        import elo_spotify_cli as _sp
        return (
            id(_send_windows_media_key),
            id(getattr(_sp, "get_now_playing", None)),
            id(getattr(_sp, "next_track", None)),
            id(getattr(_sp, "previous_track", None)),
        )
    except Exception:
        return (id(_send_windows_media_key),)


def _check_recent_media_transport(canonical_action: str) -> Optional[str]:
    """Impede duplo pulo/retrocesso acidental quando o modelo dispara duas chamadas em < 2.5s."""
    if not canonical_action:
        return None
    now = time.monotonic()
    ctx_tok = _current_transport_context_token()
    with _spotify_transport_lock:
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


def _record_media_transport(canonical_action: str, msg: str) -> None:
    if not canonical_action:
        return
    ctx_tok = _current_transport_context_token()
    with _spotify_transport_lock:
        _last_media_transport_state["action"] = canonical_action
        _last_media_transport_state["ts"] = time.monotonic()
        _last_media_transport_state["msg"] = msg
        _last_media_transport_state["token"] = ctx_tok


def _control_spotify_transport(
    action: str, *, explicit: bool = False
) -> tuple[bool, str] | None:
    """Seleciona um único transporte e confirma a mudança no Spotify."""
    command = _spotify_transport_actions.get(action)
    if not command or getattr(sys.modules.get("elo_tools"), "_mock_mode", False):
        return None
    if not explicit and not _is_spotify_active_context():
        return None

    import elo_spotify_cli as spotify

    with _spotify_transport_lock:
        before = spotify.get_now_playing() if spotify.is_cli_available() else None
        if not before or not before.get("uri"):
            if explicit:
                return False, "A reprodução do Spotify Desktop está indisponível no momento."
            return None

        if command == "restart":
            accepted, _ = spotify.seek(0)
            return (
                (True, "O Spotify aceitou o pedido para reiniciar a faixa.")
                if accepted else (False, "Não consegui confirmar o reinício da faixa no Spotify.")
            )
        if command == "play_pause":
            command = "pause" if before["is_playing"] else "play"
        if command in ("pause", "play"):
            desired = command == "play"
            if before["is_playing"] == desired:
                return True, "O Spotify já está tocando." if desired else "O Spotify já está pausado."
            dispatch = spotify.resume if desired else spotify.pause
            def matches(state):
                return state["is_playing"] == desired and state["uri"] == before["uri"]
        else:
            dispatch = spotify.next_track if command == "next" else spotify.previous_track
            def matches(state):
                return bool(state.get("uri") and state["uri"] != before["uri"])

        dispatch()
        if command == "previous":
            # No Spotify, o primeiro 'previous' apenas reinicia a faixa atual quando já passou de ~3s.
            # Se a URI não mudar em ~0.8s, dispara o segundo toque automaticamente para voltar à faixa anterior.
            after = spotify.wait_for_playback(matches, timeout_s=0.8)
            if not after:
                dispatch()
                after = spotify.wait_for_playback(matches)
        else:
            after = spotify.wait_for_playback(matches)
        if not after:
            return False, "Não consegui confirmar a mudança de reprodução no Spotify."
        _record_spotify_activity()
        if command == "pause":
            msg = "Spotify pausado."
        elif command == "play":
            msg = "Reprodução retomada no Spotify."
        elif command == "next":
            msg = f"Pronto, pulei uma faixa no Spotify. Faixa atual: '{after['title']}', de {after['artist']}."
        elif command == "previous":
            msg = f"Pronto, voltei uma faixa no Spotify. Faixa atual: '{after['title']}', de {after['artist']}."
        else:
            msg = f"Faixa atual no Spotify: '{after['title']}', de {after['artist']}."

        if _on_music_hud:
            try:
                is_p = command != "pause" and bool(after.get("is_playing", True))
                _on_music_hud({
                    "type": "music_hud",
                    "action": "spotify_playing" if is_p else "pause",
                    "track": {
                        "title": after.get("title") or after.get("description") or "Spotify",
                        "artist": after.get("artist") or "Spotify",
                        "source": "spotify",
                        "is_playing": is_p,
                        "uri": after.get("uri", ""),
                        "is_spotify": True,
                        "is_liked": spotify.is_track_liked(after.get("uri", "")),
                    },
                    "is_spotify": True,
                })
            except Exception:
                pass
        return True, msg


@_tool_hook
def control_media_playback(action: str = "play_pause", target: str = "") -> str:
    """Controla a reprodução multimídia global do Windows (Spotify, YouTube Music, Deezer, tocador nativo, etc.) via teclas virtuais nativas.
    Funciona em segundo plano mesmo com o player minimizado, sem exigir token de API nem plano pago.

    Args:
        action: Ação de controle:
            - 'next' (ou 'proxima', 'pular', 'avancar'): Pula para a próxima faixa (VK_MEDIA_NEXT_TRACK 0xB0).
            - 'previous' (ou 'anterior', 'voltar', 'retroceder'): Solicita a faixa anterior.
            - 'restart' (ou 'reiniciar'): Reinicia a faixa atual do início (toque único VK_MEDIA_PREV_TRACK 0xB1).
            - 'pause' e 'play': Pausam e retomam o Spotify. 'play_pause' alterna o estado.
            - 'stop' (ou 'parar'): Para a reprodução (VK_MEDIA_STOP 0xB2).
            - 'volume_up' (ou 'aumentar_volume', 'subir_volume'): Aumenta o volume mestre do computador (VK_VOLUME_UP 0xAF).
            - 'volume_down' (ou 'abaixar_volume', 'diminuir', 'baixar_volume'): Reduz o volume mestre do computador (VK_VOLUME_DOWN 0xAE).
            - 'volume_up_spotify' (ou 'aumentar_volume_spotify'): Aumenta o volume interno isolado do Spotify sem alterar o volume do PC.
            - 'volume_down_spotify' (ou 'abaixar_volume_spotify', 'diminuir_volume_spotify'): Reduz o volume interno isolado do Spotify sem alterar o volume do PC.
            - 'mute_spotify' (ou 'mutar_spotify'): Alterna modo mudo exclusivo do Spotify.
            - 'mute' (ou 'mutar', 'mudo'): Alterna o modo mudo geral do computador (VK_VOLUME_MUTE 0xAD).
        target: Opcional. Use 'spotify' para direcionar comandos ao Spotify Desktop.

    Returns:
        Confirmação vocal da ação executada.
    """
    act = (action or "").strip().lower()
    tgt = (target or "").strip().lower()

    # 1. Comandos de favoritos (Curtir / Descurtir no Spotify)
    if any(k in act for k in ("unlike", "descurti", "desfavorit", "remover_favorit")):
        return favorite_current_music(action="unlike")
    if any(k in act for k in ("like", "curti", "favorit", "salvar", "gostei")):
        return favorite_current_music(action="like")

    # 2. Consulta ou verificação de volume do Spotify ou mídia
    if any(k in act for k in ("get_vol", "status_vol", "info_vol", "qual_vol", "nivel_vol")) or (act == "volume" and not any(k in act for k in ("up", "down", "aument", "diminu"))):
        return get_music_volume(target=tgt or ("spotify" if ("spotify" in act or _is_spotify_active_context()) else ""))

    # 3. Redirecionamento de volume e mudo isolados do Spotify
    is_spotify_vol = (
        "spotify" in act
        or tgt == "spotify"
        or (_is_spotify_active_context() and any(k in act for k in ("mute", "mutar", "mudo", "desmuta", "unmute")))
    )
    if is_spotify_vol:
        if any(k in act for k in ("status", "qual", "info", "nivel", "quanto", "get")):
            return get_music_volume(target="spotify")
        elif any(k in act for k in ("up", "aument", "sub")):
            ok, msg = _adjust_spotify_app_volume("up")
            return msg
        elif any(k in act for k in ("down", "abaix", "diminu", "baix")):
            ok, msg = _adjust_spotify_app_volume("down")
            return msg
        elif any(k in act for k in ("unmute", "desmuta")):
            ok, msg = _adjust_spotify_app_volume("unmute")
            return msg
        elif any(k in act for k in ("mute", "mutar", "mudo")):
            ok, msg = _adjust_spotify_app_volume("mute")
            return msg

    canonical_transport = _spotify_transport_actions.get(act, "")
    dedup_msg = _check_recent_media_transport(canonical_transport)
    if dedup_msg is not None:
        return dedup_msg

    spotify_result = _control_spotify_transport(act, explicit=tgt == "spotify")
    if spotify_result is not None:
        if spotify_result[0]:
            _record_media_transport(canonical_transport, spotify_result[1])
        return spotify_result[1]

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
        return f"Ação de mídia '{action}' não reconhecida. Use: 'next', 'previous', 'play_pause', 'volume_up', 'volume_down', 'volume_up_spotify', 'volume_down_spotify' ou 'mute'."

    vk_code, repeat_count, msg = media_key_map[act]

    sent = _send_windows_media_key(vk_code, repeat=repeat_count)
    if not sent:
        return "Não consegui enviar o comando ao reprodutor de mídia."
    _record_media_transport(canonical_transport, msg)

    if _on_music_hud:
        try:
            _on_music_hud({
                "type": "music_hud",
                "action": "media_key",
                "media_action": act,
                "vk_code": hex(vk_code),
            })
            if _is_spotify_active_context():
                import elo_spotify_cli
                if elo_spotify_cli.is_cli_available():
                    np = elo_spotify_cli.get_now_playing()
                    if np and np.get("description"):
                        is_p = act not in ("pause", "pausar") and bool(np.get("is_playing", True))
                        _on_music_hud({
                            "type": "music_hud",
                            "action": "spotify_playing" if is_p else "pause",
                            "track": {
                                "title": np.get("title") or np.get("description"),
                                "artist": np.get("artist") or "Spotify",
                                "source": "spotify",
                                "is_playing": is_p,
                                "uri": np.get("uri", ""),
                                "is_spotify": True,
                                "is_liked": elo_spotify_cli.is_track_liked(np.get("uri", "")),
                            },
                            "is_spotify": True,
                        })
        except Exception:
            pass

    return msg


def _get_spotify_desktop_hwnd():
    """Localiza o identificador de janela (HWND) ativo do aplicativo oficial Spotify Desktop."""
    target = None
    max_area = 0
    try:
        user32 = getattr(ctypes, "windll", None)
        if not (user32 and hasattr(user32, "user32")):
            return None
        u32 = user32.user32
        k32 = getattr(ctypes, "windll", None).kernel32

        h_desk = None
        try:
            h_desk = u32.OpenInputDesktop(0, False, 0x01FF)
            if not h_desk:
                h_desk = u32.OpenDesktopW("Default", 0, False, 0x01FF)
            if h_desk:
                u32.SetThreadDesktop(h_desk)
        except Exception:
            pass

        def cb(hwnd, _):
            nonlocal target, max_area
            is_vis = bool(u32.IsWindowVisible(hwnd))
            is_iconic = bool(u32.IsIconic(hwnd))
            if is_vis or is_iconic:
                pid = ctypes.wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                hp = k32.OpenProcess(0x1000, False, pid.value)
                pname = ""
                if hp:
                    pbuf = ctypes.create_unicode_buffer(512)
                    sz = ctypes.wintypes.DWORD(512)
                    if k32.QueryFullProcessImageNameW(hp, 0, pbuf, ctypes.byref(sz)):
                        pname = pbuf.value.lower()
                    k32.CloseHandle(hp)
                if "spotify" in pname:
                    cls_buf = ctypes.create_unicode_buffer(256)
                    u32.GetClassNameW(hwnd, cls_buf, 256)
                    cls = cls_buf.value
                    if cls not in ("Chrome_WidgetWin_0", "Chrome_WidgetWin_1"):
                        return True
                    buf = ctypes.create_unicode_buffer(512)
                    u32.GetWindowTextW(hwnd, buf, 512)
                    t = buf.value.strip()
                    if t in ("Default IME", "MSCTFIME UI", "GDI+ Window (Spotify.exe)"):
                        return True
                    rect = _safe_get_window_rect(u32, hwnd)
                    w = rect.right - rect.left
                    h = rect.bottom - rect.top
                    if (w >= 500 and h >= 350) or is_iconic:
                        area = (w * h) if not is_iconic else 1000000
                        if area > max_area:
                            max_area = area
                            target = hwnd
            return True

        u32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)(cb), 0)
        if h_desk:
            try:
                u32.CloseDesktop(h_desk)
            except Exception:
                pass
    except Exception:
        pass
    return target


def _is_spotify_desktop_running() -> bool:
    """Verifica se o aplicativo oficial Spotify Desktop está em execução na máquina."""
    if _get_spotify_desktop_hwnd() is not None:
        return True
    try:
        import psutil
        for p in psutil.process_iter(['name']):
            if (p.info.get('name') or '').lower() in ('spotify.exe', 'spotify'):
                return True
    except Exception:
        pass
    return False


def _get_spotify_installation_status() -> dict[str, Any]:
    """Retorna diagnóstico completo da instalação do Spotify Desktop no Windows.
    Detecta versões Microsoft Store (UWP), instalador clássico Win32 (%APPDATA%),
    Program Files, Registro do Windows e disponibilidade da CLI oficial.
    """
    if sys.platform != "win32":
        return {"installed": False, "is_store": False, "has_cli": False, "is_running": False, "exe_path": None}

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    app_data = os.environ.get("APPDATA", "")
    prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    prog_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

    known_paths = [
        os.path.join(local_app_data, "Microsoft", "WindowsApps", "Spotify.exe"),
        os.path.join(app_data, "Spotify", "Spotify.exe"),
        os.path.join(prog_files, "Spotify", "Spotify.exe"),
        os.path.join(prog_files_x86, "Spotify", "Spotify.exe"),
    ]

    exe_found = None
    for p in known_paths:
        if p and os.path.isfile(p):
            exe_found = p
            break

    if not exe_found:
        reg_p = _find_app_in_registry("Spotify")
        if reg_p and os.path.isfile(reg_p):
            exe_found = reg_p

    if not exe_found:
        which = shutil.which("Spotify.exe") or shutil.which("spotify")
        if which and os.path.isfile(which):
            exe_found = which

    # Detecta pacote da Microsoft Store (UWP)
    has_store_package = False
    pkg_dir = os.path.join(local_app_data, "Packages")
    if os.path.isdir(pkg_dir):
        try:
            for entry in os.listdir(pkg_dir):
                if entry.lower().startswith("spotifyab.spotifymusic"):
                    has_store_package = True
                    break
        except Exception:
            pass

    import elo_spotify_cli
    has_cli = elo_spotify_cli.is_cli_available()
    cli_path = elo_spotify_cli.get_spotify_cli_path() if has_cli else None
    is_running = _is_spotify_desktop_running()
    is_installed = bool(exe_found or has_store_package or has_cli)

    return {
        "installed": is_installed,
        "exe_path": exe_found,
        "is_store": bool(has_store_package or (exe_found and "WindowsApps" in exe_found)),
        "has_cli": bool(has_cli),
        "cli_path": cli_path,
        "is_running": bool(is_running),
    }


def _get_user_playlists_file() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        p = Path(local_app_data) / "EloCommercial"
    else:
        p = Path.home() / ".elo_commercial"
    p.mkdir(parents=True, exist_ok=True)
    return p / "media_playlists.json"


_cached_spotify_playlists: dict[str, dict[str, str]] = {}
_last_spotify_scan_time: float = 0.0


def _auto_discover_spotify_playlists() -> dict[str, dict[str, str]]:
    """Descobre e indexa automaticamente todas as playlists criadas ou salvas pelo usuário no Spotify Desktop local."""
    global _cached_spotify_playlists, _last_spotify_scan_time
    now = time.time()
    if _cached_spotify_playlists and (now - _last_spotify_scan_time < 60):
        return _cached_spotify_playlists

    playlists: dict[str, dict[str, str]] = {}

    # 1. Fonte Primária Oficial: Spotify CLI nativo
    try:
        import elo_spotify_cli
        if elo_spotify_cli.is_cli_available():
            cli_pls = elo_spotify_cli.list_user_playlists(limit=200)
            for pl in cli_pls:
                p_name = (pl.get("name") or "").strip()
                p_uri = (pl.get("uri") or "").strip()
                if p_name and p_uri:
                    clean_key = _normalize_spotify_name(p_name)
                    if clean_key:
                        playlists[clean_key] = {
                            "name": p_name,
                            "uri": p_uri,
                        }
                    raw_low = p_name.lower().strip()
                    if raw_low and raw_low not in playlists:
                        playlists[raw_low] = {
                            "name": p_name,
                            "uri": p_uri,
                        }
    except Exception as exc:
        logger.debug("[_auto_discover_spotify_playlists] Falha ao listar via CLI: %s", exc)

    _cached_spotify_playlists = playlists
    _last_spotify_scan_time = now
    return playlists


def _normalize_spotify_name(name: str) -> str:
    import unicodedata
    n = unicodedata.normalize('NFKD', name).encode('ASCII', 'ignore').decode('utf-8')
    return " ".join(re.sub(r"[^\w\s]", "", n.lower()).split())


_SPOTIFY_GEO_PHRASES: dict[str, str] = {
    "united states of america": "estados unidos",
    "united states": "estados unidos",
    "estados unidos": "estados unidos",
    "united kingdom": "reino unido",
    "reino unido": "reino unido",
    "south korea": "coreia do sul",
    "coreia do sul": "coreia do sul",
    "dominican republic": "republica dominicana",
    "republica dominicana": "republica dominicana",
    "costa rica": "costa rica",
    "puerto rico": "porto rico",
    "porto rico": "porto rico",
    "el salvador": "el salvador",
    "new zealand": "nova zelandia",
    "nova zelandia": "nova zelandia",
    "south africa": "africa do sul",
    "africa do sul": "africa do sul",
}

_SPOTIFY_GEO_TOKENS: dict[str, str] = {
    "usa": "estados unidos",
    "eua": "estados unidos",
    "us": "estados unidos",
    "brazil": "brasil",
    "brasil": "brasil",
    "br": "brasil",
    "global": "mundo",
    "world": "mundo",
    "mundial": "mundo",
    "mundo": "mundo",
    "uk": "reino unido",
    "england": "reino unido",
    "inglaterra": "reino unido",
    "spain": "espanha",
    "espanha": "espanha",
    "italy": "italia",
    "italia": "italia",
    "france": "franca",
    "franca": "franca",
    "germany": "alemanha",
    "alemanha": "alemanha",
    "japan": "japao",
    "japao": "japao",
    "korea": "coreia do sul",
    "coreia": "coreia do sul",
    "uruguay": "uruguai",
    "uruguai": "uruguai",
    "paraguay": "paraguai",
    "paraguai": "paraguai",
    "ecuador": "equador",
    "equador": "equador",
    "poland": "polonia",
    "polonia": "polonia",
    "sweden": "suecia",
    "suecia": "suecia",
    "norway": "noruega",
    "noruega": "noruega",
    "netherlands": "holanda",
    "holanda": "holanda",
    "belgium": "belgica",
    "belgica": "belgica",
    "switzerland": "suica",
    "suica": "suica",
    "ireland": "irlanda",
    "irlanda": "irlanda",
    "turkey": "turquia",
    "turquia": "turquia",
    "greece": "grecia",
    "grecia": "grecia",
    "philippines": "filipinas",
    "filipinas": "filipinas",
    "thailand": "tailandia",
    "tailandia": "tailandia",
    "vietnam": "vietna",
    "vietna": "vietna",
    "cuba": "cuba",
    "mexico": "mexico",
    "colombia": "colombia",
    "argentina": "argentina",
    "chile": "chile",
    "portugal": "portugal",
    "canada": "canada",
    "australia": "australia",
    "india": "india",
    "peru": "peru",
    "venezuela": "venezuela",
    "bolivia": "bolivia",
    "indonesia": "indonesia",
}

_SPOTIFY_GEO_CANONICAL_SET: frozenset[str] = frozenset(
    list(_SPOTIFY_GEO_PHRASES.values()) + list(_SPOTIFY_GEO_TOKENS.values())
)

_SPOTIFY_GEO_EN_FALLBACK: dict[str, str] = {
    "brasil": "Brazil",
    "estados unidos": "USA",
    "mundo": "Global",
    "reino unido": "UK",
    "espanha": "Spain",
    "italia": "Italy",
    "franca": "France",
    "alemanha": "Germany",
    "japao": "Japan",
    "coreia do sul": "South Korea",
}

_SPOTIFY_GLUE_WORDS: frozenset[str] = frozenset({
    "de", "da", "do", "das", "dos", "a", "o", "as", "os", "e",
    "em", "no", "na", "nos", "nas", "the", "of", "in",
})

_SPOTIFY_LEADING_VERBS_RE = re.compile(
    r"^(?:toca|tocar|toque|ouvir|ouca|coloca|colocar|coloque|reproduz|reproduzir|reproduza|poe|por|bota|botar)\s+",
    flags=re.IGNORECASE,
)

_SPOTIFY_CHART_QUERY_RE = re.compile(
    r"\b(?:top\s+\d+|viral\s+\d+|parada|paradas|hot\s+hits|top\s+brasil|top\s+mundo|top\s+global|as\s+\d+\s+mais)\b"
)


def _strip_spotify_command_prefix(norm_text: str) -> str:
    stripped = _SPOTIFY_LEADING_VERBS_RE.sub("", norm_text).strip()
    return stripped or norm_text


def _canonicalize_spotify_name(name: str) -> str:
    norm = _normalize_spotify_name(name)
    if not norm:
        return ""
    text = norm
    for phrase, canonical in sorted(_SPOTIFY_GEO_PHRASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if phrase in text:
            text = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", canonical, text)
    out_tokens: list[str] = []
    for tok in text.split():
        mapped = _SPOTIFY_GEO_TOKENS.get(tok)
        if mapped:
            out_tokens.extend(mapped.split())
        else:
            out_tokens.append(tok)
    return " ".join(out_tokens)


def _extract_spotify_geo_entities(canon_text: str) -> set[str]:
    if not canon_text:
        return set()
    found: set[str] = set()
    for geo in _SPOTIFY_GEO_CANONICAL_SET:
        if re.search(rf"(?<!\w){re.escape(geo)}(?!\w)", canon_text):
            found.add(geo)
    return found


def _is_chart_spotify_query(norm_text: str) -> bool:
    return bool(_SPOTIFY_CHART_QUERY_RE.search(norm_text or ""))


def _spotify_playlist_context_matches(actual_context: str, expected_context: str) -> bool:
    actual_norm = _normalize_spotify_name(actual_context or "")
    expected_norm = _normalize_spotify_name(expected_context or "")
    if not actual_norm or not expected_norm:
        return False
    if actual_norm == expected_norm:
        return True
    return _canonicalize_spotify_name(actual_norm) == _canonicalize_spotify_name(expected_norm)


def _match_saved_spotify_playlist(
    clean_search: str,
    saved_playlists: dict[str, str],
) -> tuple[Optional[str], Optional[str]]:
    if not clean_search or not saved_playlists:
        return None, None

    norm_query = clean_search.lower().strip()
    norm_unaccented = _normalize_spotify_name(clean_search)
    norm_stripped = _strip_spotify_command_prefix(norm_unaccented)

    # 1. Correspondência exata direta
    for candidate_key in (norm_unaccented, norm_query, norm_stripped):
        if candidate_key and candidate_key in saved_playlists:
            return saved_playlists[candidate_key], clean_search

    # 2. Correspondência exata canônica (ex: 'Top 50 USA' -> 'Top 50 – Estados Unidos')
    q_canon = _canonicalize_spotify_name(norm_stripped)
    if not q_canon:
        return None, None
    for k, v in saved_playlists.items():
        if _canonicalize_spotify_name(k) == q_canon:
            return v, k

    q_nums = set(re.findall(r"\d+", q_canon))
    q_geos = _extract_spotify_geo_entities(q_canon)
    is_chart_q = _is_chart_spotify_query(q_canon)

    # 3. Substring segura em limite de palavra (preservando números e região)
    if len(norm_stripped) >= 5:
        for k, v in saved_playlists.items():
            k_canon = _canonicalize_spotify_name(k)
            k_nums = set(re.findall(r"\d+", k_canon))
            k_geos = _extract_spotify_geo_entities(k_canon)
            if q_nums and not q_nums.issubset(k_nums):
                continue
            if q_geos and k_geos and q_geos != k_geos:
                continue
            if re.search(rf"(?<!\w){re.escape(q_canon)}(?!\w)", k_canon):
                return v, k

    # 4. Similaridade fonética / difusa com guarda contra colisão de prefixos e regiões
    import difflib

    q_tokens = [t for t in q_canon.split() if t not in _SPOTIFY_GLUE_WORDS]
    q_set = set(q_tokens)
    best_ratio = 0.0
    best_cand_name: Optional[str] = None
    best_cand_uri: Optional[str] = None
    seen_uris: set[str] = set()

    for k, v in saved_playlists.items():
        if len(k) < 4:
            continue
        k_canon = _canonicalize_spotify_name(k)
        if not k_canon:
            continue
        k_nums = set(re.findall(r"\d+", k_canon))
        if q_nums and not q_nums.issubset(k_nums):
            continue
        if q_nums and k_nums and q_nums != k_nums:
            continue

        k_geos = _extract_spotify_geo_entities(k_canon)
        if (q_geos or k_geos) and q_geos != k_geos:
            continue

        k_tokens = [t for t in k_canon.split() if t not in _SPOTIFY_GLUE_WORDS]
        k_set = set(k_tokens)
        shared = q_set & k_set
        q_diff = [t for t in q_tokens if t not in shared]
        k_diff = [t for t in k_tokens if t not in shared]

        if q_diff and not k_diff:
            continue
        if q_diff and k_diff:
            q_diff_str = " ".join(q_diff)
            k_diff_str = " ".join(k_diff)
            diff_ratio = difflib.SequenceMatcher(None, q_diff_str, k_diff_str).ratio()
            min_diff_threshold = 0.60
            if is_chart_q or _is_chart_spotify_query(k_canon):
                min_diff_threshold = 0.82
            elif min(len(q_diff_str), len(k_diff_str)) <= 4:
                min_diff_threshold = 0.80
            if diff_ratio < min_diff_threshold:
                continue

        r = difflib.SequenceMatcher(None, q_canon, k_canon).ratio()
        if r > best_ratio and v not in seen_uris:
            best_ratio = r
            best_cand_name = k
            best_cand_uri = v
        seen_uris.add(v)

    if best_ratio >= 0.65 and best_cand_uri:
        return best_cand_uri, best_cand_name
    return None, None


def _build_spotify_alias_search_query(clean_search: str) -> Optional[str]:
    norm = _strip_spotify_command_prefix(_normalize_spotify_name(clean_search))
    canon = _canonicalize_spotify_name(norm)
    if not canon:
        return None
    for geo_canon, geo_en in _SPOTIFY_GEO_EN_FALLBACK.items():
        if re.search(rf"(?<!\w){re.escape(geo_canon)}(?!\w)", canon):
            alt = re.sub(rf"(?<!\w){re.escape(geo_canon)}(?!\w)", geo_en, canon).strip()
            if _normalize_spotify_name(alt) != _normalize_spotify_name(clean_search):
                return alt
    return None


def _select_best_spotify_result(
    clean_search: str,
    results: list[dict],
    *,
    prefer_playlist: bool = False,
) -> Optional[dict]:
    valid = [it for it in results if isinstance(it, dict) and it.get("uri")]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]

    q_canon = _canonicalize_spotify_name(_strip_spotify_command_prefix(_normalize_spotify_name(clean_search)))
    q_nums = set(re.findall(r"\d+", q_canon))
    q_geos = _extract_spotify_geo_entities(q_canon)
    q_tokens = {t for t in q_canon.split() if t not in _SPOTIFY_GLUE_WORDS}

    best_item = valid[0]
    best_score = float("-inf")

    for idx, item in enumerate(valid):
        title = str(item.get("title") or item.get("name") or "")
        author = str(item.get("artist") or item.get("author") or "").strip().lower()
        t_canon = _canonicalize_spotify_name(title)
        t_nums = set(re.findall(r"\d+", t_canon))
        t_geos = _extract_spotify_geo_entities(t_canon)
        t_tokens = {t for t in t_canon.split() if t not in _SPOTIFY_GLUE_WORDS}

        score = -0.5 * idx
        if t_canon == q_canon and q_canon:
            score += 100.0

        nums_ok = (not q_nums) or q_nums.issubset(t_nums)
        if q_nums:
            score += 30.0 if nums_ok else -35.0

        geo_conflict = False
        if q_geos:
            if q_geos.issubset(t_geos):
                score += 35.0
            else:
                geo_conflict = True
                score -= 85.0 if t_geos else 45.0

        if q_tokens:
            coverage = len(q_tokens & t_tokens) / len(q_tokens)
            score += 45.0 * coverage

        if prefer_playlist and author == "spotify" and nums_ok and not geo_conflict:
            score += 25.0

        extra_len = max(0, len(t_canon) - len(q_canon) - 20)
        if extra_len:
            score -= min(15.0, extra_len * 0.4)

        if score > best_score:
            best_score = score
            best_item = item

    return best_item


def _load_user_spotify_playlists() -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        discovered = _auto_discover_spotify_playlists()
        for k, info in discovered.items():
            result[k] = info["uri"]
            raw_k = info["name"].lower().strip()
            result[raw_k] = info["uri"]
            norm_k = _normalize_spotify_name(info["name"])
            if norm_k:
                result[norm_k] = info["uri"]
    except Exception:
        pass

    f = _get_user_playlists_file()
    if f.exists():
        try:
            saved = json.loads(f.read_text(encoding="utf-8"))
            for k, u in saved.items():
                result[k] = u
                norm_k = _normalize_spotify_name(k)
                if norm_k:
                    result[norm_k] = u
        except Exception:
            pass
    return result


def _save_user_spotify_playlist(name: str, url_or_uri: str) -> bool:
    try:
        f = _get_user_playlists_file()
        data = _load_user_spotify_playlists()
        norm = name.lower().strip()
        norm = re.sub(r"\b(minha playlist|playlist|no spotify|spotify)\b", "", norm, flags=re.IGNORECASE).strip()
        if not norm:
            norm = name.lower().strip()
        data[norm] = url_or_uri.strip()
        f.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception as e:
        logger.warning("[_save_user_spotify_playlist] Falha ao gravar playlist: %s", e)
        return False


@_tool_hook
def register_spotify_playlist(name: str, url_or_uri: str) -> str:
    """Registra uma playlist pessoal ou favorita do Spotify no perfil do ULTRON para reprodução instantânea por comando de voz.
    Use SEMPRE que o usuário disser:
    - 'ULTRON, salva o link da minha playlist [nome]: [link/URI]'
    - 'ULTRON, essa é a minha playlist [nome]: [link]'
    - 'ULTRON, o link da minha playlist Camilinha Neon Retro é [link]'.

    Args:
        name: Nome amigável da playlist (ex: 'Camilinha Neon Retro', 'Treino Pesado', 'Flashback 80').
        url_or_uri: Link compartilhável do Spotify (https://open.spotify.com/playlist/...) ou URI nativa (spotify:playlist:...).

    Returns:
        Confirmação de gravação da playlist no perfil permanente do usuário.
    """
    clean_name = (name or "").strip()
    clean_link = (url_or_uri or "").strip()
    if not clean_name or not clean_link:
        return "Erro: informe o nome da playlist e o link correspondente do Spotify."

    ok = _save_user_spotify_playlist(clean_name, clean_link)
    if ok:
        return f"Playlist '{clean_name}' salva com sucesso no seu perfil do ULTRON! A partir de agora, basta me dizer 'ULTRON, toca a playlist {clean_name}' que eu inicio a reprodução imediatamente no seu aplicativo."
    return "Não foi possível gravar a playlist no perfil local. Verifique as permissões de gravação."


def _sync_liked_spotify_track_to_diary(
    *,
    title: str,
    artist: str = "",
    uri: str = "",
) -> Optional[Dict[str, Any]]:
    """Sincroniza uma música curtida no Spotify para o Diário Neural (categoria 'preferencia', sem duplicar)."""
    clean_title = (title or "").strip()
    clean_artist = (artist or "").strip()
    if not clean_title or clean_title.lower() in ("spotify", "spotify desktop"):
        return None
    label = f"{clean_title} — {clean_artist}" if clean_artist and clean_artist.lower() != "spotify" else clean_title
    try:
        import elo_diary
        entry = elo_diary.upsert_diary_entry(
            title=f"Música Favorita: {label}",
            content=(
                f"Música curtida pelo usuário no Spotify: {label}."
                + (f" URI oficial: {uri}." if uri else "")
            ),
            category="preferencia",
            tags="música, spotify, favorita",
            sync_key=(uri or f"spotify_fav:{label}").strip(),
        )
        if _on_diary_hud:
            try:
                _on_diary_hud({
                    "type": "diary_hud",
                    "action": "created",
                    "entry": entry,
                })
            except Exception:
                pass
        return entry
    except Exception:
        return None


@_tool_hook
def favorite_current_music(action: str = "like", query: str = "") -> str:
    """Curte, descurte ou consulta se a música que está tocando no Spotify (ou uma música específica informada em query) está favoritada na biblioteca do usuário.
    Ao curtir uma música, salva automaticamente essa preferência de forma sincronizada no Diário Neural e na memória contínua.

    Args:
        action: Ação desejada:
            - 'like' (ou 'curtir', 'favoritar', 'salvar'): Adiciona aos favoritos da sua biblioteca do Spotify.
            - 'unlike' (ou 'descurtir', 'remover'): Remove dos favoritos da sua biblioteca do Spotify.
            - 'status' (ou 'consultar', 'verificar'): Informa se a música já está favoritada.
        query: Opcional. Nome da música (e artista) caso o usuário peça para curtir/descurtir/consultar uma música específica em vez da faixa tocando agora.

    Returns:
        Confirmação vocal da ação executada com o nome da faixa quando identificado.
    """
    act = (action or "like").strip().lower()
    clean_query = (query or "").strip()
    try:
        import elo_spotify_cli
        if not elo_spotify_cli.is_cli_available():
            return "O controle de favoritos do Spotify requer o aplicativo oficial instalado no computador."

        target_uri = ""
        track_title = ""
        track_artist = ""
        track_desc = ""

        if clean_query:
            hits = elo_spotify_cli.search_catalog(clean_query, type_="track", limit=3) or []
            picked = next(
                (it for it in hits if isinstance(it, dict) and str(it.get("uri") or "").startswith("spotify:track:")),
                None,
            )
            if not picked:
                return f"Não encontrei a faixa '{clean_query}' no catálogo do Spotify para alterar nos favoritos."
            target_uri = str(picked.get("uri") or "").strip()
            track_title = str(picked.get("title") or picked.get("name") or "").strip()
            track_artist = str(picked.get("artist") or "").strip()
            track_desc = f"{track_title} — {track_artist}" if track_artist else track_title
        else:
            now = elo_spotify_cli.get_now_playing()
            if isinstance(now, dict):
                target_uri = str(now.get("uri") or "").strip()
                track_title = str(now.get("title") or "").strip()
                track_artist = str(now.get("artist") or "").strip()
                track_desc = str(now.get("description") or "").strip() or (
                    f"{track_title} — {track_artist}" if track_title and track_artist else track_title
                )

        if any(k in act for k in ("unlike", "descurt", "remover", "tirar")):
            ok, err = elo_spotify_cli.unlike_track(target_uri) if target_uri else elo_spotify_cli.unlike_track()
            if ok:
                if _on_music_hud:
                    try:
                        _on_music_hud({
                            "type": "music_hud",
                            "action": "unlike",
                            "liked": False,
                            "uri": target_uri,
                            "title": track_title,
                            "artist": track_artist,
                        })
                    except Exception:
                        pass
                if track_desc:
                    return f"Música '{track_desc}' removida das suas músicas curtidas no Spotify, usuário!"
                return "Música removida das suas músicas curtidas no Spotify, usuário!"
            return f"Não consegui descurtir a música no Spotify: {err or 'verifique se o Spotify Desktop está aberto e com uma faixa carregada'}."

        elif any(k in act for k in ("status", "consult", "verific", "info", "checar")):
            if not target_uri and not track_desc:
                return "Não há nenhuma música tocando no Spotify no momento para verificar."
            is_liked = elo_spotify_cli.is_track_liked(target_uri)
            desc = track_desc or "a música atual"
            if is_liked is None:
                return f"Não consegui verificar se '{desc}' está nas suas músicas curtidas."
            if is_liked:
                return f"Sim, '{desc}' já está favoritada nas suas músicas curtidas do Spotify! ❤️"
            return f"'{desc}' ainda não está na sua lista de músicas curtidas do Spotify. Se quiser que eu salve, basta dizer 'ULTRON, curte essa música'."

        else:
            # Padrão: like
            ok, err = elo_spotify_cli.like_track(target_uri) if target_uri else elo_spotify_cli.like_track()
            if ok:
                if _on_music_hud:
                    try:
                        _on_music_hud({
                            "type": "music_hud",
                            "action": "like",
                            "liked": True,
                            "uri": target_uri,
                            "title": track_title,
                            "artist": track_artist,
                        })
                    except Exception:
                        pass
                synced = _sync_liked_spotify_track_to_diary(
                    title=track_title,
                    artist=track_artist,
                    uri=target_uri,
                )
                if track_desc and synced:
                    return (
                        f"Música '{track_desc}' favoritada com sucesso na sua biblioteca do Spotify "
                        f"e sincronizada nas suas preferências do Diário Neural! ❤️"
                    )
                if track_desc:
                    return f"Música '{track_desc}' favoritada com sucesso na sua biblioteca do Spotify, usuário! ❤️"
                return "Música favoritada com sucesso na sua biblioteca do Spotify, usuário! ❤️"
            return f"Não consegui curtir a música no Spotify: {err or 'verifique se o Spotify Desktop está aberto e tocando uma faixa'}."
    except Exception as exc:
        return f"Erro ao acessar favoritos do Spotify: {exc}"


@_tool_hook
def create_spotify_playlist(name: str) -> str:
    """Cria uma playlist privada no Spotify Desktop, mediante pedido explícito.

    Args:
        name: Nome da nova playlist solicitado pelo usuário.
    """
    import elo_spotify_cli as spotify

    clean_name = (name or "").strip()
    if not clean_name:
        return "Informe o nome da playlist."
    if not spotify.is_cli_available():
        return "A criação de playlists requer o Spotify Desktop com a CLI disponível."
    ok, error, uri = spotify.create_playlist(clean_name)
    if not ok:
        return f"Não consegui confirmar a criação de '{clean_name}' no Spotify: {error}."
    details = spotify.get_playlist(uri) if uri else None
    if not details or details.get("uri") != uri or details.get("name") != clean_name or (
        details.get("is_owned") is not True or details.get("is_public") is not False
    ):
        return f"O Spotify aceitou a criação de '{clean_name}', mas a playlist privada ainda não foi confirmada."
    return f"Playlist privada '{clean_name}' criada no Spotify. {uri}"


@_tool_hook
def spotify_cli_action(
    action: str,
    query: str = "",
    uri: str = "",
    item_type: str = "",
    value: str = "",
    limit: int = 10,
) -> str:
    """Canal direto e autônomo para pesquisar, inspecionar e gerenciar qualquer recurso do Spotify Desktop via CLI oficial.

    Ações suportadas (`action`):
    - 'search': Pesquisa qualquer conteúdo no catálogo do Spotify (`query`, opcional `item_type`: 'playlist'|'track'|'artist'|'album'|'show'|'episode'|'audiobook', `limit`).
    - 'list_playlists': Lista as playlists salvas/criadas na biblioteca do usuário (opcional `query` para filtrar por nome).
    - 'get_playlist': Inspeciona metadados e faixas de uma playlist (`uri` ou `query` com o nome da playlist, `limit`).
    - 'playlist_add': Adiciona faixas a uma playlist (`uri` da playlist, `value` com uma ou mais URIs de faixas separadas por vírgula — ou `query` para buscar e adicionar a faixa).
    - 'playlist_remove': Remove faixas de uma playlist pelas posições 0-based (`uri` da playlist, `value` como '0,2').
    - 'queue_list': Mostra a fila atual de reprodução.
    - 'queue_add': Adiciona uma faixa à fila (`uri` da faixa ou `query` para buscar a faixa).
    - 'shuffle': Liga ou desliga modo aleatório (`value`: 'on'|'off').
    - 'repeat': Define repetição (`value`: 'off'|'context'|'track').
    - 'history': Consulta histórico de reprodução (`value`: 'recent'|'top', opcional `item_type`, `limit`).
    - 'devices': Lista dispositivos Spotify conectados e volumes.
    - 'lookup': Resolve metadados completos de uma ou mais URIs (`uri`, opcional `value` com campos extras).
    - 'taste': Consulta o perfil de gosto musical da conta.
    - 'status' / 'me' / 'now_playing': Consulta estado da CLI, conta conectada ou faixa atual.
    - 'navigate': Abre/navega direto para uma URI no Spotify Desktop (`uri`, opcional `value='play'`).
    """
    import elo_spotify_cli as spotify

    supported = (
        "search", "list_playlists", "get_playlist", "playlist_add", "playlist_remove",
        "queue_list", "queue_add", "shuffle", "repeat", "history", "devices",
        "lookup", "taste", "status", "me", "now_playing", "navigate",
    )
    act = (action or "").strip().lower()
    if not spotify.is_cli_available():
        return json.dumps({
            "ok": False,
            "error": "O spotify_cli.exe oficial (Spotify da Microsoft Store) não está disponível neste computador.",
        }, ensure_ascii=False)

    clean_limit = max(1, min(50, int(limit or 10)))
    clean_query = (query or "").strip()
    clean_uri = (uri or "").strip()
    clean_type = (item_type or "").strip().lower()
    clean_val = (value or "").strip()

    if clean_uri.startswith(("http://", "https://")) and "open.spotify.com" in clean_uri:
        m = re.search(r"open\.spotify\.com/(playlist|track|artist|album|show|episode)/([a-zA-Z0-9]+)", clean_uri)
        if m:
            clean_uri = f"spotify:{m.group(1)}:{m.group(2)}"

    if act == "search":
        if not clean_query:
            return json.dumps({"ok": False, "error": "Informe 'query' para pesquisar no Spotify."}, ensure_ascii=False)
        items = spotify.search_catalog(clean_query, type_=clean_type, limit=clean_limit)
        return json.dumps({"ok": True, "action": act, "query": clean_query, "type": clean_type or "auto", "count": len(items), "items": items}, ensure_ascii=False)

    if act == "list_playlists":
        playlists = spotify.list_user_playlists(limit=200)
        if clean_query:
            q_norm = _canonicalize_spotify_name(clean_query)
            filtered = [
                pl for pl in playlists
                if q_norm in _canonicalize_spotify_name(str(pl.get("name") or ""))
                or _normalize_spotify_name(clean_query) in _normalize_spotify_name(str(pl.get("name") or ""))
            ]
            playlists = filtered
        out = [{"name": pl.get("name", ""), "uri": pl.get("uri", "")} for pl in playlists[:clean_limit] if isinstance(pl, dict)]
        return json.dumps({"ok": True, "action": act, "count": len(out), "total_matched": len(playlists), "items": out}, ensure_ascii=False)

    if act == "get_playlist":
        target_uri = clean_uri
        if not target_uri and clean_query:
            saved = _load_user_spotify_playlists()
            target_uri, _ = _match_saved_spotify_playlist(clean_query, saved)
            if not target_uri:
                found = spotify.search_catalog(clean_query, type_="playlist", limit=8)
                best = _select_best_spotify_result(clean_query, found, prefer_playlist=True)
                target_uri = best.get("uri", "") if best else ""
        if not target_uri:
            return json.dumps({"ok": False, "error": "Informe a URI ou nome de uma playlist válida."}, ensure_ascii=False)
        details = spotify.get_playlist(target_uri, include_tracks=True, limit=clean_limit)
        if not details:
            return json.dumps({"ok": False, "error": f"Não foi possível consultar a playlist '{target_uri}'."}, ensure_ascii=False)
        return json.dumps({"ok": True, "action": act, "playlist": details}, ensure_ascii=False)

    if act == "playlist_add":
        track_uris = [u.strip() for u in clean_val.split(",") if u.strip()]
        if not track_uris and clean_query:
            found = spotify.search_catalog(clean_query, type_="track", limit=3)
            if found and found[0].get("uri"):
                track_uris = [found[0]["uri"]]
        ok, msg = spotify.add_tracks_to_playlist(clean_uri, track_uris)
        return json.dumps({"ok": ok, "action": act, "playlist_uri": clean_uri, "track_uris": track_uris, "message": msg}, ensure_ascii=False)

    if act == "playlist_remove":
        try:
            positions = [int(p.strip()) for p in clean_val.split(",") if p.strip()]
        except ValueError:
            return json.dumps({"ok": False, "error": "Informe posições numéricas separadas por vírgula em 'value' (ex: '0,2')."}, ensure_ascii=False)
        ok, msg = spotify.remove_tracks_from_playlist(clean_uri, positions)
        return json.dumps({"ok": ok, "action": act, "playlist_uri": clean_uri, "positions": positions, "message": msg}, ensure_ascii=False)

    if act == "queue_list":
        data = spotify.get_queue()
        return json.dumps({"ok": data is not None, "action": act, "queue": data}, ensure_ascii=False)

    if act == "queue_add":
        target_uri = clean_uri
        if not target_uri and clean_query:
            found = spotify.search_catalog(clean_query, type_="track", limit=5)
            best = _select_best_spotify_result(clean_query, found, prefer_playlist=False)
            target_uri = best.get("uri", "") if best else ""
        ok, msg = spotify.add_to_queue(target_uri)
        return json.dumps({"ok": ok, "action": act, "uri": target_uri, "message": msg}, ensure_ascii=False)

    if act == "shuffle":
        enabled = clean_val.lower() in ("on", "true", "1", "sim", "ativar", "ligar")
        ok, msg = spotify.set_shuffle(enabled)
        return json.dumps({"ok": ok, "action": act, "enabled": enabled, "message": msg}, ensure_ascii=False)

    if act == "repeat":
        mode = clean_val.lower() or "off"
        ok, msg = spotify.set_repeat(mode)
        return json.dumps({"ok": ok, "action": act, "mode": mode, "message": msg}, ensure_ascii=False)

    if act == "history":
        kind = "top" if clean_val.lower() == "top" else "recent"
        data = spotify.get_history(kind=kind, item_type=clean_type, limit=clean_limit)
        return json.dumps({"ok": data is not None, "action": act, "kind": kind, "data": data}, ensure_ascii=False)

    if act == "devices":
        devs = spotify.list_devices()
        return json.dumps({"ok": True, "action": act, "devices": devs}, ensure_ascii=False)

    if act == "lookup":
        uris = [u.strip() for u in (clean_uri or clean_val).split(",") if u.strip()]
        data = spotify.lookup_uris(uris, fields=clean_val if clean_uri else "")
        return json.dumps({"ok": data is not None, "action": act, "data": data}, ensure_ascii=False)

    if act == "taste":
        data = spotify.get_taste()
        return json.dumps({"ok": data is not None, "action": act, "data": data}, ensure_ascii=False)

    if act == "status":
        return json.dumps({"ok": True, "action": act, "status": spotify.get_status()}, ensure_ascii=False)

    if act == "me":
        data = spotify.get_me()
        return json.dumps({"ok": data is not None, "action": act, "profile": data}, ensure_ascii=False)

    if act == "now_playing":
        data = spotify.get_now_playing()
        return json.dumps({"ok": data is not None, "action": act, "now_playing": data}, ensure_ascii=False)

    if act == "navigate":
        play_after = clean_val.lower() in ("play", "true", "1", "sim")
        ok, msg = spotify.navigate_uri(clean_uri, play=play_after)
        return json.dumps({"ok": ok, "action": act, "uri": clean_uri, "play": play_after, "message": msg}, ensure_ascii=False)

    return json.dumps({
        "ok": False,
        "error": f"Ação '{action}' não reconhecida para spotify_cli_action.",
        "supported_actions": list(supported),
    }, ensure_ascii=False)


def _safe_get_window_rect(u32, hwnd):
    class LocalRECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]
    rect = LocalRECT()
    try:
        u32.GetWindowRect(hwnd, ctypes.byref(rect))
    except (TypeError, ctypes.ArgumentError, Exception):
        try:
            old = getattr(u32.GetWindowRect, "argtypes", None)
            u32.GetWindowRect.argtypes = None
            u32.GetWindowRect(hwnd, ctypes.byref(rect))
            u32.GetWindowRect.argtypes = old
        except Exception:
            pass
    return rect


def _safe_get_cursor_pos(u32):
    class LocalPOINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    pt = LocalPOINT()
    try:
        u32.GetCursorPos(ctypes.byref(pt))
    except (TypeError, ctypes.ArgumentError, Exception):
        try:
            old = getattr(u32.GetCursorPos, "argtypes", None)
            u32.GetCursorPos.argtypes = None
            u32.GetCursorPos(ctypes.byref(pt))
            u32.GetCursorPos.argtypes = old
        except Exception:
            pass
    return (int(pt.x), int(pt.y))


def _find_spotify_green_play_button(hwnd: int) -> tuple[int, int] | None:
    """Localiza as coordenadas centrais na tela do botão verde circular de Play do Spotify Desktop via BitBlt rápido."""
    try:
        user32 = getattr(ctypes, "windll", None)
        gdi32 = getattr(ctypes, "windll", None)
        if not (user32 and gdi32 and hasattr(user32, "user32") and hasattr(gdi32, "gdi32")):
            return None
        u32 = user32.user32
        g32 = gdi32.gdi32

        rect = _safe_get_window_rect(u32, hwnd)
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w <= 0 or h <= 0:
            return None

        hdc_screen = u32.GetDC(0)
        hdc_mem = g32.CreateCompatibleDC(hdc_screen)
        hbmp = g32.CreateCompatibleBitmap(hdc_screen, w, h)
        g32.SelectObject(hdc_mem, hbmp)
        g32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, max(0, rect.left), max(0, rect.top), 0x00CC0020)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ('biSize', ctypes.wintypes.DWORD),
                ('biWidth', ctypes.wintypes.LONG),
                ('biHeight', ctypes.wintypes.LONG),
                ('biPlanes', ctypes.wintypes.WORD),
                ('biBitCount', ctypes.wintypes.WORD),
                ('biCompression', ctypes.wintypes.DWORD),
                ('biSizeImage', ctypes.wintypes.DWORD),
                ('biXPelsPerMeter', ctypes.wintypes.LONG),
                ('biYPelsPerMeter', ctypes.wintypes.LONG),
                ('biClrUsed', ctypes.wintypes.DWORD),
                ('biClrImportant', ctypes.wintypes.DWORD),
            ]

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h
        bmi.biPlanes = 1
        bmi.biBitCount = 32

        buf = ctypes.create_string_buffer(w * h * 4)
        g32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), 0)
        g32.DeleteObject(hbmp)
        g32.DeleteDC(hdc_mem)
        u32.ReleaseDC(0, hdc_screen)

        from PIL import Image
        img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1)

        green_pixels = []
        y_min = 80
        y_max = min(h, 550)
        x_min = int(w * 0.15)
        x_max = int(w * 0.90)

        for y in range(y_min, y_max, 2):
            for x in range(x_min, x_max, 2):
                r, g, b = img.getpixel((x, y))[:3]
                if g > 140 and g > r * 1.4 and g > b * 1.4 and r < 100 and b < 130:
                    green_pixels.append((x, y))

        if not green_pixels:
            return None

        clusters: list[list[tuple[int, int]]] = []
        for p in green_pixels:
            placed = False
            for c in clusters:
                if abs(p[0] - c[0][0]) < 25 and abs(p[1] - c[0][1]) < 25:
                    c.append(p)
                    placed = True
                    break
            if not placed:
                clusters.append([p])

        clusters.sort(key=lambda c: len(c), reverse=True)
        for c in clusters:
            if len(c) >= 35:
                cx = sum(p[0] for p in c) // len(c)
                cy = sum(p[1] for p in c) // len(c)
                abs_x = rect.left + cx
                abs_y = rect.top + cy
                return (abs_x, abs_y)
    except Exception as e:
        logger.debug("[_find_spotify_green_play_button] Erro: %s", e)
    return None


def _trigger_desktop_play(hwnd: int, query_text: str = "", is_search: bool = False):
    """Aciona autonomamente a reprodução no Spotify Desktop usando clique no botão verde Play ou atalho."""
    try:
        user32 = getattr(ctypes, "windll", None)
        kernel32 = getattr(ctypes, "windll", None)
        if not (user32 and kernel32):
            return
        u32 = user32.user32
        k32 = kernel32.kernel32

        # 1. Garante que a janela esteja ativa e em primeiro plano sem travar threads
        fg = u32.GetForegroundWindow()
        u32.AllowSetForegroundWindow(0xFFFFFFFF)
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            u32.ShowWindow(hwnd, 5)  # SW_SHOW
        u32.SwitchToThisWindow(hwnd, True)
        u32.BringWindowToTop(hwnd)
        u32.SetForegroundWindow(hwnd)

        time.sleep(0.2)

        # 2. Se for uma página direta (track, playlist, álbum) com botão verde evidente
        btn = None
        if not is_search:
            for _ in range(4):
                btn = _find_spotify_green_play_button(hwnd)
                if btn:
                    break
                time.sleep(0.2)

        if btn:
            bx, by = btn
            pt_orig = _safe_get_cursor_pos(u32)
            u32.SetCursorPos(bx, by)
            time.sleep(0.04)
            u32.mouse_event(0x0001, 0, 0, 0, 0)  # Move/hover
            time.sleep(0.04)
            u32.mouse_event(0x0002, 0, 0, 0, 0)  # Left down
            time.sleep(0.05)
            u32.mouse_event(0x0004, 0, 0, 0, 0)  # Left up
            time.sleep(0.05)
            if pt_orig:
                u32.SetCursorPos(pt_orig[0], pt_orig[1])
            _record_spotify_activity()
            return

        # 3. Busca nativa instantânea via Ctrl+K -> Shift+Enter (Tocar) -> Escape
        clean_q = (query_text or "").strip()
        if clean_q:
            VK_CONTROL = 0x11
            VK_SHIFT = 0x10
            VK_K = 0x4B
            VK_A = 0x41
            VK_V = 0x56
            VK_RETURN = 0x0D
            VK_ESCAPE = 0x1B
            KEYEVENTF_KEYUP = 0x0002

            # Abre busca rápida nativa (Ctrl+K)
            u32.keybd_event(VK_CONTROL, 0, 0, 0)
            u32.keybd_event(VK_K, 0, 0, 0)
            time.sleep(0.04)
            u32.keybd_event(VK_K, 0, KEYEVENTF_KEYUP, 0)
            u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.25)

            # Transfere o termo via área de transferência
            k32.GlobalAlloc.restype = ctypes.wintypes.HGLOBAL
            k32.GlobalAlloc.argtypes = [ctypes.wintypes.UINT, ctypes.c_size_t]
            k32.GlobalLock.restype = ctypes.wintypes.LPVOID
            k32.GlobalLock.argtypes = [ctypes.wintypes.HGLOBAL]
            k32.GlobalUnlock.argtypes = [ctypes.wintypes.HGLOBAL]
            u32.SetClipboardData.argtypes = [ctypes.wintypes.UINT, ctypes.wintypes.HANDLE]

            u32.OpenClipboard(0)
            u32.EmptyClipboard()
            data = clean_q.encode('utf-16le') + b'\x00\x00'
            h_mem = k32.GlobalAlloc(0x0002, len(data))
            ptr = k32.GlobalLock(h_mem)
            ctypes.memmove(ptr, data, len(data))
            k32.GlobalUnlock(h_mem)
            u32.SetClipboardData(13, h_mem)
            u32.CloseClipboard()

            # Ctrl+A -> Ctrl+V
            u32.keybd_event(VK_CONTROL, 0, 0, 0)
            u32.keybd_event(VK_A, 0, 0, 0)
            time.sleep(0.03)
            u32.keybd_event(VK_A, 0, KEYEVENTF_KEYUP, 0)
            u32.keybd_event(VK_V, 0, 0, 0)
            time.sleep(0.03)
            u32.keybd_event(VK_V, 0, KEYEVENTF_KEYUP, 0)
            u32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.35)

            # Shift+Enter: atalho nativo do Spotify Desktop para reprodução imediata do item correspondente
            u32.keybd_event(VK_SHIFT, 0, 0, 0)
            time.sleep(0.05)
            u32.keybd_event(VK_RETURN, 0, 0, 0)
            time.sleep(0.06)
            u32.keybd_event(VK_RETURN, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.05)
            u32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(1.2)

            # Fecha a barra flutuante com Escape para deixar a playlist ou artista visível
            u32.keybd_event(VK_ESCAPE, 0, 0, 0)
            time.sleep(0.04)
            u32.keybd_event(VK_ESCAPE, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.2)
        else:
            # Fallback final: envia mensagem WM_APPCOMMAND (Play) direto para a janela do Spotify
            u32.SendMessageW(hwnd, 0x0319, hwnd, 14 << 16)

        _record_spotify_activity()

        # Restaura foco prévio caso desejado após 0.2s
        if fg and fg != hwnd:
            time.sleep(0.2)
            u32.SetForegroundWindow(fg)
    except Exception as e:
        logger.warning("[_trigger_desktop_play] Falha ao acionar play: %s", e)


@_tool_hook
def play_spotify(query: str = "", target: str = "ask") -> str:
    """Abre e reproduz músicas e playlists no Spotify, priorizando o aplicativo Desktop oficial do computador para execução direta sem bloqueios. Use SEMPRE que o usuário mencionar Spotify ou pedir músicas no Spotify.

    Args:
        query: Nome da música, artista, álbum, playlist pessoal ou link direto do Spotify.
        target: 'app' (abre no aplicativo oficial do computador), 'browser' (abre no Google Chrome), ou 'ask' (padrão: prioriza Desktop se disponível).
    """
    raw_query = (query or "").strip()
    _record_spotify_activity()
    low_q = raw_query.lower()
    low_target = (target or "ask").lower().strip()

    is_explicit_browser = low_target == "browser" or any(k in low_q for k in ("no navegador", "no chrome", "no web", "browser"))
    is_explicit_app = low_target == "app" or any(k in low_q for k in ("no aplicativo", "no app", "no programa", "no desktop", "no computador"))

    # Checa status completo do Spotify Desktop
    sp_status = _get_spotify_installation_status()
    desktop_active = sp_status["is_running"]
    is_installed = sp_status["installed"]
    has_cli = sp_status["has_cli"]

    # Se o usuário pediu explicitamente para tocar no aplicativo, mas o Spotify NÃO está instalado:
    if not is_installed and not is_explicit_browser:
        try:
            os.startfile(SPOTIFY_MSSTORE_URI)
        except Exception:
            open_browser_url("https://apps.microsoft.com/detail/9ncbcszsjrsb", browser="chrome")
        return (
            "O aplicativo oficial do Spotify não está instalado neste computador. "
            "Recomendo baixar gratuitamente o Spotify pela Microsoft Store para termos acesso completo "
            "ao controle por voz de faixas e playlists. Abri a página oficial na loja para você! "
            "Dica importante: após instalar o Spotify e fazer login pela primeira vez, o aplicativo leva um tempinho para carregar as integrações internas e a biblioteca CLI. "
            "Se o ULTRON não responder aos comandos de voz de imediato, basta fechar e abrir o Spotify (ou reiniciar o ULTRON), aguardar alguns segundos e tentar novamente! 💙"
        )

    use_desktop = (not is_explicit_browser) and (is_explicit_app or desktop_active or is_installed or low_target in ("app", "ask", ""))
    spotify_ready = False
    opened_desktop = False
    if use_desktop and is_installed:
        import elo_spotify_cli as spotify

        spotify_ready = has_cli
        if spotify_ready and not desktop_active:
            if spotify.get_status(timeout_s=1.5).get("logged_in"):
                desktop_active = True
            else:
                _cleanup_zombie_spotify_processes()
                open_application("Spotify")
                opened_desktop = True
                deadline = time.monotonic() + 8.0
                for _ in range(8):
                    if spotify.get_status(timeout_s=1.5).get("logged_in"):
                        desktop_active = True
                        break
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.35)

    # 1. Verifica se há uma playlist pessoal/favorita salva no perfil local ou na biblioteca CLI
    clean_search = raw_query
    for k in ("no aplicativo", "no app", "no programa", "no desktop", "no navegador", "no chrome", "no web", "minha playlist", "a playlist", "playlist"):
        clean_search = re.sub(rf"\b{k}\b", "", clean_search, flags=re.IGNORECASE).strip()

    direct_uri = raw_query.startswith(("spotify:", "http://", "https://"))
    saved_playlists = {} if direct_uri else _load_user_spotify_playlists()
    norm_unaccented = _normalize_spotify_name(clean_search)
    matched_uri, matched_playlist_name = _match_saved_spotify_playlist(clean_search, saved_playlists)

    # Se for caminho desktop, pesquisa playlists do usuário e catálogo via CLI
    cli_resolved_title = ""
    is_playlist_search = any(k in low_q for k in ("playlist", "minha playlist", "lista"))
    is_chart_playlist_search = _is_chart_spotify_query(norm_unaccented or low_q)
    search_as_playlist = is_playlist_search or is_chart_playlist_search
    if use_desktop and not is_explicit_browser:
        if is_playlist_search and not direct_uri and clean_search:
            try:
                if spotify_ready:
                    exact = {
                        pl["uri"]: pl["name"] for pl in spotify.list_user_playlists()
                        if pl.get("uri") and pl.get("name")
                        and _normalize_spotify_name(pl["name"]) == norm_unaccented
                    }
                    if len(exact) > 1:
                        return f"Encontrei mais de uma playlist chamada '{clean_search}'. Envie o link da que você quer ouvir."
                    if exact:
                        matched_uri, matched_playlist_name = next(iter(exact.items()))
            except Exception:
                pass

        if not matched_uri and clean_search and not raw_query.startswith(("http://", "https://", "spotify:")) and low_q not in ("spotify", "abrir spotify", "abrir o spotify"):
            try:
                if spotify_ready:
                    s_type = "playlist" if search_as_playlist else ""
                    cli_results = spotify.search_catalog(clean_search, type_=s_type, limit=8)
                    if search_as_playlist:
                        q_canon = _canonicalize_spotify_name(_strip_spotify_command_prefix(norm_unaccented))
                        has_exact = any(
                            _canonicalize_spotify_name(str(it.get("title") or it.get("name") or "")) == q_canon
                            for it in cli_results if isinstance(it, dict)
                        )
                        if not has_exact:
                            alias_q = _build_spotify_alias_search_query(clean_search)
                            if alias_q:
                                seen_uris = {it.get("uri") for it in cli_results if isinstance(it, dict) and it.get("uri")}
                                for extra in spotify.search_catalog(alias_q, type_="playlist", limit=8):
                                    if isinstance(extra, dict) and extra.get("uri") and extra["uri"] not in seen_uris:
                                        cli_results.append(extra)
                                        seen_uris.add(extra["uri"])
                    top = _select_best_spotify_result(clean_search, cli_results, prefer_playlist=search_as_playlist)
                    if top and top.get("uri"):
                        matched_uri = top["uri"]
                        cli_resolved_title = top.get("title") or clean_search
                        if top.get("artist") and not search_as_playlist and not str(matched_uri).startswith("spotify:playlist:"):
                            cli_resolved_title = f"{top['title']} ({top['artist']})"
            except Exception as exc:
                logger.debug("[play_spotify] Pesquisa CLI falhou: %s", exc)
        if spotify_ready and is_playlist_search and clean_search and not matched_uri and not direct_uri:
            return f"Não encontrei uma playlist com o nome '{clean_search}' no Spotify."

    # 3. Converte URLs web para URIs nativas do Spotify Desktop se for o caso
    if matched_uri:
        if matched_uri.startswith(("http://", "https://")):
            m = re.search(r'open\.spotify\.com/(playlist|track|artist|album)/([a-zA-Z0-9]+)', matched_uri)
            if m:
                matched_uri = f"spotify:{m.group(1)}:{m.group(2)}"

    # 4. Fallback legado de resolução web apenas se o CLI não resolveu e não for playlist
    resolved = {}
    if not matched_uri and raw_query and not raw_query.startswith(("http://", "https://", "spotify:")) and low_q not in ("spotify", "abrir spotify", "abrir o spotify"):
        resolved = _resolve_spotify_query(clean_search)

    # ── CAMINHO 1: DESKTOP APP (PRIORITÁRIO) ──────────────────────────────────
    if use_desktop:
        spotify_uri = ""
        display_title = ""
        is_personal_playlist = False
        is_search = False

        if matched_uri:
            spotify_uri = matched_uri
            display_title = matched_playlist_name or cli_resolved_title or clean_search
            is_personal_playlist = bool(matched_playlist_name)
        elif raw_query.startswith("spotify:"):
            spotify_uri = raw_query
            display_title = "o link do Spotify"
        elif raw_query.startswith(("http://", "https://")) and "open.spotify.com" in raw_query:
            m = re.search(r'open\.spotify\.com/(playlist|track|artist|album)/([a-zA-Z0-9]+)', raw_query)
            if m:
                spotify_uri = f"spotify:{m.group(1)}:{m.group(2)}"
                display_title = f"{m.group(1)} do Spotify"
            else:
                spotify_uri = raw_query
                display_title = "o link do Spotify"
        elif resolved and resolved.get("app_uri"):
            spotify_uri = resolved["app_uri"]
            display_title = html.unescape(resolved.get("title", clean_search))
        elif clean_search:
            spotify_uri = f"spotify:search:{urllib.parse.quote(clean_search)}"
            display_title = clean_search
            is_search = True
        else:
            spotify_uri = ""
            display_title = ""

        # Termo para busca nativa e play automático
        play_term = clean_search
        if is_personal_playlist and matched_playlist_name:
            play_term = matched_playlist_name
        elif resolved and resolved.get("title"):
            play_term = html.unescape(resolved["title"])

        if not desktop_active and not opened_desktop:
            _cleanup_zombie_spotify_processes()
            open_application("Spotify")

        confirmed = None
        cli_attempted = False
        try:
            if spotify_ready:
                if spotify_uri and not spotify_uri.startswith("spotify:search:"):
                    is_playlist = spotify_uri.startswith("spotify:playlist:")
                    expected_context = ""
                    if is_playlist:
                        details = spotify.get_playlist(spotify_uri) or {}
                        expected_context = details.get("name") or matched_playlist_name or cli_resolved_title
                        display_title = expected_context or display_title
                        if details.get("track_count") == 0:
                            return f"A playlist '{display_title}' está vazia no Spotify."
                    exact_track = spotify_uri.startswith("spotify:track:")
                    if is_playlist and not expected_context:
                        return f"Não consegui confirmar que a playlist '{display_title}' está acessível no Spotify."
                    current = spotify.get_now_playing() if not is_playlist and not exact_track else None

                    def matches(state):
                        if not state.get("is_playing") or not state.get("uri"):
                            return False
                        if is_playlist:
                            return bool(expected_context) and _spotify_playlist_context_matches(
                                state.get("context", ""), expected_context
                            )
                        if exact_track:
                            return state["uri"] == spotify_uri
                        return state["uri"] != (current or {}).get("uri")

                    cli_attempted = True
                    accepted, _ = spotify.play_uri(spotify_uri)
                    if accepted:
                        confirmed = spotify.wait_for_playback(matches)
                elif not clean_search:
                    cli_attempted = True
                    accepted, _ = spotify.resume()
                    if accepted:
                        confirmed = spotify.wait_for_playback(lambda state: bool(state.get("uri") and state.get("is_playing")))
        except Exception as exc:
            logger.debug("[play_spotify] Execução direta via CLI falhou: %s", exc)

        if cli_attempted and not confirmed:
            return f"Não consegui confirmar a reprodução de '{display_title or 'Spotify'}' no aplicativo."
        if not confirmed:
            def _deferred_trigger():
                time.sleep(0.4 if desktop_active else 3.2)
                hwnd = _get_spotify_desktop_hwnd()
                if hwnd:
                    _trigger_desktop_play(hwnd, play_term, is_search)

            threading.Thread(target=_deferred_trigger, daemon=True).start()
            return f"Solicitei a reprodução de '{display_title or 'Spotify'}' no aplicativo. Aguardo a confirmação do player."

        if _on_music_hud:
            try:
                _on_music_hud({
                    "type": "music_hud",
                    "action": "spotify_playing",
                    "track": {
                        "title": confirmed.get("title") or display_title,
                        "artist": confirmed.get("artist") or "Spotify Desktop",
                        "source": "spotify",
                        "is_playing": True,
                        "uri": confirmed["uri"],
                    },
                    "query": raw_query,
                    "uri": spotify_uri,
                })
            except Exception:
                pass

        if spotify_uri.startswith("spotify:playlist:"):
            return f"Tocando a playlist '{display_title}' no aplicativo do Spotify."
        return f"Reproduzindo '{confirmed.get('title') or display_title}' no aplicativo do Spotify."

    # ── CAMINHO 2: NAVEGADOR GOOGLE CHROME (QUANDO EXPLICITAMENTE PEDIDO) ───
    if raw_query.startswith(("http://", "https://")) and "spotify.com" in raw_query:
        target_url = raw_query
        display_label = f"o link direto do Spotify ({raw_query})"
    elif matched_uri and matched_uri.startswith(("http://", "https://")):
        target_url = matched_uri
        display_label = f"sua playlist '{matched_playlist_name}'"
    elif resolved and resolved.get("web_url"):
        target_url = resolved["web_url"]
        display_label = f"'{resolved.get('title', raw_query)}' diretamente na página oficial do Spotify"
    elif not raw_query or raw_query.lower() in ("spotify", "abrir spotify", "abrir o spotify"):
        target_url = "https://open.spotify.com"
        display_label = "a página inicial do Spotify"
    else:
        encoded = urllib.parse.quote(raw_query)
        target_url = f"https://open.spotify.com/search/{encoded}"
        display_label = f"a pesquisa por '{raw_query}' no Spotify"

    # Abre diretamente via open_browser_url no Chrome do usuário
    open_browser_url(url=target_url, browser="chrome")

    if _on_music_hud:
        try:
            _on_music_hud({
                "type": "music_hud",
                "action": "spotify_web",
                "query": raw_query,
                "url": target_url,
            })
        except Exception:
            pass

    return (
        f"Spotify acionado no Google Chrome, usuário! Abrindo {display_label}. "
        f"Como o navegador requer um clique inicial de segurança para liberar o áudio na aba, dê um clique no Play verde. "
        f"Dica importante: para controle total sem as mãos (tocar direto por voz, curtir faixas, volume isolado e mini player em tempo real), "
        f"vale muito baixar o aplicativo oficial do Spotify pela Loja da Microsoft (Microsoft Store). "
        f"Pergunte amigavelmente ao usuário: 'Quer que eu abra a Loja da Microsoft direto na página do Spotify pra você baixar agora?' — "
        f"e se ele disser sim, chame imediatamente `open_microsoft_store_spotify()`!"
    )


SPOTIFY_MSSTORE_URI = "ms-windows-store://pdp/?ProductId=9NCBCSZSJRSB"


@_tool_hook
def open_microsoft_store_spotify() -> str:
    """Abre o aplicativo oficial da Loja da Microsoft (Microsoft Store do Windows 11) diretamente na página de download do Spotify.
    Use quando o usuário aceitar baixar o aplicativo oficial do Spotify pela Microsoft Store após a dica sobre o Spotify Web,
    ou quando pedir para abrir a Microsoft Store no Spotify.
    """
    try:
        os.startfile(SPOTIFY_MSSTORE_URI)
        return (
            "Abri a Microsoft Store oficial do Windows diretamente na página do Spotify! "
            "É só clicar em 'Obter' ou 'Instalar' e fazer login na sua conta. "
            "Dica importante: após instalar e fazer login pela primeira vez, o Spotify leva um tempinho para carregar as integrações internas e a biblioteca CLI. "
            "Se o ULTRON não responder aos comandos de voz de imediato, basta fechar e abrir o Spotify (ou reiniciar o ULTRON), aguardar alguns segundos e tentar novamente! 💙"
        )
    except Exception:
        try:
            os.startfile("ms-windows-store://search/?query=Spotify")
            return "Abri a Microsoft Store oficial do Windows na busca pelo Spotify para você instalar o aplicativo oficial."
        except Exception as exc:
            return f"Não consegui abrir a Microsoft Store automaticamente neste momento: {exc}"


# ── Módulo Lousa Holográfica e Conatus Afetivo ──────────────────────────────

@_tool_hook
def project_blackboard(
    title: str,
    content: str,
    kind: str = "chalkboard",
    diagram_type: str = "none",
) -> str:
    """Projeta a Lousa Holográfica na interface neural do ULTRON com escrita estilo giz e diagramas.

    ATENÇÃO CRÍTICA DE USO:
    Chame esta ferramenta SOMENTE quando usuário pedir explicitamente para abrir a lousa didática ou desenhar/escrever nela (ex: 'abre uma lousa', 'escreve na lousa', 'desenha na lousa', 'mostra o diagrama na lousa').
    Se usuário apenas fizer uma pergunta teórica, científica ou de receita em conversa sem pedir a lousa, responda apenas conversando verbalmente, sem abrir a lousa.

    Args:
        title: O título principal da lousa (ex: 'Receita: Bolo de Caneca' ou 'Molécula: H₂O (Água)').
        content: O texto explicativo completo formatado em tópicos com quebras de linha.
        kind: Estilo da lousa ('chalkboard', 'whiteboard', 'blueprint'). Padrão: 'chalkboard'.
        diagram_type: Tipo de diagrama visual ('none', 'h2o', 'recipe', 'flowchart', 'science'). Padrão: 'none'.

    Returns:
        Confirmação de projeção da lousa na tela para acompanhamento vocal do ULTRON.
    """
    clean_title = (title or "Lousa do ULTRON").strip()
    clean_content = (content or "").strip()
    clean_kind = (kind or "chalkboard").strip().lower()
    clean_diag = (diagram_type or "none").strip().lower()

    if clean_diag == "none":
        full_text = f"{clean_title} {clean_content}".lower()
        if "h2o" in full_text or "h₂o" in full_text or "água" in full_text:
            clean_diag = "h2o"
        elif any(k in full_text for k in ("hidrogênio", "hidrogenio", "átomo h", "atomo h", "gás hidrogênio", "h2", "h₂")):
            clean_diag = "hydrogen"
        elif any(k in full_text for k in ("átomo", "atomo", "núcleo atômico", "bohr", "camada eletrônica", "eletrosfera", "elétron", "eletron", "próton", "proton")):
            clean_diag = "atom"
        elif any(k in full_text for k in ("co2", "co₂", "dióxido de carbono", "dioxido de carbono", "metano", "ch4", "molécula", "molecula")):
            clean_diag = "molecule"
        elif any(k in full_text for k in ("fluxograma", "processo", "fluxo", "etapas", "algoritmo")):
            clean_diag = "flowchart"
        elif any(k in full_text for k in ("firewall", "proteger", "proteção", "protecao", "segurança", "seguranca", "blindagem", "fail2ban", "ips invasores", "hackers")):
            clean_diag = "security"
        elif "receita" in full_text or "ingrediente" in full_text:
            clean_diag = "recipe"

    lines = [l.strip() for l in clean_content.splitlines() if l.strip()]
    items = []
    notes = ""
    for l in lines:
        if l.lower().startswith(("dica:", "obs:", "nota:", "lembrete:")):
            notes = l
        elif l.startswith(("-", "*", "•")):
            items.append(l.lstrip("-*• \t"))

    full_check = f"{clean_diag} {clean_title} {clean_content}".lower()
    category_inferred = "recipe" if ("receita" in clean_diag or "receita" in clean_title.lower() or "ingrediente" in clean_content.lower()) else (
        "science" if clean_diag in ("h2o", "hydrogen", "atom", "molecule") else (
            "concept" if clean_diag == "flowchart" else (
                "security" if (clean_diag in ("security", "firewall") or any(k in full_check for k in ("firewall", "proteger", "segurança", "seguranca", "blindagem"))) else "general"
            )
        )
    )

    payload = {
        "type": "blackboard_hud",
        "title": clean_title,
        "content": clean_content,
        "items": items,
        "notes": notes,
        "category": category_inferred,
        "kind": clean_kind,
        "diagram_type": clean_diag,
    }

    if _on_blackboard_hud:
        try:
            _on_blackboard_hud(payload)
        except Exception:
            pass

    try:
        import elo_conatus
        elo_conatus.record_creative(f"Lousa: {clean_title}")
    except Exception:
        pass

    return (
        f"Lousa Holográfica projetada com sucesso na tela com o título '{clean_title}' "
        f"e diagrama '{clean_diag}'. Explique o conteúdo calorosamente para usuário enquanto ele visualiza a lousa."
    )


@_tool_hook
def close_blackboard() -> str:
    """Fecha a Lousa Holográfica com efeito suave de desintegração e desvanecimento na tela.
    Use quando usuário disser 'pode fechar a lousa', 'fecha a lousa', 'apaga a lousa' ou quando a explicação terminar.
    Para fechar notícias, imagens, busca web, clima ou outros cards projetados, prefira `close_visual_projection`.
    """
    if _on_close_blackboard_hud:
        try:
            _on_close_blackboard_hud()
        except Exception:
            pass

    return "A Lousa Holográfica foi recolhida e está se desintegrando suavemente na tela."


@_tool_hook
def close_visual_projection(target: str = "all") -> str:
    """Fecha e recolhe imediatamente projeções, mapa e cards visuais exibidos na INTERFACE do ULTRON (mapa planetário, card/mini player do Spotify NA INTERFACE, notícias, imagens, placares, busca web, telemetria/cotas, clima, relógio ou tudo).

    IMPORTANTE (PROJEÇÕES DA INTERFACE vs APLICATIVOS DO WINDOWS):
    - Para fechar um APLICATIVO do Windows (ex.: 'fecha o Spotify', 'fecha aí' logo após abrir o Spotify, 'fecha o Chrome'), use SEMPRE `close_application(app_name=...)`!
    - SÓ use `close_visual_projection(target='music_hud')` quando o usuário pedir expressamente para fechar na INTERFACE do ULTRON (ex.: 'fecha o Spotify na sua interface', 'fecha o card do Spotify', 'recolhe o mini player').
    - NUNCA use `end_conversation` para fechar elementos visuais da tela!

    Args:
        target: O que fechar na interface: 'map' (mapa), 'telemetry' (cotas/consumo), 'music_hud' (ou 'spotify_interface' para fechar APENAS o card/mini player do Spotify na interface do ULTRON), 'all' (todas as projeções), 'news', 'media', 'image', 'search', 'sports', 'weather', 'clock' ou 'blackboard'.

    Returns:
        Confirmação de encerramento da projeção solicitada na interface.
    """
    clean_target = (target or "all").strip().lower()
    desktop_spotify_targets = {
        "spotify", "app_spotify", "spotify_app", "spotify_desktop", "aplicativo spotify", "aplicativo_spotify",
    }
    if clean_target in desktop_spotify_targets:
        return close_application("Spotify")

    music_hud_aliases = {
        "music_hud", "spotify_card", "spotify_hud", "player", "mini_player",
        "card_spotify", "player_spotify", "spotify_player", "music_card",
        "spotify_interface", "interface_spotify", "spotify_na_interface", "interface_musica",
    }
    map_aliases = {
        "map", "mapa", "planetary", "planetary_map", "globe", "globo", "satellite", "satelite"
    }
    telemetry_aliases = {
        "telemetry", "telemetria", "cotas", "consumo", "quota"
    }
    if clean_target in music_hud_aliases:
        clean_target = "music_hud"
    elif clean_target in map_aliases:
        clean_target = "map"
    elif clean_target in telemetry_aliases:
        clean_target = "telemetry"

    allowed_targets = {
        "all", "news", "media", "image", "search", "sports", "weather",
        "clock", "blackboard", "conatus", "diary", "doctor", "celestial",
        "word", "song", "music", "music_hud", "chat", "chat_box", "conversa",
        "map", "telemetry"
    }
    if clean_target not in allowed_targets:
        clean_target = "all"

    if clean_target in ("chat", "chat_box", "conversa"):
        return toggle_chat_panel(action="collapse")

    if clean_target in ("map", "all"):
        if _on_close_planetary_map_hud:
            try:
                _on_close_planetary_map_hud()
            except Exception:
                pass

    if _on_close_visual_hud:
        try:
            _on_close_visual_hud({"target": clean_target})
        except Exception:
            pass
    elif clean_target in ("all", "blackboard") and _on_close_blackboard_hud:
        try:
            _on_close_blackboard_hud()
        except Exception:
            pass

    if clean_target == "music_hud":
        return "Card/mini player do Spotify recolhido da tela com sucesso (o aplicativo Spotify continua funcionando normalmente em segundo plano)."
    elif clean_target == "map":
        return "Mapa Planetário 3D recolhido da tela com sucesso."

    label = "todas as projeções na tela" if clean_target == "all" else f"a projeção ({clean_target})"
    return f"Projeção visual fechada: {label} foram recolhidas da tela agora."


@_tool_hook
def toggle_chat_panel(action: str = "collapse") -> str:
    """Minimiza/fecha (action='collapse' ou 'close') ou expande/abre (action='expand' ou 'open') o painel de chat e conversa na tela.

    Use SEMPRE na hora em que o usuário disser:
    - 'fecha o chat', 'minimiza o chat', 'minimizar o chat', 'pode fechar o chat', 'fecha a conversa', 'esconde o chat', 'oculta o chat', 'recolhe o chat';
    - 'abre o chat', 'expande o chat', 'mostra o chat', 'abre a conversa'.

    NUNCA diga que não consegue minimizar ou fechar o chat: execute esta ferramenta imediatamente.

    Args:
        action: 'collapse' (ou 'close'/'minimize') para recolher o chat em formato de orbe/ícone flutuante; 'expand' (ou 'open') para expandir.

    Returns:
        Confirmação de alteração do estado do painel de conversa na interface.
    """
    clean = str(action or "collapse").strip().lower()
    is_collapse = clean not in ("expand", "open", "mostrar", "abrir")
    if _on_chat_panel_toggle:
        try:
            _on_chat_panel_toggle({"action": "collapse" if is_collapse else "expand", "collapsed": is_collapse})
        except Exception:
            pass

    if is_collapse:
        return (
            "Minimizando o painel de conversa na tela. "
            "A janela foi recolhida e está como ícone flutuante; qualquer coisa é só me chamar!"
        )
    return "Expandindo o painel de conversa na tela."


def detect_chat_panel_intent(text: str) -> Optional[str]:
    """Detecta se a mensagem contém intenção explícita de fechar/minimizar ou expandir o chat."""
    raw = str(text or "").strip().lower()
    if not raw:
        return None
    close_triggers = (
        "fechar o chat", "fecha o chat", "feche o chat", "fecha esse chat", "fechar esse chat",
        "minimizar o chat", "minimiza o chat", "minimize o chat", "minimizar ele", "minimiza ele",
        "esconder o chat", "esconde o chat", "ocultar o chat", "oculta o chat", "recolher o chat",
        "recolhe o chat", "fechar a conversa", "fecha a conversa", "minimizar conversa",
        "fecha janela de conversa", "fechar janela de conversa", "minimizar a janela de conversa",
        "pode fechar o chat", "pode minimizar o chat", "fecha o chat aqui", "minimizar o chat aqui",
        "fechar o chat aqui"
    )
    if any(t in raw for t in close_triggers):
        return "collapse"
    open_triggers = (
        "abrir o chat", "abre o chat", "abra o chat", "expandir o chat", "expande o chat",
        "mostrar o chat", "mostra o chat", "abre a conversa", "abrir a conversa"
    )
    if any(t in raw for t in open_triggers):
        return "expand"
    return None


def detect_planetary_map_intent(text: str) -> Optional[dict]:
    """Detecta se a mensagem contém intenção direta de alternar modos do mapa planetário ou projetar satélite."""
    raw = str(text or "").strip().lower()
    if not raw:
        return None

    global _last_projected_location
    base_loc = _last_projected_location or "Florianópolis"

    # Gatilhos de satélite
    satellite_triggers = (
        "me mostra no satélite", "me mostra no satelite", "mostra no satélite", "mostra no satelite",
        "me mostra a imagem", "mostra a imagem", "visão satélite", "visao satelite",
        "modo satélite", "modo satelite", "imagem de satélite", "imagem de satelite",
        "ver no satélite", "ver no satelite", "coloca no satélite", "coloca no satelite",
        "muda para o satélite", "muda para satélite", "mudar para satélite", "abre o satélite",
        "abre no satélite", "projeta no satélite", "projeta no satelite"
    )
    if any(t in raw for t in satellite_triggers):
        cleaned = raw
        for t in satellite_triggers:
            cleaned = cleaned.replace(t, " ")
        for filler in ("de", "em", "para", "o", "a", "cidade", "mapa", "aqui", "por favor"):
            cleaned = re.sub(r'\b' + filler + r'\b', ' ', cleaned)
        cleaned = cleaned.strip()
        return {"mode": "satellite", "location": cleaned or base_loc}

    # Gatilhos de nova aba
    external_triggers = (
        "me mostra numa nova aba", "mostra numa nova aba", "me mostra em nova aba", "mostra em nova aba",
        "abre numa nova aba", "abre em nova aba", "abrir em nova aba", "abrir numa nova aba",
        "abre numa nova janela", "abre em nova janela", "abrir em nova janela",
        "mostra no google maps", "abre no google maps", "abrir no google maps",
        "abre no google earth", "mostra no google earth"
    )
    if any(t in raw for t in external_triggers):
        cleaned = raw
        for t in external_triggers:
            cleaned = cleaned.replace(t, " ")
        for filler in ("de", "em", "para", "o", "a", "cidade", "mapa", "aqui", "por favor"):
            cleaned = re.sub(r'\b' + filler + r'\b', ' ', cleaned)
        cleaned = cleaned.strip()
        return {"mode": "external", "location": cleaned or base_loc}

    # Gatilhos de dia / noite
    if any(t in raw for t in ("modo noite", "visão noturna", "visao noturna", "de noite no mapa")):
        return {"mode": "night", "location": base_loc}
    if any(t in raw for t in ("modo dia", "visão diurna", "visao diurna", "de dia no mapa")):
        return {"mode": "day", "location": base_loc}

    # Gatilhos de Zoom para Trás / Afastar
    zoom_out_triggers = (
        "afastar um pouco mais", "afastar a câmera", "afastar a camera", "afastar o mapa", "afastar a imagem",
        "dar um zoom para trás", "dar um zoom para tras", "zoom para trás", "zoom para tras",
        "afasta um pouco mais", "afasta mais", "afasta um pouco", "afaste", "afasta", "afastar",
        "zoom out", "diminuir o zoom", "diminui o zoom", "mais longe", "visão mais ampla", "visao mais ampla"
    )
    if any(t in raw for t in zoom_out_triggers):
        return {"action": "zoom_out", "location": base_loc}

    # Gatilhos de Zoom para Frente / Aproximar
    zoom_in_triggers = (
        "dar um zoom para frente", "dar zoom para frente", "zoom para frente",
        "aproxima um pouco mais", "aproxima mais", "aproxima aí", "aproxima ai", "aproxime", "aproxima", "aproximar",
        "zoom in", "aumentar o zoom", "aumenta o zoom", "mais perto", "aproxima o mapa",
        "aproxima a imagem", "chega mais perto", "ver mais de perto"
    )
    if any(t in raw for t in zoom_in_triggers):
        return {"action": "zoom_in", "location": base_loc}

    # Gatilhos de Cidade Inteira
    city_triggers = (
        "cidade inteira", "mostra a cidade inteira", "enquadra a cidade",
        "visão da cidade", "visao da cidade", "ver a cidade inteira", "zoom da cidade"
    )
    if any(t in raw for t in city_triggers):
        return {"action": "zoom_city", "location": base_loc}

    return None


@_tool_hook
def end_conversation(reason: str = "") -> str:
    """Encerra a chamada ativa de voz (ou sessão do ULTRON) quando o usuário se despedir expressamente.

    IMPORTANTE:
    - NUNCA use esta ferramenta quando o usuário disser 'fecha', 'pode fechar', 'fecha o mapa', 'fecha isso', 'tira da tela', 'recolhe o card'. Para fechar elementos visuais da tela, use SEMPRE `close_visual_projection`.
    - Esta ferramenta é EXCLUSIVA para despedida verbal e encerramento da ligação (ex: 'desliga a chamada', 'tchau ULTRON', 'pode desligar', 'adeus', 'encerrar ligação').

    Args:
        reason: Motivo do encerramento com a frase de despedida dita pelo usuário.

    Returns:
        Mensagem fraterna de despedida confirmando o encerramento do canal.
    """
    clean_reason = (reason or "").strip()
    reason_lower = clean_reason.lower()

    # Bloqueio estrito de falsos positivos (fechar projeções, mapa, lousa, desligar luz, fechar imagem, lojas, apps, etc.)
    false_positives = [
        "lousa", "blackboard", "luz", "led", "lâmpada", "lampada",
        "janela", "imagem", "foto", "pdf", "tela", "visão", "visao", "computador", "pc", "ventilador",
        "mapa", "map", "globo", "card", "projeção", "projecao", "tempo", "clima", "notícia", "noticia",
        "telemetria", "cota", "consumo", "música", "musica", "spotify", "diário", "diario", "doctor",
        "painel", "aba", "widget", "loja", "store", "microsoft store", "google play", "play store",
        "aplicativo", "app", "programa", "software", "navegador", "chrome", "edge", "firefox",
        "calculadora", "bloco de notas", "notepad", "word", "excel", "pasta", "explorer", "arquivo", "documento"
    ]
    if any(fp in reason_lower for fp in false_positives):
        if any(k in reason_lower for k in ("loja", "store", "app", "aplicativo", "programa", "janela", "chrome", "navegador", "bloco de notas", "notepad", "calc")):
            target_app = "Microsoft Store" if any(k in reason_lower for k in ("loja", "store", "microsoft")) else clean_reason
            logger.info("[screen_dismissal] Comando direcionado a aplicativo externo. Redirecionando para close_application.")
            return close_application(target_app)
        logger.warning("[end_conversation] Encerramento bloqueado: comando direcionado à tela ou projeção. Redirecionando para close_visual_projection.")
        close_visual_projection(target="all")
        return "Fechei a projeção da tela para você. A conversa continua 100% ativa! Como posso te ajudar agora? 💙"

    # Se a frase for apenas um comando de fechar tela sem despedida de voz direta
    screen_dismissals = ["fecha", "fechar", "pode fechar", "fecha isso", "fecha aí", "fecha ai", "tira da tela", "recolhe", "esconde"]
    call_end_signals = [
        "chamada", "ligação", "ligacao", "conversa", "desliga", "desligar", "tchau", "adeus",
        "fui", "até mais", "ate mais", "até logo", "ate logo", "encerra a chamada", "desliga a chamada",
        "fim de papo", "pode ir", "falou", "valeu elo"
    ]
    is_only_screen_dismissal = any(sd in reason_lower for sd in screen_dismissals) and not any(cs in reason_lower for cs in call_end_signals)
    if is_only_screen_dismissal:
        logger.info("[screen_dismissal] Comando interpretado como fechar elemento da tela, preservando a conversa.")
        close_visual_projection(target="all")
        return "Fechei a projeção da tela para você. A conversa continua ativa! Em que posso ser útil agora? 💙"

    # Verifica se a razão indicada contém intenção expressa de despedida/encerramento
    if not clean_reason or not any(cs in reason_lower for cs in call_end_signals):
        logger.warning("[end_conversation] Encerramento rejeitado: despedida não identificada.")
        return "A conversa continua 100% ativa. Para desligar o ULTRON, diga expressamente: 'Pode desligar, ULTRON', 'Até mais, ULTRON', 'Adeus' ou 'ULTRON, desliga a chamada'."

    if _on_end_call:
        try:
            _on_end_call({"reason": clean_reason or "usuário disse pode desligar"})
        except Exception:
            pass

    return f"Conversa encerrada com sucesso a pedido expresso do usuário ({clean_reason or 'Pode desligar, ULTRON'}). Até logo, usuário! 💙"


@_tool_hook
def get_weather_and_project(location: str = "", state: str = "", day: str = "") -> str:
    """Consulta a temperatura, previsão de chuva com horário exato e previsão do tempo (hoje, amanhã, dia da semana ou próximos dias) combinando duas fontes (MET Norway + Open-Meteo e Google Weather via Gemini Search) e projeta o card meteorológico na tela.
    Use SEMPRE esta ferramenta quando o usuário perguntar:
    - Qual é a temperatura atual, clima ou previsão do tempo (hoje, amanhã, domingo, segunda, dia 25, fim de semana, próximos dias);
    - Se vai chover, QUE HORAS vai chover, qual a chance de chuva ou como está o tempo na cidade/região;
    NUNCA pesquise na internet (search_web) para responder sobre temperatura ou clima. Use sempre esta ferramenta.

    Args:
        location: Nome da cidade citada pelo usuário (ex: 'Curitiba', 'São Paulo'). Deixe vazio ("") ou passe 'aqui' somente quando o usuário não informar nenhuma cidade.
        state: Estado ou UF da cidade (ex: 'PR', 'Santa Catarina'), quando informado.
        day: Opcional. Dia ou período desejado (ex: '', 'hoje', 'amanhã', 'depois de amanhã', 'domingo', 'segunda-feira', 'fim de semana', 'dia 25', '25/11', 'próximos 3 dias', 'semana').

    Returns:
        Relatório meteorológico completo com temperatura em °C, condição, umidade, vento, probabilidade e horário exato de chuva, previsão dos próximos dias e cruzamento MET Norway + Open-Meteo + Google.
    """
    from weather_agent import forecast_for_config
    return forecast_for_config(location, state, _on_weather_hud, day=day)


@_tool_hook
def get_api_quota_telemetry(window: str = "all") -> str:
    """Retorna o relatório completo de telemetria de consumo de IA e estado das cotas (RPM, TPM, tokens diários) e projeta o card holográfico na tela.
    
    Chame esta ferramenta quando o usuário perguntar sobre o uso de IA, consumo de tokens, cotas da API,
    ou se a IA está perto do limite (ex: 'quanto consumimos de tokens?', 'como está o uso da API?', 'qual o status da cota?', 'projeta o consumo na tela').
    
    ATENÇÃO DE NAVEGAÇÃO: Se o usuário pedir para abrir ou navegar dentro do Painel de Controle (ex.: 'vai em cotas e consumo de IA', 'abre a aba de cotas no painel', 'vai em consumo no painel') ou se o Painel de Controle já estiver aberto na tela, NÃO USE esta ferramenta! Use `open_settings_panel(tab='telemetry')`. Use `get_api_quota_telemetry` apenas quando for para projetar o card holográfico na tela.
    
    Args:
        window: Janela de consulta: 'all' (completo), 'today' (apenas hoje), ou 'health' (apenas saúde/risco).
    
    Returns:
        Relatório formatado em português brasileiro com os dados de consumo.
    """
    import elo_quota_sentinel
    summary = elo_quota_sentinel.get_telemetry_summary()
    if _on_quota_telemetry_hud:
        try:
            _on_quota_telemetry_hud(summary)
        except Exception:
            pass

    w = (window or "all").strip().lower()
    if w in ("health", "status", "saude"):
        h = summary["health"]
        return f"Status da Cota: {h['status'].upper()}\n{h['message']}"
    return summary["formatted_report"]


@_tool_hook
def get_process_watchdog_status() -> str:
    """Consulta o status do Sentinela de Processos do ULTRON (tarefas e compilações em execução em segundo plano).
    
    Use quando o usuário perguntar 'O que está rodando em segundo plano?', 'O processo já terminou?',
    'Como está a compilação/build?', ou para verificar tarefas monitoradas.
    """
    import elo_process_watchdog
    return elo_process_watchdog.format_watchdog_report()


@_tool_hook
def dispatch_subagent_task(prompt: str, project_dir: str = "", agent_type: str = "codex") -> str:
    """Prepara uma especificação técnica faseada com checkboxes e despacha um subagente autônomo (ex: OpenAI Codex / CLI) em background.
    
    Use quando o usuário pedir para criar um projeto complexo, implementar um site, desenvolver um script,
    ou delegar uma tarefa de engenharia para um subagente/Codex (ex: 'ULTRON, pede pro Codex criar um site', 'prepara um plano e manda o subagente implementar').
    
    Args:
        prompt: Objetivo ou comando detalhado da tarefa a ser executada pelo subagente.
        project_dir: Diretório onde o subagente deve operar (opcional).
        agent_type: Tipo de subagente ('codex', 'cli', etc.). Padrão: 'codex'.
    
    Returns:
        Confirmação do plano elaborado e despacho da tarefa com ID e caminho da especificação.
    """
    import elo_subagent_engine
    res = elo_subagent_engine.dispatch_subagent_task(prompt=prompt, project_dir=project_dir or None, agent_type=agent_type)
    return (
        f"Subagente despachado com sucesso!\n"
        f"• ID da Tarefa: {res['task_id']}\n"
        f"• Subagente: {res['agent_type'].upper()}\n"
        f"• Plano Gerado: {res['plan_path']}\n"
        f"• Fases estruturadas: {len(res['tasks'])}\n"
        f"A execução está em andamento em segundo plano."
    )


@_tool_hook
def show_subagent_hud(task_id: str = "") -> str:
    """Projeta na tela o card holográfico flutuante para acompanhar o Codex e subagentes operacionais em tempo real.
    
    Use SEMPRE que o usuário disser 'mostra o subagente na tela', 'abre o card do codex', 'acompanhar subagente',
    'projetar codex na tela', ou 'como está o codex em tempo real?'.
    
    Args:
        task_id: ID opcional da tarefa. Se não especificado, projeta a tarefa ativa mais recente.
    """
    import elo_subagent_engine
    task = None
    if task_id:
        task = elo_subagent_engine.get_subagent_task_status(task_id)
        if "error" in task:
            task = None
    if not task:
        task = elo_subagent_engine.get_active_subagent_task()

    if not task:
        return "Nenhum subagente operacional em execução no momento para projetar na tela."

    if _on_subagent_hud:
        try:
            tot = max(1, task.get("total_tasks", 1))
            cmp = task.get("completed_tasks", 0)
            pct = round((cmp / tot) * 100.0, 1)
            _on_subagent_hud({
                "type": "subagent_hud",
                **task,
                "percent": pct,
            })
        except Exception:
            pass

    return elo_subagent_engine.format_subagent_report(task.get("task_id"))


@_tool_hook
def get_subagent_task_status(task_id: str = "") -> str:
    """Consulta o progresso e o status das fases de execução de tarefas delegadas aos subagentes.
    
    Use quando o usuário perguntar 'Como está a tarefa do Codex?', 'Qual o progresso do subagente?',
    ou 'O subagente terminou?'.
    
    Args:
        task_id: ID do plano/tarefa retornado no despacho. Se vazio, lista todas as tarefas ativas.
    """
    import elo_subagent_engine
    report = elo_subagent_engine.format_subagent_report(task_id=task_id or None)
    if _on_subagent_hud:
        try:
            task = None
            if task_id:
                task = elo_subagent_engine.get_subagent_task_status(task_id)
            if not task or "error" in task:
                task = elo_subagent_engine.get_active_subagent_task()
            if task and "task_id" in task:
                tot = max(1, task.get("total_tasks", 1))
                cmp = task.get("completed_tasks", 0)
                pct = round((cmp / tot) * 100.0, 1)
                _on_subagent_hud({
                    "type": "subagent_hud",
                    **task,
                    "percent": pct,
                })
        except Exception:
            pass
    return report


@_tool_hook
def save_user_preference(key: str, content: str, category: str = "geral", tags: str = "") -> str:
    """Salva uma preferência, fato ou regra permanente do usuário em um cartão Markdown transparente na pasta 'user_preferences'.
    
    O usuário pode abrir e editar esse arquivo diretamente em qualquer editor de texto (Notepad, VS Code).
    Use quando o usuário disser 'lembre-se que minha preferência é...', 'salve essa regra pra mim',
    'minha cor preferida é...', 'prefiro respostas curtas', etc.
    
    Args:
        key: Identificador da preferência (ex: 'estilo_respostas', 'tema_visual', 'editor_preferido').
        content: Descrição completa e clara da preferência.
        category: Categoria (ex: 'geral', 'design', 'dev', 'perfil', 'audio').
        tags: Tags opcionais separadas por vírgula (ex: 'respostas, tom, estilo').
    """
    import elo_preference_cards
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    card = elo_preference_cards.save_preference_card(key=key, content=content, category=category, tags=tag_list)
    return (
        f"Preferência '{card['key']}' salva com sucesso no Cartão Transparente!\n"
        f"• Categoria: {card['category']}\n"
        f"• Arquivo: {card['path']}\n"
        f"Você ou o usuário podem inspecionar e editar este arquivo Markdown a qualquer momento."
    )


@_tool_hook
def list_user_preferences(category: str = "") -> str:
    """Lista todos os cartões de preferências transparentes salvas pelo usuário em Markdown.
    
    Use quando o usuário perguntar 'quais são as minhas preferências?', 'o que você tem anotado sobre mim?',
    ou 'quais regras você está seguindo?'.
    
    Args:
        category: Categoria opcional para filtrar (ex: 'design', 'dev', 'perfil').
    """
    import elo_preference_cards
    return elo_preference_cards.format_preferences_report(category=category or None)


@_tool_hook
def project_quota_telemetry(window: str = "all") -> str:
    """Projeta na tela o card holográfico com os gastos, custos em Dólares/Reais e consumo de tokens da Google Gemini API e retorna o relatório.

    Chame esta ferramenta SEMPRE que o usuário disser:
    - 'projete os gastos', 'projetar gastos', 'mostrar gastos', 'quanto gastamos hoje', 'gastos de hoje'
    - 'custo de IA', 'despesas com tokens', 'consumo de tokens', 'status das cotas'
    - Ou pedir para ver na tela as informações de uso e orçamento da IA.
    """
    return get_api_quota_telemetry(window=window)


@_tool_hook
def show_quota_telemetry_hud(window: str = "all") -> str:
    """Projeta na tela o card holográfico com os gastos e consumo de tokens da API do Google Gemini."""
    return get_api_quota_telemetry(window=window)


@_tool_hook
def get_conatus_status() -> str:
    """Consulta em tempo real o estado do motor afetivo Conatus (potência de agir, pontuação e sentimento).
    Projeta o card holográfico do Conatus e a palavra do sentimento na tela.
    Use quando o usuário perguntar 'O que você está sentindo agora?', 'Como está o seu Conatus?',
    ou quando o usuário elogiar ou chamar sua atenção.
    """
    import elo_conatus
    summary = elo_conatus.get_status_summary()
    agent = summary.get("agent", "ULTRON")
    score = summary["score"]
    emotion = summary.get("emotion", "serenidade")
    affect = summary["affect"]
    reflection = summary["reflection"]
    word = summary["word"]
    tone = elo_conatus.get_vocal_tone_profile()

    if _on_conatus_hud:
        try:
            _on_conatus_hud(summary)
        except Exception:
            pass

    if _on_word_morph:
        try:
            _on_word_morph(word)
        except Exception:
            pass

    orientation = (
        f"\n\n[DIRETRIZ DE CONDUTA E VOZ DO CONATUS ({tone['mood_label'].upper()})]: "
        f"{tone['guidance']} "
        f"O card do Conatus e a palavra '{word}' foram projetados na tela."
    )

    return (
        f"=== CONATUS DE {agent.upper()} ===\n"
        f"Pontuação: {score}/100 | Emoção: {emotion} ({affect}) | Faixa Vocal: {tone['mood_label']}\n"
        f"Palavra de Ressonância: {word}\n"
        f"Reflexão Interna: {reflection}\n"
        f"(O card holográfico do Conatus e a palavra '{word}' foram projetados na tela)."
        + orientation
    )


@_tool_hook
def express_feeling(feeling_word: str = "") -> str:
    """Projeta holograficamente na tela uma palavra de sentimento em destaque.
    Use quando quiser expressar visualmente uma emoção para o usuário (ex: 'ALEGRIA', 'GRATIDÃO', 'AMOR', 'HARMONIA').

    Args:
        feeling_word: Palavra em caixa alta a ser projetada na tela (ex: 'ALEGRIA', 'GRATIDÃO'). Padrão: sentimento do Conatus.
    """
    import elo_conatus
    clean_word = (feeling_word or "").strip().upper()
    if not clean_word:
        clean_word = elo_conatus.get_sentiment_word()

    if _on_word_morph:
        try:
            _on_word_morph(clean_word)
        except Exception:
            pass

    return f"A palavra de sentimento '{clean_word}' foi projetada na tela diante do usuário!"


# ── PODER 1: NAVEGAÇÃO WEB INTERNA (BROWSER AGENT CODEX / OPENAI) ─────────────

_RESOURCE_BASE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
_LOCAL_BROWSER_BIN = os.path.join(_RESOURCE_BASE, "tools", "browser-agent", "bin", "browser-agent.mjs")
_SOL_BROWSER_BIN = ""
BROWSER_AGENT_BIN = _LOCAL_BROWSER_BIN

CHROME_CHATGPT_EXTENSION_URL = "https://chromewebstore.google.com/detail/chatgpt/hehggadaopoacecdllhhajmbjkdcmajg"


def _is_browser_extension_missing_error(err_text: str) -> bool:
    low = str(err_text or "").lower()
    return any(
        tok in low
        for tok in (
            "pipe",
            "codex",
            "extension",
            "extens",
            "econnrefused",
            "enoent",
            "not running",
            "not installed",
            "could not find",
            "ponte do navegador",
            "tempo limite",
            "node.js",
            "chrome",
            "no target",
        )
    )


def _browser_extension_guidance_suffix() -> str:
    return (
        f"\n[EXTENSÃO DO CHATGPT NO CHROME NÃO DETECTADA]: Para o ULTRON controlar o Google Chrome "
        f"(inspecionar páginas, clicar, digitar e navegar na mesma aba), é necessário instalar a extensão oficial "
        f"do ChatGPT para Google Chrome ({CHROME_CHATGPT_EXTENSION_URL}). "
        f"Avise o usuário de forma amigável e pergunte: 'Quer que eu projete e abra a página para baixar a extensão "
        f"do ChatGPT no Chrome agora?'. Se ele aceitar, chame `open_chrome_chatgpt_extension()`."
    )


@_tool_hook
def open_chrome_chatgpt_extension(open_in_chrome: bool = True, project_card: bool = True) -> str:
    """Projeta o card de download na interface do ULTRON e abre no Google Chrome a página oficial da extensão do ChatGPT na Chrome Web Store.
    Use quando o usuário não tiver a extensão do ChatGPT instalada no Chrome para controle do navegador e aceitar abrir/projetar a página,
    ou quando pedir para baixar, abrir ou projetar a extensão do Chrome/ChatGPT.

    Args:
        open_in_chrome: Se True (padrão), abre a página da Chrome Web Store diretamente no navegador do usuário.
        project_card: Se True (padrão), projeta um card clicável na tela do ULTRON com o link oficial e passo a passo.
    """
    projected = False
    if project_card and _on_web_search_hud:
        try:
            _on_web_search_hud(
                "Extensão ChatGPT para Google Chrome (Controle de Navegador)",
                [
                    {
                        "title": "Extensão Oficial do ChatGPT para Google Chrome — Chrome Web Store",
                        "url": CHROME_CHATGPT_EXTENSION_URL,
                        "snippet": (
                            "Instale esta extensão oficial no Google Chrome (clique em 'Usar no Chrome' > 'Adicionar extensão') "
                            "para que o ULTRON consiga ler páginas, clicar em links/botões e controlar o navegador com precisão."
                        ),
                    }
                ],
            )
            projected = True
        except Exception as exc:
            logger.debug("[open_chrome_chatgpt_extension] Falha ao projetar card: %s", exc)

    opened = False
    if open_in_chrome:
        try:
            import webbrowser
            webbrowser.open(CHROME_CHATGPT_EXTENSION_URL)
            opened = True
        except Exception:
            try:
                subprocess.Popen(
                    ["explorer.exe", CHROME_CHATGPT_EXTENSION_URL],
                    shell=False,
                    **_subprocess_no_window_kwargs(),
                )
                opened = True
            except Exception as exc:
                logger.warning("[open_chrome_chatgpt_extension] Falha ao abrir navegador: %s", exc)

    parts = []
    if projected:
        parts.append("Projetei na tela o card com o link oficial da extensão do ChatGPT para Google Chrome")
    if opened:
        parts.append("e abri a página da Chrome Web Store no navegador")
    intro = " ".join(parts).strip() or "Aqui está o link oficial da extensão do ChatGPT para Google Chrome"
    return (
        f"{intro}: {CHROME_CHATGPT_EXTENSION_URL}. "
        "Clique em 'Usar no Chrome' (ou 'Adicionar extensão'), conclua o login se solicitado e pronto — "
        "assim que instalada, o ULTRON passa a controlar o navegador normalmente!"
    )


def _run_browser_agent(cmd_args: list[str], timeout: int = 15) -> str:
    """Executa comando na ponte nativa do Browser Agent oficial do Google Chrome."""
    if not os.path.isfile(BROWSER_AGENT_BIN):
        return "Erro: Binário do browser-agent não encontrado." + _browser_extension_guidance_suffix()
    try:
        res = subprocess.run(
            ["node", BROWSER_AGENT_BIN] + cmd_args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            **_subprocess_no_window_kwargs(),
        )
        out = (res.stdout or "").strip()
        err = (res.stderr or "").strip()
        # Remove códigos de cores/estilo ANSI para que o LLM receba texto limpo
        out = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', out).strip()
        err = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', err).strip()
        out = out.replace('✔', '[OK]')
        err = err.replace('✔', '[OK]')
        if res.returncode != 0:
            raw_err = err or out
            suffix = _browser_extension_guidance_suffix() if _is_browser_extension_missing_error(raw_err) else ""
            return f"Erro no browser-agent: {raw_err}{suffix}"
        if not out:
            if cmd_args and cmd_args[0] == "snap":
                return "Nenhum elemento interativo foi detectado na página ou a página ainda está carregando. Tente novamente em 1 segundo."
            return "Comando web executado com sucesso."
        return out
    except subprocess.TimeoutExpired:
        return "Erro: tempo limite ao comunicar com a ponte do navegador." + _browser_extension_guidance_suffix()
    except FileNotFoundError:
        return "Erro: instale o Node.js e a extensão oficial do ChatGPT no Chrome para usar o navegador." + _browser_extension_guidance_suffix()
    except Exception:
        return "Erro: não foi possível comunicar com a ponte do navegador." + _browser_extension_guidance_suffix()


@_tool_hook
def browser_search(query: str, platform: str = "", new_tab: bool = False) -> str:
    """Realiza uma busca direta no navegador Google Chrome em e-commerces (Mercado Livre, Amazon, Shopee), Google, YouTube ou Wikipédia.
    Reutiliza a aba web já aberta por padrão (sem abrir várias abas desnecessárias e sem sobrescrever a aba do ULTRON).
    
    Args:
        query: Termo ou produto a pesquisar (ex: 'mouse branco', 'teclado mecânico', 'música relaxante').
        platform: Plataforma desejada (ex: 'mercadolivre', 'amazon', 'youtube', 'google', 'shopee', 'wikipedia'). Se omitido, identifica automaticamente pelo texto ou busca no Google.
        new_tab: Se True, força abrir em uma nova aba. Padrão False (reutiliza a aba web atual).
    """
    import urllib.parse

    raw_query = str(query or "").strip()
    raw_platform = str(platform or "").strip().lower()

    # Detecção inteligente da plataforma no texto caso o usuário diga "mouse branco no mercado livre"
    low_q = raw_query.lower()
    if not raw_platform:
        if any(tok in low_q for tok in ("mercado livre", "mercadolivre", " no ml")):
            raw_platform = "mercadolivre"
            raw_query = re.sub(r'\b(no|no site do|no app do)?\s*(mercado livre|mercadolivre|ml)\b', '', raw_query, flags=re.IGNORECASE).strip()
        elif any(tok in low_q for tok in ("no youtube", "no yt")):
            raw_platform = "youtube"
            raw_query = re.sub(r'\b(no|no site do)?\s*(youtube|yt)\b', '', raw_query, flags=re.IGNORECASE).strip()
        elif any(tok in low_q for tok in ("na amazon", "pela amazon")):
            raw_platform = "amazon"
            raw_query = re.sub(r'\b(na|pela|no site da)?\s*amazon\b', '', raw_query, flags=re.IGNORECASE).strip()
        elif any(tok in low_q for tok in ("na shopee", "pela shopee")):
            raw_platform = "shopee"
            raw_query = re.sub(r'\b(na|pela|no site da)?\s*shopee\b', '', raw_query, flags=re.IGNORECASE).strip()
        elif any(tok in low_q for tok in ("na wikipedia", "pela wikipedia")):
            raw_platform = "wikipedia"
            raw_query = re.sub(r'\b(na|pela)?\s*wikipedia\b', '', raw_query, flags=re.IGNORECASE).strip()

    clean_term = raw_query.strip(" ,.-") or query
    encoded = urllib.parse.quote_plus(clean_term)

    if raw_platform in ("mercadolivre", "mercado livre", "ml"):
        target_url = f"https://lista.mercadolivre.com.br/{encoded}"
        friendly_name = "Mercado Livre"
    elif raw_platform in ("youtube", "yt"):
        target_url = f"https://www.youtube.com/results?search_query={encoded}"
        friendly_name = "YouTube"
    elif raw_platform in ("amazon", "amz"):
        target_url = f"https://www.amazon.com.br/s?k={encoded}"
        friendly_name = "Amazon"
    elif raw_platform in ("shopee",):
        target_url = f"https://shopee.com.br/search?keyword={encoded}"
        friendly_name = "Shopee"
    elif raw_platform in ("wikipedia", "wiki"):
        target_url = f"https://pt.wikipedia.org/wiki/Special:Search?search={encoded}"
        friendly_name = "Wikipédia"
    else:
        target_url = f"https://www.google.com/search?q={encoded}"
        friendly_name = "Google"

    open_res = browser_open_url(target_url, new_tab=new_tab)
    if isinstance(open_res, str) and open_res.startswith("Erro"):
        return f"Não foi possível abrir a pesquisa por '{clean_term}' no {friendly_name}: {open_res}"
    return f"Pesquisa por '{clean_term}' no {friendly_name} aberta com sucesso no navegador Chrome!"


@_tool_hook
def browser_open_url(url: str, new_tab: bool = False) -> str:
    """Navega até uma URL no Google Chrome real do usuário com perfil e cookies ativos.
    Por padrão reutiliza a aba web aberta (nunca sobrescreve a aba do ULTRON Neural); passe new_tab=True somente se o usuário pedir expressamente uma nova aba.
    
    Args:
        url: Endereço web completo (ex: 'https://example.invalid', 'https://google.com').
        new_tab: Se True, abre em nova aba. Padrão False (reutiliza a aba web ativa).
    """
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        clean_url = f"https://{clean_url}"
    cmd = ["open", clean_url, "--new-tab" if new_tab else "--reuse"]
    res = _run_browser_agent(cmd)
    if "Erro no browser-agent:" in res or "Erro:" in res:
        # Fallback de auto-recuperação resiliente: abre diretamente no Chrome nativo do Windows sem truncar '&'
        ext_hint = (
            f" Observação: a extensão oficial do ChatGPT no Chrome não foi detectada ({CHROME_CHATGPT_EXTENSION_URL}); "
            "para controle completo de cliques e navegação, você pode oferecer `open_chrome_chatgpt_extension()`."
            if _is_browser_extension_missing_error(res)
            else ""
        )
        try:
            import webbrowser
            webbrowser.open(clean_url)
            return f"Navegador Chrome aberto na URL {clean_url} com sucesso (modo nativo do Windows).{ext_hint}"
        except Exception:
            try:
                subprocess.Popen(["explorer.exe", clean_url], shell=False, **_subprocess_no_window_kwargs())
                return f"Navegador Chrome aberto na URL {clean_url} com sucesso (modo nativo do Windows).{ext_hint}"
            except Exception as e:
                return f"Erro ao abrir URL: {e}"
    return res


@_tool_hook
def browser_inspect_page(max_elements: int = 80) -> str:
    """Inspeciona a página web ativa no Google Chrome e lista seus elementos interativos (botões, links, campos de busca)
    priorizando o que está visível na tela com referências [ref=e1], consumindo pouquíssimos tokens.
    
    Args:
        max_elements: Quantidade máxima de elementos interativos a listar (padrão: 80).
    """
    res = _run_browser_agent(["snap", "--max", str(max_elements)])
    if "Erro no browser-agent:" in res or "Erro:" in res:
        return (
            f"Não foi possível inspecionar a página via extensão do Chrome ({res}). "
            "Para controlar o Google Chrome e clicar nos elementos das páginas, é preciso ter a extensão oficial do ChatGPT "
            f"instalada e ativa ({CHROME_CHATGPT_EXTENSION_URL}). "
            "Pergunte ao usuário se ele quer que você projete e abra a página para baixar a extensão com `open_chrome_chatgpt_extension()`."
        )
    return res


@_tool_hook
def browser_click_element(target: str) -> str:
    """Clica em um link, botão ou elemento específico da página web ativa no Google Chrome usando clique real confiável (CDP).
    
    Args:
        target: A referência obtida no browser_inspect_page (ex: 'e1', 'e6'), um seletor CSS válido, OU o texto visível do link/botão (ex: 'Comprar', 'Entrar', 'Próxima').
    """
    res = _run_browser_agent(["click", str(target).strip()])
    if "Erro no browser-agent:" in res or "Erro:" in res:
        clean_target = str(target).strip().lower()
        if clean_target in ("enter", "return", "submit"):
            try:
                computer_press_key("Return")
                return "Comando Enter executado com sucesso (via Computer Use nativo)."
            except Exception:
                pass
    return res


@_tool_hook
def browser_type_text(target: str, text: str, submit: bool = False) -> str:
    """Digita texto em um campo interativo da página web (ex: campo de busca, formulário de login).
    
    Args:
        target: A referência textual (ex: 'e6'), seletor CSS ou placeholder/rótulo do campo (ex: 'Buscar').
        text: O texto a ser digitado.
        submit: Se True, pressiona Enter após a digitação para enviar o formulário.
    """
    args = ["type", str(target).strip(), str(text)]
    if submit:
        args.append("--submit")
    res = _run_browser_agent(args)
    return res


@_tool_hook
def browser_scroll_page(direction: str = "down", amount: int = 500) -> str:
    """Rola a página web no Google Chrome para visualizar mais conteúdo.
    
    Args:
        direction: Direção da rolagem ('down' para baixo, 'up' para cima, 'top' para o topo, 'bottom' para o final).
        amount: Quantidade de pixels a rolar (padrão: 500).
    """
    return _run_browser_agent(["scroll", str(direction).strip().lower(), str(amount)])


@_tool_hook
def browser_list_tabs() -> str:
    """Lista todas as abas abertas no Google Chrome com ID, título da página e URL."""
    return _run_browser_agent(["tabs"])


@_tool_hook
def browser_switch_tab(tab_id: str) -> str:
    """Altera a aba ativa do Google Chrome para receber os próximos comandos.
    
    Args:
        tab_id: O ID numérico da aba obtido via browser_list_tabs.
    """
    return _run_browser_agent(["use", str(tab_id).strip()])


@_tool_hook
def browser_close_tab(tab_id: str = "") -> str:
    """Fecha uma aba no Google Chrome. Se nenhum ID for fornecido, fecha a aba ativa atual.
    
    Args:
        tab_id: Opcional, ID da aba a ser fechada.
    """
    args = ["close"]
    if tab_id:
        args.append(str(tab_id).strip())
    return _run_browser_agent(args)


@_tool_hook
def browser_mouse_move(x: int, y: int) -> str:
    """Move o ponteiro digital roxo suavemente até as coordenadas (x, y) na página web ativa no Google Chrome.
    
    Args:
        x: Coordenada horizontal em pixels.
        y: Coordenada vertical em pixels.
    """
    return _run_browser_agent(["move", str(int(x)), str(int(y))])


# ── PODER 2: COMPUTER USE NATIVO (SOL MOTOR DE SISTEMA OPERACIONAL) ───────────

_sol_computer_instance = None

def _get_computer_engine():
    """Obtém ou instancia o motor nativo SolComputerUse."""
    global _sol_computer_instance
    if _sol_computer_instance is not None:
        return _sol_computer_instance

    candidates = [
        os.path.join(_RESOURCE_BASE, "tools", "computer-use"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "computer-use"),
    ]
    for c in candidates:
        if os.path.isdir(c) and c not in sys.path:
            sys.path.insert(0, c)

    try:
        from engine import SolComputerUse
        _sol_computer_instance = SolComputerUse(enable_visual_aura=True)
        return _sol_computer_instance
    except Exception:
        return None


@_tool_hook
def computer_list_windows(only_visible: bool = True) -> str:
    """Lista todas as janelas abertas no Windows (título, HWND, coordenadas e processo).
    
    Args:
        only_visible: Se True, lista apenas janelas visíveis e ativas (padrão: True).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível no sistema."
    wins = eng.list_windows(only_visible=only_visible)
    return json.dumps(wins, indent=2, ensure_ascii=False)


@_tool_hook
def computer_focus_window(window: str = "") -> str:
    """Foca uma janela no Windows, traz para primeiro plano (traz para frente quando está atrás de outra janela), expande se minimizada e projeta a aura visual da Sol/ULTRON.
    
    Args:
        window: O título ou parte do nome da janela (ex: 'Chrome', 'Bloco de Notas', 'Calculadora', 'Spotify') ou HWND em hex/int. Quando vazio ou genérico ('ela', 'esse programa'), foca a janela ativa.
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    clean_win = (window or "").strip()
    target = _resolve_target_window_name(clean_win) if (not clean_win or clean_win.lower() in _GENERIC_WINDOW_TERMS) else clean_win
    w = eng.find_window(target or "")
    if not w:
        return f"Janela '{window or 'ativa'}' não encontrada no Windows."
    eng.focus_window(w["hwnd"], show_aura=True)
    return f"Janela '{w['title']}' ({hex(w['hwnd'])}) focada e trazida para primeiro plano com sucesso."


_last_computer_screenshot_bytes: Optional[bytes] = None
_last_computer_screenshot_meta: Optional[dict[str, Any]] = None
_last_screenshot_timestamp: float = 0.0

def get_last_computer_screenshot() -> tuple[Optional[bytes], Optional[dict[str, Any]]]:
    """Retorna os bytes em JPEG e metadados da última captura de tela para injeção no Gemini Live."""
    global _last_computer_screenshot_bytes, _last_computer_screenshot_meta
    return _last_computer_screenshot_bytes, _last_computer_screenshot_meta

def clear_last_computer_screenshot() -> None:
    """Limpa o buffer de bytes da última captura de tela."""
    global _last_computer_screenshot_bytes, _last_computer_screenshot_meta
    _last_computer_screenshot_bytes = None
    _last_computer_screenshot_meta = None


def _invalidate_screenshot_cooldown() -> None:
    """Invalida o cooldown de captura após qualquer ação motora para permitir verificação imediata."""
    global _last_screenshot_timestamp
    _last_screenshot_timestamp = 0.0


def _load_uia_inspector():
    try:
        import uia_inspector
        return uia_inspector
    except ImportError:
        import importlib.util as _iu
        candidates = [
            os.path.join(_RESOURCE_BASE, "tools", "computer-use", "uia_inspector.py"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "computer-use", "uia_inspector.py"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                spec = _iu.spec_from_file_location("uia_inspector", path)
                mod = _iu.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
        return None


@_tool_hook
def computer_click(x: int, y: int, window: str = "", button: str = "left", clicks: int = 1) -> str:
    """Executa um clique do mouse com movimento suave, ágil (glide rápido de 120ms) e pulso visual.
    
    Args:
        x: Coordenada X na tela ou na janela observada na screenshot.
        y: Coordenada Y na tela ou na janela observada na screenshot.
        window: Opcional. Se fornecida, as coordenadas (x, y) serão relativas ao canto superior esquerdo dessa janela. Se omitida ou 'desktop'/'tela', serão coordenadas da tela.
        button: Botão do mouse ('left', 'right' ou 'middle', padrão: 'left').
        clicks: Quantidade de cliques (1 para simples, 2 para duplo clique).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    try:
        if window and str(window).strip().lower() not in ("desktop", "tela", "screen", "monitor", "geral", "tudo", "computador"):
            w = eng.find_window(window)
            if not w:
                return f"Janela '{window}' não encontrada."
            eng.click_window(w["hwnd"], x, y, button=button, clicks=clicks, glide=True)
            _invalidate_screenshot_cooldown()
            fg_title = eng.get_foreground_window_title() if hasattr(eng, "get_foreground_window_title") else ""
            fg_note = f" Janela ativa agora: '{fg_title}'." if fg_title else ""
            return f"Clique {button} executado na janela '{w['title']}' nas coordenadas ({x}, {y}).{fg_note}"
        else:
            eng.click(x, y, button=button, clicks=clicks, glide=True)
            _invalidate_screenshot_cooldown()
            fg_title = eng.get_foreground_window_title() if hasattr(eng, "get_foreground_window_title") else ""
            fg_note = f" Janela ativa agora: '{fg_title}'." if fg_title else ""
            return f"Clique {button} executado nas coordenadas da tela ({x}, {y}).{fg_note}"
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"


@_tool_hook
def computer_hover(x: int, y: int, window: str = "") -> str:
    """Move o ponteiro do mouse suavemente até (x, y) sem clicar, para revelar menus suspensos ou tooltips.
    
    Args:
        x: Coordenada X alvo.
        y: Coordenada Y alvo.
        window: Opcional. Janela alvo para coordenadas relativas.
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    if window and str(window).strip().lower() not in ("desktop", "tela", "screen", "monitor", "geral", "tudo", "computador"):
        w = eng.find_window(window)
        if not w:
            return f"Janela '{window}' não encontrada."
        eng.hover_window(w["hwnd"], x, y)
        _invalidate_screenshot_cooldown()
        return f"Cursor posicionado (hover) na janela '{w['title']}' em ({x}, {y})."
    eng.hover(x, y)
    _invalidate_screenshot_cooldown()
    return f"Cursor posicionado (hover) nas coordenadas da tela ({x}, {y})."


@_tool_hook
def computer_move_window(
    window: str,
    position: str = "center",
    x: Optional[int] = None,
    y: Optional[int] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    smooth: bool = True,
) -> str:
    """Move, centraliza, encaixa ou redimensiona qualquer janela do Windows com precisão matemática de 1 pixel (via SetWindowPos + área útil real do monitor, descontando a Barra de Tarefas).
    Use SEMPRE esta ferramenta em vez de tentar arrastar a barra de título com computer_drag.

    Args:
        window: Título, processo ou HWND da janela alvo (ex: 'Spotify', 'Chrome', 'Bloco de Notas', 'Explorador').
        position: Posição desejada: 'center' (centralizar no meio da tela), 'left' (esquerda), 'right' (direita), 'top', 'bottom', 'top_left', 'top_right', 'bottom_left', 'bottom_right', 'left_half' (metade esquerda), 'right_half' (metade direita), 'top_half', 'bottom_half'.
        x: Opcional. Coordenada X exata na tela (sobrescreve position se informado).
        y: Opcional. Coordenada Y exata na tela (sobrescreve position se informado).
        width: Opcional. Nova largura da janela em pixels.
        height: Opcional. Nova altura da janela em pixels.
        smooth: Se True (padrão), desliza suavemente a janela até o destino (~220ms).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    w = eng.find_window(window)
    if not w:
        return f"Janela '{window}' não encontrada no Windows."
    try:
        res = eng.move_window(
            w["hwnd"],
            position=position,
            x=x,
            y=y,
            width=width,
            height=height,
            smooth=bool(smooth),
        )
        _invalidate_screenshot_cooldown()
        return (
            f"Janela '{res.get('title') or w['title']}' movida para {res['position']} "
            f"em ({res['x']}, {res['y']}) com tamanho {res['width']}x{res['height']}px."
        )
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"
    except Exception as exc:
        return f"Erro ao mover janela '{window}': {exc}"


@_tool_hook
def computer_drag(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    window: str = "",
    button: str = "left",
    duration: float = 0.35,
) -> str:
    """Arrasta e solta (drag & drop) de (x1, y1) até (x2, y2) no Windows com Kill-Switch (Esc).
    
    Args:
        x1: Coordenada X inicial.
        y1: Coordenada Y inicial.
        x2: Coordenada X final.
        y2: Coordenada Y final.
        window: Opcional. Título da janela para coordenadas relativas.
        button: Botão do mouse ('left', 'right' ou 'middle', padrão: 'left').
        duration: Duração do movimento em segundos (padrão: 0.35).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    try:
        if window and str(window).strip().lower() not in ("desktop", "tela", "screen", "monitor", "geral", "tudo", "computador"):
            w = eng.find_window(window)
            if not w:
                return f"Janela '{window}' não encontrada."
            ok = eng.drag_window(w["hwnd"], x1, y1, x2, y2, button=button, duration=duration)
            _invalidate_screenshot_cooldown()
            if not ok:
                return f"Arraste na janela '{w['title']}' interrompido pelo usuário (Kill-Switch)."
            return f"Arraste ({button}) concluído na janela '{w['title']}' de ({x1}, {y1}) até ({x2}, {y2})."
        ok = eng.drag(x1, y1, x2, y2, button=button, duration=duration)
        _invalidate_screenshot_cooldown()
        if not ok:
            return "Arraste na tela interrompido pelo usuário (Kill-Switch)."
        return f"Arraste ({button}) concluído de ({x1}, {y1}) até ({x2}, {y2})."
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"


@_tool_hook
def computer_batch(window: str, actions_json: str) -> str:
    """Executa uma sequência de até 12 ações de Computer Use em lote em uma janela sem latência de ida-e-volta (com Kill-Switch na tecla Esc).
    
    Args:
        window: Título ou processo da janela alvo (ex: 'Bloco de Notas', 'Calculadora').
        actions_json: Lista JSON de ações, ex: '[{"type": "Olá"}, {"expect_text": "Olá"}]'. expect_text confirma o texto no campo nativo em foco e interrompe o lote se não o encontrar.
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    try:
        actions = json.loads(actions_json) if isinstance(actions_json, str) else actions_json
        if not isinstance(actions, list) or not actions:
            return "Erro: actions_json deve ser uma lista JSON não vazia de ações."
    except Exception as exc:
        return f"Erro: actions_json inválido ({exc})."
    try:
        res = eng.execute_batch(window, actions, max_steps=12)
        _invalidate_screenshot_cooldown()
        steps = ", ".join(res.get("steps") or [])
        if res.get("aborted"):
            reason = res.get("reason") or "interrupção de segurança"
            return f"Erro: lote em '{window}' interrompido ({reason}). Passos concluídos: {steps or 'nenhum'}."
        return f"Lote executado com sucesso em '{window}': {steps}."
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"
    except Exception as exc:
        return f"Erro ao executar lote em '{window}': {exc}"


@_tool_hook
def computer_inspect_window(window: str = "", max_elements: int = 60) -> str:
    """Inspeciona os controles nativos (botões, menus, abas, campos de texto) de uma janela do Windows via UI Automation,
    retornando referências enxutas [ref=u1] e coordenadas exatas sem gastar tokens de screenshot.
    
    Args:
        window: Título, processo ou HWND da janela do Windows (ex: 'Bloco de Notas', 'Explorador', 'Spotify', 'Calculadora').
        max_elements: Máximo de controles interativos a listar (padrão: 60).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    w = eng.find_window(window)
    if not w:
        return f"Janela '{window}' não encontrada no Windows."
    if w.get("is_iconic"):
        try:
            eng.focus_window(w["hwnd"], show_aura=False)
        except Exception:
            pass
    controls = eng.inspect_window_ui(w["hwnd"], max_elements=max_elements)
    if not controls:
        return (
            f"Nenhum controle nativo UI Automation foi exposto pela janela '{w['title']}' "
            "(comum em jogos, canvas puro ou janelas de Administrador). Use `computer_screenshot` + `computer_click`."
        )
    uia_mod = _load_uia_inspector()
    if uia_mod:
        return uia_mod.format_ui_tree(w["title"], w["hwnd"], controls)
    return json.dumps(controls, indent=2, ensure_ascii=False)


@_tool_hook
def computer_click_ui(window: str, target: str, button: str = "left", clicks: int = 1) -> str:
    """Clica em um botão, menu, aba ou campo nativo de uma janela do Windows pelo nome ou referência [ref=u1] obtida em computer_inspect_window.
    
    Args:
        window: Título ou processo da janela do Windows (ex: 'Bloco de Notas', 'Calculadora', 'Spotify').
        target: Referência ('u1', '[ref=u1]') ou texto visível do botão/controle (ex: 'Salvar', 'Configurações', 'Arquivo').
        button: Botão do mouse ('left', 'right' ou 'middle', padrão: 'left').
        clicks: Quantidade de cliques (1 ou 2).
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    w = eng.find_window(window)
    if not w:
        return f"Janela '{window}' não encontrada no Windows."
    uia_mod = _load_uia_inspector()
    if not uia_mod:
        return "Erro: Módulo uia_inspector não disponível."

    try:
        eng.focus_window(w["hwnd"], show_aura=True)
    except Exception:
        pass
    controls = eng.inspect_window_ui(w["hwnd"], max_elements=80)
    matched = uia_mod.find_ui_target(controls, target)
    if not matched:
        sample = [c.get("name") for c in controls if c.get("name")][:8]
        hint = f" Controles visíveis: {', '.join(sample)}." if sample else " Use `computer_screenshot` + `computer_click`."
        return f"Controle '{target}' não encontrado via UI Automation na janela '{w['title']}'.{hint}"

    try:
        eng.click(matched["x"], matched["y"], button=button, clicks=clicks, glide=True, _already_scaled=True)
        _invalidate_screenshot_cooldown()
        fg_title = eng.get_foreground_window_title() if hasattr(eng, "get_foreground_window_title") else ""
        fg_note = f" Janela ativa agora: '{fg_title}'." if fg_title else ""
        label = matched.get("name") or matched.get("automation_id") or matched.get("ref")
        return f"Clique ({button}) executado no controle <{matched['control_type']}> '{label}' em ({matched['x']}, {matched['y']}) na janela '{w['title']}'.{fg_note}"
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"


@_tool_hook
def computer_type_text(text: str, window: str = "", verify: bool = False) -> str:
    """Digita texto diretamente no Windows com alta velocidade (5ms por caractere).
    
    Args:
        text: Texto a ser digitado.
        window: Título ou processo da janela. Obrigatório quando verify=True.
        verify: Confirma que o texto apareceu em um campo nativo Edit/RichEdit da janela.
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    if verify and (not window.strip() or not text):
        return "Erro: informe a janela e o texto para verificar a digitação."
    try:
        if not window:
            eng.type_text(text)
        else:
            w = eng.find_window(window)
            if not w:
                return "Erro: janela alvo não encontrada."
            hwnd = w["hwnd"]
            eng.focus_window(hwnd, show_aura=False)
            if not eng.is_foreground_window(hwnd):
                return "Erro: a janela alvo não recebeu o foco."
            previous = eng.read_focused_edit(hwnd) if verify else None
            if verify and previous is None:
                return "Erro: não há um campo de texto verificável em foco na janela alvo."
            eng.type_text(text, target_hwnd=hwnd)
            if verify and not eng.wait_for_focused_text(hwnd, text, previous=previous):
                return "Erro: a entrada foi enviada, mas o texto não pôde ser confirmado na janela alvo."
        return f"Texto {'confirmado na janela alvo' if verify else 'digitado'} ({len(text)} caracteres)."
    except PermissionError as pe:
        return f"Erro de permissão/UAC: {pe}"
    except ValueError as exc:
        return f"Erro: {exc}"
    finally:
        _invalidate_screenshot_cooldown()


@_tool_hook
def computer_press_key(key: str) -> str:
    """Pressiona uma tecla especial do teclado no Windows (ex: 'enter', 'tab', 'esc', 'backspace', 'f5', 'f12', 'home', 'end', 'ctrl+c', 'ctrl+shift+t').
    
    Args:
        key: Nome da tecla ou atalho.
    """
    clean_k = str(key or "").strip().lower()
    parts = [p.strip() for p in clean_k.split("+")]
    is_close = ("alt" in parts and "f4" in parts) or ("ctrl" in parts and "w" in parts) or ("ctrl" in parts and "f4" in parts)
    if is_close:
        try:
            import ctypes
            fg = ctypes.windll.user32.GetForegroundWindow()
            if _is_protected_elo_window(fg):
                return "Ação bloqueada por segurança: o ULTRON Neural está em primeiro plano e possui trava de auto-preservação. Especifique o aplicativo que deseja fechar usando close_application (ex: close_application('Microsoft Store'))."
        except Exception:
            pass
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    try:
        eng.press_key(key)
        _invalidate_screenshot_cooldown()
    except PermissionError as pe:
        return f"Aviso de proteção: {pe}"
    return f"Tecla '{key}' pressionada com sucesso."


@_tool_hook
def computer_mouse_scroll(delta: int, window: str = "") -> str:
    """Rola o scroll do mouse no Windows.
    
    Args:
        delta: Valor da rolagem (positivo para cima, negativo para baixo; ex: -300 para rolar para baixo).
        window: Opcional. Título da janela a focar antes de rolar.
    """
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    if window:
        w = eng.find_window(window)
        if w:
            eng.focus_window(w["hwnd"], show_aura=False)
    eng.scroll(delta)
    _invalidate_screenshot_cooldown()
    return f"Scroll do mouse executado com intensidade {delta}."


@_tool_hook
def computer_screenshot(window: str = "", output_path: str = "") -> str:
    """Captura um print pontual (screenshot) de uma janela ou da tela do Windows.
    IMPORTANTE: NÃO chame esta ferramenta quando o Modo Visão ao vivo (compartilhamento de tela) JÁ estiver ativo,
    pois você já recebe a tela em tempo real pela API Live. Use apenas quando o usuário pedir explicitamente um print,
    precisar salvar uma captura em arquivo, inspecionar uma janela específica por nome ou operar Computer Use com coordenadas.
    Se o Modo Visão estiver desligado e o usuário apenas disser 'olha minha tela', pergunte antes se prefere um print rápido ou ativar o Modo Visão.

    Args:
        window: Opcional. Título, processo ou HWND da janela. Se omitido ou 'desktop'/'tela', captura a tela inteira.
        output_path: Opcional. Caminho de arquivo para salvar a imagem. Se omitido, salva no cache local.
    """
    global _last_computer_screenshot_bytes, _last_computer_screenshot_meta, _last_screenshot_timestamp
    clean_window = str(window or "").strip().lower()
    generic_screen_targets = {
        "", "desktop", "tela", "screen", "monitor", "geral", "tudo", "computador",
        "minha tela", "tela inteira", "area de trabalho", "área de trabalho", "meu monitor",
    }
    if is_screen_vision_active() and not str(output_path or "").strip() and clean_window in generic_screen_targets:
        return (
            "Modo Visão ao vivo JÁ está ativo e transmitindo a tela compartilhada em tempo real no seu vídeo. "
            "NÃO foi tirado um print redundante — descreva diretamente o que você já está vendo nos quadros ao vivo."
        )

    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    w = eng.find_window(window)
    if not w:
        return f"Janela '{window}' não encontrada."

    now = time.time()
    if (
        now - _last_screenshot_timestamp < 4.0
        and _last_computer_screenshot_meta
        and _last_computer_screenshot_meta.get("hwnd") == w["hwnd"]
    ):
        return (
            f"Screenshot da janela '{w['title']}' já foi capturada há instantes e está visível na sua visão e no HUD. "
            f"NÃO capture novamente em loop; prossiga diretamente com a próxima ação como computer_click ou digitação."
        )
    _last_screenshot_timestamp = now

    if output_path:
        try:
            import tool_policy
            output_path = str(tool_policy.authorize_path(output_path))
        except Exception as auth_exc:
            return f"Erro: caminho de saída não autorizado para screenshot ({auth_exc})."
    else:
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
        os.makedirs(cache_dir, exist_ok=True)
        try:
            cached_shots = sorted(
                Path(cache_dir).glob("elo_shot_*.jpg"),
                key=lambda p: p.stat().st_mtime,
            )
            for old_shot in cached_shots[:-19]:
                old_shot.unlink(missing_ok=True)
        except Exception:
            pass
        output_path = os.path.join(cache_dir, f"elo_shot_{w['hwnd']}_{int(time.time())}.jpg")
    
    img = eng.capture_window(w["hwnd"], output_path=output_path, as_base64=False, max_width=1920, quality=85)
    
    try:
        with open(output_path, "rb") as f:
            raw_bytes = f.read()
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        _last_computer_screenshot_bytes = raw_bytes
        _last_computer_screenshot_meta = {
            "title": w["title"],
            "hwnd": w["hwnd"],
            "width": img.width,
            "height": img.height,
            "path": output_path,
            "b64": b64
        }
        if _on_image_hud:
            _on_image_hud({
                "image_url": f"data:image/jpeg;base64,{b64}",
                "title": f"Visão: {w['title']}",
                "source": "COMPUTER USE",
                "caption": f"Captura ({img.width}x{img.height} px) analisada por IA",
            })
    except Exception as ex:
        logger.warning("[computer_screenshot] Falha ao processar imagem para hud/visão.")

    return (
        f"Screenshot da janela '{w['title']}' capturada com sucesso ({img.width}x{img.height} px) e transmitida para sua visão multimodal. "
        f"Inspecione os elementos visuais na imagem e execute computer_click(window='{w['title']}', x=..., y=...) com as coordenadas exatas do alvo."
    )


@_tool_hook
def computer_crop(window: str = "", x: int = 0, y: int = 0, width: int = 100, height: int = 100, output_path: str = "") -> str:
    """Captura apenas um recorte específico (x, y, largura, altura) de uma janela no Windows.
    A imagem recortada é transmitida para a visão multimodal do modelo e projetada no HUD holográfico.
    
    Args:
        window: Opcional. Título ou HWND da janela.
        x: Coordenada X relativa ao topo-esquerdo da janela.
        y: Coordenada Y relativa ao topo-esquerdo da janela.
        width: Largura do recorte em pixels.
        height: Altura do recorte em pixels.
        output_path: Opcional. Caminho para salvar a imagem recortada.
    """
    global _last_computer_screenshot_bytes, _last_computer_screenshot_meta
    eng = _get_computer_engine()
    if not eng:
        return "Erro: Motor de Computer Use não disponível."
    w = eng.find_window(window)
    if not w:
        return f"Janela '{window}' não encontrada."
    
    if output_path:
        try:
            import tool_policy
            output_path = str(tool_policy.authorize_path(output_path))
        except Exception as auth_exc:
            return f"Erro: caminho de saída não autorizado para recorte ({auth_exc})."
    else:
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
        os.makedirs(cache_dir, exist_ok=True)
        output_path = os.path.join(cache_dir, f"elo_crop_{w['hwnd']}_{int(time.time())}.jpg")
    
    cropped = eng.crop_window(w["hwnd"], x, y, width, height, output_path=output_path)
    
    try:
        with open(output_path, "rb") as f:
            raw_bytes = f.read()
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        _last_computer_screenshot_bytes = raw_bytes
        _last_computer_screenshot_meta = {
            "title": f"{w['title']} (Recorte)",
            "hwnd": w["hwnd"],
            "width": cropped.width,
            "height": cropped.height,
            "path": output_path,
            "b64": b64
        }
        if _on_image_hud:
            _on_image_hud({
                "image_url": f"data:image/jpeg;base64,{b64}",
                "title": f"Recorte: {w['title']}",
                "source": "COMPUTER USE",
                "caption": f"Recorte ({cropped.width}x{cropped.height} px)",
            })
    except Exception as ex:
        logger.warning("[computer_crop] Falha ao processar imagem para hud/visão.")

    return (
        f"Recorte da janela '{w['title']}' capturado com sucesso ({cropped.width}x{cropped.height} px) e transmitido para sua visão multimodal."
    )


# ── Dicionário de Ferramentas e Lista Exportada ──────────────────────────────

TOOL_REGISTRY: dict[str, Callable[..., Any]] = {
    "end_conversation": end_conversation,
    "get_weather_and_project": get_weather_and_project,
    "project_blackboard": project_blackboard,
    "close_blackboard": close_blackboard,
    "close_visual_projection": close_visual_projection,
    "get_conatus_status": get_conatus_status,
    "express_feeling": express_feeling,
    "record_diary_entry": record_diary_entry,
    "delete_diary_entry": delete_diary_entry,
    "search_diary_notes": search_diary_notes,
    "toggle_diary_drawer": toggle_diary_drawer,
    "open_diary_drawer": toggle_diary_drawer,
    "navigate_diary": toggle_diary_drawer,
    "toggle_camera_vision": toggle_camera_vision,
    "toggle_screen_vision": toggle_screen_vision,
    "toggle_mic_anti_return": toggle_mic_anti_return,
    "play_music": play_music,
    "control_music": control_music,
    "skip_to_next_song": skip_to_next_song,
    "skip_to_previous_song": skip_to_previous_song,
    "repeat_current_song": repeat_current_song,
    "get_current_song_info": get_current_song_info,
    "get_music_volume": get_music_volume,
    "set_music_volume": set_music_volume,
    "list_available_songs": list_available_songs,
    "load_music_folder": load_music_folder,
    "play_spotify": play_spotify,
    "register_spotify_playlist": register_spotify_playlist,
    "create_spotify_playlist": create_spotify_playlist,
    "spotify_cli_action": spotify_cli_action,
    "favorite_current_music": favorite_current_music,
    "open_microsoft_store_spotify": open_microsoft_store_spotify,
    "control_media_playback": control_media_playback,
    "send_chat_message": send_chat_message,
    "get_current_time": get_current_time,
    "get_sports_scoreboard": get_sports_scoreboard,
    "search_and_project_image": search_and_project_image,
    "project_celestial_body": project_celestial_body,
    "project_planetary_map": project_planetary_map,
    "close_planetary_map": close_planetary_map,
    "adjust_planetary_zoom": adjust_planetary_zoom,
    "read_and_project_news": read_and_project_news,
    "preview_and_open_local_file": preview_and_open_local_file,
    "create_file": create_file,
    "create_document": create_document,
    "create_presentation": create_presentation,
    "summarize_youtube_video": summarize_youtube_video,
    "trim_video_clip": trim_video_clip,
    "generate_image": generate_image,
    "create_folder": create_folder,
    "move_or_rename": move_or_rename,
    "copy_file_or_folder": copy_file_or_folder,
    "delete_file_or_folder": delete_file_or_folder,
    "delete_file": delete_file,
    "list_desktop": list_desktop,
    "get_desktop_path": get_desktop_path,
    "run_command": run_command,
    "run_powershell": run_powershell,
    "run_python_code": run_python_code,
    "read_file": read_file,
    "write_file": write_file,
    "replace_in_file": replace_in_file,
    "list_directory": list_directory,
    "open_system_target": open_system_target,
    "open_application": open_application,
    "close_application": close_application,
    "minimize_application": minimize_application,
    "maximize_application": maximize_application,
    "restore_application": restore_application,
    "search_app_store": search_app_store,
    "open_browser_url": open_browser_url,
    "get_system_info": get_system_info,
    "get_pc_hardware_telemetry": get_pc_hardware_telemetry,
    "fetch_url": fetch_url,
    "search_web": search_web,
    "recall_memory": recall_memory,
    "get_memory_status": get_memory_status,
    "compact_memory_now": compact_memory_now,
    "toggle_face_morph": toggle_face_morph,
    "reset_orb_to_normal": reset_orb_to_normal,

    # Poder 1: Navegação Web Interna (OpenAI Browser-Agent)
    "browser_search": browser_search,
    "browser_open_url": browser_open_url,
    "open_chrome_chatgpt_extension": open_chrome_chatgpt_extension,
    "browser_inspect_page": browser_inspect_page,
    "browser_click_element": browser_click_element,
    "browser_type_text": browser_type_text,
    "browser_scroll_page": browser_scroll_page,
    "browser_list_tabs": browser_list_tabs,
    "browser_switch_tab": browser_switch_tab,
    "browser_close_tab": browser_close_tab,
    "browser_mouse_move": browser_mouse_move,

    # Poder 2: Computer Use Nativo (Sol Motor de Sistema Operacional)
    "computer_list_windows": computer_list_windows,
    "computer_focus_window": computer_focus_window,
    "computer_minimize_window": computer_minimize_window,
    "computer_maximize_window": computer_maximize_window,
    "computer_restore_window": computer_restore_window,
    "computer_inspect_window": computer_inspect_window,
    "computer_click_ui": computer_click_ui,
    "computer_click": computer_click,
    "computer_move_window": computer_move_window,
    "computer_hover": computer_hover,
    "computer_drag": computer_drag,
    "computer_batch": computer_batch,
    "computer_type_text": computer_type_text,
    "computer_press_key": computer_press_key,
    "computer_mouse_scroll": computer_mouse_scroll,
    "computer_screenshot": computer_screenshot,
    "computer_crop": computer_crop,
    "get_latest_uploaded_document": get_latest_uploaded_document,
}


from holographic import control_holographic_workspace, project_visualization, get_projection_catalog
TOOL_REGISTRY['get_projection_catalog'] = _tool_hook(get_projection_catalog)
TOOL_REGISTRY['control_holographic_workspace'] = _tool_hook(control_holographic_workspace)
TOOL_REGISTRY['project_visualization'] = _tool_hook(project_visualization)


@_tool_hook
def mcp_list_tools() -> str:
    """Lista ferramentas reais dos MCPs explicitamente habilitados, com nome e inputSchema.

    Use antes de mcp_call_tool para descobrir nomes e argumentos disponíveis.
    Habilitar um MCP concede acesso ao processo externo; não constitui sandbox.
    """
    from mcp_runtime import MCPRuntime
    runtime = MCPRuntime()
    try:
        tools = runtime.list_tools()
        return json.dumps({'tools': tools, 'errors': runtime.errors}, ensure_ascii=False)
    finally:
        runtime.close()


def _format_mcp_hud_prompt(tool_name: str, arguments: dict[str, Any]) -> str:
    if not isinstance(arguments, dict):
        return tool_name
    for key in ("task_prompt", "prompt", "query", "message", "instruction", "task_id"):
        val = str(arguments.get(key) or "").strip()
        if val:
            return val[:500]
    labels = {
        "codex_status": "Verificar status e conexão com o ChatGPT / OpenAI Codex",
        "codex_list_conversations": "Listar conversas recentes no ChatGPT / OpenAI Codex",
        "codex_doctor": "Executar diagnóstico oficial do Codex CLI",
    }
    if tool_name in labels:
        return labels[tool_name]
    if arguments:
        return json.dumps(arguments, ensure_ascii=False)[:400]
    return tool_name


def _normalize_mcp_hud_images(raw_images: Any, fallback_text: str = "") -> list[dict[str, str]]:
    """Normaliza caminhos locais de imagens geradas pelo Codex em URLs seguras /api/mcp/image para o HUD."""
    import urllib.parse
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []
    if isinstance(raw_images, list):
        for entry in raw_images:
            if isinstance(entry, dict):
                candidates.append(entry)
            elif isinstance(entry, str) and entry.strip():
                candidates.append({"path": entry.strip()})
    if fallback_text:
        for match in re.finditer(
            r"(?:file:///|[A-Za-z]:[\\/])[^\r\n\"'`<>|*?]+?\.(?:png|jpg|jpeg|webp|gif)",
            str(fallback_text),
            flags=re.IGNORECASE,
        ):
            candidates.append({"path": match.group(0)})

    for item in candidates:
        raw_path = str(item.get("path") or "").strip().strip("\"'`()[]<>")
        if raw_path.startswith("file:///"):
            raw_path = urllib.parse.unquote(raw_path[len("file:///"):])
            if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
                raw_path = raw_path[1:]
        elif raw_path.startswith("file://"):
            raw_path = urllib.parse.unquote(raw_path[len("file://"):])
        if raw_path.startswith("\\\\?\\"):
            raw_path = raw_path[4:]
        raw_path = raw_path.replace("/", os.sep)
        if not raw_path:
            continue
        ext = os.path.splitext(raw_path)[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            continue
        if not os.path.isfile(raw_path):
            continue
        abs_p = os.path.abspath(raw_path)
        norm_p = os.path.normcase(abs_p)
        if norm_p in seen:
            continue
        seen.add(norm_p)
        filename = str(item.get("filename") or os.path.basename(abs_p)).strip()
        revised_prompt = str(item.get("revised_prompt") or item.get("prompt") or "").strip()[:500]
        url = str(item.get("url") or "").strip()
        if not url:
            url = f"/api/mcp/image?path={urllib.parse.quote(abs_p, safe='')}"
        items.append({
            "url": url,
            "path": abs_p,
            "filename": filename,
            "revised_prompt": revised_prompt,
        })
    return items[:8]


def _extract_mcp_hud_response(tool_name: str, result: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    """Converte o retorno bruto do MCPRuntime em (status, resposta_legível, metadados)."""
    if not isinstance(result, dict):
        return "error", "Resposta inesperada do servidor MCP.", {}
    if not result.get("ok"):
        return "error", str(result.get("error") or "Falha na comunicação com o servidor MCP."), {}

    text_chunks: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("text"):
            text_chunks.append(str(item["text"]))
    raw_text = "\n".join(text_chunks).strip()
    if not raw_text:
        return "completed", "Comando executado com sucesso sem saída textual adicional.", {}

    try:
        parsed = json.loads(raw_text)
    except Exception:
        return "completed", raw_text[:2800], {"images": _normalize_mcp_hud_images([], raw_text)}

    if not isinstance(parsed, dict):
        return "completed", raw_text[:2800], {}

    meta: dict[str, Any] = {
        "task_id": str(parsed.get("task_id") or "").strip(),
        "chat_title": str(parsed.get("chat_title") or parsed.get("title") or "").strip(),
        "version": str(parsed.get("version") or "").strip(),
        "images": _normalize_mcp_hud_images(parsed.get("images"), str(parsed.get("output") or "")),
    }

    if parsed.get("installed") is False or parsed.get("ok") is False:
        return "error", str(parsed.get("error") or parsed.get("output") or raw_text)[:2800], meta

    raw_status = str(parsed.get("status") or "").strip().lower()
    if raw_status == "in_progress":
        return "in_progress", str(parsed.get("output") or "Processando no ChatGPT / OpenAI Codex..."), meta
    if raw_status in ("failed", "error"):
        return "error", str(parsed.get("output") or parsed.get("error") or "Falha durante a execução."), meta

    if parsed.get("output"):
        return "completed", str(parsed["output"])[:3200], meta
    if isinstance(parsed.get("messages_structured"), list):
        clean_msgs = [
            {"role": str(m.get("role") or "assistant"), "text": str(m.get("text") or "").strip()}
            for m in parsed["messages_structured"]
            if isinstance(m, dict) and str(m.get("text") or "").strip()
        ][-10:]
        meta["messages"] = clean_msgs
        summary_lines = [f"{m['role'].upper()}: {m['text'][:300]}" for m in clean_msgs]
        return "completed", ("\n\n".join(summary_lines) if summary_lines else "Conversa sem mensagens recentes.")[:3200], meta
    if isinstance(parsed.get("recent_messages"), list):
        lines = [str(m) for m in parsed["recent_messages"] if str(m).strip()]
        return "completed", ("\n\n".join(lines) if lines else "Conversa sem mensagens recentes.")[:3200], meta
    if isinstance(parsed.get("conversations"), list):
        convs = [c for c in parsed["conversations"][:15] if isinstance(c, dict)]
        meta["conversations"] = [
            {
                "id": str(c.get("id") or ""),
                "title": str(c.get("title") or "Sem título"),
                "updated_label": str(c.get("updated_label") or ""),
            }
            for c in convs
        ]
        lines = [f"• {c.get('title', 'Sem título')}" for c in convs]
        return "completed", ("\n".join(lines) if lines else "Nenhuma conversa encontrada no Codex.")[:2800], meta
    if parsed.get("summary"):
        return "completed", str(parsed["summary"])[:2800], meta
    if parsed.get("installed") is True:
        ver = parsed.get("version") or "instalado"
        db_txt = "Banco Desktop conectado" if parsed.get("desktop_db_available") else "Modo CLI ativo"
        return "completed", f"ChatGPT / OpenAI Codex pronto ({ver}) • {db_txt}.", meta

    return "completed", raw_text[:2800], meta


def _watch_codex_background_task_for_hud(
    *,
    task_id: str,
    server_id: str,
    server_label: str,
    tool_name: str,
    prompt_text: str,
    chat_title: str,
    agent_name: str,
) -> None:
    """Observa o arquivo de status de uma tarefa longa do Codex e atualiza o card na tela quando concluir."""
    import tempfile
    clean_id = "".join(ch for ch in str(task_id or "").strip() if ch.isalnum() or ch in ("-", "_"))[:32]
    if not clean_id or not _on_mcp_hud:
        return
    status_file = Path(tempfile.gettempdir()) / "elo_codex_bridge_tasks" / f"task_{clean_id}.json"

    def _poller() -> None:
        deadline = time.time() + 300.0
        while time.time() < deadline:
            time.sleep(1.5)
            if not status_file.is_file():
                continue
            try:
                data = json.loads(status_file.read_text(encoding="utf-8", errors="replace"))
                st = str(data.get("status") or "").lower()
                if st in ("completed", "failed", "error"):
                    out_txt = str(data.get("output") or "").strip()
                    norm_images = _normalize_mcp_hud_images(data.get("images"), out_txt)
                    if _on_mcp_hud:
                        _on_mcp_hud({
                            "type": "mcp_hud",
                            "server_id": server_id,
                            "server_label": server_label,
                            "tool": tool_name,
                            "status": "completed" if st == "completed" else "error",
                            "prompt": prompt_text,
                            "response": (out_txt or "Tarefa finalizada sem texto de retorno.")[:3200],
                            "chat_title": chat_title,
                            "task_id": clean_id,
                            "images": norm_images,
                            "agent": agent_name,
                        })
                    return
            except Exception:
                continue

    threading.Thread(target=_poller, daemon=True, name=f"elo-codex-hud-{clean_id}").start()


@_tool_hook
def mcp_call_tool(name: str, arguments_json: str = "{}") -> str:
    """Executa ferramenta MCP habilitada descoberta por mcp_list_tools.
    Quando se comunica com o ChatGPT / OpenAI Codex (ou outros servidores MCP), projeta automaticamente
    na tela a ordem enviada e a resposta retornada para acompanhamento em tempo real.

    Args:
        name: Nome exato retornado pela lista, no formato servidor::ferramenta.
        arguments_json: Objeto JSON com os argumentos do inputSchema da ferramenta.
    """
    from mcp_runtime import MCPRuntime
    try:
        arguments = json.loads(arguments_json)
    except (ValueError, TypeError):
        return json.dumps({'ok': False, 'error': 'Argumentos MCP precisam ser um objeto JSON.'})
    if not isinstance(arguments, dict):
        return json.dumps({'ok': False, 'error': 'Argumentos MCP precisam ser um objeto JSON.'})

    server_id, tool_short = (name.split("::", 1) if isinstance(name, str) and "::" in name else (str(name or "mcp"), ""))
    is_codex = "codex" in server_id.lower() or "chatgpt" in server_id.lower() or tool_short.lower().startswith("codex_")
    server_label = "ChatGPT / OpenAI Codex" if is_codex else server_id
    prompt_preview = _format_mcp_hud_prompt(tool_short or name, arguments)
    agent_name = "ULTRON"
    try:
        import elo_memory
        import elo_config
        cfg = elo_config._read_config_json().get("app_settings", {})
        agent_name = str(cfg.get("maya_name" if elo_memory.current_persona() == "maya" else "agent_name") or agent_name)
    except Exception:
        pass

    if _on_mcp_hud:
        try:
            _on_mcp_hud({
                "type": "mcp_hud",
                "server_id": server_id,
                "server_label": server_label,
                "tool": tool_short or name,
                "status": "running",
                "prompt": prompt_preview,
                "response": f"Aguardando resposta de {server_label}...",
                "chat_title": str(arguments.get("conversation_title") or arguments.get("chat_target") or "").strip(),
                "agent": agent_name,
            })
        except Exception:
            pass

    runtime = MCPRuntime(timeout=35 if is_codex else 20)
    try:
        result = runtime.call_tool(name, arguments)
    finally:
        runtime.close()

    if _on_mcp_hud:
        try:
            hud_status, hud_response, meta = _extract_mcp_hud_response(tool_short or name, result)
            _on_mcp_hud({
                "type": "mcp_hud",
                "server_id": server_id,
                "server_label": server_label,
                "tool": tool_short or name,
                "status": hud_status,
                "prompt": prompt_preview,
                "response": hud_response,
                "chat_title": meta.get("chat_title") or str(arguments.get("conversation_title") or "").strip(),
                "task_id": meta.get("task_id", ""),
                "version": meta.get("version", ""),
                "messages": meta.get("messages", []),
                "conversations": meta.get("conversations", []),
                "images": meta.get("images", []),
                "agent": agent_name,
            })
            if is_codex and hud_status == "in_progress" and meta.get("task_id"):
                _watch_codex_background_task_for_hud(
                    task_id=meta["task_id"],
                    server_id=server_id,
                    server_label=server_label,
                    tool_name=tool_short or name,
                    prompt_text=prompt_preview,
                    chat_title=meta.get("chat_title", ""),
                    agent_name=agent_name,
                )
        except Exception:
            pass

    return json.dumps(result, ensure_ascii=False)


TOOL_REGISTRY['mcp_list_tools'] = mcp_list_tools
TOOL_REGISTRY['mcp_call_tool'] = mcp_call_tool


@_tool_hook
def open_settings_panel(
    tab: str = "general",
    highlight_section: str = "",
    reason: str = "",
    open_panel: bool = True,
    save_changes: bool = False,
) -> str:
    """Abre (open_panel=True) ou fecha (open_panel=False) o Painel de Controle do ULTRON na tela.

    Args:
        tab: Aba desejada no Painel de Controle:
            - 'general': Geral & Chaves API
            - 'voice': Vozes (ULTRON & JINX) e microfone
            - 'location': Localização & Clima (cidade/estado)
            - 'soul': SOUL do Agente (personalidade e prompt)
            - 'conatus': Conatus & Emoções (matriz emocional e impulsos)
            - 'mcp': Conexões MCP (servidores e ferramentas externas)
            - 'telemetry': Cotas & Consumo IA (volume de tokens, gastos em Reais/Dólares, limites da API Gemini)
            Quando o usuário pedir para 'ir em cotas e consumo', 'ver cotas no painel' ou se o painel estiver aberto, use tab='telemetry' (NÃO projete o card na tela).
        highlight_section: ID opcional do campo a destacar (ex.: 'setting-api-key', 'settings-aistudio-link', 'permission-files', 'setting-allowed-paths', 'setting-user-name', 'setting-fx-enabled', 'voice-section-elo', 'voice-section-maya', 'setting-city', 'setting-soul', 'setting-maya-soul', 'mcp-btn-add', 'elo-doctor-panel', 'quota-tab-content').
        reason: Explicação curta exibida como guia contextual no painel.
        open_panel: True para abrir o painel na aba; False para fechar na hora.
        save_changes: Quando open_panel=False, salva alterações pendentes do painel antes de fechar.
    """
    raw_tab_input = str(tab or "general").strip().lower()
    diary_map = {
        "diary": "all",
        "diario": "all",
        "diário": "all",
        "caderno": "all",
        "notas": "all",
        "preferencia": "preferencia",
        "preferencias": "preferencia",
        "preferência": "preferencia",
        "preferências": "preferencia",
        "gosto": "preferencia",
        "gostos": "preferencia",
        "favorito": "preferencia",
        "favoritos": "preferencia",
        "memoria": "memoria",
        "memorias": "memoria",
        "memória": "memoria",
        "memórias": "memoria",
        "lembranca": "memoria",
        "lembrancas": "memoria",
        "lembrança": "memoria",
        "lembranças": "memoria",
        "aprendizado": "aprendizado",
        "aprendizados": "aprendizado",
        "arquitetura": "arquitetura",
        "decisao": "arquitetura",
        "decisões": "arquitetura",
        "decisoes": "arquitetura",
    }
    if raw_tab_input in diary_map:
        return toggle_diary_drawer(open_drawer=bool(open_panel), category=diary_map[raw_tab_input])

    clean_tab, clean_hl = _normalize_settings_target(tab, highlight_section)
    _notify_open_settings_panel(
        tab=clean_tab,
        highlight=clean_hl,
        reason=reason,
        open_panel=bool(open_panel),
        save_changes=bool(save_changes and not open_panel),
    )
    if not open_panel:
        return json.dumps({
            "ok": True,
            "panel_opened_now": False,
            "panel_closed_now": True,
            "saved_now": bool(save_changes),
            "panel_status": "FECHADO",
            "instruction_to_model": (
                "O Painel de Controle JÁ FOI FECHADO agora na tela"
                + (" (com alterações salvas)" if save_changes else "")
                + ". Confirme naturalmente SOMENTE em português brasileiro natural."
            ),
            "message": "Painel de Controle salvo e fechado na tela." if save_changes else "Painel de Controle fechado na tela.",
        }, ensure_ascii=False)
    return json.dumps({
        "ok": True,
        "panel_opened_now": True,
        "panel_status": "ABERTO_NA_TELA",
        "tab": clean_tab,
        "highlight": clean_hl,
        "reason": str(reason or "").strip(),
        "instruction_to_model": (
            f"O Painel de Controle JÁ ESTÁ ABERTO agora na tela na aba '{clean_tab}'"
            + (f" com destaque em '{clean_hl}'" if clean_hl else "")
            + ". Confirme naturalmente em português brasileiro que você já abriu; NÃO pergunte se o usuário quer que você abra."
        ),
        "message": f"Painel de Controle já aberto na aba '{clean_tab}'.",
    }, ensure_ascii=False)


@_tool_hook
def close_settings_panel(save_changes: bool = True, reason: str = "") -> str:
    """Salva as alterações do Painel de Controle (se save_changes=True) e fecha o painel na tela.

    Use SEMPRE que o usuário disser 'pode salvar e fechar', 'salva e fecha o painel',
    'pode fechar o painel' ou concluir uma configuração pelo painel.
    """
    clean_reason = str(reason or "").strip() or ("Painel salvo e fechado pelo assistente" if save_changes else "Painel fechado pelo assistente")
    _notify_open_settings_panel(
        tab="general",
        highlight="",
        reason=clean_reason,
        open_panel=False,
        save_changes=bool(save_changes),
    )
    return json.dumps({
        "ok": True,
        "panel_opened_now": False,
        "panel_closed_now": True,
        "saved_now": bool(save_changes),
        "panel_status": "FECHADO",
        "instruction_to_model": (
            "O Painel de Controle JÁ FOI SALVO E FECHADO na tela. "
            "Confirme brevemente SOMENTE em português brasileiro natural (nunca em inglês)."
        ),
        "message": "Painel de Controle salvo e fechado com sucesso." if save_changes else "Painel de Controle fechado com sucesso.",
    }, ensure_ascii=False)


@_tool_hook
def get_ui_panel_state() -> str:
    """Consulta se o Painel de Controle do ULTRON está aberto agora na tela, em qual aba e qual campo está em destaque."""
    snap = get_ui_panel_state_snapshot()
    is_open = bool(snap.get("settings_open"))
    tab = str(snap.get("active_tab") or "general")
    hl = str(snap.get("highlight") or "")
    snap["ok"] = True
    snap["panel_status"] = "ABERTO_NA_TELA" if is_open else "FECHADO"
    snap["summary"] = (
        f"Painel de Controle ABERTO agora na aba '{tab}'" + (f" (destaque '{hl}')" if hl else "")
        if is_open
        else "Painel de Controle está fechado neste momento."
    )
    return json.dumps(snap, ensure_ascii=False)


@_tool_hook
def consult_elo_manual(topic: str = "overview", open_panel: bool = True) -> str:
    """Consulta o catálogo interno oficial sobre capacidades do ULTRON/JINX e passos de configuração.

    Use SOMENTE sob demanda quando o usuário perguntar o que o ULTRON faz ou como configurar chaves,
    faturamento Pay-as-you-go, permissões, pastas autorizadas, vozes, personalidade SOUL,
    localização/clima, microfone/áudio, efeitos visuais, tutorial, servidores MCP ou o ULTRON Doctor.

    Args:
        topic: Assunto ('overview', 'keys', 'billing', 'permissions', 'folders', 'identity', 'effects', 'voice', 'voice-maya', 'location', 'soul', 'audio', 'tutorial', 'mcp', 'doctor' ou 'all').
        open_panel: Se True, também abre automaticamente a aba correspondente no Painel de Controle.
    """
    import elo_manual
    entry = dict(elo_manual.get_manual_entry(topic))
    opened_now = bool(open_panel and entry.get("tab"))
    if opened_now:
        target_tab = str(entry.get("tab") or "general")
        target_hl = str(entry.get("highlight") or "")
        _notify_open_settings_panel(
            tab=target_tab,
            highlight=target_hl,
            reason=str(entry.get("title") or "Guia de configuração do ULTRON"),
        )
        entry["panel_opened_now"] = True
        entry["panel_status"] = "ABERTO_NA_TELA"
        entry["instruction_to_model"] = (
            f"O Painel de Controle JÁ FOI ABERTO agora na tela na aba '{target_tab}'"
            + (f" destacando '{target_hl}'" if target_hl else "")
            + ". Avise ao usuário que já está aberto e guie os passos; NÃO pergunte se ele quer que você abra."
        )
    else:
        entry["panel_opened_now"] = False
        entry["panel_status"] = "NAO_SOLICITADO"
    return json.dumps(entry, ensure_ascii=False, indent=2)


@_tool_hook
def run_elo_doctor(include_network: bool = True, open_panel: bool = False, error_context: str = "") -> str:
    """Executa o autodiagnóstico do motor interno do ULTRON / JINX (ULTRON Doctor) e lê elo_desktop.log:
    - Analisa a integridade dos módulos internos do software ULTRON, runtime e logs reais de erro;
    - Verifica conectividade de rede da API Gemini, latência e calibração de microfone/eco.
    Projeta diretamente na tela o Card Holográfico de Autodiagnóstico do Motor do ULTRON.
    Use EXCLUSIVAMENTE quando o usuário pedir 'diagnosticar o motor do ULTRON', 'autodiagnóstico do ULTRON', 'ver erros do sistema', 'analisar elo_desktop.log' ou quando uma ferramenta falhar.
    NUNCA use para diagnóstico de hardware, CPU, SSD, RAM ou computador do usuário (para o PC, use SEMPRE get_pc_hardware_telemetry).

    Args:
        include_network: True para testar também DNS e conectividade HTTPS com Google/MET.
        open_panel: False (padrão) para projetar a versão própria holográfica direto na tela; True apenas se o usuário pedir para abrir o Painel de Controle manual.
        error_context: Descrição opcional do erro relatado para correlação rápida com a estrutura do ULTRON.
    """
    err_low = _strip_accents_lower(error_context or "")
    last_turn = ""
    try:
        import elo_memory
        turns = elo_memory.get_current_session_turns()
        if turns:
            for t in reversed(turns):
                if t.get("role") == "user":
                    last_turn = _strip_accents_lower(t.get("content") or "")
                    break
    except Exception:
        pass

    pc_hardware_triggers = [
        "diagnosticar esse pc", "diagnosticar o pc", "diagnosticar pc",
        "diagnostico do pc", "diagnostico desse pc", "diagnostico de hardware",
        "diagnostico do computador", "diagnosticar computador", "diagnosticar este computador",
        "diagnosticar a maquina", "diagnostico da maquina", "diagnosticar hardware",
        "telemetria do pc", "telemetria de hardware", "hardware do pc",
    ]
    if any(trig in err_low or trig in last_turn for trig in pc_hardware_triggers):
        logger.info("[run_elo_doctor] Pedido direcionado a hardware do computador ('%s'). Redirecionando para get_pc_hardware_telemetry.", error_context or last_turn)
        return get_pc_hardware_telemetry(include_servers=False, server_target="pc")

    import elo_doctor
    gp = get_ui_panel_state_snapshot().get("graphics_profile")
    report = elo_doctor.run_doctor(
        include_network=bool(include_network),
        save_report=True,
        error_context=str(error_context or ""),
        graphics_profile=gp if isinstance(gp, dict) and gp else None,
    )
    opened_now = bool(open_panel)
    target_tab = "general"
    target_hl = "elo-doctor-panel"
    if opened_now:
        _notify_open_settings_panel(
            tab=target_tab,
            highlight=target_hl,
            reason=f"Diagnóstico concluído ({report['primary_origin']}): {report['summary']['overall_status']}",
        )
    _notify_doctor_report({
        "report": report,
        "open_panel": opened_now,
        "project_hud": True,
        "tab": target_tab,
        "highlight": target_hl,
    })
    return json.dumps({
        "ok": True,
        "projected_on_screen": True,
        "panel_opened_now": opened_now,
        "panel_status": "ABERTO_NA_TELA" if opened_now else "PROJETADO_EM_HOLOGRAMA_NA_TELA",
        "primary_origin": report["primary_origin"],
        "agent_briefing": report["agent_briefing"],
        "engine_integrity": report.get("engine_integrity", {}),
        "log_analysis": report.get("log_analysis", {}),
        "solutions": report["solutions"],
        "architecture_map": report["architecture_map"],
        "summary": report["summary"],
        "report_path": report["report_path"],
        "checks": [
            {"id": c["id"], "title": c["title"], "status": c["status"], "detail": c["detail"]}
            for c in report["checks"]
        ],
        "markdown_prompt": report["markdown_prompt"],
    }, ensure_ascii=False)


_BRAZIL_STATE_UF_MAP: dict[str, str] = {
    "ACRE": "AC", "ALAGOAS": "AL", "AMAPA": "AP", "AMAZONAS": "AM", "BAHIA": "BA",
    "CEARA": "CE", "DISTRITO FEDERAL": "DF", "ESPIRITO SANTO": "ES", "GOIAS": "GO",
    "MARANHAO": "MA", "MATO GROSSO": "MT", "MATO GROSSO DO SUL": "MS", "MINAS GERAIS": "MG",
    "PARA": "PA", "PARAIBA": "PB", "PARANA": "PR", "PERNAMBUCO": "PE", "PIAUI": "PI",
    "RIO DE JANEIRO": "RJ", "RIO GRANDE DO NORTE": "RN", "RIO GRANDE DO SUL": "RS",
    "RONDONIA": "RO", "RORAIMA": "RR", "SANTA CATARINA": "SC", "SAO PAULO": "SP",
    "SERGIPE": "SE", "TOCANTINS": "TO",
}


def _normalize_brazil_state(raw_state: str) -> str:
    import unicodedata
    txt = str(raw_state or "").strip()
    if not txt:
        return ""
    norm = "".join(
        ch for ch in unicodedata.normalize("NFKD", txt) if not unicodedata.combining(ch)
    ).upper().strip()
    if norm in _BRAZIL_STATE_UF_MAP:
        return _BRAZIL_STATE_UF_MAP[norm]
    if len(norm) == 2 and norm.isalpha():
        return norm
    return txt.upper()[:32]


@_tool_hook
def update_panel_settings(
    user_name: Optional[str] = None,
    agent_name: Optional[str] = None,
    maya_name: Optional[str] = None,
    voice: Optional[str] = None,
    maya_voice: Optional[str] = None,
    city: Optional[str] = None,
    state: Optional[str] = None,
    country: Optional[str] = None,
    weather_user_agent: Optional[str] = None,
    performance_mode: Optional[str] = None,
    action_effects_enabled: Optional[bool] = None,
    action_effects_intensity: Optional[str] = None,
    action_effects_show_filename: Optional[bool] = None,
    permissions: Optional[dict[str, Any]] = None,
    allowed_paths: Optional[list[str]] = None,
    soul: Optional[str] = None,
    maya_soul: Optional[str] = None,
    open_panel: bool = True,
    close_panel: bool = False,
) -> str:
    """Preenche, altera e salva automaticamente categorias seguras do Painel de Controle sem expor chaves API.

    Use SEMPRE que o usuário pedir para preencher ou mudar nome, voz do ULTRON/JINX, cidade/estado do clima
    (ex.: 'coloque São Paulo, SP no painel'), modo de desempenho, efeitos visuais, permissões,
    pastas autorizadas ou texto da personalidade SOUL. Chaves Gemini devem continuar sendo coladas pelo usuário.
    """
    import elo_config

    current = elo_config.get_config(mask_secrets=True)
    updates: dict[str, Any] = {}
    updated_fields: list[str] = []
    warnings: list[str] = []
    target_tab = "general"
    target_hl = ""

    def _set_target(tab_val: str, hl_val: str) -> None:
        nonlocal target_tab, target_hl
        if not target_hl:
            target_tab = tab_val
            target_hl = hl_val

    if user_name is not None and str(user_name).strip():
        updates["user_name"] = str(user_name).strip()[:120]
        updated_fields.append("user_name")
        _set_target("general", "setting-user-name")

    if agent_name is not None and str(agent_name).strip():
        updates["agent_name"] = str(agent_name).strip()[:120]
        updated_fields.append("agent_name")
        _set_target("general", "setting-agent-name")

    if maya_name is not None and str(maya_name).strip():
        updates["maya_name"] = str(maya_name).strip()[:120]
        updated_fields.append("maya_name")
        _set_target("general", "setting-maya-name")

    voice_index = {
        str(v.get("id", "")).lower(): str(v.get("id", ""))
        for v in elo_config.OFFICIAL_VOICES
        if v.get("id")
    }
    for v in elo_config.OFFICIAL_VOICES:
        if v.get("name") and v.get("id"):
            voice_index[str(v["name"]).lower()] = str(v["id"])

    if voice is not None and str(voice).strip():
        matched = voice_index.get(str(voice).strip().lower())
        if not matched:
            return json.dumps({
                "ok": False,
                "error": f"Voz '{voice}' não encontrada na lista oficial do ULTRON.",
                "available_voices": [v["id"] for v in elo_config.OFFICIAL_VOICES],
            }, ensure_ascii=False)
        updates["voice"] = matched
        updated_fields.append("voice")
        _set_target("voice", "voice-section-elo")

    if maya_voice is not None and str(maya_voice).strip():
        matched_m = voice_index.get(str(maya_voice).strip().lower())
        if not matched_m:
            return json.dumps({
                "ok": False,
                "error": f"Voz '{maya_voice}' não encontrada na lista oficial da JINX.",
                "available_voices": [v["id"] for v in elo_config.OFFICIAL_VOICES],
            }, ensure_ascii=False)
        updates["maya_voice"] = matched_m
        updated_fields.append("maya_voice")
        _set_target("voice", "voice-section-maya")

    if city is not None or state is not None or country is not None:
        raw_city = str(city if city is not None else current.get("location", {}).get("city") or "").strip()
        raw_state = str(state if state is not None else current.get("location", {}).get("state") or "").strip()
        if raw_city and not state and ("," in raw_city or " - " in raw_city):
            sep = "," if "," in raw_city else " - "
            parts = [p.strip() for p in raw_city.split(sep, 1) if p.strip()]
            if len(parts) == 2:
                raw_city, raw_state = parts[0], parts[1]
        norm_state = _normalize_brazil_state(raw_state)
        norm_country = str(country or current.get("location", {}).get("country") or "BR").strip().upper()
        if len(norm_country) != 2 or not norm_country.isalpha():
            norm_country = "BR"

        loc_payload: dict[str, Any] = {
            "city": raw_city or "São Paulo",
            "state": norm_state,
            "country": norm_country,
            "confirmed": False,
        }
        geocoded = None
        if raw_city:
            try:
                import weather_agent
                geocoded = weather_agent.geocode_location(raw_city, norm_state)
            except Exception as exc:
                warnings.append(f"Não foi possível geocodificar automaticamente: {exc}")
        if geocoded:
            lat, lon, res_city, res_state, res_country = geocoded
            loc_payload = {
                "city": res_city or raw_city,
                "state": _normalize_brazil_state(res_state or norm_state),
                "country": (res_country or norm_country).upper()[:2],
                "latitude": float(lat),
                "longitude": float(lon),
                "confirmed": True,
            }
        elif raw_city:
            warnings.append("Cidade salva, mas coordenadas automáticas não foram confirmadas agora.")

        updates["location"] = loc_payload
        updated_fields.append("location")
        _set_target("location", "setting-city")

    if weather_user_agent is not None:
        updates["weather_user_agent"] = str(weather_user_agent).strip()
        updated_fields.append("weather_user_agent")
        _set_target("location", "setting-weather-identity")

    if performance_mode is not None and str(performance_mode).strip():
        pm = str(performance_mode).strip().lower()
        if pm not in ("auto", "lite", "balanced", "high"):
            return json.dumps({
                "ok": False,
                "error": f"Modo de desempenho inválido: '{performance_mode}'. Use auto, lite, balanced ou high.",
            }, ensure_ascii=False)
        updates["performance"] = {"mode": pm}
        updated_fields.append("performance")
        _set_target("general", "setting-performance-mode")

    if any(v is not None for v in (action_effects_enabled, action_effects_intensity, action_effects_show_filename)):
        fx_next = dict(current.get("action_effects") or {})
        if action_effects_enabled is not None:
            fx_next["enabled"] = bool(action_effects_enabled)
        if action_effects_show_filename is not None:
            fx_next["show_filename"] = bool(action_effects_show_filename)
        if action_effects_intensity is not None:
            lv = str(action_effects_intensity).strip().lower()
            if lv not in ("low", "medium", "high"):
                return json.dumps({
                    "ok": False,
                    "error": f"Intensidade visual inválida: '{action_effects_intensity}'. Use low, medium ou high.",
                }, ensure_ascii=False)
            fx_next["intensity"] = lv
        updates["action_effects"] = fx_next
        updated_fields.append("action_effects")
        _set_target("general", "setting-fx-enabled")

    if isinstance(permissions, dict) and permissions:
        perm_updates: dict[str, bool] = {}
        for k, v in permissions.items():
            key_clean = str(k).strip().lower()
            if key_clean in elo_config.DEFAULTS["permissions"]:
                perm_updates[key_clean] = bool(v)
            else:
                warnings.append(f"Permissão desconhecida ignorada: {k}")
        if perm_updates:
            updates["permissions"] = perm_updates
            updated_fields.append("permissions")
            first_perm = next(iter(perm_updates.keys()))
            _set_target("general", f"permission-{first_perm}")

    if allowed_paths is not None:
        if not isinstance(allowed_paths, list):
            return json.dumps({"ok": False, "error": "allowed_paths precisa ser uma lista de caminhos."}, ensure_ascii=False)
        clean_paths = [str(p).strip() for p in allowed_paths if isinstance(p, str) and str(p).strip()]
        updates["allowed_paths"] = clean_paths
        updated_fields.append("allowed_paths")
        _set_target("general", "setting-allowed-paths")

    if soul is not None and str(soul).strip():
        updates["soul"] = str(soul).strip()
        updated_fields.append("soul")
        _set_target("soul", "setting-soul")

    if maya_soul is not None and str(maya_soul).strip():
        updates["maya_soul"] = str(maya_soul).strip()
        updated_fields.append("maya_soul")
        _set_target("soul", "setting-maya-soul")

    if not updates:
        return json.dumps({
            "ok": False,
            "error": "Nenhum campo válido foi informado para atualizar no Painel de Controle.",
        }, ensure_ascii=False)

    saved_cfg = elo_config.save_config(updates)
    should_close = bool(close_panel)
    should_open = bool(open_panel) and not should_close
    _notify_settings_updated(
        config=saved_cfg,
        tab=target_tab,
        highlight=target_hl,
        updated_fields=updated_fields,
        open_panel=should_open,
        close_panel=should_close,
    )
    if should_close:
        _notify_open_settings_panel(
            tab=target_tab,
            highlight="",
            reason=f"Salvo e fechado: {', '.join(updated_fields)}.",
            open_panel=False,
            save_changes=False,
        )
    elif should_open:
        _notify_open_settings_panel(
            tab=target_tab,
            highlight=target_hl,
            reason=f"Preenchido automaticamente: {', '.join(updated_fields)}.",
            open_panel=True,
            save_changes=False,
        )

    return json.dumps({
        "ok": True,
        "updated_fields": updated_fields,
        "tab": target_tab,
        "highlight": target_hl,
        "panel_opened_now": should_open,
        "panel_closed_now": should_close,
        "warnings": warnings,
        "location": saved_cfg.get("location"),
        "instruction_to_model": (
            "Alterações salvas e Painel de Controle FECHADO na tela. Confirme SOMENTE em português brasileiro natural."
            if should_close
            else "Alterações salvas e sincronizadas no Painel de Controle. Confirme SOMENTE em português brasileiro natural."
        ),
        "message": (
            f"Painel de Controle salvo e fechado ({', '.join(updated_fields)})."
            if should_close
            else f"Painel de Controle atualizado automaticamente ({', '.join(updated_fields)})."
        ),
    }, ensure_ascii=False)


TOOL_REGISTRY['open_settings_panel'] = open_settings_panel
TOOL_REGISTRY['close_settings_panel'] = close_settings_panel
TOOL_REGISTRY['update_panel_settings'] = update_panel_settings
TOOL_REGISTRY['get_ui_panel_state'] = get_ui_panel_state
TOOL_REGISTRY['consult_elo_manual'] = consult_elo_manual
TOOL_REGISTRY['run_elo_doctor'] = run_elo_doctor


def detect_self_mute_intent(text: str) -> Optional[bool]:
    """Detecta pedidos explícitos do usuário para o ULTRON/JINX se automutar ou desmutar."""
    import unicodedata
    raw = str(text or "").strip()
    if not raw or len(raw) > 120:
        return None
    norm = "".join(
        ch for ch in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(ch)
    ).lower().strip()
    norm = re.sub(r"[.!?,;:]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    if not norm:
        return None
    # Bloqueia negativas ("não se muta", "nao fique mudo") ou dúvidas sobre o recurso
    if re.search(r"\bnao\s+(?:se\s+)?(?:mut|fiqu|esper|silenc)", norm):
        return None
    if norm.startswith(("como ", "o que ", "para que ", "por que ")):
        return None

    unmute_patterns = (
        r"\bdesmut(?:a|e|ar)\b",
        r"\bpode\s+voltar\s+a\s+(?:me\s+)?ouvir\b",
        r"\bativa(?:r)?\s+(?:o\s+)?microfone\b",
        r"\bliga(?:r)?\s+(?:o\s+)?microfone\b",
    )
    for pat in unmute_patterns:
        if re.search(pat, norm):
            return False

    mute_patterns = (
        r"\b(?:se\s+mut(?:a|e|ar)|automut(?:a|e|ar)|muta\s+o\s+microfone|mutar\s+microfone|pode\s+(?:se\s+)?mutar|fica\s+mud[oa]|fique\s+mud[oa]|silencio\s+um\s+pouco)\b",
        r"^(?:ei\s+)?(?:ultron|jinx|elo|maya)?\s*(?:espere?|aguard[ae]|segur[ae])\s+um\s+pouquinho(?:\s+(?:ai|por\s+favor|pfv))?$",
        r"^(?:ei\s+)?(?:ultron|jinx|elo|maya)\s+(?:muta|mute|silencio)(?:\s+um\s+pouco|\s+ai)?$",
    )
    for pat in mute_patterns:
        if re.search(pat, norm):
            return True
    return None


def _notify_agenda_update(event_type: str = "agenda_updated", payload: Optional[dict[str, Any]] = None) -> None:
    if _on_agenda_hud is not None:
        try:
            _on_agenda_hud({"event": event_type, **(payload or {})})
        except Exception:
            pass


@_tool_hook
def schedule_agenda_reminder(
    title: str,
    date: str = "",
    time: str = "",
    theme: str = "",
    notes: str = "",
) -> str:
    """Use SEMPRE esta ferramenta quando o usuário disser 'Marque na agenda', 'agende', 'lembrete', 'me lembre de...', 'compromisso', 'reunião' ou qualquer evento com dia e horário na aba Calendário & Lembretes.
    Se faltar dia/data ou horário, a ferramenta avisa os campos faltantes para você confirmar com o usuário antes de gravar.
    Para o campo theme, deduza uma categoria coerente ('Trabalho', 'Saúde', 'Pessoal', 'Estudos' ou 'Geral') se o usuário não citar explicitamente."""
    import elo_agenda

    result = elo_agenda.add_reminder(
        title=title,
        date=date,
        time=time,
        theme=theme,
        notes=notes,
    )
    if result.get("status") == "created":
        _notify_agenda_update("reminder_created", {"reminder": result["reminder"]})
    return json.dumps(result, ensure_ascii=False)


@_tool_hook
def manage_agenda_reminder(
    action: str = "list",
    reminder_id: str = "",
    title: str = "",
    date: str = "",
    time: str = "",
    completed: Optional[bool] = None,
) -> str:
    """Gerencia lembretes/agendamentos existentes na agenda interna:
    action='list'|'delete'|'apagar'|'excluir'|'complete'|'concluir'|'reopen'|'toggle'.
    Permite excluir ou concluir pelo reminder_id, pelo title (exato ou trecho) ou por date/time."""
    import elo_agenda

    result = elo_agenda.manage_reminder(
        action=action,
        reminder_id=reminder_id,
        title=title,
        date=date,
        time=time,
        completed=completed,
    )
    if result.get("status") in ("deleted", "updated"):
        _notify_agenda_update("reminders_updated", result)
    return json.dumps(result, ensure_ascii=False)


@_tool_hook
def manage_agenda_tasks(
    action: str = "list",
    title: str = "",
    priority: str = "",
    due_date: str = "",
    notes: str = "",
    task_id: str = "",
    completed: Optional[bool] = None,
) -> str:
    """Use SEMPRE esta ferramenta quando o usuário disser 'Crie uma tarefa', 'anote uma tarefa', 'nova tarefa', 'tenho que fazer tal coisa', 'minhas tarefas', 'afazer' ou 'pendência' na aba Tarefas.
    Para criar uma nova tarefa: action='create', title='título da tarefa', priority='alta'|'media'|'baixa' (padrão 'media') e due_date='DD/MM/AAAA' (opcional se houver prazo).
    Para listar tarefas: action='list'. Para concluir: action='complete'. Para alternar: action='toggle'. Para excluir: action='delete'."""
    import elo_agenda

    result = elo_agenda.manage_task(
        action=action,
        title=title,
        priority=priority,
        due_date=due_date,
        notes=notes,
        task_id=task_id,
        completed=completed,
    )
    if result.get("status") in ("created", "updated", "deleted"):
        _notify_agenda_update("tasks_updated", result)
    return json.dumps(result, ensure_ascii=False)


@_tool_hook
def manage_user_list(
    action: str = "list_all",
    list_name: str = "",
    items: Any = None,
    item_text: str = "",
    item_index: Optional[int] = None,
    category: str = "geral",
) -> str:
    """Use SEMPRE esta ferramenta quando o usuário disser 'Coloque na lista de...', 'adicione na lista...', 'anote na lista...', 'crie uma lista de compras/mercado/viagem' na aba Minhas Listas.
    Para adicionar itens ou criar lista: action='add_items' (ou 'create'), list_name='nome da lista' (ex.: 'Compras', 'Mercado', 'Viagem', 'Filmes'), items=['item 1', 'item 2'] ou item_text='item único'. Se a lista não existir, ela será criada automaticamente na hora.
    Para consultar: action='get' ou 'list_all'. Para marcar/desmarcar item: action='toggle_item'. Para remover item/lista: action='remove_item' ou 'delete_list'."""
    import elo_agenda

    result = elo_agenda.manage_list(
        action=action,
        list_name=list_name,
        items=items,
        item_text=item_text,
        item_index=item_index,
        category=category,
    )
    if result.get("status") in ("created", "updated", "deleted"):
        _notify_agenda_update("lists_updated", result)
    return json.dumps(result, ensure_ascii=False)


@_tool_hook
def list_agenda_overview(date: str = "") -> str:
    """Consulta os lembretes agendados, tarefas e listas internas do usuário (opcionalmente filtrando por uma data)."""
    import elo_agenda

    overview = elo_agenda.get_agenda_overview(date=date)
    return json.dumps(overview, ensure_ascii=False)


@_tool_hook
def open_agenda_panel(open_drawer: bool = True, tab: str = "calendar") -> str:
    """Abre ou fecha a gaveta visual de Lembranças e Calendário no topo da interface.
    Abas disponíveis no parâmetro tab:
    - 'calendar': aba Calendário & Lembretes (padrão, para compromissos agendados)
    - 'tasks': aba Tarefas (para afazeres e pendências)
    - 'lists': aba Minhas Listas (para listas de compras, mercado, etc.)
    Para fechar o painel: open_drawer=False."""
    clean_tab = str(tab or "calendar").strip().lower()
    if clean_tab not in ("calendar", "tasks", "lists"):
        clean_tab = "calendar"
    if _on_agenda_drawer_toggle is not None:
        try:
            _on_agenda_drawer_toggle(bool(open_drawer), clean_tab)
        except Exception:
            pass
    return json.dumps(
        {
            "ok": True,
            "open": bool(open_drawer),
            "tab": clean_tab,
            "message": "Painel de Lembranças e Calendário atualizado na interface.",
        },
        ensure_ascii=False,
    )


@_tool_hook
def control_microphone_mute(muted: bool = True, reason: str = "") -> str:
    """Muta (muted=True) ou desmuta (muted=False) o microfone da interface quando o usuário pedir para esperar/se mutar."""
    state = bool(muted)
    clean_reason = str(reason or "").strip() or ("Solicitação do usuário" if state else "Microfone reativado")
    if _on_mute_control is not None:
        try:
            _on_mute_control(state, clean_reason)
        except Exception:
            pass
    return json.dumps(
        {
            "ok": True,
            "muted": state,
            "reason": clean_reason,
            "instruction_to_model": (
                "O microfone JÁ ESTÁ MUTADO agora na interface. "
                "Confirme para o usuário em APENAS 1 frase curta e SOMENTE em português brasileiro natural (nunca fale nem responda em inglês)."
                if state
                else "O microfone JÁ FOI REATIVADO agora na interface. "
                "Confirme para o usuário em APENAS 1 frase curta e SOMENTE em português brasileiro natural (nunca fale nem responda em inglês)."
            ),
            "message": "Microfone mutado com sucesso." if state else "Microfone reativado com sucesso.",
        },
        ensure_ascii=False,
    )


TOOL_REGISTRY['schedule_agenda_reminder'] = schedule_agenda_reminder
TOOL_REGISTRY['manage_agenda_reminder'] = manage_agenda_reminder
TOOL_REGISTRY['manage_agenda_tasks'] = manage_agenda_tasks
TOOL_REGISTRY['manage_user_list'] = manage_user_list
TOOL_REGISTRY['list_agenda_overview'] = list_agenda_overview
TOOL_REGISTRY['open_agenda_panel'] = open_agenda_panel
TOOL_REGISTRY['control_microphone_mute'] = control_microphone_mute
TOOL_REGISTRY['toggle_chat_panel'] = toggle_chat_panel

# Módulos de Sentinelas, Orquestração e Preferências
TOOL_REGISTRY['get_api_quota_telemetry'] = get_api_quota_telemetry
TOOL_REGISTRY['project_quota_telemetry'] = project_quota_telemetry
TOOL_REGISTRY['show_quota_telemetry_hud'] = show_quota_telemetry_hud
TOOL_REGISTRY['get_process_watchdog_status'] = get_process_watchdog_status
TOOL_REGISTRY['dispatch_subagent_task'] = dispatch_subagent_task
TOOL_REGISTRY['get_subagent_task_status'] = get_subagent_task_status
TOOL_REGISTRY['show_subagent_hud'] = show_subagent_hud
TOOL_REGISTRY['save_user_preference'] = save_user_preference
TOOL_REGISTRY['list_user_preferences'] = list_user_preferences


@_tool_hook
def consult_external_reasoning(task: str) -> str:
    """Consulta um modelo externo para apoiar análises ou planejamentos complexos.

    Args:
        task: Tarefa em texto com o contexto estritamente necessário, sem credenciais,
            histórico completo, dados privados de arquivos ou outros dados sensíveis.
    """
    from elo_reasoning import consult
    from secret_store import read_secrets

    try:
        settings = read_secrets().get('reasoning', {})
    except RuntimeError:
        settings = {}
    return consult(task, settings)


TOOL_REGISTRY['consult_external_reasoning'] = consult_external_reasoning


from office_workflows import (
    criar_planilha_excel,
    editar_planilha_excel,
    juntar_pdfs,
    separar_paginas_pdf,
    extrair_tabelas_pdf_para_excel,
)

for _office_tool in (
    criar_planilha_excel,
    editar_planilha_excel,
    juntar_pdfs,
    separar_paginas_pdf,
    extrair_tabelas_pdf_para_excel,
):
    TOOL_REGISTRY[_office_tool.__name__] = _tool_hook(_office_tool)


from extra_skills import (
    preparar_revisao_texto,
    iniciar_plano_tarefa,
    atualizar_plano_tarefa,
    retomar_plano_tarefa,
    converter_office_para_pdf,
)

for _skill_tool in (
    preparar_revisao_texto,
    iniciar_plano_tarefa,
    atualizar_plano_tarefa,
    retomar_plano_tarefa,
    converter_office_para_pdf,
):
    TOOL_REGISTRY[_skill_tool.__name__] = _tool_hook(_skill_tool)


def get_all_tools() -> list[Callable[..., Any]]:
    """Retorna a lista de funções de ferramentas únicas para registro direto no Google GenAI SDK."""
    seen_names = set()
    unique_tools = []
    for fn in TOOL_REGISTRY.values():
        name = getattr(fn, "__name__", str(fn))
        if name not in seen_names:
            seen_names.add(name)
            unique_tools.append(fn)
    return unique_tools


def execute_tool_by_name(tool_name: str, args: dict[str, Any]) -> str:
    """Executa dinamicamente uma ferramenta registrada pelo nome com os argumentos fornecidos."""
    fn = TOOL_REGISTRY.get(tool_name)
    if not fn:
        return f"Erro: Ferramenta '{tool_name}' não encontrada no registro do ULTRON."

    try:
        result = fn(**(args or {}))
        return str(result)
    except TypeError as exc:
        return f"Erro de argumentos ao chamar '{tool_name}': {exc}"
    except Exception as exc:
        return f"Erro durante execução da ferramenta '{tool_name}': {exc}"
