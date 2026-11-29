import './action-effects.css';

export type ActionEffectIntensity = 'low' | 'medium' | 'high';

export interface ActionEffectsPreferences {
  enabled: boolean;
  intensity: ActionEffectIntensity;
  show_filename: boolean;
}

export interface FileActionEffectPayload {
  id?: string;
  event?: 'action.started' | 'action.succeeded' | 'action.failed' | string;
  action?:
    | 'create_file'
    | 'create_document'
    | 'create_folder'
    | 'move'
    | 'copy'
    | 'rename'
    | 'delete'
    | 'batch'
    | 'read_file'
    | 'edit_file'
    | 'search_web'
    | 'search_image'
    | 'run_command'
    | 'open_app'
    | 'computer_action'
    | 'play_music'
    | 'media_stop'
    | 'diary_memory'
    | 'system_diag'
    | 'agenda_open'
    | 'agenda_close'
    | 'agenda_schedule'
    | 'agenda_task'
    | 'list_create'
    | 'list_update'
    | 'settings_open'
    | 'settings_fill'
    | 'settings_close'
    | 'mic_mute'
    | 'mic_unmute'
    | 'vision_open'
    | 'vision_close'
    | 'hologram_open'
    | 'face_open'
    | 'module_close'
    | 'chat_open'
    | 'chat_close'
    | 'face_close'
    | 'orb_reset'
    | 'call_end'
    | 'camera_vision'
    | 'screen_vision'
    | 'screen_capture'
    | 'music_next'
    | 'music_prev'
    | 'music_pause'
    | 'music_like'
    | 'music_unlike'
    | 'music_shuffle'
    | 'music_repeat'
    | 'playlist_add'
    | 'music_volume'
    | 'music_hud_close'
    | 'memory_learn'
    | 'memory_recall'
    | 'clock_time'
    | 'image_generate'
    | 'mcp_tool'
    | 'diary_open'
    | 'diary_close'
    | 'weather_info'
    | 'sports_score'
    | 'news_feed'
    | 'hardware_telemetry'
    | 'servers_telemetry'
    | string;
  kind?: string;
  name?: string;
  old_name?: string;
  count?: number;
  timestamp?: string;
  bypassBurst?: boolean;
}

export interface MotionTokenSpec {
  enterMs: number;
  holdMs: number;
  exitMs: number;
  travelPx: number;
  glowAlpha: number;
  maxConcurrent: number;
}

export const ACTION_EFFECT_MOTION_TOKENS: Record<ActionEffectIntensity, MotionTokenSpec> = {
  low: {
    enterMs: 260,
    holdMs: 1200,
    exitMs: 320,
    travelPx: 9,
    glowAlpha: 0.45,
    maxConcurrent: 3,
  },
  medium: {
    enterMs: 340,
    holdMs: 1650,
    exitMs: 420,
    travelPx: 16,
    glowAlpha: 0.78,
    maxConcurrent: 6,
  },
  high: {
    enterMs: 400,
    holdMs: 2050,
    exitMs: 480,
    travelPx: 24,
    glowAlpha: 1.0,
    maxConcurrent: 8,
  },
};

const KICKER_LABELS: Record<string, string> = {
  create_file: 'Arquivo criado',
  create_document: 'Documento',
  create_folder: 'Pasta criada',
  move: 'Movido',
  copy: 'Copiado',
  rename: 'Renomeado',
  delete: 'Removido',
  batch: 'Lote organizado',
  read_file: 'Arquivo lido',
  edit_file: 'Arquivo editado',
  search_web: 'Web consultada',
  search_image: 'Imagem projetada',
  run_command: 'Comando executado',
  open_app: 'Programa aberto',
  computer_action: 'Tela acionada',
  play_music: 'Mídia acionada',
  media_stop: 'Mídia pausada',
  diary_memory: 'Memória salva',
  system_diag: 'Sistema verificado',
  agenda_open: 'Agenda aberta',
  agenda_close: 'Agenda fechada',
  agenda_schedule: 'Lembrete agendado',
  agenda_task: 'Tarefa atualizada',
  list_create: 'Lista criada',
  list_update: 'Lista atualizada',
  settings_open: 'Painel aberto',
  settings_fill: 'Painel preenchido',
  settings_close: 'Painel fechado',
  mic_mute: 'Microfone mutado',
  mic_unmute: 'Microfone ativo',
  vision_open: 'Visão ativa',
  vision_close: 'Visão encerrada',
  hologram_open: 'Holograma ativo',
  face_open: 'Modo Rosto ativo',
  module_close: 'Módulo fechado',
  chat_open: 'Chat aberto',
  chat_close: 'Chat recolhido',
  face_close: 'Rosto desativado',
  orb_reset: 'Orbe restaurado',
  call_end: 'Sessão encerrada',
  camera_vision: 'Câmera ativa',
  screen_vision: 'Visão de tela',
  screen_capture: 'Captura de tela',
  music_next: 'Próxima faixa',
  music_prev: 'Faixa anterior',
  music_pause: 'Música pausada',
  music_like: 'Música curtida',
  music_unlike: 'Curtida removida',
  music_shuffle: 'Modo aleatório',
  music_repeat: 'Modo repetir',
  playlist_add: 'Fila & Playlist',
  music_volume: 'Volume ajustado',
  music_hud_close: 'Player recolhido',
  memory_learn: 'Aprendizado salvo',
  memory_recall: 'Memória consultada',
  clock_time: 'Horário oficial',
  image_generate: 'Arte criada',
  mcp_tool: 'MCP acionado',
  diary_open: 'Diário neural',
  diary_close: 'Diário fechado',
  weather_info: 'Previsão do tempo',
  sports_score: 'Placar esportivo',
  news_feed: 'Notícias do dia',
  hardware_telemetry: 'Telemetria PC',
  servers_telemetry: 'Servidores Hermes',
};

const STREAMING_KICKERS: Record<string, string> = {
  create_file: 'Criando arquivo…',
  create_document: 'Escrevendo…',
  create_folder: 'Criando pasta…',
  move: 'Movendo…',
  copy: 'Copiando…',
  rename: 'Renomeando…',
  delete: 'Removendo…',
  read_file: 'Lendo…',
  edit_file: 'Editando…',
  search_web: 'Pesquisando…',
  search_image: 'Buscando imagem…',
  run_command: 'Executando…',
  open_app: 'Abrindo…',
  computer_action: 'Automatizando…',
  play_music: 'Sincronizando áudio…',
  media_stop: 'Pausando mídia…',
  diary_memory: 'Registrando…',
  system_diag: 'Diagnosticando…',
  agenda_open: 'Abrindo agenda…',
  agenda_close: 'Fechando agenda…',
  agenda_schedule: 'Agendando…',
  agenda_task: 'Atualizando tarefa…',
  list_create: 'Criando lista…',
  list_update: 'Organizando lista…',
  settings_open: 'Abrindo painel…',
  settings_fill: 'Preenchendo painel…',
  settings_close: 'Fechando painel…',
  mic_mute: 'Mutando microfone…',
  mic_unmute: 'Reativando microfone…',
  vision_open: 'Ativando visão…',
  vision_close: 'Desligando visão…',
  hologram_open: 'Projetando 3D…',
  face_open: 'Ativando rosto…',
  module_close: 'Fechando módulo…',
  chat_open: 'Abrindo chat…',
  chat_close: 'Recolhendo chat…',
  face_close: 'Restaurando orbe…',
  orb_reset: 'Normalizando orbe…',
  call_end: 'Encerrando sessão…',
  camera_vision: 'Ativando câmera…',
  screen_vision: 'Monitorando tela…',
  screen_capture: 'Capturando tela…',
  music_next: 'Avançando faixa…',
  music_prev: 'Voltando faixa…',
  music_pause: 'Pausando mídia…',
  music_like: 'Curtindo faixa…',
  music_unlike: 'Removendo curtida…',
  music_shuffle: 'Alternando aleatório…',
  music_repeat: 'Ajustando repetição…',
  playlist_add: 'Atualizando playlist…',
  music_volume: 'Calibrando volume…',
  music_hud_close: 'Recolhendo player…',
  memory_learn: 'Consolidando memória…',
  memory_recall: 'Lembrando…',
  clock_time: 'Consultando hora…',
  image_generate: 'Gerando arte IA…',
  mcp_tool: 'Conectando MCP…',
  diary_open: 'Abrindo diário…',
  diary_close: 'Fechando diário…',
  weather_info: 'Consultando clima…',
  sports_score: 'Consultando placar…',
  news_feed: 'Carregando notícias…',
  hardware_telemetry: 'Lendo telemetria…',
  servers_telemetry: 'Consultando servidores…',
};

const ACTION_FALLBACK_NAMES: Record<string, string> = {
  create_folder: 'pasta',
  search_web: 'consulta web',
  search_image: 'imagem',
  run_command: 'terminal',
  open_app: 'aplicativo',
  computer_action: 'controle PC',
  play_music: 'áudio',
  media_stop: 'mídia pausada',
  diary_memory: 'registro',
  system_diag: 'diagnóstico',
  agenda_open: 'agenda',
  agenda_close: 'fechar agenda',
  agenda_schedule: 'lembrete',
  agenda_task: 'tarefa',
  list_create: 'nova lista',
  list_update: 'lista',
  settings_open: 'painel',
  settings_fill: 'configurações',
  settings_close: 'fechar painel',
  mic_mute: 'microfone mudo',
  mic_unmute: 'microfone ativo',
  vision_open: 'visão ao vivo',
  vision_close: 'visão encerrada',
  hologram_open: 'projeção 3D',
  face_open: 'rosto neural',
  module_close: 'recolher painel',
  chat_open: 'expand',
  chat_close: 'collapse',
  face_close: 'retorno ao orbe',
  orb_reset: 'orbe normal',
  call_end: 'chamada finalizada',
  camera_vision: 'visão óptica',
  screen_vision: 'desktop ao vivo',
  screen_capture: 'screenshot',
  music_next: 'próxima faixa',
  music_prev: 'faixa anterior',
  music_pause: 'música pausada',
  music_like: 'favorita na biblioteca',
  music_unlike: 'removida das favoritas',
  music_shuffle: 'modo aleatório',
  music_repeat: 'repetir faixa',
  playlist_add: 'playlist & fila',
  music_volume: 'volume',
  music_hud_close: 'mini player de música',
  memory_learn: 'memória neural',
  memory_recall: 'memória & diário',
  clock_time: 'horário atual',
  image_generate: 'arte gerada',
  mcp_tool: 'servidor MCP',
  diary_open: 'gaveta de notas',
  diary_close: 'notas recolhidas',
  weather_info: 'clima local',
  sports_score: 'jogos ao vivo',
  news_feed: 'manchetes',
  hardware_telemetry: 'hardware local',
  servers_telemetry: 'servidores locais',
};

const SUPPORTED_ACTIONS = new Set([
  'create_file',
  'create_document',
  'create_folder',
  'move',
  'copy',
  'rename',
  'delete',
  'batch',
  'read_file',
  'edit_file',
  'search_web',
  'search_image',
  'run_command',
  'open_app',
  'computer_action',
  'play_music',
  'media_stop',
  'diary_memory',
  'system_diag',
  'agenda_open',
  'agenda_close',
  'agenda_schedule',
  'agenda_task',
  'list_create',
  'list_update',
  'settings_open',
  'settings_fill',
  'settings_close',
  'mic_mute',
  'mic_unmute',
  'vision_open',
  'vision_close',
  'hologram_open',
  'face_open',
  'module_close',
  'chat_open',
  'chat_close',
  'face_close',
  'orb_reset',
  'call_end',
  'camera_vision',
  'screen_vision',
  'screen_capture',
  'music_next',
  'music_prev',
  'music_pause',
  'music_like',
  'music_unlike',
  'music_shuffle',
  'music_repeat',
  'playlist_add',
  'music_volume',
  'music_hud_close',
  'memory_learn',
  'memory_recall',
  'clock_time',
  'image_generate',
  'mcp_tool',
  'diary_open',
  'diary_close',
  'weather_info',
  'sports_score',
  'news_feed',
  'hardware_telemetry',
  'servers_telemetry',
]);

export function extractDisplayName(rawName: unknown, fallback = 'arquivo'): string {
  if (typeof rawName !== 'string' || !rawName.trim()) return fallback;
  const parts = rawName.trim().split(/[\\/]+/).filter(Boolean);
  if (!parts.length) return fallback;
  const leaf = parts[parts.length - 1].trim();
  if (!leaf || (leaf.length === 2 && leaf[1] === ':')) return fallback;
  return leaf.slice(0, 120);
}

function buildSvgMarkup(action: string, count: number): string {
  if (action === 'batch') {
    const dots = Math.min(8, Math.max(2, count));
    const items = Array.from({ length: dots })
      .map((_, i) => `<span class="elo-fx-batch-dot" style="animation-delay:${i * 45}ms"></span>`)
      .join('');
    return `<div class="elo-fx-batch-icons" aria-hidden="true">${items}</div>`;
  }
  if (action === 'create_document') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 2 14 8 20 8"/>
        <line class="elo-fx-doc-line l1" x1="8" y1="12" x2="16" y2="12"/>
        <line class="elo-fx-doc-line l2" x1="8" y1="15" x2="16" y2="15"/>
        <line class="elo-fx-doc-line l3" x1="8" y1="18" x2="13" y2="18"/>
        <line class="elo-fx-doc-line l4" x1="8" y1="9" x2="11" y2="9"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'create_file') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 2 14 8 20 8"/>
        <line class="elo-fx-doc-line l1" x1="8" y1="13" x2="15" y2="13"/>
        <line class="elo-fx-doc-line l2" x1="8" y1="16.5" x2="13" y2="16.5"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'create_folder') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v2H3V6z"/>
        <rect class="elo-fx-folder-front" x="3" y="8" width="18" height="12" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.14)"/>
      </svg>
    `;
  }
  if (action === 'move') {
    return `
      <svg viewBox="0 0 28 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <g class="elo-fx-move-folder">
          <path d="M12 8h4l1.5 1.5H24a1.5 1.5 0 0 1 1.5 1.5v7A1.5 1.5 0 0 1 24 19.5H12A1.5 1.5 0 0 1 10.5 18V9.5A1.5 1.5 0 0 1 12 8z"/>
        </g>
        <g class="elo-fx-move-file">
          <rect x="4" y="6" width="8" height="10" rx="1.5" fill="rgba(10, 14, 24, 0.85)"/>
          <line x1="6" y1="10" x2="10" y2="10"/>
        </g>
      </svg>
    `;
  }
  if (action === 'copy') {
    return `
      <svg viewBox="0 0 28 26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="4" y="4" width="11" height="14" rx="2"/>
        <g class="elo-fx-copy-ghost">
          <rect x="4" y="4" width="11" height="14" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.16)" stroke-dasharray="2.5 2"/>
        </g>
      </svg>
    `;
  }
  if (action === 'rename') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 20h9"/>
        <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>
      </svg>
    `;
  }
  if (action === 'read_file') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 2 14 8 20 8"/>
        <line x1="8" y1="12" x2="16" y2="12" opacity="0.55"/>
        <line x1="8" y1="16" x2="14" y2="16" opacity="0.55"/>
        <line class="elo-fx-scan-beam" x1="6" y1="10" x2="18" y2="10" stroke-width="2.1"/>
      </svg>
    `;
  }
  if (action === 'edit_file') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 20h9"/>
        <line class="elo-fx-edit-glow" x1="4" y1="20" x2="10" y2="20" stroke-width="2.2"/>
        <path class="elo-fx-edit-pen" d="M16.5 3.5a2.12 2.12 0 0 1 3 3L8 18l-4 1 1-4Z"/>
      </svg>
    `;
  }
  if (action === 'search_web') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="8.5"/>
        <ellipse cx="12" cy="12" rx="3.8" ry="8.5" opacity="0.72"/>
        <line x1="3.8" y1="12" x2="20.2" y2="12" opacity="0.65"/>
        <circle class="elo-fx-web-orbit" cx="12" cy="12" r="10.2" stroke-dasharray="6 14" opacity="0.88"/>
      </svg>
    `;
  }
  if (action === 'search_image') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="16" rx="2.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.1)"/>
        <circle class="elo-fx-img-sun" cx="8.5" cy="9.5" r="1.6"/>
        <path d="M21 15l-4.5-4.5L7 20"/>
        <line class="elo-fx-scan-beam" x1="5" y1="8" x2="19" y2="8" stroke-width="2"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'run_command') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="16" rx="2.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.08)"/>
        <polyline points="7 10 10.5 12.8 7 15.6"/>
        <line class="elo-fx-term-cursor" x1="12.5" y1="15.5" x2="17" y2="15.5" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'open_app') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M14 4h6v6"/>
        <line class="elo-fx-app-arrow" x1="11" y1="13" x2="20" y2="4"/>
        <rect x="4" y="8" width="12" height="12" rx="2.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.12)"/>
      </svg>
    `;
  }
  if (action === 'computer_action') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle class="elo-fx-click-ring" cx="9.5" cy="9.5" r="5.5" opacity="0.75"/>
        <path class="elo-fx-click-cursor" d="M9 9l10 4-4.2 1.6L13 19z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.22)"/>
      </svg>
    `;
  }
  if (action === 'play_music') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">
        <line class="elo-fx-eq-bar b1" x1="6" y1="8" x2="6" y2="18"/>
        <line class="elo-fx-eq-bar b2" x1="10" y1="5" x2="10" y2="18"/>
        <line class="elo-fx-eq-bar b3" x1="14" y1="9" x2="14" y2="18"/>
        <line class="elo-fx-eq-bar b4" x1="18" y1="6" x2="18" y2="18"/>
      </svg>
    `;
  }
  if (action === 'media_stop') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" opacity="0.65"/>
        <rect class="elo-fx-close-card" x="9" y="9" width="6" height="6" rx="1" fill="currentColor" stroke="none"/>
      </svg>
    `;
  }
  if (action === 'agenda_open') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect class="elo-fx-cal-frame" x="3" y="4.5" width="18" height="16.5" rx="2.5" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.12)"/>
        <line x1="8" y1="2.5" x2="8" y2="6.2"/>
        <line x1="16" y1="2.5" x2="16" y2="6.2"/>
        <line x1="3" y1="9.5" x2="21" y2="9.5"/>
        <circle class="elo-fx-cal-dot" cx="12" cy="14.5" r="2.2" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'agenda_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect class="elo-fx-close-card" x="3" y="4.5" width="18" height="16.5" rx="2.5" opacity="0.72"/>
        <line x1="3" y1="9.5" x2="21" y2="9.5" opacity="0.55"/>
        <path class="elo-fx-close-x" d="M9.5 13l5 5M14.5 13l-5 5" stroke-width="2.1"/>
      </svg>
    `;
  }
  if (action === 'agenda_schedule') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-bell-body" d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/>
        <path d="M13.73 21a2 2 0 0 1-3.46 0"/>
        <circle class="elo-fx-cal-dot" cx="18" cy="5.5" r="2" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'agenda_task') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3.5" y="4" width="17" height="16" rx="2.5" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.1)"/>
        <polyline class="elo-fx-check-draw" points="7.5 12 10.8 15 16.5 9" stroke-width="2.2"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'list_create' || action === 'list_update') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="4" y="3.5" width="16" height="17" rx="2.5" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.1)"/>
        <circle cx="7.5" cy="9" r="1" fill="currentColor" stroke="none"/>
        <circle cx="7.5" cy="13" r="1" fill="currentColor" stroke="none"/>
        <circle cx="7.5" cy="17" r="1" fill="currentColor" stroke="none"/>
        <line class="elo-fx-doc-line l1" x1="10.2" y1="9" x2="17" y2="9"/>
        <line class="elo-fx-doc-line l2" x1="10.2" y1="13" x2="17" y2="13"/>
        <line class="elo-fx-doc-line l3" x1="10.2" y1="17" x2="15.2" y2="17"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'settings_open' || action === 'settings_fill') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <line x1="4" y1="7" x2="20" y2="7" opacity="0.55"/>
        <line x1="4" y1="12" x2="20" y2="12" opacity="0.55"/>
        <line x1="4" y1="17" x2="20" y2="17" opacity="0.55"/>
        <circle class="elo-fx-slider-knob k1" cx="9" cy="7" r="2.2" fill="currentColor"/>
        <circle class="elo-fx-slider-knob k2" cx="15" cy="12" r="2.2" fill="currentColor"/>
        <circle class="elo-fx-slider-knob k3" cx="10" cy="17" r="2.2" fill="currentColor"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'mic_mute') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="9.5" y="3.5" width="5" height="9" rx="2.5" opacity="0.8"/>
        <path d="M6.5 11a5.5 5.5 0 0 0 11 0" opacity="0.65"/>
        <line x1="12" y1="16.5" x2="12" y2="20" opacity="0.65"/>
        <line class="elo-fx-close-x" x1="4.5" y1="4.5" x2="19.5" y2="19.5" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'mic_unmute') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="9.5" y="3.5" width="5" height="9.5" rx="2.5" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.2)"/>
        <path d="M6.5 11a5.5 5.5 0 0 0 11 0"/>
        <line x1="12" y1="16.5" x2="12" y2="20.5"/>
        <circle class="elo-fx-click-ring" cx="12" cy="9" r="7" opacity="0.7"/>
      </svg>
    `;
  }
  if (action === 'vision_open') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6-10-6-10-6z"/>
        <circle class="elo-fx-mem-spark" cx="12" cy="12" r="3" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.35)"/>
      </svg>
    `;
  }
  if (action === 'vision_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-close-card" d="M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6-10-6-10-6z" opacity="0.65"/>
        <line class="elo-fx-close-x" x1="4.5" y1="4.5" x2="19.5" y2="19.5" stroke-width="2.1"/>
      </svg>
    `;
  }
  if (action === 'hologram_open' || action === 'face_open') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <polygon class="elo-fx-web-orbit" points="12 3 20 8 20 16 12 21 4 16 4 8" fill="rgba(var(--holo-rgb, 0, 240, 255), 0.14)"/>
        <circle class="elo-fx-mem-spark" cx="12" cy="12" r="2.6" fill="currentColor" stroke="none"/>
      </svg>
    `;
  }
  if (action === 'module_close' || action === 'settings_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect class="elo-fx-close-card" x="4" y="4" width="16" height="16" rx="3" opacity="0.7"/>
        <path class="elo-fx-close-x" d="M9 9l6 6M15 9l-6 6" stroke-width="2.1"/>
      </svg>
    `;
  }
  if (action === 'diary_memory') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M5 4.5A2.5 2.5 0 0 1 7.5 2H19v18H7.5A2.5 2.5 0 0 0 5 22z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.1)"/>
        <path d="M5 4.5V22"/>
        <path class="elo-fx-mem-spark" d="M12 7l1.2 2.4L15.6 10.6 13.2 11.8 12 14.2 10.8 11.8 8.4 10.6 10.8 9.4z" fill="currentColor" stroke="none"/>
      </svg>
    `;
  }
  if (action === 'system_diag') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="14" rx="2"/>
        <line x1="9" y1="21" x2="15" y2="21"/>
        <polyline class="elo-fx-diag-wave" points="5.5 11.5 8.5 11.5 10.2 7.5 13 14.5 15 10.5 18.5 10.5"/>
      </svg>
    `;
  }
  if (action === 'chat_open') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-anim-pulse" d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.16)"/>
        <polyline class="elo-fx-anim-expand" points="15 3 21 3 21 9" stroke-width="2.3"/>
        <line class="elo-fx-anim-expand" x1="10" y1="14" x2="21" y2="3" stroke-width="2.3"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'chat_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" opacity="0.6"/>
        <line x1="8" y1="10" x2="16" y2="10" stroke-width="2.4"/>
        <circle class="elo-fx-anim-pulse" cx="12" cy="10" r="2.2" fill="currentColor"/>
      </svg>
    `;
  }
  if (action === 'face_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M9 3.5a9 9 0 0 1 6 0c2 1 3.5 3 3.5 6 0 5-3 8-6.5 10.5C8.5 17.5 5.5 14.5 5.5 9.5c0-3 1.5-5 3.5-6z" opacity="0.65"/>
        <line x1="5" y1="5" x2="19" y2="19" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'orb_reset') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle class="elo-fx-anim-pulse" cx="12" cy="12" r="4.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.35)"/>
        <circle class="elo-fx-anim-orbit" cx="12" cy="12" r="8.5" stroke-dasharray="3 3"/>
        <circle cx="12" cy="12" r="11" opacity="0.4"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'call_end') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M10.68 13.31a16 16 0 0 0 3.41 2.6l1.27-1.27a2 2 0 0 1 2.11-.45 11.72 11.72 0 0 0 3.66.59 2 2 0 0 1 2 2v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 2 11.72 11.72 0 0 0 .59 3.66 2 2 0 0 1-.45 2.11L8 11" opacity="0.7"/>
        <line x1="4" y1="4" x2="20" y2="20" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'camera_vision') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M23 7l-7 5 7 5V7z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.25)"/>
        <rect x="1" y="5" width="15" height="14" rx="2.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.12)"/>
        <circle class="elo-fx-anim-pulse" cx="8.5" cy="12" r="3.2"/>
        <circle cx="4.5" cy="8.5" r="1.3" fill="#ff4d4d"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'screen_vision') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="2" y="3.5" width="20" height="14" rx="2.5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.12)"/>
        <line x1="8" y1="21.5" x2="16" y2="21.5"/>
        <line x1="12" y1="17.5" x2="12" y2="21.5"/>
        <line class="elo-fx-anim-scanline" x1="4" y1="8" x2="20" y2="8" stroke="currentColor" stroke-width="1.8"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'screen_capture') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M4 8V5a1 1 0 0 1 1-1h3"/>
        <path d="M16 4h3a1 1 0 0 1 1 1v3"/>
        <path d="M20 16v3a1 1 0 0 1-1 1h-3"/>
        <path d="M8 20H5a1 1 0 0 1-1-1v-3"/>
        <circle class="elo-fx-anim-pulse" cx="12" cy="12" r="2.8" fill="currentColor"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_next') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <polygon class="elo-fx-skip-next" points="5 4 15 12 5 20 5 4" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.25)"/>
        <line class="elo-fx-skip-bar" x1="19" y1="5" x2="19" y2="19" stroke-width="2.3"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_prev') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <line class="elo-fx-skip-bar" x1="5" y1="5" x2="5" y2="19" stroke-width="2.3"/>
        <polygon class="elo-fx-skip-prev" points="19 4 9 12 19 20 19 4" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.25)"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_pause') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" opacity="0.58"/>
        <rect class="elo-fx-pause-bar p1" x="8.3" y="8" width="2.6" height="8" rx="1" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.34)"/>
        <rect class="elo-fx-pause-bar p2" x="13.1" y="8" width="2.6" height="8" rx="1" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.34)"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_like') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-heart-pop" d="M12 20.2s-6.8-4.2-8.7-8.1C2 9.2 4 5.8 7.4 5.8c2 0 3.5 1 4.6 2.5 1.1-1.5 2.6-2.5 4.6-2.5 3.4 0 5.4 3.4 4.1 6.3-1.9 3.9-8.7 8.1-8.7 8.1z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.30)"/>
        <circle class="elo-fx-heart-spark s1" cx="6" cy="5.5" r="1.2" fill="currentColor" stroke="none"/>
        <circle class="elo-fx-heart-spark s2" cx="18" cy="5.5" r="1.2" fill="currentColor" stroke="none"/>
        <circle class="elo-fx-heart-spark s3" cx="12" cy="3.5" r="1.1" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_unlike') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-heart-dim" d="M12 20.2s-6.8-4.2-8.7-8.1C2 9.2 4 5.8 7.4 5.8c2 0 3.5 1 4.6 2.5 1.1-1.5 2.6-2.5 4.6-2.5 3.4 0 5.4 3.4 4.1 6.3-1.9 3.9-8.7 8.1-8.7 8.1z" opacity="0.72"/>
        <line class="elo-fx-close-x" x1="4.5" y1="4.5" x2="19.5" y2="19.5" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'music_shuffle') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path class="elo-fx-shuffle-path a" d="M3 17h3.2c1.6 0 2.9-.8 3.8-2.2l3.6-5.6c.9-1.4 2.2-2.2 3.8-2.2H20"/>
        <path class="elo-fx-shuffle-path b" d="M3 7h3.2c1.6 0 2.9.8 3.8 2.2l3.6 5.6c.9 1.4 2.2 2.2 3.8 2.2H20"/>
        <polyline class="elo-fx-shuffle-tip" points="17.5 4.5 20.5 7 17.5 9.5"/>
        <polyline class="elo-fx-shuffle-tip" points="17.5 14.5 20.5 17 17.5 19.5"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_repeat') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <g class="elo-fx-repeat-loop">
          <path d="M17 3l3 3-3 3"/>
          <path d="M4 11V9a3 3 0 0 1 3-3h13"/>
          <path d="M7 21l-3-3 3-3"/>
          <path d="M20 13v2a3 3 0 0 1-3 3H4"/>
        </g>
        <circle class="elo-fx-cal-dot" cx="12" cy="12" r="1.7" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'playlist_add') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <line class="elo-fx-doc-line l1" x1="3.5" y1="6.5" x2="13.5" y2="6.5"/>
        <line class="elo-fx-doc-line l2" x1="3.5" y1="11" x2="12" y2="11"/>
        <line class="elo-fx-doc-line l3" x1="3.5" y1="15.5" x2="9.5" y2="15.5"/>
        <g class="elo-fx-note-bob">
          <path d="M15.5 14.8V6.2l5-1.2v7.8"/>
          <circle cx="13.6" cy="15.4" r="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.30)"/>
        </g>
        <g class="elo-fx-badge-pop">
          <line x1="18.5" y1="15" x2="18.5" y2="20" stroke-width="2"/>
          <line x1="16" y1="17.5" x2="21" y2="17.5" stroke-width="2"/>
        </g>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'memory_learn') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <line class="elo-fx-synapse-link" x1="12" y1="12" x2="6" y2="6.5"/>
        <line class="elo-fx-synapse-link l2" x1="12" y1="12" x2="18" y2="6.5"/>
        <line class="elo-fx-synapse-link l3" x1="12" y1="12" x2="6.5" y2="18"/>
        <line class="elo-fx-synapse-link l2" x1="12" y1="12" x2="17.8" y2="17.5"/>
        <circle cx="12" cy="12" r="3.4" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.25)"/>
        <circle class="elo-fx-synapse-node" cx="12" cy="12" r="1.7" fill="currentColor" stroke="none"/>
        <circle class="elo-fx-synapse-node n2" cx="6" cy="6.5" r="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.28)"/>
        <circle class="elo-fx-synapse-node n3" cx="18" cy="6.5" r="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.28)"/>
        <circle class="elo-fx-synapse-node n3" cx="6.5" cy="18" r="1.9" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.28)"/>
        <circle class="elo-fx-synapse-node n2" cx="17.8" cy="17.5" r="1.9" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.28)"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'memory_recall') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle class="elo-fx-recall-ring" cx="10.5" cy="10.5" r="6.2" opacity="0.55"/>
        <g class="elo-fx-recall-lens">
          <circle cx="10.5" cy="10.5" r="5.8" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.16)"/>
          <line x1="8.2" y1="9.5" x2="12.8" y2="9.5" opacity="0.85"/>
          <line x1="8.2" y1="12" x2="11.6" y2="12" opacity="0.7"/>
          <line x1="15" y1="15" x2="20" y2="20" stroke-width="2.2"/>
        </g>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'clock_time') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.12)"/>
        <line x1="12" y1="12" x2="15.2" y2="14" stroke-width="2"/>
        <line class="elo-fx-clock-min" x1="12" y1="12" x2="12" y2="6.2" stroke-width="2"/>
        <circle class="elo-fx-cal-dot" cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'image_generate') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3" y="4" width="18" height="16" rx="2.8" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.11)"/>
        <path class="elo-fx-spark-main" d="M12 7.2l1.2 3.1 3.1 1.2-3.1 1.2L12 15.8l-1.2-3.1-3.1-1.2 3.1-1.2z" fill="currentColor" stroke="none"/>
        <circle class="elo-fx-spark-sub" cx="7.2" cy="8.2" r="1.2" fill="currentColor" stroke="none"/>
        <circle class="elo-fx-spark-sub s2" cx="16.8" cy="15.8" r="1.1" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'mcp_tool') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <g class="elo-fx-mcp-left">
          <rect x="2.5" y="7.5" width="6.5" height="9" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.16)"/>
          <line x1="9" y1="10" x2="11.2" y2="10"/>
          <line x1="9" y1="14" x2="11.2" y2="14"/>
        </g>
        <g class="elo-fx-mcp-right">
          <rect x="15" y="7.5" width="6.5" height="9" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.16)"/>
          <line x1="12.8" y1="10" x2="15" y2="10"/>
          <line x1="12.8" y1="14" x2="15" y2="14"/>
        </g>
        <circle class="elo-fx-mcp-bridge" cx="12" cy="12" r="1.9" fill="currentColor" stroke="none"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_volume') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.25)"/>
        <path class="elo-fx-anim-pulse" d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
        <path d="M19.07 4.93a10 10 0 0 1 0 14.14" opacity="0.6"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'music_hud_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <g class="elo-fx-hud-fold">
          <rect x="3.5" y="4" width="17" height="11.5" rx="2.8" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.14)"/>
          <path class="elo-fx-hud-note-dim" d="M10.5 12V7.6l4.6-1v4.4"/>
          <circle class="elo-fx-hud-note-dim" cx="9.2" cy="12.2" r="1.4" fill="currentColor" stroke="none"/>
          <circle class="elo-fx-hud-note-dim" cx="13.8" cy="11.2" r="1.4" fill="currentColor" stroke="none"/>
        </g>
        <polyline class="elo-fx-retract-arrow" points="8.5 19.6 12 16.2 15.5 19.6" stroke-width="2.1"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'diary_open') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.18)"/>
        <path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.18)"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'diary_close') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="5" y="4" width="14" height="16" rx="2" opacity="0.65"/>
        <line x1="5" y1="4" x2="19" y2="20" stroke-width="2.2"/>
      </svg>
    `;
  }
  if (action === 'weather_info') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle class="elo-fx-anim-sun" cx="12" cy="10" r="4.2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.3)"/>
        <path d="M17.5 18a4.5 4.5 0 0 0-.5-8.97A7 7 0 0 0 3.5 13a4.5 4.5 0 0 0 3 4.5h11z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.18)"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'sports_score') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6M18 9h1.5a2.5 2.5 0 0 0 0-5H18M4 9a8 8 0 0 0 16 0V4H4v5z" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.22)"/>
        <path d="M12 17v4M8 21h8"/>
        <circle class="elo-fx-anim-pulse" cx="12" cy="8" r="1.8" fill="currentColor"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'news_feed') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.15)"/>
        <line x1="10" y1="6" x2="18" y2="6"/>
        <line x1="10" y1="10" x2="18" y2="10"/>
        <line x1="10" y1="14" x2="15" y2="14"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'hardware_telemetry') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.15)"/>
        <rect class="elo-fx-anim-pulse" x="9" y="9" width="6" height="6" rx="1" fill="currentColor"/>
        <line x1="9" y1="1" x2="9" y2="4"/><line x1="15" y1="1" x2="15" y2="4"/>
        <line x1="9" y1="20" x2="9" y2="23"/><line x1="15" y1="20" x2="15" y2="23"/>
        <line x1="20" y1="9" x2="23" y2="9"/><line x1="20" y1="15" x2="23" y2="15"/>
        <line x1="1" y1="9" x2="4" y2="9"/><line x1="1" y1="15" x2="4" y2="15"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  if (action === 'servers_telemetry') {
    return `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="2" y="3" width="20" height="7" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.15)"/>
        <rect x="2" y="14" width="20" height="7" rx="2" fill="rgba(var(--holo-rgb, 255, 184, 35), 0.15)"/>
        <circle class="elo-fx-anim-pulse" cx="6" cy="6.5" r="1.4" fill="currentColor"/>
        <circle cx="10" cy="6.5" r="1.4" fill="currentColor"/>
        <circle class="elo-fx-anim-pulse" cx="6" cy="17.5" r="1.4" fill="currentColor"/>
        <circle cx="10" cy="17.5" r="1.4" fill="currentColor"/>
      </svg>
      <div class="elo-fx-sheen"></div>
    `;
  }
  return `
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <g class="elo-fx-delete-body">
        <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 3 14 8 19 8"/>
      </g>
      <circle class="elo-fx-dust d1" cx="10" cy="10" r="1.3" fill="currentColor" stroke="none"/>
      <circle class="elo-fx-dust d2" cx="15" cy="12" r="1.1" fill="currentColor" stroke="none"/>
      <circle class="elo-fx-dust d3" cx="12" cy="8" r="1.2" fill="currentColor" stroke="none"/>
    </svg>
  `;
}

export interface ActionEffectsController {
  emit(payload: FileActionEffectPayload): void;
  setPreferences(prefs: Partial<ActionEffectsPreferences>): void;
  getPreferences(): ActionEffectsPreferences;
  setFaceMode(active: boolean): void;
  clear(): void;
  destroy(): void;
}

export function computeFaceArcPosition(
  slotIndex: number,
  vw: number,
  vh: number,
  showFilename: boolean
): { x: number; y: number } {
  const safeIdx = Math.max(0, Math.min(slotIndex, 7));
  const isRight = safeIdx % 2 === 0;
  const row = Math.floor(safeIdx / 2);

  if (vw < 680) {
    const cardW = showFilename ? Math.min(200, Math.round(vw * 0.52)) : 56;
    const x = isRight ? Math.max(12, vw - cardW - 12) : 12;
    const mobileRows = [114, 168, Math.round(vh * 0.59), Math.round(vh * 0.68)];
    const rawY = mobileRows[safeIdx] ?? Math.round(vh * 0.68);
    const y = Math.min(Math.max(96, rawY), Math.max(96, vh - 126));
    return { x: Math.round(x), y: Math.round(y) };
  }

  const cardW = showFilename ? 232 : 66;
  const centerX = vw * 0.5;
  const bustHalfW = Math.min(vw * 0.16, 205);
  const curveOutPx = row === 1 || row === 2 ? 18 : 0;

  let x = isRight
    ? centerX + bustHalfW + 16 + curveOutPx
    : centerX - bustHalfW - cardW - 16 - curveOutPx;

  x = Math.min(Math.max(18, x), Math.max(18, vw - cardW - 18));

  const rowRatios = [0.20, 0.34, 0.50, 0.65];
  const rawY = vh * (rowRatios[row] ?? 0.65);
  const y = Math.min(Math.max(84, rawY), Math.max(84, vh - 122));
  return { x: Math.round(x), y: Math.round(y) };
}

export function installActionEffectsLayer(options?: {
  container?: HTMLElement;
  burstWindowMs?: number;
}): ActionEffectsController {
  const hostParent = options?.container || document.body;
  const burstWindowMs = options?.burstWindowMs ?? 190;

  const layerEl = document.createElement('div');
  layerEl.id = 'elo-action-effects-layer';
  layerEl.className = 'elo-fx-layer';
  layerEl.setAttribute('aria-hidden', 'true');
  layerEl.dataset.hideNames = 'false';
  layerEl.dataset.faceMode = 'false';
  hostParent.appendChild(layerEl);

  const prefs: ActionEffectsPreferences = {
    enabled: true,
    intensity: 'medium',
    show_filename: true,
  };
  let faceMode = false;

  interface ActiveEntry {
    id: string;
    slotEl: HTMLElement;
    chipEl: HTMLElement;
    kickerEl: HTMLElement;
    timer: ReturnType<typeof setTimeout> | null;
    exitTimer: ReturnType<typeof setTimeout> | null;
    closing: boolean;
  }

  const activeSlots = new Map<string, ActiveEntry>();
  const pendingQueue: FileActionEffectPayload[] = [];
  let burstBuffer: FileActionEffectPayload[] = [];
  let burstTimer: ReturnType<typeof setTimeout> | null = null;
  let seqId = 1;

  const reducedQuery =
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-reduced-motion: reduce)')
      : null;

  const isReducedMotion = () => Boolean(reducedQuery?.matches);

  function applyTokens() {
    const tokens = ACTION_EFFECT_MOTION_TOKENS[prefs.intensity];
    const rootStyle = document.documentElement.style;
    rootStyle.setProperty('--fx-duration-enter', `${tokens.enterMs}ms`);
    rootStyle.setProperty('--fx-duration-hold', `${tokens.holdMs}ms`);
    rootStyle.setProperty('--fx-duration-exit', `${tokens.exitMs}ms`);
    rootStyle.setProperty('--fx-travel', `${tokens.travelPx}px`);
    rootStyle.setProperty('--fx-glow-alpha', String(tokens.glowAlpha));
    layerEl.dataset.hideNames = String(!prefs.show_filename);
    reflowArcSlots();
  }

  function computeArcPosition(slotIndex: number): { x: number; y: number } {
    const vw = window.innerWidth || 1280;
    const vh = window.innerHeight || 800;
    if (faceMode) {
      return computeFaceArcPosition(slotIndex, vw, vh, prefs.show_filename);
    }

    const orbCenterX = vw * 0.5;
    const orbCenterY = vh * 0.45;
    const baseOrbRadius = Math.min(vw, vh) * 0.16;
    const safeRadius = Math.max(baseOrbRadius + 82, Math.min(vw * 0.29, 275));

    const startDeg = -58;
    const stepDeg = vw < 680 ? 28 : 22;
    const clampedIdx = Math.min(slotIndex, 7);
    const angleRad = ((startDeg + clampedIdx * stepDeg) * Math.PI) / 180;

    let x = orbCenterX + Math.cos(angleRad) * safeRadius;
    let y = orbCenterY + Math.sin(angleRad) * safeRadius * 0.88;

    const marginRight = prefs.show_filename ? 236 : 80;
    x = Math.min(Math.max(14, x), Math.max(14, vw - marginRight));
    y = Math.min(Math.max(18, y), Math.max(18, vh - 110));
    return { x: Math.round(x), y: Math.round(y) };
  }

  function reflowArcSlots() {
    let idx = 0;
    for (const entry of activeSlots.values()) {
      const { x, y } = computeArcPosition(idx);
      entry.slotEl.style.transform = `translate3d(${x}px, ${y}px, 0)`;
      idx += 1;
    }
  }

  function dismissSlot(id: string) {
    const entry = activeSlots.get(id);
    if (!entry || entry.closing) return;
    entry.closing = true;
    if (entry.timer) {
      clearTimeout(entry.timer);
      entry.timer = null;
    }
    if (entry.exitTimer) {
      clearTimeout(entry.exitTimer);
      entry.exitTimer = null;
    }
    entry.chipEl.classList.remove('is-entering');
    entry.chipEl.classList.add('is-exiting');
    const exitMs = isReducedMotion() ? 200 : ACTION_EFFECT_MOTION_TOKENS[prefs.intensity].exitMs;
    entry.exitTimer = setTimeout(() => {
      entry.exitTimer = null;
      if (activeSlots.get(id) !== entry) return;
      entry.slotEl.remove();
      activeSlots.delete(id);
      reflowArcSlots();
      flushQueue();
    }, exitMs);
  }

  function flushQueue() {
    const limit = ACTION_EFFECT_MOTION_TOKENS[prefs.intensity].maxConcurrent;
    while (activeSlots.size < limit && pendingQueue.length > 0) {
      const next = pendingQueue.shift();
      if (next) renderPayload(next);
    }
  }

  function renderPayload(payload: FileActionEffectPayload) {
    if (!prefs.enabled || document.hidden) return;
    const action = SUPPORTED_ACTIONS.has(String(payload.action || ''))
      ? String(payload.action)
      : 'create_file';
    const eventType = String(payload.event || 'action.succeeded');
    const tokens = ACTION_EFFECT_MOTION_TOKENS[prefs.intensity];

    if (payload.id && activeSlots.has(payload.id)) {
      const existing = activeSlots.get(payload.id)!;
      if (existing.closing) {
        if (existing.exitTimer) {
          clearTimeout(existing.exitTimer);
          existing.exitTimer = null;
        }
        existing.closing = false;
        existing.chipEl.classList.remove('is-exiting');
      }
      if (eventType === 'action.succeeded') {
        existing.chipEl.dataset.streaming = 'false';
        existing.chipEl.classList.add('is-done');
        existing.kickerEl.textContent = action === 'create_document' ? 'Documento pronto' : KICKER_LABELS[action] || 'Concluído';
        if (existing.timer) clearTimeout(existing.timer);
        existing.timer = setTimeout(() => dismissSlot(existing.id), tokens.holdMs);
      } else if (eventType === 'action.failed') {
        existing.chipEl.dataset.streaming = 'false';
        existing.chipEl.dataset.status = 'failed';
        existing.kickerEl.textContent = 'Não concluído';
        if (existing.timer) clearTimeout(existing.timer);
        existing.timer = setTimeout(() => dismissSlot(existing.id), tokens.holdMs);
      }
      return;
    }

    if (activeSlots.size >= tokens.maxConcurrent) {
      if (pendingQueue.length >= 8) pendingQueue.shift();
      pendingQueue.push(payload);
      return;
    }

    const id = payload.id || `fx-${seqId++}`;
    const slotEl = document.createElement('div');
    slotEl.className = 'elo-fx-slot';

    const chipEl = document.createElement('div');
    chipEl.className = 'elo-fx-chip is-entering';
    chipEl.dataset.action = action;
    if (action === 'batch') chipEl.classList.add('is-batch');
    if (['camera_vision', 'screen_vision', 'screen_capture', 'weather_info', 'sports_score', 'news_feed', 'hardware_telemetry', 'servers_telemetry'].includes(action)) {
      chipEl.dataset.theme = 'cyan';
    }
    if (eventType === 'action.started') chipEl.dataset.streaming = 'true';
    if (eventType === 'action.failed') chipEl.dataset.status = 'failed';
    if (eventType === 'action.succeeded' && action === 'create_document') {
      chipEl.classList.add('is-done');
    }

    const stageEl = document.createElement('div');
    stageEl.className = 'elo-fx-icon-stage';
    const count = Math.max(1, Number(payload.count || 1));
    stageEl.innerHTML = buildSvgMarkup(action, count);

    const metaEl = document.createElement('div');
    metaEl.className = 'elo-fx-meta';

    const kickerEl = document.createElement('span');
    kickerEl.className = 'elo-fx-kicker';
    kickerEl.textContent =
      eventType === 'action.failed'
        ? 'Não concluído'
        : eventType === 'action.started'
          ? STREAMING_KICKERS[action] || 'Escrevendo…'
          : KICKER_LABELS[action] || 'Ação';
    metaEl.appendChild(kickerEl);

    if (action === 'rename' && payload.old_name) {
      const track = document.createElement('div');
      track.className = 'elo-fx-rename-track elo-fx-name';
      const oldSpan = document.createElement('span');
      oldSpan.className = 'elo-fx-rename-old';
      oldSpan.textContent = extractDisplayName(payload.old_name);
      const newSpan = document.createElement('span');
      newSpan.className = 'elo-fx-rename-new';
      newSpan.textContent = extractDisplayName(payload.name);
      track.append(oldSpan, newSpan);
      metaEl.appendChild(track);
    } else {
      const nameEl = document.createElement('span');
      nameEl.className = 'elo-fx-name';
      nameEl.textContent =
        action === 'batch'
          ? `+${count} arquivos`
          : extractDisplayName(payload.name, ACTION_FALLBACK_NAMES[action] || 'arquivo');
      metaEl.appendChild(nameEl);
    }

    chipEl.append(stageEl, metaEl);
    slotEl.appendChild(chipEl);
    layerEl.appendChild(slotEl);

    const entry: ActiveEntry = { id, slotEl, chipEl, kickerEl, timer: null, exitTimer: null, closing: false };
    activeSlots.set(id, entry);
    reflowArcSlots();

    if (eventType !== 'action.started') {
      entry.timer = setTimeout(() => dismissSlot(id), tokens.holdMs);
    }
  }

  function emit(payload: FileActionEffectPayload) {
    if (!prefs.enabled || document.hidden) return;
    if (
      payload.bypassBurst ||
      payload.event === 'action.started' ||
      payload.event === 'action.failed' ||
      (payload.id && activeSlots.has(payload.id))
    ) {
      renderPayload(payload);
      return;
    }

    burstBuffer.push(payload);
    if (!burstTimer) {
      burstTimer = setTimeout(() => {
        const items = burstBuffer.splice(0, burstBuffer.length);
        burstTimer = null;
        if (items.length <= 2) {
          for (const item of items) renderPayload(item);
        } else {
          const totalCount = items.reduce((acc, it) => acc + Math.max(1, Number(it.count || 1)), 0);
          renderPayload({
            id: `batch-${seqId++}`,
            event: 'action.succeeded',
            action: 'batch',
            count: totalCount,
            name: '',
          });
        }
      }, burstWindowMs);
    }
  }

  function clear() {
    pendingQueue.length = 0;
    burstBuffer = [];
    if (burstTimer) {
      clearTimeout(burstTimer);
      burstTimer = null;
    }
    for (const entry of activeSlots.values()) {
      if (entry.timer) clearTimeout(entry.timer);
      if (entry.exitTimer) clearTimeout(entry.exitTimer);
      entry.slotEl.remove();
    }
    activeSlots.clear();
  }

  function setPreferences(next: Partial<ActionEffectsPreferences>) {
    if (typeof next.enabled === 'boolean') prefs.enabled = next.enabled;
    if (next.intensity === 'low' || next.intensity === 'medium' || next.intensity === 'high') {
      prefs.intensity = next.intensity;
    }
    if (typeof next.show_filename === 'boolean') prefs.show_filename = next.show_filename;
    if (!prefs.enabled) clear();
    applyTokens();
  }

  function onVisibilityChange() {
    if (document.hidden) clear();
  }

  function onResize() {
    reflowArcSlots();
  }

  document.addEventListener('visibilitychange', onVisibilityChange);
  window.addEventListener('resize', onResize);
  applyTokens();

  function setFaceMode(active: boolean) {
    const next = Boolean(active);
    if (faceMode === next) return;
    faceMode = next;
    layerEl.dataset.faceMode = String(faceMode);
    reflowArcSlots();
  }

  return {
    emit,
    setPreferences,
    getPreferences: () => ({ ...prefs }),
    setFaceMode,
    clear,
    destroy() {
      clear();
      try {
        document?.removeEventListener('visibilitychange', onVisibilityChange);
        window?.removeEventListener('resize', onResize);
      } catch {
        // ignore if window/document already torn down
      }
      layerEl.remove();
    },
  };
}
