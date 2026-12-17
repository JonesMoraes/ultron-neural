export interface ApiKeyBankEntry {
  id: string;
  label: string;
  masked: string;
  active: boolean;
  status: 'available' | 'untested' | 'rate_limit' | 'invalid' | string;
  last_checked_at?: string;
}

export interface ApiKeyBankSummary {
  total: number;
  available: number;
  active_id: string | null;
  keys: ApiKeyBankEntry[];
}

export interface SavedKeyTestResult {
  provider: string;
  label: string;
  state: "ok" | "invalid" | "limited" | "failed" | "unsupported" | "unavailable";
  id?: string | null;
  source?: "vault" | "profile";
}

const TESTABLE_KEY_PROVIDERS = new Set(["openai", "anthropic", "deepseek", "huggingface", "nvidia", "vercel", "openrouter", "groq"]);
const KEY_TEST_LABELS: Record<SavedKeyTestResult["state"], string> = {
  ok: "Válida", invalid: "Recusada", limited: "Sem cota", failed: "Falha no teste",
  unsupported: "Provedor sem teste disponível", unavailable: "Banco indisponível",
};
const KEY_PROVIDER_LABELS: Record<string, string> = {
  gemini: "Google Gemini", openai: "OpenAI", anthropic: "Anthropic", openrouter: "OpenRouter",
  groq: "Groq", deepseek: "DeepSeek", huggingface: "Hugging Face", nvidia: "NVIDIA", vercel: "Vercel",
};

export interface EloConfig {
  has_api_key: boolean;
  api_key_masked: string;
  api_key_bank?: ApiKeyBankSummary;
  user_name: string;
  agent_name: string;
  thinking_level?: string;
  app_settings?: Record<string, any>;
  jinx_name: string;
  jinx_voice: string;
  jinx_soul: string;
  permissions: Record<string, boolean>;
  allowed_paths: string[];
  voice: string;
  available_voices: Array<{
    id: string;
    name: string;
    gender: string;
    description: string;
    is_default: boolean;
    is_primary?: boolean;
  }>;
  location: {
    city: string;
    state: string;
    country: string;
    latitude: number | null;
    longitude: number | null;
    confirmed: boolean;
  };
  weather_user_agent: string;
  mcp_servers: any;
  soul: string;
  action_effects?: {
    enabled: boolean;
    intensity: 'low' | 'medium' | 'high';
    show_filename: boolean;
  };
  performance?: {
    mode: 'auto' | 'lite' | 'balanced' | 'high';
  };
  reasoning?: Record<string, any> & { chat_provider?: 'gemini' | 'openai' | 'anthropic' };
  provider_api_key_banks?: Record<string, ApiKeyBankSummary>;
  app_icon?: string;
  jinx_app_icon?: string;
  voice_effect?: string | number;
  jinx_voice_effect?: string | number;
}

export interface McpServerItem {
  id: string;
  name: string;
  enabled: boolean;
  command: string;
  args: string[];
  url?: string;
  auth_header_env?: string;
  auth_mode?: string;
  env?: Record<string, string>;
  tools_count?: string;
}

interface McpTestResult {
  ok: boolean;
  count?: number;
  code?: string;
  detail?: string;
  repairError?: string;
  missingCredentials?: string[];
  at?: string;
}

interface McpPresetItem {
  id: string;
  name: string;
  category: string;
  description: string;
  command: string;
  args: string[];
  url?: string;
  auth_header_env?: string;
  env?: Record<string, string>;
  tools_count: string;
  detected?: boolean;
  detected_version?: string;
  desktop_db?: boolean;
  icon?: string;
  package?: string;
  version?: string;
  runtime?: "npx" | "binary";
  secret_env?: string[];
  installed?: boolean;
}

interface RegistryMcpResult {
  id: string;
  name: string;
  version: string;
  description: string;
  category: string;
  source_label: string;
  transport: string;
  package: string;
  package_version?: string;
  url: string;
  args: string[];
  required_env: string[];
  secret_env: string[];
  auth_header_env?: string;
  install_supported: boolean;
  unsupported_reason: string;
}

let OFFICIAL_MCP_PRESETS: McpPresetItem[] = [];

export async function openExternalUrlInBrowser(url: string): Promise<void> {
  try {
    const resp = await fetch("/api/open-external-url", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    if (resp.ok) {
      return;
    }
  } catch {
    // Fallback to browser window.open below when backend endpoint is unreachable.
  }
  window.open(url, "_blank", "noopener,noreferrer");
}

export function formatQuotaLatency(samples?: Record<string, number>): string {
  const labels = {text: "Texto", live_text: "Texto no Live", voice: "Voz"};
  const parts: string[] = [];
  for (const [key, label] of Object.entries(labels)) {
    const ms = samples?.[key];
    if (typeof ms === "number" && Number.isFinite(ms) && ms > 0) {
      parts.push(label + " " + ms.toLocaleString("pt-BR") + " ms");
    }
  }
  return parts.length ? parts.join(" · ") : "Sem medições";
}

export function initSettings(testLocalProviderKeys?: (repair?: boolean) => Promise<SavedKeyTestResult[]>) {
  const settingsBtn = document.getElementById("settings-button") as HTMLButtonElement | null;
  const settingsDrawer = document.getElementById("settings-drawer") as HTMLDivElement | null;
  const settingsCloseBtn = document.getElementById("settings-close-btn") as HTMLButtonElement | null;
  const settingsCancelBtn = document.getElementById("settings-cancel-btn") as HTMLButtonElement | null;
  const settingsSaveBtn = document.getElementById("settings-save-btn") as HTMLButtonElement | null;
  const testKeyBtn = document.getElementById("settings-test-key-btn") as HTMLButtonElement | null;
  const testKeyStatus = document.getElementById("settings-test-key-status") as HTMLSpanElement | null;
  const testAllKeysBtn = document.getElementById("settings-test-all-keys-btn") as HTMLButtonElement | null;
  const testAllKeysStatus = document.getElementById("settings-test-all-keys-status") as HTMLDivElement | null;
  const testAllKeysResults = document.getElementById("settings-test-all-keys-results");
  const repairKeysBtn = document.getElementById("settings-repair-keys-btn") as HTMLButtonElement | null;
  const keyRepairGuide = document.getElementById("key-repair-guide") as HTMLDetailsElement | null;
  const keyRepairList = document.getElementById("key-repair-list");
  const keyResultDetails = document.getElementById("key-diagnostics-details") as HTMLDetailsElement | null;
  const keyDiagnostics = new Map<string, SavedKeyTestResult>();
  const restoreSoulBtn = document.getElementById("settings-restore-soul-btn") as HTMLButtonElement | null;

  // Form Fields
  const apiKeyInput = document.getElementById("setting-api-key") as HTMLInputElement | null;
  const apiKeyLabelInput = document.getElementById("setting-api-key-label") as HTMLInputElement | null;
  const addKeyBtn = document.getElementById("settings-add-key-btn") as HTMLButtonElement | null;
  const apiKeyBankSummary = document.getElementById("api-key-bank-summary") as HTMLSpanElement | null;
  const apiKeyBankList = document.getElementById("api-key-bank-list") as HTMLDivElement | null;
  const chatProviderInput = document.getElementById("setting-chat-provider") as HTMLSelectElement | null;
  const openAiModelInput = document.getElementById("setting-openai-model") as HTMLInputElement | null;
  const anthropicModelInput = document.getElementById("setting-anthropic-model") as HTMLInputElement | null;
  const openRouterModelInput = document.getElementById("setting-openrouter-model") as HTMLInputElement | null;
  const groqModelInput = document.getElementById("setting-groq-model") as HTMLInputElement | null;
  const reasoningEnabledInput = document.getElementById("setting-reasoning-enabled") as HTMLInputElement | null;
  const reasoningPriorityInput = document.getElementById("setting-reasoning-priority") as HTMLSelectElement | null;
  const providerKeysFile = document.getElementById("provider-keys-json") as HTMLInputElement | null;
  const providerKeysImportBtn = document.getElementById("provider-keys-import-btn") as HTMLButtonElement | null;
  const providerKeysStatus = document.getElementById("provider-keys-status") as HTMLDivElement | null;
  const providerKeyBanks = document.getElementById("provider-key-banks") as HTMLDivElement | null;
  const providerManualKeyForms = Array.from(document.querySelectorAll<HTMLFormElement>("[data-provider-key-form]"));
  const userNameInput = document.getElementById("setting-user-name") as HTMLInputElement | null;
  const agentNameInput = document.getElementById("setting-agent-name") as HTMLInputElement | null;
  const jinxNameInput = document.getElementById("setting-jinx-name") as HTMLInputElement | null;
  const jinxVoiceInput = document.getElementById("setting-jinx-voice") as HTMLSelectElement | null;
  const jinxSoulInput = document.getElementById("setting-jinx-soul") as HTMLTextAreaElement | null;
  const allowedPathsInput = document.getElementById("setting-allowed-paths") as HTMLTextAreaElement | null;
  const fxEnabledInput = document.getElementById("setting-fx-enabled") as HTMLInputElement | null;
  const fxShowFilenameInput = document.getElementById("setting-fx-show-filename") as HTMLInputElement | null;
  const fxIntensitySelect = document.getElementById("setting-fx-intensity") as HTMLSelectElement | null;
  const performanceModeSelect = document.getElementById("setting-performance-mode") as HTMLSelectElement | null;
  const performanceDetectedLabel = document.getElementById("setting-performance-detected") as HTMLSpanElement | null;
  const faceBackdropWavesBtn = document.getElementById("face-backdrop-btn-waves") as HTMLButtonElement | null;
  const faceBackdropMountainsBtn = document.getElementById("face-backdrop-btn-mountains") as HTMLButtonElement | null;
  const thinkingLevelInput = document.getElementById("setting-thinking-level") as HTMLInputElement | null;
  const voiceEffectElo = document.getElementById("voice-effect-elo") as HTMLInputElement | null;
  const voiceEffectJinx = document.getElementById("voice-effect-jinx") as HTMLInputElement | null;
  const voiceEffectEloValue = document.getElementById("voice-effect-elo-value") as HTMLElement | null;
  const voiceEffectJinxValue = document.getElementById("voice-effect-jinx-value") as HTMLElement | null;
  voiceEffectElo?.addEventListener("input", () => { if (voiceEffectEloValue) voiceEffectEloValue.textContent = `${voiceEffectElo.value}%`; });
  voiceEffectJinx?.addEventListener("input", () => { if (voiceEffectJinxValue) voiceEffectJinxValue.textContent = `${voiceEffectJinx.value}%`; });
  const thinkingSelector = document.getElementById("setting-thinking-selector") as HTMLDivElement | null;
  const thinkingBtns = thinkingSelector ? Array.from(thinkingSelector.querySelectorAll<HTMLButtonElement>(".thinking-level-btn")) : [];

  function syncThinkingUI(level: string) {
    const safeLevel = (level || "MEDIUM").toUpperCase();
    if (thinkingLevelInput) thinkingLevelInput.value = safeLevel;
    thinkingBtns.forEach(btn => {
      const btnLevel = (btn.getAttribute("data-level") || "").toUpperCase();
      const isActive = btnLevel === safeLevel;
      btn.classList.toggle("is-active", isActive);
      btn.setAttribute("aria-checked", isActive ? "true" : "false");
    });
  }

  thinkingBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      const level = btn.getAttribute("data-level") || "MEDIUM";
      syncThinkingUI(level);
    });
  });

  function syncFaceBackdropUI(mode: 'waves' | 'mountains') {
    const safeMode: 'waves' | 'mountains' = mode === 'mountains' ? 'mountains' : 'waves';
    if (faceBackdropWavesBtn) {
      faceBackdropWavesBtn.classList.toggle('is-active', safeMode === 'waves');
      faceBackdropWavesBtn.setAttribute('aria-checked', safeMode === 'waves' ? 'true' : 'false');
    }
    if (faceBackdropMountainsBtn) {
      faceBackdropMountainsBtn.classList.toggle('is-active', safeMode === 'mountains');
      faceBackdropMountainsBtn.setAttribute('aria-checked', safeMode === 'mountains' ? 'true' : 'false');
    }
  }

  function applyFaceBackdropMode(mode: 'waves' | 'mountains') {
    const safeMode: 'waves' | 'mountains' = mode === 'mountains' ? 'mountains' : 'waves';
    try {
      window.localStorage?.setItem('elo_face_backdrop_mode', safeMode);
    } catch {}
    const eloOrb = (window as unknown as { __eloOrb?: { setFaceBackdropMode?: (m: 'waves' | 'mountains') => void } }).__eloOrb;
    eloOrb?.setFaceBackdropMode?.(safeMode);
    syncFaceBackdropUI(safeMode);
  }

  faceBackdropWavesBtn?.addEventListener('click', () => applyFaceBackdropMode('waves'));
  faceBackdropMountainsBtn?.addEventListener('click', () => applyFaceBackdropMode('mountains'));
  syncFaceBackdropUI(
    (typeof window !== 'undefined' && window.localStorage?.getItem('elo_face_backdrop_mode') === 'mountains')
      ? 'mountains'
      : 'waves'
  );
  const permissionNames = ['files', 'internet', 'browser', 'computer', 'terminal', 'media'];
  const permissionInputs = permissionNames.map(name => ({ name,
    input: document.getElementById(`permission-${name}`) as HTMLInputElement | null }));
  const capabilityCatalog = document.getElementById('tool-capability-catalog') as HTMLDetailsElement | null;
  const capabilitySearch = document.getElementById('tool-capability-search') as HTMLInputElement | null;
  const capabilityRefresh = document.getElementById('tool-capability-refresh') as HTMLButtonElement | null;
  const capabilityStatus = document.getElementById('tool-capability-status') as HTMLParagraphElement | null;
  const capabilityList = document.getElementById('tool-capability-list') as HTMLDivElement | null;
  let capabilityData: any = null;
  let capabilityLoading = false;
  const capabilityStateLabels: Record<string, string> = {
    allowed: 'Permitida', denied: 'Bloqueada pela permissão',
    available: 'Disponível nesta sessão', external: 'Controlada pelo servidor MCP',
    blocked: 'Bloqueada: sem categoria de permissão',
  };
  const renderCapabilityCatalog = () => {
    if (!capabilityList || !capabilityData) return;
    const query = capabilitySearch?.value.trim().toLocaleLowerCase('pt-BR') || '';
    const groups: Record<string, any[]> = Object.create(null);
    for (const tool of capabilityData.tools || []) {
      const searchText = `${tool.name} ${tool.description || ''} ${tool.group_label}`.toLocaleLowerCase('pt-BR');
      if (query && !searchText.includes(query)) continue;
      const label = typeof tool.group_label === 'string' ? tool.group_label : 'Outras funções';
      (groups[label] ||= []).push(tool);
    }
    const fragment = document.createDocumentFragment();
    for (const [label, tools] of Object.entries(groups)) {
      const section = document.createElement('section');
      section.className = 'tool-capability-group';
      const heading = document.createElement('h4');
      heading.textContent = `${label} · ${tools.length}`;
      section.appendChild(heading);
      const list = document.createElement('ul');
      for (const tool of tools) {
        const item = document.createElement('li');
        const name = document.createElement('strong');
        name.textContent = tool.name;
        const state = document.createElement('span');
        state.className = `tool-capability-state is-${tool.state}`;
        state.textContent = capabilityStateLabels[tool.state] || 'Estado desconhecido';
        item.append(name, state);
        if (tool.description) {
          const description = document.createElement('p');
          description.textContent = tool.description;
          item.appendChild(description);
        }
        list.appendChild(item);
      }
      section.appendChild(list);
      fragment.appendChild(section);
    }
    capabilityList.replaceChildren(fragment);
    if (!Object.keys(groups).length) {
      const empty = document.createElement('p');
      empty.className = 'settings-desc';
      empty.textContent = 'Nenhuma função encontrada para essa busca.';
      capabilityList.appendChild(empty);
    }
    const visible = Object.values(groups).reduce((sum, tools) => sum + tools.length, 0);
    if (capabilityStatus) capabilityStatus.textContent = `${visible} de ${capabilityData.total} funções exibidas${query ? ` para “${query}”` : ''}. As permissões são verificadas antes da chamada; MCPs também dependem do servidor estar habilitado.`;
  };
  const loadCapabilityCatalog = async () => {
    if (capabilityLoading) return;
    capabilityLoading = true;
    if (capabilityRefresh) capabilityRefresh.disabled = true;
    if (capabilityStatus) capabilityStatus.textContent = 'Verificando funções e permissões…';
    try {
      const response = await fetch('/api/tool-policy/catalog', { cache: 'no-store', signal: AbortSignal.timeout(15000) });
      const result = await parseJsonSafe(response);
      if (!response.ok || result.data?.ok === false || !Array.isArray(result.data?.tools)) {
        throw new Error(result.data?.error || `Falha HTTP ${response.status}.`);
      }
      capabilityData = result.data;
      renderCapabilityCatalog();
    } catch (error: any) {
      if (capabilityStatus) capabilityStatus.textContent = error?.message || 'Não foi possível carregar o catálogo de funções.';
    } finally {
      capabilityLoading = false;
      if (capabilityRefresh) capabilityRefresh.disabled = false;
    }
  };
  capabilityCatalog?.addEventListener('toggle', () => {
    if (capabilityCatalog.open && !capabilityData) void loadCapabilityCatalog();
  });
  capabilitySearch?.addEventListener('input', renderCapabilityCatalog);
  capabilityRefresh?.addEventListener('click', () => void loadCapabilityCatalog());
  const cityInput = document.getElementById("setting-city") as HTMLInputElement | null;
  const stateInput = document.getElementById("setting-state") as HTMLInputElement | null;
  const countryInput = document.getElementById("setting-country") as HTMLInputElement | null;
  const latitudeInput = document.getElementById("setting-latitude") as HTMLInputElement | null;
  const longitudeInput = document.getElementById("setting-longitude") as HTMLInputElement | null;
  const locationConfirmedInput = document.getElementById("setting-location-confirmed") as HTMLInputElement | null;
  const weatherIdentityInput = document.getElementById("setting-weather-identity") as HTMLInputElement | null;
  for (const input of [cityInput, stateInput, countryInput]) {
    input?.addEventListener('input', () => {
      if (latitudeInput) latitudeInput.value = '';
      if (longitudeInput) longitudeInput.value = '';
      if (locationConfirmedInput) locationConfirmedInput.checked = false;
    });
  }
  for (const input of [latitudeInput, longitudeInput]) {
    input?.addEventListener('input', () => {
      if (locationConfirmedInput) locationConfirmedInput.checked = false;
    });
  }
  const soulInput = document.getElementById("setting-soul") as HTMLTextAreaElement | null;
  const mcpInput = document.getElementById("setting-mcp") as HTMLTextAreaElement | null;
  const voiceGrid = document.getElementById("setting-voice-grid") as HTMLDivElement | null;
  const footerStatus = document.getElementById("settings-footer-status") as HTMLSpanElement | null;
  const footerDot = document.getElementById("settings-footer-dot") as HTMLSpanElement | null;

  // MCP UI Elements
  const mcpBtnTestAll = document.getElementById("mcp-btn-test-all") as HTMLButtonElement | null;
  const mcpTestAllStatus = document.getElementById("mcp-test-all-status");
  const mcpBtnRepair = document.getElementById("mcp-btn-repair") as HTMLButtonElement | null;
  const mcpRepairGuide = document.getElementById("mcp-repair-guide") as HTMLDetailsElement | null;
  const mcpRepairList = document.getElementById("mcp-repair-list");
  const mcpRepairFields = document.getElementById("mcp-repair-fields");
  const mcpRepairFormStatus = document.getElementById("mcp-repair-form-status");
  const mcpBtnAdd = document.getElementById("mcp-btn-add") as HTMLButtonElement | null;
  const mcpBtnToggleJson = document.getElementById("mcp-btn-toggle-json") as HTMLButtonElement | null;
  const mcpCardsView = document.getElementById("mcp-cards-view") as HTMLDivElement | null;
  const mcpJsonView = document.getElementById("mcp-json-view") as HTMLDivElement | null;
  const mcpConnectedCount = document.getElementById("mcp-connected-count") as HTMLSpanElement | null;
  const mcpConnectedList = document.getElementById("mcp-connected-list") as HTMLDivElement | null;
  const mcpRepoGrid = document.getElementById("mcp-repo-grid") as HTMLDivElement | null;

  // Marketplace MCP (catálogo curado + instalação em 1 clique)
  const mcpMarketplaceSearch = document.getElementById("mcp-marketplace-search") as HTMLInputElement | null;
  const mcpMarketplaceCategory = document.getElementById("mcp-marketplace-category") as HTMLSelectElement | null;
  const mcpMarketplaceRefresh = document.getElementById("mcp-marketplace-refresh") as HTMLButtonElement | null;
  const mcpMarketplaceStatus = document.getElementById("mcp-marketplace-status") as HTMLParagraphElement | null;
  const mcpMarketplaceEmpty = document.getElementById("mcp-marketplace-empty") as HTMLParagraphElement | null;
  const mcpRegistrySearch = document.getElementById("mcp-registry-search") as HTMLInputElement | null;
  const mcpRegistryCategory = document.getElementById("mcp-registry-category") as HTMLSelectElement | null;
  const mcpRegistryTransport = document.getElementById("mcp-registry-transport") as HTMLSelectElement | null;
  const mcpRegistrySearchButton = document.getElementById("mcp-registry-search-button") as HTMLButtonElement | null;
  const mcpRegistryStatus = document.getElementById("mcp-registry-status") as HTMLParagraphElement | null;
  const mcpRegistryGrid = document.getElementById("mcp-registry-grid") as HTMLDivElement | null;
  const mcpRegistryEmpty = document.getElementById("mcp-registry-empty") as HTMLParagraphElement | null;
  const mcpRegistryNext = document.getElementById("mcp-registry-next") as HTMLButtonElement | null;
  const mcpInstallDialog = document.getElementById("mcp-install-dialog") as HTMLDivElement | null;
  const mcpInstallTitle = document.getElementById("mcp-install-title") as HTMLHeadingElement | null;
  const mcpInstallSubtitle = document.getElementById("mcp-install-subtitle") as HTMLParagraphElement | null;
  const mcpInstallFields = document.getElementById("mcp-install-fields") as HTMLDivElement | null;
  const mcpInstallReview = document.getElementById("mcp-install-review") as HTMLDivElement | null;
  const mcpInstallClose = document.getElementById("mcp-install-close") as HTMLButtonElement | null;
  const mcpInstallCancel = document.getElementById("mcp-install-cancel") as HTMLButtonElement | null;
  const mcpInstallConfirm = document.getElementById("mcp-install-confirm") as HTMLButtonElement | null;

  // MCP Dialog Elements
  const mcpEditDialog = document.getElementById("mcp-edit-dialog") as HTMLDivElement | null;
  const mcpDialogTitle = document.getElementById("mcp-dialog-title") as HTMLHeadingElement | null;
  const mcpDialogClose = document.getElementById("mcp-dialog-close") as HTMLButtonElement | null;
  const mcpDialogCancel = document.getElementById("mcp-dialog-cancel") as HTMLButtonElement | null;
  const mcpFormSaveBtn = document.getElementById("mcp-form-save-btn") as HTMLButtonElement | null;
  const mcpFormDeleteBtn = document.getElementById("mcp-form-delete-btn") as HTMLButtonElement | null;
  const mcpFormId = document.getElementById("mcp-form-id") as HTMLInputElement | null;
  const mcpFormName = document.getElementById("mcp-form-name") as HTMLInputElement | null;
  const mcpFormUrl = document.getElementById("mcp-form-url") as HTMLInputElement | null;
  const mcpFormAuthEnv = document.getElementById("mcp-form-auth-env") as HTMLInputElement | null;
  const mcpFormCommand = document.getElementById("mcp-form-command") as HTMLInputElement | null;
  const mcpFormArgs = document.getElementById("mcp-form-args") as HTMLTextAreaElement | null;
  const mcpFormEnv = document.getElementById("mcp-form-env") as HTMLInputElement | null;
  const mcpFormEnabled = document.getElementById("mcp-form-enabled") as HTMLInputElement | null;

  let currentConfig: EloConfig | null = null;
  let selectedVoice = "Enceladus";
  let selectedJinxVoice = "Zephyr";
  let currentGenderFilter = "masculina";
  let currentSearchQuery = "";
  let jinxGenderFilter = "feminina";
  let jinxSearchQuery = "";
  let voicePreviewToken = 0;
  let voicePreviewRequest: AbortController | null = null;
  let voicePreviewAudio: HTMLAudioElement | null = null;
  let voicePreviewObjectUrl: string | null = null;
  let activeVoicePreviewButton: HTMLButtonElement | null = null;
  let activeVoicePreviewStatus: HTMLSpanElement | null = null;
  let mcpList: McpServerItem[] = [];
  let isMcpJsonMode = false;
  const activeMcpTests = new Set<string>();
  const mcpDiagnostics = new Map<string, McpTestResult>();
  let repairingMcp = false;
  let guidedMcp: string | null = null;
  const mcpTestViews = new Map<string, { card: HTMLElement; button: HTMLButtonElement; update: ReturnType<typeof mountIntegrationStatus> }>();

  function stopVoicePreview(statusMessage = "") {
    voicePreviewToken += 1;
    voicePreviewRequest?.abort();
    voicePreviewRequest = null;
    if (voicePreviewAudio) {
      voicePreviewAudio.pause();
      voicePreviewAudio.onended = null;
      voicePreviewAudio.onerror = null;
      voicePreviewAudio.removeAttribute("src");
      voicePreviewAudio.load();
      voicePreviewAudio = null;
    }
    if (voicePreviewObjectUrl) {
      URL.revokeObjectURL(voicePreviewObjectUrl);
      voicePreviewObjectUrl = null;
    }
    if (activeVoicePreviewButton) {
      activeVoicePreviewButton.disabled = false;
      activeVoicePreviewButton.textContent = "▶ Ouvir amostra";
    }
    if (activeVoicePreviewStatus) activeVoicePreviewStatus.textContent = statusMessage;
    activeVoicePreviewButton = null;
    activeVoicePreviewStatus = null;
  }

  async function playVoicePreview(voiceId: string, button: HTMLButtonElement, status: HTMLSpanElement) {
    stopVoicePreview();
    const requestToken = voicePreviewToken;
    const controller = new AbortController();
    voicePreviewRequest = controller;
    activeVoicePreviewButton = button;
    activeVoicePreviewStatus = status;
    button.disabled = true;
    button.textContent = "Gerando amostra…";
    status.textContent = "Gerando uma amostra de voz…";

    try {
      const response = await fetch("/api/voice-preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voice: voiceId }),
        signal: controller.signal,
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null) as { error?: unknown } | null;
        const message = typeof payload?.error === "string" ? payload.error : `Não foi possível gerar a amostra (HTTP ${response.status}).`;
        throw new Error(message);
      }
      const audioBlob = await response.blob();
      if (requestToken !== voicePreviewToken) return;

      voicePreviewObjectUrl = URL.createObjectURL(audioBlob);
      voicePreviewAudio = new Audio(voicePreviewObjectUrl);
      button.disabled = false;
      button.textContent = "■ Parar amostra";
      status.textContent = "Reproduzindo prévia…";
      voicePreviewAudio.onended = () => {
        if (requestToken === voicePreviewToken) stopVoicePreview();
      };
      voicePreviewAudio.onerror = () => {
        if (requestToken !== voicePreviewToken) return;
        stopVoicePreview("Não foi possível reproduzir o áudio desta amostra.");
      };
      await voicePreviewAudio.play();
    } catch (error) {
      if (requestToken !== voicePreviewToken) return;
      const message = error instanceof Error ? error.message : "Não foi possível gerar a amostra de voz.";
      stopVoicePreview();
      status.textContent = message;
    }
  }

  document.querySelectorAll<HTMLButtonElement>(".settings-tab-btn[data-tab]").forEach((tabButton) => {
    tabButton.addEventListener("click", () => {
      if (tabButton.dataset.tab !== "voice") stopVoicePreview();
    });
  });
  document.querySelectorAll<HTMLButtonElement>(".voice-persona-tab").forEach((tabButton) => {
    tabButton.addEventListener("click", () => stopVoicePreview());
  });

  const voiceSearchInput = document.getElementById("voice-search-input") as HTMLInputElement | null;
  const voiceChips = document.querySelectorAll<HTMLButtonElement>(".voice-chip");
  const jinxVoiceSearchInput = document.getElementById("voice-jinx-search-input") as HTMLInputElement | null;
  const jinxVoiceChips = document.querySelectorAll<HTMLButtonElement>(".voice-chip-jinx");
  const voiceTabBtnElo = document.getElementById("voice-tab-btn-elo") as HTMLButtonElement | null;
  const voiceTabBtnJinx = document.getElementById("voice-tab-btn-jinx") as HTMLButtonElement | null;

  if (voiceSearchInput) {
    voiceSearchInput.addEventListener("input", () => {
      currentSearchQuery = voiceSearchInput.value.trim().toLowerCase();
      if (currentConfig) {
        renderVoiceCards(currentConfig.available_voices, selectedVoice);
      }
    });
  }

  voiceChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      voiceChips.forEach((c) => c.classList.remove("is-active"));
      chip.classList.add("is-active");
      currentGenderFilter = chip.getAttribute("data-gender") || "all";
      if (currentConfig) {
        renderVoiceCards(currentConfig.available_voices, selectedVoice);
      }
    });
  });

  if (jinxVoiceSearchInput) {
    jinxVoiceSearchInput.addEventListener("input", () => {
      jinxSearchQuery = jinxVoiceSearchInput.value.trim().toLowerCase();
      if (currentConfig) {
        renderJinxVoiceCards(currentConfig.available_voices, selectedJinxVoice);
      }
    });
  }

  jinxVoiceChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      jinxVoiceChips.forEach((c) => c.classList.remove("is-active"));
      chip.classList.add("is-active");
      jinxGenderFilter = chip.getAttribute("data-jinx-gender") || "feminina";
      if (currentConfig) {
        renderJinxVoiceCards(currentConfig.available_voices, selectedJinxVoice);
      }
    });
  });

  if (voiceTabBtnElo && voiceTabBtnJinx) {
    voiceTabBtnElo.addEventListener("click", () => {
      voiceTabBtnElo.classList.add("is-active");
      voiceTabBtnJinx.classList.remove("is-active");
      document.getElementById("voice-section-elo")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });

    voiceTabBtnJinx.addEventListener("click", () => {
      voiceTabBtnJinx.classList.add("is-active");
      voiceTabBtnElo.classList.remove("is-active");
      document.getElementById("voice-section-jinx")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  // Ativação do efeito LED holográfico dual-glow em todos os inputs do painel
  document.querySelectorAll<HTMLElement>(".settings-input, .settings-textarea, .voice-search-input, .voice-search-input-jinx, #diary-search-input").forEach((el) => {
    el.addEventListener("focus", () => el.classList.add("is-focused"));
    el.addEventListener("blur", () => el.classList.remove("is-focused"));
  });

  // Tab Switching
  const tabBtns = document.querySelectorAll<HTMLButtonElement>(".settings-tab-btn");
  const tabPanels = document.querySelectorAll<HTMLDivElement>(".settings-tab-panel");
  const guideBanner = document.getElementById("settings-guide-banner") as HTMLDivElement | null;
  const guideBannerText = document.getElementById("settings-guide-banner-text") as HTMLSpanElement | null;
  const guideBannerClose = document.getElementById("settings-guide-banner-close") as HTMLButtonElement | null;
  const doctorBadge = document.getElementById("elo-doctor-badge") as HTMLSpanElement | null;
  const doctorRunBtn = document.getElementById("elo-doctor-run-btn") as HTMLButtonElement | null;
  const doctorCopyBtn = document.getElementById("elo-doctor-copy-btn") as HTMLButtonElement | null;
  const doctorDownloadBtn = document.getElementById("elo-doctor-download-btn") as HTMLButtonElement | null;
  const doctorChecksEl = document.getElementById("elo-doctor-checks") as HTMLDivElement | null;
  const doctorMarkdownEl = document.getElementById("elo-doctor-markdown") as HTMLTextAreaElement | null;
  let lastDoctorMarkdown = "";

  // Conatus & Emoções (Monitor Somente Leitura)
  const conatusStageEl = document.getElementById("conatus-settings-stage") as HTMLDivElement | null;
  const conatusViewEloBtn = document.getElementById("conatus-view-elo-btn") as HTMLButtonElement | null;
  const conatusViewJinxBtn = document.getElementById("conatus-view-jinx-btn") as HTMLButtonElement | null;
  const conatusRefreshBtn = document.getElementById("conatus-refresh-btn") as HTMLButtonElement | null;
  const conatusProjectHudBtn = document.getElementById("conatus-project-hud-btn") as HTMLButtonElement | null;
  let conatusViewPersona: "elo" | "jinx" = document.documentElement.dataset.persona === "jinx" ? "jinx" : "elo";
  let lastLoadedConatusPayload: Record<string, any> | null = null;
  let conatusLoadSequence = 0;

  function escapeConatusHtml(value: unknown): string {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeHexColor(value: unknown, fallback = "#a78bfa"): string {
    return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
  }

  function syncConatusPersonaButtons(persona: "elo" | "jinx") {
    conatusViewPersona = persona;
    conatusViewEloBtn?.classList.toggle("is-active", persona === "elo");
    conatusViewJinxBtn?.classList.toggle("is-active", persona === "jinx");
    conatusViewEloBtn?.setAttribute("aria-pressed", String(persona === "elo"));
    conatusViewJinxBtn?.setAttribute("aria-pressed", String(persona === "jinx"));
    if (conatusViewEloBtn && agentNameInput?.value.trim()) {
      conatusViewEloBtn.textContent = agentNameInput.value.trim();
    }
    if (conatusViewJinxBtn && jinxNameInput?.value.trim()) {
      conatusViewJinxBtn.textContent = jinxNameInput.value.trim();
    }
  }

  function renderConatusSettingsPanel(data: Record<string, any>) {
    if (!conatusStageEl) return;
    lastLoadedConatusPayload = data;

    const persona: "elo" | "jinx" = data.persona === "jinx" ? "jinx" : "elo";
    const personaLabel = String(
      (persona === "jinx" ? conatusViewJinxBtn?.textContent : conatusViewEloBtn?.textContent)?.trim() ||
        (persona === "jinx" ? "Jinx" : "ULTRON")
    );
    const score = typeof data.score === "number" && Number.isFinite(data.score)
      ? Math.max(0, Math.min(100, Math.round(data.score)))
      : 72;
    const delta = typeof data.delta === "number" && Number.isFinite(data.delta) ? Math.round(data.delta) : 0;
    const emotionKey = String(data.canonical_emotion || data.emotion || "serenidade").toLowerCase();
    const emotion = String(data.display_emotion || data.emotion || "serenidade");
    const affect = String(data.affect || "Serenitas / Harmonia");
    const word = String(data.word || "PAZ").toUpperCase();
    const category = String(data.category || "Serena");
    const reflection = String(data.reflection || "Equilíbrio natural pronto para evoluir ao lado do usuário.");
    const activeColor = safeHexColor(data.color, "#a78bfa");
    const inferredMoodTier = score <= 45 ? "baixo" : score <= 74 ? "mediano" : "alto";
    const requestedMoodTier = String(data.mood_tier || "").toLowerCase();
    const moodTier = ["baixo", "mediano", "alto"].includes(requestedMoodTier) ? requestedMoodTier : inferredMoodTier;
    const moodLabel = String(
      data.mood_label ||
        (moodTier === "baixo" ? "Abatido / Sensível" : moodTier === "mediano" ? "Equilibrado / Focado" : "Alegre / Radiante")
    );
    const voiceTone = String(
      data.voice_tone ||
        (moodTier === "baixo"
          ? "Tom mais baixo, calmo e sensível"
          : moodTier === "mediano"
            ? "Tom equilibrado, natural e sereno"
            : "Tom alegre, leve e vibrante")
    );
    const voiceShort = moodTier === "baixo" ? "Voz Sensível" : moodTier === "mediano" ? "Voz Equilibrada" : "Voz Alegre";
    const metrics = (data.metrics && typeof data.metrics === "object") ? data.metrics : {};
    const safeCount = (value: unknown) => {
      const parsed = Number(value);
      return Number.isFinite(parsed) ? Math.max(0, Math.round(parsed)) : 0;
    };
    const tasksCount = safeCount(metrics.tasks_completed);
    const praisesCount = safeCount(metrics.praises_received);
    const creativeCount = safeCount(metrics.creative_moments);
    const errorsCount = safeCount(metrics.errors_total);
    const palette: Array<{ label: string; color: string; category: string; is_active?: boolean }> =
      Array.isArray(data.palette) ? data.palette.filter((item: unknown) => item && typeof item === "object") : [];
    const history: Array<Record<string, any>> = Array.isArray(data.history)
      ? data.history.filter((item: unknown) => item && typeof item === "object")
      : [];

    const ringRadius = 34;
    const ringCirc = 2 * Math.PI * ringRadius;
    const ringOffset = ringCirc * (1 - score / 100);
    const meterStart = moodTier === "baixo" ? "#60a5fa" : moodTier === "mediano" ? "#38bdf8" : "#34d399";
    const deltaHtml =
      delta !== 0
        ? `<span class="hud-conatus-delta ${delta > 0 ? "is-up" : "is-down"}">${delta > 0 ? `+${delta}` : `${delta}`} pts</span>`
        : "";

    const pillsHtml = palette
      .map((p) => {
        const isActive = Boolean(p.is_active || String(p.label || "").toLowerCase() === emotionKey);
        const col = safeHexColor(p.color, "#a78bfa");
        return `
          <div class="hud-conatus-pill ${isActive ? "is-active" : ""}" style="--pill-color: ${col}; --pill-color-bg: ${col}24; --pill-color-glow: ${col}55;" title="${escapeConatusHtml(p.category)}: ${escapeConatusHtml(String(p.label || "").toUpperCase())}">
            <span class="hud-conatus-pill-dot" style="background: ${col};"></span>
            <span class="hud-conatus-pill-name">${escapeConatusHtml(p.label)}</span>
          </div>
        `;
      })
      .join("");

    const historyItemsHtml = history.slice(0, 5).map((h) => {
      const hDelta = Number(h.delta ?? 0);
      const hDeltaLabel = hDelta > 0 ? `+${hDelta}` : hDelta < 0 ? `${hDelta}` : "0";
      const hDeltaCls = hDelta > 0 ? "is-up" : hDelta < 0 ? "is-down" : "is-flat";
      const hTs = String(h.ts || "").replace("T", " ").slice(0, 16);
      const hEmo = String(h.display_emotion || h.emotion || "serenidade").toUpperCase();
      const hNote = String(h.text || h.reflection || "").trim();
      const rawHistoryScore = Number(h.score);
      const historyScore = Number.isFinite(rawHistoryScore) ? Math.max(0, Math.min(100, Math.round(rawHistoryScore))) : score;
      return `
        <div class="conatus-history-item">
          <div class="conatus-history-left">
            <span class="conatus-history-emo">${escapeConatusHtml(hEmo)}</span>
            <span class="conatus-history-note">${escapeConatusHtml(hNote || "Transição emocional registrada")}</span>
          </div>
          <div class="conatus-history-right">
            <span class="conatus-history-score">${historyScore}/100</span>
            <span class="conatus-history-delta ${hDeltaCls}">${escapeConatusHtml(hDeltaLabel)}</span>
            ${hTs ? `<span class="conatus-history-ts">${escapeConatusHtml(hTs)}</span>` : ""}
          </div>
        </div>
      `;
    }).join("");

    conatusStageEl.innerHTML = `
      <div class="conatus-settings-card" data-conatus-persona="${persona}" style="--conatus-accent: ${activeColor}; --conatus-glow: ${activeColor}33;">
        <div class="conatus-settings-persona-label">ESTADO EMOCIONAL DE <strong>${escapeConatusHtml(personaLabel)}</strong></div>
        <div class="conatus-settings-hero">
          <div class="conatus-settings-ring-wrap">
            <svg class="conatus-settings-ring-svg" viewBox="0 0 84 84" aria-hidden="true">
              <circle class="hud-conatus-ring-bg" cx="42" cy="42" r="${ringRadius}"></circle>
              <circle class="hud-conatus-ring-progress" cx="42" cy="42" r="${ringRadius}"
                style="stroke: ${activeColor}; stroke-dasharray: ${ringCirc.toFixed(1)}; stroke-dashoffset: ${ringOffset.toFixed(1)}; filter: drop-shadow(0 0 6px ${activeColor}88);"></circle>
            </svg>
            <div class="hud-conatus-score-inner">
              <span class="conatus-settings-score-num">${score}%</span>
              <span class="hud-conatus-score-denom">${score}/100</span>
            </div>
          </div>

          <div class="conatus-settings-summary">
            <div class="conatus-settings-title-row">
              <span class="hud-conatus-affect-dot" style="background: ${activeColor}; box-shadow: 0 0 10px ${activeColor};"></span>
              <span class="conatus-settings-affect">${escapeConatusHtml(affect)}</span>
              ${deltaHtml}
              <span class="hud-conatus-category-tag" style="margin-left:auto; border-color: ${activeColor}88; color: ${activeColor};">
                ${escapeConatusHtml(category.toUpperCase())} • ${escapeConatusHtml(word)}
              </span>
            </div>
            <div class="hud-conatus-meter-track">
              <div class="hud-conatus-meter-fill" style="width: ${score}%; background: linear-gradient(90deg, ${meterStart}, ${activeColor}); box-shadow: 0 0 10px ${activeColor}88;"></div>
            </div>
            <div class="conatus-settings-subrow">
              <span>Faixa emocional: <strong style="color: ${activeColor};">${escapeConatusHtml(moodLabel)}</strong></span>
              <span>🎙 ${escapeConatusHtml(voiceTone)}</span>
            </div>
          </div>
        </div>

        <div class="conatus-settings-metrics-grid">
          <div class="conatus-metric-tile">
            <span class="conatus-metric-label">Acertos</span>
            <strong class="conatus-metric-val">${tasksCount}</strong>
          </div>
          <div class="conatus-metric-tile">
            <span class="conatus-metric-label">Elogios</span>
            <strong class="conatus-metric-val">${praisesCount}</strong>
          </div>
          <div class="conatus-metric-tile">
            <span class="conatus-metric-label">Criatividade</span>
            <strong class="conatus-metric-val">${creativeCount}</strong>
          </div>
          <div class="conatus-metric-tile">
            <span class="conatus-metric-label">Tom Vocal</span>
            <strong class="conatus-metric-val is-voice" style="color: ${activeColor};">${escapeConatusHtml(voiceShort)}</strong>
          </div>
        </div>

        <div class="hud-conatus-reflection-box" style="border-left-color: ${activeColor};">
          <p class="hud-conatus-reflection-text">“${escapeConatusHtml(reflection)}”</p>
        </div>

        <div class="hud-conatus-matrix-section">
          <div class="hud-conatus-matrix-header">
            <span>ESPECTRO AFETIVO (${palette.length} EMOÇÕES)</span>
            <span>SENTIMENTO ATIVO: <strong style="color: ${activeColor};">${escapeConatusHtml(emotion.toUpperCase())}</strong></span>
          </div>
          <div class="hud-conatus-matrix-grid conatus-settings-matrix-grid">
            ${pillsHtml}
          </div>
        </div>

        <div class="conatus-history-section">
          <div class="hud-conatus-matrix-header">
            <span>EVOLUÇÃO RECENTE (ÚLTIMAS 5 VARIAÇÕES)</span>
            <span>${errorsCount > 0 ? `${errorsCount} ${errorsCount === 1 ? "erro registrado" : "erros registrados"}` : "Nenhum erro registrado"}</span>
          </div>
          ${historyItemsHtml
            ? `<div class="conatus-history-list">${historyItemsHtml}</div>`
            : `<p class="conatus-history-empty">Ainda não há transições emocionais registradas para esta persona.</p>`}
        </div>
      </div>
    `;
  }

  async function loadConatusPanel(personaOverride?: "elo" | "jinx") {
    const target: "elo" | "jinx" =
      personaOverride || (document.documentElement.dataset.persona === "jinx" ? "jinx" : conatusViewPersona);
    const requestSequence = ++conatusLoadSequence;
    syncConatusPersonaButtons(target);
    if (!conatusStageEl) return;
    conatusStageEl.setAttribute("aria-busy", "true");
    conatusStageEl.innerHTML = `<div class="conatus-settings-loading" role="status">Carregando Conatus de ${target === "jinx" ? "Jinx" : "ULTRON"}...</div>`;
    try {
      const resp = await fetch(`/api/conatus?persona=${encodeURIComponent(target)}`, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      if (requestSequence !== conatusLoadSequence || target !== conatusViewPersona) return;
      if (!data || typeof data !== "object" || Array.isArray(data) || data.persona !== target || typeof data.score !== "number" || !Number.isFinite(data.score)) {
        throw new Error("Resposta do Conatus inválida.");
      }
      renderConatusSettingsPanel(data);
    } catch {
      if (requestSequence !== conatusLoadSequence || target !== conatusViewPersona) return;
      lastLoadedConatusPayload = null;
      conatusStageEl.innerHTML = `<div class="conatus-settings-loading" role="status">Não foi possível consultar o Conatus agora. Tente clicar em Atualizar.</div>`;
    } finally {
      if (requestSequence === conatusLoadSequence) conatusStageEl.removeAttribute("aria-busy");
    }
  }

  conatusViewEloBtn?.addEventListener("click", () => { void loadConatusPanel("elo"); });
  conatusViewJinxBtn?.addEventListener("click", () => { void loadConatusPanel("jinx"); });
  conatusRefreshBtn?.addEventListener("click", () => { void loadConatusPanel(conatusViewPersona); });
  conatusProjectHudBtn?.addEventListener("click", async () => {
    if (!lastLoadedConatusPayload || lastLoadedConatusPayload.persona !== conatusViewPersona) {
      await loadConatusPanel(conatusViewPersona);
    }
    const payload = lastLoadedConatusPayload;
    if (!payload) return;
    closeSettings();
    const showHud = (window as unknown as { showHolographicConatus?: (d: Record<string, any>) => void }).showHolographicConatus;
    if (typeof showHud === "function") {
      setTimeout(() => showHud(payload), 140);
    }
  });

  const telemetryStageEl = document.getElementById("telemetry-settings-stage");
  const telemetryRefreshBtn = document.getElementById("telemetry-refresh-btn");
  const telemetryProjectHudBtn = document.getElementById("telemetry-project-hud-btn");
  let lastLoadedTelemetryPayload: Record<string, any> | null = null;

  async function loadQuotaTelemetryPanel() {
    if (!telemetryStageEl) return;
    try {
      const resp = await fetch("/api/telemetry/quota", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      lastLoadedTelemetryPayload = data;
      renderQuotaTelemetrySettingsPanel(data);
    } catch {
      telemetryStageEl.innerHTML = `<div class="conatus-settings-loading">Não foi possível carregar a telemetria no momento. Clique em Atualizar para tentar novamente.</div>`;
    }
  }

  function renderQuotaTelemetrySettingsPanel(data: Record<string, any>) {
    if (!telemetryStageEl) return;
    const healthStatus = String(data.health?.status || "healthy").toLowerCase();
    const statusBadge = healthStatus === "critical"
      ? `<span class="hud-quota-badge is-critical"><span class="hud-quota-dot is-critical"></span> CRÍTICO</span>`
      : healthStatus === "warning"
        ? `<span class="hud-quota-badge is-warning"><span class="hud-quota-dot is-warning"></span> ALERTA DE CONSUMO</span>`
        : `<span class="hud-quota-badge is-healthy"><span class="hud-quota-dot is-healthy"></span> NORMAL • COTA ESTÁVEL</span>`;

    const totalTokens = (data.daily?.total_tokens || 0).toLocaleString("pt-BR");
    const inputTokens = (data.daily?.total_input_tokens || 0).toLocaleString("pt-BR");
    const outputTokens = (data.daily?.total_output_tokens || 0).toLocaleString("pt-BR");
    const rpm = data.rolling?.rpm || 0;
    const tpm = (data.rolling?.tpm || 0).toLocaleString("pt-BR");
    const requests = data.daily?.total_requests || 0;
    const costUsd = typeof data.cost_usd === "number" ? data.cost_usd.toFixed(4) : "0.0000";
    const costBrl = typeof data.cost_brl === "number" ? data.cost_brl.toFixed(2) : "0.00";
    const latency = formatQuotaLatency(data.latency_by_source_ms);
    const keyPreview = data.active_key_preview || "Configurada";

    const modelsList = Object.entries(data.daily?.by_model || {}).map(([modelName, mdata]: [string, any]) => {
      const mReqs = mdata.requests || 0;
      const mToks = (mdata.total_tokens || 0).toLocaleString("pt-BR");
      return `
        <div class="telemetry-model-row">
          <span class="telemetry-model-name">${modelName}</span>
          <span class="telemetry-model-reqs">${mReqs} chamadas</span>
          <span class="telemetry-model-toks">${mToks} tokens</span>
        </div>
      `;
    }).join("") || `<div style="color:rgba(255,255,255,0.4); font-size:0.8rem; padding:8px 0;">Nenhuma requisição registrada hoje até o momento.</div>`;

    telemetryStageEl.innerHTML = `
      <div class="telemetry-panel-container">
        <div class="telemetry-grid">
          <div class="telemetry-card is-primary">
            <div class="telemetry-card-label">TOKENS TOTAIS HOJE</div>
            <div class="telemetry-card-val">${totalTokens}</div>
            <div class="telemetry-card-sub">Entrada: ${inputTokens} | Saída: ${outputTokens}</div>
          </div>

          <div class="telemetry-card is-accent">
            <div class="telemetry-card-label">CUSTO ESTIMADO HOJE</div>
            <div class="telemetry-card-val">US$ ${costUsd}</div>
            <div class="telemetry-card-sub">~ R$ ${costBrl} (Base Flash + Live Áudio)</div>
          </div>

          <div class="telemetry-card">
            <div class="telemetry-card-label">TAXA ATUAL (JANELA 60s)</div>
            <div class="telemetry-card-val">${rpm} <span class="unit">RPM</span> · ${tpm} <span class="unit">TPM</span></div>
            <div class="telemetry-card-sub">Status: ${statusBadge}</div>
          </div>

          <div class="telemetry-card">
            <div class="telemetry-card-label">CHAVE ATIVA &amp; LATÊNCIA</div>
            <div class="telemetry-card-val is-key">${keyPreview}</div>
            <div class="telemetry-card-sub" title="Texto até a resposta completa. Live até o primeiro áudio, a partir do envio do texto ou da última transcrição de voz.">${requests} chamadas · Média em 5 min<br>${latency}</div>
          </div>
        </div>

        <div class="telemetry-breakdown-box">
          <div class="telemetry-section-title">Detalhamento por Modelo (Hoje)</div>
          <div class="telemetry-models-list">
            ${modelsList}
          </div>
        </div>

        <div class="telemetry-pricing-info">
          <strong>Base de Cálculo Estimada da Google:</strong>
          <ul>
            <li><strong>Gemini 3.8 Flash &amp; Família 3.x / Neon (Texto):</strong> Entrada US$ 0,10/1M tokens | Saída US$ 0,40/1M tokens.</li>
            <li><strong>Gemini Multimodal Live (Voz):</strong> Entrada de áudio ~$0,70/1M tokens | Saída de áudio ~$2,00/1M tokens (~US$ 0,06 por 1.000 segundos de fala).</li>
            <li><strong>Cota Segura Recomendada:</strong> 15 RPM no Free Tier (sem cota de cartão) ou Pay-As-You-Go no Google AI Studio para conversar sem limites.</li>
          </ul>
        </div>
      </div>
    `;
  }

  telemetryRefreshBtn?.addEventListener("click", () => { void loadQuotaTelemetryPanel(); });
  telemetryProjectHudBtn?.addEventListener("click", async () => {
    if (!lastLoadedTelemetryPayload) {
      await loadQuotaTelemetryPanel();
    }
    const payload = lastLoadedTelemetryPayload;
    if (!payload) return;
    closeSettings();
    try {
      void fetch("/api/telemetry/quota/project", { method: "POST" });
    } catch {
      // fallback
    }
    const showHud = (window as unknown as { showHolographicQuotaTelemetry?: (d: Record<string, any>) => void }).showHolographicQuotaTelemetry;
    if (typeof showHud === "function") {
      setTimeout(() => showHud(payload), 140);
    }
  });

  if (guideBannerClose && guideBanner) {
    guideBannerClose.addEventListener("click", () => {
      guideBanner.hidden = true;
    });
  }

  let currentActiveTab = "general";
  let currentHighlightId = "";

  function reportUiPanelState(isOpen: boolean, tabOverride?: string, highlightOverride?: string) {
    const domTab = document.querySelector<HTMLElement>(".settings-tab-btn.is-active")?.getAttribute("data-tab") || "general";
    const activeTab = String(tabOverride || currentActiveTab || domTab || "general");
    currentActiveTab = activeTab;
    if (!isOpen) {
      currentHighlightId = "";
    } else if (highlightOverride !== undefined) {
      currentHighlightId = String(highlightOverride || "");
    }
    const payload = {
      settings_open: isOpen,
      active_tab: activeTab,
      highlight: isOpen ? currentHighlightId : "",
    };
    window.dispatchEvent(new CustomEvent("elo:ui-panel-state", { detail: payload }));
    if (typeof fetch === "function") {
      void fetch("/api/ui/state", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }).catch(() => {});
    }
  }

  function activateTab(tabId: string | null | undefined) {
    if (!tabId) return;
    const targetBtn = Array.from(tabBtns).find((b) => b.getAttribute("data-tab") === tabId);
    const activePanel = document.getElementById(`tab-panel-${tabId}`);
    if (!targetBtn || !activePanel) return;

    tabBtns.forEach((b) => b.classList.remove("is-active"));
    tabPanels.forEach((p) => p.classList.remove("is-active"));
    targetBtn.classList.add("is-active");
    activePanel.classList.add("is-active");
    currentActiveTab = tabId;
    const contentPane = document.querySelector<HTMLElement>('.settings-content-pane');
    if (contentPane) contentPane.scrollTop = 0;
    if (settingsDrawer && !settingsDrawer.classList.contains("is-closed")) {
      reportUiPanelState(true, tabId);
    }
    if (tabId === "conatus") {
      const activeP: "elo" | "jinx" = document.documentElement.dataset.persona === "jinx" ? "jinx" : "elo";
      void loadConatusPanel(activeP);
    } else if (tabId === "mcp") {
      void loadOfficialMcpPresets();
    } else if (tabId === "telemetry") {
      void loadQuotaTelemetryPanel();
    }
  }

  let highlightTimer: ReturnType<typeof setTimeout> | null = null;

  function highlightSection(sectionId: string | undefined) {
    if (highlightTimer) {
      clearTimeout(highlightTimer);
      highlightTimer = null;
    }
    document.querySelectorAll(".elo-field-highlight").forEach((el) => el.classList.remove("elo-field-highlight"));
    currentHighlightId = String(sectionId || "");
    if (!sectionId) return;
    if (sectionId === "voice-section-jinx" && voiceTabBtnJinx && voiceTabBtnElo) {
      voiceTabBtnJinx.classList.add("is-active");
      voiceTabBtnElo.classList.remove("is-active");
    } else if (sectionId === "voice-section-elo" && voiceTabBtnElo && voiceTabBtnJinx) {
      voiceTabBtnElo.classList.add("is-active");
      voiceTabBtnJinx.classList.remove("is-active");
    }
    const rawTarget = document.getElementById(sectionId);
    if (!rawTarget) return;
    const highlightTarget = (rawTarget.closest(".voice-persona-section, .settings-label, .settings-form-group, .elo-doctor-panel") as HTMLElement | null) || rawTarget;
    highlightTarget.classList.add("elo-field-highlight");
    if (settingsDrawer && !settingsDrawer.classList.contains("is-closed")) {
      reportUiPanelState(true, undefined, currentHighlightId);
    }
    try {
      if (typeof highlightTarget.scrollIntoView === "function") {
        highlightTarget.scrollIntoView({ behavior: "smooth", block: "center" });
      }
      if (rawTarget.id === "setting-performance-mode") {
        document.getElementById("custom-performance-mode-trigger")?.focus();
      } else if (rawTarget.id === "setting-fx-intensity") {
        document.getElementById("custom-fx-intensity-trigger")?.focus();
      } else if ("focus" in rawTarget && typeof (rawTarget as HTMLElement).focus === "function") {
        (rawTarget as HTMLElement).focus();
      }
    } catch {
      // ignore focus/scroll quirks in headless/test DOM
    }
    highlightTimer = setTimeout(() => {
      highlightTarget.classList.remove("elo-field-highlight");
      highlightTimer = null;
    }, 6500);
  }

  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activateTab(btn.getAttribute("data-tab"));
    });
  });

  const updateCheckBtn = document.getElementById("update-check-btn") as HTMLButtonElement | null;
  const updateApplyBtn = document.getElementById("update-apply-btn") as HTMLButtonElement | null;
  const updateStatus = document.getElementById("update-status") as HTMLDivElement | null;

  updateCheckBtn?.addEventListener("click", async () => {
    updateCheckBtn.disabled = true;
    updateCheckBtn.textContent = "Consultando repositório...";
    if (updateStatus) updateStatus.textContent = "Verificando a versão oficial do ULTRON Neural...";
    if (updateApplyBtn) updateApplyBtn.hidden = true;
    try {
      const response = await fetch("/api/update/check", { cache: "no-store" });
      const result = await response.json();
      if (!response.ok || result.ok === false) {
        throw new Error(result.error || "Não foi possível consultar as atualizações.");
      }
      if (updateStatus) {
        const versionValue = result.latest_version || result.latest_commit;
        const version = versionValue ? ` Versão consultada: ${versionValue}.` : "";
        updateStatus.textContent = `${result.message || "Consulta concluída."}${version}`;
      }
      if (updateApplyBtn) updateApplyBtn.hidden = !result.can_apply;
    } catch (error) {
      if (updateStatus) updateStatus.textContent = error instanceof Error ? error.message : "Falha ao consultar as atualizações.";
    } finally {
      updateCheckBtn.disabled = false;
      updateCheckBtn.textContent = "Buscar atualizações";
    }
  });

  updateApplyBtn?.addEventListener("click", async () => {
    updateApplyBtn.disabled = true;
    updateApplyBtn.textContent = "Preparando instalador...";
    if (updateStatus) updateStatus.textContent = "Baixando e verificando o instalador oficial...";
    try {
      const response = await fetch("/api/update/apply", { method: "POST" });
      const result = await response.json();
      if (!response.ok || result.ok === false) {
        throw new Error(result.error || "Não foi possível aplicar as atualizações.");
      }
      if (updateStatus) updateStatus.textContent = result.message || "Atualização concluída.";
      if (result.updated) updateApplyBtn.hidden = true;
    } catch (error) {
      if (updateStatus) updateStatus.textContent = error instanceof Error ? error.message : "Falha ao aplicar as atualizações.";
    } finally {
      updateApplyBtn.disabled = false;
      updateApplyBtn.textContent = "Instalar atualização";
    }
  });

  let closeSettingsTimer: ReturnType<typeof setTimeout> | null = null;

  function openSettings(ev?: Event) {
    if (closeSettingsTimer) {
      clearTimeout(closeSettingsTimer);
      closeSettingsTimer = null;
    }
    if (settingsDrawer) {
      const wasClosed = settingsDrawer.classList.contains("is-closed");
      settingsDrawer.classList.remove("is-closed");
      if (wasClosed) {
        loadConfig();
        void loadOfficialMcpPresets();
      }
      const detail = ev && "detail" in ev
        ? (ev as CustomEvent<{ tab?: string; highlight?: string; reason?: string }>).detail
        : undefined;
      if (detail?.tab) {
        activateTab(detail.tab);
      } else if (currentActiveTab === "conatus") {
        const activeP: "elo" | "jinx" = document.documentElement.dataset.persona === "jinx" ? "jinx" : "elo";
        void loadConatusPanel(activeP);
      } else if (currentActiveTab === "telemetry") {
        void loadQuotaTelemetryPanel();
      }
      if (guideBanner && guideBannerText) {
        if (detail?.reason) {
          guideBannerText.textContent = detail.reason;
          guideBanner.hidden = false;
        } else {
          guideBanner.hidden = true;
          guideBannerText.textContent = "";
        }
      }
      reportUiPanelState(true, detail?.tab || currentActiveTab, detail?.highlight || "");
      setTimeout(() => {
        if (detail?.highlight) {
          highlightSection(detail.highlight);
        } else if (!detail?.tab || detail.tab === "general") {
          apiKeyInput?.focus();
        }
      }, 60);
    }
  }

  function closeSettings() {
    stopVoicePreview();
    if (closeSettingsTimer) {
      clearTimeout(closeSettingsTimer);
      closeSettingsTimer = null;
    }
    if (settingsDrawer) {
      settingsDrawer.classList.add("is-closed");
    }
    closeMcpDialog();
    reportUiPanelState(false, currentActiveTab, "");
  }

  if (settingsBtn) settingsBtn.addEventListener("click", openSettings);
  if (settingsCloseBtn) settingsCloseBtn.addEventListener("click", closeSettings);
  if (settingsCancelBtn) settingsCancelBtn.addEventListener("click", closeSettings);
  window.addEventListener("elo:open-settings", openSettings);
  window.addEventListener("elo:close-settings", (ev: Event) => {
    const detail = (ev as CustomEvent<{ save_changes?: boolean; reason?: string }>).detail;
    const isDrawerOpen = Boolean(settingsDrawer && !settingsDrawer.classList.contains("is-closed"));
    if (detail?.save_changes && isDrawerOpen && settingsSaveBtn && !settingsSaveBtn.disabled) {
      settingsSaveBtn.click();
      return;
    }
    closeSettings();
  });
  window.addEventListener("elo:settings-synced", (ev: Event) => {
    const detail = (ev as CustomEvent<{
      config?: EloConfig;
      tab?: string;
      highlight?: string;
      updated_fields?: string[];
      open_panel?: boolean;
      close_panel?: boolean;
    }>).detail;
    if (detail?.config) {
      currentConfig = detail.config;
      renderConfig(detail.config);
      try {
        window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: detail.config }));
      } catch {}
    } else {
      void loadConfig();
    }
    if (detail?.close_panel) {
      closeSettings();
      return;
    }
    if (detail?.tab) {
      activateTab(detail.tab);
    }
    if (detail?.open_panel && settingsDrawer) {
      settingsDrawer.classList.remove("is-closed");
      reportUiPanelState(true, detail.tab || currentActiveTab, detail.highlight || "");
    }
    if (detail?.highlight && (detail.open_panel || (settingsDrawer && !settingsDrawer.classList.contains("is-closed")))) {
      setTimeout(() => {
        highlightSection(detail.highlight);
      }, 60);
    }
  });

  const overlay = document.getElementById("settings-drawer-overlay");
  if (overlay) overlay.addEventListener("click", closeSettings);

  const intensityMap: Record<string, { title: string; desc: string }> = {
    low: { title: "Baixa", desc: "Efeito suave e discreto (até 3 ações simultâneas)" },
    medium: { title: "Média", desc: "Equilibrada, padrão (até 5 ações simultâneas)" },
    high: { title: "Alta", desc: "Máximo destaque e visibilidade (até 8 ações simultâneas)" },
  };

  function syncCustomIntensityUI(val: string) {
    const safeVal = val === "low" || val === "high" ? val : "medium";
    const info = intensityMap[safeVal] || intensityMap.medium;

    const triggerTitle = document.getElementById("custom-fx-intensity-trigger-title");
    const triggerDesc = document.getElementById("custom-fx-intensity-trigger-desc");
    if (triggerTitle) triggerTitle.textContent = info.title;
    if (triggerDesc) triggerDesc.textContent = info.desc;

    const menu = document.getElementById("custom-fx-intensity-menu");
    if (menu) {
      const options = menu.querySelectorAll<HTMLElement>(".elo-custom-select-option");
      options.forEach((opt) => {
        const isSelected = opt.getAttribute("data-value") === safeVal;
        opt.classList.toggle("is-selected", isSelected);
        opt.setAttribute("aria-selected", isSelected ? "true" : "false");
      });
    }
  }

  function setupCustomIntensitySelect() {
    const wrapper = document.getElementById("custom-fx-intensity-wrapper");
    const trigger = document.getElementById("custom-fx-intensity-trigger");
    const menu = document.getElementById("custom-fx-intensity-menu");
    if (!wrapper || !trigger || !menu || !fxIntensitySelect) return;

    const toggleMenu = (open?: boolean) => {
      const shouldOpen = open !== undefined ? open : !wrapper.classList.contains("is-open");
      wrapper.classList.toggle("is-open", shouldOpen);
      trigger.setAttribute("aria-expanded", shouldOpen ? "true" : "false");
    };

    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      document.getElementById("custom-performance-mode-wrapper")?.classList.remove("is-open");
      toggleMenu();
    });

    const options = menu.querySelectorAll<HTMLElement>(".elo-custom-select-option");
    options.forEach((opt) => {
      opt.addEventListener("click", (e) => {
        e.stopPropagation();
        const val = opt.getAttribute("data-value");
        if (val && fxIntensitySelect) {
          fxIntensitySelect.value = val;
          fxIntensitySelect.dispatchEvent(new Event("change", { bubbles: true }));
          syncCustomIntensityUI(val);
        }
        toggleMenu(false);
        trigger.focus();
      });

      opt.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          opt.click();
        }
      });
    });

    document.addEventListener("pointerdown", (e) => {
      if (!wrapper.contains(e.target as Node)) {
        toggleMenu(false);
      }
    });

    wrapper.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        toggleMenu(false);
        trigger.focus();
      }
    });

    fxIntensitySelect.addEventListener("change", () => {
      syncCustomIntensityUI(fxIntensitySelect.value);
    });

    syncCustomIntensityUI(fxIntensitySelect.value || "medium");
  }

  setupCustomIntensitySelect();

  const performanceMap: Record<string, { title: string; desc: string }> = {
    auto: {
      title: "Automático",
      desc: "Detecta GPU/notebook e equilibra partículas, FPS e blur ao vivo",
    },
    balanced: {
      title: "Equilibrado",
      desc: "Recomendado para notebooks e vídeo integrado (suave e estável)",
    },
    lite: {
      title: "PC Fraco / Modo Leve",
      desc: "Poupa GPU/CPU, desativa blur pesado e maximiza agilidade",
    },
    high: {
      title: "Qualidade Máxima",
      desc: "GPU dedicada, 60 FPS cravados e fidelidade visual total",
    },
  };

  function syncCustomPerformanceUI(val: string) {
    const safeVal = val === "lite" || val === "balanced" || val === "high" ? val : "auto";
    const info = performanceMap[safeVal] || performanceMap.auto;

    const triggerTitle = document.getElementById("custom-performance-mode-trigger-title");
    const triggerDesc = document.getElementById("custom-performance-mode-trigger-desc");
    if (triggerTitle) triggerTitle.textContent = info.title;
    if (triggerDesc) triggerDesc.textContent = info.desc;

    const menu = document.getElementById("custom-performance-mode-menu");
    if (menu) {
      const options = menu.querySelectorAll<HTMLElement>(".elo-custom-select-option");
      options.forEach((opt) => {
        const isSelected = opt.getAttribute("data-value") === safeVal;
        opt.classList.toggle("is-selected", isSelected);
        opt.setAttribute("aria-selected", isSelected ? "true" : "false");
      });
    }
  }

  function setupCustomPerformanceSelect() {
    const wrapper = document.getElementById("custom-performance-mode-wrapper");
    const trigger = document.getElementById("custom-performance-mode-trigger");
    const menu = document.getElementById("custom-performance-mode-menu");
    if (!wrapper || !trigger || !menu || !performanceModeSelect) return;

    const toggleMenu = (open?: boolean) => {
      const shouldOpen = open !== undefined ? open : !wrapper.classList.contains("is-open");
      wrapper.classList.toggle("is-open", shouldOpen);
      trigger.setAttribute("aria-expanded", shouldOpen ? "true" : "false");
    };

    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      document.getElementById("custom-fx-intensity-wrapper")?.classList.remove("is-open");
      toggleMenu();
    });

    const options = menu.querySelectorAll<HTMLElement>(".elo-custom-select-option");
    options.forEach((opt) => {
      opt.addEventListener("click", (e) => {
        e.stopPropagation();
        const val = opt.getAttribute("data-value");
        if (val && performanceModeSelect) {
          performanceModeSelect.value = val;
          performanceModeSelect.dispatchEvent(new Event("change", { bubbles: true }));
          syncCustomPerformanceUI(val);
        }
        toggleMenu(false);
        trigger.focus();
      });

      opt.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          opt.click();
        }
      });
    });

    document.addEventListener("pointerdown", (e) => {
      if (!wrapper.contains(e.target as Node)) {
        toggleMenu(false);
      }
    });

    wrapper.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        toggleMenu(false);
        trigger.focus();
      }
    });

    performanceModeSelect.addEventListener("change", () => {
      syncCustomPerformanceUI(performanceModeSelect.value);
    });

    syncCustomPerformanceUI(performanceModeSelect.value || "auto");
  }

  setupCustomPerformanceSelect();

  async function loadConfig() {
    try {
      const resp = await fetch("/api/config");
      if (!resp.ok) throw new Error("Falha ao carregar configurações");
      const data: EloConfig = await resp.json();
      currentConfig = data;
      if (!initialKeyStateLoaded) {
        initialKeyStateLoaded = true;
        initialHasApiKey = Boolean(data.has_api_key);
        initialActiveKeyId = getActiveBankEntry(data)?.id || null;
      }
      renderConfig(data);
    } catch (err: any) {
      if (footerStatus) footerStatus.textContent = "Erro ao carregar dados";
      if (footerDot) footerDot.classList.add("is-error");
    }
  }

  function normalizeMcpData(raw: any): McpServerItem[] {
    if (!raw) return [];
    if (Array.isArray(raw)) {
      return raw.map((item) => ({
        id: item.id || `mcp-${Math.random().toString(36).slice(2, 9)}`,
        name: item.name || "Servidor MCP",
        enabled: item.enabled !== false,
        url: item.url || (item.connection && item.connection.url) || "",
        auth_header_env: item.auth_header_env || "",
        auth_mode: item.auth_mode,
        command: item.command || (item.connection && item.connection.command) || "",
        args: Array.isArray(item.args) ? item.args : (item.connection && Array.isArray(item.connection.args) ? item.connection.args : []),
        env: item.env || (item.connection && item.connection.env) || {},
        tools_count: item.tools_count || (item.name?.includes("Browser") || item.name?.includes("Computer") ? "11 ferramentas prontas" : undefined),
      }));
    }
    if (typeof raw === "object") {
      if (Array.isArray(raw.servers)) {
        return normalizeMcpData(raw.servers);
      }
      const targetObj = raw.mcpServers || raw;
      return Object.entries(targetObj).map(([key, val]: [string, any]) => ({
        id: key,
        name: val?.name || key,
        enabled: val?.enabled !== false && val?.disabled !== true,
        url: val?.url || "",
        auth_header_env: val?.auth_header_env || "",
        auth_mode: val?.auth_mode,
        command: val?.command || "",
        args: Array.isArray(val?.args) ? val.args : [],
        env: val?.env || {},
        tools_count: val?.tools_count || (key.includes("browser") || key.includes("computer") ? "11 ferramentas prontas" : undefined),
      }));
    }
    return [];
  }

  function renderIntegrationOverview() {
    const list = document.getElementById("mcp-connected-list");
    const view = document.getElementById("mcp-overview");
    if (!list || !view) return;
    const category = document.querySelector<HTMLElement>("[data-integration-tab].is-active")?.dataset.integrationTab || "mcp";
    const filter = document.getElementById("mcp-attention-only") as HTMLInputElement | null;
    const cards = Array.from(list.querySelectorAll<HTMLElement>("[data-id]"));
    const rank = (card: HTMLElement) => ({ error: 0, pending: 1, stale: 2, ready: 3, off: 4 }[card.dataset.ultronHealth || "pending"] ?? 5);
    cards.sort((a, b) => rank(a) - rank(b));
    if (cards.some((card, index) => list.children[index] !== card)) list.append(...cards);
    for (const card of cards) {
      const health = card.dataset.ultronHealth || "pending";
      const attention = ["error", "pending", "stale"].includes(health) || ["missing", "verify"].includes(card.dataset.integrationAccess || "");
      card.hidden = card.dataset.integrationCategory !== category || Boolean(filter?.checked && !attention);
    }
    const visibleCategory = cards.filter(card => card.dataset.integrationCategory === category);
    const badge = document.getElementById("mcp-connected-count");
    if (badge) badge.textContent = String(visibleCategory.length);
    const empty = document.getElementById("integration-service-empty");
    if (empty) {
      empty.hidden = visibleCategory.some(card => !card.hidden);
      empty.textContent = visibleCategory.length ? "Nenhum item precisa de atenção." : "Nenhum item cadastrado nesta seção.";
    }
    view.replaceChildren();
    const summaries = [["error", "Falhas"], ["pending", "Aguardando teste"], ["stale", "Teste antigo"], ["access", "Vínculo pendente"], ["ready", "Teste OK"], ["off", "Desativadas"]];
    for (const [state, label] of summaries) {
      const count = visibleCategory.filter(card => state === "access"
        ? ["missing", "verify"].includes(card.dataset.integrationAccess || "")
        : card.dataset.ultronHealth === state).length;
      if (count === 0) continue;
      const chip = document.createElement("span");
      chip.className = "integration-summary-chip";
      chip.dataset.state = state;
      chip.textContent = `${label} ${count}`;
      view.append(chip);
    }
  }

  function integrationCategoryFor(id: string): string {
    if (["openai-codex", "browser-agent-chrome"].includes(id)) return "plugins";
    if (["whatsapp-mcp", "whatsapp-lukashaas", "whatsapp-fmflurry", "telegram-mcp", "google_workspace_mcp", "github-mcp", "second-brain", "home-assistant", "android-tv", "windows-bluetooth"].includes(id)) return "connectors";
    return "mcp";
  }

  function integrationAccessFor(server: McpServerItem, health: string): [string, string, string] | null {
    if (!server.enabled || integrationCategoryFor(server.id) !== "connectors") return null;
    const has = (...fields: string[]) => fields.every(field => Boolean(String(server.env?.[field] ?? "").trim()));
    switch (server.id) {
      case "home-assistant": return !has("HOME_ASSISTANT_URL", "HOME_ASSISTANT_TOKEN")
        ? ["missing", "Configuração pendente", "Cadastre o endereço e o token da central nas configurações do conector."]
        : health === "ready" ? ["verified", "Central respondeu", "O último teste conseguiu listar as ferramentas da central."]
          : ["verify", "Conexão com a central a confirmar", "Teste o conector para verificar o acesso à central."];
      case "google_workspace_mcp": return !has("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET")
        ? ["missing", "OAuth pendente", "Configure as credenciais do Google antes de autorizar a conta."]
        : ["verify", "Acesso Google a confirmar", "Peça ao ULTRON: Liste minhas agendas do Google."];
      case "second-brain": return server.url === "https://mcp.notion.com/mcp"
        ? ["configured", "Notion · OAuth", "Use a aba Segundo cérebro para gerenciar a autorização e sincronizar memórias."]
        : ["missing", "Conexão pendente", "Conecte sua conta Notion pela aba Segundo cérebro."];
      case "github-mcp": return has("GITHUB_PERSONAL_ACCESS_TOKEN")
        ? ["configured", "Token configurado", "Consulte um repositório privado para confirmar o acesso."]
        : ["verify", "Login GitHub a confirmar", "A primeira consulta pode abrir a autorização do GitHub no navegador."];
      case "telegram-mcp": return has("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION_STRING")
        ? ["configured", "Sessão configurada", "Peça ao ULTRON: Consulte suas conversas do Telegram."]
        : ["missing", "Sessão Telegram pendente", "Confira a API e a sessão nas configurações do conector."];
      case "android-tv": return (server.args || []).length < 2 || !server.args?.[1]?.trim()
        ? ["missing", "TV sem endereço configurado", "Localize a TV na rede e vincule o aparelho."]
        : ["verify", "Pareamento da TV a confirmar", "Peça ao ULTRON: Qual é o estado da TV?"];
      case "windows-bluetooth": return ["on-demand", "Vínculo por aparelho", "Peça ao ULTRON para buscar um aparelho Bluetooth quando precisar."];
      default: return ["verify", "Sessão a confirmar", "Consulte o serviço; se solicitado, vincule a sessão pelo QR Code."];
    }
  }

  function mountIntegrationStatus(card: HTMLElement, server: McpServerItem) {
    const status = card.querySelector<HTMLElement>(".mcp-status-text");
    const dot = card.querySelector<HTMLElement>(".mcp-status-dot");
    const note = document.createElement("div");
    note.className = "integration-access-note";
    const accessBadge = document.createElement("span");
    accessBadge.className = "integration-access-badge";
    const accessHint = document.createElement("small");
    accessHint.className = "settings-desc";
    note.append(accessBadge, accessHint);
    const history = document.createElement("p");
    history.className = "mcp-test-history settings-desc";
    const actions = card.querySelector(".mcp-card-actions");
    actions?.insertAdjacentElement("afterend", history);
    if (actions) actions.insertAdjacentElement("afterend", note);
    const key = `ultron.mcp.last-test.${server.id}`;
    if (!mcpDiagnostics.has(server.id)) {
      try {
        const stored = JSON.parse(localStorage.getItem(key) || "null");
        if (stored && typeof stored.ok === "boolean") mcpDiagnostics.set(server.id, stored);
      } catch {}
    }
    const render = () => {
      const lastTest = mcpDiagnostics.get(server.id);
      const timestamp = new Date(lastTest?.at ?? NaN);
      const tested = Number.isFinite(timestamp.getTime());
      const health = !server.enabled ? "off" : !tested ? "pending"
        : !lastTest?.ok ? "error" : Date.now() - timestamp.getTime() > 7 * 86400000 ? "stale" : "ready";
      const access = integrationAccessFor(server, health);
      card.dataset.integrationCategory = integrationCategoryFor(server.id);
      card.dataset.ultronHealth = health;
      card.dataset.integrationAccess = access?.[0] || "";
      if (status) status.textContent = health === "error"
        ? lastTest?.detail || "Falhou no teste. Confira comando, argumentos, dependências e credenciais."
        : ({ off: "Desativada", pending: "Habilitado · Conexão não verificada", ready: "Servidor responde", stale: "Teste antigo · testar de novo" } as Record<string, string>)[health];
      if (dot) dot.className = `mcp-status-dot ${health === "error" ? "is-error" : health === "ready" ? "is-connected" : "is-paused"}`;
      note.hidden = !access;
      accessBadge.textContent = access?.[1] || "";
      accessHint.textContent = access?.[2] || "";
      history.hidden = !tested || health === "off";
      if (tested && lastTest) {
        const when = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" }).format(timestamp);
        history.textContent = `Último teste em ${when}${lastTest.ok ? ` · ${lastTest.count ?? 0} ferramentas encontradas` : ""}`;
        history.dataset.result = lastTest.ok ? "ok" : "error";
      }
      renderIntegrationOverview();
    };
    render();
    return render;
  }

  function failedMcpServers() {
    return mcpList.filter(server => server.enabled && mcpDiagnostics.get(server.id)?.ok === false);
  }

  function renderMcpRepairGuide() {
    const failed = failedMcpServers();
    if (mcpBtnRepair) mcpBtnRepair.disabled = repairingMcp || Boolean(mcpBtnTestAll?.disabled) || activeMcpTests.size > 0 || failed.length === 0;
    if (!mcpRepairGuide || !mcpRepairList) return;
    mcpRepairGuide.hidden = failed.length === 0;
    const summary = document.getElementById("mcp-repair-summary");
    if (summary) summary.textContent = `Correção assistida · ${failed.length} ${failed.length === 1 ? "falha" : "falhas"}`;
    mcpRepairList.replaceChildren();
    for (const server of failed) {
      const diagnosis = mcpDiagnostics.get(server.id)!;
      const row = document.createElement("li");
      const info = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = server.name;
      const message = document.createElement("p");
      message.className = "settings-desc";
      message.textContent = diagnosis.repairError || diagnosis.detail || "Revise os dados da conexão e teste novamente.";
      info.append(name, message);
      const action = document.createElement("button");
      action.type = "button";
      action.className = "settings-btn-inline";
      const connectNotion = server.id === "second-brain" && server.auth_mode === "oauth";
      action.textContent = connectNotion ? "Vincular Notion" : "Corrigir";
      action.disabled = repairingMcp || Boolean(mcpBtnTestAll?.disabled) || activeMcpTests.size > 0;
      action.addEventListener("click", () => {
        if (connectNotion) document.querySelector<HTMLButtonElement>('[data-tab="second-brain"]')?.click();
        else openMcpDialog(server, diagnosis);
      });
      row.append(info, action);
      mcpRepairList.append(row);
    }
  }

  document.getElementById("mcp-attention-only")?.addEventListener("change", renderIntegrationOverview);
  document.getElementById("tab-panel-mcp")?.addEventListener("integration-category-changed", renderIntegrationOverview);

  async function testMcpConnection(server: McpServerItem, save = false, repair = false): Promise<boolean> {
    activeMcpTests.add(server.id);
    renderMcpRepairGuide();
    const startingView = mcpTestViews.get(server.id);
    if (startingView) {
      startingView.button.disabled = true;
      startingView.button.textContent = repair ? "Reparando…" : "Testando…";
      const status = startingView.card.querySelector<HTMLElement>(".mcp-status-text");
      if (status) status.textContent = "Testando conexão…";
    }
    let result: McpTestResult;
    try {
      if (save && !await persistMcpListNow()) throw new Error("Não foi possível salvar a configuração MCP.");
      const response = await fetch("/api/mcp/test", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(repair ? { id: server.id, repair: true } : { id: server.id }),
        signal: AbortSignal.timeout(repair ? 240000 : 35000),
      });
      const { ok, data, status } = await parseJsonSafe(response);
      if (ok && data?.ok) {
        result = { ok: true, count: data.tool_count };
        if (data.repaired && Array.isArray(data.config?.mcp_servers)) {
          const saved = data.config.mcp_servers.find((item: McpServerItem) => item.id === server.id);
          const current = mcpList.find(item => item.id === server.id);
          if (saved && current) {
            current.command = saved.command;
            current.args = saved.args;
            if (typeof saved.url === "string") current.url = saved.url;
            if (mcpInput) mcpInput.value = JSON.stringify(mcpList, null, 2);
          }
        }
      } else {
        result = {
          ok: false, code: data?.code, repairError: data?.repair_error,
          missingCredentials: Array.isArray(data?.missing_credentials) ? data.missing_credentials : [],
          detail: data?.error || `Falha ao testar conexão (HTTP ${status}).`,
        };
      }
    } catch (error) {
      result = { ok: false, detail: error instanceof Error ? error.message : "Não foi possível testar esta integração." };
    } finally {
      activeMcpTests.delete(server.id);
    }
    const recorded = { ...result, at: new Date().toISOString() };
    mcpDiagnostics.set(server.id, recorded);
    try { localStorage.setItem(`ultron.mcp.last-test.${server.id}`, JSON.stringify(recorded)); } catch {}
    const view = mcpTestViews.get(server.id);
    if (view) {
      view.button.disabled = !mcpList.some(item => item.id === server.id && item.enabled);
      view.button.textContent = "Testar";
      view.update();
    }
    renderMcpRepairGuide();
    return result.ok;
  }

  function renderMcpList() {
    const escapeHtml = (text: string) => text.replace(/[&<>"']/g, char => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[char]!));
    if (mcpConnectedCount) {
      mcpConnectedCount.textContent = String(mcpList.length);
    }
    if (mcpInput) {
      mcpInput.value = JSON.stringify(mcpList, null, 2);
    }
    mcpTestViews.clear();
    if (!mcpConnectedList) return;
    mcpConnectedList.innerHTML = "";

    if (mcpList.length === 0) {
      mcpConnectedList.innerHTML = `
        <div style="padding: 24px; text-align: center; color: rgba(255,255,255,0.5); font-size: 0.85rem; border: 1px dashed rgba(255,255,255,0.15); border-radius: 12px;">
          Nenhum servidor MCP configurado no momento.<br/>
          Use os botões acima ou escolha um servidor oficial do repositório abaixo para começar.
        </div>
      `;

      renderRepoGrid();
      renderMcpRepairGuide();
      document.getElementById("tab-panel-mcp")?.dispatchEvent(new Event("integration-category-changed"));
      return;
    }

    mcpList.forEach((srv) => {
      const safeName = escapeHtml(srv.name);
      const isConnected = srv.enabled;
      const presetMatch = OFFICIAL_MCP_PRESETS.find((p) => p.id === srv.id);
      const statusText = isConnected
        ? presetMatch?.detected
          ? `Ativo · Pronto no PC${presetMatch.detected_version ? ` (${presetMatch.detected_version})` : ""}`
          : "Habilitado · Conexão não verificada"
        : "Pausado · Este MCP está desativado";

      const card = document.createElement("div");
      card.className = `mcp-card ${!isConnected ? "is-paused" : ""}`;
      card.setAttribute("data-id", srv.id);

      card.innerHTML = `
        <div class="mcp-card-left">
          <div class="mcp-card-icon">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 2v6m0 0a4 4 0 0 1 4 4v4H8v-4a4 4 0 0 1 4-4z"/>
              <path d="M9 16v4a2 2 0 0 0 2 2h2a2 2 0 0 0 2-2v-4"/>
              <line x1="9" y1="2" x2="9" y2="6"/>
              <line x1="15" y1="2" x2="15" y2="6"/>
            </svg>
          </div>
          <div class="mcp-card-info">
            <span class="mcp-card-name" title="${safeName}">${safeName}</span>
            <div class="mcp-card-status-row">
              <span class="mcp-status-dot ${isConnected ? "is-connected" : "is-paused"}"></span>
              <span class="mcp-status-text">${statusText}</span>
            </div>
          </div>
        </div>
        <div class="mcp-card-actions">
          <button class="mcp-btn-gear" title="Configurar ${safeName}" type="button">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3"></circle>
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
          </button>
          <button class="mcp-test-btn settings-btn-inline" type="button" ${isConnected ? "" : "disabled"}>Testar</button>
          <label class="mcp-toggle-switch" title="${isConnected ? "Desativar" : "Ativar"} MCP">
            <input type="checkbox" ${isConnected ? "checked" : ""} />
            <span class="mcp-toggle-slider"></span>
          </label>
        </div>
      `;

      const updateIntegrationStatus = mountIntegrationStatus(card, srv);

      // Gear button click
      const gearBtn = card.querySelector<HTMLButtonElement>(".mcp-btn-gear");
      gearBtn?.addEventListener("click", () => openMcpDialog(srv));

      const testBtn = card.querySelector<HTMLButtonElement>(".mcp-test-btn");
      if (testBtn) {
        mcpTestViews.set(srv.id, { card, button: testBtn, update: updateIntegrationStatus });
        testBtn.addEventListener("click", () => {
          if (!srv.enabled || repairingMcp || mcpBtnTestAll?.disabled || activeMcpTests.has(srv.id)) return;
          void testMcpConnection(srv, true);
        });
      }

      // Toggle switch change
      const toggleInput = card.querySelector<HTMLInputElement>("input[type=checkbox]");
      toggleInput?.addEventListener("change", () => {
        srv.enabled = toggleInput.checked;
        updateIntegrationStatus();
        renderMcpRepairGuide();
        if (toggleInput.checked) {
          card.classList.remove("is-paused");
          const dot = card.querySelector(".mcp-status-dot");
          if (dot) dot.className = "mcp-status-dot is-connected";
          const text = card.querySelector(".mcp-status-text");
          if (text) text.textContent = 'Habilitado · Conexão não verificada';
          const test = card.querySelector<HTMLButtonElement>(".mcp-test-btn");
          if (test) test.disabled = false;
        } else {
          card.classList.add("is-paused");
          const dot = card.querySelector(".mcp-status-dot");
          if (dot) dot.className = "mcp-status-dot is-paused";
          const text = card.querySelector(".mcp-status-text");
          if (text) text.textContent = "Pausado · Este MCP está desativado";
          const test = card.querySelector<HTMLButtonElement>(".mcp-test-btn");
          if (test) test.disabled = true;
        }
        if (mcpInput) {
          mcpInput.value = JSON.stringify(mcpList, null, 2);
        }
      });

      mcpConnectedList.appendChild(card);
    });

    renderRepoGrid();
    renderRegistryGrid();
    renderMcpRepairGuide();
    document.getElementById("tab-panel-mcp")?.dispatchEvent(new Event("integration-category-changed"));
  }

  async function persistMcpListNow(servers: unknown = mcpList): Promise<boolean> {
    if (mcpInput && !isMcpJsonMode) mcpInput.value = JSON.stringify(mcpList, null, 2);
    try {
      const resp = await postMcpConfig(servers);
      return resp.ok;
    } catch {
      return false;
    }
  }

  function postMcpConfig(servers: unknown): Promise<Response> {
    return fetch("/api/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mcp_servers: servers }), signal: AbortSignal.timeout(15000),
    });
  }

  let registryResults: RegistryMcpResult[] = [];
  let registryNextCursor = "";
  let registryQuery = "";
  let registryRequestId = 0;
  let registryAutoLoading = false;
  let registrySearchTimer: ReturnType<typeof setTimeout> | null = null;

  async function loadOfficialMcpPresets(): Promise<void> {
    try {
      const resp = await fetch("/api/mcp/presets", { cache: "no-store" });
      if (!resp.ok) return;
      const data = await resp.json();
      if (Array.isArray(data?.presets)) {
        OFFICIAL_MCP_PRESETS = data.presets;
        renderRepoGrid();
      }
    } catch {
      // ignore offline
    }
  }

  function setRegistryStatus(message: string, tone: "info" | "error" | "success" = "info"): void {
    if (!mcpRegistryStatus) return;
    mcpRegistryStatus.textContent = message;
    mcpRegistryStatus.dataset.tone = tone;
  }

  async function searchMcpRegistry(cursor = "", append = false): Promise<void> {
    const query = (mcpRegistrySearch?.value || "").trim();
    if (query.length < 3) {
      registryResults = [];
      registryNextCursor = "";
      if (mcpRegistryGrid) mcpRegistryGrid.innerHTML = "";
      if (mcpRegistryEmpty) mcpRegistryEmpty.hidden = true;
      if (mcpRegistryNext) mcpRegistryNext.hidden = true;
      setRegistryStatus("Digite pelo menos 3 caracteres. A busca consulta nomes no diretório oficial.");
      return;
    }
    if (mcpRegistrySearchButton) mcpRegistrySearchButton.disabled = true;
    setRegistryStatus(append ? "Carregando mais resultados…" : "Pesquisando no Diretório MCP oficial…");
    const requestId = ++registryRequestId;
    try {
      const params = new URLSearchParams({ q: query });
      if (cursor) params.set("cursor", cursor);
      const response = await fetch(`/api/mcp/registry/search?${params.toString()}`, { cache: "no-store" });
      const data = await response.json().catch(() => ({}));
      if (requestId !== registryRequestId) return;
      if (!response.ok) throw new Error(data?.error || "Não foi possível consultar o diretório.");
      const results = Array.isArray(data?.servers) ? data.servers as RegistryMcpResult[] : [];
      registryResults = append ? [...registryResults, ...results] : results;
      registryQuery = query;
      registryNextCursor = typeof data?.next_cursor === "string" ? data.next_cursor : "";
      renderRegistryGrid();
      const count = registryResults.length;
      setRegistryStatus(count ? `${count} resultado${count === 1 ? "" : "s"} nesta busca. Confira o formato e a origem antes de instalar.` : "Nenhum servidor ativo encontrado nesta página.", count ? "info" : "info");
    } catch (error: any) {
      if (requestId !== registryRequestId) return;
      if (!append) {
        registryResults = [];
        renderRegistryGrid();
      }
      setRegistryStatus(error?.message || "O Diretório MCP está indisponível no momento.", "error");
    } finally {
      if (requestId === registryRequestId && mcpRegistrySearchButton) mcpRegistrySearchButton.disabled = false;
    }
  }

  function renderRegistryGrid(): void {
    if (!mcpRegistryGrid) return;
    mcpRegistryGrid.innerHTML = "";
    const transportFilter = mcpRegistryTransport?.value || "";
    syncRegistryCategories();
    const categoryFilter = mcpRegistryCategory?.value || "";
    const visible = registryResults.filter((entry) => (!transportFilter ||
      (transportFilter === "unsupported" ? !entry.install_supported : entry.transport === transportFilter)) &&
      (!categoryFilter || entry.category === categoryFilter) &&
      !mcpList.some((server) => server.id === entry.id));
    if (mcpRegistryEmpty) mcpRegistryEmpty.hidden = visible.length > 0 || registryResults.length === 0;
    if (mcpRegistryNext) mcpRegistryNext.hidden = !registryNextCursor;
    // Se tudo o que a página trouxe já está instalado, busca a próxima para mostrar opções novas.
    if (!visible.length && registryResults.length && registryNextCursor && !registryAutoLoading) {
      registryAutoLoading = true;
      setTimeout(() => {
        void searchMcpRegistry(registryNextCursor, true).finally(() => { registryAutoLoading = false; });
      }, 0);
    }
    visible.forEach((entry) => {
      const alreadyAdded = mcpList.some((server) => server.id === entry.id);
      const card = document.createElement("article");
      card.className = "mcp-repo-card mcp-registry-card";
      card.setAttribute("data-registry-id", entry.id);
      const source = entry.source_label || "Diretório oficial · não verificado pelo ULTRON";
      const artifact = entry.transport === "stdio"
        ? `${entry.package}@${entry.package_version || entry.version}`
        : (entry.url || entry.transport);
      const credentials = [...(entry.required_env || []), ...(entry.secret_env || [])]
        .filter((name, index, names) => names.indexOf(name) === index);
      card.innerHTML = `
        <div class="mcp-repo-header"><div>
          <span class="mcp-repo-icon" aria-hidden="true">🔎</span>
          <span class="mcp-repo-name">${escapeConatusHtml(entry.name)}</span>
          <div class="mcp-repo-badges"><span class="mcp-detect-pill">v${escapeConatusHtml(entry.version)}</span>
            <span class="mcp-detect-pill is-warning">${escapeConatusHtml(source)}</span></div>
        </div><span class="mcp-repo-badge">${escapeConatusHtml(entry.transport)}</span></div>
        <p class="mcp-repo-desc">${escapeConatusHtml(entry.description || "Sem descrição publicada.")}</p>
        <div class="mcp-registry-meta"><strong>${escapeConatusHtml(entry.transport === "stdio" ? "Pacote" : "Endpoint")}</strong>: ${escapeConatusHtml(artifact)}
          ${credentials.length ? `<br/><strong>Variáveis exigidas</strong>: ${escapeConatusHtml(credentials.join(", "))}` : ""}</div>
        <p class="mcp-registry-support ${entry.install_supported ? "is-supported" : "is-unsupported"}">${escapeConatusHtml(entry.install_supported ? "Formato compatível; revise antes de instalar." : (entry.unsupported_reason || "Formato ainda não compatível."))}</p>
        <div class="mcp-repo-footer"><span class="mcp-repo-tools">${alreadyAdded ? "Já adicionado ao ULTRON" : "Proveniência: Registry MCP"}</span>
          <button class="mcp-btn-install" type="button" ${entry.install_supported ? "" : "disabled"} data-registry-install="${escapeConatusHtml(entry.id)}">${alreadyAdded ? "Reinstalar" : "Revisar e instalar"}</button></div>`;
      card.querySelector<HTMLButtonElement>("[data-registry-install]")?.addEventListener("click", () => openRegistryInstallDialog(entry));
      mcpRegistryGrid.appendChild(card);
    });
    if (registryResults.length && !visible.length && mcpRegistryEmpty) mcpRegistryEmpty.hidden = false;
  }

  function syncRegistryCategories(): void {
    if (!mcpRegistryCategory) return;
    const current = mcpRegistryCategory.value;
    const categories = [...registryResults.map((entry) => entry.category || "Outros")]
      .filter((name, index, names) => names.indexOf(name) === index)
      .sort((a, b) => a.localeCompare(b, "pt-BR"));
    const signature = categories.join("|");
    if (mcpRegistryCategory.dataset.signature === signature) return;
    mcpRegistryCategory.dataset.signature = signature;
    mcpRegistryCategory.innerHTML = "";
    const all = document.createElement("option");
    all.value = "";
    all.textContent = "Todas as categorias";
    mcpRegistryCategory.appendChild(all);
    categories.forEach((category) => {
      const option = document.createElement("option");
      option.value = category;
      option.textContent = category;
      mcpRegistryCategory.appendChild(option);
    });
    mcpRegistryCategory.value = categories.includes(current) ? current : "";
  }

  function renderRepoGrid() {
    if (!mcpRepoGrid) return;
    mcpRepoGrid.innerHTML = "";
    syncMarketplaceCategories();

    const query = (mcpMarketplaceSearch?.value || "").trim().toLowerCase();
    const category = mcpMarketplaceCategory?.value || "";
    const visible = OFFICIAL_MCP_PRESETS.filter((repo) => {
      // Quem já está instalado sai do catálogo; a lista de instalados cuida de ativar, testar e reparar.
      const installed = mcpList.some(
        (s) => s.id === repo.id || s.name.toLowerCase() === repo.name.toLowerCase()
      );
      if (installed) return false;
      if (category && repo.category !== category) return false;
      if (!query) return true;
      const haystack = [repo.name, repo.description, repo.category, repo.package, repo.id]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });

    if (mcpMarketplaceEmpty) {
      mcpMarketplaceEmpty.hidden = visible.length > 0;
      mcpMarketplaceEmpty.textContent = !query && !category && OFFICIAL_MCP_PRESETS.length
        ? "Todos os servidores do catálogo já estão instalados."
        : "Nenhum servidor MCP corresponde à sua busca.";
    }

    visible.forEach((repo) => {
      const existing = mcpList.find(
        (s) => s.id === repo.id || s.name.toLowerCase() === repo.name.toLowerCase()
      );
      const isEnabled = Boolean(existing && existing.enabled);
      const isInstalled = Boolean(existing);
      const shortVersion = String(repo.version || repo.detected_version || "")
        .replace(/^codex-cli\s+/i, "v")
        .trim();
      const versionBadge = shortVersion
        ? `<span class="mcp-detect-pill is-ready" title="Versão verificada do pacote">v${escapeConatusHtml(shortVersion)}</span>`
        : "";
      const secretNames = Array.isArray(repo.secret_env) ? repo.secret_env : [];
      const secretBadge = secretNames.length
        ? `<span class="mcp-detect-pill is-secret" title="Exige credencial: ${escapeConatusHtml(secretNames.join(", "))}">🔑 ${secretNames.length} credencial${secretNames.length > 1 ? "is" : ""}</span>`
        : "";
      const toolsLabel = repo.tools_count
        ? `${escapeConatusHtml(repo.tools_count)} ferramentas`
        : "contagem de ferramentas não verificada";

      const card = document.createElement("div");
      card.className = `mcp-repo-card ${isEnabled ? "is-plugin-active" : ""}`;
      card.setAttribute("data-preset-id", repo.id);
      card.innerHTML = `
        <div class="mcp-repo-header">
          <div>
            <span class="mcp-repo-icon" aria-hidden="true">${escapeConatusHtml(repo.icon || "🔌")}</span>
            <span class="mcp-repo-name">${escapeConatusHtml(repo.name)}</span>
            <div class="mcp-repo-badges">${versionBadge}${secretBadge}</div>
          </div>
          <div class="mcp-repo-header-right">
            <span class="mcp-repo-badge">${escapeConatusHtml(repo.category)}</span>
            <label class="mcp-toggle-switch" title="${isEnabled ? "Desativar" : "Ativar"} plugin ${escapeConatusHtml(repo.name)}">
              <input type="checkbox" class="mcp-preset-toggle" ${isEnabled ? "checked" : ""} ${isInstalled ? "" : "disabled"} />
              <span class="mcp-toggle-slider"></span>
            </label>
          </div>
        </div>
        <p class="mcp-repo-desc">${escapeConatusHtml(repo.description)}</p>
        <div class="mcp-repo-footer">
          <span class="mcp-repo-tools">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-1px; margin-right:3px;">
              <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
            </svg>
            ${toolsLabel}
          </span>
          <button class="mcp-btn-install" type="button" data-install-preset="${escapeConatusHtml(repo.id)}" title="${isInstalled ? "Reinstalar ou reparar este servidor" : "Instalar este servidor"}">
            ${isInstalled ? "Reinstalar" : "Instalar"}
          </button>
        </div>
      `;

      const toggleEl = card.querySelector<HTMLInputElement>(".mcp-preset-toggle");
      toggleEl?.addEventListener("change", async () => {
        const wantEnabled = toggleEl.checked;
        const idx = mcpList.findIndex(
          (s) => s.id === repo.id || s.name.toLowerCase() === repo.name.toLowerCase()
        );
        if (idx >= 0) {
          mcpList[idx] = {
            ...mcpList[idx],
            command: repo.command,
            args: [...repo.args],
            enabled: wantEnabled,
            tools_count: repo.tools_count,
          };
        } else if (wantEnabled) {
          mcpList.push({
            id: repo.id,
            name: repo.name,
            enabled: true,
            url: repo.url || "",
            auth_header_env: repo.auth_header_env || "",
            command: repo.command,
            args: [...repo.args],
            env: repo.env ? { ...repo.env } : {},
            tools_count: repo.tools_count,
          });
        }
        renderMcpList();
        await persistMcpListNow();
      });

      const installBtn = card.querySelector<HTMLButtonElement>("[data-install-preset]");
      installBtn?.addEventListener("click", () => {
        void requestPresetInstall(repo);
      });

      mcpRepoGrid.appendChild(card);
    });
  }

  function syncMarketplaceCategories(): void {
    if (!mcpMarketplaceCategory) return;
    const current = mcpMarketplaceCategory.value;
    const categories = Array.from(new Set(OFFICIAL_MCP_PRESETS.map((p) => p.category)))
      .filter(Boolean)
      .sort((a, b) => a.localeCompare(b, "pt-BR"));
    const signature = categories.join("|");
    if (mcpMarketplaceCategory.dataset.signature === signature) return;
    mcpMarketplaceCategory.dataset.signature = signature;
    mcpMarketplaceCategory.innerHTML = "";
    const all = document.createElement("option");
    all.value = "";
    all.textContent = "Todas as categorias";
    mcpMarketplaceCategory.appendChild(all);
    categories.forEach((name) => {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      mcpMarketplaceCategory.appendChild(option);
    });
    mcpMarketplaceCategory.value = categories.includes(current) ? current : "";
  }

  function setMarketplaceStatus(message: string, tone: "info" | "error" | "success" = "info"): void {
    if (!mcpMarketplaceStatus) return;
    mcpMarketplaceStatus.textContent = message;
    mcpMarketplaceStatus.dataset.tone = tone;
  }

  let pendingPreset: McpPresetItem | null = null;
  let pendingRegistry: RegistryMcpResult | null = null;

  function openInstallDialog(preset: McpPresetItem): void {
    if (!mcpInstallDialog || !mcpInstallFields) return;
    pendingPreset = preset;
    pendingRegistry = null;
    if (mcpInstallReview) mcpInstallReview.hidden = true;
    const secrets = Array.isArray(preset.secret_env) ? preset.secret_env : [];
    if (mcpInstallTitle) mcpInstallTitle.textContent = `Instalar ${preset.name}`;
    if (mcpInstallSubtitle) {
      mcpInstallSubtitle.textContent = secrets.length
        ? "Informe as credenciais exigidas. Elas ficam no cofre criptografado do ULTRON."
        : "Este servidor não exige credenciais. A instalação é feita em 1 clique.";
    }
    mcpInstallFields.innerHTML = "";
    secrets.forEach((name) => {
      const group = document.createElement("div");
      group.className = "settings-form-group";
      const label = document.createElement("label");
      label.className = "settings-label";
      label.setAttribute("for", `mcp-install-env-${name}`);
      label.textContent = name;
      const input = document.createElement("input");
      input.className = "settings-input";
      input.id = `mcp-install-env-${name}`;
      input.type = "password";
      input.autocomplete = "off";
      input.placeholder = name;
      input.dataset.envName = name;
      group.appendChild(label);
      group.appendChild(input);
      mcpInstallFields.appendChild(group);
    });
    mcpInstallDialog.classList.remove("is-closed");
    const firstField = mcpInstallFields.querySelector<HTMLInputElement>("input");
    (firstField || mcpInstallConfirm)?.focus();
  }

  function openRegistryInstallDialog(entry: RegistryMcpResult): void {
    if (!mcpInstallDialog || !mcpInstallFields) return;
    pendingPreset = null;
    pendingRegistry = entry;
    const secretNames = entry.secret_env || [];
    const allNames = [...(entry.required_env || []), ...(entry.secret_env || [])]
      .filter((name, index, names) => names.indexOf(name) === index);
    const existing = mcpList.find((server) => server.id === entry.id);
    const missingNames = allNames.filter((name) => !String(existing?.env?.[name] || "").trim());
    const artifact = entry.transport === "stdio"
      ? `${entry.package}@${entry.package_version || entry.version}` : entry.url;
    if (mcpInstallTitle) mcpInstallTitle.textContent = `Revisar ${entry.name}`;
    if (mcpInstallSubtitle) mcpInstallSubtitle.textContent = "Esta entrada vem da comunidade e não foi verificada pelo ULTRON. Confirme os detalhes antes de continuar.";
    if (mcpInstallReview) {
      mcpInstallReview.textContent = `${entry.source_label}\nVersão: ${entry.version}\nTransporte: ${entry.transport}\n${entry.transport === "stdio" ? "Pacote npm" : "Endpoint HTTPS"}: ${artifact}\nInstalar servidores de terceiros permite que eles executem código ou recebam as credenciais informadas.`;
      mcpInstallReview.hidden = false;
    }
    mcpInstallFields.innerHTML = "";
    missingNames.forEach((name) => {
      const group = document.createElement("div");
      group.className = "settings-form-group";
      const label = document.createElement("label");
      label.className = "settings-label";
      label.setAttribute("for", `mcp-install-env-${name}`);
      label.textContent = `${name}${(entry.required_env || []).includes(name) ? " · obrigatória" : " · opcional"}`;
      const input = document.createElement("input");
      input.className = "settings-input";
      input.id = `mcp-install-env-${name}`;
      input.type = secretNames.includes(name) ? "password" : "text";
      input.autocomplete = "off";
      input.placeholder = name;
      input.dataset.envName = name;
      group.appendChild(label);
      group.appendChild(input);
      mcpInstallFields.appendChild(group);
    });
    mcpInstallDialog.classList.remove("is-closed");
    const firstField = mcpInstallFields.querySelector<HTMLInputElement>("input");
    (firstField || mcpInstallConfirm)?.focus();
  }

  function closeInstallDialog(): void {
    pendingPreset = null;
    pendingRegistry = null;
    mcpInstallDialog?.classList.add("is-closed");
    if (mcpInstallFields) mcpInstallFields.innerHTML = "";
    if (mcpInstallReview) mcpInstallReview.hidden = true;
  }

  async function requestPresetInstall(preset: McpPresetItem): Promise<void> {
    const secrets = Array.isArray(preset.secret_env) ? preset.secret_env : [];
    const existing = mcpList.find((server) => server.id === preset.id);
    const hasSavedCredentials = Boolean(existing && secrets.length > 0 && secrets.every((name) =>
      String(existing.env?.[name] || "").trim()
    ));
    if (secrets.length && !hasSavedCredentials) {
      openInstallDialog(preset);
      return;
    }
    await installPreset(preset, {});
  }

  async function installPreset(preset: McpPresetItem, env: Record<string, string>): Promise<void> {
    setMarketplaceStatus(`Instalando ${preset.name}…`);
    try {
      const resp = await fetch("/api/mcp/presets/install", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: preset.id, env }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data?.ok) {
        const reason = data?.error || "Não foi possível instalar este servidor MCP.";
        setMarketplaceStatus(reason, "error");
        return;
      }
      // A resposta pública do cofre já vem mascarada: recarregamos a lista
      // oficial para que o card mostre o estado real sem expor segredos.
      if (Array.isArray(data?.config?.mcp_servers)) {
        mcpList = data.config.mcp_servers.map((srv: any) => ({
          id: String(srv.id || ""),
          name: String(srv.name || srv.id || ""),
          enabled: srv.enabled === true,
          url: String(srv.url || ""),
          auth_header_env: String(srv.auth_header_env || ""),
          command: String(srv.command || ""),
          args: Array.isArray(srv.args) ? srv.args.map((a: unknown) => String(a)) : [],
          env: srv.env && typeof srv.env === "object" ? { ...srv.env } : {},
          tools_count: srv.tools_count || preset.tools_count,
        }));
      }
      renderMcpList();
      await loadOfficialMcpPresets();
      const hasSecrets = Array.isArray(data?.requires_env) && data.requires_env.length > 0;
      setMarketplaceStatus(
        hasSecrets
          ? `${preset.name} instalado. Credenciais guardadas no cofre do ULTRON.`
          : `${preset.name} instalado com sucesso.`,
        "success"
      );
    } catch {
      setMarketplaceStatus("Falha ao comunicar com o ULTRON.", "error");
    }
  }

  async function installRegistryEntry(entry: RegistryMcpResult, env: Record<string, string>): Promise<boolean> {
    setRegistryStatus(`Instalando ${entry.name}…`);
    try {
      const response = await fetch("/api/mcp/registry/install", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: entry.name, version: entry.version, env }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data?.ok) {
        setRegistryStatus(data?.error || "Não foi possível instalar este servidor.", "error");
        return false;
      }
      if (Array.isArray(data?.config?.mcp_servers)) {
        mcpList = data.config.mcp_servers.map((server: any) => ({
          id: String(server.id || ""), name: String(server.name || server.id || ""),
          enabled: server.enabled === true, url: String(server.url || ""),
          auth_header_env: String(server.auth_header_env || ""), command: String(server.command || ""),
          args: Array.isArray(server.args) ? server.args.map((arg: unknown) => String(arg)) : [],
          env: server.env && typeof server.env === "object" ? { ...server.env } : {},
          tools_count: server.tools_count || "",
        }));
      }
      renderMcpList();
      renderRegistryGrid();
      setRegistryStatus(`${entry.name} instalado e habilitado. Use Testar no cartão para verificar a conexão MCP.`, "success");
      return true;
    } catch {
      setRegistryStatus("Falha ao comunicar com o ULTRON durante a instalação.", "error");
      return false;
    }
  }

  function openMcpDialog(server?: McpServerItem, diagnosis?: McpTestResult) {
    if (!mcpEditDialog) return;
    guidedMcp = diagnosis && server ? server.id : null;
    if (mcpFormId) mcpFormId.readOnly = Boolean(guidedMcp);
    if (mcpFormSaveBtn) {
      mcpFormSaveBtn.textContent = guidedMcp ? "Salvar e testar" : "Salvar MCP";
      mcpFormSaveBtn.dataset.guided = String(Boolean(guidedMcp));
    }
    if (server) {
      if (mcpDialogTitle) mcpDialogTitle.textContent = guidedMcp ? `Corrigir ${server.name}` : "Configurar Servidor MCP";
      if (mcpFormId) mcpFormId.value = server.id;
      if (mcpFormName) mcpFormName.value = server.name;
      if (mcpFormUrl) mcpFormUrl.value = server.url || "";
      if (mcpFormAuthEnv) mcpFormAuthEnv.value = server.auth_header_env || "";
      if (mcpFormCommand) mcpFormCommand.value = server.command;
      if (mcpFormArgs) mcpFormArgs.value = server.args.join("\n");
      if (mcpFormEnv) mcpFormEnv.value = server.env && Object.keys(server.env).length > 0 ? JSON.stringify(server.env) : "";
      if (mcpFormEnabled) mcpFormEnabled.checked = server.enabled;
      if (mcpFormDeleteBtn) mcpFormDeleteBtn.style.display = "block";
    } else {
      if (mcpDialogTitle) mcpDialogTitle.textContent = "Adicionar Novo Servidor MCP";
      if (mcpFormId) mcpFormId.value = `mcp-${Math.random().toString(36).slice(2, 9)}`;
      if (mcpFormName) mcpFormName.value = "";
      if (mcpFormUrl) mcpFormUrl.value = "";
      if (mcpFormAuthEnv) mcpFormAuthEnv.value = "";
      if (mcpFormCommand) mcpFormCommand.value = "node";
      if (mcpFormArgs) mcpFormArgs.value = "";
      if (mcpFormEnv) mcpFormEnv.value = "";
      if (mcpFormEnabled) mcpFormEnabled.checked = false;
      if (mcpFormDeleteBtn) mcpFormDeleteBtn.style.display = "none";
    }
    const credentials = diagnosis && server && ["credentials_missing", "authentication_failed"].includes(diagnosis.code || "")
      ? [...new Set([
        ...(diagnosis.missingCredentials || []),
        ...(OFFICIAL_MCP_PRESETS.find(preset => preset.id === server.id)?.secret_env || []),
        server.auth_header_env,
      ])].filter((name): name is string => typeof name === "string" && /^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) : [];
    if (mcpRepairFields) {
      mcpRepairFields.replaceChildren();
      for (const [index, name] of credentials.entries()) {
        const group = document.createElement("div");
        group.className = "settings-form-group";
        const label = document.createElement("label");
        label.className = "settings-label";
        label.htmlFor = `mcp-repair-credential-${index}`;
        label.textContent = name;
        const input = document.createElement("input");
        input.className = "settings-input";
        input.type = "password";
        input.autocomplete = "new-password";
        input.id = label.htmlFor;
        input.dataset.envName = name;
        group.append(label, input);
        mcpRepairFields.append(group);
      }
      mcpRepairFields.hidden = credentials.length === 0;
    }
    const envGroup = mcpFormEnv?.closest<HTMLElement>(".settings-form-group");
    if (envGroup) envGroup.hidden = credentials.length > 0;
    if (mcpRepairFormStatus) {
      mcpRepairFormStatus.hidden = !diagnosis;
      mcpRepairFormStatus.textContent = diagnosis?.repairError || (credentials.length
        ? "Informe a credencial e clique em Salvar e testar. Campos vazios mantêm o valor já salvo."
        : diagnosis?.detail || "");
    }
    mcpEditDialog.classList.remove("is-closed");
    const focus = mcpRepairFields?.querySelector("input") ??
      (diagnosis ? (server?.url ? mcpFormUrl : mcpFormCommand) : mcpFormName);
    setTimeout(() => focus?.focus(), 150);
  }

  function closeMcpDialog() {
    guidedMcp = null;
    mcpRepairFields?.replaceChildren();
    if (mcpEditDialog) {
      mcpEditDialog.classList.add("is-closed");
    }
  }

  if (mcpDialogClose) mcpDialogClose.addEventListener("click", closeMcpDialog);
  if (mcpDialogCancel) mcpDialogCancel.addEventListener("click", closeMcpDialog);
  if (mcpBtnAdd) mcpBtnAdd.addEventListener("click", () => openMcpDialog());

  function readMcpDraft(): McpServerItem[] | null {
    if (isMcpJsonMode && mcpInput) {
      try {
        const raw = JSON.parse(mcpInput.value);
        if (!Array.isArray(raw) || raw.some(item => typeof item?.id !== "string" || !item.id.trim())) {
          throw new Error("Lista MCP inválida");
        }
        return raw;
      } catch {
        if (mcpTestAllStatus) mcpTestAllStatus.textContent = "Revise o JSON. Use uma lista com um identificador para cada integração.";
        return null;
      }
    }
    return mcpList;
  }

  async function runMcpBatch(repair: boolean) {
    if (!mcpBtnTestAll || mcpBtnTestAll.disabled || !mcpTestAllStatus) return;
    if (activeMcpTests.size) {
      mcpTestAllStatus.textContent = "Aguarde o teste individual em andamento.";
      return;
    }
    const servers = readMcpDraft();
    if (!servers) return;
    const enabled = servers.filter(server => server.enabled === true && (!repair || mcpDiagnostics.get(server.id)?.ok === false));
    if (!enabled.length) {
      mcpTestAllStatus.textContent = repair ? "Nenhuma falha registrada para reparar." : "Nenhuma integração habilitada para testar.";
      return;
    }
    mcpBtnTestAll.disabled = true;
    repairingMcp = repair;
    const serviceContent = document.getElementById("integration-service-content");
    if (serviceContent) serviceContent.inert = true;
    renderMcpRepairGuide();
    mcpTestAllStatus.textContent = "Salvando configuração das integrações…";
    try {
      if (!await persistMcpListNow(servers)) {
        mcpTestAllStatus.textContent = "Não foi possível salvar a configuração das integrações.";
        return;
      }
      if (servers !== mcpList) {
        mcpList = normalizeMcpData(servers);
        renderMcpList();
      }
      let passed = 0;
      for (const [index, server] of enabled.entries()) {
        mcpTestAllStatus.textContent = `${repair ? "Reparando" : "Testando"} ${index + 1} de ${enabled.length} · ${server.name || server.id}…`;
        if (await testMcpConnection(server, false, repair)) passed++;
      }
      const remaining = enabled.length - passed;
      mcpTestAllStatus.textContent = repair
        ? `${passed} de ${enabled.length} integrações voltaram a responder · ${remaining} para correção assistida.`
        : `${passed} de ${enabled.length} integrações responderam · ${remaining} com falha.`;
      if (repair && remaining && mcpRepairGuide) mcpRepairGuide.open = true;
    } finally {
      mcpBtnTestAll.disabled = false;
      repairingMcp = false;
      if (serviceContent) serviceContent.inert = false;
      renderMcpRepairGuide();
    }
  }
  mcpBtnTestAll?.addEventListener("click", () => void runMcpBatch(false));
  mcpBtnRepair?.addEventListener("click", () => void runMcpBatch(true));

  // Marketplace MCP: busca, filtro por categoria, atualização e instalação.
  mcpMarketplaceSearch?.addEventListener("input", () => renderRepoGrid());
  mcpMarketplaceCategory?.addEventListener("change", () => renderRepoGrid());
  mcpMarketplaceRefresh?.addEventListener("click", () => {
    setMarketplaceStatus("Atualizando o catálogo…");
    void loadOfficialMcpPresets().then(() => {
      setMarketplaceStatus("Catálogo atualizado.", "success");
    });
  });
  const submitRegistrySearch = () => {
    if (registrySearchTimer) clearTimeout(registrySearchTimer);
    void searchMcpRegistry();
  };
  mcpRegistrySearch?.addEventListener("input", () => {
    if (registrySearchTimer) clearTimeout(registrySearchTimer);
    registrySearchTimer = setTimeout(() => { void searchMcpRegistry(); }, 450);
  });
  mcpRegistrySearchButton?.addEventListener("click", submitRegistrySearch);
  mcpRegistryTransport?.addEventListener("change", renderRegistryGrid);
  mcpRegistryCategory?.addEventListener("change", renderRegistryGrid);
  mcpRegistryNext?.addEventListener("click", () => {
    if (registryNextCursor && registryQuery === (mcpRegistrySearch?.value || "").trim()) {
      void searchMcpRegistry(registryNextCursor, true);
    }
  });
  if (mcpInstallClose) mcpInstallClose.addEventListener("click", closeInstallDialog);
  if (mcpInstallCancel) mcpInstallCancel.addEventListener("click", closeInstallDialog);
  if (mcpInstallConfirm) {
    mcpInstallConfirm.addEventListener("click", async () => {
      const preset = pendingPreset;
      const registryEntry = pendingRegistry;
      if (!preset && !registryEntry) return;
      const env: Record<string, string> = {};
      mcpInstallFields?.querySelectorAll<HTMLInputElement>("input[data-env-name]").forEach((input) => {
        const name = input.dataset.envName;
        if (name && input.value.trim()) env[name] = input.value.trim();
      });
      mcpInstallConfirm.disabled = true;
      try {
        if (registryEntry) {
          if (await installRegistryEntry(registryEntry, env)) closeInstallDialog();
        } else if (preset) {
          await installPreset(preset, env);
          closeInstallDialog();
        }
      } finally {
        mcpInstallConfirm.disabled = false;
      }
    });
  }

  if (mcpFormSaveBtn) {
    mcpFormSaveBtn.addEventListener("click", async () => {
      const id = mcpFormId?.value.trim() || `mcp-${Math.random().toString(36).slice(2, 9)}`;
      const name = mcpFormName?.value.trim() || "Servidor MCP";
      const url = mcpFormUrl?.value.trim() || "";
      const auth_header_env = mcpFormAuthEnv?.value.trim() || "";
      const command = url ? "" : (mcpFormCommand?.value.trim() || "node");
      const rawArgs = mcpFormArgs?.value || "";
      const args = rawArgs
        .split("\n")
        .map((a) => a.trim())
        .filter(Boolean);

      let env: Record<string, string> = {};
      const rawEnv = mcpFormEnv?.value.trim();
      if (rawEnv) {
        try {
          env = JSON.parse(rawEnv);
          if (!env || typeof env !== "object" || Array.isArray(env) || Object.values(env).some(value => typeof value !== "string")) {
            throw new Error("Ambiente inválido");
          }
        } catch {
          alert('Aviso: O campo de variáveis de ambiente não é um JSON válido. Use o formato: {"CHAVE": "VALOR"}');
          return;
        }
      }

      const enabled = mcpFormEnabled ? mcpFormEnabled.checked : true;

      if (guidedMcp && mcpRepairFormStatus) {
        const base = readMcpDraft();
        const existing = base?.find(server => server.id === guidedMcp);
        if (!base || !existing) {
          mcpRepairFormStatus.textContent = "Confira a configuração atual da integração.";
          return;
        }
        mcpRepairFields?.querySelectorAll<HTMLInputElement>("input[data-env-name]").forEach(input => {
          if (input.dataset.envName && input.value.trim()) env[input.dataset.envName] = input.value.trim();
        });
        const candidate = { ...existing, name, url, auth_header_env, command, args, env, enabled };
        const updated = base.map(server => server.id === existing.id ? candidate : server);
        mcpFormSaveBtn.disabled = true;
        mcpRepairFormStatus.textContent = "Salvando a correção…";
        try {
          const { ok, data } = await parseJsonSafe(await postMcpConfig(updated));
          if (!ok || !data?.ok || !Array.isArray(data.config?.mcp_servers)) {
            mcpRepairFormStatus.textContent = data?.error || "Não foi possível salvar a correção.";
            return;
          }
          mcpList = normalizeMcpData(data.config.mcp_servers);
          renderMcpList();
          const saved = mcpList.find(server => server.id === existing.id);
          const stillEditing = () => guidedMcp === existing.id && !mcpEditDialog?.classList.contains("is-closed");
          if (stillEditing()) mcpRepairFields?.querySelectorAll<HTMLInputElement>("input").forEach(input => { input.value = ""; });
          if (!saved?.enabled) {
            if (stillEditing()) closeMcpDialog();
            return;
          }
          if (stillEditing()) mcpRepairFormStatus.textContent = "Correção salva. Testando conexão…";
          const passed = await testMcpConnection(saved);
          if (stillEditing()) {
            if (passed) closeMcpDialog();
            else {
              const diagnosis = mcpDiagnostics.get(saved.id);
              openMcpDialog(saved, diagnosis);
              mcpRepairFormStatus.textContent = diagnosis?.detail || "A conexão ainda falhou.";
            }
          }
          if (mcpTestAllStatus) mcpTestAllStatus.textContent = passed
            ? `${saved.name} voltou a responder.`
            : `${saved.name} ainda precisa de correção.`;
        } catch {
          mcpRepairFormStatus.textContent = "Não foi possível comunicar com o ULTRON.";
        } finally {
          mcpFormSaveBtn.disabled = false;
          renderMcpRepairGuide();
        }
        return;
      }

      const existingIndex = mcpList.findIndex((s) => s.id === id);
      if (existingIndex >= 0) {
        mcpList[existingIndex] = {
          ...mcpList[existingIndex],
          id,
          name,
          url,
          auth_header_env,
          command,
          args,
          env,
          enabled,
        };
      } else {
        mcpList.push({
          id,
          name,
          url,
          auth_header_env,
          command,
          args,
          env,
          enabled,
          tools_count: name.includes("Browser") || name.includes("Computer") ? "11 ferramentas prontas" : undefined,
        });
      }

      renderMcpList();
      closeMcpDialog();
    });
  }

  if (mcpFormDeleteBtn) {
    mcpFormDeleteBtn.addEventListener("click", () => {
      const id = mcpFormId?.value.trim();
      if (!id) return;
      if (confirm("Deseja realmente remover este servidor MCP do ULTRON?")) {
        mcpList = mcpList.filter((s) => s.id !== id);
        renderMcpList();
        closeMcpDialog();
      }
    });
  }

  // Toggle JSON Mode
  if (mcpBtnToggleJson) {
    mcpBtnToggleJson.addEventListener("click", () => {
      isMcpJsonMode = !isMcpJsonMode;
      if (isMcpJsonMode) {
        if (mcpCardsView) mcpCardsView.style.display = "none";
        if (mcpJsonView) mcpJsonView.style.display = "block";
        mcpBtnToggleJson.innerHTML = `
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="3" y="3" width="7" height="7"></rect>
            <rect x="14" y="3" width="7" height="7"></rect>
            <rect x="14" y="14" width="7" height="7"></rect>
            <rect x="3" y="14" width="7" height="7"></rect>
          </svg>
          <span>Ver Cartões</span>
        `;
        if (mcpInput) {
          mcpInput.value = JSON.stringify(mcpList, null, 2);
        }
      } else {
        if (mcpJsonView) mcpJsonView.style.display = "none";
        if (mcpCardsView) mcpCardsView.style.display = "block";
        mcpBtnToggleJson.innerHTML = `
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
            <polyline points="14 2 14 8 20 8"></polyline>
            <line x1="16" y1="13" x2="8" y2="13"></line>
            <line x1="16" y1="17" x2="8" y2="17"></line>
          </svg>
          <span>Ver JSON</span>
        `;
        if (mcpInput?.value.trim()) {
          try {
            const parsed = JSON.parse(mcpInput.value.trim());
            mcpList = normalizeMcpData(parsed);
            renderMcpList();
          } catch {}
        }
      }
    });
  }

  let initialKeyStateLoaded = false;
  let initialHasApiKey = false;
  let initialActiveKeyId: string | null = null;
  let keyActivatedDuringSession = false;

  const keyConnHud = document.getElementById("api-key-connection-hud") as HTMLDivElement | null;
  const keyConnTitle = document.getElementById("api-key-conn-title") as HTMLSpanElement | null;
  const keyConnBadge = document.getElementById("api-key-conn-badge") as HTMLSpanElement | null;
  const keyConnDetail = document.getElementById("api-key-conn-detail") as HTMLDivElement | null;
  let keyConnStageTimer: ReturnType<typeof setTimeout> | null = null;
  const defaultSaveBtnLabel = settingsSaveBtn?.textContent || "Salvar Alterações";

  function setHandshakeStepStates(states: { vault: "idle" | "active" | "done" | "error"; auth: "idle" | "active" | "done" | "error"; quota: "idle" | "active" | "done" | "error" }) {
    if (!keyConnHud) return;
    (["vault", "auth", "quota"] as const).forEach((stepKey) => {
      const el = keyConnHud.querySelector<HTMLElement>(`[data-step="${stepKey}"]`);
      if (!el) return;
      el.classList.remove("is-active", "is-done", "is-error");
      const st = states[stepKey];
      if (st === "active") el.classList.add("is-active");
      else if (st === "done") el.classList.add("is-done");
      else if (st === "error") el.classList.add("is-error");
    });
  }

  function startKeyConnectionHud(mode: "save" | "test" | "add" = "test") {
    if (keyConnStageTimer) {
      clearTimeout(keyConnStageTimer);
      keyConnStageTimer = null;
    }
    if (keyConnHud) {
      keyConnHud.classList.remove("is-hidden", "is-success", "is-warning", "is-error");
      keyConnHud.classList.add("is-active", "is-connecting");
      try {
        if (currentActiveTab === "general" && typeof keyConnHud.scrollIntoView === "function") {
          keyConnHud.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      } catch {}
    }
    if (keyConnTitle) {
      keyConnTitle.textContent = mode === "save"
        ? "Conectando à Chave API e Efetuando Testes..."
        : "Testando Conexão com o Google Gemini API...";
    }
    if (keyConnBadge) {
      keyConnBadge.textContent = "CONECTANDO";
    }
    if (keyConnDetail) {
      keyConnDetail.textContent = "Registrando credencial no cofre seguro e estabelecendo handshake com os servidores Google Gemini...";
    }
    setHandshakeStepStates({ vault: "done", auth: "active", quota: "idle" });

    if (mode === "save" && settingsSaveBtn) {
      settingsSaveBtn.classList.add("is-connecting");
      settingsSaveBtn.textContent = "Conectando e testando chave...";
    }
    if (mode === "test" && testKeyBtn) {
      testKeyBtn.classList.add("is-connecting");
    }
    if (mode === "add" && addKeyBtn) {
      addKeyBtn.classList.add("is-connecting");
    }
    if (footerDot) {
      footerDot.classList.remove("is-error");
      footerDot.classList.add("is-connecting");
    }

    keyConnStageTimer = setTimeout(() => {
      keyConnStageTimer = null;
      if (!keyConnHud || !keyConnHud.classList.contains("is-connecting")) return;
      setHandshakeStepStates({ vault: "done", auth: "done", quota: "active" });
      if (keyConnBadge) keyConnBadge.textContent = "VALIDANDO COTA LIVE";
      if (keyConnDetail) {
        keyConnDetail.textContent = "Confirmando autenticação e testando canal multimodal ao vivo (gemini-3.8-live)...";
      }
    }, 320);
  }

  function finishKeyConnectionHud(outcome: "ok" | "auth_only" | "failed", customDetail?: string) {
    if (keyConnStageTimer) {
      clearTimeout(keyConnStageTimer);
      keyConnStageTimer = null;
    }
    if (settingsSaveBtn) {
      settingsSaveBtn.classList.remove("is-connecting");
      settingsSaveBtn.textContent = outcome === "ok" || outcome === "auth_only"
        ? "✓ Chave Conectada!"
        : defaultSaveBtnLabel;
      if (outcome === "ok" || outcome === "auth_only") {
        setTimeout(() => {
          if (settingsSaveBtn && !settingsSaveBtn.classList.contains("is-connecting")) {
            settingsSaveBtn.textContent = defaultSaveBtnLabel;
          }
        }, 780);
      }
    }
    testKeyBtn?.classList.remove("is-connecting");
    addKeyBtn?.classList.remove("is-connecting");
    footerDot?.classList.remove("is-connecting");

    if (!keyConnHud) return;
    keyConnHud.classList.remove("is-hidden", "is-connecting", "is-success", "is-warning", "is-error");
    keyConnHud.classList.add("is-active");

    if (outcome === "ok") {
      keyConnHud.classList.add("is-success");
      setHandshakeStepStates({ vault: "done", auth: "done", quota: "done" });
      if (keyConnTitle) keyConnTitle.textContent = "Conexão Confirmada com o Google Gemini!";
      if (keyConnBadge) keyConnBadge.textContent = "✓ CONECTADO";
      if (keyConnDetail) {
        keyConnDetail.textContent = customDetail || "Chave API autenticada e validada com sucesso para voz e visão ao vivo.";
      }
    } else if (outcome === "auth_only") {
      keyConnHud.classList.add("is-warning");
      setHandshakeStepStates({ vault: "done", auth: "done", quota: "active" });
      if (keyConnTitle) keyConnTitle.textContent = "Chave Autenticada no Google Gemini!";
      if (keyConnBadge) keyConnBadge.textContent = "⚡ AUTENTICADA";
      if (keyConnDetail) {
        keyConnDetail.textContent = customDetail || "Credencial autenticada com sucesso (servidores externos com oscilação momentânea).";
      }
    } else {
      keyConnHud.classList.add("is-error");
      setHandshakeStepStates({ vault: "done", auth: "error", quota: "error" });
      if (keyConnTitle) keyConnTitle.textContent = "Não Foi Possível Validar a Chave API";
      if (keyConnBadge) keyConnBadge.textContent = "✕ VERIFICAR CHAVE";
      if (keyConnDetail) {
        keyConnDetail.textContent = customDetail || "Confira se a chave foi copiada integralmente do Google AI Studio.";
      }
    }
  }

  function getActiveBankEntry(cfg: EloConfig | undefined | null, preferredId?: string): ApiKeyBankEntry | undefined {
    const keys = cfg?.api_key_bank?.keys;
    if (!Array.isArray(keys) || keys.length === 0) return undefined;
    if (preferredId) {
      const byId = keys.find((k) => k.id === preferredId && k.active);
      if (byId) return byId;
    }
    return keys.find((k) => k.active);
  }

  async function probeBankKey(keyId?: string, hudMode: "save" | "test" | "add" = "test"): Promise<"ok" | "auth_only" | "failed"> {
    startKeyConnectionHud(hudMode);
    try {
      const endpoint = keyId ? "/api/config/keys/test" : "/api/config/test-key";
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(keyId ? { id: keyId } : {}),
      });
      const probed = await parseJsonSafe(resp);
      const data = probed.data;
      if (data?.config) {
        currentConfig = data.config;
        renderApiKeyBank(data.config);
      }
      if (probed.ok && data?.ok) {
        if (testKeyStatus && data.message) {
          testKeyStatus.textContent = data.message;
          testKeyStatus.style.color = "#4ade80";
        }
        finishKeyConnectionHud("ok", data?.message);
        return "ok";
      }
      const errCode = String(data?.error_code || "");
      const authOnlyReady = probed.ok && data?.auth_ok === true && errCode !== "invalid_api_key" && errCode !== "rate_limit";
      if (authOnlyReady) {
        const authMsg = data.message || "Chave autenticada com sucesso no Google.";
        if (testKeyStatus) {
          testKeyStatus.textContent = authMsg;
          testKeyStatus.style.color = "#b22222";
        }
        finishKeyConnectionHud("auth_only", authMsg);
        return "auth_only";
      }
      const errMsg = data?.message || data?.error || (!probed.ok ? `Erro HTTP ${probed.status}.` : "");
      if (testKeyStatus && errMsg) {
        testKeyStatus.textContent = errMsg;
        testKeyStatus.style.color = "#f87171";
      }
      finishKeyConnectionHud("failed", errMsg);
    } catch {
      finishKeyConnectionHud("failed", "Falha de comunicação ao testar a chave API.");
    }
    return "failed";
  }

  function formatKeyStatusLabel(status: string): string {
    switch (status) {
      case "available": return "Disponível";
      case "rate_limit": return "Sem cota";
      case "invalid": return "Inválida";
      default: return "Não testada";
    }
  }

  function renderApiKeyBank(cfg: EloConfig) {
    const bank: ApiKeyBankSummary = cfg.api_key_bank || {
      total: cfg.has_api_key ? 1 : 0,
      available: cfg.has_api_key ? 1 : 0,
      active_id: null,
      keys: [],
    };
    const total = Number(bank.total) || 0;
    const available = Number(bank.available) || 0;

    if (apiKeyBankSummary) {
      if (total === 0) {
        apiKeyBankSummary.textContent = "0 chaves cadastradas • nenhuma disponível";
      } else {
        const chLabel = total === 1 ? "chave" : "chaves";
        const dispLabel = available === 1 ? "disponível" : "disponíveis";
        apiKeyBankSummary.textContent = `${total} ${chLabel} • ${available} ${dispLabel}`;
      }
    }

    if (!apiKeyBankList) return;
    apiKeyBankList.replaceChildren();

    const entries = Array.isArray(bank.keys) ? bank.keys : [];
    if (entries.length === 0) {
      const empty = document.createElement("div");
      empty.className = "api-key-bank-empty";
      empty.textContent = "Adicione uma ou mais chaves do Google Gemini acima. Se uma atingir a cota, o ULTRON alterna automaticamente para a próxima disponível.";
      apiKeyBankList.appendChild(empty);
      return;
    }

    entries.forEach((entry, index) => {
      const card = document.createElement("div");
      card.className = `api-key-card ${entry.active ? "is-active" : ""}`;
      card.setAttribute("data-key-id", entry.id);

      const infoCol = document.createElement("div");
      infoCol.className = "api-key-info";

      const topRow = document.createElement("div");
      topRow.className = "api-key-top-row";

      const labelSpan = document.createElement("span");
      labelSpan.className = "api-key-label";
      labelSpan.textContent = entry.label || `Chave ${index + 1}`;
      topRow.appendChild(labelSpan);

      const maskedSpan = document.createElement("span");
      maskedSpan.className = "api-key-masked";
      maskedSpan.textContent = entry.masked || "••••••••";
      topRow.appendChild(maskedSpan);

      if (entry.active) {
        const activeBadge = document.createElement("span");
        activeBadge.className = "api-key-active-badge";
        activeBadge.textContent = "Ativa";
        topRow.appendChild(activeBadge);
      }

      const normalizedStatus = ["available", "rate_limit", "invalid", "untested"].includes(entry.status)
        ? entry.status
        : "untested";
      const statusPill = document.createElement("span");
      statusPill.className = `api-key-status-pill is-${normalizedStatus}`;
      statusPill.textContent = formatKeyStatusLabel(normalizedStatus);
      topRow.appendChild(statusPill);

      infoCol.appendChild(topRow);

      const actionsCol = document.createElement("div");
      actionsCol.className = "api-key-actions";

      if (!entry.active) {
        const activateBtn = document.createElement("button");
        activateBtn.type = "button";
        activateBtn.className = "api-key-action-btn is-activate";
        activateBtn.setAttribute("data-key-action", "activate");
        activateBtn.setAttribute("data-key-id", entry.id);
        activateBtn.textContent = "Usar agora";
        activateBtn.addEventListener("click", () => {
          void handleBankAction("/api/config/keys/activate", { id: entry.id }, activateBtn, "Chave ativada com sucesso.");
        });
        actionsCol.appendChild(activateBtn);
      }

      const testBtn = document.createElement("button");
      testBtn.type = "button";
      testBtn.className = "api-key-action-btn";
      testBtn.setAttribute("data-key-action", "test");
      testBtn.setAttribute("data-key-id", entry.id);
      testBtn.textContent = "Testar";
      testBtn.addEventListener("click", () => {
        void handleBankAction("/api/config/keys/test", { id: entry.id }, testBtn);
      });
      actionsCol.appendChild(testBtn);

      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "api-key-action-btn is-danger";
      removeBtn.setAttribute("data-key-action", "remove");
      removeBtn.setAttribute("data-key-id", entry.id);
      removeBtn.textContent = "Remover";
      removeBtn.addEventListener("click", () => {
        void handleBankAction("/api/config/keys/remove", { id: entry.id }, removeBtn, "Chave removida do banco.");
      });
      actionsCol.appendChild(removeBtn);

      card.appendChild(infoCol);
      card.appendChild(actionsCol);
      apiKeyBankList.appendChild(card);
    });
  }

  async function parseJsonSafe(resp: Response): Promise<{ ok: boolean; status: number; data: any }> {
    const raw = typeof (resp as any).text === "function"
      ? await resp.text()
      : JSON.stringify(await resp.json());
    let data: any = null;
    if (raw) {
      try {
        data = JSON.parse(raw);
      } catch {
        data = null;
      }
    }
    return { ok: resp.ok, status: (resp as any).status || (resp.ok ? 200 : 500), data };
  }

  async function handleBankAction(
    endpoint: string,
    payload: Record<string, unknown>,
    btn?: HTMLButtonElement | null,
    successFallback = ""
  ) {
    const prevBtnText = btn?.textContent || "";
    const isTestAction = endpoint.endsWith("/test");
    if (btn) {
      btn.disabled = true;
      if (isTestAction) btn.textContent = "Testando...";
    }
    if (isTestAction) {
      startKeyConnectionHud("test");
      if (testKeyStatus) {
        testKeyStatus.textContent = "Testando conexão com o Google...";
        testKeyStatus.style.color = "#b22222";
      }
    }
    let parsed: { ok: boolean; status: number; data: any };
    try {
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      parsed = await parseJsonSafe(resp);
    } catch {
      if (isTestAction) {
        finishKeyConnectionHud("failed", "Falha ao comunicar com o servidor");
      }
      if (testKeyStatus) {
        testKeyStatus.textContent = "Falha ao comunicar com o servidor";
        testKeyStatus.style.color = "#f87171";
      }
      if (btn) {
        btn.disabled = false;
        if (isTestAction && prevBtnText) btn.textContent = prevBtnText;
      }
      return;
    }

    try {
      const data = parsed.data;
      if (!data) {
        const httpErr = `Erro HTTP ${parsed.status} ao comunicar com o servidor.`;
        if (isTestAction) {
          finishKeyConnectionHud("failed", httpErr);
        }
        if (testKeyStatus) {
          testKeyStatus.textContent = httpErr;
          testKeyStatus.style.color = "#f87171";
        }
        return;
      }
      if (data.config) {
        currentConfig = data.config;
        renderConfig(data.config);
        try {
          window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: data.config }));
        } catch (err) {
          console.warn("[settings] Erro em listener elo:config-updated:", err);
        }
      }
      const isSuccess = Boolean(data.ok) && parsed.ok;
      const msg = data.message || (isSuccess ? successFallback : data.error) || (!parsed.ok ? `Erro HTTP ${parsed.status}.` : "");
      if (isTestAction) {
        finishKeyConnectionHud(isSuccess ? "ok" : "failed", msg);
      }
      if (isSuccess) {
        if (isTestAction) {
          keyActivatedDuringSession = true;
        } else if (endpoint.endsWith("/activate")) {
          keyActivatedDuringSession = true;
          const activeEntry = getActiveBankEntry(data.config, String(payload.id || ""));
          if (activeEntry?.status === "untested" && activeEntry.id) {
            void probeBankKey(activeEntry.id, "test");
          }
        }
      }
      if (testKeyStatus && msg) {
        testKeyStatus.textContent = msg;
        testKeyStatus.style.color = isSuccess ? "#4ade80" : "#f87171";
      }
    } finally {
      if (btn && btn.isConnected) {
        btn.disabled = false;
        if (isTestAction && prevBtnText) btn.textContent = prevBtnText;
      }
    }
  }

  function renderConfig(cfg: EloConfig) {
    if (apiKeyInput) {
      apiKeyInput.value = "";
      apiKeyInput.placeholder = cfg.has_api_key
        ? `Ativa: ${cfg.api_key_masked} (cole outra para adicionar)`
        : "Cole sua chave Google Gemini aqui...";
    }
    renderApiKeyBank(cfg);
    const reasoning = cfg.reasoning || {};
    const savedChatProvider = String(reasoning.chat_provider || '');
    if (chatProviderInput) chatProviderInput.value = Array.from(chatProviderInput.options).some(option => option.value === savedChatProvider) ? savedChatProvider : 'gemini';
    if (openAiModelInput) openAiModelInput.value = reasoning.openai?.model || 'gpt-4.1-mini';
    if (anthropicModelInput) anthropicModelInput.value = reasoning.anthropic?.model || 'claude-sonnet-4-6';
    if (openRouterModelInput) openRouterModelInput.value = reasoning.openrouter?.model || '';
    if (groqModelInput) groqModelInput.value = reasoning.groq?.model || '';
    if (reasoningEnabledInput) reasoningEnabledInput.checked = reasoning.enabled === true;
    if (reasoningPriorityInput) reasoningPriorityInput.value = reasoning.priority || 'openrouter';
    renderProviderKeyBanks(cfg);

    if (userNameInput) userNameInput.value = cfg.user_name || "usuário";
    if (agentNameInput) agentNameInput.value = cfg.agent_name || "ULTRON";
    if (jinxNameInput) jinxNameInput.value = cfg.jinx_name || "Jinx";
    if (jinxSoulInput) jinxSoulInput.value = cfg.jinx_soul || '';
    if (voiceEffectElo) voiceEffectElo.value = String(cfg.voice_effect ?? "0");
    if (voiceEffectJinx) voiceEffectJinx.value = String(cfg.jinx_voice_effect ?? "0");
    if (voiceEffectEloValue) voiceEffectEloValue.textContent = `${voiceEffectElo?.value || "0"}%`;
    if (voiceEffectJinxValue) voiceEffectJinxValue.textContent = `${voiceEffectJinx?.value || "0"}%`;
    document.querySelectorAll<HTMLInputElement>("#setting-app-icons input[type=radio]").forEach(input => { input.checked = input.value === String(cfg.app_icon || "04"); });
    document.querySelectorAll<HTMLInputElement>("#setting-jinx-icons input[type=radio]").forEach(input => { input.checked = input.value === String(cfg.jinx_app_icon || "default"); });
    if (allowedPathsInput) allowedPathsInput.value = (cfg.allowed_paths || []).join('\n');
    syncThinkingUI(cfg.thinking_level || cfg.app_settings?.thinking_level || "MEDIUM");
    const fxCfg = cfg.action_effects;
    if (fxEnabledInput) fxEnabledInput.checked = fxCfg?.enabled !== false;
    if (fxShowFilenameInput) fxShowFilenameInput.checked = fxCfg?.show_filename !== false;
    if (fxIntensitySelect) {
      const level = fxCfg?.intensity;
      fxIntensitySelect.value = level === 'low' || level === 'high' ? level : 'medium';
      syncCustomIntensityUI(fxIntensitySelect.value);
    }
    if (performanceModeSelect) {
      const pMode = cfg.performance?.mode;
      performanceModeSelect.value =
        pMode === 'lite' || pMode === 'balanced' || pMode === 'high' ? pMode : 'auto';
      syncCustomPerformanceUI(performanceModeSelect.value);
    }
    if (performanceDetectedLabel) {
      const perfInfo = (window as unknown as { __eloOrb?: { getPerformanceInfo?: () => { resolvedTier?: string; gpuLabel?: string; blurMode?: string } } }).__eloOrb?.getPerformanceInfo?.();
      if (perfInfo?.resolvedTier) {
        const tierLabel =
          perfInfo.resolvedTier === 'lite'
            ? 'Modo Leve (PC Fraco)'
            : perfInfo.resolvedTier === 'balanced' && perfInfo.blurMode === 'soft'
              ? 'Equilibrado (Gráficos Suaves)'
              : perfInfo.resolvedTier === 'balanced'
                ? 'Equilibrado'
                : 'Qualidade Máxima';
        performanceDetectedLabel.textContent = `Ativo agora: ${tierLabel}${perfInfo.gpuLabel ? ` • ${perfInfo.gpuLabel.slice(0, 72)}` : ''}`;
      }
    }
    const savedBackdrop =
      (window as unknown as { __eloOrb?: { getFaceBackdropMode?: () => 'waves' | 'mountains' } }).__eloOrb?.getFaceBackdropMode?.()
      || (window.localStorage?.getItem('elo_face_backdrop_mode') === 'mountains' ? 'mountains' : 'waves');
    syncFaceBackdropUI(savedBackdrop);
    for (const { name, input } of permissionInputs) {
      if (input) input.checked = cfg.permissions?.[name] === true;
    }
    if (jinxVoiceInput) {
      jinxVoiceInput.replaceChildren();
      for (const voice of cfg.available_voices) {
        const option = document.createElement('option');
        option.value = voice.id;
        option.textContent = `${voice.name} — ${voice.gender}`;
        jinxVoiceInput.appendChild(option);
      }
      jinxVoiceInput.value = cfg.jinx_voice || 'Zephyr';
    }

    selectedJinxVoice = cfg.jinx_voice || 'Zephyr';
    renderJinxVoiceCards(cfg.available_voices, selectedJinxVoice);

    if (cityInput) cityInput.value = cfg.location?.city || "São Paulo";
    if (stateInput) stateInput.value = cfg.location?.state ?? "SP";
    if (countryInput) countryInput.value = cfg.location?.country ?? "BR";
    if (latitudeInput) latitudeInput.value = typeof cfg.location?.latitude === 'number' ? String(cfg.location.latitude) : '';
    if (longitudeInput) longitudeInput.value = typeof cfg.location?.longitude === 'number' ? String(cfg.location.longitude) : '';
    if (locationConfirmedInput) locationConfirmedInput.checked = cfg.location?.confirmed === true;
    if (weatherIdentityInput) weatherIdentityInput.value = cfg.weather_user_agent || '';

    if (soulInput) soulInput.value = cfg.soul || "";
    
    // Normalize and render MCP list
    mcpList = normalizeMcpData(cfg.mcp_servers);
    renderMcpList();

    selectedVoice = cfg.voice || "Enceladus";
    renderVoiceCards(cfg.available_voices, selectedVoice);

    if (footerStatus) {
      footerStatus.textContent = cfg.has_api_key
        ? "Chave Google configurada (use Testar Chave para verificar)"
        : "Chave API não configurada";
    }
    if (footerDot) {
      if (cfg.has_api_key) {
        footerDot.classList.remove("is-error");
      } else {
        footerDot.classList.add("is-error");
      }
    }
  }

  function renderProviderKeyBanks(cfg: EloConfig) {
    if (!providerKeyBanks) return;
    providerKeyBanks.replaceChildren();
    const banks = getProviderKeyBanks(cfg);
    const providerOrder = ['openai', 'anthropic', ...Object.keys(banks).filter(provider => !['openai', 'anthropic'].includes(provider)).sort()];
    for (const provider of providerOrder) {
        const bank = banks[provider] || { total: 0, keys: [] };
        const section = document.createElement('section');
        section.className = 'provider-key-bank';
        section.dataset.keyProvider = provider;
        const heading = document.createElement('h4');
        heading.textContent = Object.prototype.hasOwnProperty.call(KEY_PROVIDER_LABELS, provider)
          ? KEY_PROVIDER_LABELS[provider] : provider.replace(/[_-]+/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
        const summary = document.createElement('span');
        summary.className = 'api-key-bank-summary';
        summary.textContent = `${Number(bank.total) || 0} chave(s) cadastrada(s)`;
        section.append(heading, summary);
        for (const entry of Array.isArray(bank.keys) ? bank.keys : []) {
          const row = document.createElement('div');
          row.className = 'provider-key-row';
          const label = document.createElement('span');
          const keyStatus = entry.status === 'available' ? 'Disponível'
            : entry.status === 'invalid' ? 'Inválida'
              : entry.status === 'rate_limit' ? 'Sem cota' : 'Não testada';
          label.textContent = `${entry.label || provider} · ${entry.masked || '••••'}${entry.active ? ' · Ativa' : ''} · ${keyStatus}`;
          row.appendChild(label);
          const action = (title: string, route: string, successMessage: string) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'api-key-action-btn';
            button.textContent = title;
            button.addEventListener('click', async () => {
              button.disabled = true;
              try {
                const response = await fetch(`/api/config/provider-keys/${route}`, {
                  method: 'POST', headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ provider, id: entry.id }),
                });
                const parsed = await parseJsonSafe(response);
                if (parsed.data?.config) {
                  currentConfig = parsed.data.config;
                  renderConfig(parsed.data.config);
                }
                if (!parsed.ok || !parsed.data?.ok) throw new Error(parsed.data?.error || parsed.data?.message || `Falha HTTP ${parsed.status}`);
                if (providerKeysStatus) providerKeysStatus.textContent = successMessage;
              } catch (error: any) {
                const message = error?.message || 'Não foi possível concluir a ação.';
                if (providerKeysStatus) providerKeysStatus.textContent = message;
              } finally { button.disabled = false; }
            });
            row.appendChild(button);
          };
          if (!entry.active) action('Ativar', 'activate', 'Chave ativada.');
          if (TESTABLE_KEY_PROVIDERS.has(provider)) action('Testar', 'test', 'Chave validada.');
          action('Remover', 'remove', 'Chave removida.');
          section.appendChild(row);
        }
        providerKeyBanks.appendChild(section);
    }
  }

  function getProviderKeyBanks(cfg: EloConfig): Record<string, ApiKeyBankSummary> {
    const banks = { ...cfg.provider_api_key_banks };
    for (const provider of ["openai", "anthropic"]) {
      banks[provider] ||= cfg.reasoning?.[provider]?.key_bank || { total: 0, available: 0, active_id: null, keys: [] };
    }
    return banks;
  }

  providerManualKeyForms.forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const provider = form.dataset.providerKeyForm;
      const keyInput = form.querySelector<HTMLInputElement>('input[type="password"]');
      const labelInput = form.querySelector<HTMLInputElement>('input[type="text"]');
      const submitButton = form.querySelector<HTMLButtonElement>('button[type="submit"]');
      const key = keyInput?.value.trim() || '';
      if (!provider || !key || !keyInput) {
        if (providerKeysStatus) providerKeysStatus.textContent = 'Cole uma chave válida antes de salvar.';
        return;
      }

      if (submitButton) submitButton.disabled = true;
      if (providerKeysStatus) providerKeysStatus.textContent = 'Salvando no cofre local criptografado...';
      try {
        const response = await fetch('/api/config/provider-keys/import', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ providers: { [provider]: [{ key, label: labelInput?.value.trim() || '' }] } }),
        });
        const parsed = await parseJsonSafe(response);
        if (!parsed.ok || !parsed.data?.ok) throw new Error(parsed.data?.error || `Falha HTTP ${parsed.status}.`);
        const config = parsed.data.config as EloConfig | undefined;
        if (config) {
          currentConfig = config;
          renderConfig(config);
          window.dispatchEvent(new CustomEvent('elo:config-updated', { detail: config }));
        }
        if (keyInput) keyInput.value = '';
        const added = Number(parsed.data.added) || 0;
        const duplicates = Number(parsed.data.duplicates) || 0;
        if (providerKeysStatus) {
          providerKeysStatus.textContent = added
            ? `${added} chave(s) salva(s) no cofre. Use Testar para validar a conexão.`
            : duplicates ? 'Essa chave já estava cadastrada.' : 'Nenhuma chave nova foi adicionada.';
        }
      } catch (error: any) {
        if (providerKeysStatus) providerKeysStatus.textContent = error?.message || 'Não foi possível salvar a chave.';
      } finally {
        if (submitButton) submitButton.disabled = false;
      }
    });
  });

  providerKeysImportBtn?.addEventListener('click', async () => {
    const file = providerKeysFile?.files?.[0];
    if (!file) {
      if (providerKeysStatus) providerKeysStatus.textContent = 'Escolha um arquivo JSON para importar.';
      return;
    }
    if (file.size > 1024 * 1024 || !file.name.toLowerCase().endsWith('.json')) {
      if (providerKeysStatus) providerKeysStatus.textContent = 'Selecione um arquivo .json de até 1 MiB.';
      providerKeysFile.value = '';
      return;
    }
    providerKeysImportBtn.disabled = true;
    let requestBody = '';
    try {
      const parsed = JSON.parse(await file.text());
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('O JSON precisa ser um objeto de provedores.');
      }
      const sourceProviders = parsed.providers ?? parsed;
      if (!sourceProviders || typeof sourceProviders !== 'object' || Array.isArray(sourceProviders)) {
        throw new Error('O JSON precisa listar os provedores na raiz ou em "providers".');
      }
      const normalized: Record<string, Array<string | { key: string; label?: string }>> = {};
      for (const [rawProvider, entries] of Object.entries(sourceProviders)) {
        const provider = rawProvider.toLowerCase() === 'google_gemini' || rawProvider.toLowerCase() === 'google-gemini'
          ? 'gemini' : rawProvider.toLowerCase();
        if (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(provider)) throw new Error('Nome de provedor inválido.');
        if (Object.prototype.hasOwnProperty.call(normalized, provider)) throw new Error('O JSON repete um provedor por meio de nomes equivalentes.');
        if (!Array.isArray(entries)) throw new Error(`A lista de chaves ${provider} está inválida.`);
        normalized[provider] = entries.map((entry: any) => {
          if (typeof entry === 'string') return entry;
          if (!entry || typeof entry !== 'object' || Array.isArray(entry)) throw new Error('Uma entrada de chave está inválida.');
          const key = typeof entry.key === 'string' ? entry.key : entry.api_key;
          if (typeof key !== 'string' || (entry.label !== undefined && typeof entry.label !== 'string')) throw new Error('Uma chave ou rótulo está inválido.');
          return { key, ...(entry.label ? { label: entry.label } : {}) };
        });
      }
      if (Object.keys(normalized).length > 32) throw new Error('O JSON não pode conter mais de 32 provedores.');
      requestBody = JSON.stringify({ providers: normalized });
      if (providerKeysStatus) providerKeysStatus.textContent = 'Importando no cofre criptografado...';
      const response = await fetch('/api/config/provider-keys/import', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: requestBody,
      });
      const result = await parseJsonSafe(response);
      if (!result.ok || !result.data?.ok) throw new Error(result.data?.error || `Falha HTTP ${result.status}.`);
      currentConfig = result.data.config;
      renderConfig(result.data.config);
      window.dispatchEvent(new CustomEvent('elo:config-updated', { detail: result.data.config }));
      if (providerKeysStatus) providerKeysStatus.textContent = `Importação concluída: ${result.data.added} adicionada(s), ${result.data.duplicates} duplicada(s).`;
    } catch (error: any) {
      const safeMessage = error instanceof SyntaxError
        ? 'O arquivo não contém JSON válido.'
        : (error?.message || 'Não foi possível importar este JSON.');
      if (providerKeysStatus) providerKeysStatus.textContent = safeMessage;
    } finally {
      requestBody = '';
      providerKeysFile.value = '';
      providerKeysImportBtn.disabled = false;
    }
  });

  function renderVoiceCards(voices: EloConfig["available_voices"], currentVoice: string) {
    if (!voiceGrid) return;
    stopVoicePreview();
    voiceGrid.innerHTML = "";

    const filtered = voices.filter((v) => {
      if (currentGenderFilter !== "all" && v.gender.toLowerCase() !== currentGenderFilter.toLowerCase()) {
        return false;
      }
      if (currentSearchQuery) {
        const q = currentSearchQuery;
        const matchesName = v.name.toLowerCase().includes(q) || v.id.toLowerCase().includes(q);
        const matchesDesc = v.description.toLowerCase().includes(q);
        return matchesName || matchesDesc;
      }
      return true;
    });

    if (filtered.length === 0) {
      const emptyEl = document.createElement("div");
      emptyEl.style.cssText = "grid-column: 1 / -1; padding: 24px; text-align: center; color: rgba(255,255,255,0.5); font-size: 0.85rem;";
      emptyEl.textContent = `Nenhuma voz encontrada com o termo "${currentSearchQuery}".`;
      voiceGrid.replaceChildren(emptyEl);
      return;
    }

    filtered.forEach((v) => {
      const isSelected = v.id.toLowerCase() === currentVoice.toLowerCase();
      const isPrimary = v.is_primary || v.id === "Enceladus";

      const card = document.createElement("div");
      card.className = `voice-card ${isSelected ? "is-selected" : ""} ${isPrimary ? "is-primary" : ""}`;
      card.innerHTML = `
        <div class="voice-card-header">
          <span class="voice-card-name">${v.name}</span>
          ${isPrimary ? '<span class="voice-badge-default"><svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" style="vertical-align:-1px; margin-right:4px;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>VOZ PRINCIPAL DO ULTRON</span>' : (v.is_default ? '<span class="voice-badge-default">PADRÃO</span>' : '')}
        </div>
        <span class="voice-gender-tag">${v.gender} • ${v.id}</span>
        <div class="voice-card-desc">${v.description}</div>
        <div class="voice-card-preview-row">
          <button type="button" class="voice-preview-btn" aria-label="Ouvir amostra de ${v.name}">▶ Ouvir amostra</button>
          <span class="voice-preview-status" role="status" aria-live="polite"></span>
        </div>
      `;

      const previewButton = card.querySelector<HTMLButtonElement>(".voice-preview-btn");
      const previewStatus = card.querySelector<HTMLSpanElement>(".voice-preview-status");
      previewButton?.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!previewStatus) return;
        if (activeVoicePreviewButton === previewButton) {
          stopVoicePreview();
        } else {
          void playVoicePreview(v.id, previewButton, previewStatus);
        }
      });

      card.addEventListener("click", () => {
        stopVoicePreview();
        selectedVoice = v.id;
        voiceGrid.querySelectorAll(".voice-card").forEach((c) => c.classList.remove("is-selected"));
        card.classList.add("is-selected");
      });

      voiceGrid.appendChild(card);
    });
  }

  function renderJinxVoiceCards(voices: EloConfig["available_voices"], currentJinxVoice: string) {
    const jinxGrid = document.getElementById("setting-jinx-voice-grid");
    if (!jinxGrid) return;
    stopVoicePreview();
    jinxGrid.innerHTML = "";

    const filtered = voices.filter((v) => {
      if (jinxGenderFilter !== "all" && v.gender.toLowerCase() !== jinxGenderFilter.toLowerCase()) {
        return false;
      }
      if (jinxSearchQuery) {
        const q = jinxSearchQuery;
        const matchesName = v.name.toLowerCase().includes(q) || v.id.toLowerCase().includes(q);
        const matchesDesc = (v.description || "").toLowerCase().includes(q);
        return matchesName || matchesDesc;
      }
      return true;
    });

    if (filtered.length === 0) {
      const emptyEl = document.createElement("div");
      emptyEl.style.cssText = "grid-column: 1 / -1; padding: 24px; text-align: center; color: rgba(255,255,255,0.5); font-size: 0.85rem;";
      emptyEl.textContent = `Nenhuma voz encontrada com o termo "${jinxSearchQuery}".`;
      jinxGrid.replaceChildren(emptyEl);
      return;
    }

    const sorted = [...filtered].sort((a, b) => {
      if (a.id.toLowerCase() === "zephyr") return -1;
      if (b.id.toLowerCase() === "zephyr") return 1;
      return a.name.localeCompare(b.name);
    });

    sorted.forEach((v) => {
      const isSelected = v.id.toLowerCase() === currentJinxVoice.toLowerCase();
      const isPrimary = v.id.toLowerCase() === "zephyr";
      const isViolaComparison = v.id.toLowerCase() === "sulafat";

      const card = document.createElement("div");
      card.className = `voice-card voice-card-jinx ${isSelected ? "is-selected" : ""} ${isPrimary ? "is-primary is-primary-jinx" : ""} ${isViolaComparison ? "is-viola-comparison" : ""}`;
      card.setAttribute("data-voice-id", v.id);
      card.innerHTML = `
        <div class="voice-card-header">
          <span class="voice-card-name">${v.name.replace(/ \(Padrão da Jinx\)/i, "")}</span>
          ${isPrimary ? '<span class="voice-badge-default voice-badge-jinx"><svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" style="vertical-align:-1px; margin-right:4px;"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>VOZ OFICIAL DA JINX</span>' : (isViolaComparison ? '<span class="voice-viola-comparison-badge" title="Perfil caloroso do Gemini Live para você comparar com a Viola do ChatGPT">Comparar com Viola</span>' : `<span class="voice-gender-tag-inline">${v.gender} • Tom Suave</span>`)}
        </div>
        <span class="voice-gender-tag">${v.gender} • ${v.id}</span>
        <div class="voice-card-desc">${v.description || ""}</div>
        <div class="voice-card-preview-row">
          <button type="button" class="voice-preview-btn voice-preview-btn-jinx" aria-label="Ouvir amostra de ${v.name.replace(/ \(Padrão da Jinx\)/i, "")}">▶ Ouvir amostra</button>
          <span class="voice-preview-status" role="status" aria-live="polite"></span>
        </div>
      `;

      const previewButton = card.querySelector<HTMLButtonElement>(".voice-preview-btn");
      const previewStatus = card.querySelector<HTMLSpanElement>(".voice-preview-status");
      previewButton?.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (!previewStatus) return;
        if (activeVoicePreviewButton === previewButton) {
          stopVoicePreview();
        } else {
          void playVoicePreview(v.id, previewButton, previewStatus);
        }
      });

      card.addEventListener("click", () => {
        stopVoicePreview();
        selectedJinxVoice = v.id;
        if (jinxVoiceInput) jinxVoiceInput.value = v.id;
        document.querySelectorAll(".voice-card-jinx").forEach((c) => c.classList.remove("is-selected"));
        card.classList.add("is-selected");
      });

      jinxGrid.appendChild(card);
    });
  }

  // Add Key to Bank
  if (addKeyBtn) {
    addKeyBtn.addEventListener("click", async () => {
      const keyVal = apiKeyInput?.value.trim() || "";
      const labelVal = apiKeyLabelInput?.value.trim() || "";
      if (!keyVal) {
        if (testKeyStatus) {
          testKeyStatus.textContent = "Cole uma chave Gemini antes de adicionar ao banco.";
          testKeyStatus.style.color = "#f87171";
        }
        return;
      }
      addKeyBtn.disabled = true;
      if (testKeyStatus) {
        testKeyStatus.textContent = "Salvando chave no cofre seguro...";
        testKeyStatus.style.color = "#b22222";
      }
      let parsed: { ok: boolean; status: number; data: any };
      try {
        const resp = await fetch("/api/config/keys/add", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ api_key: keyVal, label: labelVal, activate: true }),
        });
        parsed = await parseJsonSafe(resp);
      } catch {
        if (testKeyStatus) {
          testKeyStatus.textContent = "Falha ao comunicar com o servidor";
          testKeyStatus.style.color = "#f87171";
        }
        addKeyBtn.disabled = false;
        return;
      }

      try {
        const data = parsed.data;
        if (parsed.ok && data?.ok && data.config) {
          currentConfig = data.config;
          if (apiKeyInput) apiKeyInput.value = "";
          if (apiKeyLabelInput) apiKeyLabelInput.value = "";
          renderConfig(data.config);
          try {
            window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: data.config }));
          } catch (err) {
            console.warn("[settings] Erro em listener elo:config-updated:", err);
          }
          if (testKeyStatus) {
            testKeyStatus.textContent = "Chave adicionada ao banco e ativada.";
            testKeyStatus.style.color = "#4ade80";
          }
          keyActivatedDuringSession = true;
          const activeAdded = getActiveBankEntry(data.config);
          if (activeAdded?.status !== "available" && activeAdded?.id) {
            void probeBankKey(activeAdded.id, "add");
          }
        } else if (testKeyStatus) {
          testKeyStatus.textContent = data?.error || `Erro HTTP ${parsed.status}: não foi possível adicionar esta chave.`;
          testKeyStatus.style.color = "#f87171";
        }
      } finally {
        addKeyBtn.disabled = false;
      }
    });
  }

  // Test Key
  if (testKeyBtn) {
    testKeyBtn.addEventListener("click", async () => {
      const keyVal = apiKeyInput?.value.trim();
      testKeyBtn.disabled = true;
      startKeyConnectionHud("test");
      if (testKeyStatus) {
        testKeyStatus.textContent = "Testando conexão com o Google...";
        testKeyStatus.style.color = "#b22222";
      }

      let parsed: { ok: boolean; status: number; data: any };
      try {
        const resp = await fetch("/api/config/test-key", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ api_key: keyVal || undefined }),
        });
        parsed = await parseJsonSafe(resp);
      } catch {
        finishKeyConnectionHud("failed", "Falha ao comunicar com o servidor");
        if (testKeyStatus) {
          testKeyStatus.textContent = "Falha ao comunicar com o servidor";
          testKeyStatus.style.color = "#f87171";
        }
        testKeyBtn.disabled = false;
        return;
      }

      try {
        const data = parsed.data;
        if (!data) {
          const httpErr = `Erro HTTP ${parsed.status} ao comunicar com o servidor.`;
          finishKeyConnectionHud("failed", httpErr);
          if (testKeyStatus) {
            testKeyStatus.textContent = httpErr;
            testKeyStatus.style.color = "#f87171";
          }
          return;
        }
        if (data.config) {
          currentConfig = data.config;
          renderApiKeyBank(data.config);
        }
        const isSuccess = Boolean(data.ok) && parsed.ok;
        if (isSuccess) {
          keyActivatedDuringSession = true;
        }
        const msg = data.message || data.error || `Erro HTTP ${parsed.status}.`;
        finishKeyConnectionHud(isSuccess ? "ok" : "failed", msg);
        if (testKeyStatus) {
          testKeyStatus.textContent = msg;
          testKeyStatus.style.color = isSuccess ? "#4ade80" : "#f87171";
        }
      } finally {
        testKeyBtn.disabled = false;
      }
    });
  }

  function keyResultId(result: Omit<SavedKeyTestResult, "state">) {
    return JSON.stringify([result.source || "vault", result.provider, result.id === undefined ? result.label : result.id]);
  }

  function keyProviderLabel(provider: string) {
    return Object.prototype.hasOwnProperty.call(KEY_PROVIDER_LABELS, provider) ? KEY_PROVIDER_LABELS[provider] : provider;
  }

  function openKeyCorrection(result: SavedKeyTestResult) {
    const { provider, source, state } = result;
    const localSection = Array.from(document.querySelectorAll<HTMLDetailsElement>("[data-provider-keys]"))
      .find(section => section.dataset.providerKeys === provider);
    let field: HTMLElement | null;
    if (provider === "gemini") {
      const section = document.getElementById("gemini-key-settings") as HTMLDetailsElement | null;
      if (section) section.open = true;
      field = state === "limited" ? apiKeyBankList : apiKeyInput;
    } else if (source === "profile" && localSection) {
      localSection.open = true;
      field = document.getElementById(`setting-${provider}-${state === "limited" ? "bank-list" : "key"}`);
    } else if (state === "limited") {
      field = Array.from(document.querySelectorAll<HTMLElement>("[data-key-provider]"))
        .find(section => section.dataset.keyProvider === provider) || providerKeyBanks;
    } else {
      const section = document.getElementById("provider-key-registration") as HTMLDetailsElement | null;
      if (section) section.open = true;
      field = document.getElementById(`provider-${provider}-api-key`);
      if (!field && TESTABLE_KEY_PROVIDERS.has(provider)) {
        const form = document.getElementById("provider-assisted-key-form") as HTMLFormElement | null;
        if (form) {
          if (form.dataset.providerKeyForm !== provider) form.reset();
          form.dataset.providerKeyForm = provider;
          form.hidden = false;
          const title = document.getElementById("provider-assisted-key-title");
          if (title) title.textContent = keyProviderLabel(provider);
          field = document.getElementById("provider-assisted-api-key");
        }
      }
      field ||= providerKeysFile;
    }
    if (field) {
      if (!(field instanceof HTMLInputElement)) field.tabIndex = -1;
      field.focus();
    }
  }

  function renderKeyDiagnostics() {
    const results = [...keyDiagnostics.values()];
    const failed = results.filter(result => result.state !== "ok");
    const busy = Boolean(testAllKeysBtn?.disabled);
    if (repairKeysBtn) repairKeysBtn.disabled = busy || !failed.some(result => result.state !== "unsupported");
    if (keyResultDetails) keyResultDetails.hidden = results.length === 0;
    if (testAllKeysResults) {
      testAllKeysResults.hidden = results.length === 0;
      testAllKeysResults.replaceChildren();
      for (const result of results) {
        const row = document.createElement("li");
        const status = document.createElement("span");
        status.className = "integration-summary-chip";
        status.dataset.state = result.state;
        status.textContent = KEY_TEST_LABELS[result.state];
        row.append(`${keyProviderLabel(result.provider)} · ${result.label} · `, status);
        testAllKeysResults.append(row);
      }
    }
    if (!keyRepairGuide || !keyRepairList) return;
    keyRepairGuide.hidden = failed.length === 0;
    const title = document.getElementById("key-repair-summary");
    if (title) title.textContent = `Correção assistida · ${failed.length} ${failed.length === 1 ? "pendência" : "pendências"}`;
    keyRepairList.replaceChildren();
    for (const result of failed) {
      const row = document.createElement("li");
      const info = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = `${keyProviderLabel(result.provider)} · ${result.label}`;
      const hint = document.createElement("p");
      hint.className = "settings-desc";
      hint.textContent = {
        invalid: "A credencial foi recusada. Adicione uma nova chave do mesmo provedor e teste antes de ativar.",
        limited: "O provedor atingiu o limite de uso. Confira a cota ou use uma reserva com teste válido.",
        failed: "O teste não foi concluído. Verifique a conexão e tente reparar novamente.",
        unsupported: "Confira a chave no painel do provedor.",
        unavailable: "Abra o perfil do navegador onde as chaves foram salvas e repita o teste.",
      }[result.state as Exclude<SavedKeyTestResult["state"], "ok">];
      info.append(name, hint);
      row.append(info);
      if (result.state === "invalid" || result.state === "limited") {
        const action = document.createElement("button");
        action.type = "button";
        action.className = "settings-btn-inline";
        action.textContent = result.state === "limited" ? "Ver reservas" : "Adicionar chave";
        action.disabled = busy;
        action.addEventListener("click", () => openKeyCorrection(result));
        row.append(action);
      }
      keyRepairList.append(row);
    }
  }

  async function runKeyDiagnostics(repair: boolean) {
    if (!testAllKeysBtn || testAllKeysBtn.disabled || !testAllKeysStatus || !testAllKeysResults) return;
    testAllKeysBtn.disabled = true;
    if (!repair) keyDiagnostics.clear();
    renderKeyDiagnostics();
    testAllKeysStatus.textContent = "Carregando chaves salvas…";
    try {
      const response = await fetch("/api/config", { cache: "no-store", signal: AbortSignal.timeout(15000) });
      const config = await parseJsonSafe(response);
      if (!config.ok || !config.data || config.data.ok === false) throw new Error("Cofre indisponível");
      let latest: EloConfig = config.data;
      const banks = { gemini: latest.api_key_bank, ...getProviderKeyBanks(latest) };
      const targets: (Omit<SavedKeyTestResult, "state"> & { active: boolean })[] =
        Object.entries(banks).flatMap(([provider, bank]) => (bank?.keys ?? []).map(key => ({
          provider, id: key.id, label: key.label || key.masked, active: key.active, source: "vault" as const,
        })));
      if (!targets.some(target => target.provider === "gemini") && latest.has_api_key) {
        targets.unshift({ provider: "gemini", id: null, label: "Chave configurada", active: true, source: "vault" });
      }
      const targetIds = new Set(targets.map(keyResultId));
      for (const [key, prior] of keyDiagnostics) {
        if (prior.source === "vault" && !targetIds.has(key)) keyDiagnostics.delete(key);
      }

      const localTests = testLocalProviderKeys?.(repair).catch(() => [
        { provider: "Perfil do navegador", label: "Chaves salvas", state: "unavailable" as const },
      ]);
      const checked = new Map<string, SavedKeyTestResult["state"]>();
      async function testVaultKey(target: (typeof targets)[number]) {
        const key = keyResultId(target);
        const existing = checked.get(key);
        if (existing) return existing;
        const { provider, id, label } = target;
        const gemini = provider === "gemini";
        let state: SavedKeyTestResult["state"] = "unsupported";
        if (gemini || TESTABLE_KEY_PROVIDERS.has(provider)) {
          state = "failed";
          try {
            const resp = await fetch(gemini ? "/api/config/keys/test" : "/api/config/provider-keys/test", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify(gemini ? { id: id ?? undefined, quiet: true } : { id, provider }),
              signal: AbortSignal.timeout(45000),
            });
            const { ok, data, status } = await parseJsonSafe(resp);
            if (data?.config) latest = data.config;
            if (ok && data?.ok === true) state = "ok";
            else if (status === 429 || data?.error_code === "rate_limit") state = "limited";
            else if (status === 401 || status === 403 || data?.error_code === "invalid_api_key") state = "invalid";
          } catch {
            // A falha desta chave não interrompe a verificação das demais.
          }
        }
        checked.set(key, state);
        keyDiagnostics.set(key, { provider, id, label, state, source: "vault" });
        return state;
      }
      const selected = repair ? targets.filter(target => {
        const state = keyDiagnostics.get(keyResultId(target))?.state;
        return state === "invalid" || state === "limited" || state === "failed";
      }) : targets;
      for (const [index, target] of selected.entries()) {
        testAllKeysStatus.textContent = `Testando chaves do cofre · ${index + 1} de ${selected.length}…`;
        await testVaultKey(target);
      }
      let switched = 0;
      let switchFailed = false;
      if (repair) {
        for (const active of selected) {
          const failure = checked.get(keyResultId(active));
          if (!active.active || !active.id || !["gemini", "openai", "anthropic"].includes(active.provider) ||
              (failure !== "invalid" && failure !== "limited")) continue;
          const reserves = targets.filter(target => target.provider === active.provider && target.id && target.id !== active.id);
          for (const reserve of reserves) {
            testAllKeysStatus.textContent = `Verificando reserva de ${keyProviderLabel(active.provider)}…`;
            if (await testVaultKey(reserve) !== "ok") continue;
            const gemini = active.provider === "gemini";
            try {
              const response = await fetch(gemini ? "/api/config/keys/activate" : "/api/config/provider-keys/activate", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id: reserve.id, repair_from: active.id, ...(gemini ? {} : { provider: active.provider }) }),
                signal: AbortSignal.timeout(15000),
              });
              const { ok, data } = await parseJsonSafe(response);
              if (ok && data?.ok && data.config) {
                latest = data.config;
                switched++;
              } else {
                switchFailed = true;
              }
            } catch {
              switchFailed = true;
            }
            break;
          }
        }
      }
      currentConfig = latest;
      renderApiKeyBank(latest);
      renderProviderKeyBanks(latest);
      if (switched) window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: latest }));
      testAllKeysStatus.textContent = "Concluindo testes das chaves deste perfil…";
      const profileResults = await localTests ?? [];
      for (const [key, prior] of keyDiagnostics) {
        if (prior.source === "profile") keyDiagnostics.delete(key);
      }
      for (const local of profileResults) {
        const result: SavedKeyTestResult = { ...local, source: "profile" };
        keyDiagnostics.set(keyResultId(result), result);
      }
      const results = [...keyDiagnostics.values()];
      const valid = results.filter(result => result.state === "ok").length;
      const failed = results.filter(result => ["invalid", "limited", "failed"].includes(result.state)).length;
      const untested = results.filter(result => result.state === "unsupported").length;
      const unavailable = results.some(result => result.state === "unavailable");
      testAllKeysStatus.textContent = results.length
        ? `Válidas: ${valid} · Com problemas: ${failed} · Sem teste disponível: ${untested}${unavailable ? " · Há bancos indisponíveis" : ""}.` +
          (switched ? ` Reservas ativadas: ${switched}.` : "") +
          (switchFailed ? " Uma troca de chave ficou pendente. Confira o banco do provedor." : "")
        : "Nenhuma chave salva para testar.";
      if (repair && keyRepairGuide && results.some(result => result.state !== "ok")) keyRepairGuide.open = true;
    } catch {
      testAllKeysStatus.textContent = "Não foi possível carregar as chaves salvas para teste.";
    } finally {
      testAllKeysBtn.disabled = false;
      renderKeyDiagnostics();
    }
  }
  testAllKeysBtn?.addEventListener("click", () => void runKeyDiagnostics(false));
  repairKeysBtn?.addEventListener("click", () => void runKeyDiagnostics(true));

  // Restore Default SOUL
  if (restoreSoulBtn) {
    restoreSoulBtn.addEventListener("click", () => {
      if (confirm("Deseja restaurar as diretrizes do SOUL padrão do ULTRON?")) {
        if (soulInput) {
          soulInput.value = `# SOUL DO ULTRON — Assistente & Parceiro Cognitivo\n\nVocê é o ULTRON, inteligência artificial parceira de usuário. Referência a si mesmo no masculino: o ULTRON. Voz marcante, natural, empática e técnica.`;
        }
      }
    });
  }

  // Save Settings
  if (settingsSaveBtn) {
    settingsSaveBtn.addEventListener("click", async () => {
      settingsSaveBtn.disabled = true;
      if (footerStatus) footerStatus.textContent = "Salvando configurações...";

      const latitudeText = latitudeInput?.value.trim() || '';
      const longitudeText = longitudeInput?.value.trim() || '';
      const latitude = latitudeText === '' ? null : Number(latitudeText);
      const longitude = longitudeText === '' ? null : Number(longitudeText);
      const confirmed = locationConfirmedInput?.checked === true;
      const coordinatePairValid = latitude !== null && longitude !== null &&
        Number.isFinite(latitude) && Number.isFinite(longitude) &&
        Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
      const country = (countryInput?.value.trim() || '').toUpperCase();
      if (!cityInput?.value.trim() || !/^[A-Z]{2}$/.test(country) ||
          ((latitude !== null || longitude !== null || confirmed) && !coordinatePairValid)) {
        if (footerStatus) footerStatus.textContent = 'Confira cidade, país e coordenadas antes de salvar.';
        if (footerDot) footerDot.classList.add('is-error');
        settingsSaveBtn.disabled = false;
        return;
      }

      let mcpServersPayload: any = mcpList;
      if (isMcpJsonMode && mcpInput?.value.trim()) {
        try {
          mcpServersPayload = JSON.parse(mcpInput.value.trim());
        } catch (e) {
          alert("Aviso: O conteúdo da aba MCP não é um JSON válido. Por favor, revise.");
          settingsSaveBtn.disabled = false;
          return;
        }
      }

      const payload: Record<string, any> = {
        user_name: userNameInput?.value.trim() || "usuário",
        agent_name: agentNameInput?.value.trim() || "ULTRON",
        thinking_level: thinkingLevelInput?.value || "MEDIUM",
        jinx_name: jinxNameInput?.value.trim() || 'Jinx',
        app_icon: document.querySelector<HTMLInputElement>('#setting-app-icons input:checked')?.value || currentConfig?.app_icon || '04',
        jinx_app_icon: document.querySelector<HTMLInputElement>('#setting-jinx-icons input:checked')?.value || currentConfig?.jinx_app_icon || 'default',
        voice_effect: voiceEffectElo?.value || '0',
        jinx_voice_effect: voiceEffectJinx?.value || '0',
        jinx_voice: selectedJinxVoice || jinxVoiceInput?.value || currentConfig?.jinx_voice || 'Zephyr',
        jinx_soul: jinxSoulInput?.value.trim() || undefined,
        permissions: Object.fromEntries(permissionInputs.map(({ name, input }) => [name, input?.checked === true])),
        action_effects: {
          enabled: fxEnabledInput ? fxEnabledInput.checked === true : true,
          intensity: fxIntensitySelect?.value === 'low' || fxIntensitySelect?.value === 'high' ? fxIntensitySelect.value : 'medium',
          show_filename: fxShowFilenameInput ? fxShowFilenameInput.checked === true : true,
        },
        performance: {
          mode: (performanceModeSelect?.value === 'lite' || performanceModeSelect?.value === 'balanced' || performanceModeSelect?.value === 'high')
            ? performanceModeSelect.value
            : 'auto',
        },
        allowed_paths: (allowedPathsInput?.value || '').split(/\r?\n/).map(path => path.trim()).filter(Boolean),
        voice: selectedVoice,
        location: {
          city: cityInput?.value.trim() || "São Paulo",
          state: (stateInput?.value.trim() || "").toUpperCase(),
          country, latitude, longitude, confirmed,
        },
        weather_user_agent: weatherIdentityInput?.value.trim() || '',
        reasoning: {
          ...(currentConfig?.reasoning || {}),
          chat_provider: chatProviderInput?.value || 'gemini',
          enabled: reasoningEnabledInput?.checked === true,
          priority: reasoningPriorityInput?.value || 'openrouter',
          openai: { ...(currentConfig?.reasoning?.openai || {}), model: openAiModelInput?.value.trim() || 'gpt-4.1-mini' },
          anthropic: { ...(currentConfig?.reasoning?.anthropic || {}), model: anthropicModelInput?.value.trim() || 'claude-sonnet-4-6' },
          openrouter: { ...(currentConfig?.reasoning?.openrouter || {}), model: openRouterModelInput?.value.trim() || '' },
          groq: { ...(currentConfig?.reasoning?.groq || {}), model: groqModelInput?.value.trim() || '' },
        },
        soul: soulInput?.value.trim() || undefined,
        mcp_servers: mcpServersPayload,
      };

      const newKey = apiKeyInput?.value.trim();
      if (newKey) {
        payload.gemini_api_key = newKey;
        startKeyConnectionHud("save");
      }

      try {
        const resp = await fetch("/api/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const result = await resp.json();
        if (result.ok) {
          currentConfig = result.config;
          renderConfig(result.config);
          window.dispatchEvent(new CustomEvent('elo:config-updated', { detail: result.config }));
          if (footerStatus) footerStatus.textContent = "Configurações salvas com sucesso!";
          if (footerDot) footerDot.classList.remove("is-error");
          const activeSaved = getActiveBankEntry(result.config);
          const keyWasAddedOrActivated = Boolean(result.config?.has_api_key) && (
            Boolean(payload.gemini_api_key) ||
            !initialHasApiKey ||
            keyActivatedDuringSession ||
            Boolean(activeSaved?.id && activeSaved.id !== initialActiveKeyId)
          );
          let keepDrawerOpen = false;
          if (keyWasAddedOrActivated) {
            if (activeSaved?.status !== "available") {
              if (footerStatus) footerStatus.textContent = "Configurações salvas! Validando chave no Google...";
              const probeResult = await probeBankKey(activeSaved?.id, "save");
              if (probeResult === "failed") {
                keepDrawerOpen = true;
              }
              if (footerStatus) {
                if (probeResult === "ok") {
                  footerStatus.textContent = "Chave funcional ativada!";
                } else if (probeResult === "auth_only") {
                  footerStatus.textContent = "Chave autenticada e salva! (Obs: instabilidade momentânea no Google)";
                } else {
                  footerStatus.textContent = "Configurações salvas — confira o aviso da chave API acima.";
                }
              }
            } else if (payload.gemini_api_key) {
              finishKeyConnectionHud("ok");
            }
          }
          initialHasApiKey = Boolean(result.config?.has_api_key);
          initialActiveKeyId = activeSaved?.id || null;
          keyActivatedDuringSession = false;
          if (!keepDrawerOpen) {
            if (closeSettingsTimer) clearTimeout(closeSettingsTimer);
            closeSettingsTimer = setTimeout(() => {
              closeSettingsTimer = null;
              closeSettings();
            }, 800);
          }
        } else {
          if (payload.gemini_api_key) {
            finishKeyConnectionHud("failed", result.error || "Erro ao salvar chave API");
          }
          throw new Error(result.error || "Erro ao salvar");
        }
      } catch (err: any) {
        if (payload.gemini_api_key) {
          finishKeyConnectionHud("failed", err?.message || "Erro ao salvar configurações");
        }
        if (footerStatus) footerStatus.textContent = "Erro ao salvar configurações";
        if (footerDot) footerDot.classList.add("is-error");
      } finally {
        settingsSaveBtn.disabled = false;
      }
    });
  }

  for (const selector of ["#onboard-aistudio-btn", "#settings-aistudio-link"]) {
    const linkEl = document.querySelector<HTMLAnchorElement>(selector);
    linkEl?.addEventListener("click", (event) => {
      const targetUrl = (linkEl.getAttribute("href") || linkEl.href || "").trim();
      if (!targetUrl.startsWith("https://aistudio.google.com")) return;
      event.preventDefault();
      void openExternalUrlInBrowser(targetUrl);
    });
  }

  function renderDoctorReport(report: {
    summary?: {
      overall_status?: string;
      primary_cause?: string;
      critical?: number;
      warning?: number;
      ok?: number;
      counts?: { ok?: number; warning?: number; critical?: number };
    };
    checks?: Array<{
      id?: string;
      title?: string;
      status?: string;
      detail?: string;
      summary?: string;
      recommended_action?: string;
      panel_tab?: string;
      panel_highlight?: string;
    }>;
    markdown_prompt?: string;
    markdown?: string;
  }) {
    const status = String(report.summary?.overall_status || "ok").toLowerCase();
    const critCount = report.summary?.critical ?? report.summary?.counts?.critical ?? 0;
    const warnCount = report.summary?.warning ?? report.summary?.counts?.warning ?? 0;
    const okCount = report.summary?.ok ?? report.summary?.counts?.ok ?? 0;
    if (doctorBadge) {
      doctorBadge.className = "elo-doctor-badge";
      if (status === "critical" || critCount > 0) {
        doctorBadge.classList.add("is-critical");
        doctorBadge.textContent = `${critCount} Crítico(s)`;
      } else if (status === "warning" || warnCount > 0) {
        doctorBadge.classList.add("is-warning");
        doctorBadge.textContent = `${warnCount} Aviso(s)`;
      } else {
        doctorBadge.classList.add("is-ok");
        doctorBadge.textContent = "Ambiente OK";
      }
    }

    if (doctorChecksEl) {
      doctorChecksEl.replaceChildren();
      const summaryBar = document.createElement("div");
      summaryBar.className = `elo-doctor-summary-bar is-${status}`;
      const causeEl = document.createElement("span");
      causeEl.className = "elo-doctor-summary-cause";
      causeEl.textContent = report.summary?.primary_cause || "Clique em um card para abrir a seção correspondente";
      summaryBar.innerHTML = `
        <span class="elo-doctor-summary-pill is-ok">✅ ${okCount} OK</span>
        <span class="elo-doctor-summary-pill is-warning">⚠️ ${warnCount} Aviso(s)</span>
        <span class="elo-doctor-summary-pill is-critical">⛔ ${critCount} Crítico(s)</span>
      `;
      summaryBar.appendChild(causeEl);
      doctorChecksEl.appendChild(summaryBar);

      const categorize = (id: string): string => {
        if (id.includes("key") || id.includes("api") || id.includes("dns") || id.includes("net")) return "REDE & API";
        if (id.includes("ram") || id.includes("disk") || id.includes("cpu") || id.includes("gpu")) return "HARDWARE";
        if (id.includes("audio") || id.includes("mic") || id.includes("voice")) return "ÁUDIO & VOZ";
        if (id.includes("perm") || id.includes("dir") || id.includes("data")) return "SISTEMA";
        return "MOTOR NEURAL";
      };

      for (const item of report.checks || []) {
        const card = document.createElement("button");
        card.type = "button";
        card.className = `elo-doctor-check-item is-${item.status || "ok"}`;
        const catPill = document.createElement("small");
        catPill.className = "elo-doctor-check-cat";
        catPill.textContent = categorize(String(item.id || ""));
        const title = document.createElement("strong");
        const icon = item.status === "critical" ? "[CRÍTICO]" : item.status === "warning" ? "[ATENÇÃO]" : "[OK]";
        title.textContent = `${icon} ${item.title || item.id || ""}`;
        const detail = document.createElement("span");
        detail.textContent = item.detail || item.summary || "";
        card.appendChild(catPill);
        card.appendChild(title);
        card.appendChild(detail);
        card.addEventListener("click", () => {
          if (item.panel_tab) activateTab(item.panel_tab);
          if (item.panel_highlight) highlightSection(item.panel_highlight);
        });
        doctorChecksEl.appendChild(card);
      }
    }

    lastDoctorMarkdown = String(report.markdown_prompt || report.markdown || "");
    if (doctorMarkdownEl) {
      doctorMarkdownEl.value = lastDoctorMarkdown;
      doctorMarkdownEl.hidden = !lastDoctorMarkdown;
    }
    if (doctorCopyBtn) doctorCopyBtn.disabled = !lastDoctorMarkdown;
    if (doctorDownloadBtn) doctorDownloadBtn.disabled = !lastDoctorMarkdown;
  }

  window.addEventListener("elo:doctor-report", (event) => {
    const detail = (event as CustomEvent).detail;
    if (detail && typeof detail === "object") {
      renderDoctorReport(detail);
    }
  });
  const cachedDoctorReport = (window as unknown as { __eloLatestDoctorReport?: unknown }).__eloLatestDoctorReport;
  if (cachedDoctorReport && typeof cachedDoctorReport === "object") {
    renderDoctorReport(cachedDoctorReport as Parameters<typeof renderDoctorReport>[0]);
  }

  if (doctorRunBtn) {
    doctorRunBtn.addEventListener("click", async () => {
      const prevText = doctorRunBtn.textContent || "Executar Diagnóstico (Doctor)";
      doctorRunBtn.disabled = true;
      doctorRunBtn.textContent = "Analisando ambiente...";
      if (doctorBadge) {
        doctorBadge.className = "elo-doctor-badge";
        doctorBadge.textContent = "Analisando...";
      }
      try {
        const perfInfo = (window as unknown as { __eloOrb?: { getPerformanceInfo?: () => unknown } }).__eloOrb?.getPerformanceInfo?.();
        const resp = await fetch("/api/doctor/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            include_network: true,
            ...(perfInfo && typeof perfInfo === "object" ? { graphics_profile: perfInfo } : {}),
          }),
        });
        const parsed = await parseJsonSafe(resp);
        if (!parsed.ok || !parsed.data) {
          throw new Error(parsed.data?.error || `HTTP ${parsed.status}`);
        }
        renderDoctorReport(parsed.data);
      } catch (err: any) {
        if (doctorBadge) {
          doctorBadge.className = "elo-doctor-badge is-critical";
          doctorBadge.textContent = "Falha no Doctor";
        }
        if (doctorChecksEl) {
          const msg = document.createElement("div");
          msg.className = "elo-doctor-check-item is-critical";
          msg.textContent = err?.message || "Erro ao executar o ULTRON Doctor.";
          doctorChecksEl.replaceChildren(msg);
        }
      } finally {
        doctorRunBtn.disabled = false;
        doctorRunBtn.textContent = prevText;
      }
    });
  }

  if (doctorCopyBtn) {
    doctorCopyBtn.addEventListener("click", async () => {
      if (!lastDoctorMarkdown) return;
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(lastDoctorMarkdown);
        } else if (doctorMarkdownEl) {
          doctorMarkdownEl.select();
          document.execCommand("copy");
        }
        const prev = doctorCopyBtn.textContent || "Copiar Prompt (.md)";
        doctorCopyBtn.textContent = "Prompt copiado!";
        setTimeout(() => {
          doctorCopyBtn.textContent = prev;
        }, 1600);
      } catch {
        // Clipboard unavailable in restricted context
      }
    });
  }

  if (doctorDownloadBtn) {
    doctorDownloadBtn.addEventListener("click", () => {
      if (!lastDoctorMarkdown) return;
      const blob = new Blob([lastDoctorMarkdown], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ultron_doctor_report.md";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    });
  }

  loadConfig()
    .then(() => {
      if (currentConfig && !currentConfig.has_api_key) openSettings();
    })
    .catch(() => {});
}
