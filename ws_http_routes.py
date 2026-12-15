"""Rotas HTTP comuns aos servidores com e sem frontend compilado."""

from http.server import BaseHTTPRequestHandler
from types import ModuleType


def dispatch_get(handler: BaseHTTPRequestHandler, server: ModuleType) -> bool:
    path = handler.path.split("?", 1)[0]
    if path == "/api/second-brain/status":
        server._handle_api_second_brain_status(handler)
        return True
    if path == "/api/second-brain/oauth-callback":
        server._handle_api_second_brain_oauth_callback(handler)
        return True
    if path == "/api/update/check":
        server._handle_api_update_check(handler)
        return True
    if path in ("/api/holographic/telemetry", "/api/holographic/family", "/api/holographic/catalog"):
        server._handle_holographic(handler)
        return True
    if path == "/api/status":
        server._handle_api_status(handler)
        return True
    if path == "/api/ui/state":
        server._handle_api_ui_state(handler, is_post=False)
        return True
    if path == "/api/config":
        server._handle_api_config(handler)
        return True
    if path == "/api/tasks":
        server._handle_api_task_queue(handler)
        return True
    if path == "/api/memory/facts":
        server._handle_api_memory_facts(handler)
        return True
    if path == "/api/memory/recent":
        server._handle_api_memory_recent(handler)
        return True
    if path == "/api/conatus":
        server._handle_api_conatus(handler)
        return True
    if path == "/api/mcp/presets":
        server._handle_api_mcp_presets(handler)
        return True
    if path == "/api/mcp/registry/search":
        server._handle_api_mcp_registry_search(handler)
        return True
    if path == "/api/mcp/image":
        server._handle_api_mcp_image(handler)
        return True
    if path == "/api/google/status":
        server._handle_api_google_status(handler)
        return True
    if path == "/api/diary":
        server._handle_api_diary_list(handler)
        return True
    if path == "/api/diary/note":
        server._handle_api_diary_note(handler)
        return True
    if server._dispatch_agenda_get(handler, path):
        return True
    if path == "/api/music/list":
        server._handle_api_music_list(handler)
        return True
    if path == "/api/music/state":
        server._handle_api_music_state(handler, is_post=False)
        return True
    if path == "/api/music/stream":
        server._handle_api_music_stream(handler)
        return True
    if path == "/api/doctor/report":
        server._handle_api_doctor_report(handler)
        return True
    return False


def dispatch_post(handler: BaseHTTPRequestHandler, server: ModuleType) -> bool:
    path = handler.path.split("?", 1)[0]
    if path == "/api/second-brain/connect":
        server._handle_api_second_brain_connect(handler)
        return True
    if path == "/api/second-brain/pull":
        server._handle_api_second_brain_pull(handler)
        return True
    if path == "/api/second-brain/sync":
        server._handle_api_second_brain_sync(handler)
        return True
    if path == "/api/second-brain/disconnect":
        server._handle_api_second_brain_disconnect(handler)
        return True
    if path == "/api/update/apply":
        server._handle_api_update_apply(handler)
        return True
    if path == "/api/config/provider-keys/import":
        server._handle_api_provider_key_import(handler)
        return True
    for action in ("activate", "remove", "test"):
        if path == f"/api/config/provider-keys/{action}":
            server._handle_api_provider_key_action(handler, action)
            return True
    if path == "/api/config":
        server._handle_api_config_save(handler)
        return True
    if path == "/api/config/reasoning/test-key":
        server._handle_api_reasoning_test_key(handler)
        return True
    if path == "/api/mcp/test":
        server._handle_api_mcp_test(handler)
        return True
    if path == "/api/mcp/presets/install":
        server._handle_api_mcp_preset_install(handler)
        return True
    if path == "/api/mcp/registry/install":
        server._handle_api_mcp_registry_install(handler)
        return True
    if path == "/api/config/sync-bionic":
        server._handle_api_config_sync_bionic(handler)
        return True
    if path == "/api/config/test-key":
        server._handle_api_config_test_key(handler)
        return True
    if path == "/api/config/keys/add":
        server._handle_api_config_keys_add(handler)
        return True
    if path == "/api/config/keys/activate":
        server._handle_api_config_keys_activate(handler)
        return True
    if path == "/api/config/keys/remove":
        server._handle_api_config_keys_remove(handler)
        return True
    if path == "/api/config/keys/test":
        server._handle_api_config_test_key(handler)
        return True
    if path == "/api/config/geocode":
        server._handle_api_config_geocode(handler)
        return True
    if path == "/api/config/weather/test":
        server._handle_api_config_weather_test(handler)
        return True
    if path == "/api/mute":
        server._handle_api_mute(handler)
        return True
    if path == "/api/chat":
        server._handle_api_chat(handler)
        return True
    if path == "/api/voice-preview":
        server._handle_api_voice_preview(handler)
        return True
    if path == "/api/tts":
        server._handle_api_tts(handler)
        return True
    if path == "/api/diary/open-folder":
        server._handle_api_diary_open_folder(handler)
        return True
    if path == "/api/diary/delete":
        server._handle_api_diary_delete(handler)
        return True
    if server._dispatch_agenda_post(handler, path):
        return True
    if path == "/api/music/open-folder":
        server._handle_api_music_open_folder(handler)
        return True
    if path == "/api/music/pick-folder":
        server._handle_api_music_pick_folder(handler)
        return True
    if path == "/api/music/load-folder":
        server._handle_api_music_load_folder(handler)
        return True
    if path in ("/api/music/action", "/api/media/action"):
        server._handle_api_music_action(handler)
        return True
    if path == "/api/music/next":
        server._handle_api_music_next(handler)
        return True
    if path == "/api/music/prev":
        server._handle_api_music_prev(handler)
        return True
    if path == "/api/music/state":
        server._handle_api_music_state(handler, is_post=True)
        return True
    if path == "/api/vision/toggle":
        server._handle_api_vision_toggle(handler)
        return True
    if path in ("/api/camera/toggle", "/api/vision/camera"):
        server._handle_api_camera_toggle(handler)
        return True
    if path == "/api/open-external-url":
        server._handle_api_open_external_url(handler)
        return True
    if path == "/api/tasks":
        server._handle_api_task_queue(handler)
        return True
    if path == "/api/memory/facts":
        server._handle_api_memory_facts(handler)
        return True
    if path == "/api/memory/import":
        server._handle_api_memory_import(handler)
        return True
    if path == "/api/app/remote-start":
        server._handle_api_app_remote_start(handler)
        return True
    if path == "/api/app/dependencies":
        server._handle_api_app_dependencies(handler)
        return True
    if path == "/api/app/installer":
        server._handle_api_app_installer(handler)
        return True
    if path == "/api/app/desktop-shortcut":
        server._handle_api_desktop_shortcut(handler)
        return True
    if path == "/api/app/client-closed":
        server._handle_api_client_closed(handler)
        return True
    if path == "/api/doctor/run":
        server._handle_api_doctor_run(handler)
        return True
    if path == "/api/ui/state":
        server._handle_api_ui_state(handler, is_post=True)
        return True
    return False
