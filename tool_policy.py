"""Opt-in de capacidades. Não é sandbox para terminal ou MCP de terceiros."""
import inspect
from enum import Enum
from pathlib import Path


class RiskLevel(str, Enum):
    SAFE = 'safe'
    NEEDS_APPROVAL = 'approval'
    BLOCKED = 'blocked'


_AUTONOMOUS_SAFE = {
    'get_current_time', 'search_diary_notes', 'get_memory_status', 'recall_memory',
    'list_agenda_overview', 'get_agenda_overview', 'list_cron_jobs',
    'check_background_job', 'get_telegram_gateway_status',
}
_AUTONOMOUS_BLOCKED = {
    'run_command', 'run_powershell', 'run_python_code', 'start_background_job',
    'delete_file', 'delete_file_or_folder', 'delete_diary_entry',
    'mcp_call_tool', 'mcp_list_tools', 'rollback_checkpoint',
}


def evaluate_autonomous_tool(tool_name: str, args: dict | None = None) -> RiskLevel:
    """Classify tools for unattended runs; unknown tools fail closed to approval."""
    name = str(tool_name or '').strip()
    if name in _AUTONOMOUS_BLOCKED or name.startswith('delete_'):
        return RiskLevel.BLOCKED
    if name in _AUTONOMOUS_SAFE:
        return RiskLevel.SAFE
    return RiskLevel.NEEDS_APPROVAL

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
    'get_file_action_status', 'cancel_file_action_plan',
    'open_settings_panel', 'close_settings_panel', 'update_panel_settings', 'get_ui_panel_state', 'consult_elo_manual', 'run_elo_doctor',
    'schedule_agenda_reminder', 'manage_agenda_reminder', 'manage_agenda_tasks', 'manage_user_list',
    'list_agenda_overview', 'open_agenda_panel', 'control_microphone_mute', 'toggle_mic_anti_return', 'toggle_chat_panel',
    'open_chrome_chatgpt_extension', 'preparar_revisao_texto',
    'get_telegram_gateway_status', 'list_cron_jobs', 'check_background_job', 'cancel_background_job',
}
GROUPS = {
    'files': {'preview_and_open_local_file', 'create_file', 'create_document', 'create_presentation', 'trim_video_clip',
              'create_folder', 'move_or_rename', 'copy_file_or_folder',
              'delete_file_or_folder', 'delete_file', 'undo_file_operation', 'list_desktop',
              'get_desktop_path', 'read_file', 'write_file', 'replace_in_file',
              'list_directory', 'rollback_checkpoint', 'list_checkpoints', 'criar_planilha_excel', 'editar_planilha_excel', 'juntar_pdfs', 'separar_paginas_pdf', 'extrair_tabelas_pdf_para_excel', 'iniciar_plano_tarefa',
              'atualizar_plano_tarefa', 'retomar_plano_tarefa', 'converter_office_para_pdf',
              'list_learned_skills', 'save_learned_skill', 'refine_learned_skill', 'create_skill_bundle'},
    'terminal': {'run_command', 'run_powershell', 'run_python_code', 'start_background_job'},
    'internet': {'consult_external_reasoning', 'get_weather_and_project', 'get_sports_scoreboard',
                 'search_and_project_image', 'read_and_project_news',
                 'fetch_url', 'search_web', 'summarize_youtube_video', 'generate_image', 'search_app_store',
                 'review_current_conversation_for_learning',
                 'configure_telegram', 'start_telegram_gateway', 'stop_telegram_gateway',
                 'meta_send_dm', 'meta_reply_comment', 'meta_publish_post',
                 'parse_cron_schedule', 'add_cron_job', 'remove_cron_job',
                 'sync_face_database'},
    'computer': {'open_system_target', 'open_application', 'close_application',
                 'minimize_application', 'maximize_application', 'restore_application',
                 'computer_minimize_window', 'computer_maximize_window', 'computer_restore_window',
                 'control_windows_brightness',
                 'get_system_info', 'get_pc_hardware_telemetry',
                 'toggle_camera_vision', 'toggle_screen_vision',
                 'register_face', 'identify_face_on_camera', 'list_known_faces', 'forget_face',
                 'delegate_task'},
    'browser': {'open_browser_url'},
    'media': {'play_music', 'control_music', 'skip_to_next_song',
              'skip_to_previous_song', 'repeat_current_song',
              'get_current_song_info', 'set_music_volume', 'get_music_volume',
              'list_available_songs', 'load_music_folder',
              'control_media_playback'},
}

# Tools with no side effects that may be called by an autonomous runtime.
# The allowlist is deliberately narrow; every other capability requires a
# human-operated session, even when its normal category permission is enabled.
AUTONOMOUS_READ_ONLY = {
    'get_current_time', 'get_api_quota_telemetry', 'get_conatus_status',
    'get_process_watchdog_status', 'get_memory_status', 'get_system_info',
    'get_pc_hardware_telemetry', 'list_checkpoints', 'list_cron_jobs',
    'get_telegram_gateway_status', 'get_ui_panel_state', 'list_agenda_overview',
}

GROUP_LABELS = {
    'files': 'Arquivos',
    'internet': 'Internet e pesquisa',
    'browser': 'Navegador',
    'computer': 'Controle do computador',
    'terminal': 'Terminal e código',
    'media': 'Mídia local',
    'local': 'Funções locais',
    'mcp': 'Servidores MCP externos',
    'blocked': 'Sem permissão mapeada',
}


def get_capability_catalog(permissions=None):
    """Return registered ULTRON tools with their permission group and current state."""
    if permissions is None:
        import elo_config
        permissions = elo_config._read_config_json().get('permissions', {})
    from elo_tools import get_all_tools

    catalog = []
    for tool in get_all_tools():
        name = getattr(tool, '__name__', str(tool))
        if name in ('mcp_list_tools', 'mcp_call_tool'):
            group = 'mcp'
            state = 'external'
        elif name in SAFE_LOCAL:
            group = 'local'
            state = 'available'
        else:
            group = ('browser' if name.startswith('browser_') else
                     'computer' if name.startswith('computer_') else
                     next((key for key, names in GROUPS.items() if name in names), None))
            state = 'allowed' if group and permissions.get(group) is True else ('denied' if group else 'blocked')
        doc = inspect.getdoc(tool) or ''
        description = next((line.strip() for line in doc.splitlines() if line.strip()), '')[:240]
        catalog.append({
            'name': name,
            'group': group or 'blocked',
            'group_label': GROUP_LABELS[group or 'blocked'],
            'state': state,
            'description': description,
        })
    catalog.sort(key=lambda item: (item['group_label'], item['name']))
    counts = {}
    for item in catalog:
        counts[item['group']] = counts.get(item['group'], 0) + 1
    return {
        'total': len(catalog),
        'counts': counts,
        'permissions': {name: permissions.get(name) is True for name in GROUPS},
        'tools': catalog,
    }


def evaluate_tool(name, autonomous=False):
    """Return a fail-closed decision for a normal or autonomous tool call."""
    tool_name = str(name or '')
    if autonomous:
        if tool_name in {'run_command', 'run_powershell', 'run_python_code'}:
            return {'decision': 'blocked', 'reason': 'Execução de terminal é bloqueada no modo autônomo.'}
        if tool_name not in AUTONOMOUS_READ_ONLY:
            return {'decision': 'blocked', 'reason': 'Esta ferramenta exige uma sessão operada pelo usuário.'}
    denial = check_tool(tool_name)
    if denial:
        return {'decision': 'blocked', 'reason': denial}
    return {'decision': 'allowed', 'reason': ''}


def check_tool(name, autonomous=False):
    if autonomous:
        decision = evaluate_tool(name, autonomous=True)
        if decision['decision'] != 'allowed':
            return f"Erro: {decision['reason']}"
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
