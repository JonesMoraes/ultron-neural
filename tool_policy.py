"""Opt-in de capacidades. Não é sandbox para terminal ou MCP de terceiros."""
from pathlib import Path

SAFE_LOCAL = {
    'end_conversation', 'project_blackboard', 'close_blackboard', 'close_visual_projection',
    'project_planetary_map', 'close_planetary_map', 'adjust_planetary_zoom',
    'get_api_quota_telemetry', 'project_quota_telemetry', 'show_quota_telemetry_hud', 'get_process_watchdog_status',
    'dispatch_subagent_task', 'get_subagent_task_status', 'show_subagent_hud', 'save_user_preference', 'list_user_preferences',
    'get_conatus_status', 'express_feeling', 'record_diary_entry', 'delete_diary_entry',
    'search_diary_notes', 'toggle_diary_drawer', 'open_diary_drawer', 'navigate_diary', 'send_chat_message',
    'get_current_time', 'project_celestial_body', 'recall_memory',
    'get_memory_status', 'compact_memory_now', 'toggle_face_morph',
    'reset_orb_to_normal', 'get_projection_catalog',
    'control_holographic_workspace', 'project_visualization',
    'get_latest_uploaded_document',
    'open_settings_panel', 'close_settings_panel', 'update_panel_settings', 'get_ui_panel_state', 'consult_elo_manual', 'run_elo_doctor',
    'schedule_agenda_reminder', 'manage_agenda_reminder', 'manage_agenda_tasks', 'manage_user_list',
    'list_agenda_overview', 'open_agenda_panel', 'control_microphone_mute', 'toggle_mic_anti_return', 'toggle_chat_panel',
    'open_chrome_chatgpt_extension', 'preparar_revisao_texto',
}
GROUPS = {
    'files': {'preview_and_open_local_file', 'create_file', 'create_document', 'create_presentation', 'trim_video_clip',
              'create_folder', 'move_or_rename', 'copy_file_or_folder',
              'delete_file_or_folder', 'delete_file', 'list_desktop',
              'get_desktop_path', 'read_file', 'write_file', 'replace_in_file',
              'list_directory', 'criar_planilha_excel', 'editar_planilha_excel', 'juntar_pdfs', 'separar_paginas_pdf', 'extrair_tabelas_pdf_para_excel', 'iniciar_plano_tarefa',
              'atualizar_plano_tarefa', 'retomar_plano_tarefa', 'converter_office_para_pdf'},
    'terminal': {'run_command', 'run_powershell', 'run_python_code'},
    'internet': {'consult_external_reasoning', 'get_weather_and_project', 'get_sports_scoreboard',
                 'search_and_project_image', 'read_and_project_news',
                 'fetch_url', 'search_web', 'summarize_youtube_video', 'generate_image', 'play_spotify', 'search_app_store'},
    'computer': {'open_system_target', 'open_application', 'close_application',
                 'minimize_application', 'maximize_application', 'restore_application',
                 'computer_minimize_window', 'computer_maximize_window', 'computer_restore_window',
                 'get_system_info', 'get_pc_hardware_telemetry',
                 'toggle_camera_vision', 'toggle_screen_vision'},
    'browser': {'open_browser_url', 'search_app_store'},
    'media': {'play_music', 'control_music', 'skip_to_next_song',
              'skip_to_previous_song', 'repeat_current_song',
              'get_current_song_info', 'set_music_volume', 'get_music_volume',
              'list_available_songs', 'load_music_folder',
              'control_media_playback', 'register_spotify_playlist',
              'favorite_current_music', 'create_spotify_playlist',
              'spotify_cli_action', 'open_microsoft_store_spotify'},
}

def check_tool(name):
    import elo_config
    if name in ('mcp_list_tools', 'mcp_call_tool'):
        # Runtime checks the selected server's current enabled flag before spawn.
        # Native permission groups do not sandbox external MCP processes.
        return None
    if name in SAFE_LOCAL:
        return None
    group = ('browser' if name.startswith('browser_') else
             'computer' if name.startswith('computer_') else
             next((key for key, names in GROUPS.items() if name in names), None))
    if group is None:
        return 'Erro: ferramenta não autorizada nesta edição.'
    permissions = elo_config._read_config_json()['permissions']
    if permissions.get(group) is not True:
        return f'Erro: habilite explicitamente a permissão {group} nas configurações.'
    return None

def authorize_path(path):
    """Resolve links antes de comparar limites, evitando escape por ../ ou symlink."""
    import elo_config
    cfg = elo_config._read_config_json()
    if cfg['permissions'].get('files') is not True:
        raise PermissionError('Acesso a arquivos não habilitado.')
    target = Path(path).expanduser().resolve()
    allowed = cfg.get('allowed_paths', [])
    if not allowed:
        return target
    for root in allowed:
        boundary = Path(root).expanduser().resolve()
        if target.is_relative_to(boundary):
            return target
    raise PermissionError('Caminho fora das pastas autorizadas.')
