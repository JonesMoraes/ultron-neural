/**
 * Voice Assistant UI â€” main entry point.
 *
 * Connects to the Python WebSocket bridge (ws://localhost:8765),
 * receives state updates and drives the Three.js orb accordingly.
 *
 * States: "idle" | "listening" | "thinking" | "speaking"
 */

import { createOrb, type OrbState } from "./orb";
import { detectSpeechHeadGesture } from "./head-motion.ts";
import {personaCommand, personaName, configurePersonaNames, type Persona} from './persona-commands.ts';
import { planDuoTurn, type DuoTarget } from "./duo-conversation";
import "./style.css";
import "./persona-theme.css";
import "./settings.css";
import { initSettings } from "./settings.ts";
import { initFileActionApproval } from "./file-action-approval.ts";
import "./second-brain.js";
import { ultronSocketAddress } from "./ultron-remote-panel.js";
import "./settings-capabilities.js";
import "./settings-background.js";
import "./settings-personalization.js";
import "./settings-integration.js";
import { refreshExternalKeySummaries, testAllLocalProviderKeys } from "./provider-key-bank.js";
import { startupPersona as getStartupPersona } from "./startup-persona.js";
import { installParticleProjections } from './particle-projections.ts';
import { installHolographicWorkspace } from './holographic-workspace.ts';
import { initTabAutofit } from './tab-autofit.ts';
import {
  installActionEffectsLayer,
  type ActionEffectsPreferences,
  type FileActionEffectPayload,
} from './action-effects.ts';
import { buildChatApiPayload, getAttachmentIcon, interpretChatApiResponse, renderChatMarkdown, shouldCollapseChatReply } from './chat-format.ts';
import { createAudioCaptureGuard, type AudioCaptureGuard } from './audio-capture-guard.ts';
import {
  showHolographicPlanetaryMap,
  closeHolographicPlanetaryMap,
  adjustPlanetaryMapZoom,
  type PlanetaryMapHudData,
} from './planetary-map-hud.ts';

// â”€â”€ Config â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
const WS_URL = ultronSocketAddress("events", "ws_port", 18765);
const LIVE_WS_URL = ultronSocketAddress("live", "live_port", 18766);
const RECONNECT_INTERVAL_MS = 2_000;

// â”€â”€ DOM refs â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
const canvas = document.getElementById("orb-canvas") as HTMLCanvasElement;
const statusEl = document.getElementById("status-text") as HTMLDivElement;
const errorEl = document.getElementById("error-text") as HTMLDivElement;
const badgeEl = document.getElementById("connection-badge") as HTMLDivElement;
const badgeLabelEl = document.getElementById(
  "connection-label"
) as HTMLSpanElement;
const muteButtonEl = document.getElementById("mute-button") as HTMLButtonElement;
const micModeButtonEl = document.getElementById("mic-mode-button") as HTMLButtonElement | null;
const micModeLabelEl = document.getElementById("mic-mode-label") as HTMLSpanElement | null;
const personaToggleButtonEl = document.getElementById("persona-toggle-button") as HTMLButtonElement | null;
const topbarMoreEl = document.querySelector<HTMLDetailsElement>("#topbar-more");
const topbarMoreSummaryEl = topbarMoreEl?.querySelector("summary");
const duoCallButtonEl = document.getElementById("duo-call-button") as HTMLButtonElement | null;
const duoCallPanelEl = document.getElementById("duo-call-panel") as HTMLElement | null;
const duoCallStatusEl = document.getElementById("duo-call-status") as HTMLParagraphElement | null;
const duoCallCloseEl = document.getElementById("duo-call-close") as HTMLButtonElement | null;
const chatFormEl = document.getElementById("chat-form") as HTMLFormElement;
const chatInputEl = document.getElementById("chat-input") as HTMLInputElement;
const voiceButtonEl = document.getElementById("voice-button") as HTMLButtonElement;
const sendButtonEl = document.getElementById("send-button") as HTMLButtonElement;
const chatPanelEl = document.getElementById("chat-panel") as HTMLElement;
const chatToggleEl = document.getElementById("chat-toggle") as HTMLButtonElement;
const conversationLogEl = document.getElementById(
  "conversation-log"
) as HTMLDivElement;
const hudSearchContainer = document.getElementById(
  "hud-search-container"
) as HTMLDivElement;
const hudClockContainer = document.getElementById(
  "hud-clock-container"
) as HTMLDivElement;
const hudFileActionContainer = document.getElementById(
  "hud-file-action-container"
) as HTMLDivElement;
const hudSportsContainer = document.getElementById(
  "hud-sports-container"
) as HTMLDivElement;
const hudMediaContainer = document.getElementById(
  "hud-media-container"
) as HTMLDivElement;
const hudBlackboardContainer = document.getElementById(
  "hud-blackboard-container"
) as HTMLDivElement;
const hudWordContainer = document.getElementById(
  "hud-word-container"
) as HTMLDivElement;
const hudCelestialContainer = document.getElementById(
  "hud-celestial-container"
) as HTMLDivElement;
const hudMusicContainer = document.getElementById(
  "hud-music-container"
) as HTMLDivElement | null;
const musicAudioEl = document.getElementById(
  "elo-music-player"
) as HTMLAudioElement | null;
const visionButtonEl = document.getElementById(
  "vision-button"
) as HTMLButtonElement;
const visionIndicatorEl = document.getElementById(
  "vision-indicator"
) as HTMLDivElement;
const visionStopBtnEl = document.getElementById(
  "vision-stop-btn"
) as HTMLButtonElement;

let isFaceActive = false;

// ── Câmera Óptica & Diário Neural DOM Elements ────────────────────────────
const cameraButtonEl = document.getElementById(
  "camera-button"
) as HTMLButtonElement | null;
const cameraPipContainerEl = document.getElementById(
  "camera-pip-container"
) as HTMLDivElement | null;
const cameraPipVideoEl = document.getElementById(
  "camera-pip-video"
) as HTMLVideoElement | null;
const cameraPipCloseEl = document.getElementById(
  "camera-pip-close"
) as HTMLButtonElement | null;

const attachButtonEl = document.getElementById("attach-button") as HTMLButtonElement | null;
const attachFileInputEl = document.getElementById("attach-file-input") as HTMLInputElement | null;
const chatAttachmentPreviewEl = document.getElementById("chat-attachment-preview") as HTMLDivElement | null;

interface ChatAttachment {
  name: string;
  type: string;
  size: number;
  data: string;
}

let currentAttachment: ChatAttachment | null = null;
let duoCallActive = false;

function clearAttachment(): void {
  currentAttachment = null;
  if (attachFileInputEl) attachFileInputEl.value = "";
  if (attachButtonEl) attachButtonEl.classList.remove("has-file");
  if (chatInputEl) chatInputEl.placeholder = duoCallActive
    ? "Digite ou fale na sala…"
    : `Digite ou fale com ${personaName(activePersona)}...`;
  if (chatAttachmentPreviewEl) {
    chatAttachmentPreviewEl.innerHTML = "";
    chatAttachmentPreviewEl.classList.add("is-hidden");
  }
}

function renderAttachmentPreview(att: ChatAttachment): void {
  if (!chatAttachmentPreviewEl) return;
  chatAttachmentPreviewEl.innerHTML = "";
  chatAttachmentPreviewEl.classList.remove("is-hidden");

  const isImg = att.type.startsWith("image/") || /\.(png|jpg|jpeg|webp|gif)$/i.test(att.name);
  if (isImg && att.data) {
    const img = document.createElement("img");
    img.className = "chat-attachment-preview-thumb";
    img.src = att.data;
    img.alt = att.name;
    chatAttachmentPreviewEl.appendChild(img);
  } else {
    const icon = document.createElement("span");
    icon.className = "chat-attachment-preview-icon";
    icon.textContent = getAttachmentIcon(att.name);
    chatAttachmentPreviewEl.appendChild(icon);
  }

  const nameEl = document.createElement("span");
  nameEl.className = "chat-attachment-preview-name";
  nameEl.textContent = att.name;
  chatAttachmentPreviewEl.appendChild(nameEl);

  const sizeEl = document.createElement("span");
  sizeEl.className = "chat-attachment-preview-size";
  const kb = (att.size / 1024).toFixed(1);
  sizeEl.textContent = `${kb} KB`;
  chatAttachmentPreviewEl.appendChild(sizeEl);

  const sendBtn = document.createElement("button");
  sendBtn.className = "chat-attachment-preview-send";
  sendBtn.type = "button";
  sendBtn.title = "Enviar este arquivo agora";
  sendBtn.textContent = "Enviar ➔";
  sendBtn.style.cssText = "margin-left: 8px; padding: 4px 10px; background: linear-gradient(135deg, #b22222, #7f1d1d); color: #000; font-weight: 700; border: none; border-radius: 6px; font-size: 0.78rem; cursor: pointer; white-space: nowrap; flex-shrink: 0; transition: transform 0.15s;";
  sendBtn.onclick = (e) => {
    e.stopPropagation();
    void sendChatMessage(chatInputEl.value);
  };
  chatAttachmentPreviewEl.appendChild(sendBtn);

  const removeBtn = document.createElement("button");
  removeBtn.className = "chat-attachment-preview-remove";
  removeBtn.type = "button";
  removeBtn.title = "Remover anexo";
  removeBtn.textContent = "✕";
  removeBtn.onclick = (e) => {
    e.stopPropagation();
    clearAttachment();
  };
  chatAttachmentPreviewEl.appendChild(removeBtn);
}

function setAttachment(file: File): void {
  if (file.size > 20 * 1024 * 1024) {
    showError("Arquivo muito grande. O limite máximo é de 20 MB.");
    return;
  }
  const reader = new FileReader();
  reader.onerror = () => {
    showError("Falha ao ler o arquivo selecionado.");
  };
  reader.onload = () => {
    const dataUrl = reader.result as string;
    currentAttachment = {
      name: file.name,
      type: file.type || "application/octet-stream",
      size: file.size,
      data: dataUrl,
    };
    if (attachButtonEl) attachButtonEl.classList.add("has-file");
    renderAttachmentPreview(currentAttachment);
    if (chatInputEl) {
      chatInputEl.placeholder = liveActive
        ? "Arquivo pronto! Clique em Enviar ➔ ou fale comigo..."
        : "Comente sobre o arquivo ou aperte Enter para enviar...";
      if (!liveActive) chatInputEl.focus();
    }
  };
  reader.readAsDataURL(file);
}

const diaryButtonEl = document.getElementById(
  "diary-button"
) as HTMLButtonElement | null;
const diaryBadgeCountEl = document.getElementById(
  "diary-badge-count"
) as HTMLSpanElement | null;
const diaryDrawerEl = document.getElementById(
  "diary-drawer"
) as HTMLDivElement | null;
const diaryDrawerOverlayEl = document.getElementById(
  "diary-drawer-overlay"
) as HTMLDivElement | null;
const diaryCloseBtnEl = document.getElementById(
  "diary-close-btn"
) as HTMLButtonElement | null;
const diaryFolderBtnEl = document.getElementById(
  "diary-folder-btn"
) as HTMLButtonElement | null;
const diaryRefreshBtnEl = document.getElementById(
  "diary-refresh-btn"
) as HTMLButtonElement | null;
const diarySearchInputEl = document.getElementById(
  "diary-search-input"
) as HTMLInputElement | null;
const diaryFilterChipsEl = document.getElementById(
  "diary-filter-chips"
) as HTMLDivElement | null;
const diaryListPaneEl = document.getElementById(
  "diary-list-pane"
) as HTMLDivElement | null;
const diaryViewPaneEl = document.getElementById(
  "diary-view-pane"
) as HTMLDivElement | null;
const diaryBackBtnEl = document.getElementById(
  "diary-back-btn"
) as HTMLButtonElement | null;
const diaryViewMetaEl = document.getElementById(
  "diary-view-meta"
) as HTMLDivElement | null;
const diaryViewBodyEl = document.getElementById(
  "diary-view-body"
) as HTMLElement | null;

// ── Agenda Interna (Lembranças & Calendário) DOM Refs ─────────────────────
const agendaButtonEl = document.getElementById("agenda-button") as HTMLButtonElement | null;
const agendaBadgeCountEl = document.getElementById("agenda-badge-count") as HTMLSpanElement | null;
const agendaDrawerEl = document.getElementById("agenda-drawer") as HTMLDivElement | null;
const agendaDrawerOverlayEl = document.getElementById("agenda-drawer-overlay") as HTMLDivElement | null;
const agendaCloseBtnEl = document.getElementById("agenda-close-btn") as HTMLButtonElement | null;
const agendaRefreshBtnEl = document.getElementById("agenda-refresh-btn") as HTMLButtonElement | null;
const agendaTabsEl = document.getElementById("agenda-tabs") as HTMLDivElement | null;
const agendaTabPillEl = document.getElementById("agenda-tab-pill") as HTMLDivElement | null;
const agendaPaneCalendarEl = document.getElementById("agenda-pane-calendar") as HTMLDivElement | null;
const agendaPaneTasksEl = document.getElementById("agenda-pane-tasks") as HTMLDivElement | null;
const agendaPaneListsEl = document.getElementById("agenda-pane-lists") as HTMLDivElement | null;
const agendaCalPrevEl = document.getElementById("agenda-cal-prev") as HTMLButtonElement | null;
const agendaCalNextEl = document.getElementById("agenda-cal-next") as HTMLButtonElement | null;
const agendaCalMonthLabelEl = document.getElementById("agenda-cal-month-label") as HTMLElement | null;
const agendaCalTodayEl = document.getElementById("agenda-cal-today") as HTMLButtonElement | null;
const agendaCalClearFilterEl = document.getElementById("agenda-cal-clear-filter") as HTMLButtonElement | null;
const agendaCalGridEl = document.getElementById("agenda-calendar-grid") as HTMLDivElement | null;
const agendaReminderFormEl = document.getElementById("agenda-reminder-form") as HTMLFormElement | null;
const agendaRemTitleEl = document.getElementById("agenda-rem-title") as HTMLInputElement | null;
const agendaRemThemeEl = document.getElementById("agenda-rem-theme") as HTMLInputElement | null;
const agendaRemDateEl = document.getElementById("agenda-rem-date") as HTMLInputElement | null;
const agendaRemTimeEl = document.getElementById("agenda-rem-time") as HTMLInputElement | null;
const agendaRemindersListEl = document.getElementById("agenda-reminders-list") as HTMLDivElement | null;
const agendaTaskFormEl = document.getElementById("agenda-task-form") as HTMLFormElement | null;
const agendaTaskTitleEl = document.getElementById("agenda-task-title") as HTMLInputElement | null;
const agendaTaskPriorityEl = document.getElementById("agenda-task-priority") as HTMLSelectElement | null;
const agendaTaskDueEl = document.getElementById("agenda-task-due") as HTMLInputElement | null;
const agendaTasksListEl = document.getElementById("agenda-tasks-list") as HTMLDivElement | null;
const agendaListFormEl = document.getElementById("agenda-list-form") as HTMLFormElement | null;
const agendaListNameEl = document.getElementById("agenda-list-name") as HTMLInputElement | null;
const agendaListInitialItemsEl = document.getElementById("agenda-list-initial-items") as HTMLInputElement | null;
const agendaListsContainerEl = document.getElementById("agenda-lists-container") as HTMLDivElement | null;
const hudAgendaContainerEl = document.getElementById("hud-agenda-container") as HTMLDivElement | null;

// ── Holographic Web Search HUD ─────────────────────────────────────────────
interface WebSearchResultItem {
  title?: string;
  link?: string;
  snippet?: string;
  domain?: string;
}

function clearHudTimeoutPair(
  mainTimer: ReturnType<typeof setTimeout> | null,
  exitTimer: ReturnType<typeof setTimeout> | null,
): void {
  if (mainTimer) clearTimeout(mainTimer);
  if (exitTimer) clearTimeout(exitTimer);
}

function clearAllHuds(): void;
function clearAllHuds(options?: { preserveCelestial?: boolean }): void;
function clearAllHuds(options?: { preserveCelestial?: boolean }): void {
  if (typeof hudSearchTimer !== "undefined") {
    if (hudSearchTimer) clearTimeout(hudSearchTimer);
    hudSearchTimer = null;
  }
  if (typeof hudSearchExitTimer !== "undefined") {
    if (hudSearchExitTimer) clearTimeout(hudSearchExitTimer);
    hudSearchExitTimer = null;
  }
  if (hudSearchContainer) {
    const searchHost = hudSearchContainer as unknown as { __searchAnimTimers?: ReturnType<typeof setTimeout>[] };
    if (Array.isArray(searchHost.__searchAnimTimers)) {
      searchHost.__searchAnimTimers.forEach((id) => clearTimeout(id));
      searchHost.__searchAnimTimers = [];
    }
    hudSearchContainer.innerHTML = "";
  }
  if (typeof hudClockTimer !== "undefined") {
    if (hudClockTimer) clearTimeout(hudClockTimer);
    hudClockTimer = null;
  }
  if (typeof hudClockExitTimer !== "undefined") {
    if (hudClockExitTimer) clearTimeout(hudClockExitTimer);
    hudClockExitTimer = null;
  }
  if (hudClockContainer) hudClockContainer.innerHTML = "";
  if (typeof hudFileActionTimer !== "undefined") {
    if (hudFileActionTimer) clearTimeout(hudFileActionTimer);
    hudFileActionTimer = null;
  }
  if (typeof hudFileActionExitTimer !== "undefined") {
    if (hudFileActionExitTimer) clearTimeout(hudFileActionExitTimer);
    hudFileActionExitTimer = null;
  }
  if (hudFileActionContainer) hudFileActionContainer.innerHTML = "";
  if (typeof hudSportsTimer !== "undefined") {
    if (hudSportsTimer) clearTimeout(hudSportsTimer);
    hudSportsTimer = null;
  }
  if (typeof hudSportsExitTimer !== "undefined") {
    if (hudSportsExitTimer) clearTimeout(hudSportsExitTimer);
    hudSportsExitTimer = null;
  }
  if (hudSportsContainer) hudSportsContainer.innerHTML = "";
  if (hudMediaTimer) clearTimeout(hudMediaTimer);
  hudMediaTimer = null;
  if (hudMediaExitTimer) clearTimeout(hudMediaExitTimer);
  hudMediaExitTimer = null;
  if (typeof telemetryScanRevealTimer !== "undefined" && telemetryScanRevealTimer) {
    clearTimeout(telemetryScanRevealTimer);
    telemetryScanRevealTimer = null;
  }
  if (typeof telemetryScanLockTimer !== "undefined" && telemetryScanLockTimer) {
    clearTimeout(telemetryScanLockTimer);
    telemetryScanLockTimer = null;
  }
  if (typeof telemetryScannerActive !== "undefined") {
    telemetryScannerActive = false;
    telemetryScanStartedAt = 0;
  }
  if (hudMediaContainer) {
    hudMediaContainer.innerHTML = "";
    hudMediaContainer.classList.remove("is-large-view", "is-multi-news");
  }
  if (typeof hudBlackboardTimer !== "undefined") {
    if (hudBlackboardTimer) clearTimeout(hudBlackboardTimer);
    hudBlackboardTimer = null;
  }
  if (typeof hudBlackboardExitTimer !== "undefined") {
    if (hudBlackboardExitTimer) clearTimeout(hudBlackboardExitTimer);
    hudBlackboardExitTimer = null;
  }
  if (hudBlackboardContainer) hudBlackboardContainer.innerHTML = "";
  if (typeof hudWordTimer !== "undefined") {
    if (hudWordTimer) clearTimeout(hudWordTimer);
    hudWordTimer = null;
  }
  if (typeof hudWordExitTimer !== "undefined") {
    if (hudWordExitTimer) clearTimeout(hudWordExitTimer);
    hudWordExitTimer = null;
  }
  if (hudWordContainer) hudWordContainer.innerHTML = "";
  if (typeof hudSongTimer !== "undefined") {
    if (hudSongTimer) clearTimeout(hudSongTimer);
    hudSongTimer = null;
  }
  if (typeof hudSongExitTimer !== "undefined") {
    if (hudSongExitTimer) clearTimeout(hudSongExitTimer);
    hudSongExitTimer = null;
  }
  if (!options?.preserveCelestial) {
    if (typeof hudCelestialTimer !== "undefined") {
      if (hudCelestialTimer) clearTimeout(hudCelestialTimer);
      hudCelestialTimer = null;
    }
    if (typeof hudCelestialExitTimer !== "undefined") {
      if (hudCelestialExitTimer) clearTimeout(hudCelestialExitTimer);
      hudCelestialExitTimer = null;
    }
    if (typeof hudCelestialContainer !== "undefined" && hudCelestialContainer) {
      hudCelestialContainer.innerHTML = "";
    }
  }
  [
    hudSearchContainer,
    hudClockContainer,
    hudFileActionContainer,
    hudSportsContainer,
    hudMediaContainer,
    hudBlackboardContainer,
    hudWordContainer,
    !options?.preserveCelestial && typeof hudCelestialContainer !== "undefined" ? hudCelestialContainer : null,
  ].forEach((c) => {
    const host = c as unknown as { __hudExitTimer?: ReturnType<typeof setTimeout> | null } | null;
    if (host && host.__hudExitTimer) {
      clearTimeout(host.__hudExitTimer);
      host.__hudExitTimer = null;
    }
  });
  if (!options?.preserveCelestial && typeof orb !== "undefined" && orb && typeof orb.setPlanetMorph === "function") {
    orb.setPlanetMorph(null);
  }
}

// ── HUD Event Deduplication Guard ──────────────────────────────────────────
const _recentHudEvents = new Map<string, number>();

function isDuplicateHudEvent(type?: string, customKey?: string): boolean {
  const key = customKey || type;
  if (!key) return false;
  const now = performance.now();
  const lastTime = _recentHudEvents.get(key);
  const windowMs = key.startsWith("music_hud:") ? 380 : 700;
  if (lastTime !== undefined && now - lastTime < windowMs) {
    return true;
  }
  _recentHudEvents.set(key, now);
  if (_recentHudEvents.size > 40) {
    for (const [k, t] of _recentHudEvents.entries()) {
      if (now - t > 2000) _recentHudEvents.delete(k);
    }
  }
  return false;
}

function getHudEventDedupKey(data: Record<string, unknown>): string | undefined {
  const type = typeof data.type === "string" ? data.type : undefined;
  if (type === "close_visual_hud") {
    return `close_visual_hud:${String(data.target || "all")}`;
  }
  if (type === "open_settings_panel") {
    const tab = String(data.tab || "");
    const hl = String(data.highlight || "");
    const reason = String(data.reason || "");
    const openFlag = data.open === false ? "close" : "open";
    const saveFlag = data.save_changes ? "save" : "nosave";
    return `open_settings_panel:${openFlag}:${saveFlag}:${tab}:${hl}:${reason}`;
  }
  if (type === "news_hud") {
    const query = String(data.query || "");
    const title = String(data.title || "");
    const count = Array.isArray(data.articles) ? data.articles.length : 1;
    return `news_hud:${query}:${title}:${count}`;
  }
  if (type !== "music_hud") return type;
  const action = String(data.action || "");
  const track = data.track as { path?: string; filename?: string } | undefined;
  const trackId = track?.path || track?.filename || "";
  const vol = data.volume ?? data.percent ?? "";
  return `music_hud:${action}:${trackId}:${vol}`;
}

// ── Sound Effects Manager (Efeitos Sonoros Customizados de usuário) ───
const SOUND_FACE_MORPH = "/sounds/morph_face_custom.mp3";
const SOUND_RESET_ORB = "/sounds/morph_reset_custom.mp3";

const SFX_MORPH = [
  SOUND_FACE_MORPH,
  SOUND_RESET_ORB,
];

const SFX_EXECUTION = [
  "/sounds/exec_affirmation.mp3",
  "/sounds/exec_confirm.mp3",
  "/sounds/exec_click.mp3",
];

const SFX_HUD = [
  "/sounds/hud_load.mp3",
  "/sounds/hud_hint.mp3",
];

const _preloadedAudio: Record<string, HTMLAudioElement> = {};
[...SFX_MORPH, ...SFX_EXECUTION, ...SFX_HUD].forEach((src) => {
  try {
    const a = new Audio();
    a.src = src;
    a.preload = "auto";
    _preloadedAudio[src] = a;
  } catch {}
});

let lastPlayedSfx: Record<string, string> = {};
let lastPlayTimestamp: Record<string, number> = {};
let isMutedGlobally = false;
let currentActiveMorphAudio: HTMLAudioElement | null = null;
let eloAudioCtx: AudioContext | null = null;

function getAudioCtx(): AudioContext | null {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!eloAudioCtx) {
      eloAudioCtx = new AudioCtx();
    }
    if (eloAudioCtx.state === "suspended") {
      void eloAudioCtx.resume();
    }
    return eloAudioCtx;
  } catch {
    return null;
  }
}

/**
 * Toca o efeito sonoro de Revelação do Rosto (Mostrar o rosto.m4a -> morph_face_custom.mp3)
 */
function playFaceMorphSound(volume = 0.90): void {
  if (isMutedGlobally) return;
  try {
    if (currentActiveMorphAudio) {
      try {
        currentActiveMorphAudio.pause();
        currentActiveMorphAudio.currentTime = 0;
      } catch {}
    }
    const audio = new Audio(SOUND_FACE_MORPH);
    audio.volume = Math.max(0.1, Math.min(1.0, volume));
    currentActiveMorphAudio = audio;
    const playPromise = audio.play();
    if (playPromise !== undefined) {
      playPromise.catch(() => {
        const fallback = new Audio("/sounds/morph_face_custom.m4a");
        fallback.volume = audio.volume;
        currentActiveMorphAudio = fallback;
        void fallback.play().catch(() => {});
      });
    }
  } catch {}
}

/**
 * Toca o efeito sonoro de Voltar ao Normal (Volta ao normal.m4a -> morph_reset_custom.mp3)
 */
function playResetOrbSound(volume = 0.90): void {
  if (isMutedGlobally) return;
  try {
    if (currentActiveMorphAudio) {
      try {
        currentActiveMorphAudio.pause();
        currentActiveMorphAudio.currentTime = 0;
      } catch {}
    }
    const audio = new Audio(SOUND_RESET_ORB);
    audio.volume = Math.max(0.1, Math.min(1.0, volume));
    currentActiveMorphAudio = audio;
    const playPromise = audio.play();
    if (playPromise !== undefined) {
      playPromise.catch(() => {
        const fallback = new Audio("/sounds/morph_reset_custom.m4a");
        fallback.volume = audio.volume;
        currentActiveMorphAudio = fallback;
        void fallback.play().catch(() => {});
      });
    }
  } catch {}
}

(window as unknown as { 
  playFaceMorphSound: typeof playFaceMorphSound;
  playResetOrbSound: typeof playResetOrbSound;
  playCyberMorphSound: typeof playFaceMorphSound;
  playCyberDemorphSound: typeof playResetOrbSound;
  playDarkCyberMorphSound: typeof playFaceMorphSound;
  testCyberSound: (type?: string) => void;
}).playFaceMorphSound = playFaceMorphSound;
(window as unknown as { playResetOrbSound: typeof playResetOrbSound }).playResetOrbSound = playResetOrbSound;
(window as unknown as { playCyberMorphSound: typeof playFaceMorphSound }).playCyberMorphSound = playFaceMorphSound;
(window as unknown as { playCyberDemorphSound: typeof playResetOrbSound }).playCyberDemorphSound = playResetOrbSound;
(window as unknown as { playDarkCyberMorphSound: typeof playFaceMorphSound }).playDarkCyberMorphSound = playFaceMorphSound;
(window as unknown as { testCyberSound: (type?: string) => void }).testCyberSound = (type?: string) => {
  if (type === "reset" || type === "normal") playResetOrbSound(0.95);
  else playFaceMorphSound(0.95);
};

function playSound(category: "morph" | "execution" | "hud", volume = 0.38): void {
  if (isMutedGlobally) return;
  try {
    const now = performance.now();
    const lastTime = lastPlayTimestamp[category] || 0;
    const minInterval = category === "execution" ? 450 : 350;
    if (now - lastTime < minInterval) return;
    lastPlayTimestamp[category] = now;

    if (category === "morph") {
      playFaceMorphSound(volume * 1.5);
      return;
    }

    let pool: string[];
    if (category === "execution") pool = SFX_EXECUTION;
    else pool = SFX_HUD;

    const last = lastPlayedSfx[category];
    const available = pool.filter((s) => s !== last);
    const chosen = available.length > 0 
      ? available[Math.floor(Math.random() * available.length)] 
      : pool[Math.floor(Math.random() * pool.length)];
    lastPlayedSfx[category] = chosen;

    const audio = _preloadedAudio[chosen] || new Audio(chosen);
    audio.currentTime = 0;
    audio.volume = Math.max(0.05, Math.min(1.0, volume));
    void audio.play().catch(() => {});
  } catch {}
}

(window as unknown as { playSound: typeof playSound }).playSound = playSound;

function playEloUiSound(mode: "open" | "close" = "open"): void {
  if (isMutedGlobally) return;
  try {
    const ctx = getAudioCtx();
    if (!ctx) return;
    const now = ctx.currentTime;

    const masterGain = ctx.createGain();
    masterGain.gain.setValueAtTime(0.24, now);
    masterGain.connect(ctx.destination);
    setTimeout(() => {
      try {
        masterGain.disconnect();
      } catch {}
    }, 200);

    if (mode === "open") {
      // ULTRON HUD expansion sound:
      // High-tech arpeggiated electronic pulse (1400Hz -> 2800Hz, then 2400Hz -> 4200Hz with crisp decay)
      const osc1 = ctx.createOscillator();
      const gain1 = ctx.createGain();
      osc1.type = "sine";
      osc1.frequency.setValueAtTime(1400, now);
      osc1.frequency.exponentialRampToValueAtTime(2800, now + 0.06);
      gain1.gain.setValueAtTime(0.35, now);
      gain1.gain.exponentialRampToValueAtTime(0.001, now + 0.07);

      const osc2 = ctx.createOscillator();
      const gain2 = ctx.createGain();
      osc2.type = "triangle";
      osc2.frequency.setValueAtTime(2200, now + 0.035);
      osc2.frequency.exponentialRampToValueAtTime(4400, now + 0.11);
      gain2.gain.setValueAtTime(0.001, now);
      gain2.gain.setValueAtTime(0.3, now + 0.035);
      gain2.gain.exponentialRampToValueAtTime(0.001, now + 0.13);

      const clickOsc = ctx.createOscillator();
      const clickGain = ctx.createGain();
      clickOsc.type = "sine";
      clickOsc.frequency.setValueAtTime(900, now);
      clickOsc.frequency.exponentialRampToValueAtTime(200, now + 0.025);
      clickGain.gain.setValueAtTime(0.25, now);
      clickGain.gain.exponentialRampToValueAtTime(0.001, now + 0.025);

      osc1.connect(gain1);
      gain1.connect(masterGain);
      osc2.connect(gain2);
      gain2.connect(masterGain);
      clickOsc.connect(clickGain);
      clickGain.connect(masterGain);

      osc1.start(now);
      osc1.stop(now + 0.08);
      osc2.start(now + 0.035);
      osc2.stop(now + 0.14);
      clickOsc.start(now);
      clickOsc.stop(now + 0.03);
    } else {
      // ULTRON HUD collapse sound:
      // High-tech descending electronic chirp (3400Hz -> 1100Hz)
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(3400, now);
      osc.frequency.exponentialRampToValueAtTime(1100, now + 0.08);
      gain.gain.setValueAtTime(0.3, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09);

      const subOsc = ctx.createOscillator();
      const subGain = ctx.createGain();
      subOsc.type = "triangle";
      subOsc.frequency.setValueAtTime(2000, now + 0.02);
      subOsc.frequency.exponentialRampToValueAtTime(750, now + 0.1);
      subGain.gain.setValueAtTime(0.001, now);
      subGain.gain.setValueAtTime(0.22, now + 0.02);
      subGain.gain.exponentialRampToValueAtTime(0.001, now + 0.11);

      osc.connect(gain);
      gain.connect(masterGain);
      subOsc.connect(subGain);
      subGain.connect(masterGain);

      osc.start(now);
      osc.stop(now + 0.1);
      subOsc.start(now + 0.02);
      subOsc.stop(now + 0.12);
    }
  } catch {}
}
(window as unknown as { playEloUiSound: typeof playEloUiSound }).playEloUiSound = playEloUiSound;

function playAgendaNotificationChime(mode: "upcoming" | "due" = "due"): void {
  try {
    const ctx = getAudioCtx();
    if (!ctx) return;
    if (ctx.state === "suspended") {
      void ctx.resume().catch(() => {});
    }
    const now = ctx.currentTime;
    const masterGain = ctx.createGain();
    masterGain.gain.setValueAtTime(0.28, now);
    masterGain.connect(ctx.destination);
    setTimeout(() => {
      try { masterGain.disconnect(); } catch {}
    }, 1500);

    // Som harmônico cristalino de notificação para compromissos da agenda
    const notes = mode === "upcoming"
      ? [
          { freq: 880, offset: 0.0, dur: 0.24 },      // Lá5
          { freq: 1108.73, offset: 0.11, dur: 0.34 }, // Dó#6
          { freq: 1318.51, offset: 0.23, dur: 0.56 }, // Mi6
        ]
      : [
          { freq: 1046.5, offset: 0.0, dur: 0.22 },   // Dó6
          { freq: 1318.51, offset: 0.1, dur: 0.28 },  // Mi6
          { freq: 1567.98, offset: 0.21, dur: 0.45 }, // Sol6
          { freq: 1567.98, offset: 0.48, dur: 0.55 }, // Eco suave Sol6
        ];

    for (const note of notes) {
      const t0 = now + note.offset;
      const osc = ctx.createOscillator();
      const overtone = ctx.createOscillator();
      const gain = ctx.createGain();
      const overGain = ctx.createGain();

      osc.type = "sine";
      osc.frequency.setValueAtTime(note.freq, t0);
      overtone.type = "triangle";
      overtone.frequency.setValueAtTime(note.freq * 2, t0);

      gain.gain.setValueAtTime(0.001, t0);
      gain.gain.linearRampToValueAtTime(0.45, t0 + 0.018);
      gain.gain.exponentialRampToValueAtTime(0.001, t0 + note.dur);

      overGain.gain.setValueAtTime(0.001, t0);
      overGain.gain.linearRampToValueAtTime(0.11, t0 + 0.015);
      overGain.gain.exponentialRampToValueAtTime(0.001, t0 + Math.min(0.22, note.dur));

      osc.connect(gain);
      overtone.connect(overGain);
      gain.connect(masterGain);
      overGain.connect(masterGain);

      osc.start(t0);
      osc.stop(t0 + note.dur + 0.02);
      overtone.start(t0);
      overtone.stop(t0 + note.dur + 0.02);
    }
  } catch {}
}
(window as unknown as { playAgendaNotificationChime: typeof playAgendaNotificationChime }).playAgendaNotificationChime = playAgendaNotificationChime;

let hudSearchTimer: ReturnType<typeof setTimeout> | null = null;
let hudSearchExitTimer: ReturnType<typeof setTimeout> | null = null;

function showHolographicWebSearch(query: string, results: WebSearchResultItem[]): void {
  if (!hudSearchContainer) return;
  clearAllHuds();

  const searchHost = hudSearchContainer as unknown as {
    __searchAnimTimers?: ReturnType<typeof setTimeout>[];
  };
  if (Array.isArray(searchHost.__searchAnimTimers)) {
    searchHost.__searchAnimTimers.forEach((id) => clearTimeout(id));
  }
  const animTimers: ReturnType<typeof setTimeout>[] = [];
  searchHost.__searchAnimTimers = animTimers;
  const scheduleSearchAnim = (fn: () => void, ms: number): void => {
    animTimers.push(setTimeout(fn, ms));
  };

  playSound("morph", 0.26);
  scheduleSearchAnim(() => playSound("hud", 0.35), 160);

  if (hudSearchTimer) {
    clearTimeout(hudSearchTimer);
    hudSearchTimer = null;
  }
  if (hudSearchExitTimer) {
    clearTimeout(hudSearchExitTimer);
    hudSearchExitTimer = null;
  }

  const cleanResults = Array.isArray(results)
    ? results.filter(res => res !== null && typeof res === "object").slice(0, 4) : [];
  const text = (value: unknown, fallback: string): string => typeof value === "string" ? value : fallback;
  const resolveSafeLink = (rawLink: unknown): URL | null => {
    try {
      const candidate = new URL(text(rawLink, ""));
      if (["http:", "https:"].includes(candidate.protocol) && !candidate.username && !candidate.password) {
        return candidate;
      }
    } catch { /* Invalid or unsupported links stay inert. */ }
    return null;
  };
  const resolveDomain = (res: WebSearchResultItem, link: URL | null): string => {
    let domain = text(res.domain, "");
    if (!domain && link) {
      domain = link.hostname.replace(/^www\./, "");
    }
    if (!domain) {
      try { domain = new URL(text(res.link, "")).hostname.replace(/^www\./, ""); } catch {}
    }
    return domain || "web";
  };

  const cleanQuery = text(query, "");
  const isSingleFocus = cleanResults.length === 1;

  // Holographic Scanning Header Banner
  const banner = document.createElement("div");
  banner.className = "hud-search-banner";
  banner.innerHTML = `
    <div class="hud-search-radar-ping">
      <span class="hud-search-banner-dot"></span>
    </div>
    <div class="hud-search-banner-content">
      <span class="hud-search-banner-kicker">${
        isSingleFocus
          ? "MALHA NEURAL • EXTRAÇÃO DE FONTE ESPECÍFICA"
          : "MALHA NEURAL • ABAS CHEGANDO EM FLUXO"
      }</span>
      <div class="hud-search-banner-main">
        <span class="hud-search-banner-label">ESCANEANDO:</span>
        <span class="hud-search-banner-query">"${escapeDiaryText(cleanQuery)}"</span>
      </div>
    </div>
    <div class="hud-search-banner-metrics">
      <span class="hud-search-metrics-sources">${
        isSingleFocus ? "1 FONTE ÚNICA" : `${cleanResults.length} PÁGINAS EM FLUXO`
      }</span>
      <span class="hud-search-metrics-ping">${
        isSingleFocus ? "● FOCO ÚNICO" : "● RESULTADOS RECEBIDOS"
      }</span>
    </div>
  `;
  hudSearchContainer.appendChild(banner);

  let flyViewport: HTMLDivElement | null = null;

  if (isSingleFocus) {
    // Mode 2: Pesquisa Específica / Foco Único (Single Focused Extraction)
    const res = cleanResults[0];
    const title = text(res.title, "Resultado Web");
    const snippet = text(res.snippet, "Conteúdo relevante e dados indexados na internet.");
    const link = resolveSafeLink(res.link);
    const domain = resolveDomain(res, link);

    const stage = document.createElement("div");
    stage.className = "hud-single-lock-stage";

    const reticle = document.createElement("div");
    reticle.className = "hud-single-reticle";
    stage.appendChild(reticle);

    const card = document.createElement("div");
    card.className = "hud-search-card is-single-focus";
    card.innerHTML = `
      <div class="hud-single-scanline"></div>
      <div class="hud-card-header">
        <div class="hud-card-dots">
          <span class="hud-card-dot red"></span>
          <span class="hud-card-dot yellow"></span>
          <span class="hud-card-dot green"></span>
        </div>
        <div class="hud-single-urlbar">
          <span aria-hidden="true">🔒</span>
          <span class="hud-card-domain">${escapeDiaryText(domain)}</span>
        </div>
        <span class="hud-single-badge">FOCO ÚNICO</span>
      </div>
      <div class="hud-card-body">
        <div class="hud-single-spotlight">
          <span class="hud-single-spotlight-label">FONTE PRINCIPAL • EXTRAÇÃO DIRETA</span>
          <span class="hud-single-spotlight-value">${escapeDiaryText(cleanQuery || title)}</span>
        </div>
        <a target="_blank" rel="noopener noreferrer" class="hud-card-title">${escapeDiaryText(title)}</a>
        <p class="hud-card-snippet">${escapeDiaryText(snippet)}</p>
      </div>
      <div class="hud-card-footer">
        <div class="hud-card-footer-status">
          <span class="hud-card-pulse-scanner"></span>
          <span>1 FONTE ESPECÍFICA • RESPOSTA DIRETA</span>
        </div>
        ${
          link
            ? `<a class="hud-single-open-link" target="_blank" rel="noopener noreferrer">Abrir fonte ↗</a>`
            : `<span class="hud-card-latency-tag">FONTE WEB</span>`
        }
      </div>
    `;

    const titleLink = card.querySelector<HTMLAnchorElement>(".hud-card-title")!;
    const footerLink = card.querySelector<HTMLAnchorElement>(".hud-single-open-link");
    if (link) {
      titleLink.href = link.href;
      if (footerLink) footerLink.href = link.href;
    } else {
      titleLink.setAttribute("aria-disabled", "true");
    }

    scheduleSearchAnim(() => playSound("hud", 0.22), 280);
    stage.appendChild(card);
    hudSearchContainer.appendChild(stage);
  } else {
    // Mode 1: Várias Pesquisas / Multi-Abas (Incoming Flying Browser Pages Stream)
    const tabPills: HTMLDivElement[] = [];

    if (cleanResults.length > 1) {
      flyViewport = document.createElement("div");
      flyViewport.className = "hud-flytabs-viewport";
      hudSearchContainer.appendChild(flyViewport);

      cleanResults.forEach((res, i) => {
        const ghostUrl = resolveDomain(res, resolveSafeLink(res.link));
        const dir = i % 2 === 0 ? 1 : -1;
        scheduleSearchAnim(() => {
          if (!flyViewport || !flyViewport.isConnected) return;
          const ghost = document.createElement("div");
          ghost.className = "hud-flytab-ghost";
          ghost.style.setProperty("--start-x", `${dir * 270}px`);
          ghost.style.setProperty("--end-x", `${-dir * 270}px`);
          ghost.style.setProperty("--tilt", `${dir * -11}deg`);
          ghost.innerHTML = `
            <div class="hud-flytab-top">
              <span>PÁG 0${i + 1}</span>
              <span class="hud-flytab-url">${escapeDiaryText(ghostUrl)}</span>
              <span class="hud-flytab-spinner"></span>
            </div>
            <div class="hud-flytab-lines">
              <div class="hud-flytab-line"></div>
              <div class="hud-flytab-line med"></div>
              <div class="hud-flytab-line short"></div>
            </div>
          `;
          flyViewport.appendChild(ghost);
          scheduleSearchAnim(() => {
            try { ghost.remove(); } catch {}
          }, 1580);
        }, i * 190);
      });

      const tabsStrip = document.createElement("div");
      tabsStrip.className = "hud-search-tabs-strip";
      cleanResults.forEach((res, i) => {
        const tabNum = (i + 1).toString().padStart(2, "0");
        const d = resolveDomain(res, resolveSafeLink(res.link));
        const tabPill = document.createElement("div");
        tabPill.className = "hud-search-tab-pill is-loading";
        tabPill.style.animationDelay = `${i * 180}ms`;
        tabPill.innerHTML = `
          <span class="hud-tab-pulse"></span>
          <span class="hud-tab-index">ABA ${tabNum}</span>
          <span class="hud-tab-domain">${escapeDiaryText(d)}</span>
        `;
        tabsStrip.appendChild(tabPill);
        tabPills.push(tabPill);
      });
      hudSearchContainer.appendChild(tabsStrip);
    }

    const grid = document.createElement("div");
    grid.className = "hud-search-cards-grid";

    cleanResults.forEach((res, index) => {
      const card = document.createElement("div");
      card.className = "hud-search-card";
      const staggerDelay = cleanResults.length > 1 ? 520 + index * 240 : 0;
      card.style.animationDelay = `${staggerDelay}ms`;

      scheduleSearchAnim(() => {
        if (tabPills[index]) {
          tabPills[index].classList.remove("is-loading");
          tabPills[index].classList.add("is-loaded");
        }
        playSound("hud", 0.18);
      }, staggerDelay);

      const title = text(res.title, "Resultado Web");
      const snippet = text(res.snippet, "Conteúdo relevante e dados indexados na internet.");
      const link = resolveSafeLink(res.link);
      const domain = resolveDomain(res, link);
      const pageIndex = (index + 1).toString().padStart(2, "0");
      const totalPages = cleanResults.length.toString().padStart(2, "0");

      card.innerHTML = `
        <div class="hud-card-sheen"></div>
        <div class="hud-card-header">
          <div class="hud-card-dots">
            <span class="hud-card-dot red"></span>
            <span class="hud-card-dot yellow"></span>
            <span class="hud-card-dot green"></span>
          </div>
          <div class="hud-card-header-center">
            <span class="hud-card-page-badge">ABA ${pageIndex}/${totalPages}</span>
            <span class="hud-card-domain">${escapeDiaryText(domain)}</span>
          </div>
          <svg class="hud-card-link-icon" viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
            <polyline points="15 3 21 3 21 9"></polyline>
            <line x1="10" y1="14" x2="21" y2="3"></line>
          </svg>
        </div>
        <div class="hud-card-body">
          <div class="hud-card-scan-laser-line"></div>
          <a target="_blank" rel="noopener noreferrer" class="hud-card-title">${escapeDiaryText(title)}</a>
          <p class="hud-card-snippet">${escapeDiaryText(snippet)}</p>
        </div>
        <div class="hud-card-footer">
          <div class="hud-card-footer-status">
            <span class="hud-card-pulse-scanner"></span>
            <span>RESULTADO RECEBIDO</span>
          </div>
          <span class="hud-card-latency-tag">FONTE WEB</span>
        </div>
      `;

      const titleLink = card.querySelector<HTMLAnchorElement>(".hud-card-title")!;
      if (link) titleLink.href = link.href;
      else titleLink.setAttribute("aria-disabled", "true");
      grid.appendChild(card);
    });

    hudSearchContainer.appendChild(grid);

    if (flyViewport) {
      scheduleSearchAnim(() => {
        if (flyViewport && flyViewport.isConnected) {
          flyViewport.classList.add("is-settled");
        }
      }, 700 + cleanResults.length * 240 + 480);
    }
  }

  // Dispara o estado executando cintilante no orb enquanto o HUD está visível
  applyState("executing");

  // Transição cinematográfica de saída suave após 16 segundos
  hudSearchTimer = setTimeout(() => {
    const cards = hudSearchContainer.querySelectorAll(".hud-search-card");
    cards.forEach((c) => c.classList.add("is-exiting"));
    const pills = hudSearchContainer.querySelectorAll(".hud-search-tab-pill");
    pills.forEach((p) => p.classList.add("is-exiting"));
    banner.style.transition = "opacity 0.6s ease, transform 0.6s ease";
    banner.style.opacity = "0";
    banner.style.transform = "translateY(-14px)";
    if (flyViewport) {
      flyViewport.style.transition = "opacity 0.4s ease";
      flyViewport.style.opacity = "0";
    }

    hudSearchExitTimer = setTimeout(() => {
      if (Array.isArray(searchHost.__searchAnimTimers)) {
        searchHost.__searchAnimTimers.forEach((id) => clearTimeout(id));
        searchHost.__searchAnimTimers = [];
      }
      hudSearchContainer.innerHTML = "";
    }, 700);
  }, 16000);
}

(window as unknown as { showHolographicWebSearch: typeof showHolographicWebSearch }).showHolographicWebSearch = showHolographicWebSearch;

// ── Holographic Clock HUD ───────────────────────────────────────────────────
let hudClockTimer: ReturnType<typeof setTimeout> | null = null;
let hudClockExitTimer: ReturnType<typeof setTimeout> | null = null;

function showHolographicClock(
  timeInput: string | { time?: string; seconds?: string; date?: string },
  secondsInput?: string,
  dateInput?: string
): void {
  if (!hudClockContainer) return;
  clearAllHuds();
  playSound("hud", 0.30);

  if (hudClockTimer) {
    clearTimeout(hudClockTimer);
    hudClockTimer = null;
  }
  if (hudClockExitTimer) {
    clearTimeout(hudClockExitTimer);
    hudClockExitTimer = null;
  }

  const rawTime = safeHudText(typeof timeInput === "string" ? timeInput : timeInput?.time);
  const timeParts = rawTime.split(":");
  const now = new Date();
  const validTime = /^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(rawTime);
  const hours = validTime ? timeParts[0] : now.getHours().toString().padStart(2, "0");
  const minutes = validTime ? timeParts[1] : now.getMinutes().toString().padStart(2, "0");
  const rawSeconds = safeHudText(secondsInput) ||
    safeHudText(typeof timeInput === "object" ? timeInput?.seconds : undefined) ||
    (validTime ? timeParts[2] : "") || "";
  const seconds = /^[0-5]\d$/.test(rawSeconds) ? rawSeconds : now.getSeconds().toString().padStart(2, "0");
  const date = safeHudText(dateInput) ||
    safeHudText(typeof timeInput === "object" ? timeInput?.date : undefined) ||
    now.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" }).toUpperCase();

  const card = document.createElement("div");
  card.className = "hud-clock-card";
  card.innerHTML = `
    <div class="hud-clock-header">
      <div class="hud-clock-badge">
        <span class="hud-clock-badge-dot"></span>
        <span>PROJEÇÃO TEMPORAL</span>
      </div>
      <span class="hud-clock-tz-tag">FUSO DO SISTEMA</span>
    </div>
    <div class="hud-clock-display">
      <span class="hud-clock-digits">${hours}<span class="hud-clock-colon">:</span>${minutes}</span>
      <div class="hud-clock-seconds-wrap">
        <span class="hud-clock-seconds">:${seconds}</span>
        <span class="hud-clock-sec-label">SEG</span>
      </div>
    </div>
    <div class="hud-clock-footer">
      <div class="hud-clock-date">${escapeDiaryText(date)}</div>
      <span class="hud-clock-sync-detail">HORÁRIO LOCAL</span>
    </div>
  `;

  hudClockContainer.appendChild(card);
  applyState("executing");

  hudClockTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudClockExitTimer = setTimeout(() => {
      hudClockContainer.innerHTML = "";
    }, 650);
  }, 6500);
}

(window as unknown as { showHolographicClock: typeof showHolographicClock }).showHolographicClock = showHolographicClock;

// ── Holographic File Action HUD ─────────────────────────────────────────────
interface FileActionData {
  filename?: string;
  filepath?: string;
  folder_path?: string;
  folder_name?: string;
  dest_folder?: string;
  destination?: string;
  target?: string;
  chars?: number;
  [key: string]: unknown;
}

let hudFileActionTimer: ReturnType<typeof setTimeout> | null = null;
let hudFileActionExitTimer: ReturnType<typeof setTimeout> | null = null;

function showHolographicFileAction(
  actionOrData: string | (FileActionData & { action?: string }),
  maybeData?: FileActionData
): void {
  if (!hudFileActionContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudFileActionTimer) {
    clearTimeout(hudFileActionTimer);
    hudFileActionTimer = null;
  }
  if (hudFileActionExitTimer) {
    clearTimeout(hudFileActionExitTimer);
    hudFileActionExitTimer = null;
  }

  const action = typeof actionOrData === "string" ? actionOrData : (actionOrData?.action || "create_document");
  const data: FileActionData = (typeof actionOrData === "object" ? actionOrData : maybeData) || {};
  const text = (value: unknown, fallback = ""): string =>
    typeof value === "string" && value.trim() ? value.trim() : fallback;
  let card: HTMLElement;

  if (action === "create_document") {
    const rawName = text(data.filename, "documento.txt");
    let ext = "TXT";
    if (rawName.includes(".")) {
      ext = rawName.split(".").pop()?.toUpperCase() || "DOC";
    }
    card = document.createElement("div");
    card.className = "hud-doc-card";
    card.innerHTML = `
      <div class="hud-doc-icon-wrap">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
          <polyline points="14 2 14 8 20 8"></polyline>
          <line x1="16" y1="13" x2="8" y2="13"></line>
          <line x1="16" y1="17" x2="8" y2="17"></line>
        </svg>
        <span class="hud-doc-icon-tag">${escapeDiaryText(ext)}</span>
      </div>
      <div class="hud-doc-info">
        <span class="hud-doc-action-kicker">DOCUMENTO GERADO</span>
        <span class="hud-doc-name" title="${escapeDiaryText(rawName)}">${escapeDiaryText(rawName)}</span>
        <span class="hud-doc-detail">Salvo na Área de Trabalho com sucesso</span>
      </div>
    `;
  } else if (action === "delete_item" || action === "delete_file") {
    const rawName = text(data.item_name) || text(data.filename) || text(data.path) || text(data.target, "item");
    const itemName = rawName.split(/[\\/]/).filter(Boolean).pop() || "item";
    const isFolder = data.is_folder === true;
    let ext = text(data.extension);
    if (!ext && itemName.includes(".")) {
      ext = itemName.split(".").pop()?.toUpperCase() || "DEL";
    }
    if (isFolder) ext = "DIR";

    card = document.createElement("div");
    card.className = "hud-delete-card";
    card.innerHTML = `
      <div class="hud-delete-icon-wrap">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="hud-delete-svg">
          <path d="M3 6h18"></path>
          <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"></path>
          <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"></path>
          <line x1="10" y1="11" x2="10" y2="17"></line>
          <line x1="14" y1="11" x2="14" y2="17"></line>
        </svg>
        <div class="hud-delete-laser-beam"></div>
        <span class="hud-delete-icon-tag">${escapeDiaryText(ext || "DEL")}</span>
      </div>
      <div class="hud-doc-info">
        <span class="hud-delete-action-kicker">${isFolder ? "PASTA EXCLUÍDA" : "ARQUIVO EXCLUÍDO"}</span>
        <span class="hud-doc-name" title="${escapeDiaryText(itemName)}">${escapeDiaryText(itemName)}</span>
        <span class="hud-delete-detail">Item desintegrado e removido com segurança</span>
      </div>
      <div class="hud-delete-particles" aria-hidden="true">
        <span class="p-spark p1"></span>
        <span class="p-spark p2"></span>
        <span class="p-spark p3"></span>
        <span class="p-spark p4"></span>
      </div>
    `;
  } else if (action === "open_app" || action === "open_file") {
    const isFile = action === "open_file";
    const appName = isFile
      ? text(data.target) || text(data.filename) || text(data.path, "Arquivo")
      : text(data.app_name) || text(data.target, "Aplicativo");
    card = document.createElement("div");
    card.className = "hud-app-card";
    card.innerHTML = `
      <div class="hud-app-icon-wrap">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect>
          <line x1="8" y1="21" x2="16" y2="21"></line>
          <line x1="12" y1="17" x2="12" y2="21"></line>
        </svg>
        <span class="hud-app-icon-tag">${isFile ? "FILE" : "APP"}</span>
      </div>
      <div class="hud-doc-info">
        <span class="hud-doc-action-kicker">${isFile ? "ARQUIVO ABERTO" : "APLICATIVO INICIADO"}</span>
        <span class="hud-doc-name" title="${escapeDiaryText(appName)}">${escapeDiaryText(appName)}</span>
        <span class="hud-doc-detail">${isFile ? "Abertura informada pelo sistema" : "Executado com sucesso no Windows"}</span>
      </div>
    `;
  } else if (action === "open_url") {
    const rawUrl = text(data.url) || text(data.target, "Página Web");
    let displayTitle = rawUrl.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
    if (displayTitle.length > 32) displayTitle = displayTitle.slice(0, 32) + "...";
    card = document.createElement("div");
    card.className = "hud-app-card";
    card.innerHTML = `
      <div class="hud-app-icon-wrap">
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="10"></circle>
          <line x1="2" y1="12" x2="22" y2="12"></line>
          <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path>
        </svg>
        <span class="hud-app-icon-tag">WEB</span>
      </div>
      <div class="hud-doc-info">
        <span class="hud-doc-action-kicker">NAVEGADOR PESSOAL</span>
        <span class="hud-doc-name" title="${escapeDiaryText(rawUrl)}">${escapeDiaryText(displayTitle)}</span>
        <span class="hud-doc-detail">Aberto no seu navegador com seu perfil e credenciais</span>
      </div>
    `;
  } else if (action === "organize_folder" || action === "create_folder") {
    // organize_folder or create_folder
    const isOrganize = action === "organize_folder";
    const rawTarget = text(data.dest_folder) || text(data.folder_name) || text(data.folder_path) || text(data.destination, "Área de Trabalho");
    const folderName = rawTarget.split(/[\\/]/).filter(Boolean).pop() || "Área de Trabalho";
    const detail = isOrganize ? "Arquivos agrupados e organizados" : "Diretório estruturado com sucesso";
    card = document.createElement("div");
    card.className = "hud-folder-card";
    card.innerHTML = `
      <div class="hud-folder-fan">
        <div class="hud-folder-fan-item"></div>
        <div class="hud-folder-fan-item"></div>
        <div class="hud-folder-fan-item"></div>
      </div>
      <div class="hud-doc-info">
        <span class="hud-doc-action-kicker">${isOrganize ? "ORGANIZAÇÃO DE PASTAS" : "PASTA CRIADA"}</span>
        <span class="hud-doc-name" title="${escapeDiaryText(folderName)}">${escapeDiaryText(folderName)}</span>
        <span class="hud-doc-detail">${detail}</span>
      </div>
    `;
  } else {
    return;
  }

  hudFileActionContainer.appendChild(card);
  applyState("executing");

  hudFileActionTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudFileActionExitTimer = setTimeout(() => {
      hudFileActionContainer.innerHTML = "";
    }, 650);
  }, 6000);
}

(window as unknown as { showHolographicFileAction: typeof showHolographicFileAction }).showHolographicFileAction = showHolographicFileAction;

// ── Holographic Sports Scoreboard HUD (ESPN) ────────────────────────────────
interface SportsTeamInfo {
  name?: string;
  short?: string;
  abbreviation?: string;
  score?: string;
  logo?: string;
  color?: string;
}

interface SportsMatchItem {
  is_live?: boolean;
  state?: string;
  id?: string;
  name?: string;
  short_name?: string;
  status?: string;
  status_desc?: string;
  detail?: string;
  clock?: string;
  period?: number;
  home_team?: SportsTeamInfo;
  away_team?: SportsTeamInfo;
  is_upcoming?: boolean;
  kickoff?: string;
}

interface SportsScoreboardPayload {
  queried_at?: string;
  message?: string;
  partial?: boolean;
  league?: string;
  matches?: SportsMatchItem[];
  query?: string;
  source_label?: string;
  google_summary?: string;
}

let hudSportsTimer: ReturnType<typeof setTimeout> | null = null;
let hudSportsExitTimer: ReturnType<typeof setTimeout> | null = null;

function showHolographicScoreboard(payload: SportsScoreboardPayload): void {
  if (!hudSportsContainer) return;
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) payload = {};
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudSportsTimer) {
    clearTimeout(hudSportsTimer);
    hudSportsTimer = null;
  }
  if (hudSportsExitTimer) {
    clearTimeout(hudSportsExitTimer);
    hudSportsExitTimer = null;
  }

  const matches = Array.isArray(payload.matches) ? payload.matches.filter(m =>
    m && typeof m === "object" && !Array.isArray(m)).slice(0, 3) : [];
  const esc = (value: unknown): string => escapeDiaryText(safeHudText(value));
  const score = (value: unknown): string => {
    const text = typeof value === "number" && Number.isFinite(value) && value >= 0 ? String(value) : safeHudText(value);
    return /^\d+(?:\.\d+)?$/.test(text) ? text : "-";
  };
  const card = document.createElement("div");
  card.className = "hud-sports-card";

  const sourceLabel = safeHudText(payload.source_label, "ESPN");
  const sourceTag = esc(sourceLabel);
  const isGoogleSource = sourceLabel.toUpperCase().includes("GOOGLE");
  const leagueName = esc(safeHudText(payload.league, isGoogleSource ? "Google Esportes" : "ESPN Esportes"));
  const firstMatch = matches[0] || {};
  const isLive = firstMatch.is_live === true;
  const isUpcomingHeader = firstMatch.is_upcoming === true;
  const statusClass = isLive ? "hud-sports-status-badge live" : (isUpcomingHeader ? "hud-sports-status-badge upcoming" : "hud-sports-status-badge");
  const statusText = isLive ? "AO VIVO" : (isUpcomingHeader ? "AGENDADO" : esc(safeHudText(firstMatch.status, isGoogleSource ? "BUSCA GOOGLE" : "CONSULTA ESPN")));

  let matchesHtml = "";
  for (const m of matches) {
    const home = m.home_team || {};
    const away = m.away_team || {};
    const homeLogo = `<img alt="" class="hud-sports-team-logo" />`;
    const awayLogo = `<img alt="" class="hud-sports-team-logo" />`;
    const homeName = esc(safeHudText(home.short) || safeHudText(home.name, "Casa"));
    const awayName = esc(safeHudText(away.short) || safeHudText(away.name, "Fora"));
    const homeScore = score(home.score);
    const awayScore = score(away.score);
    const isUpcoming = m.is_upcoming === true;
    const matchDetail = esc(isUpcoming ? (safeHudText(m.kickoff) || safeHudText(m.status)) :
      (safeHudText(m.status) || safeHudText(m.detail) || safeHudText(m.kickoff)));

    const scoreWrapContent = isUpcoming ? `
      <div class="hud-sports-score-display is-upcoming">
        <span class="hud-sports-vs-badge">VS</span>
      </div>
      <span class="hud-sports-kickoff-time">${matchDetail}</span>
    ` : `
      <div class="hud-sports-score-display">
        <span class="hud-sports-score-num">${homeScore}</span>
        <span class="hud-sports-score-vs">×</span>
        <span class="hud-sports-score-num">${awayScore}</span>
      </div>
      <span class="hud-sports-match-detail">${matchDetail}</span>
    `;

    matchesHtml += `
      <div class="hud-sports-match">
        <div class="hud-sports-team home">
          <span class="hud-sports-team-name" title="${esc(home.name)}">${homeName}</span>
          ${homeLogo}
        </div>
        <div class="hud-sports-score-wrap">
          ${scoreWrapContent}
        </div>
        <div class="hud-sports-team away">
          ${awayLogo}
          <span class="hud-sports-team-name" title="${esc(away.name)}">${awayName}</span>
        </div>
      </div>
    `;
  }

  const googleSummaryText = safeHudText(payload.google_summary);
  const googleSummaryHtml = googleSummaryText
    ? `<div class="hud-sports-google-summary">${esc(googleSummaryText)}</div>`
    : "";
  const emptyMessageHtml = (!matchesHtml && !googleSummaryHtml)
    ? `<p class="hud-sports-match-detail" style="padding:14px 20px">${esc(safeHudText(payload.message, "Sem partida correspondente na consulta."))}</p>`
    : "";

  card.innerHTML = `
    <div class="hud-sports-header">
      <div class="hud-sports-league-badge">
        <span class="hud-sports-espn-tag${isGoogleSource ? " is-google" : ""}">${sourceTag}</span>
        <span>${leagueName}</span>
      </div>
      <span class="${statusClass}">${statusText}</span>
    </div>
    <div class="hud-sports-matches">
      ${matchesHtml}${googleSummaryHtml}${emptyMessageHtml}
    </div>
    <div class="hud-sports-match-detail hud-sports-footer" style="padding:8px 14px;font-size:11px;opacity:.82">
      ${safeHudText(payload.queried_at) ? `Consultado ${esc(payload.queried_at)} · ` : ""}${sourceTag} · atualização por consulta${payload.partial === true ? " · cobertura parcial" : ""}
    </div>
  `;

  card.querySelectorAll<HTMLImageElement>(".hud-sports-team-logo").forEach((img, index) => {
    const match = matches[Math.floor(index / 2)];
    const team = index % 2 === 0 ? match.home_team : match.away_team;
    img.alt = safeHudText(team?.name);
    setHudImageSource(img, safeHudWebUrl(team?.logo));
  });
  hudSportsContainer.appendChild(card);
  applyState("executing");

  hudSportsTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudSportsExitTimer = setTimeout(() => {
      hudSportsContainer.innerHTML = "";
    }, 650);
  }, 7000);
}

(window as unknown as { showHolographicScoreboard: typeof showHolographicScoreboard }).showHolographicScoreboard = showHolographicScoreboard;

// ── Holographic Multimodal Media HUD (Imagens, Notícias e Fotos/PDFs) ────────
interface ImageHudData {
  query?: string;
  image_url?: string;
  image_data_url?: string;
  thumbnail?: string;
  title?: string;
  source?: string;
  caption?: string;
  url?: string;
}

interface NewsHudArticle {
  index?: number;
  title?: string;
  snippet?: string;
  source?: string;
  date?: string;
  url?: string;
  image?: string;
}

interface NewsHudData {
  query?: string;
  title?: string;
  snippet?: string;
  source?: string;
  date?: string;
  url?: string;
  image?: string;
  total_articles?: number;
  projected_count?: number;
  article_index?: number;
  articles?: NewsHudArticle[];
}

interface LocalMediaHudData {
  filename?: string;
  filepath?: string;
  file_type?: "image" | "pdf";
  thumbnail?: string;
  details?: string;
  opened?: boolean;
}

let hudMediaTimer: ReturnType<typeof setTimeout> | null = null;
let hudMediaExitTimer: ReturnType<typeof setTimeout> | null = null;

function safeHudText(value: unknown, fallback = ""): string {
  return typeof value === "string" && value ? value : fallback;
}

function safeHudWebUrl(value: unknown): string {
  if (typeof value !== "string") return "";
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password ? url.href : "";
  } catch { return ""; }
}

function safeHudImageSource(value: unknown): string {
  if (typeof value !== "string") return "";
  if (/^data:image\/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/]+={0,2}$/i.test(value)) return value;
  return safeHudWebUrl(value);
}

function setHudImageSource(image: HTMLImageElement, value: unknown, fallbackValue?: unknown): void {
  const source = safeHudImageSource(value);
  const fallback = safeHudImageSource(fallbackValue);
  const initial = source || fallback;
  if (!initial) { image.hidden = true; image.style.display = "none"; return; }
  let fallbackUsed = initial === fallback;
  image.addEventListener("error", () => {
    if (!fallbackUsed && fallback) {
      fallbackUsed = true;
      image.src = fallback;
    } else {
      image.hidden = true;
      image.style.display = "none";
      image.removeAttribute("src");
    }
  });
  image.src = initial;
}

function showHolographicImage(data: ImageHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.35);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  hudMediaContainer.classList.add("is-large-view");

  const title = safeHudText(data.title) || safeHudText(data.query, "Projeção Visual");
  const source = safeHudText(data.source, "Web").toUpperCase();
  const validatedDataUri = safeHudImageSource(data.image_data_url);
  const imgSrc = validatedDataUri || data.image_url || data.thumbnail || "";
  const fallbackSrc = validatedDataUri ? (data.image_url || data.thumbnail) : data.thumbnail;
  const caption = safeHudText(data.caption, `Tema: ${safeHudText(data.query, title)}`);

  const card = document.createElement("div");
  card.className = "hud-image-card is-large-image";
  card.innerHTML = `
    <div class="hud-image-header">
      <div class="hud-image-badge">
        <span class="hud-image-badge-dot"></span>
        <span>PROJEÇÃO VISUAL EM TELA GRANDE</span>
      </div>
      <span class="hud-image-source-tag">${escapeDiaryText(source)}</span>
    </div>
    <div class="hud-image-content is-large">
      <img class="hud-image-element is-large" />
    </div>
    <div class="hud-image-footer">
      <div class="hud-image-title" title="${escapeDiaryText(title)}">${escapeDiaryText(title)}</div>
      <div class="hud-image-caption">${escapeDiaryText(caption)}</div>
    </div>
  `;

  const image = card.querySelector<HTMLImageElement>(".hud-image-element")!;
  image.alt = title;
  setHudImageSource(image, imgSrc, fallbackSrc);
  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
      hudMediaContainer.classList.remove("is-large-view");
    }, 650);
  }, 9500);
}

function showHolographicNews(data: NewsHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const rawArticles = Array.isArray(data.articles)
    ? data.articles.filter((item): item is NewsHudArticle => Boolean(item && typeof item === "object"))
    : [];
  const articles: NewsHudArticle[] = rawArticles.length > 0 ? rawArticles : [data];

  if (articles.length > 1) {
    hudMediaContainer.classList.add("is-large-view", "is-multi-news");

    const shell = document.createElement("div");
    shell.className = "hud-news-multi-shell";

    const queryLabel = safeHudText(data.query, "Principais Notícias");
    const topHeader = document.createElement("div");
    topHeader.className = "hud-news-multi-header";
    topHeader.innerHTML = `
      <div class="hud-news-badge">
        <span class="hud-image-badge-dot"></span>
        <span>RADAR EDITORIAL • ${articles.length} NOTÍCIAS</span>
      </div>
      <div class="hud-news-multi-controls">
        <span class="hud-news-query-pill">${escapeDiaryText(queryLabel)}</span>
        <button type="button" class="hud-news-close-btn" aria-label="Fechar notícias" title="Fechar notícias">×</button>
      </div>
    `;
    shell.appendChild(topHeader);

    const grid = document.createElement("div");
    grid.className = "hud-news-grid";
    if (articles.length === 2 || articles.length === 4) {
      grid.classList.add("is-two-col");
    }

    articles.forEach((item, idx) => {
      const headline = safeHudText(item.title, "Notícia em Destaque");
      const source = safeHudText(item.source, "Imprensa");
      const snippet = safeHudText(item.snippet, "Resumo da matéria informativa.");
      const link = safeHudWebUrl(item.url);
      const date = safeHudText(item.date);
      const dateStr = date ? date.slice(0, 10) : "Data não informada";
      const thumbSource = safeHudImageSource(item.image);
      const numLabel = `#${String(typeof item.index === "number" && item.index > 0 ? item.index : idx + 1).padStart(2, "0")}`;
      const thumbImg = thumbSource
        ? '<div class="hud-news-hero-frame is-multi-thumb"><img alt="" class="hud-news-thumb" /><div class="hud-news-hero-glass-reflect"></div></div>'
        : "";

      const card = document.createElement("article");
      card.className = "hud-news-card is-multi-item";
      card.style.animationDelay = `${Math.min(idx, 5) * 70}ms`;
      card.innerHTML = `
        <div class="hud-news-header">
          <div class="hud-news-badge">
            <span class="hud-image-badge-dot"></span>
            <span>MATÉRIA ${escapeDiaryText(numLabel)}</span>
          </div>
          <span class="hud-image-source-tag">${escapeDiaryText(source)} • ${escapeDiaryText(dateStr)}</span>
        </div>
        <div class="hud-news-body-container">
          ${thumbImg}
          <div class="hud-news-content-col">
            <div class="hud-news-headline" title="${escapeDiaryText(headline)}">${escapeDiaryText(headline)}</div>
            <div class="hud-news-summary-box">
              <p class="hud-news-snippet">${escapeDiaryText(snippet)}</p>
            </div>
          </div>
        </div>
        <div class="hud-news-footer">
          <div class="hud-news-footer-tag">
            <span class="hud-news-radar-dot"></span>
            <span>Radar em tempo real</span>
          </div>
          <a target="_blank" rel="noopener noreferrer" class="hud-news-link">
            Ler matéria
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
              <polyline points="15 3 21 3 21 9"></polyline>
              <line x1="10" y1="14" x2="21" y2="3"></line>
            </svg>
          </a>
        </div>
      `;

      const sourceLink = card.querySelector<HTMLAnchorElement>(".hud-news-link")!;
      if (link) sourceLink.href = link;
      else sourceLink.setAttribute("aria-disabled", "true");
      const thumbnail = card.querySelector<HTMLImageElement>(".hud-news-thumb");
      if (thumbnail) setHudImageSource(thumbnail, thumbSource);
      grid.appendChild(card);
    });

    shell.appendChild(grid);
    hudMediaContainer.appendChild(shell);
    applyState("executing");

    const closeImmediate = () => {
      if (hudMediaTimer) {
        clearTimeout(hudMediaTimer);
        hudMediaTimer = null;
      }
      if (hudMediaExitTimer) {
        clearTimeout(hudMediaExitTimer);
        hudMediaExitTimer = null;
      }
      if (hudMediaContainer) {
        hudMediaContainer.innerHTML = "";
        hudMediaContainer.classList.remove("is-large-view", "is-multi-news");
      }
    };

    const scheduleExit = (delayMs: number) => {
      if (hudMediaTimer) {
        clearTimeout(hudMediaTimer);
        hudMediaTimer = null;
      }
      hudMediaTimer = setTimeout(() => {
        shell.classList.add("is-exiting");
        hudMediaExitTimer = setTimeout(() => {
          closeImmediate();
        }, 650);
      }, delayMs);
    };

    const closeBtn = shell.querySelector<HTMLButtonElement>(".hud-news-close-btn");
    closeBtn?.addEventListener("click", closeImmediate);
    shell.addEventListener("mouseenter", () => {
      if (hudMediaTimer) {
        clearTimeout(hudMediaTimer);
        hudMediaTimer = null;
      }
    });
    shell.addEventListener("mouseleave", () => {
      if (shell.isConnected && !shell.classList.contains("is-exiting")) {
        scheduleExit(10000);
      }
    });

    scheduleExit(24000);
    return;
  }

  const single = articles[0] || {};
  const headline = safeHudText(single.title, "Notícia em Destaque");
  const source = safeHudText(single.source, "Imprensa");
  const snippet = safeHudText(single.snippet, "Resumo da matéria informativa.");
  const link = safeHudWebUrl(single.url);
  const date = safeHudText(single.date);
  const dateStr = date ? date.slice(0, 10) : "Data não informada";
  const thumbSource = safeHudImageSource(single.image);
  const thumbImg = thumbSource ? '<div class="hud-news-hero-frame"><img alt="" class="hud-news-thumb" /><div class="hud-news-hero-glass-reflect"></div></div>' : "";

  const card = document.createElement("div");
  card.className = "hud-news-card";
  card.innerHTML = `
    <div class="hud-news-header">
      <div class="hud-news-badge">
        <span class="hud-image-badge-dot"></span>
        <span>LEITOR HOLOGRÁFICO • NOTÍCIA</span>
      </div>
      <span class="hud-image-source-tag">${escapeDiaryText(source)} • ${escapeDiaryText(dateStr)}</span>
    </div>
    <div class="hud-news-body-container">
      ${thumbImg}
      <div class="hud-news-content-col">
        <div class="hud-news-headline">${escapeDiaryText(headline)}</div>
        <div class="hud-news-summary-box">
          <div class="hud-news-summary-header">
            <span class="hud-news-summary-pill">RESUMO EXECUTIVO</span>
            <span class="hud-news-read-pill">RADAR EDITORIAL</span>
          </div>
          <p class="hud-news-snippet">${escapeDiaryText(snippet)}</p>
        </div>
      </div>
    </div>
    <div class="hud-news-footer">
      <div class="hud-news-footer-tag">
        <span class="hud-news-radar-dot"></span>
        <span>Sincronizado via radar de notícias</span>
      </div>
      <a target="_blank" rel="noopener noreferrer" class="hud-news-link">
        Acessar matéria completa
        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path>
          <polyline points="15 3 21 3 21 9"></polyline>
          <line x1="10" y1="14" x2="21" y2="3"></line>
        </svg>
      </a>
    </div>
  `;

  const sourceLink = card.querySelector<HTMLAnchorElement>(".hud-news-link")!;
  if (link) sourceLink.href = link;
  else sourceLink.setAttribute("aria-disabled", "true");
  const thumbnail = card.querySelector<HTMLImageElement>(".hud-news-thumb");
  if (thumbnail) setHudImageSource(thumbnail, thumbSource);
  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

function showHolographicLocalMedia(data: LocalMediaHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const isPdf = data.file_type === "pdf";
  const filename = safeHudText(data.filename, "arquivo");
  const filepath = safeHudText(data.filepath, "Computador local");
  const specs = safeHudText(data.details, isPdf ? "PDF" : "Imagem");
  const thumbSrc = safeHudImageSource(data.thumbnail);
  const opened = data.opened === true;
  const previewStatus = thumbSrc ? "Miniatura recebida para visualização" : "Miniatura indisponível";

  const card = document.createElement("div");

  if (!isPdf) {
    // Foto / Imagem do computador: Projeção Ampla em Tela Grande
    hudMediaContainer.classList.add("is-large-view");
    card.className = "hud-local-media-card is-photo-large";
    card.innerHTML = `
      <div class="hud-image-header">
        <div class="hud-image-badge">
          <span class="hud-image-badge-dot"></span>
          <span>FOTO DO COMPUTADOR • TELA GRANDE</span>
        </div>
        <span class="hud-image-source-tag">${escapeDiaryText(specs)}</span>
      </div>
      <div class="hud-large-photo-content">
        <img class="hud-large-photo-element" />
      </div>
      <div class="hud-image-footer">
        <div class="hud-image-title" title="${escapeDiaryText(filename)}">${escapeDiaryText(filename)}</div>
        <div class="hud-image-caption">${escapeDiaryText(filepath)} • ${opened ? "Aberto no visualizador do Windows" : previewStatus}</div>
      </div>
    `;
  } else {
    // Documento / PDF / Outro arquivo: Formato compacto padrão com detalhes técnicos
    card.className = "hud-local-media-card";
    card.innerHTML = `
      <div class="hud-image-header">
        <div class="hud-image-badge">
          <span class="hud-image-badge-dot"></span>
          <span>DOCUMENTO PDF LOCAL</span>
        </div>
        <span class="hud-image-source-tag">ACROBAT / CHROME</span>
      </div>
      <div class="hud-local-body">
        <div class="hud-local-thumb-box">
          <img class="hud-local-thumb-img" />
        </div>
        <div class="hud-local-info">
          <span class="hud-local-filename" title="${escapeDiaryText(filename)}">${escapeDiaryText(filename)}</span>
          <span class="hud-local-specs">${escapeDiaryText(specs)}</span>
          <span class="hud-local-path" title="${escapeDiaryText(filepath)}">${escapeDiaryText(filepath)}</span>
          <div class="hud-local-status">
            <span class="hud-local-status-dot"></span>
            <span>${opened ? "Aberto no aplicativo padrão do Windows" : previewStatus}</span>
          </div>
        </div>
      </div>
    `;
  }

  const preview = card.querySelector<HTMLImageElement>("img")!;
  preview.alt = filename;
  setHudImageSource(preview, thumbSrc);
  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
      hudMediaContainer.classList.remove("is-large-view");
    }, 650);
  }, isPdf ? 8000 : 9500);
}


interface SmartHomeDeviceItem {
  entity_id: string;
  name: string;
  state: string;
  rgb?: number[];
  brightness?: number;
}

interface SmartHomeHudData {
  device_type: "light" | "alexa" | "system";
  title: string;
  subtitle: string;
  status: string;
  icon?: string;
  color?: string;
  brightness?: number;
  routine_name?: string;
  entity_id?: string;
  devices?: SmartHomeDeviceItem[];
}

interface ServerTelemetryDiskInfo {
  drive: string;
  mount?: string;
  total_gb: number;
  used_gb: number;
  free_gb: number;
  percent: number;
}

interface ServerTelemetryItem {
  name: string;
  hostname?: string;
  ip: string;
  status: string;
  uptime: string;
  load_avg: string;
  cpu_percent: number;
  cpu_model?: string;
  cpu_cores?: string;
  cpu_temp_c?: number | null;
  ram_total_mb: number;
  ram_used_mb: number;
  ram_free_mb: number;
  ram_percent: number;
  temp_c: number;
  os_name?: string;
  os_version?: string;
  gpu_name?: string | null;
  gpu_temp_c?: number | null;
  gpu_utilization_pct?: number | null;
  gpu_vram_used_gb?: number | null;
  gpu_vram_total_gb?: number | null;
  disk_primary?: ServerTelemetryDiskInfo | null;
  error?: string;
}

interface ServerTelemetryHudData {
  type: string;
  target?: string;
  title: string;
  subtitle: string;
  servers: ServerTelemetryItem[];
  skip_scan?: boolean;
}

interface TopRamProcessItem {
  pid: number;
  user: string;
  name: string;
  raw_cmd?: string;
  cpu_percent: number;
  mem_percent: number;
  rss_mb: number;
}

interface TopRamServerItem {
  server_name: string;
  processes: TopRamProcessItem[];
  error?: string;
}

interface TopRamHudData {
  type: string;
  server_name: string;
  title: string;
  subtitle: string;
  servers: TopRamServerItem[];
}

interface AgentHealthItem {
  key: string;
  name: string;
  service: string;
  status: "ONLINE" | "FAIL";
  is_active: boolean;
}

interface AgentsHealthHudData {
  type: string;
  title: string;
  subtitle: string;
  total: number;
  online_count: number;
  offline_count: number;
  all_ok: boolean;
  failed_names?: string[];
  agents: AgentHealthItem[];
}

interface GuardianSecurityHudData {
  type: string;
  title: string;
  subtitle: string;
  severity: "normal" | "attention" | "urgent";
  findings: string[];
  external_logins_count: number;
  external_logins: Array<{ user: string; source: string; line?: string }>;
  failed_password_recent: boolean;
  unexpected_ports_count: number;
  unexpected_ports: Array<{ port: number; process?: string; note?: string }>;
  allowed_ports_count: number;
  services_ok: number;
  services_total: number;
  down_services: string[];
  timestamp?: string;
}

function showHolographicSmartHome(data: SmartHomeHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const isAlexa = data.device_type === "alexa";
  const isLight = data.device_type === "light";
  const badgeText = isAlexa ? "AUTOMAÇÃO INTELIGENTE" : (isLight ? "ILUMINAÇÃO RGB" : "CASA INTELIGENTE");
  const sourceTag = isAlexa ? "DISPOSITIVO LOCAL" : (isLight ? "HOME ASSISTANT" : "SISTEMA");
  const glowColor = data.color || (isAlexa ? "#00c3ff" : "rgb(var(--ui-255-208-0))");

  let iconMarkup = "";
  if (isAlexa) {
    iconMarkup = `
      <div class="hud-alexa-ring-box">
        <div class="hud-alexa-ring-pulse"></div>
        <div class="hud-alexa-ring-core">
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon>
          </svg>
        </div>
      </div>
    `;
  } else if (isLight) {
    iconMarkup = `
      <div class="hud-smart-light-icon-box" style="--lamp-glow: ${glowColor};">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="hud-smart-light-svg">
          <path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"></path>
          <path d="M9 18h6"></path>
          <path d="M10 22h4"></path>
        </svg>
      </div>
    `;
  } else {
    iconMarkup = `
      <div class="hud-smart-hub-icon-box">
        <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path>
          <polyline points="9 22 9 12 15 12 15 22"></polyline>
        </svg>
      </div>
    `;
  }

  let devicesHtml = "";
  if (data.devices && data.devices.length > 0) {
    devicesHtml = `<div class="hud-smart-devices-grid">` + data.devices.map(d => {
      const isOn = d.state === "on";
      const devColor = d.rgb ? `rgb(${d.rgb[0]}, ${d.rgb[1]}, ${d.rgb[2]})` : (isOn ? "rgb(var(--ui-255-208-0))" : "#555");
      return `
        <div class="hud-smart-dev-chip ${isOn ? 'is-on' : 'is-off'}">
          <span class="hud-smart-dev-dot" style="background: ${devColor}; box-shadow: ${isOn ? `0 0 8px ${devColor}` : 'none'};"></span>
          <span class="hud-smart-dev-name">${d.name.replace('Aplicativo local Led ', '').replace('Led ', '')}</span>
          <span class="hud-smart-dev-status">${isOn ? `${d.brightness}%` : 'OFF'}</span>
        </div>
      `;
    }).join("") + `</div>`;
  }

  const card = document.createElement("div");
  card.className = "hud-smart-home-card";
  card.style.setProperty("--glow-accent", glowColor);
  card.innerHTML = `
    <div class="hud-image-header">
      <div class="hud-image-badge">
        <span class="hud-image-badge-dot" style="background: ${glowColor}; box-shadow: 0 0 8px ${glowColor};"></span>
        <span>${badgeText}</span>
      </div>
      <span class="hud-image-source-tag">${sourceTag}</span>
    </div>
    <div class="hud-smart-home-body">
      <div class="hud-smart-icon-col">
        ${iconMarkup}
      </div>
      <div class="hud-smart-text-col">
        <div class="hud-smart-title" title="${data.title}">${data.title}</div>
        <div class="hud-smart-subtitle">${data.subtitle}</div>
        ${devicesHtml}
      </div>
    </div>
    <div class="hud-smart-home-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${glowColor};"></span>
        <span>${data.status}</span>
      </div>
      <span class="hud-smart-host-tag">Servidor • casa.example.invalid</span>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 7500);
}

let telemetryScanRevealTimer: ReturnType<typeof setTimeout> | null = null;
let telemetryScanLockTimer: ReturnType<typeof setTimeout> | null = null;
let telemetryScanStartedAt = 0;
let telemetryScannerActive = false;

function escapeTelemetryHtml(raw: unknown): string {
  return String(raw ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function dismissTelemetryHudCard(card: HTMLElement): void {
  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }
  if (telemetryScanRevealTimer) {
    clearTimeout(telemetryScanRevealTimer);
    telemetryScanRevealTimer = null;
  }
  if (telemetryScanLockTimer) {
    clearTimeout(telemetryScanLockTimer);
    telemetryScanLockTimer = null;
  }
  telemetryScannerActive = false;
  telemetryScanStartedAt = 0;
  card.classList.add("is-exiting");
  hudMediaExitTimer = setTimeout(() => {
    if (hudMediaContainer) hudMediaContainer.innerHTML = "";
  }, 550);
}

function showHardwareTelemetryScanner(titleText = "DIAGNÓSTICO DE HARDWARE • ESTE COMPUTADOR"): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.28);

  telemetryScannerActive = true;
  telemetryScanStartedAt = performance.now();

  const probes = [
    { code: "01", label: "PROCESSADOR & NÚCLEOS", status: "ANALISANDO" },
    { code: "02", label: "SENSORES TÉRMICOS", status: "CALIBRANDO" },
    { code: "03", label: "MEMÓRIA RAM & CACHE", status: "MAPEANDO" },
    { code: "04", label: "PLACA DE VÍDEO & VRAM", status: "LENDO GPU" },
    { code: "05", label: "SISTEMA OPERACIONAL", status: "VERIFICANDO" },
  ];

  const probesHtml = probes.map((p, idx) => `
    <div class="hud-scan-probe-row" style="--probe-delay: ${(idx * 0.22 + 0.08).toFixed(2)}s;">
      <span class="hud-scan-probe-code">${p.code}</span>
      <span class="hud-scan-probe-name">${p.label}</span>
      <span class="hud-scan-probe-dots"><i></i><i></i><i></i></span>
      <span class="hud-scan-probe-state" data-done-label="OK">${p.status}</span>
    </div>
  `).join("");

  const card = document.createElement("div");
  card.className = "hud-server-telemetry-card hud-telemetry-scanner-card";
  card.innerHTML = `
    <div class="hud-telemetry-grid-bg" aria-hidden="true"></div>
    <div class="hud-telemetry-scan-beam" aria-hidden="true"></div>
    <span class="hud-tech-corner tl" aria-hidden="true"></span>
    <span class="hud-tech-corner tr" aria-hidden="true"></span>
    <span class="hud-tech-corner bl" aria-hidden="true"></span>
    <span class="hud-tech-corner br" aria-hidden="true"></span>

    <div class="hud-telemetry-topbar">
      <div class="hud-telemetry-brand">
        <span class="hud-telemetry-live-dot is-scanning"></span>
        <span class="hud-telemetry-heading">${escapeTelemetryHtml(titleText)}</span>
      </div>
      <div class="hud-telemetry-top-actions">
        <span class="hud-telemetry-phase-pill is-scanning">VARREDURA ATIVA</span>
        <button type="button" class="hud-telemetry-close-btn" aria-label="Fechar telemetria">×</button>
      </div>
    </div>

    <div class="hud-scanner-stage">
      <div class="hud-scanner-radar-col">
        <div class="hud-scanner-radar-shell">
          <svg class="hud-scanner-radar-svg" viewBox="0 0 140 140" aria-hidden="true">
            <circle class="radar-ring-outer" cx="70" cy="70" r="62" />
            <circle class="radar-ring-mid" cx="70" cy="70" r="46" />
            <circle class="radar-ring-inner" cx="70" cy="70" r="28" />
            <line class="radar-axis" x1="70" y1="6" x2="70" y2="134" />
            <line class="radar-axis" x1="6" y1="70" x2="134" y2="70" />
            <path class="radar-sweep-cone" d="M70,70 L70,8 A62,62 0 0,1 124,39 Z" />
          </svg>
          <div class="hud-scanner-core-icon">
            <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <rect x="4" y="4" width="16" height="16" rx="2"></rect>
              <rect x="9" y="9" width="6" height="6"></rect>
              <line x1="9" y1="1" x2="9" y2="4"></line>
              <line x1="15" y1="1" x2="15" y2="4"></line>
              <line x1="9" y1="20" x2="9" y2="23"></line>
              <line x1="15" y1="20" x2="15" y2="23"></line>
              <line x1="20" y1="9" x2="23" y2="9"></line>
              <line x1="20" y1="14" x2="23" y2="14"></line>
              <line x1="1" y1="9" x2="4" y2="9"></line>
              <line x1="1" y1="14" x2="4" y2="14"></line>
            </svg>
          </div>
        </div>
        <div class="hud-scanner-radar-caption">DIAGNÓSTICO NEURAL</div>
      </div>

      <div class="hud-scanner-probes-col">
        <div class="hud-scanner-probes-title">VERIFICANDO SENSORES INTERNOS DO COMPUTADOR</div>
        <div class="hud-scanner-probes-list">
          ${probesHtml}
        </div>
        <div class="hud-scanner-progress-wrap">
          <div class="hud-scanner-progress-meta">
            <span class="hud-scanner-status-text">Coletando telemetria de hardware...</span>
            <span class="hud-scanner-signal-bars" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>
          </div>
          <div class="hud-scanner-progress-track">
            <div class="hud-scanner-progress-fill"></div>
          </div>
        </div>
      </div>
    </div>
  `;

  const closeBtn = card.querySelector(".hud-telemetry-close-btn") as HTMLButtonElement | null;
  if (closeBtn) {
    closeBtn.addEventListener("click", () => dismissTelemetryHudCard(card));
  }

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    dismissTelemetryHudCard(card);
  }, 12000);
}

function renderHardwareTelemetryDashboard(data: ServerTelemetryHudData): void {
  if (!hudMediaContainer) return;
  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }
  if (telemetryScanRevealTimer) {
    clearTimeout(telemetryScanRevealTimer);
    telemetryScanRevealTimer = null;
  }
  if (telemetryScanLockTimer) {
    clearTimeout(telemetryScanLockTimer);
    telemetryScanLockTimer = null;
  }
  telemetryScannerActive = false;
  telemetryScanStartedAt = 0;

  hudMediaContainer.innerHTML = "";
  playSound("hud", 0.34);

  const servers = data.servers || [];
  const card = document.createElement("div");
  card.className = "hud-server-telemetry-card hud-telemetry-ready-card";

  const ringCirc = 2 * Math.PI * 22; // r=22 -> ~138.23

  const serversHtml = servers.map(s => {
    const isOnline = s.status === "ONLINE";
    const statusClass = isOnline ? "is-online" : "is-offline";
    const statusText = isOnline ? "ONLINE" : (s.error || "OFFLINE");

    const cpuPct = Math.min(100, Math.max(0, Number(s.cpu_percent) || 0));
    const ramPct = Math.min(100, Math.max(0, Number(s.ram_percent) || 0));
    const tempVal = Math.max(0, Number(s.temp_c) || 0);
    const tempPct = Math.min(100, Math.max(4, (tempVal / 95) * 100));

    let tempColor = "#00ffcc";
    let tempTag = "IDEAL";
    if (tempVal >= 75) {
      tempColor = "#ff3b6b";
      tempTag = "QUENTE";
    } else if (tempVal >= 55) {
      tempColor = "rgb(var(--ui-255-208-0))";
      tempTag = "MÉDIA";
    }

    let cpuColor = "#38bdf8";
    let cpuTag = "ESTÁVEL";
    if (cpuPct >= 85) {
      cpuColor = "#ff3b6b";
      cpuTag = "ALTA";
    } else if (cpuPct >= 55) {
      cpuColor = "rgb(var(--ui-255-208-0))";
      cpuTag = "MODERADA";
    }

    let ramColor = "rgb(var(--ui-255-208-0))";
    let ramTag = "LIVRE";
    if (ramPct >= 85) {
      ramColor = "#ff3b6b";
      ramTag = "ALTA";
    } else if (ramPct >= 65) {
      ramColor = "#b22222";
      ramTag = "ATIVA";
    } else {
      ramColor = "#00ffcc";
      ramTag = "IDEAL";
    }

    const ramUsedGb = (s.ram_used_mb / 1024).toFixed(1);
    const ramTotalGb = (s.ram_total_mb / 1024).toFixed(1);
    const ramFreeGb = Math.max(0, (s.ram_free_mb || Math.max(0, s.ram_total_mb - s.ram_used_mb)) / 1024).toFixed(1);

    const hasGpu = Boolean(s.gpu_name);
    const gpuPct = hasGpu ? Math.min(100, Math.max(0, Number(s.gpu_utilization_pct) || 0)) : 0;
    let gpuColor = "#a855f7";
    let gpuTag = "ESTÁVEL";
    if (gpuPct >= 85) {
      gpuColor = "#ff3b6b";
      gpuTag = "INTENSA";
    } else if (gpuPct >= 55) {
      gpuColor = "rgb(var(--ui-255-208-0))";
      gpuTag = "ATIVA";
    } else {
      gpuColor = "#00ffcc";
    }
    const vramUsed = s.gpu_vram_used_gb != null ? Number(s.gpu_vram_used_gb).toFixed(1) : null;
    const vramTotal = s.gpu_vram_total_gb != null ? Number(s.gpu_vram_total_gb).toFixed(1) : null;
    const vramPct = (s.gpu_vram_used_gb != null && s.gpu_vram_total_gb && s.gpu_vram_total_gb > 0)
      ? Math.min(100, Math.max(2, (s.gpu_vram_used_gb / s.gpu_vram_total_gb) * 100))
      : 0;

    const cleanCpuFull = (s.cpu_model || data.subtitle || "Processador Local")
      .replace(/\(R\)/g, "")
      .replace(/\(TM\)/g, "")
      .replace(/\s+/g, " ")
      .trim();
    const cpuParts = cleanCpuFull.split("@");
    const cleanCpuModel = cpuParts[0].replace(/\bCPU\b/gi, "").replace(/\s+/g, " ").trim() || cleanCpuFull;
    const cpuClock = cpuParts[1] ? cpuParts[1].trim() : "";
    const cpuSpecSub = [cpuClock, s.cpu_cores].filter(Boolean).join(" • ") || "Arquitetura Local";
    const osName = s.os_name || "Windows";
    const osVersion = s.os_version || "Sistema Local";
    const hostLabel = s.hostname && s.hostname !== s.name ? `${s.name} · ${s.hostname}` : s.name;

    const thermalSubparts: string[] = [];
    if (s.gpu_temp_c != null) thermalSubparts.push(`GPU ${Math.round(s.gpu_temp_c)}°C`);
    if (s.cpu_temp_c != null) thermalSubparts.push(`CPU ${Number(s.cpu_temp_c).toFixed(1)}°C`);
    const thermalSub = thermalSubparts.length > 0 ? thermalSubparts.join(" • ") : "Sensor Térmico Principal";

    const cpuOffset = (ringCirc * (1 - cpuPct / 100)).toFixed(2);
    const tempOffset = (ringCirc * (1 - tempPct / 100)).toFixed(2);
    const ramOffset = (ringCirc * (1 - ramPct / 100)).toFixed(2);

    const disk = s.disk_primary;
    const diskPct = disk ? Math.min(100, Math.max(0, Number(disk.percent) || 0)) : 0;
    const diskColor = diskPct >= 90 ? "#ff3b6b" : (diskPct >= 75 ? "rgb(var(--ui-255-208-0))" : "#38bdf8");
    const diskOffset = (ringCirc * (1 - diskPct / 100)).toFixed(2);
    const gpuOffset = (ringCirc * (1 - gpuPct / 100)).toFixed(2);

    const fourthTileHtml = hasGpu
      ? `
        <div class="hud-hw-gauge-tile" style="--tile-accent: ${gpuColor};">
          <div class="hud-hw-gauge-top">
            <div class="hud-hw-gauge-meta">
              <span class="hud-hw-gauge-kicker">PLACA DE VÍDEO</span>
              <div class="hud-hw-gauge-value-row">
                <span class="hud-hw-gauge-big" style="color: ${gpuColor};">${gpuPct.toFixed(0)}<small>%</small></span>
                <span class="hud-hw-state-tag" style="color: ${gpuColor}; border-color: ${gpuColor}55; background: ${gpuColor}18;">${gpuTag}</span>
              </div>
              <span class="hud-hw-gauge-sub">${vramUsed && vramTotal ? `VRAM ${vramUsed} / ${vramTotal} GB` : (s.gpu_temp_c != null ? `Temp ${Math.round(s.gpu_temp_c)}°C` : "Aceleração ativa")}</span>
            </div>
            <div class="hud-hw-arc-wrap">
              <svg viewBox="0 0 54 54" class="hud-hw-arc-svg" aria-hidden="true">
                <circle class="hud-hw-arc-bg" cx="27" cy="27" r="22" />
                <circle class="hud-hw-arc-fill" cx="27" cy="27" r="22" stroke="${gpuColor}" stroke-dasharray="${ringCirc.toFixed(2)}" data-target-offset="${gpuOffset}" style="stroke-dashoffset: ${ringCirc.toFixed(2)};" />
              </svg>
              <span class="hud-hw-arc-icon" style="color: ${gpuColor};">GPU</span>
            </div>
          </div>
          <div class="hud-tech-meter-track">
            <div class="hud-tech-meter-fill" data-target-width="${Math.max(3, vramTotal ? vramPct : gpuPct)}%" style="width: 0%; background: ${gpuColor}; box-shadow: 0 0 12px ${gpuColor}88;"></div>
          </div>
        </div>
      `
      : `
        <div class="hud-hw-gauge-tile" style="--tile-accent: ${diskColor};">
          <div class="hud-hw-gauge-top">
            <div class="hud-hw-gauge-meta">
              <span class="hud-hw-gauge-kicker">DISCO ${disk ? escapeTelemetryHtml(disk.drive) : "LOCAL"}</span>
              <div class="hud-hw-gauge-value-row">
                <span class="hud-hw-gauge-big" style="color: ${diskColor};">${diskPct.toFixed(0)}<small>%</small></span>
                <span class="hud-hw-state-tag" style="color: ${diskColor}; border-color: ${diskColor}55; background: ${diskColor}18;">SSD/HD</span>
              </div>
              <span class="hud-hw-gauge-sub">${disk ? `${disk.free_gb} GB livres de ${disk.total_gb} GB` : "Armazenamento local"}</span>
            </div>
            <div class="hud-hw-arc-wrap">
              <svg viewBox="0 0 54 54" class="hud-hw-arc-svg" aria-hidden="true">
                <circle class="hud-hw-arc-bg" cx="27" cy="27" r="22" />
                <circle class="hud-hw-arc-fill" cx="27" cy="27" r="22" stroke="${diskColor}" stroke-dasharray="${ringCirc.toFixed(2)}" data-target-offset="${diskOffset}" style="stroke-dashoffset: ${ringCirc.toFixed(2)};" />
              </svg>
              <span class="hud-hw-arc-icon" style="color: ${diskColor};">HDD</span>
            </div>
          </div>
          <div class="hud-tech-meter-track">
            <div class="hud-tech-meter-fill" data-target-width="${Math.max(3, diskPct)}%" style="width: 0%; background: ${diskColor}; box-shadow: 0 0 12px ${diskColor}88;"></div>
          </div>
        </div>
      `;

    return `
      <div class="hud-server-col ${statusClass}">
        <div class="hud-hw-identity-row">
          <div class="hud-server-name-wrap">
            <span class="hud-server-dot ${statusClass}"></span>
            <span class="hud-server-title">${escapeTelemetryHtml(hostLabel)}</span>
            <span class="hud-server-ip">${escapeTelemetryHtml(s.ip)}</span>
          </div>
          <span class="hud-server-badge ${statusClass}">${escapeTelemetryHtml(statusText)}</span>
        </div>

        <div class="hud-hw-specs-strip">
          <div class="hud-hw-spec-chip">
            <span class="hud-hw-spec-ico" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="2" y="3" width="20" height="14" rx="2"></rect>
                <line x1="8" y1="21" x2="16" y2="21"></line>
                <line x1="12" y1="17" x2="12" y2="21"></line>
              </svg>
            </span>
            <div class="hud-hw-spec-copy">
              <span class="hud-hw-spec-label">SISTEMA OPERACIONAL</span>
              <span class="hud-hw-spec-val" title="${escapeTelemetryHtml(osName)} (${escapeTelemetryHtml(osVersion)})">${escapeTelemetryHtml(osName)}</span>
              <span class="hud-hw-spec-sub">${escapeTelemetryHtml(osVersion)}</span>
            </div>
          </div>

          <div class="hud-hw-spec-chip">
            <span class="hud-hw-spec-ico" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="4" y="4" width="16" height="16" rx="2"></rect>
                <rect x="9" y="9" width="6" height="6"></rect>
                <line x1="9" y1="1" x2="9" y2="4"></line>
                <line x1="15" y1="1" x2="15" y2="4"></line>
                <line x1="9" y1="20" x2="9" y2="23"></line>
                <line x1="15" y1="20" x2="15" y2="23"></line>
              </svg>
            </span>
            <div class="hud-hw-spec-copy">
              <span class="hud-hw-spec-label">PROCESSADOR</span>
              <span class="hud-hw-spec-val" title="${escapeTelemetryHtml(cleanCpuFull)}">${escapeTelemetryHtml(cleanCpuModel)}</span>
              <span class="hud-hw-spec-sub">${escapeTelemetryHtml(cpuSpecSub)}</span>
            </div>
          </div>

          <div class="hud-hw-spec-chip">
            <span class="hud-hw-spec-ico" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="2" y="6" width="20" height="12" rx="2"></rect>
                <circle cx="8" cy="12" r="2.5"></circle>
                <circle cx="16" cy="12" r="2.5"></circle>
              </svg>
            </span>
            <div class="hud-hw-spec-copy">
              <span class="hud-hw-spec-label">PLACA DE VÍDEO</span>
              <span class="hud-hw-spec-val" title="${escapeTelemetryHtml(s.gpu_name || "Gráficos Integrados")}">${escapeTelemetryHtml(s.gpu_name || "Gráficos Integrados")}</span>
              <span class="hud-hw-spec-sub">${vramTotal ? `${vramTotal} GB VRAM dedicada` : "GPU do sistema"}</span>
            </div>
          </div>
        </div>

        <div class="hud-hw-gauges-grid">
          <div class="hud-hw-gauge-tile" style="--tile-accent: ${cpuColor};">
            <div class="hud-hw-gauge-top">
              <div class="hud-hw-gauge-meta">
                <span class="hud-hw-gauge-kicker">PROCESSADOR (CPU)</span>
                <div class="hud-hw-gauge-value-row">
                  <span class="hud-hw-gauge-big" style="color: ${cpuColor};">${cpuPct.toFixed(1)}<small>%</small></span>
                  <span class="hud-hw-state-tag" style="color: ${cpuColor}; border-color: ${cpuColor}55; background: ${cpuColor}18;">${cpuTag}</span>
                </div>
                <span class="hud-hw-gauge-sub">${escapeTelemetryHtml(s.cpu_cores || "Carga em tempo real")}</span>
              </div>
              <div class="hud-hw-arc-wrap">
                <svg viewBox="0 0 54 54" class="hud-hw-arc-svg" aria-hidden="true">
                  <circle class="hud-hw-arc-bg" cx="27" cy="27" r="22" />
                  <circle class="hud-hw-arc-fill" cx="27" cy="27" r="22" stroke="${cpuColor}" stroke-dasharray="${ringCirc.toFixed(2)}" data-target-offset="${cpuOffset}" style="stroke-dashoffset: ${ringCirc.toFixed(2)};" />
                </svg>
                <span class="hud-hw-arc-icon" style="color: ${cpuColor};">CPU</span>
              </div>
            </div>
            <div class="hud-tech-meter-track">
              <div class="hud-tech-meter-fill" data-target-width="${Math.max(3, cpuPct)}%" style="width: 0%; background: ${cpuColor}; box-shadow: 0 0 12px ${cpuColor}88;"></div>
            </div>
          </div>

          <div class="hud-hw-gauge-tile" style="--tile-accent: ${tempColor};">
            <div class="hud-hw-gauge-top">
              <div class="hud-hw-gauge-meta">
                <span class="hud-hw-gauge-kicker">TEMPERATURA</span>
                <div class="hud-hw-gauge-value-row">
                  <span class="hud-hw-gauge-big" style="color: ${tempColor};">${Math.round(tempVal)}<small>°C</small></span>
                  <span class="hud-hw-state-tag" style="color: ${tempColor}; border-color: ${tempColor}55; background: ${tempColor}18;">${tempTag}</span>
                </div>
                <span class="hud-hw-gauge-sub">${escapeTelemetryHtml(thermalSub)}</span>
              </div>
              <div class="hud-hw-arc-wrap">
                <svg viewBox="0 0 54 54" class="hud-hw-arc-svg" aria-hidden="true">
                  <circle class="hud-hw-arc-bg" cx="27" cy="27" r="22" />
                  <circle class="hud-hw-arc-fill" cx="27" cy="27" r="22" stroke="${tempColor}" stroke-dasharray="${ringCirc.toFixed(2)}" data-target-offset="${tempOffset}" style="stroke-dashoffset: ${ringCirc.toFixed(2)};" />
                </svg>
                <span class="hud-hw-arc-icon" style="color: ${tempColor};">°C</span>
              </div>
            </div>
            <div class="hud-tech-meter-track">
              <div class="hud-tech-meter-fill" data-target-width="${Math.max(4, tempPct)}%" style="width: 0%; background: linear-gradient(90deg, #00ffcc 0%, ${tempColor} 100%); box-shadow: 0 0 12px ${tempColor}88;"></div>
            </div>
          </div>

          <div class="hud-hw-gauge-tile" style="--tile-accent: ${ramColor};">
            <div class="hud-hw-gauge-top">
              <div class="hud-hw-gauge-meta">
                <span class="hud-hw-gauge-kicker">MEMÓRIA RAM</span>
                <div class="hud-hw-gauge-value-row">
                  <span class="hud-hw-gauge-big" style="color: ${ramColor};">${ramPct.toFixed(1)}<small>%</small></span>
                  <span class="hud-hw-state-tag" style="color: ${ramColor}; border-color: ${ramColor}55; background: ${ramColor}18;">${ramTag}</span>
                </div>
                <span class="hud-hw-gauge-sub">${ramUsedGb} / ${ramTotalGb} GB • ${ramFreeGb} GB livres</span>
              </div>
              <div class="hud-hw-arc-wrap">
                <svg viewBox="0 0 54 54" class="hud-hw-arc-svg" aria-hidden="true">
                  <circle class="hud-hw-arc-bg" cx="27" cy="27" r="22" />
                  <circle class="hud-hw-arc-fill" cx="27" cy="27" r="22" stroke="${ramColor}" stroke-dasharray="${ringCirc.toFixed(2)}" data-target-offset="${ramOffset}" style="stroke-dashoffset: ${ringCirc.toFixed(2)};" />
                </svg>
                <span class="hud-hw-arc-icon" style="color: ${ramColor};">RAM</span>
              </div>
            </div>
            <div class="hud-tech-meter-track">
              <div class="hud-tech-meter-fill" data-target-width="${Math.max(3, ramPct)}%" style="width: 0%; background: ${ramColor}; box-shadow: 0 0 12px ${ramColor}88;"></div>
            </div>
          </div>

          ${fourthTileHtml}
        </div>

        <div class="hud-server-footer-meta">
          <span class="hud-meta-chip">
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
            Uptime: ${escapeTelemetryHtml(s.uptime)}
          </span>
          ${disk && hasGpu ? `
            <span class="hud-meta-chip">
              <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12H2"></path><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"></path></svg>
              Disco ${escapeTelemetryHtml(disk.drive)} ${diskPct.toFixed(0)}% (${disk.free_gb} GB livres)
            </span>
          ` : ""}
          <span class="hud-meta-chip">
            <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>
            ${escapeTelemetryHtml(s.load_avg)}
          </span>
        </div>
      </div>
    `;
  }).join("");

  card.innerHTML = `
    <div class="hud-telemetry-grid-bg" aria-hidden="true"></div>
    <span class="hud-tech-corner tl" aria-hidden="true"></span>
    <span class="hud-tech-corner tr" aria-hidden="true"></span>
    <span class="hud-tech-corner bl" aria-hidden="true"></span>
    <span class="hud-tech-corner br" aria-hidden="true"></span>

    <div class="hud-telemetry-topbar">
      <div class="hud-telemetry-brand">
        <span class="hud-telemetry-live-dot"></span>
        <span class="hud-telemetry-heading">${escapeTelemetryHtml(data.title || "TELEMETRIA DE HARDWARE • ESTE COMPUTADOR")}</span>
      </div>
      <div class="hud-telemetry-top-actions">
        <span class="hud-telemetry-phase-pill">TEMPO REAL</span>
        <button type="button" class="hud-telemetry-close-btn" aria-label="Fechar telemetria">×</button>
      </div>
    </div>
    <div class="hud-servers-container">
      ${serversHtml}
    </div>
    <div class="hud-telemetry-bottombar">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: #00ffcc;"></span>
        <span>Diagnóstico Concluído • Telemetria Local Segura</span>
      </div>
      <span class="hud-telemetry-sig">ULTRON NEURAL // HW-SCAN</span>
    </div>
  `;

  const closeBtn = card.querySelector(".hud-telemetry-close-btn") as HTMLButtonElement | null;
  if (closeBtn) {
    closeBtn.addEventListener("click", () => dismissTelemetryHudCard(card));
  }

  hudMediaContainer.appendChild(card);
  applyState("executing");

  // Trigger smooth gauge & arc entrance on next animation frame
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      card.querySelectorAll<HTMLElement>(".hud-tech-meter-fill[data-target-width]").forEach(el => {
        el.style.width = el.dataset.targetWidth || "0%";
      });
      card.querySelectorAll<SVGCircleElement>(".hud-hw-arc-fill[data-target-offset]").forEach(el => {
        el.style.strokeDashoffset = el.dataset.targetOffset || "0";
      });
    });
  });

  const scheduleDismiss = (delayMs: number) => {
    if (hudMediaTimer) clearTimeout(hudMediaTimer);
    hudMediaTimer = setTimeout(() => dismissTelemetryHudCard(card), delayMs);
  };
  card.addEventListener("mouseenter", () => {
    if (hudMediaTimer) {
      clearTimeout(hudMediaTimer);
      hudMediaTimer = null;
    }
  });
  card.addEventListener("mouseleave", () => scheduleDismiss(8000));
  scheduleDismiss(18000);
}

function showHolographicServerTelemetry(data: ServerTelemetryHudData): void {
  if (!hudMediaContainer) return;

  if (data.skip_scan) {
    clearAllHuds();
    renderHardwareTelemetryDashboard(data);
    return;
  }

  const minScanDurationMs = 1450;
  const lockFlashMs = 300;

  if (!telemetryScannerActive) {
    showHardwareTelemetryScanner(data.title || "DIAGNÓSTICO DE HARDWARE • ESTE COMPUTADOR");
  }

  const elapsed = performance.now() - telemetryScanStartedAt;
  const waitBeforeLock = Math.max(0, minScanDurationMs - elapsed);

  if (telemetryScanLockTimer) clearTimeout(telemetryScanLockTimer);
  if (telemetryScanRevealTimer) clearTimeout(telemetryScanRevealTimer);

  telemetryScanLockTimer = setTimeout(() => {
    const scannerCard = hudMediaContainer?.querySelector(".hud-telemetry-scanner-card");
    if (scannerCard) {
      scannerCard.classList.add("is-locking");
      scannerCard.querySelectorAll<HTMLElement>(".hud-scan-probe-state").forEach(el => {
        el.textContent = el.dataset.doneLabel || "OK";
      });
      const pill = scannerCard.querySelector(".hud-telemetry-phase-pill");
      if (pill) {
        pill.classList.remove("is-scanning");
        pill.textContent = "DIAGNÓSTICO OK";
      }
      const statusText = scannerCard.querySelector(".hud-scanner-status-text");
      if (statusText) statusText.textContent = "Sensores sincronizados · Projetando painel...";
    }
    telemetryScanRevealTimer = setTimeout(() => {
      renderHardwareTelemetryDashboard(data);
    }, lockFlashMs);
  }, waitBeforeLock);
}

function showHolographicTopRam(data: TopRamHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const servers = data.servers || [];
  const card = document.createElement("div");
  card.className = "hud-top-ram-card";

  const serversHtml = servers.map(srv => {
    const procs = srv.processes || [];
    const procsHtml = procs.map((p, idx) => {
      const rankNum = idx + 1;
      const rankClass = rankNum === 1 ? "rank-1" : (rankNum === 2 ? "rank-2" : (rankNum === 3 ? "rank-3" : "rank-other"));
      return `
        <div class="hud-ram-row ${rankClass}">
          <div class="hud-ram-rank-badge">#${rankNum}</div>
          <div class="hud-ram-proc-col">
            <div class="hud-ram-proc-name" title="${p.raw_cmd || p.name}">${p.name}</div>
            <div class="hud-ram-proc-meta">PID ${p.pid} • ${p.user} • CPU: ${p.cpu_percent}%</div>
          </div>
          <div class="hud-ram-bar-col">
            <div class="hud-ram-val-wrap">
              <span class="hud-ram-mb">${p.rss_mb} MB</span>
              <span class="hud-ram-pct">${p.mem_percent}%</span>
            </div>
            <div class="hud-ram-meter-track">
              <div class="hud-ram-meter-fill" style="width: ${Math.min(100, Math.max(4, p.mem_percent * 5))}%;"></div>
            </div>
          </div>
        </div>
      `;
    }).join("");

    return `
      <div class="hud-ram-server-section">
        <div class="hud-ram-server-label">
          <span class="hud-ram-server-dot"></span>
          <span>${srv.server_name}</span>
        </div>
        <div class="hud-ram-table">
          ${procsHtml || '<div class="hud-ram-empty">Sem processos reportados</div>'}
        </div>
      </div>
    `;
  }).join("");

  card.innerHTML = `
    <div class="hud-image-header">
      <div class="hud-image-badge">
        <span class="hud-image-badge-dot" style="background: rgb(var(--ui-255-208-0)); box-shadow: 0 0 8px rgb(var(--ui-255-208-0));"></span>
        <span>${data.title || "TOP 5 CONSUMO DE MEMÓRIA RAM"}</span>
      </div>
      <span class="hud-image-source-tag">${data.server_name || "Servidor & Servidor"}</span>
    </div>
    <div class="hud-ram-body">
      ${serversHtml}
    </div>
    <div class="hud-smart-home-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: rgb(var(--ui-255-208-0));"></span>
        <span>Processos mais pesados analisados • Diagnóstico concluído</span>
      </div>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 9500);
}

const agentsHealthMarkup = new WeakMap<Element, string>();
function showHolographicAgentsHealth(data: AgentsHealthHudData): void {
  if (!hudMediaContainer) return;
  const existing = hudMediaContainer.querySelector<HTMLDivElement>('.hud-agents-health-card:not(.is-exiting)');
  if (!existing) {
    clearAllHuds();
    playSound("hud", 0.32);
  }

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const count = (value: unknown): number | null =>
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
  const total = count(data.total);
  const online = count(data.online_count);
  const offline = count(data.offline_count);
  const countsKnown = total !== null && online !== null && offline !== null && online + offline === total;
  const agents = Array.isArray(data.agents)
    ? data.agents.filter(a => a !== null && typeof a === "object") : [];
  const allOk = data.all_ok === true && countsKnown && total! > 0 && online === total && offline === 0
    && agents.length === total && agents.every(a => a.status === "ONLINE");
  const statusKnown = countsKnown && typeof data.all_ok === "boolean" && total! > 0;
  const glowColor = allOk ? "#00ffcc" : statusKnown ? "#ff3366" : "#94a3b8";
  const badgeText = countsKnown ? `${online}/${total} AGENTES ONLINE REPORTADOS` : "TOTAL NÃO INFORMADO";
  const bannerText = allOk ? "AGENTES ONLINE CONFORME TELEMETRIA RECEBIDA"
    : statusKnown ? `${offline} AGENTE(S) OFFLINE REPORTADO(S) • VERIFIQUE O STATUS`
    : "STATUS NÃO INFORMADO • AGUARDANDO TELEMETRIA";
  const gridHtml = agents.map(a => {
    const isOnline = a.status === "ONLINE";
    const isFailed = a.status === "FAIL";
    const statusClass = isOnline ? "is-online" : isFailed ? "is-failed" : "is-unknown";
    const dotColor = isOnline ? "#00ffcc" : isFailed ? "#ff3366" : "#94a3b8";
    const statusText = isOnline ? "ONLINE" : isFailed ? "FALHA" : "NÃO INFORMADO";

    return `
      <div class="hud-agent-chip ${statusClass}">
        <div class="hud-agent-avatar">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 2a5 5 0 0 1 5 5v2a5 5 0 0 1-10 0V7a5 5 0 0 1 5-5z"></path>
            <path d="M19 21v-2a7 7 0 0 0-14 0v2"></path>
          </svg>
        </div>
        <div class="hud-agent-info">
          <span class="hud-agent-name">${escapeDiaryText(typeof a.name === "string" ? a.name : "Agente")}</span>
          <span class="hud-agent-status-label">
            <span class="hud-agent-dot" style="background: ${dotColor}; box-shadow: 0 0 6px ${dotColor};"></span>
            ${statusText}
          </span>
        </div>
      </div>
    `;
  }).join("");

  const card = existing ?? document.createElement("div");
  card.className = "hud-agents-health-card";
  card.style.setProperty("--glow-accent", glowColor);

  const markup = `
    <div class="hud-image-header">
      <div class="hud-image-badge">
        <span class="hud-image-badge-dot" style="background: ${glowColor}; box-shadow: 0 0 8px ${glowColor};"></span>
        <span>FAMÍLIA Servidor • ${total === null ? "TOTAL NÃO INFORMADO" : `${total} AGENTES REPORTADOS`}</span>
      </div>
      <span class="hud-image-source-tag">${badgeText}</span>
    </div>
    <div class="hud-agents-banner ${allOk ? 'is-ok' : 'is-warn'}">
      <span class="hud-agents-banner-icon">${allOk ? '✓' : '⚠️'}</span>
      <span>${bannerText}</span>
    </div>
    <div class="hud-agents-grid">
      ${gridHtml}
    </div>
    <div class="hud-smart-home-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${glowColor};"></span>
        <span>Malha Neural Servidor • </span>
      </div>
    </div>
  `;

  if (agentsHealthMarkup.get(card) !== markup) {
    card.innerHTML = markup;
    agentsHealthMarkup.set(card, markup);
  }
  if (!existing) {
    hudMediaContainer.appendChild(card);
    applyState("executing");
  }

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

function showHolographicGuardianSecurity(data: GuardianSecurityHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const sev = data.severity;
  let glowColor = "#94a3b8";
  let badgeText = "STATUS NÃO INFORMADO";
  let bannerClass = "is-attention";
  let bannerIcon = "ℹ️";
  let bannerText = "SEM DADOS DE STATUS • AGUARDANDO TELEMETRIA";
  const findings = Array.isArray(data.findings)
    ? data.findings.filter(value => typeof value === "string") : [];

  if (sev === "normal") {
    glowColor = "#00ffcc";
    badgeText = "STATUS NORMAL REPORTADO";
    bannerClass = "is-ok";
    bannerIcon = "✓";
    bannerText = "NENHUM SINAL CRÍTICO REPORTADO • NÃO É GARANTIA DE SEGURANÇA";
  }

  if (sev === "attention") {
    glowColor = "rgb(var(--ui-255-208-0))";
    badgeText = "ATENÇÃO DEFENSIVA • SINAIS REPORTADOS";
    bannerClass = "is-attention";
    bannerIcon = "⚠️";
    bannerText = findings.length > 0 ? findings.join(" • ").toUpperCase() : "ALERTAS DE SEGURANÇA REPORTADOS";
  } else if (sev === "urgent") {
    glowColor = "#ff3366";
    badgeText = "ALERTA CRÍTICO REPORTADO";
    bannerClass = "is-urgent";
    bannerIcon = "🚨";
    bannerText = findings.length > 0 ? findings.join(" • ").toUpperCase() : "SINAIS CRÍTICOS REPORTADOS • VERIFIQUE A ORIGEM";
  }

  const count = (value: unknown): number | null =>
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
  const extCount = count(data.external_logins_count);
  const extColor = extCount === null ? "#94a3b8" : extCount === 0 ? "#00ffcc" : "#ff3366";
  const extText = extCount === null ? "Não informado" : `${extCount} Login(s) Externo(s) Reportado(s)`;

  const failedPass = typeof data.failed_password_recent === "boolean" ? data.failed_password_recent : null;
  const passColor = failedPass === null ? "#94a3b8" : !failedPass ? "#00ffcc" : "rgb(var(--ui-255-208-0))";
  const passText = failedPass === null ? "Não informado" : !failedPass ? "Nenhuma falha reportada" : "Falhas de senha reportadas";

  const unexpCount = count(data.unexpected_ports_count);
  const portColor = unexpCount === null ? "#94a3b8" : unexpCount === 0 ? "#00ffcc" : "rgb(var(--ui-255-208-0))";
  const portText = unexpCount === null ? "Não informado" : `${unexpCount} Porta(s) Não Mapeada(s) Reportada(s)`;

  const srvOk = count(data.services_ok);
  const srvTot = count(data.services_total);
  const srvKnown = srvOk !== null && srvTot !== null && srvOk <= srvTot;
  const srvAllOk = srvKnown && srvTot! > 0 && srvOk === srvTot;
  const srvColor = !srvKnown || srvTot === 0 ? "#94a3b8" : srvAllOk ? "#00ffcc" : "#ff3366";
  const srvText = srvKnown ? `${srvOk}/${srvTot} Serviços Ativos Reportados` : "Não informado";

  const card = document.createElement("div");
  card.className = "hud-guardian-security-card";
  card.style.setProperty("--glow-accent", glowColor);

  card.innerHTML = `
    <div class="hud-image-header">
      <div class="hud-image-badge">
        <span class="hud-image-badge-dot" style="background: ${glowColor}; box-shadow: 0 0 8px ${glowColor};"></span>
        <span>Servidor GUARDIÃO • SENTINELA DEFENSIVA</span>
      </div>
      <span class="hud-image-source-tag">${badgeText}</span>
    </div>
    <div class="hud-security-banner ${bannerClass}">
      <span style="font-size: 14px;">${bannerIcon}</span>
      <span>${escapeDiaryText(bannerText)}</span>
    </div>
    <div class="hud-security-metrics-grid">
      <div class="hud-security-metric-tile">
        <div class="hud-security-tile-header">
          <span class="hud-security-tile-dot" style="background: ${extColor}; box-shadow: 0 0 6px ${extColor};"></span>
          <span>Acessos Externos SSH</span>
        </div>
        <div class="hud-security-tile-value" style="color: ${extColor};">${extText}</div>
        <div class="hud-security-tile-sub">Origem fora da rede autorizada</div>
      </div>
      <div class="hud-security-metric-tile">
        <div class="hud-security-tile-header">
          <span class="hud-security-tile-dot" style="background: ${passColor}; box-shadow: 0 0 6px ${passColor};"></span>
          <span>Tentativas de Senha SSH</span>
        </div>
        <div class="hud-security-tile-value" style="color: ${passColor};">${passText}</div>
        <div class="hud-security-tile-sub">Auditoria brute-force preventiva</div>
      </div>
      <div class="hud-security-metric-tile">
        <div class="hud-security-tile-header">
          <span class="hud-security-tile-dot" style="background: ${portColor}; box-shadow: 0 0 6px ${portColor};"></span>
          <span>Portas Públicas Ouvintes</span>
        </div>
        <div class="hud-security-tile-value" style="color: ${portColor};">${portText}</div>
        <div class="hud-security-tile-sub">Conferência de portas abertas</div>
      </div>
      <div class="hud-security-metric-tile">
        <div class="hud-security-tile-header">
          <span class="hud-security-tile-dot" style="background: ${srvColor}; box-shadow: 0 0 6px ${srvColor};"></span>
          <span>Serviços Sentinelas</span>
        </div>
        <div class="hud-security-tile-value" style="color: ${srvColor};">${srvText}</div>
        <div class="hud-security-tile-sub">Monitoramento ativo de integridade</div>
      </div>
    </div>
    <div class="hud-smart-home-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${glowColor};"></span>
        <span>Guardian Sentinel • Defesa Ativa</span>
      </div>
      <span class="hud-smart-host-tag">Telemetria reportada</span>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 10500);
}

// ── Holographic Weather HUD (Previsão e dados opcionais autorizados) ─────────
interface WeatherHudData {
  type?: "weather_hud";
  location: string;
  temp_c: number;
  feels_like_c: number;
  temp_min: number;
  temp_max: number;
  condition_text: string;
  condition_emoji?: string;
  temp_emoji?: string;
  icon_type: "sun" | "moon" | "cloudy_day" | "cloudy_night" | "cloudy" | "rainy_day" | "rainy_night" | "rain" | "storm" | "snow" | "fog" | string;
  is_day: boolean;
  humidity: number;
  wind_kmh: number;
  rain_prob: number;
  rain_mm: number;
  indoor_temp_c?: number | null;
  indoor_label?: string;
  source?: string;
  updated_at?: string;
  forecast_at?: string;
}

function renderWeatherCelestialIcon(iconType: string, _isDay: boolean): string {
  switch (iconType) {
    case "sun":
      return `
        <div class="weather-icon-sun-wrap">
          <div class="weather-sun-core"></div>
        </div>
      `;
    case "moon":
      return `
        <div class="weather-icon-moon-wrap">
          <div class="weather-moon-crescent"></div>
          <div class="weather-moon-stars">
            <span class="weather-star s1">✦</span>
            <span class="weather-star s2">✦</span>
            <span class="weather-star s3">✦</span>
          </div>
        </div>
      `;
    case "rainy_day":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-sun-mini"></div>
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "rainy_night":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-moon-mini"></div>
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "rain":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "storm":
      return `
        <div class="weather-icon-storm-wrap">
          <div class="weather-cloud storm-cloud"></div>
          <div class="weather-lightning-bolt">⚡</div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
          </div>
        </div>
      `;
    case "snow":
      return `
        <div class="weather-icon-snow-wrap">
          <div class="weather-cloud"></div>
          <div class="weather-snow-flakes">
            <span class="flake f1">❄</span>
            <span class="flake f2">❄</span>
            <span class="flake f3">❄</span>
          </div>
        </div>
      `;
    case "fog":
      return `
        <div class="weather-icon-fog-wrap">
          <div class="fog-line f1"></div>
          <div class="fog-line f2"></div>
          <div class="fog-line f3"></div>
        </div>
      `;
    case "cloudy_day":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-sun-mini"></div>
          <div class="weather-cloud"></div>
        </div>
      `;
    case "cloudy_night":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-moon-mini"></div>
          <div class="weather-cloud"></div>
        </div>
      `;
    case "cloudy":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-cloud cloud-neutral"></div>
        </div>
      `;
    default:
      return `
        <div class="weather-icon-neutral-wrap">
          <div class="weather-horizon-ring"></div>
          <div class="weather-horizon-line"></div>
        </div>
      `;
  }
}

function showHolographicWeather(data: WeatherHudData): void {
  if (!hudMediaContainer) return;
  if (!data || typeof data !== "object" || Array.isArray(data)) data = {} as WeatherHudData;
  clearAllHuds();
  playSound("hud", 0.34);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const esc = (value: unknown, fallback = ""): string => escapeDiaryText(safeHudText(value, fallback));
  const reading = (value: unknown, digits: number | null = null, min = -Infinity, max = Infinity): string => {
    if (typeof value !== "number" || !Number.isFinite(value) || value < min || value > max) return "—";
    return digits === null ? String(value) : value.toFixed(digits);
  };
  const location = safeHudText(data.location, "Local não informado");
  const isDay = data.is_day === true ? true : data.is_day === false ? false : null;
  const knownIcon = ["sun","moon","cloudy_day","cloudy_night","cloudy","rainy_day","rainy_night","rain","storm","snow","fog","unknown"].includes(data.icon_type);
  const indoorValid = typeof data.indoor_temp_c === "number" && Number.isFinite(data.indoor_temp_c);
  const fallbackCondEmoji = (iconType: string): string => {
    switch (iconType) {
      case "sun": return "☀️";
      case "moon": return "🌙";
      case "cloudy_day": return "⛅";
      case "cloudy_night":
      case "cloudy": return "☁️";
      case "rainy_day": return "🌦️";
      case "rainy_night":
      case "rain": return "🌧️";
      case "storm": return "⛈️";
      case "snow": return "❄️";
      case "fog": return "🌫️";
      default: return "";
    }
  };
  const fallbackTempEmoji = (tempVal: unknown): string => {
    if (typeof tempVal !== "number" || !Number.isFinite(tempVal)) return "";
    if (tempVal >= 32) return "🔥";
    if (tempVal >= 25) return "☀️";
    if (tempVal >= 18) return "🌤️";
    if (tempVal >= 11) return "🧥";
    return "❄️";
  };
  const condEmojiText = safeHudText(data.condition_emoji, fallbackCondEmoji(data.icon_type));
  const tempEmojiText = safeHudText(data.temp_emoji, fallbackTempEmoji(data.temp_c));
  const card = document.createElement("div");
  card.className = "hud-weather-card";
  card.innerHTML = `
    <div class="hud-weather-header">
      <div class="hud-weather-badge">
        <span class="hud-weather-badge-dot"></span>
        <span>PREVISÃO METEOROLÓGICA • ESTIMATIVA</span>
      </div>
      <span class="hud-weather-location-tag">${esc(location)}</span>
    </div>

    <div class="hud-weather-body">
      <!-- Bloco Celestial com Ícone Dinâmico -->
      <div class="hud-weather-celestial-block">
        <div class="hud-weather-icon-stage">
          ${knownIcon ? renderWeatherCelestialIcon(data.icon_type, isDay === true) : ""}
        </div>
        <div class="hud-weather-condition-row">
          ${condEmojiText ? `<span class="hud-weather-condition-emoji">${esc(condEmojiText)}</span>` : ""}
          <span class="hud-weather-condition-title">${esc(data.condition_text, "Condição não informada")}</span>
        </div>
        <span class="hud-weather-time-indicator">${isDay === null ? 'Período não informado' : isDay ? '✦ Período Diurno' : '✦ Noite Estelar'}</span>
        <span class="hud-weather-time-indicator">${esc(data.source, "Fonte não informada")} • ${esc(data.updated_at, "Atualização não informada")}</span>
        <span class="hud-weather-time-indicator">Intervalo: ${esc(data.forecast_at, "Intervalo não informado")} • previsão de modelo, não medição local</span>
        ${data.source === 'MET Norway' ? '<span class="hud-weather-time-indicator"><a href="https://www.met.no/" target="_blank" rel="noopener noreferrer">MET Norway</a> • <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></span>' : ''}
      </div>

      <!-- Externa e leitura interna opcional -->
      <div class="hud-weather-data-block">
        <!-- Externa -->
        <div class="hud-temp-card outdoor">
          <div class="hud-temp-tag">
            <span class="hud-temp-dot outdoor-dot"></span>
            <span>EXTERNA • ${esc(location.split(',')[0])}</span>
          </div>
          <div class="hud-temp-main-row">
            <span class="hud-temp-digits">${reading(data.temp_c, 1)}°</span>
            ${tempEmojiText ? `<span class="hud-temp-emoji">${esc(tempEmojiText)}</span>` : ""}
            <div class="hud-temp-extra-col">
              <span class="hud-temp-feels">Sensação ${reading(data.feels_like_c, 1)}°C</span>
              <span class="hud-temp-range">Mín ${reading(data.temp_min, 0)}° • Máx ${reading(data.temp_max, 0)}°</span>
            </div>
          </div>
          <div class="hud-weather-metrics-grid">
            <div class="weather-metric-item">
              <span class="weather-metric-label">🌧️ Chuva</span>
              <span class="weather-metric-val">${reading(data.rain_prob, null, 0, 100)}% (${reading(data.rain_mm, null, 0)}mm)</span>
            </div>
            <div class="weather-metric-item">
              <span class="weather-metric-label">💧 Umidade</span>
              <span class="weather-metric-val">${reading(data.humidity, null, 0, 100)}%</span>
            </div>
            <div class="weather-metric-item">
              <span class="weather-metric-label">💨 Vento</span>
              <span class="weather-metric-val">${reading(data.wind_kmh, null, 0)} km/h</span>
            </div>
          </div>
        </div>

        <!-- Leitura interna opcional, sem presumir fornecedor -->
        ${indoorValid ? `
        <div class="hud-temp-card indoor">
          <div class="hud-temp-tag">
            <span class="hud-temp-dot indoor-dot"></span>
            <span>INTERNA • LEITURA INFORMADA</span>
          </div>
          <div class="hud-temp-main-row">
            <span class="hud-temp-digits indoor-digits">${reading(data.indoor_temp_c, 1)}°</span>
            <div class="hud-temp-extra-col">
              <span class="hud-indoor-source">${esc(data.indoor_label, "Fonte não informada")}</span>
              <span class="hud-indoor-status">Origem e atualização não verificadas</span>
            </div>
          </div>
        </div>
        ` : ''}
      </div>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

(window as unknown as {
  showHolographicImage: typeof showHolographicImage;
  showHolographicNews: typeof showHolographicNews;
  showHolographicLocalMedia: typeof showHolographicLocalMedia;
  showHolographicSmartHome: typeof showHolographicSmartHome;
  showHolographicServerTelemetry: typeof showHolographicServerTelemetry;
  showHolographicTopRam: typeof showHolographicTopRam;
  showHolographicAgentsHealth: typeof showHolographicAgentsHealth;
  showHolographicWeather: typeof showHolographicWeather;
}).showHolographicImage = showHolographicImage;
(window as unknown as { showHolographicNews: typeof showHolographicNews }).showHolographicNews = showHolographicNews;
(window as unknown as { showHolographicLocalMedia: typeof showHolographicLocalMedia }).showHolographicLocalMedia = showHolographicLocalMedia;
(window as unknown as { showHolographicSmartHome: typeof showHolographicSmartHome }).showHolographicSmartHome = showHolographicSmartHome;
(window as unknown as { showHolographicServerTelemetry: typeof showHolographicServerTelemetry }).showHolographicServerTelemetry = showHolographicServerTelemetry;
(window as unknown as { showHardwareTelemetryScanner: typeof showHardwareTelemetryScanner }).showHardwareTelemetryScanner = showHardwareTelemetryScanner;
(window as unknown as { showHolographicTopRam: typeof showHolographicTopRam }).showHolographicTopRam = showHolographicTopRam;
(window as unknown as { showHolographicAgentsHealth: typeof showHolographicAgentsHealth }).showHolographicAgentsHealth = showHolographicAgentsHealth;
(window as unknown as { showHolographicWeather: typeof showHolographicWeather }).showHolographicWeather = showHolographicWeather;

// ── Holographic Typographic Word Display (Letras Projetadas na Tela) ────────
let hudWordTimer: ReturnType<typeof setTimeout> | null = null;
let hudWordExitTimer: ReturnType<typeof setTimeout> | null = null;

function closeHolographicWord(): void {
  if (!hudWordContainer) return;
  if (hudWordTimer) {
    clearTimeout(hudWordTimer);
    hudWordTimer = null;
  }
  const card = hudWordContainer.querySelector(".hud-word-card");
  if (card) {
    card.classList.add("is-exiting");
    if (hudWordExitTimer) clearTimeout(hudWordExitTimer);
    hudWordExitTimer = setTimeout(() => {
      if (hudWordContainer) hudWordContainer.innerHTML = "";
    }, 650);
  } else {
    hudWordContainer.innerHTML = "";
  }
}

function showHolographicWord(word: string, durationSeconds: number = 7): void {
  if (!hudWordContainer) return;
  clearAllHuds();
  playSound("hud", 0.34);

  if (hudWordTimer) {
    clearTimeout(hudWordTimer);
    hudWordTimer = null;
  }
  if (hudWordExitTimer) {
    clearTimeout(hudWordExitTimer);
    hudWordExitTimer = null;
  }

  const cleanWord = (word || "").trim().toUpperCase();
  if (!cleanWord) return;

  const letters = Array.from(cleanWord);

  const activePersonaLabel = personaName(activePersona).toUpperCase();

  const card = document.createElement("div");
  card.className = "hud-word-card";
  card.innerHTML = `
    <div class="hud-word-header">
      <span class="hud-word-dot"></span>
      <span class="hud-word-kicker">RESSONÂNCIA & AFETO ${escapeDiaryText(activePersonaLabel)}</span>
      <span class="hud-word-dot"></span>
    </div>

    <div class="hud-word-display"></div>

    <div class="hud-word-footer">
      <span class="hud-word-sparkle">✦</span>
      <span class="hud-word-sub">Sentimento & Potência de Agir</span>
      <span class="hud-word-sparkle">✦</span>
    </div>
  `;

  const display = card.querySelector<HTMLElement>(".hud-word-display")!;
  display.setAttribute("aria-label", cleanWord);
  letters.forEach((char, i) => {
    const span = document.createElement("span");
    span.className = "hud-word-char";
    span.style.animationDelay = `${(i * 0.07).toFixed(2)}s`;
    span.textContent = char === " " ? "\u00a0" : char;
    display.appendChild(span);
  });

  hudWordContainer.appendChild(card);
  applyState("speaking");

  hudWordTimer = setTimeout(() => {
    closeHolographicWord();
  }, durationSeconds * 1000);
}

(window as unknown as { showHolographicWord: typeof showHolographicWord }).showHolographicWord = showHolographicWord;
(window as unknown as { closeHolographicWord: typeof closeHolographicWord }).closeHolographicWord = closeHolographicWord;

// ── Holographic Song Title Display (Projeção Central do Nome da Música) ───
let hudSongTimer: ReturnType<typeof setTimeout> | null = null;
let hudSongExitTimer: ReturnType<typeof setTimeout> | null = null;

function closeHolographicSongTitle(): void {
  if (!hudWordContainer) return;
  if (hudSongTimer) {
    clearTimeout(hudSongTimer);
    hudSongTimer = null;
  }
  const card = hudWordContainer.querySelector(".hud-song-card");
  if (card) {
    card.classList.add("is-exiting");
    if (hudSongExitTimer) clearTimeout(hudSongExitTimer);
    hudSongExitTimer = setTimeout(() => {
      if (hudWordContainer) hudWordContainer.innerHTML = "";
    }, 650);
  } else {
    hudWordContainer.innerHTML = "";
  }
}

function showHolographicSongTitle(title: string, artist: string, durationSeconds: number = 7): void {
  if (!hudWordContainer) return;
  clearAllHuds();
  playSound("hud", 0.38);

  if (hudSongTimer) {
    clearTimeout(hudSongTimer);
    hudSongTimer = null;
  }
  if (hudSongExitTimer) {
    clearTimeout(hudSongExitTimer);
    hudSongExitTimer = null;
  }

  const cleanTitle = (title || "").trim() || "Música Desconhecida";
  const cleanArtist = (artist || "").trim() || "Artista Local";

  const card = document.createElement("div");
  card.className = "hud-song-card";
  card.innerHTML = `
    <div class="hud-song-header">
      <span class="hud-song-dot" aria-hidden="true"></span>
      <span class="hud-song-kicker">Faixa atual</span>
    </div>

    <div class="hud-song-details">
      <div class="hud-song-title"></div>
      <div class="hud-song-divider" aria-hidden="true"></div>
      <div class="hud-song-artist"></div>
    </div>
  `;

  for (const [selector, value] of [
    [".hud-song-title", cleanTitle], [".hud-song-artist", cleanArtist],
  ]) {
    const node = card.querySelector<HTMLElement>(selector)!;
    node.textContent = value;
    node.title = value;
  }
  hudWordContainer.appendChild(card);
  applyState("speaking");

  hudSongTimer = setTimeout(() => {
    closeHolographicSongTitle();
  }, durationSeconds * 1000);
}

(window as unknown as { showHolographicSongTitle: typeof showHolographicSongTitle }).showHolographicSongTitle = showHolographicSongTitle;
(window as unknown as { closeHolographicSongTitle: typeof closeHolographicSongTitle }).closeHolographicSongTitle = closeHolographicSongTitle;

// ── Holographic Celestial Planet Telemetry Display ──────────────────────────
let hudCelestialTimer: ReturnType<typeof setTimeout> | null = null;
let hudCelestialExitTimer: ReturnType<typeof setTimeout> | null = null;

interface PlanetMorphPayload {
  type?: "planet_morph";
  planet?: string;
  name?: string;
  english?: string;
  diameter?: string;
  distance?: string;
  rotation?: string;
  axial_tilt?: string;
  gravity?: string;
  colors?: string[];
  duration?: number;
}

function closeHolographicPlanet(): void {
  if (!hudCelestialContainer) return;
  if (hudCelestialTimer) {
    clearTimeout(hudCelestialTimer);
    hudCelestialTimer = null;
  }
  const card = hudCelestialContainer.querySelector(".hud-celestial-card");
  if (card) {
    card.classList.add("is-exiting");
    if (hudCelestialExitTimer) clearTimeout(hudCelestialExitTimer);
    hudCelestialExitTimer = setTimeout(() => {
      if (hudCelestialContainer) hudCelestialContainer.innerHTML = "";
    }, 550);
  } else {
    hudCelestialContainer.innerHTML = "";
  }
  if (typeof orb !== "undefined" && orb && typeof orb.setPlanetMorph === "function") {
    orb.setPlanetMorph(null);
    if (isFaceActive) {
      orb.setFaceMorph(true);
      if (typeof actionEffects !== "undefined") {
        actionEffects.setFaceMode(true);
      }
    }
  }
}

let lastResetOrbTimestamp = 0;

function resetOrbToNormal(): void {
  const now = performance.now();
  if (now - lastResetOrbTimestamp < 650) {
    return;
  }
  lastResetOrbTimestamp = now;

  if (hudCelestialTimer) {
    clearTimeout(hudCelestialTimer);
    hudCelestialTimer = null;
  }
  if (isFaceActive) {
    isFaceActive = false;
  }
  if (typeof actionEffects !== "undefined") {
    actionEffects.setFaceMode(false);
  }
  closeHolographicPlanet();
  closeHolographicWord();
  orb.resetToNormal();
  playResetOrbSound(0.90);
}

(window as unknown as { resetOrbToNormal: typeof resetOrbToNormal }).resetOrbToNormal = resetOrbToNormal;

function showHolographicPlanet(data: PlanetMorphPayload): void {
  if (hudCelestialContainer) {
    const celHost = hudCelestialContainer as unknown as { __hudExitTimer?: ReturnType<typeof setTimeout> | null };
    if (celHost.__hudExitTimer) {
      clearTimeout(celHost.__hudExitTimer);
      celHost.__hudExitTimer = null;
    }
  }
  if(data.planet==='sistema_solar'){
    closeHolographicPlanet();
    if(hudCelestialExitTimer){clearTimeout(hudCelestialExitTimer);hudCelestialExitTimer=null;}
    if(hudCelestialTimer)clearTimeout(hudCelestialTimer);
    const card=document.createElement('div');card.className='holo-solar-control';
    const note=document.createElement('span');note.textContent='Sol + oito planetas · representação didática';
    const back=document.createElement('button');back.textContent='Voltar ao orbe';back.addEventListener('click',resetOrbToNormal);
    card.append(note,back);hudCelestialContainer?.replaceChildren(card);
    hudCelestialTimer=setTimeout(()=>{closeHolographicPlanet();orb.setPlanetMorph(null)},(data.duration||120)*1000);
    return;
  }
  if (!hudCelestialContainer) return;
  hudCelestialContainer.innerHTML = "";
  clearAllHuds({ preserveCelestial: true });
  playSound("hud", 0.38);
  if (typeof orb !== "undefined" && orb && typeof orb.setPlanetMorph === "function") {
    orb.setPlanetMorph(data.planet || "terra", data.duration || 30);
  }

  if (hudCelestialTimer) {
    clearTimeout(hudCelestialTimer);
    hudCelestialTimer = null;
  }
  if (hudCelestialExitTimer) {
    clearTimeout(hudCelestialExitTimer);
    hudCelestialExitTimer = null;
  }

  const name = data.name || "Corpo Celeste";
  const english = data.english || "";
  const diameter = data.diameter || "—";
  const distance = data.distance || "—";
  const rotation = data.rotation || "—";
  const tilt = data.axial_tilt || "—";
  const gravity = data.gravity || "—";
  const duration = data.duration || 30;

  const card = document.createElement("div");
  card.className = "hud-celestial-card";
  card.innerHTML = `
    <div class="hud-celestial-header">
      <div class="hud-celestial-badge">
        <span class="hud-celestial-dot"></span>
        <span>PROJEÇÃO CELESTE 3D</span>
      </div>
      <span class="hud-celestial-id">${english ? english.toUpperCase() : "SISTEMA SOLAR"}</span>
      <button class="hud-celestial-close-btn" type="button" aria-label="Fechar Telemetria" title="Fechar Telemetria">✕</button>
    </div>

    <div class="hud-celestial-main">
      <div class="hud-celestial-title-row">
        <h2 class="hud-celestial-name">${name}</h2>
        <span class="hud-celestial-subtag">Escultura de Partículas 3D Ativa</span>
      </div>

      <div class="hud-celestial-grid">
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">DIÂMETRO</span>
          <span class="hud-celestial-val">${diameter}</span>
        </div>
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">DISTÂNCIA</span>
          <span class="hud-celestial-val">${distance}</span>
        </div>
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">ROTAÇÃO</span>
          <span class="hud-celestial-val">${rotation}</span>
        </div>
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">INCLINAÇÃO</span>
          <span class="hud-celestial-val">${tilt}</span>
        </div>
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">GRAVIDADE</span>
          <span class="hud-celestial-val">${gravity}</span>
        </div>
        <div class="hud-celestial-metric">
          <span class="hud-celestial-label">DINÂMICA</span>
          <span class="hud-celestial-val">Orbital 3D</span>
        </div>
      </div>
    </div>

    <div class="hud-celestial-footer">
      <div class="hud-celestial-status">
        <span class="hud-celestial-status-pulse"></span>
        <span>Partículas sintonizadas • Eixo de rotação fiel</span>
      </div>
      <div class="hud-celestial-progress-track">
        <div class="hud-celestial-progress-bar" style="animation-duration: ${duration}s;"></div>
      </div>
    </div>
  `;

  const closeBtn = card.querySelector(".hud-celestial-close-btn");
  closeBtn?.addEventListener("click", () => {
    resetOrbToNormal();
  });

  hudCelestialContainer.appendChild(card);
  applyState("speaking");

  hudCelestialTimer = setTimeout(() => {
    closeHolographicPlanet();
    orb.setPlanetMorph(null);
  }, duration * 1000);
}

(window as unknown as { showHolographicPlanet: typeof showHolographicPlanet }).showHolographicPlanet = showHolographicPlanet;
(window as unknown as { closeHolographicPlanet: typeof closeHolographicPlanet }).closeHolographicPlanet = closeHolographicPlanet;

// ── Holographic Blackboard Slate HUD (Lousa Holográfica Didática) ────────────
interface BlackboardHudData {
  type?: "blackboard_hud";
  topic?: string;
  category?: "recipe" | "science" | "concept" | "code" | "general" | string;
  title: string;
  content?: string;
  items?: string[];
  notes?: string;
  diagram_type?: "h2o" | "recipe" | "flowchart" | "generic" | "none" | string;
  diagram_data?: Record<string, unknown>;
}

function formatChalkInline(text: string): string {
  if (!text) return "";
  let out = escapeDiaryText(text).replace(/\*\*([^*]+)\*\*/g, '<strong class="chalk-bold">$1</strong>');
  out = out.replace(/(^|[^*])\*([^*]+)\*/g, '$1<em class="chalk-italic">$2</em>');
  return out;
}

function parseChalkMarkdown(raw: string): string {
  if (!raw) return "";
  const lines = raw.split(/\r?\n/);
  const elements: string[] = [];
  let currentList: string[] = [];
  let isNumberedList = false;

  function flushList() {
    if (currentList.length > 0) {
      const listClass = isNumberedList ? "blackboard-steps-list" : "blackboard-items-container";
      elements.push(`<div class="${listClass}">${currentList.join("")}</div>`);
      currentList = [];
      isNumberedList = false;
    }
  }

  for (let line of lines) {
    line = line.trim();
    if (!line) {
      flushList();
      continue;
    }

    // Se for cabeçalho de seção: **Ingredientes:** ou ### Título ou Ingredientes:
    const isHeader = (line.startsWith("**") && line.endsWith("**")) ||
      line.startsWith("###") ||
      line.startsWith("##") ||
      (/^\*\s+[A-Za-zÀ-ÖØ-öø-ÿ\s]{2,}:$/.test(line)) ||
      (/^[A-Za-zÀ-ÖØ-öø-ÿ\s]{3,}:$/.test(line) && line.length < 35 && !line.includes("http"));

    if (isHeader) {
      flushList();
      let cleanHead = line.replace(/^[#*\s]+/, "").replace(/[*:]+$/, "").trim();
      elements.push(`
        <div class="chalk-section-header">
          <span class="chalk-section-bullet">✧</span>
          <h3 class="chalk-section-title">${formatChalkInline(cleanHead)}</h3>
        </div>
      `);
      continue;
    }

    // Se for item numerado: 1. Passo ou 1) Passo
    const numMatch = line.match(/^(\d+)[\.\)]\s+(.+)$/);
    if (numMatch) {
      if (!isNumberedList && currentList.length > 0) flushList();
      isNumberedList = true;
      const num = numMatch[1];
      const text = numMatch[2];
      currentList.push(`
        <div class="blackboard-item is-step">
          <span class="chalk-step-badge">${num}</span>
          <span class="chalk-item-text">${formatChalkInline(text)}</span>
        </div>
      `);
      continue;
    }

    // Se for item de marcador (* item, - item, • item)
    const bulletMatch = line.match(/^[-*•]\s+(.+)$/);
    if (bulletMatch) {
      if (isNumberedList && currentList.length > 0) flushList();
      isNumberedList = false;
      const text = bulletMatch[1];
      currentList.push(`
        <div class="blackboard-item">
          <span class="chalk-bullet">✦</span>
          <span class="chalk-item-text">${formatChalkInline(text)}</span>
        </div>
      `);
      continue;
    }

    // Se for nota ou observação
    if (line.toLowerCase().startsWith("dica:") || line.toLowerCase().startsWith("obs:") || line.toLowerCase().startsWith("nota:") || line.startsWith(">")) {
      flushList();
      const cleanNote = line.replace(/^>\s*/, "");
      elements.push(`
        <div class="blackboard-notes-box">
          <span class="chalk-notes-pin">📌</span>
          <p class="chalk-notes-text">${formatChalkInline(cleanNote)}</p>
        </div>
      `);
      continue;
    }

    // Se for fórmula ou equação destacada: Fórmula: ... ou Equação: ... ou [Fórmula]
    const formulaMatch = line.match(/^(?:fórmula|formula|equação|equacao|lei|cálculo|calculo):\s*(.+)$/i);
    if (formulaMatch || (line.startsWith("$$") && line.endsWith("$$")) || (line.startsWith("`") && line.endsWith("`") && line.includes("="))) {
      flushList();
      const formulaText = formulaMatch ? formulaMatch[1] : line.replace(/^[\$`]+|[\$`]+$/g, "").trim();
      elements.push(`
        <div class="chalk-formula-card">
          <div class="chalk-formula-badge">
            <span class="chalk-dot"></span>
            <span>FÓRMULA & GEOMETRIA</span>
          </div>
          <div class="chalk-formula-content">${formatChalkInline(formulaText)}</div>
        </div>
      `);
      continue;
    }

    // Parágrafo genérico de giz
    flushList();
    elements.push(`
      <p class="chalk-paragraph">${formatChalkInline(line)}</p>
    `);
  }

  flushList();
  return elements.join("");
}

interface ConatusEmotionPill {
  label: string;
  color: string;
  category: string;
  is_active?: boolean;
}

interface ConatusHudData {
  type?: "conatus_hud";
  agent?: string;
  score: number;
  delta?: number;
  emotion?: string;
  affect: string;
  color?: string;
  category?: string;
  word: string;
  reflection: string;
  mood_tier?: "baixo" | "mediano" | "alto" | string;
  mood_label?: string;
  voice_tone?: string;
  palette?: ConatusEmotionPill[];
  metrics?: {
    tasks_completed?: number;
    praises_received?: number;
    scolds_received?: number;
    errors_total?: number;
    creative_moments?: number;
  };
  praise_count?: number;
  success_count?: number;
  last_event?: string;
}

const LUNA_EMOTIONS_DEFAULT_PALETTE: ConatusEmotionPill[] = [
  // 💖 Positivas
  { label: "alegria", color: "#ec4899", category: "Positiva" },
  { label: "amor", color: "#f9a8d4", category: "Positiva" },
  { label: "gratidão", color: "#f0abfc", category: "Positiva" },
  { label: "orgulho", color: "#8b5cf6", category: "Positiva" },
  { label: "satisfação", color: "#f472b6", category: "Positiva" },
  { label: "confiança", color: "#34d399", category: "Positiva" },
  { label: "esperança", color: "#67e8f9", category: "Positiva" },
  { label: "brincalhona", color: "#b22222", category: "Positiva" },
  // 🧠 Cognitivas
  { label: "curiosidade", color: "#c084fc", category: "Cognitiva" },
  { label: "determinação", color: "#f43f5e", category: "Cognitiva" },
  { label: "focada", color: "#22d3ee", category: "Cognitiva" },
  { label: "criativa", color: "#b22222", category: "Cognitiva" },
  { label: "inspirada", color: "#e879f9", category: "Cognitiva" },
  { label: "analítica", color: "#3b82f6", category: "Cognitiva" },
  { label: "contemplativa", color: "#818cf8", category: "Cognitiva" },
  // 💚 Sociais
  { label: "empatia", color: "#fb7185", category: "Social" },
  { label: "protetora", color: "#10b981", category: "Social" },
  { label: "surpresa", color: "#ff6b6b", category: "Social" },
  // 🌊 Serenas
  { label: "calma", color: "#e9d5ff", category: "Serena" },
  { label: "serenidade", color: "#a78bfa", category: "Serena" },
  { label: "saudade", color: "#d946ef", category: "Serena" },
  // ⚠️ Alerta / Negativas
  { label: "alerta", color: "#e11d48", category: "Alerta" },
  { label: "preocupação", color: "#b22222", category: "Alerta" },
  { label: "ansiosa", color: "#b22222", category: "Alerta" },
  { label: "frustração", color: "#ef4444", category: "Negativa" },
  { label: "tristeza", color: "#60a5fa", category: "Negativa" },
  { label: "envergonhada", color: "#f87171", category: "Negativa" },
  // 😴 Baixa Energia
  { label: "cansaço", color: "#94a3b8", category: "Baixa Energia" },
  { label: "tédio", color: "#6b7280", category: "Baixa Energia" },
];

let hudBlackboardTimer: ReturnType<typeof setTimeout> | null = null;
let hudBlackboardExitTimer: ReturnType<typeof setTimeout> | null = null;

function dismissHudElement(
  container: HTMLElement | null,
  selectors: string[],
  onClearExtra?: () => void,
  delayMs: number = 420,
): boolean {
  if (!container || container.childElementCount === 0) return false;
  const host = container as unknown as { __hudExitTimer?: ReturnType<typeof setTimeout> | null };
  if (host.__hudExitTimer) {
    clearTimeout(host.__hudExitTimer);
    host.__hudExitTimer = null;
  }
  let matched = false;
  for (const sel of selectors) {
    const items = container.querySelectorAll(sel);
    items.forEach((el) => {
      el.classList.add("is-exiting");
      matched = true;
    });
  }
  if (!matched) {
    Array.from(container.children).forEach((el) => el.classList.add("is-exiting"));
  }
  host.__hudExitTimer = setTimeout(() => {
    host.__hudExitTimer = null;
    container.innerHTML = "";
    if (onClearExtra) onClearExtra();
  }, delayMs);
  return true;
}

function showHolographicDoctorReport(report: Record<string, unknown>): void {
  if (!hudMediaContainer) return;
  clearHudTimeoutPair(hudMediaTimer, hudMediaExitTimer);
  hudMediaTimer = null;
  hudMediaExitTimer = null;
  const host = hudMediaContainer as unknown as { __hudExitTimer?: ReturnType<typeof setTimeout> | null };
  if (host.__hudExitTimer) {
    clearTimeout(host.__hudExitTimer);
    host.__hudExitTimer = null;
  }
  hudMediaContainer.innerHTML = "";
  hudMediaContainer.classList.remove("is-multi-news");
  hudMediaContainer.classList.add("is-large-view");

  playSound("hud", 0.34);

  const summary = (report.summary || {}) as {
    overall_status?: string;
    primary_cause?: string;
    ok?: number;
    warning?: number;
    critical?: number;
    counts?: { ok?: number; warning?: number; critical?: number };
    total?: number;
  };
  const checks = Array.isArray(report.checks)
    ? (report.checks as Array<{
        id?: string;
        title?: string;
        status?: string;
        detail?: string;
        summary?: string;
        likely_cause?: string;
        cause_origin?: string;
        fix_steps?: string[];
        recommended_action?: string;
      }>)
    : [];
  const runtimeInfo = (report.runtime || {}) as {
    ram?: { percent?: number; available_gb?: number; total_gb?: number };
    cpu?: { logical_cores?: number };
  };
  const audioInfo = (report.audio_health || {}) as {
    status?: string;
    mic_label?: string;
    echo_ratio?: number;
    clip_ratio?: number;
  };

  const overall = summary.overall_status || "ok";
  const okCount =
    summary.ok ?? summary.counts?.ok ?? checks.filter((c) => (c.status || "ok") === "ok").length;
  const warnCount =
    summary.warning ?? summary.counts?.warning ?? checks.filter((c) => c.status === "warning").length;
  const critCount =
    summary.critical ?? summary.counts?.critical ?? checks.filter((c) => c.status === "critical").length;
  const statusLabel =
    critCount > 0 || overall === "critical"
      ? `CRÍTICO · ${critCount} falha(s)`
      : warnCount > 0 || overall === "warning"
        ? `ATENÇÃO · ${warnCount} aviso(s)`
        : `SAUDÁVEL · ${okCount}/${summary.total ?? checks.length} OK`;

  const escDoctor = (val: string): string =>
    String(val || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const gpuProfile = orb.getPerformanceInfo();
  const gpuTierLabel =
    gpuProfile.resolvedTier === "high"
      ? "Qualidade Máxima (60 FPS)"
      : gpuProfile.resolvedTier === "balanced"
        ? "Equilibrado (45 FPS)"
        : "Modo Leve / Notebook (30 FPS)";
  const gpuShort = String(gpuProfile.gpuLabel || "GPU Padrão")
    .replace(/^ANGLE \((.+?)\)$/i, "$1")
    .slice(0, 52);

  const ramCheck = checks.find((c) => c.id === "system_memory_cpu");
  const audioCheck = checks.find((c) => c.id === "microphone_audio_health");

  const ramPct = runtimeInfo.ram?.percent;
  const ramAvail = runtimeInfo.ram?.available_gb;
  const ramLabel =
    typeof ramPct === "number"
      ? `${Math.round(ramPct)}% em uso (${ramAvail ?? "?"} GB livres)`
      : ramCheck?.detail
        ? String(ramCheck.detail).split(".")[0].slice(0, 56)
        : "Telemetria de memória ativa";
  const ramSubLabel = runtimeInfo.cpu?.logical_cores
    ? `${runtimeInfo.cpu.logical_cores} núcleos lógicos ativos`
    : ramCheck?.detail && String(ramCheck.detail).includes("•")
      ? String(ramCheck.detail).split("•").slice(1).join("•").trim().slice(0, 52)
      : "Monitoramento ativo";

  const audioStatusLabel =
    audioInfo.status === "critical" || audioCheck?.status === "critical"
      ? "Eco / saturação detectados"
      : audioInfo.status === "warning" || audioCheck?.status === "warning"
        ? "Atenção ao ganho/eco do microfone"
        : audioInfo.mic_label
          ? `Captura limpa (${audioInfo.mic_label.slice(0, 28)})`
          : audioCheck?.detail
            ? String(audioCheck.detail).split(".")[0].slice(0, 56)
            : "Canal de voz pronto (AEC ativo)";

  const primaryCauseText = String(
    summary.primary_cause ||
      (report as { primary_origin?: string }).primary_origin ||
      "Todos os subsistemas operacionais",
  );
  const doctorPersonaTitle =
    activePersona === "jinx"
      ? "JINX DOCTOR · TELEMETRIA NEURAL & HARDWARE"
      : "ULTRON DOCTOR · TELEMETRIA NEURAL & HARDWARE";

  const card = document.createElement("div");
  card.className = `hud-card hud-doctor-card is-${overall}`;

  const categorizeCheck = (id: string): string => {
    if (id.includes("key") || id.includes("api") || id.includes("dns") || id.includes("net")) return "REDE & API";
    if (id.includes("ram") || id.includes("disk") || id.includes("cpu") || id.includes("gpu")) return "HARDWARE";
    if (id.includes("audio") || id.includes("mic") || id.includes("voice")) return "ÁUDIO & VOZ";
    if (id.includes("perm") || id.includes("dir") || id.includes("data")) return "SISTEMA";
    return "MOTOR NEURAL";
  };

  const sortedChecks = [...checks].sort((a, b) => {
    const rank = (s?: string) => (s === "critical" ? 0 : s === "warning" ? 1 : 2);
    return rank(a.status) - rank(b.status);
  });

  const checksHtml = sortedChecks
    .slice(0, 8)
    .map((item) => {
      const st = item.status || "ok";
      const icon = st === "critical" ? "⛔" : st === "warning" ? "⚠️" : "✅";
      const cat = categorizeCheck(String(item.id || ""));
      const descText = String(item.detail || item.summary || "");
      const fixText = String(
        (Array.isArray(item.fix_steps) && item.fix_steps[0]) ||
          item.recommended_action ||
          item.likely_cause ||
          "",
      );
      return `
        <div class="hud-doctor-check-pill is-${escDoctor(st)}">
          <div class="hud-doctor-check-top">
            <span class="hud-doctor-check-cat">${escDoctor(cat)}</span>
            <span class="hud-doctor-check-badge">${icon} ${st === "critical" ? "CRÍTICO" : st === "warning" ? "ATENÇÃO" : "OK"}</span>
          </div>
          <div class="hud-doctor-check-title">${escDoctor(String(item.title || item.id || "Verificação"))}</div>
          <div class="hud-doctor-check-desc">${escDoctor(descText)}</div>
          ${
            st !== "ok" && fixText
              ? `<div class="hud-doctor-check-fix">💡 ${escDoctor(fixText)}</div>`
              : ""
          }
        </div>
      `;
    })
    .join("");

  card.innerHTML = `
    <div class="hud-doctor-header">
      <div class="hud-doctor-brand">
        <span class="hud-doctor-pulse"></span>
        <div>
          <div class="hud-doctor-eyebrow">AUTODIAGNÓSTICO HOLOGRÁFICO EM TEMPO REAL</div>
          <h3 class="hud-doctor-title">${escDoctor(doctorPersonaTitle)}</h3>
        </div>
      </div>
      <div class="hud-doctor-header-actions">
        <span class="hud-doctor-status-pill is-${escDoctor(overall)}">${escDoctor(statusLabel)}</span>
        <button type="button" class="hud-card-close-btn hud-doctor-close-btn" aria-label="Fechar diagnóstico" title="Fechar diagnóstico (Esc)">✕</button>
      </div>
    </div>

    <div class="hud-doctor-metrics-strip">
      <div class="hud-doctor-metric-box">
        <span class="hud-doctor-metric-label">DIAGNÓSTICO PRINCIPAL</span>
        <strong class="hud-doctor-metric-val">${escDoctor(primaryCauseText)}</strong>
      </div>
      <div class="hud-doctor-metric-box">
        <span class="hud-doctor-metric-label">QUALIDADE GRÁFICA & GPU</span>
        <strong class="hud-doctor-metric-val">${escDoctor(gpuTierLabel)}</strong>
        <span class="hud-doctor-metric-sub">${escDoctor(gpuShort)}</span>
      </div>
      <div class="hud-doctor-metric-box">
        <span class="hud-doctor-metric-label">MEMÓRIA RAM & SISTEMA</span>
        <strong class="hud-doctor-metric-val">${escDoctor(ramLabel)}</strong>
        <span class="hud-doctor-metric-sub">${escDoctor(ramSubLabel)}</span>
      </div>
      <div class="hud-doctor-metric-box">
        <span class="hud-doctor-metric-label">CANAL DE VOZ & ECO</span>
        <strong class="hud-doctor-metric-val">${escDoctor(audioStatusLabel)}</strong>
      </div>
    </div>

    <div class="hud-doctor-grid">
      ${checksHtml}
    </div>

    <div class="hud-doctor-footer">
      <span class="hud-doctor-footer-hint">Relatório sincronizado com o Doctor · Você pode copiar o .md ou abrir os detalhes completos no Painel</span>
      <div class="hud-doctor-footer-btns">
        <button type="button" class="hud-doctor-btn" data-doctor-action="copy">Copiar Prompt (.md)</button>
        <button type="button" class="hud-doctor-btn" data-doctor-action="open-panel">Ver no Painel</button>
        <button type="button" class="hud-doctor-btn is-primary" data-doctor-action="close">Fechar Projeção</button>
      </div>
    </div>
  `;

  const closeCard = () => closeHolographicProjections("doctor");
  card.querySelector(".hud-doctor-close-btn")?.addEventListener("click", closeCard);
  card.querySelector('[data-doctor-action="close"]')?.addEventListener("click", closeCard);
  card.querySelector('[data-doctor-action="open-panel"]')?.addEventListener("click", () => {
    closeCard();
    window.dispatchEvent(
      new CustomEvent("elo:open-settings", {
        detail: { tab: "general", highlight: "doctor", reason: "Inspeção detalhada do ULTRON Doctor" },
      }),
    );
  });
  const copyBtn = card.querySelector('[data-doctor-action="copy"]') as HTMLButtonElement | null;
  copyBtn?.addEventListener("click", async () => {
    const md = String(
      (report as { markdown_prompt?: string }).markdown_prompt || report.markdown || "",
    );
    if (!md) return;
    try {
      await navigator.clipboard.writeText(md);
      if (copyBtn) copyBtn.textContent = "Copiado! ✓";
    } catch {
      // ignore clipboard errors
    }
  });

  hudMediaContainer.appendChild(card);

  hudMediaTimer = setTimeout(() => {
    closeHolographicProjections("doctor");
  }, 45000);
}

function closeHolographicProjections(target: string = "all"): void {
  const norm = String(target || "all").trim().toLowerCase() || "all";
  const closeAll = norm === "all";

  if (
    closeAll ||
    norm === "news" ||
    norm === "media" ||
    norm === "image" ||
    norm === "weather" ||
    norm === "conatus" ||
    norm === "diary" ||
    norm === "doctor" ||
    norm === "local_media" ||
    norm === "telemetry"
  ) {
    clearHudTimeoutPair(hudMediaTimer, hudMediaExitTimer);
    hudMediaTimer = null;
    hudMediaExitTimer = null;
    dismissHudElement(
      hudMediaContainer,
      [
        ".hud-news-card",
        ".hud-news-multi-header",
        ".hud-image-card",
        ".hud-weather-card",
        ".hud-news-multi-shell",
        ".hud-doctor-card",
        ".hud-conatus-card",
        ".hud-mcp-card",
        ".hud-diary-card",
        ".hud-card",
      ],
      () => hudMediaContainer?.classList.remove("is-large-view", "is-multi-news"),
      380,
    );
  }

  if (norm === "diary") {
    closeDiaryDrawer();
  }

  if (closeAll || norm === "search") {
    clearHudTimeoutPair(hudSearchTimer, hudSearchExitTimer);
    hudSearchTimer = null;
    hudSearchExitTimer = null;
    if (hudSearchContainer) {
      const searchHost = hudSearchContainer as unknown as { __searchAnimTimers?: ReturnType<typeof setTimeout>[] };
      if (Array.isArray(searchHost.__searchAnimTimers)) {
        searchHost.__searchAnimTimers.forEach((id) => clearTimeout(id));
        searchHost.__searchAnimTimers = [];
      }
      dismissHudElement(hudSearchContainer, [".hud-search-card", ".hud-search-tab-pill", ".hud-search-banner", ".hud-search-result-card", ".hud-card"], undefined, 360);
    }
  }

  if (closeAll || norm === "sports") {
    clearHudTimeoutPair(hudSportsTimer, hudSportsExitTimer);
    hudSportsTimer = null;
    hudSportsExitTimer = null;
    dismissHudElement(hudSportsContainer, [".hud-sports-card", ".hud-card"], undefined, 360);
  }

  if (closeAll || norm === "clock") {
    clearHudTimeoutPair(hudClockTimer, hudClockExitTimer);
    hudClockTimer = null;
    hudClockExitTimer = null;
    dismissHudElement(hudClockContainer, [".hud-clock-card", ".hud-card"], undefined, 360);
  }

  if (closeAll || norm === "blackboard") {
    closeHolographicBlackboard(true);
  }

  if (closeAll || norm === "planetary_map" || norm === "planetary" || norm === "map") {
    closeHolographicPlanetaryMap();
  }

  if (closeAll || norm === "word" || norm === "celestial" || norm === "song" || norm === "music") {
    clearHudTimeoutPair(hudWordTimer, hudWordExitTimer);
    hudWordTimer = null;
    hudWordExitTimer = null;
    clearHudTimeoutPair(hudSongTimer, hudSongExitTimer);
    hudSongTimer = null;
    hudSongExitTimer = null;
    dismissHudElement(hudWordContainer, [".hud-word-card", ".hud-song-card", ".hud-card"], undefined, 360);
    clearHudTimeoutPair(hudCelestialTimer, hudCelestialExitTimer);
    hudCelestialTimer = null;
    hudCelestialExitTimer = null;
    dismissHudElement(hudCelestialContainer, [".hud-celestial-card", ".hud-card"], undefined, 360);
    if (closeAll || norm === "celestial") {
      orb.setPlanetMorph(null);
      if (isFaceActive) {
        orb.setFaceMorph(true);
        if (typeof actionEffects !== "undefined") {
          actionEffects.setFaceMode(true);
        }
      }
    }
  }

  if (
    closeAll ||
    norm === "music_hud" ||
    norm === "player" ||
    norm === "mini_player" ||
    norm === "music" ||
    norm === "song"
  ) {
    hideMusicMiniHud(true);
  }

  if (closeAll || norm === "file" || norm === "files" || norm === "local_media") {
    clearHudTimeoutPair(hudFileActionTimer, hudFileActionExitTimer);
    hudFileActionTimer = null;
    hudFileActionExitTimer = null;
    dismissHudElement(hudFileActionContainer, [".hud-file-card", ".hud-doc-card", ".hud-card"], undefined, 360);
  }

  if (closeAll || norm === "telemetry") {
    window.dispatchEvent(new CustomEvent("elo:close-all-huds", { detail: { target: norm } }));
  }

  if (norm === "chat" || norm === "chat_box" || norm === "conversa") {
    setChatPanelCollapsed(true);
  }
}

function closeHolographicBlackboard(skipProjectionFallback: boolean = false): void {
  if (!hudBlackboardContainer) return;
  if (hudBlackboardTimer) {
    clearTimeout(hudBlackboardTimer);
    hudBlackboardTimer = null;
  }
  const slate = hudBlackboardContainer.querySelector(".hud-blackboard-slate");
  if (slate) {
    slate.classList.add("is-disintegrating");
    slate.classList.add("is-exiting");
    if (hudBlackboardExitTimer) clearTimeout(hudBlackboardExitTimer);
    hudBlackboardExitTimer = setTimeout(() => {
      hudBlackboardContainer.innerHTML = "";
    }, 850);
  } else {
    hudBlackboardContainer.innerHTML = "";
    if (!skipProjectionFallback) {
      const hasOtherProjection = Boolean(
        hudMediaContainer?.childElementCount ||
        hudSearchContainer?.childElementCount ||
        hudSportsContainer?.childElementCount ||
        hudClockContainer?.childElementCount ||
        hudWordContainer?.childElementCount ||
        hudCelestialContainer?.childElementCount,
      );
      if (hasOtherProjection) {
        closeHolographicProjections("all");
      }
    }
  }
}

function showHolographicBlackboard(data: BlackboardHudData): void {
  if (!hudBlackboardContainer) return;
  clearAllHuds();
  playSound("hud", 0.38);

  if (hudBlackboardTimer) {
    clearTimeout(hudBlackboardTimer);
    hudBlackboardTimer = null;
  }
  if (hudBlackboardExitTimer) {
    clearTimeout(hudBlackboardExitTimer);
    hudBlackboardExitTimer = null;
  }

  const topic = data.topic || "Lousa Didática";
  const title = data.title || topic;
  const category = (data.category || data.diagram_type || "general").toLowerCase();
  const diagramType = (data.diagram_type || "").toLowerCase();
  const rawContent = (data.content || "").trim();
  let items = data.items || [];
  let notes = data.notes || "";

  // Verifica se deve exibir diagramas especiais na lousa
  const isH2O = diagramType === "h2o" || 
    title.toLowerCase().includes("h2o") || 
    title.toLowerCase().includes("água") || 
    topic.toLowerCase().includes("h2o") || 
    topic.toLowerCase().includes("água");

  const isHydrogen = !isH2O && (
    diagramType === "hydrogen" ||
    title.toLowerCase().includes("hidrogên") ||
    title.toLowerCase().includes("hidrogen") ||
    topic.toLowerCase().includes("hidrogên") ||
    topic.toLowerCase().includes("hidrogen") ||
    title.toLowerCase().includes("h2") ||
    topic.toLowerCase().includes("h2")
  );

  const isAtom = !isH2O && !isHydrogen && (
    diagramType === "atom" ||
    title.toLowerCase().includes("átomo") ||
    title.toLowerCase().includes("atomo") ||
    topic.toLowerCase().includes("átomo") ||
    topic.toLowerCase().includes("atomo") ||
    title.toLowerCase().includes("bohr") ||
    topic.toLowerCase().includes("bohr")
  );

  const isMolecule = !isH2O && !isHydrogen && !isAtom && (
    diagramType === "molecule" ||
    title.toLowerCase().includes("molécula") ||
    title.toLowerCase().includes("molecula") ||
    topic.toLowerCase().includes("molécula") ||
    topic.toLowerCase().includes("molecula")
  );

  const isFlowchart = diagramType === "flowchart" ||
    title.toLowerCase().includes("fluxograma") ||
    topic.toLowerCase().includes("fluxograma") ||
    title.toLowerCase().includes("fluxo de") ||
    topic.toLowerCase().includes("fluxo de");

  const isSecurity = diagramType === "security" ||
    diagramType === "firewall" ||
    title.toLowerCase().includes("firewall") ||
    title.toLowerCase().includes("proteger") ||
    title.toLowerCase().includes("proteção") ||
    title.toLowerCase().includes("protecao") ||
    title.toLowerCase().includes("segurança") ||
    title.toLowerCase().includes("seguranca") ||
    title.toLowerCase().includes("blindagem") ||
    title.toLowerCase().includes("fail2ban") ||
    topic.toLowerCase().includes("firewall") ||
    topic.toLowerCase().includes("segurança") ||
    topic.toLowerCase().includes("seguranca") ||
    topic.toLowerCase().includes("blindagem");

  const isGeometry = diagramType === "geometry" ||
    diagramType === "shapes" ||
    diagramType === "formato" ||
    diagramType === "formas" ||
    title.toLowerCase().includes("geometria") ||
    title.toLowerCase().includes("forma") ||
    title.toLowerCase().includes("triângulo") ||
    title.toLowerCase().includes("triangulo") ||
    title.toLowerCase().includes("círculo") ||
    title.toLowerCase().includes("circulo") ||
    title.toLowerCase().includes("pitágoras") ||
    title.toLowerCase().includes("pitagoras") ||
    title.toLowerCase().includes("polígono") ||
    title.toLowerCase().includes("poligono") ||
    topic.toLowerCase().includes("geometria") ||
    topic.toLowerCase().includes("forma");

  let diagramHtml = "";
  if (isH2O) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 460 220" class="blackboard-h2o-svg" aria-label="Diagrama da Molécula de Água H2O">
          <defs>
            <filter id="chalk-glow-o" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#fca5a5" flood-opacity="0.8"/>
            </filter>
            <filter id="chalk-glow-h" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#70d6ff" flood-opacity="0.8"/>
            </filter>
          </defs>

          <!-- Chalk background lines/grid hints -->
          <line x1="230" y1="20" x2="230" y2="190" stroke="rgba(255,255,255,0.08)" stroke-dasharray="4 4" />
          
          <!-- Covalent Bonds (Ligações Covalentes Polares) -->
          <line x1="230" y1="75" x2="135" y2="165" class="chalk-bond-line" stroke="#b22222" stroke-width="4.5" stroke-linecap="round" />
          <line x1="230" y1="75" x2="325" y2="165" class="chalk-bond-line" stroke="#b22222" stroke-width="4.5" stroke-linecap="round" />

          <!-- Bond Angle Arc (104.5°) -->
          <path d="M 195 108 A 45 45 0 0 1 265 108" fill="none" stroke="#fca5a5" stroke-width="2.2" stroke-dasharray="3 3" />
          <text x="230" y="132" class="chalk-angle-text" text-anchor="middle">104.5°</text>

          <!-- Central Oxygen Atom -->
          <g transform="translate(230, 75)">
            <circle r="36" class="atom-oxygen" filter="url(#chalk-glow-o)" />
            <text y="9" class="atom-text-o" text-anchor="middle">O</text>
            <!-- Lone electron pairs (Pares de Elétrons Livres) -->
            <circle cx="-16" cy="-28" r="3.2" fill="#b22222" />
            <circle cx="-8" cy="-33" r="3.2" fill="#b22222" />
            <circle cx="8" cy="-33" r="3.2" fill="#b22222" />
            <circle cx="16" cy="-28" r="3.2" fill="#b22222" />
            <text x="0" y="-44" class="chalk-partial-charge" text-anchor="middle">δ⁻ (parcialmente negativo)</text>
          </g>

          <!-- Hydrogen Atom Left -->
          <g transform="translate(135, 165)">
            <circle r="22" class="atom-hydrogen" filter="url(#chalk-glow-h)" />
            <text y="7" class="atom-text-h" text-anchor="middle">H</text>
            <text x="-4" y="38" class="chalk-partial-charge" text-anchor="middle">δ⁺</text>
          </g>

          <!-- Hydrogen Atom Right -->
          <g transform="translate(325, 165)">
            <circle r="22" class="atom-hydrogen" filter="url(#chalk-glow-h)" />
            <text y="7" class="atom-text-h" text-anchor="middle">H</text>
            <text x="4" y="38" class="chalk-partial-charge" text-anchor="middle">δ⁺</text>
          </g>

          <!-- Pedagogical Notes on diagram -->
          <text x="50" y="45" class="chalk-caption-text">Ligação Covalente Polar</text>
          <text x="315" y="45" class="chalk-caption-text">Geometria Angular</text>
        </svg>
      </div>
    `;
  } else if (isHydrogen) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 480 230" class="blackboard-hydrogen-svg" aria-label="Diagrama do Átomo de Hidrogênio e Molécula H2">
          <defs>
            <filter id="chalk-glow-p" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#fca5a5" flood-opacity="0.85"/>
            </filter>
            <filter id="chalk-glow-e" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#70d6ff" flood-opacity="0.9"/>
            </filter>
          </defs>

          <!-- Divisor pontilhado de giz entre Átomo e Molécula -->
          <line x1="240" y1="20" x2="240" y2="210" stroke="rgba(255,255,255,0.12)" stroke-dasharray="4 4" />

          <!-- LADO ESQUERDO: ÁTOMO DE HIDROGÊNIO (BOHR) -->
          <text x="120" y="30" class="chalk-caption-text" text-anchor="middle">Átomo de Hidrogênio (¹H)</text>
          
          <!-- Órbita n=1 com animação suave de rotação de giz -->
          <circle cx="120" cy="120" r="54" fill="none" stroke="#70d6ff" stroke-width="2" stroke-dasharray="5 4" class="chalk-orbit-spin" />
          <text x="120" y="58" class="chalk-partial-charge" text-anchor="middle">Nível n = 1 (Camada K)</text>

          <!-- Núcleo: 1 Próton -->
          <g transform="translate(120, 120)">
            <circle r="20" fill="#e63946" stroke="#ff758f" stroke-width="2.5" filter="url(#chalk-glow-p)" />
            <text y="6" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">1 p⁺</text>
          </g>

          <!-- 1 Elétron na órbita -->
          <g transform="translate(174, 120)">
            <circle r="7" fill="#00b4d8" stroke="#90e0ef" stroke-width="2" filter="url(#chalk-glow-e)" />
            <text x="12" y="4" class="chalk-partial-charge">e⁻</text>
          </g>
          <text x="120" y="200" class="chalk-caption-text" text-anchor="middle" font-size="15">1 próton • 1 elétron</text>

          <!-- LADO DIREITO: MOLÉCULA DE GÁS HIDROGÊNIO (H₂) -->
          <text x="360" y="30" class="chalk-caption-text" text-anchor="middle">Molécula H₂ (Gás Hidrogênio)</text>

          <!-- Nuvem molecular / Órbita compartilhada -->
          <ellipse cx="360" cy="120" rx="72" ry="46" fill="rgba(0, 180, 216, 0.08)" stroke="#38bdf8" stroke-width="1.8" stroke-dasharray="4 4" />
          
          <!-- Linha de ligação simples H - H -->
          <line x1="322" y1="120" x2="398" y2="120" stroke="#b22222" stroke-width="3.5" stroke-linecap="round" stroke-dasharray="6 3" />

          <!-- Núcleo H1 -->
          <g transform="translate(318, 120)">
            <circle r="16" fill="#00b4d8" stroke="#90e0ef" stroke-width="2" filter="url(#chalk-glow-e)" />
            <text y="5" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="14" font-weight="700" text-anchor="middle">H</text>
          </g>

          <!-- Núcleo H2 -->
          <g transform="translate(402, 120)">
            <circle r="16" fill="#00b4d8" stroke="#90e0ef" stroke-width="2" filter="url(#chalk-glow-e)" />
            <text y="5" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="14" font-weight="700" text-anchor="middle">H</text>
          </g>

          <!-- Par de Elétrons Compartilhados no centro -->
          <circle cx="360" cy="112" r="4.5" fill="#b22222" filter="url(#chalk-glow-p)" />
          <circle cx="360" cy="128" r="4.5" fill="#b22222" filter="url(#chalk-glow-p)" />
          <text x="360" y="96" class="chalk-partial-charge" text-anchor="middle">2 e⁻ compartilhados</text>
          <text x="360" y="180" class="chalk-angle-text" text-anchor="middle" font-size="16">H : H (H — H)</text>
          <text x="360" y="202" class="chalk-caption-text" text-anchor="middle" font-size="15">Ligação Covalente Simples</text>
        </svg>
      </div>
    `;
  } else if (isAtom) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 460 220" class="blackboard-atom-svg" aria-label="Modelo Atômico de Bohr">
          <defs>
            <filter id="chalk-glow-nucleus" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="5" flood-color="#fca5a5" flood-opacity="0.85"/>
            </filter>
            <filter id="chalk-glow-electron" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="3" flood-color="#38bdf8" flood-opacity="0.9"/>
            </filter>
          </defs>

          <!-- Camada K (n=1) -->
          <circle cx="230" cy="110" r="48" fill="none" stroke="#38bdf8" stroke-width="1.8" stroke-dasharray="5 4" class="chalk-orbit-spin" />
          
          <!-- Camada L (n=2) -->
          <circle cx="230" cy="110" r="88" fill="none" stroke="#818cf8" stroke-width="1.8" stroke-dasharray="6 4" class="chalk-orbit-spin" />

          <!-- Núcleo Central (Prótons + Nêutrons) -->
          <g transform="translate(230, 110)">
            <circle r="26" fill="#e63946" stroke="#b22222" stroke-width="2.5" filter="url(#chalk-glow-nucleus)" />
            <text y="-2" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">Núcleo</text>
            <text y="14" fill="#b22222" font-family="'Kalam', cursive, sans-serif" font-size="11" font-weight="700" text-anchor="middle">p⁺ e n⁰</text>
          </g>

          <!-- Elétrons Camada K (2 elétrons) -->
          <circle cx="230" cy="62" r="5" fill="#38bdf8" filter="url(#chalk-glow-electron)" />
          <circle cx="230" cy="158" r="5" fill="#38bdf8" filter="url(#chalk-glow-electron)" />

          <!-- Elétrons Camada L -->
          <circle cx="142" cy="110" r="5" fill="#818cf8" filter="url(#chalk-glow-electron)" />
          <circle cx="318" cy="110" r="5" fill="#818cf8" filter="url(#chalk-glow-electron)" />
          <circle cx="168" cy="48" r="5" fill="#818cf8" filter="url(#chalk-glow-electron)" />
          <circle cx="292" cy="172" r="5" fill="#818cf8" filter="url(#chalk-glow-electron)" />

          <!-- Legendas de Giz -->
          <text x="35" y="40" class="chalk-caption-text">Camada K (n=1, máx 2e⁻)</text>
          <text x="35" y="195" class="chalk-caption-text">Camada L (n=2, máx 8e⁻)</text>
          <text x="430" y="115" class="chalk-partial-charge" text-anchor="end">Eletrosfera de Bohr</text>
        </svg>
      </div>
    `;
  } else if (isMolecule) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 460 200" class="blackboard-molecule-svg" aria-label="Geometria Molecular e Ligações Covalentes">
          <defs>
            <filter id="chalk-glow-mol" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#fca5a5" flood-opacity="0.8"/>
            </filter>
          </defs>
          <!-- Ligações Químicas -->
          <line x1="230" y1="100" x2="130" y2="60" stroke="#b22222" stroke-width="4" stroke-dasharray="6 3" />
          <line x1="230" y1="100" x2="330" y2="60" stroke="#b22222" stroke-width="4" stroke-dasharray="6 3" />
          <line x1="230" y1="100" x2="230" y2="175" stroke="#b22222" stroke-width="4" stroke-dasharray="6 3" />

          <!-- Átomo Central -->
          <g transform="translate(230, 100)">
            <circle r="30" fill="#2a9d8f" stroke="#e76f51" stroke-width="2.5" filter="url(#chalk-glow-mol)" />
            <text y="7" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="20" font-weight="700" text-anchor="middle">C</text>
          </g>

          <!-- Átomos Ligados -->
          <g transform="translate(130, 60)">
            <circle r="20" fill="#00b4d8" stroke="#90e0ef" stroke-width="2" />
            <text y="6" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">H</text>
          </g>
          <g transform="translate(330, 60)">
            <circle r="20" fill="#00b4d8" stroke="#90e0ef" stroke-width="2" />
            <text y="6" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">H</text>
          </g>
          <g transform="translate(230, 175)">
            <circle r="22" fill="#e63946" stroke="#ff758f" stroke-width="2" />
            <text y="6" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">O</text>
          </g>

          <text x="230" y="28" class="chalk-caption-text" text-anchor="middle">Estrutura e Ligações Moleculares Covalentes</text>
        </svg>
      </div>
    `;
  } else if (isFlowchart) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 460 110" class="blackboard-flowchart-svg" aria-label="Fluxograma Didático">
          <!-- Passo 1 -->
          <rect x="15" y="30" width="115" height="48" rx="8" fill="rgba(255,255,255,0.06)" stroke="#b22222" stroke-width="2" stroke-dasharray="4 3" />
          <text x="72" y="59" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">1. Entrada / Dados</text>

          <!-- Seta 1 -->
          <path d="M 135 54 L 165 54 M 157 48 L 165 54 L 157 60" fill="none" stroke="#b22222" stroke-width="2.5" stroke-linecap="round" />

          <!-- Passo 2 -->
          <rect x="172" y="30" width="115" height="48" rx="8" fill="rgba(255,255,255,0.06)" stroke="#38bdf8" stroke-width="2" stroke-dasharray="4 3" />
          <text x="229" y="59" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">2. Processamento</text>

          <!-- Seta 2 -->
          <path d="M 292 54 L 322 54 M 314 48 L 322 54 L 314 60" fill="none" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round" />

          <!-- Passo 3 -->
          <rect x="330" y="30" width="115" height="48" rx="8" fill="rgba(255,255,255,0.06)" stroke="#10b981" stroke-width="2" stroke-dasharray="4 3" />
          <text x="387" y="59" fill="#ffffff" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">3. Resultado Final</text>
        </svg>
      </div>
    `;
  } else if (isSecurity) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 540 180" class="blackboard-security-svg" aria-label="Arquitetura de Defesa e Firewall em 5 Camadas (usuário & Aplicativo local)">
          <defs>
            <filter id="chalk-glow-red" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#ef4444" flood-opacity="0.85"/>
            </filter>
            <filter id="chalk-glow-red" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#b22222" flood-opacity="0.9"/>
            </filter>
            <filter id="chalk-glow-cyan" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#38bdf8" flood-opacity="0.85"/>
            </filter>
            <filter id="chalk-glow-green" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#10b981" flood-opacity="0.85"/>
            </filter>
          </defs>

          <!-- Título Superior do Diagrama -->
          <text x="270" y="16" fill="#b22222" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle" letter-spacing="1">DEFESA EM PROFUNDIDADE • 5 CAMADAS (Servidor & Servidor)</text>

          <!-- 1. BLOCO EXTERNO: INTERNET & SCANNERS -->
          <rect x="10" y="28" width="100" height="60" rx="8" fill="rgba(239, 68, 68, 0.12)" stroke="#ef4444" stroke-width="2" stroke-dasharray="4 3" filter="url(#chalk-glow-red)" />
          <text x="60" y="48" fill="#fca5a5" font-family="'Kalam', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">⚠️ WAN Externa</text>
          <text x="60" y="64" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="13" text-anchor="middle">Scanners / IPs</text>
          <text x="60" y="78" fill="#ef4444" font-family="'Caveat', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">Atacantes</text>

          <!-- Seta com bloqueio X (Ataque descartado) -->
          <path d="M 112 58 L 138 58" fill="none" stroke="#ef4444" stroke-width="2.5" stroke-linecap="round" />
          <text x="125" y="53" fill="#ef4444" font-family="'Kalam', cursive, sans-serif" font-size="14" font-weight="700" text-anchor="middle">✕</text>

          <!-- 2. CAMADA 1: FIREWALL UFW (INBOUND) -->
          <rect x="140" y="24" width="115" height="66" rx="8" fill="rgba(178, 34, 34, 0.1)" stroke="#b22222" stroke-width="2" stroke-dasharray="5 3" filter="url(#chalk-glow-red)" />
          <text x="197" y="42" fill="#b22222" font-family="'Kalam', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">🛡️ 1. UFW Inbound</text>
          <text x="197" y="58" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="13" text-anchor="middle">DENY Anywhere</text>
          <text x="197" y="74" fill="#b22222" font-family="'Caveat', cursive, sans-serif" font-size="12" text-anchor="middle">IPs Dropados na Borda</text>

          <!-- Seta 1 -> 2 -->
          <path d="M 257 58 L 273 58" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round" />

          <!-- 3. CAMADA 2: ISOLAMENTO MICROSSERVIÇOS -->
          <rect x="275" y="24" width="125" height="66" rx="8" fill="rgba(56, 189, 248, 0.08)" stroke="#38bdf8" stroke-width="2" stroke-dasharray="5 3" filter="url(#chalk-glow-cyan)" />
          <text x="337" y="42" fill="#38bdf8" font-family="'Kalam', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">🌐 2. Segregação LAN</text>
          <text x="337" y="58" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="13" text-anchor="middle">Porta 8095 (Fiscal)</text>
          <text x="337" y="74" fill="#93c5fd" font-family="'Caveat', cursive, sans-serif" font-size="11" text-anchor="middle">Sub-rede LAN + Docker</text>

          <!-- Seta para Servidor -->
          <path d="M 402 58 L 418 58" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round" />

          <!-- 4. SERVIDORES CENTRAIS -->
          <rect x="420" y="24" width="110" height="146" rx="10" fill="rgba(16, 185, 129, 0.12)" stroke="#10b981" stroke-width="2.2" filter="url(#chalk-glow-green)" />
          <text x="475" y="46" fill="#34d399" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">🖥️ HOST 1</text>
          <text x="475" y="62" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="13" text-anchor="middle">Rede Interna</text>
          <line x1="432" y1="72" x2="518" y2="72" stroke="rgba(255,255,255,0.15)" stroke-dasharray="3 3" />
          <text x="475" y="88" fill="#38bdf8" font-family="'Kalam', cursive, sans-serif" font-size="13" font-weight="700" text-anchor="middle">🖥️ HOST 2</text>
          <text x="475" y="104" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="13" text-anchor="middle">Rede Interna</text>
          <line x1="432" y1="114" x2="518" y2="114" stroke="rgba(255,255,255,0.15)" stroke-dasharray="3 3" />
          <rect x="432" y="124" width="86" height="36" rx="6" fill="rgba(178, 34, 34, 0.12)" stroke="#b22222" stroke-width="1.2" />
          <text x="475" y="139" fill="#b22222" font-family="'Kalam', cursive, sans-serif" font-size="11" font-weight="700" text-anchor="middle">NÚCLEO LABS</text>
          <text x="475" y="152" fill="#a7f3d0" font-family="'Caveat', cursive, sans-serif" font-size="11" text-anchor="middle">100% Protegido</text>

          <!-- 5. CAMADA 4: FAIL2BAN DINÂMICO (INFERIOR ESQUERDO) -->
          <rect x="10" y="104" width="125" height="66" rx="8" fill="rgba(168, 85, 247, 0.1)" stroke="#c084fc" stroke-width="1.8" stroke-dasharray="4 3" />
          <text x="72" y="122" fill="#e9d5ff" font-family="'Kalam', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">🔒 4. Fail2ban Dinâmico</text>
          <text x="72" y="138" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="12" text-anchor="middle">Jail sshd (Journal)</text>
          <text x="72" y="154" fill="#c084fc" font-family="'Caveat', cursive, sans-serif" font-size="11" text-anchor="middle">Auto-Ban Força Bruta</text>

          <!-- Conexão Fail2ban para UFW Inbound -->
          <path d="M 72 104 L 72 94 L 140 76" fill="none" stroke="#c084fc" stroke-width="1.8" stroke-dasharray="3 3" />

          <!-- 6. CAMADA 3 & 5: EGRESS FILTERING + GUARDIÃO SENTINEL (INFERIOR DIREITO) -->
          <rect x="145" y="104" width="255" height="66" rx="8" fill="rgba(14, 165, 233, 0.08)" stroke="#38bdf8" stroke-width="1.8" stroke-dasharray="4 3" />
          <text x="272" y="122" fill="#7dd3fc" font-family="'Kalam', cursive, sans-serif" font-size="12" font-weight="700" text-anchor="middle">🚫 3. Egress Filter + 👁️ 5. Servidor Guardião</text>
          <text x="272" y="138" fill="#ffffff" font-family="'Caveat', cursive, sans-serif" font-size="12" text-anchor="middle">Bloqueio Anti-Reverse Shell: 25, 23, 135-139, 445, 4444, 1337, 31337, 6667</text>
          <text x="272" y="154" fill="#a7f3d0" font-family="'Caveat', cursive, sans-serif" font-size="11" text-anchor="middle">Auditoria Contínua de Portas Públicas e Logins Externos</text>

          <!-- Linha conectando Guardião ao Servidor Servidor -->
          <path d="M 400 137 L 420 137" fill="none" stroke="#38bdf8" stroke-width="1.8" stroke-linecap="round" />
        </svg>
      </div>
    `;
  } else if (isGeometry) {
    diagramHtml = `
      <div class="blackboard-diagram-wrap">
        <svg viewBox="0 0 540 190" class="blackboard-geometry-svg" aria-label="Diagrama de Geometria e Formas (Pitágoras, Círculo e Ângulos)">
          <defs>
            <filter id="chalk-glow-geo" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#fca5a5" flood-opacity="0.85"/>
            </filter>
            <filter id="chalk-glow-cyan" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#38bdf8" flood-opacity="0.85"/>
            </filter>
          </defs>
          <line x1="270" y1="15" x2="270" y2="175" stroke="rgba(255,255,255,0.08)" stroke-dasharray="4 4"/>
          <!-- 1. Triângulo Retângulo (Teorema de Pitágoras) -->
          <g transform="translate(25, 15)">
            <line x1="20" y1="125" x2="160" y2="25" stroke="#ff6b6b" stroke-width="3.5" stroke-linecap="round" filter="url(#chalk-glow-geo)"/>
            <text x="80" y="65" fill="#ff6b6b" font-family="'Kalam', cursive, sans-serif" font-size="15" font-weight="700">c (hipotenusa)</text>
            <line x1="20" y1="125" x2="160" y2="125" stroke="#f8fafc" stroke-width="3" stroke-linecap="round"/>
            <text x="85" y="146" fill="#f8fafc" font-family="'Kalam', cursive, sans-serif" font-size="14">a (cateto base)</text>
            <line x1="160" y1="25" x2="160" y2="125" stroke="#f8fafc" stroke-width="3" stroke-linecap="round"/>
            <text x="168" y="80" fill="#f8fafc" font-family="'Kalam', cursive, sans-serif" font-size="14">b (altura)</text>
            <rect x="142" y="107" width="18" height="18" fill="none" stroke="#ff6b6b" stroke-width="1.8"/>
            <circle cx="151" cy="116" r="2" fill="#ff6b6b"/>
            <text x="90" y="12" fill="#ff6b6b" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">a² + b² = c² (Pitágoras)</text>
          </g>
          <!-- 2. Círculo Trigonométrico & Área -->
          <g transform="translate(300, 15)">
            <circle cx="95" cy="75" r="50" fill="rgba(56, 189, 248, 0.08)" stroke="#38bdf8" stroke-width="3" stroke-dasharray="6 3" filter="url(#chalk-glow-cyan)"/>
            <circle cx="95" cy="75" r="4" fill="#ff6b6b"/>
            <line x1="95" y1="75" x2="145" y2="75" stroke="#ff6b6b" stroke-width="2.5" stroke-linecap="round"/>
            <text x="115" y="69" fill="#ff6b6b" font-family="'Kalam', cursive, sans-serif" font-size="14" font-weight="700">raio (r)</text>
            <text x="95" y="12" fill="#38bdf8" font-family="'Kalam', cursive, sans-serif" font-size="16" font-weight="700" text-anchor="middle">Círculo & Formas</text>
            <text x="95" y="146" fill="#fffdf5" font-family="'Kalam', cursive, sans-serif" font-size="13" text-anchor="middle">Área: A = π·r²  |  Comp: 2π·r</text>
          </g>
        </svg>
      </div>
    `;
  }

  // Renderização do conteúdo textual formatado da lousa
  let contentHtml = "";
  if (rawContent) {
    contentHtml = `<div class="blackboard-parsed-content">${parseChalkMarkdown(rawContent)}</div>`;
  }

  let itemsHtml = "";
  if (!rawContent && items && items.length > 0) {
    const isRecipe = category === "recipe" || title.toLowerCase().includes("receita");
    itemsHtml = `
      <div class="blackboard-items-container ${isRecipe ? 'is-recipe' : ''}">
        ${items.map((item, idx) => `
          <div class="blackboard-item" style="animation-delay: ${idx * 90}ms">
            <span class="chalk-bullet">${isRecipe ? '✦' : '•'}</span>
            <span class="chalk-item-text">${formatChalkInline(item)}</span>
          </div>
        `).join("")}
      </div>
    `;
  }

  let notesHtml = "";
  if (notes && !rawContent.includes(notes)) {
    notesHtml = `
      <div class="blackboard-notes-box">
        <span class="chalk-notes-pin">📌</span>
        <p class="chalk-notes-text">${formatChalkInline(notes)}</p>
      </div>
    `;
  }

  const categoryBadgeMap: Record<string, string> = {
    recipe: "CULINÁRIA & RECEITA",
    science: "QUÍMICA & CIÊNCIA",
    concept: "CONCEITO TEÓRICO",
    code: "ENGENHARIA DE SOFTWARE",
    security: "BLINDAGEM & DEFESA DE SERVIDORES",
    firewall: "BLINDAGEM & DEFESA DE SERVIDORES",
    general: "LOUSA DIDÁTICA",
  };
  const categoryLabel = categoryBadgeMap[category] || "LOUSA DIDÁTICA";

  const slate = document.createElement("div");
  slate.className = "hud-blackboard-slate";
  slate.innerHTML = `
    <div class="hud-blackboard-frame">
      <div class="hud-blackboard-dust-layer" aria-hidden="true"></div>
      
      <div class="hud-blackboard-header">
        <div class="hud-blackboard-title-group">
          <div class="hud-blackboard-badge">
            <span class="chalk-dot"></span>
            <span>${categoryLabel}</span>
          </div>
          <h2 class="hud-blackboard-title">${escapeDiaryText(title)}</h2>
        </div>
        <button class="hud-blackboard-close-btn" type="button" aria-label="Fechar Lousa" title="Fechar Lousa (ou fale 'pode fechar a lousa')">
          ✕
        </button>
      </div>

      <div class="hud-blackboard-body">
        ${diagramHtml}
        ${contentHtml}
        ${itemsHtml}
        ${notesHtml}
      </div>

      <div class="hud-blackboard-footer">
        <div class="chalk-palette-bar">
          <span class="chalk-stylus-chip blood-red"><span class="stylus-dot"></span>Giz Vermelho</span>
          <span class="chalk-stylus-chip cyan"><span class="stylus-dot"></span>Ciano Neon</span>
          <span class="chalk-stylus-chip green"><span class="stylus-dot"></span>Esmeralda</span>
          <span class="chalk-stylus-chip pink"><span class="stylus-dot"></span>Jinx Glow</span>
        </div>
        <div class="hud-blackboard-voice-hint">
          <span>💬 Diga: "ULTRON, pode fechar a lousa" para recolher</span>
        </div>
      </div>
    </div>
  `;

  const closeBtn = slate.querySelector(".hud-blackboard-close-btn");
  closeBtn?.addEventListener("click", () => {
    closeHolographicBlackboard();
  });

  hudBlackboardContainer.appendChild(slate);
  applyState("executing");

  // Mantém a lousa aberta por 90 segundos ou até comando de fechar
  hudBlackboardTimer = setTimeout(() => {
    closeHolographicBlackboard();
  }, 90000);
}

function showHolographicConatus(data: ConatusHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.35);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const score = typeof data.score === "number" && Number.isFinite(data.score)
    ? Math.max(0, Math.min(100, Math.round(data.score))) : 0;
  const activeEmotion = (data.emotion || "serenidade").toLowerCase();
  const affect = data.affect || "Serenitas / Harmonia";
  const word = (data.word || "PAZ").toUpperCase();
  const reflection = data.reflection || "Equilíbrio natural pronto para evoluir ao lado do usuário.";
  const agentName = (data.agent || personaName(activePersona)).trim();
  const delta = typeof data.delta === "number" && Number.isFinite(data.delta) ? Math.round(data.delta) : 0;
  const moodTier = (
    data.mood_tier ||
    (score <= 45 ? "baixo" : score <= 74 ? "mediano" : "alto")
  ).toLowerCase();
  const moodLabel =
    data.mood_label ||
    (moodTier === "baixo"
      ? "Abatido / Sensível"
      : moodTier === "mediano"
        ? "Equilibrado / Focado"
        : "Alegre / Radiante");
  const voiceToneShort =
    moodTier === "baixo"
      ? "Voz Sensível"
      : moodTier === "mediano"
        ? "Voz Equilibrada"
        : "Voz Alegre";
  const voiceToneFull =
    data.voice_tone ||
    (moodTier === "baixo"
      ? "Tom mais baixo, calmo e sensível"
      : moodTier === "mediano"
        ? "Tom equilibrado, natural e sereno"
        : "Tom alegre, leve e vibrante");
  const tasksCount = Number(data.metrics?.tasks_completed ?? data.success_count ?? 0);
  const praisesCount = Number(data.metrics?.praises_received ?? data.praise_count ?? 0);

  // These colors are embedded in templates with alpha suffixes: require hex RGB.
  const safeColor = (value: unknown, fallback = "#a78bfa"): string =>
    typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
  const activeColor = safeColor(data.color,
    LUNA_EMOTIONS_DEFAULT_PALETTE.find(e => e.label === activeEmotion)?.color || "#a78bfa");
  const category = data.category || (LUNA_EMOTIONS_DEFAULT_PALETTE.find(e => e.label === activeEmotion)?.category || "Serena");

  const palette = (data.palette && data.palette.length > 0)
    ? data.palette
    : LUNA_EMOTIONS_DEFAULT_PALETTE.map(e => ({
        ...e,
        is_active: e.label === activeEmotion
      }));

  const pillsHtml = palette.map(p => {
    const isActive = Boolean(p.is_active || p.label.toLowerCase() === activeEmotion);
    const activeClass = isActive ? "is-active" : "";
    const color = safeColor(p.color);
    return `
      <div class="hud-conatus-pill ${activeClass}" style="--pill-color: ${color}; --pill-color-bg: ${color}24; --pill-color-glow: ${color}55;" title="${escapeDiaryText(p.category)}: ${escapeDiaryText(p.label.toUpperCase())}">
        <span class="hud-conatus-pill-dot" style="background: ${color};"></span>
        <span class="hud-conatus-pill-name">${escapeDiaryText(p.label)}</span>
      </div>
    `;
  }).join("");

  const ringRadius = 30;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringOffset = ringCircumference * (1 - score / 100);
  const deltaBadgeHtml =
    delta !== 0
      ? `<span class="hud-conatus-delta ${delta > 0 ? "is-up" : "is-down"}">${delta > 0 ? `+${delta}` : `${delta}`} pts</span>`
      : "";
  const meterStartColor =
    moodTier === "baixo" ? "#60a5fa" : moodTier === "mediano" ? "#38bdf8" : "#34d399";

  const card = document.createElement("div");
  card.className = `hud-conatus-card is-tier-${escapeDiaryText(moodTier)}`;
  card.style.setProperty("--conatus-accent", activeColor);
  card.style.setProperty("--conatus-glow", `${activeColor}3b`);
  card.style.setProperty("--glow-accent", activeColor);
  card.style.setProperty("--glow-shadow", `${activeColor}3b`);

  card.innerHTML = `
    <div class="hud-conatus-header">
      <div class="hud-conatus-header-badge" style="color: ${activeColor};">
        <span class="hud-conatus-sparkle">✦</span>
        <span>CONATUS NEURAL // ${escapeDiaryText(agentName.toUpperCase())}</span>
      </div>
      <div class="hud-conatus-header-right">
        <span class="hud-conatus-category-tag" style="border-color: ${activeColor}99; color: ${activeColor}; box-shadow: 0 0 12px ${activeColor}33;">
          ${escapeDiaryText(category.toUpperCase())} • ${escapeDiaryText(word)}
        </span>
        <button type="button" class="hud-conatus-close-btn" id="hud-conatus-close-btn" aria-label="Fechar Conatus" title="Fechar">✕</button>
      </div>
    </div>

    <div class="hud-conatus-body">
      <div class="hud-conatus-hero-row">
        <div class="hud-conatus-ring-wrap">
          <svg class="hud-conatus-ring-svg" viewBox="0 0 72 72" aria-hidden="true">
            <circle class="hud-conatus-ring-bg" cx="36" cy="36" r="${ringRadius}"></circle>
            <circle class="hud-conatus-ring-progress" cx="36" cy="36" r="${ringRadius}"
              style="stroke: ${activeColor}; stroke-dasharray: ${ringCircumference.toFixed(1)}; stroke-dashoffset: ${ringOffset.toFixed(1)}; filter: drop-shadow(0 0 6px ${activeColor}99);"></circle>
          </svg>
          <div class="hud-conatus-score-inner">
            <span class="hud-conatus-score-num">${score}</span>
            <span class="hud-conatus-score-denom">/100</span>
          </div>
        </div>
        <div class="hud-conatus-affect-meta">
          <div class="hud-conatus-affect-title">
            <span class="hud-conatus-affect-dot" style="background: ${activeColor}; box-shadow: 0 0 10px ${activeColor};"></span>
            <span>${escapeDiaryText(affect)}</span>
            ${deltaBadgeHtml}
          </div>
          <div class="hud-conatus-meter-track">
            <div class="hud-conatus-meter-fill" style="width: ${score}%; background: linear-gradient(90deg, ${meterStartColor}, ${activeColor}); box-shadow: 0 0 10px ${activeColor}aa;"></div>
          </div>
          <div class="hud-conatus-sub-label">
            <span>${escapeDiaryText(moodLabel)}</span>
            <span style="color: ${activeColor}; font-weight: 700;">${score}% Potência</span>
          </div>
          <div class="hud-conatus-stats-row">
            <span class="hud-conatus-stat-chip">✓ ${tasksCount} acerto${tasksCount === 1 ? "" : "s"}</span>
            <span class="hud-conatus-stat-chip">★ ${praisesCount} elogio${praisesCount === 1 ? "" : "s"}</span>
            <span class="hud-conatus-stat-chip is-voice" style="border-color: ${activeColor}55; color: ${activeColor};">🎙 ${escapeDiaryText(voiceToneShort)}</span>
          </div>
        </div>
      </div>

      <div class="hud-conatus-reflection-box" style="border-left-color: ${activeColor};">
        <p class="hud-conatus-reflection-text">“${escapeDiaryText(reflection)}”</p>
      </div>

      <div class="hud-conatus-matrix-section">
        <div class="hud-conatus-matrix-header">
          <span>ESPECTRO AFETIVO (${palette.length} EMOÇÕES)</span>
          <span>SENTIMENTO: <strong style="color: ${activeColor};">${escapeDiaryText(activeEmotion.toUpperCase())}</strong></span>
        </div>
        <div class="hud-conatus-matrix-grid">
          ${pillsHtml}
        </div>
      </div>
    </div>

    <div class="hud-smart-home-footer hud-conatus-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${activeColor}; box-shadow: 0 0 10px ${activeColor};"></span>
        <span>${escapeDiaryText(voiceToneFull)} • Projeção ativa: ${escapeDiaryText(word)}</span>
      </div>
      <span class="hud-smart-host-tag">Conatus Neural • ${escapeDiaryText(agentName)}</span>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  const closeBtn = card.querySelector<HTMLButtonElement>("#hud-conatus-close-btn");
  closeBtn?.addEventListener("click", () => {
    if (hudMediaTimer) {
      clearTimeout(hudMediaTimer);
      hudMediaTimer = null;
    }
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      if (hudMediaContainer) hudMediaContainer.innerHTML = "";
    }, 380);
  });
  applyState("speaking");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

interface QuotaTelemetryHudData {
  type?: "quota_telemetry_hud";
  health?: {
    status?: string;
    current_rpm?: number;
    limit_rpm?: number;
    rpm_percent?: number;
    current_tpm?: number;
    message?: string;
  };
  rolling?: {
    rpm?: number;
    tpm?: number;
    requests_in_window?: number;
    total_input_tokens?: number;
    total_output_tokens?: number;
    total_tokens?: number;
  };
  daily?: {
    date?: string;
    total_requests?: number;
    total_input_tokens?: number;
    total_output_tokens?: number;
    total_tokens?: number;
    by_model?: Record<string, { requests?: number; total_tokens?: number }>;
  };
  cost_usd?: number;
  cost_brl?: number;
  avg_latency_ms?: number;
  active_key_preview?: string;
  formatted_report?: string;
}

function showHolographicQuotaTelemetry(data: QuotaTelemetryHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.35);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const healthStatus = String(data.health?.status || "healthy").toLowerCase();
  const statusBadge = healthStatus === "critical"
    ? `<span class="hud-quota-badge is-critical"><span class="hud-quota-dot is-critical"></span> CRÍTICO</span>`
    : healthStatus === "warning"
      ? `<span class="hud-quota-badge is-warning"><span class="hud-quota-dot is-warning"></span> ALERTA</span>`
      : `<span class="hud-quota-badge is-healthy"><span class="hud-quota-dot is-healthy"></span> NORMAL • COTA ESTÁVEL</span>`;

  const totalTokens = (data.daily?.total_tokens || 0).toLocaleString("pt-BR");
  const inputTokens = (data.daily?.total_input_tokens || 0).toLocaleString("pt-BR");
  const outputTokens = (data.daily?.total_output_tokens || 0).toLocaleString("pt-BR");
  const rpm = data.rolling?.rpm || 0;
  const tpm = (data.rolling?.tpm || 0).toLocaleString("pt-BR");
  const requests = data.daily?.total_requests || 0;
  const costUsd = typeof data.cost_usd === "number" ? data.cost_usd.toFixed(4) : "0.0000";
  const costBrl = typeof data.cost_brl === "number" ? data.cost_brl.toFixed(2) : "0.00";
  const latency = data.avg_latency_ms ? `${data.avg_latency_ms} ms` : "Instantâneo";
  const keyPreview = data.active_key_preview || "Configurada";

  const card = document.createElement("div");
  card.className = "hud-quota-telemetry-card";

  card.innerHTML = `
    <div class="hud-quota-header">
      <div class="hud-quota-title-wrap">
        <div class="hud-quota-icon">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>
          </svg>
        </div>
        <div>
          <div class="hud-quota-title">TELEMETRIA DE IA • COTAS &amp; CONSUMO</div>
          <div class="hud-quota-subtitle">Google Gemini 3.8 Flash &amp; Multimodal Live</div>
        </div>
      </div>
      <div class="hud-quota-header-actions">
        ${statusBadge}
        <button type="button" class="hud-quota-close-btn" title="Fechar projeção" aria-label="Fechar">×</button>
      </div>
    </div>

    <div class="hud-quota-body">
      <div class="hud-quota-grid">
        <div class="hud-quota-stat-box is-primary">
          <div class="hud-quota-stat-label">TOKENS TOTAIS HOJE</div>
          <div class="hud-quota-stat-val">${totalTokens}</div>
          <div class="hud-quota-stat-sub">Entrada: ${inputTokens} | Saída: ${outputTokens}</div>
        </div>

        <div class="hud-quota-stat-box is-accent">
          <div class="hud-quota-stat-label">CUSTO ESTIMADO HOJE</div>
          <div class="hud-quota-stat-val">US$ ${costUsd}</div>
          <div class="hud-quota-stat-sub">~ R$ ${costBrl} (Base Flash + Live Áudio)</div>
        </div>

        <div class="hud-quota-stat-box">
          <div class="hud-quota-stat-label">TAXA ATUAL (JANELA 60s)</div>
          <div class="hud-quota-stat-val">${rpm} <span class="unit">RPM</span> · ${tpm} <span class="unit">TPM</span></div>
          <div class="hud-quota-stat-sub">Limite Seguro: 15 RPM / 1.000.000 TPM</div>
        </div>

        <div class="hud-quota-stat-box">
          <div class="hud-quota-stat-label">CHAVE ATIVA &amp; LATÊNCIA</div>
          <div class="hud-quota-stat-val is-key">${keyPreview}</div>
          <div class="hud-quota-stat-sub">${requests} chamadas · Latência média: ${latency}</div>
        </div>
      </div>
    </div>

    <div class="hud-quota-footer">
      <div class="hud-quota-footer-pulse">
        <span class="hud-quota-dot is-healthy" style="animation: pulse 1.8s infinite;"></span>
        <span>Sentinela de Cotas Ativo · Monitoramento Atômico Jones Moraes</span>
      </div>
    </div>
  `;

  const closeBtn = card.querySelector(".hud-quota-close-btn");
  if (closeBtn) {
    closeBtn.addEventListener("click", () => {
      card.classList.add("is-exiting");
      setTimeout(() => {
        clearAllHuds();
      }, 350);
    });
  }

  hudMediaContainer.appendChild(card);
  applyState("executing");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

interface SubagentPhaseItem {
  id: number;
  phase: string;
  desc: string;
  completed: boolean;
}

interface SubagentHudData {
  type: "subagent_hud";
  task_id: string;
  prompt: string;
  project_dir?: string;
  agent_type: string;
  plan_path: string;
  tasks: SubagentPhaseItem[];
  total_tasks: number;
  completed_tasks: number;
  percent: number;
  status: "running" | "completed" | "failed" | "cancelled" | string;
  output_tail?: string;
}

let activeSubagentTaskId: string | null = null;

function _renderSubagentCardContent(card: HTMLElement, data: SubagentHudData): void {
  const percent = Math.max(0, Math.min(100, Number(data.percent) || 0));
  const isDone = data.status === "completed";
  const isFailed = data.status === "failed";
  const isCancelled = data.status === "cancelled";

  const statusBadge = isDone
    ? `<span class="hud-subagent-badge is-completed"><span class="hud-subagent-dot is-completed"></span> CONCLUÍDO</span>`
    : isFailed
      ? `<span class="hud-subagent-badge is-failed"><span class="hud-subagent-dot is-failed"></span> FALHA</span>`
      : isCancelled
        ? `<span class="hud-subagent-badge is-cancelled"><span class="hud-subagent-dot is-cancelled"></span> CANCELADO</span>`
        : `<span class="hud-subagent-badge is-running"><span class="hud-subagent-dot is-running"></span> EM EXECUÇÃO</span>`;

  const agentLabel = (data.agent_type || "Codex").toUpperCase();
  const specFilename = (data.plan_path || "").split(/[\\/]/).pop() || "especificacao.md";

  const tasksListHtml = (data.tasks || []).map((t, idx) => {
    const isCompleted = t.completed;
    const isCurrent = !isDone && !isFailed && !isCancelled && !isCompleted && (idx === 0 || data.tasks[idx - 1].completed);
    const rowClass = isCompleted ? "hud-subagent-phase-row is-done" : isCurrent ? "hud-subagent-phase-row is-current" : "hud-subagent-phase-row";
    const checkIcon = isCompleted
      ? `<span class="hud-subagent-check is-checked">✓</span>`
      : isCurrent
        ? `<span class="hud-subagent-check is-pulsing">●</span>`
        : `<span class="hud-subagent-check is-pending">○</span>`;

    return `
      <div class="${rowClass}" data-phase-id="${escapeDiaryText(t.id)}">
        <div class="hud-subagent-check-wrap">${checkIcon}</div>
        <div class="hud-subagent-phase-info">
          <div class="hud-subagent-phase-title">Fase ${escapeDiaryText(t.id)}: ${escapeDiaryText(t.phase)}</div>
          <div class="hud-subagent-phase-desc">${escapeDiaryText(t.desc)}</div>
        </div>
      </div>
    `;
  }).join("");

  card.innerHTML = `
    <div class="hud-subagent-header">
      <div class="hud-subagent-title-wrap">
        <div class="hud-subagent-icon">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="4" y="4" width="16" height="16" rx="2" ry="2"/>
            <rect x="9" y="9" width="6" height="6"/>
            <line x1="9" y1="1" x2="9" y2="4"/>
            <line x1="15" y1="1" x2="15" y2="4"/>
            <line x1="9" y1="20" x2="9" y2="23"/>
            <line x1="15" y1="20" x2="15" y2="23"/>
            <line x1="20" y1="9" x2="23" y2="9"/>
            <line x1="20" y1="14" x2="23" y2="14"/>
            <line x1="1" y1="9" x2="4" y2="9"/>
            <line x1="1" y1="14" x2="4" y2="14"/>
          </svg>
        </div>
        <div>
          <div class="hud-subagent-title">SUBAGENTE ${escapeDiaryText(agentLabel)} • TEMPO REAL</div>
          <div class="hud-subagent-subtitle" title="${escapeDiaryText(data.prompt)}">${escapeDiaryText(data.prompt)}</div>
        </div>
      </div>
      <div class="hud-subagent-header-actions">
        <div class="hud-subagent-badge-slot">${statusBadge}</div>
        <button type="button" class="hud-subagent-close-btn" title="Fechar projeção" aria-label="Fechar">×</button>
      </div>
    </div>

    <div class="hud-subagent-body">
      <div class="hud-subagent-progress-box">
        <div class="hud-subagent-progress-meta">
          <span class="hud-subagent-progress-label">Progresso Geral</span>
          <span class="hud-subagent-progress-val">${percent}% (${escapeDiaryText(data.completed_tasks)} de ${escapeDiaryText(data.total_tasks)} fases)</span>
        </div>
        <div class="hud-subagent-track">
          <div class="hud-subagent-fill" style="width: ${percent}%;"></div>
        </div>
      </div>

      <div class="hud-subagent-phases-box">
        <div class="hud-subagent-section-label">Plano de Execução Faseado &bull; Checkbox Atômico</div>
        <div class="hud-subagent-phases-list">
          ${tasksListHtml}
        </div>
      </div>
    </div>

    <div class="hud-subagent-footer">
      <div class="hud-subagent-footer-spec">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="opacity: 0.7;">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
          <polyline points="14 2 14 8 20 8"/>
        </svg>
        <span class="hud-subagent-spec-path" title="${escapeDiaryText(data.plan_path)}">specs/${escapeDiaryText(specFilename)}</span>
      </div>
      <div class="hud-subagent-footer-engine">
        <span>ULTRON Neural Engine &bull; Jones Moraes</span>
      </div>
    </div>
  `;

  const closeBtn = card.querySelector(".hud-subagent-close-btn");
  if (closeBtn) {
    closeBtn.addEventListener("click", () => {
      card.classList.add("is-exiting");
      setTimeout(() => {
        clearAllHuds();
      }, 350);
    });
  }
}

function _updateSubagentCardDOM(card: HTMLElement, data: SubagentHudData): void {
  const percent = Math.max(0, Math.min(100, Number(data.percent) || 0));
  const isDone = data.status === "completed";
  const isFailed = data.status === "failed";
  const isCancelled = data.status === "cancelled";

  const badgeSlot = card.querySelector(".hud-subagent-badge-slot");
  if (badgeSlot) {
    badgeSlot.innerHTML = isDone
      ? `<span class="hud-subagent-badge is-completed"><span class="hud-subagent-dot is-completed"></span> CONCLUÍDO</span>`
      : isFailed
        ? `<span class="hud-subagent-badge is-failed"><span class="hud-subagent-dot is-failed"></span> FALHA</span>`
        : isCancelled
          ? `<span class="hud-subagent-badge is-cancelled"><span class="hud-subagent-dot is-cancelled"></span> CANCELADO</span>`
          : `<span class="hud-subagent-badge is-running"><span class="hud-subagent-dot is-running"></span> EM EXECUÇÃO</span>`;
  }

  const fillEl = card.querySelector(".hud-subagent-fill") as HTMLElement | null;
  if (fillEl) {
    fillEl.style.width = `${percent}%`;
  }

  const progressValEl = card.querySelector(".hud-subagent-progress-val");
  if (progressValEl) {
    progressValEl.textContent = `${percent}% (${data.completed_tasks} de ${data.total_tasks} fases)`;
  }

  const phasesListEl = card.querySelector(".hud-subagent-phases-list");
  if (phasesListEl) {
    phasesListEl.innerHTML = (data.tasks || []).map((t, idx) => {
      const isCompleted = t.completed;
      const isCurrent = !isDone && !isFailed && !isCancelled && !isCompleted && (idx === 0 || data.tasks[idx - 1].completed);
      const rowClass = isCompleted ? "hud-subagent-phase-row is-done" : isCurrent ? "hud-subagent-phase-row is-current" : "hud-subagent-phase-row";
      const checkIcon = isCompleted
        ? `<span class="hud-subagent-check is-checked">✓</span>`
        : isCurrent
          ? `<span class="hud-subagent-check is-pulsing">●</span>`
          : `<span class="hud-subagent-check is-pending">○</span>`;

      return `
        <div class="${rowClass}" data-phase-id="${escapeDiaryText(t.id)}">
          <div class="hud-subagent-check-wrap">${checkIcon}</div>
          <div class="hud-subagent-phase-info">
            <div class="hud-subagent-phase-title">Fase ${escapeDiaryText(t.id)}: ${escapeDiaryText(t.phase)}</div>
            <div class="hud-subagent-phase-desc">${escapeDiaryText(t.desc)}</div>
          </div>
        </div>
      `;
    }).join("");
  }

  if (isDone || isFailed || isCancelled) {
    if (hudMediaTimer) clearTimeout(hudMediaTimer);
    hudMediaTimer = setTimeout(() => {
      card.classList.add("is-exiting");
      hudMediaExitTimer = setTimeout(() => {
        clearAllHuds();
      }, 650);
    }, 18000);
  }
}

function showHolographicSubagent(data: SubagentHudData): void {
  if (!hudMediaContainer) return;

  const existing = hudMediaContainer.querySelector(`.hud-subagent-card[data-task-id="${data.task_id}"]`) as HTMLElement | null;
  if (existing) {
    _updateSubagentCardDOM(existing, data);
    return;
  }

  clearAllHuds();
  playSound("hud", 0.35);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  activeSubagentTaskId = data.task_id;
  const card = document.createElement("div");
  card.className = "hud-subagent-card";
  card.setAttribute("data-task-id", data.task_id);

  _renderSubagentCardContent(card, data);

  hudMediaContainer.appendChild(card);
  applyState("executing");

  if (data.status === "completed" || data.status === "failed" || data.status === "cancelled") {
    hudMediaTimer = setTimeout(() => {
      card.classList.add("is-exiting");
      hudMediaExitTimer = setTimeout(() => {
        clearAllHuds();
      }, 650);
    }, 18000);
  }
}

(window as unknown as {
  showHolographicBlackboard: typeof showHolographicBlackboard;
  closeHolographicBlackboard: typeof closeHolographicBlackboard;
  closeHolographicProjections: typeof closeHolographicProjections;
  showHolographicConatus: typeof showHolographicConatus;
}).showHolographicBlackboard = showHolographicBlackboard;
(window as unknown as { closeHolographicBlackboard: typeof closeHolographicBlackboard }).closeHolographicBlackboard = closeHolographicBlackboard;
(window as unknown as { closeHolographicProjections: typeof closeHolographicProjections }).closeHolographicProjections = closeHolographicProjections;
(window as unknown as { showHolographicConatus: typeof showHolographicConatus }).showHolographicConatus = showHolographicConatus;
(window as unknown as { showHolographicGuardianSecurity: typeof showHolographicGuardianSecurity }).showHolographicGuardianSecurity = showHolographicGuardianSecurity;
(window as unknown as { showHolographicPlanetaryMap: typeof showHolographicPlanetaryMap }).showHolographicPlanetaryMap = showHolographicPlanetaryMap;
(window as unknown as { closeHolographicPlanetaryMap: typeof closeHolographicPlanetaryMap }).closeHolographicPlanetaryMap = closeHolographicPlanetaryMap;
(window as unknown as { showHolographicQuotaTelemetry: typeof showHolographicQuotaTelemetry }).showHolographicQuotaTelemetry = showHolographicQuotaTelemetry;
(window as unknown as { showHolographicSubagent: typeof showHolographicSubagent }).showHolographicSubagent = showHolographicSubagent;

interface McpChatMessage {
  role: "user" | "assistant" | string;
  text: string;
}

interface McpConversationItem {
  id: string;
  title: string;
  updated_label?: string;
}

interface McpGeneratedImage {
  url: string;
  path?: string;
  filename?: string;
  revised_prompt?: string;
}

interface McpHudData {
  type?: "mcp_hud";
  server_id?: string;
  server_label?: string;
  tool?: string;
  status?: "running" | "in_progress" | "completed" | "error" | string;
  prompt?: string;
  response?: string;
  chat_title?: string;
  task_id?: string;
  version?: string;
  agent?: string;
  messages?: McpChatMessage[];
  conversations?: McpConversationItem[];
  images?: McpGeneratedImage[];
}

function openMcpImageLightbox(url: string, title: string): void {
  const existing = document.getElementById("hud-mcp-lightbox");
  if (existing) existing.remove();

  const overlay = document.createElement("div");
  overlay.id = "hud-mcp-lightbox";
  overlay.className = "hud-mcp-lightbox";
  overlay.innerHTML = `
    <div class="hud-mcp-lightbox-card" role="dialog" aria-label="${escapeDiaryText(title)}">
      <div class="hud-mcp-lightbox-header">
        <span class="hud-mcp-lightbox-title">🎨 ${escapeDiaryText(title)} • OpenAI Codex Image Gen</span>
        <div class="hud-mcp-lightbox-actions">
          <a href="${escapeDiaryText(url)}" download="${escapeDiaryText(title)}" class="hud-mcp-img-btn">⬇ Baixar PNG</a>
          <a href="${escapeDiaryText(url)}" target="_blank" rel="noopener" class="hud-mcp-img-btn">↗ Nova Guia</a>
          <button type="button" class="hud-conatus-close-btn" id="hud-mcp-lightbox-close" aria-label="Fechar ampliação">✕</button>
        </div>
      </div>
      <div class="hud-mcp-lightbox-stage">
        <img src="${escapeDiaryText(url)}" alt="${escapeDiaryText(title)}" class="hud-mcp-lightbox-img" />
      </div>
    </div>
  `;
  overlay.addEventListener("click", (ev) => {
    if (ev.target === overlay || (ev.target as HTMLElement).id === "hud-mcp-lightbox-close") {
      overlay.remove();
    }
  });
  document.body.appendChild(overlay);
}

function showHolographicMcpBridge(data: McpHudData): void {
  if (!hudMediaContainer) return;

  const status = String(data.status || "completed").toLowerCase();
  const isPending = status === "running" || status === "in_progress";
  const isError = status === "error";
  const serverLabel = String(data.server_label || data.server_id || "ChatGPT / OpenAI Codex").trim();
  const agentLabel = String(data.agent || personaName(activePersona)).trim();
  const toolLabel = String(data.tool || "codex_run_task").trim();
  const promptText = String(data.prompt || "").trim();
  const responseText = String(data.response || "").trim();
  const chatTitle = String(data.chat_title || "").trim();
  const messages = Array.isArray(data.messages) ? data.messages.filter((m) => m && m.text) : [];
  const conversations = Array.isArray(data.conversations) ? data.conversations.filter((c) => c && c.title) : [];
  const images = Array.isArray(data.images) ? data.images.filter((img) => img && img.url) : [];
  const isImageTask =
    toolLabel === "codex_generate_image" ||
    images.length > 0 ||
    /image_gen|gerar\s+imagem|criar\s+imagem|crie\s+uma\s+imagem|gere\s+uma\s+imagem/i.test(promptText);
  const accentColor = isError ? "#f87171" : isPending ? "#38bdf8" : "#10b981";
  const statusPillText = isError
    ? "⚠ FALHA NA COMUNICAÇÃO"
    : status === "running"
      ? isImageTask
        ? "🎨 ENVIANDO ARTE AO CODEX"
        : "⏳ ENVIANDO PARA OPENAI"
      : status === "in_progress"
        ? isImageTask
          ? "🎨 GERANDO IMAGEM NA OPENAI"
          : "⏳ PROCESSANDO NO CODEX"
        : images.length > 0
          ? images.length === 1
            ? "🎨 IMAGEM GERADA NO CODEX"
            : `🎨 ${images.length} IMAGENS GERADAS`
          : messages.length > 0
            ? `💬 ${messages.length} MENSAGENS`
            : conversations.length > 0
              ? `📂 ${conversations.length} CONVERSAS`
              : "✓ RESPOSTA CONFIRMADA";

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const existingCard = hudMediaContainer.querySelector<HTMLElement>(".hud-mcp-card");
  if (!existingCard) {
    clearAllHuds();
    playSound("hud", 0.34);
  }

  const imagesHtml =
    images.length > 0
      ? `
      <div class="hud-mcp-image-showcase" data-mcp-image-count="${images.length}">
        <div class="hud-mcp-image-bar">
          <span class="hud-mcp-image-badge">🎨 GERADOR DE IMAGEM OPENAI • CODEX${images.length > 1 ? ` (${images.length})` : ""}</span>
          <span class="hud-mcp-image-hint">Clique para ampliar</span>
        </div>
        <div class="hud-mcp-image-grid ${images.length > 1 ? "is-multi" : "is-single"}">
          ${images
            .map((img, idx) => {
              const fname = String(img.filename || `codex-image-${idx + 1}.png`).trim();
              const revPrompt = String(img.revised_prompt || "").trim();
              return `
                <figure class="hud-mcp-image-frame">
                  <div class="hud-mcp-image-stage" data-expand-url="${escapeDiaryText(img.url)}" data-expand-title="${escapeDiaryText(fname)}">
                    <img
                      src="${escapeDiaryText(img.url)}"
                      alt="${escapeDiaryText(revPrompt || fname)}"
                      class="hud-mcp-generated-img"
                      loading="eager"
                    />
                  </div>
                  <figcaption class="hud-mcp-image-meta">
                    <div class="hud-mcp-image-meta-top">
                      <span class="hud-mcp-image-filename" title="${escapeDiaryText(img.path || fname)}">${escapeDiaryText(fname)}</span>
                      <div class="hud-mcp-image-actions">
                        <button type="button" class="hud-mcp-img-btn" data-expand-url="${escapeDiaryText(img.url)}" data-expand-title="${escapeDiaryText(fname)}">🔍 Ampliar</button>
                        <a href="${escapeDiaryText(img.url)}" download="${escapeDiaryText(fname)}" class="hud-mcp-img-btn">⬇ Baixar</a>
                      </div>
                    </div>
                    ${revPrompt ? `<div class="hud-mcp-image-prompt" title="${escapeDiaryText(revPrompt)}">${escapeDiaryText(revPrompt)}</div>` : ""}
                  </figcaption>
                </figure>
              `;
            })
            .join("")}
        </div>
      </div>
    `
      : "";

  let bodyHtml = "";
  if (messages.length > 0) {
    const bubblesHtml = messages
      .map((m) => {
        const isUser = String(m.role || "").toLowerCase() === "user";
        const sender = isUser ? `VOCÊ / ${agentLabel.toUpperCase()}` : "CHATGPT / CODEX";
        return `
          <div class="hud-mcp-chat-msg ${isUser ? "is-user" : "is-assistant"}">
            <div class="hud-mcp-chat-sender">${escapeDiaryText(sender)}</div>
            <div class="hud-mcp-chat-text">${escapeDiaryText(m.text)}</div>
          </div>
        `;
      })
      .join("");
    bodyHtml = `
      <div class="hud-mcp-section-bar">
        <span class="hud-mcp-section-title">💬 Conversa no Codex: <strong>${escapeDiaryText(chatTitle || promptText || "Chat ativo")}</strong></span>
        <span class="hud-mcp-section-sub">Turnos recentes limpos</span>
      </div>
      <div class="hud-mcp-chat-thread ${images.length > 0 ? "has-images" : ""}" id="hud-mcp-chat-thread">
        ${bubblesHtml}
      </div>
      ${imagesHtml}
    `;
  } else if (conversations.length > 0) {
    const rowsHtml = conversations
      .map((c, idx) => `
        <div class="hud-mcp-conv-row">
          <span class="hud-mcp-conv-num">${idx + 1}</span>
          <span class="hud-mcp-conv-title" title="${escapeDiaryText(c.title)}">${escapeDiaryText(c.title)}</span>
          ${c.updated_label ? `<span class="hud-mcp-conv-date">${escapeDiaryText(c.updated_label)}</span>` : ""}
        </div>
      `)
      .join("");
    bodyHtml = `
      <div class="hud-mcp-section-bar">
        <span class="hud-mcp-section-title">📂 Conversas criadas no ChatGPT / Codex</span>
        <span class="hud-mcp-section-sub">Diga “lê a conversa X” ou “continua na conversa X”</span>
      </div>
      <div class="hud-mcp-conv-list">
        ${rowsHtml}
      </div>
    `;
  } else {
    bodyHtml = `
      ${
        promptText
          ? `<div class="hud-mcp-bubble is-outgoing">
              <div class="hud-mcp-bubble-label">${escapeDiaryText(agentLabel.toUpperCase())} → ${escapeDiaryText(serverLabel.toUpperCase())}</div>
              <div class="hud-mcp-bubble-text">${escapeDiaryText(promptText)}</div>
            </div>`
          : ""
      }

      ${imagesHtml}

      <div class="hud-mcp-bubble is-incoming" style="border-left-color: ${accentColor};">
        <div class="hud-mcp-bubble-label" style="color: ${accentColor};">
          RESPOSTA DE ${escapeDiaryText(serverLabel.toUpperCase())}
          ${chatTitle ? `<span class="hud-mcp-chat-tag">• ${escapeDiaryText(chatTitle)}</span>` : ""}
        </div>
        <pre class="hud-mcp-response-pre ${images.length > 0 ? "is-compact" : ""}">${escapeDiaryText(responseText || "Aguardando retorno...")}</pre>
      </div>
    `;
  }

  const card = existingCard || document.createElement("div");
  card.className = `hud-mcp-card is-status-${escapeDiaryText(status)}${images.length > 0 ? " has-generated-images" : ""}`;
  card.style.setProperty("--mcp-accent", accentColor);
  card.style.setProperty("--mcp-glow", `${accentColor}38`);
  card.innerHTML = `
    <div class="hud-mcp-header">
      <div class="hud-mcp-title-wrap">
        <span class="hud-mcp-dot ${isPending ? "is-pulsing" : ""}" style="background: ${accentColor}; box-shadow: 0 0 10px ${accentColor};"></span>
        <span>CONEXÃO MCP // ${escapeDiaryText(serverLabel.toUpperCase())}</span>
      </div>
      <div class="hud-conatus-header-right">
        <span class="hud-mcp-status-pill" style="border-color: ${accentColor}99; color: ${accentColor}; background: ${accentColor}1a;">
          ${statusPillText}
        </span>
        <button type="button" class="hud-conatus-close-btn" id="hud-mcp-close-btn" aria-label="Fechar projeção MCP" title="Fechar">✕</button>
      </div>
    </div>

    <div class="hud-mcp-body">
      ${bodyHtml}
    </div>

    <div class="hud-smart-home-footer hud-conatus-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${accentColor}; box-shadow: 0 0 10px ${accentColor};"></span>
        <span>Ferramenta: ${escapeDiaryText(toolLabel)}${data.version ? ` • ${escapeDiaryText(data.version)}` : ""}</span>
      </div>
      <span class="hud-smart-host-tag">Ponte MCP • OpenAI Codex</span>
    </div>
  `;

  if (!existingCard) {
    hudMediaContainer.appendChild(card);
  }

  const threadEl = card.querySelector<HTMLElement>("#hud-mcp-chat-thread");
  if (threadEl) {
    threadEl.scrollTop = threadEl.scrollHeight;
  }

  card.querySelectorAll<HTMLElement>("[data-expand-url]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const expandUrl = el.getAttribute("data-expand-url") || "";
      const expandTitle = el.getAttribute("data-expand-title") || "Imagem Gerada";
      if (expandUrl) {
        openMcpImageLightbox(expandUrl, expandTitle);
      }
    });
  });

  const closeBtn = card.querySelector<HTMLButtonElement>("#hud-mcp-close-btn");
  closeBtn?.addEventListener("click", () => {
    if (hudMediaTimer) {
      clearTimeout(hudMediaTimer);
      hudMediaTimer = null;
    }
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      if (hudMediaContainer) hudMediaContainer.innerHTML = "";
    }, 360);
  });

  const stayMs = isPending ? 180000 : images.length > 0 ? 65000 : 28000;
  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      if (hudMediaContainer) hudMediaContainer.innerHTML = "";
    }, 450);
  }, stayMs);
}

(window as unknown as { showHolographicMcpBridge: typeof showHolographicMcpBridge }).showHolographicMcpBridge = showHolographicMcpBridge;

// ── Holographic Diary HUD Notification ─────────────────────────────────────
function escapeDiaryText(value: unknown): string {
  return String(value ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

interface DiaryHudData {
  type?: "diary_hud";
  action?: string;
  title?: string;
  filename?: string;
  category?: string;
  tags?: string[];
  conatus_score?: number;
  preview?: string;
  snippet?: string;
  entry?: Omit<DiaryHudData, "entry">;
}

function showHolographicDiaryHud(data: DiaryHudData): void {
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("execution", 0.45);

  if (hudMediaTimer) {
    clearTimeout(hudMediaTimer);
    hudMediaTimer = null;
  }
  if (hudMediaExitTimer) {
    clearTimeout(hudMediaExitTimer);
    hudMediaExitTimer = null;
  }

  const entry = data.entry || data;
  const title = escapeDiaryText(entry.title || "Nova Memória");
  const category = escapeDiaryText(formatDiaryCategoryLabel(entry.category || "memoria"));
  const tags = (entry.tags || []).map(t => escapeDiaryText(t.startsWith("#") ? t : `#${t}`)).join(" ");
  const preview = escapeDiaryText(cleanDiaryPreviewText(entry.preview || entry.snippet || "", entry.title || ""));
  const filename = escapeDiaryText(entry.filename || "");

  const card = document.createElement("div");
  card.className = "hud-diary-card";
  card.innerHTML = `
    <div class="hud-diary-header">
      <div class="hud-diary-badge">
        <span>📖</span>
        <span>DIÁRIO NEURAL • MEMÓRIA REGISTRADA</span>
      </div>
      <span class="diary-card-category">${category}</span>
    </div>
    <h3 class="hud-diary-title">${title}</h3>
    ${preview ? `<div class="hud-diary-preview-box">“${preview}”</div>` : ""}
    <div class="hud-diary-footer">
      <span>${tags}</span>
      <span>${filename}</span>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("speaking");

  hudMediaTimer = setTimeout(() => {
    card.classList.add("is-exiting");
    hudMediaExitTimer = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 400);
  }, 9000);
}

// ── Diário Neural Drawer & Markdown Reader Logic ───────────────────────────
interface DiaryNoteSummary {
  filename: string;
  title: string;
  date: string;
  created_ts?: number;
  is_recent_24h?: boolean;
  category: string;
  tags: string[];
  conatus_affect?: string;
  affect?: string;
  conatus_score?: number;
  sentiment?: string;
  sentiment_word?: string;
  preview?: string;
  snippet?: string;
}

interface DiaryNoteDetail {
  filename: string;
  title: string;
  body?: string;
  content?: string;
  frontmatter?: Record<string, unknown>;
  category?: string;
  date?: string;
  created_ts?: number;
  affect?: string;
  conatus_score?: number;
}

const DIARY_RECENT_WINDOW_MS = 24 * 60 * 60 * 1000;
let diaryNotes: DiaryNoteSummary[] = [];
let activeDiaryCategory = "all";
let diarySearchQuery = "";
let diaryListLoadId = 0;
let diaryNoteLoadId = 0;
let diaryBadgeExpiryTimer: ReturnType<typeof setTimeout> | null = null;

function stripDiaryAccentsLower(text: string): string {
  return (text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
}

function normalizeDiaryCategoryKey(raw: string): string {
  const plain = stripDiaryAccentsLower(raw || "memoria");
  if (plain === "preferencia" || plain === "preferencias" || plain === "gosto" || plain === "favorito") return "preferencia";
  if (plain === "aprendizado" || plain === "aprendizados") return "aprendizado";
  if (plain === "arquitetura" || plain === "decisao" || plain === "estudio" || plain === "servidor") return "arquitetura";
  if (plain === "memoria" || plain === "memorias" || plain === "marco" || plain === "pessoal" || plain === "geral" || !plain) return "memoria";
  return plain;
}

function formatDiaryCategoryLabel(raw: string): string {
  const key = normalizeDiaryCategoryKey(raw);
  const labels: Record<string, string> = {
    preferencia: "Preferência",
    memoria: "Memória",
    aprendizado: "Aprendizado",
    arquitetura: "Arquitetura",
  };
  return labels[key] || (raw || "Memória");
}

function humanizeDiaryAffectPt(affect: string): string {
  const raw = (affect || "").trim();
  if (!raw) return "";
  const plain = stripDiaryAccentsLower(raw);
  const ptMap: Record<string, string> = {
    "acquiescentia in se ipso": "Sintonia Plena",
    "laetitia radiante": "Alegria Radiante",
    "laetitia": "Alegria",
    "amor & vinculo": "Vínculo & Carinho",
    "gratitudo sincera": "Gratidão",
    "gloria / orgulho": "Conquista",
    "fides / confianca": "Confiança",
    "spes / esperanca viva": "Esperança",
    "hilaritas / descontracao": "Descontração",
    "admiratio / investigacao": "Curiosidade",
    "fortitudo / determinacao": "Determinação",
    "intentio / foco absoluto": "Foco Pleno",
    "cupiditas criativa": "Criatividade",
    "iluminatio / inspiracao": "Inspiração",
    "ratio / mente analitica": "Mente Analítica",
    "contemplatio spinoziana": "Reflexão",
    "commiseratio / empatia": "Empatia",
    "custodia / sentinela": "Proteção",
    "stupor / admiracao": "Admiração",
    "tranquillitas / calma": "Calma",
    "serenitas / harmonia": "Em Harmonia",
    "serenitas": "Em Harmonia",
    "desiderium / memoria": "Lembrança Afetiva",
    "vigilantia / alerta critico": "Alerta",
    "sollicitudo / cuidado": "Cuidado",
    "anxietas / inquietacao": "Atenção",
    "indignatio / auto-frustracao": "Foco em Corrigir",
    "pudor / autocritica": "Autocrítica",
    "lassitudo / fadiga": "Descanso",
    "fastidium / ociosidade": "Disponível",
  };
  if (ptMap[plain]) return ptMap[plain];
  for (const [latinKey, ptVal] of Object.entries(ptMap)) {
    if (plain.includes(latinKey)) return ptVal;
  }
  if (raw.includes("/")) {
    const right = raw.split("/")[1]?.trim();
    if (right) return right;
  }
  return raw;
}

function cleanDiaryPreviewText(raw: string, title: string): string {
  let text = (raw || "").trim();
  if (!text) return "";
  if (title) {
    const tEsc = title.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replace(new RegExp(`^#?\\s*${tEsc}\\s*`, "i"), "").trim();
  }
  text = text
    .replace(/^>?\s*\*?\*?Nota de Memória de [^:]+:\*?\*?\s*Registrado em [^.]+\.\s*/i, "")
    .replace(/^>?\s*Registrado em \d{4}-\d{2}-\d{2}[^.]+\.\s*/i, "")
    .trim();
  return text;
}

function parseDiaryNoteTimestampMs(note: { created_ts?: number; date?: string }): number | null {
  if (typeof note.created_ts === "number" && Number.isFinite(note.created_ts) && note.created_ts > 0) {
    return note.created_ts * 1000;
  }
  const raw = (note.date || "").trim();
  if (!raw) return null;
  const iso = raw.includes("T") ? raw : raw.replace(" ", "T");
  const parsed = Date.parse(iso);
  return Number.isFinite(parsed) ? parsed : null;
}

function isDiaryNoteRecent24h(note: { created_ts?: number; date?: string; is_recent_24h?: boolean }): boolean {
  const ts = parseDiaryNoteTimestampMs(note);
  if (ts !== null) {
    const age = Date.now() - ts;
    return age >= -60_000 && age < DIARY_RECENT_WINDOW_MS;
  }
  return Boolean(note.is_recent_24h);
}

function formatDiaryDateFriendly(dateStr: string, createdTs?: number): string {
  const ts = parseDiaryNoteTimestampMs({ date: dateStr, created_ts: createdTs });
  if (ts === null) return dateStr || "";
  const d = new Date(ts);
  const now = new Date();
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const sameDay = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
  if (sameDay) return `Hoje • ${hh}:${mm}`;
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isYesterday = d.getFullYear() === yesterday.getFullYear() && d.getMonth() === yesterday.getMonth() && d.getDate() === yesterday.getDate();
  if (isYesterday) return `Ontem • ${hh}:${mm}`;
  const dd = String(d.getDate()).padStart(2, "0");
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  return `${dd}/${mo}/${d.getFullYear()} • ${hh}:${mm}`;
}

function updateDiaryNotificationBadge(notes: DiaryNoteSummary[]): void {
  if (diaryBadgeExpiryTimer) {
    clearTimeout(diaryBadgeExpiryTimer);
    diaryBadgeExpiryTimer = null;
  }
  const now = Date.now();
  let recentCount = 0;
  let nextExpiryMs = Infinity;

  for (const n of notes) {
    const ts = parseDiaryNoteTimestampMs(n);
    if (ts !== null) {
      const remaining = DIARY_RECENT_WINDOW_MS - (now - ts);
      if (remaining > 0) {
        recentCount += 1;
        if (remaining < nextExpiryMs) nextExpiryMs = remaining;
      }
    } else if (n.is_recent_24h) {
      recentCount += 1;
    }
  }

  if (diaryBadgeCountEl) {
    if (recentCount > 0) {
      diaryBadgeCountEl.textContent = recentCount > 9 ? "9+" : String(recentCount);
      diaryBadgeCountEl.className = "diary-badge-count is-recent";
      diaryBadgeCountEl.title = `${recentCount} memória(s) salva(s) nas últimas 24h`;
      diaryBadgeCountEl.setAttribute("aria-label", `${recentCount} nova(s) memória(s) no diário nas últimas 24 horas`);
      diaryButtonEl?.classList.add("has-diary-notification");
    } else {
      diaryBadgeCountEl.textContent = "0";
      diaryBadgeCountEl.className = "diary-badge-count is-hidden";
      diaryBadgeCountEl.removeAttribute("title");
      diaryButtonEl?.classList.remove("has-diary-notification");
    }
  }

  if (recentCount > 0 && Number.isFinite(nextExpiryMs)) {
    const delay = Math.min(Math.max(1500, Math.ceil(nextExpiryMs) + 500), 2_147_000_000);
    diaryBadgeExpiryTimer = setTimeout(() => {
      updateDiaryNotificationBadge(diaryNotes);
      if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
        renderDiaryList();
      }
    }, delay);
  }
}

async function refreshDiaryBadgeSilently(): Promise<void> {
  const requestedPersona = activePersona;
  try {
    const res = await fetch(`/api/diary?persona=${requestedPersona}`);
    if (!res.ok) return;
    const json = await res.json() as { notes?: DiaryNoteSummary[]; entries?: DiaryNoteSummary[] };
    if (requestedPersona !== activePersona) return;
    diaryNotes = json.notes || json.entries || [];
    updateDiaryNotificationBadge(diaryNotes);
    if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
      renderDiaryList();
    }
  } catch {
    // silencioso em background
  }
}

async function fetchDiaryNotes(): Promise<void> {
  const requestedPersona = activePersona;
  const loadId = ++diaryListLoadId;
  try {
    if (diaryListPaneEl) {
      diaryListPaneEl.innerHTML = `
        <div class="diary-loading">
          <div class="diary-loading-spinner"></div>
          <span>Carregando memórias...</span>
        </div>`;
    }
    const res = await fetch(`/api/diary?persona=${requestedPersona}`);
    if (!res.ok) throw new Error("Erro ao buscar notas");
    const json = await res.json() as { notes?: DiaryNoteSummary[]; entries?: DiaryNoteSummary[] };
    if (requestedPersona !== activePersona || loadId !== diaryListLoadId) return;
    diaryNotes = json.notes || json.entries || [];
    updateDiaryNotificationBadge(diaryNotes);
    renderDiaryList();
  } catch (err) {
    if (requestedPersona !== activePersona || loadId !== diaryListLoadId) return;
    console.error("Erro ao carregar diário:", err);
    if (diaryListPaneEl) {
      diaryListPaneEl.innerHTML = `
        <div class="diary-empty-container">
          <div class="diary-empty-icon-wrapper">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="10"></circle>
              <line x1="12" y1="8" x2="12" y2="12"></line>
              <line x1="12" y1="16" x2="12.01" y2="16"></line>
            </svg>
          </div>
          <h4 class="diary-empty-title">Falha ao sincronizar</h4>
          <p class="diary-empty-desc">Não foi possível carregar as notas no momento. Tente atualizar no botão acima.</p>
        </div>`;
    }
  }
}

function renderDiaryList(): void {
  if (!diaryListPaneEl) return;

  const activeCatNorm = activeDiaryCategory === "all" ? "all" : normalizeDiaryCategoryKey(activeDiaryCategory);
  const filtered = diaryNotes.filter((note) => {
    const noteCatNorm = normalizeDiaryCategoryKey(note.category || "memoria");
    const matchesCat = activeCatNorm === "all" || noteCatNorm === activeCatNorm;
    const q = diarySearchQuery.toLowerCase().trim();
    if (!q) return matchesCat;
    const inTitle = (note.title || "").toLowerCase().includes(q);
    const inTags = (note.tags || []).some(t => t.toLowerCase().includes(q));
    const inPrev = cleanDiaryPreviewText(note.preview || note.snippet || "", note.title || "").toLowerCase().includes(q);
    return matchesCat && (inTitle || inTags || inPrev);
  });

  if (filtered.length === 0) {
    diaryListPaneEl.innerHTML = `
      <div class="diary-empty-container">
        <div class="diary-empty-icon-wrapper">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>
            <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>
            <path d="M12 6v6"></path>
            <path d="M9 9h6"></path>
          </svg>
        </div>
        <h4 class="diary-empty-title">Nenhum registro encontrado</h4>
        <p class="diary-empty-desc">Preferências, músicas favoritas, memórias pessoais e aprendizados salvos ficarão organizados aqui.</p>
      </div>`;
    return;
  }

  diaryListPaneEl.innerHTML = "";
  filtered.forEach((note, index) => {
    const isRecent = isDiaryNoteRecent24h(note);
    const card = document.createElement("div");
    card.className = `diary-card is-cascading${isRecent ? " is-recent-24h" : ""}`;
    card.style.animationDelay = `${index * 60}ms`;
    const tagsHtml = (note.tags || []).slice(0, 5).map(t => `<span class="diary-tag">${escapeDiaryText(t.startsWith("#") ? t : "#" + t)}</span>`).join("");
    const affectLabel = humanizeDiaryAffectPt(note.conatus_affect || note.affect || "");
    const rawScore = typeof note.conatus_score === "number" ? note.conatus_score : 85;
    const scorePct = Math.round(rawScore <= 1 ? rawScore * 100 : rawScore);
    const conatusHtml = affectLabel
      ? `<span class="diary-conatus-pill" title="Sintonia emocional no momento do registro">${escapeDiaryText(affectLabel)} • ${scorePct}%</span>`
      : "";
    const previewText = cleanDiaryPreviewText(note.preview || note.snippet || "", note.title || "");
    const catLabel = formatDiaryCategoryLabel(note.category || "memoria");
    const dateFriendly = formatDiaryDateFriendly(note.date || "", note.created_ts);
    const newBadgeHtml = isRecent ? `<span class="diary-new-badge" title="Salvo nas últimas 24 horas">Novo</span>` : "";

    card.innerHTML = `
      <div class="diary-card-top">
        <div class="diary-card-badges">
          <span class="diary-card-category">${escapeDiaryText(catLabel)}</span>
          ${newBadgeHtml}
        </div>
        <span class="diary-card-date">${escapeDiaryText(dateFriendly)}</span>
      </div>
      <h3 class="diary-card-title">${escapeDiaryText(note.title || note.filename)}</h3>
      ${previewText ? `<div class="diary-card-preview">${escapeDiaryText(previewText)}</div>` : ""}
      <div class="diary-card-footer">
        <div class="diary-card-tags">${tagsHtml}</div>
        ${conatusHtml}
      </div>
    `;

    card.addEventListener("click", () => {
      void viewDiaryNote(note.filename);
    });

    diaryListPaneEl.appendChild(card);
  });
}

function renderMarkdown(md: string): string {
  let html = md
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  // Code blocks
  html = html.replace(/```([a-z]*)\n([\s\S]*?)```/g, (_m, _lang, code) => {
    return `<pre><code>${code}</code></pre>`;
  });

  // Inline code
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");

  // Headers
  html = html.replace(/^### (.*$)/gim, "<h3>$1</h3>");
  html = html.replace(/^## (.*$)/gim, "<h2>$1</h2>");
  html = html.replace(/^# (.*$)/gim, "<h1>$1</h1>");

  // Blockquotes
  html = html.replace(/^\> (.*$)/gim, "<blockquote>$1</blockquote>");

  // Bold & Italic
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");

  // Lists
  html = html.replace(/^\- (.*$)/gim, "<li>$1</li>");
  html = html.replace(/(<li>.*<\/li>)/gms, "<ul>$1</ul>");

  // Paragraphs
  html = html.split("\n\n").map(para => {
    para = para.trim();
    if (para.startsWith("<h") || para.startsWith("<pre") || para.startsWith("<ul") || para.startsWith("<blockquote")) {
      return para;
    }
    return `<p>${para.replace(/\n/g, "<br>")}</p>`;
  }).join("\n");

  return html;
}

async function viewDiaryNote(filename: string): Promise<void> {
  if (!diaryViewPaneEl || !diaryViewBodyEl || !diaryViewMetaEl) return;
  const requestedPersona = activePersona;
  const loadId = ++diaryNoteLoadId;

  try {
    diaryViewBodyEl.innerHTML = `<div class="diary-loading">Carregando conteúdo da memória...</div>`;
    diaryViewPaneEl.classList.remove("is-hidden");

    const res = await fetch(`/api/diary/note?persona=${requestedPersona}&file=${encodeURIComponent(filename)}`);
    if (!res.ok) throw new Error("Erro ao carregar conteúdo da nota");
    const note = await res.json() as DiaryNoteDetail;
    if (requestedPersona !== activePersona || loadId !== diaryNoteLoadId) return;

    const fm = note.frontmatter || {};
    const date = formatDiaryDateFriendly((fm.date as string) || note.date || "", note.created_ts);
    const category = formatDiaryCategoryLabel((fm.category as string) || note.category || "memoria");
    const affect = humanizeDiaryAffectPt((fm.conatus_affect as string) || note.affect || "");
    const rawScore = fm.conatus_score !== undefined ? fm.conatus_score : note.conatus_score;
    const score = rawScore !== undefined ? Math.round(Number(rawScore) <= 1 ? Number(rawScore) * 100 : Number(rawScore)) : null;

    diaryViewMetaEl.innerHTML = `
      <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap; justify-content: space-between; width: 100%;">
        <div style="display: flex; gap: 8px; align-items: center; flex-wrap: wrap;">
          <span class="diary-card-category">${escapeDiaryText(category)}</span>
          <span class="diary-card-date">${escapeDiaryText(date)}</span>
          ${affect ? `<span class="diary-conatus-pill">${escapeDiaryText(affect)}${score ? ` • ${score}%` : ""}</span>` : ""}
        </div>
        <button type="button" class="diary-delete-btn" title="Excluir esta memória do Diário Neural">🗑️ Excluir Nota</button>
      </div>
    `;
    const delBtn = diaryViewMetaEl.querySelector(".diary-delete-btn") as HTMLButtonElement | null;
    delBtn?.addEventListener("click", async () => {
      delBtn.disabled = true;
      delBtn.textContent = "Excluindo...";
      try {
        const delRes = await fetch(`/api/diary/delete?persona=${requestedPersona}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ filename }),
        });
        if (delRes.ok) {
          diaryViewPaneEl?.classList.add("is-hidden");
          void fetchDiaryNotes();
        } else {
          delBtn.disabled = false;
          delBtn.textContent = "🗑️ Excluir Nota";
        }
      } catch {
        delBtn.disabled = false;
        delBtn.textContent = "🗑️ Excluir Nota";
      }
    });

    diaryViewBodyEl.innerHTML = renderMarkdown(note.body || note.content || "");
  } catch (err) {
    if (requestedPersona !== activePersona || loadId !== diaryNoteLoadId) return;
    console.error("Erro ao ler nota.");
    diaryViewBodyEl.innerHTML = `<div class="diary-empty">Não foi possível ler a nota. Tente novamente.</div>`;
  }
}

function switchDiaryCategory(category: string, query?: string): void {
  const plain = stripDiaryAccentsLower(category || "all");
  let norm = "all";
  if (plain === "preferencia" || plain === "preferencias" || plain === "gosto" || plain === "favorito" || plain === "favoritos") {
    norm = "preferencia";
  } else if (plain === "aprendizado" || plain === "aprendizados" || plain === "licao" || plain === "licoes") {
    norm = "aprendizado";
  } else if (plain === "arquitetura" || plain === "decisao" || plain === "decisoes" || plain === "estudio" || plain === "servidor" || plain === "sistema") {
    norm = "arquitetura";
  } else if (plain === "memoria" || plain === "memorias" || plain === "lembranca" || plain === "lembrancas" || plain === "marco") {
    norm = "memoria";
  } else if (plain === "all" || plain === "todas" || plain === "tudo" || !plain) {
    norm = "all";
  } else {
    norm = normalizeDiaryCategoryKey(plain);
  }
  activeDiaryCategory = norm;
  if (diaryFilterChipsEl) {
    diaryFilterChipsEl.querySelectorAll(".diary-chip").forEach((c) => {
      const chipCat = (c as HTMLElement).dataset.category || "all";
      c.classList.toggle("is-active", chipCat === norm);
    });
  }
  if (typeof query === "string" && query.trim()) {
    diarySearchQuery = query.trim();
    if (diarySearchInputEl) {
      diarySearchInputEl.value = query.trim();
    }
  }
  if (diaryViewPaneEl) diaryViewPaneEl.classList.add("is-hidden");
  renderDiaryList();
}

function openDiaryDrawer(category?: string, query?: string): void {
  if (!diaryDrawerEl) return;
  playSound("hud", 0.3);
  diaryDrawerEl.classList.remove("is-closed");
  diaryDrawerEl.setAttribute("aria-hidden", "false");
  if (diaryViewPaneEl) diaryViewPaneEl.classList.add("is-hidden");
  if (category || query !== undefined) {
    switchDiaryCategory(category || activeDiaryCategory, query);
  }
  void fetchDiaryNotes();
}

function closeDiaryDrawer(): void {
  if (!diaryDrawerEl) return;
  diaryDrawerEl.classList.add("is-closed");
  diaryDrawerEl.setAttribute("aria-hidden", "true");
}

function toggleDiaryDrawer(): void {
  if (diaryDrawerEl?.classList.contains("is-closed")) {
    openDiaryDrawer();
  } else {
    closeDiaryDrawer();
  }
}

async function openDiaryFolder(): Promise<void> {
  const btn = typeof diaryFolderBtnEl !== "undefined" ? diaryFolderBtnEl : null;
  const originalHtml = btn?.innerHTML;
  if (btn) {
    btn.disabled = true;
    btn.style.opacity = "0.75";
  }
  try {
    const res = await fetch(`/api/diary/open-folder?persona=${activePersona}`, { method: "POST" });
    if (res.ok) {
      if (btn) {
        btn.innerHTML = `
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#22c55e" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
          <span style="color:#86efac;font-weight:600;">Aberta!</span>
        `;
      }
    } else {
      if (btn) {
        btn.innerHTML = `<span style="color:#f87171;font-weight:600;">Indisponível</span>`;
      }
    }
  } catch (err) {
    console.warn("Falha ao abrir pasta no Explorer:", err);
    if (btn) {
      btn.innerHTML = `<span style="color:#f87171;font-weight:600;">Desconectado</span>`;
    }
  } finally {
    if (btn) {
      setTimeout(() => {
        if (originalHtml) {
          btn.innerHTML = originalHtml;
        }
        btn.disabled = false;
        btn.style.opacity = "";
      }, 2200);
    }
  }
}

(window as unknown as {
  showHolographicDiaryHud: typeof showHolographicDiaryHud;
  openDiaryDrawer: typeof openDiaryDrawer;
  closeDiaryDrawer: typeof closeDiaryDrawer;
  toggleDiaryDrawer: typeof toggleDiaryDrawer;
  switchDiaryCategory: typeof switchDiaryCategory;
}).showHolographicDiaryHud = showHolographicDiaryHud;
(window as unknown as {
  openDiaryDrawer: typeof openDiaryDrawer;
  closeDiaryDrawer: typeof closeDiaryDrawer;
  toggleDiaryDrawer: typeof toggleDiaryDrawer;
  switchDiaryCategory: typeof switchDiaryCategory;
}).switchDiaryCategory = switchDiaryCategory;
(window as unknown as {
  openDiaryDrawer: typeof openDiaryDrawer;
  closeDiaryDrawer: typeof closeDiaryDrawer;
  toggleDiaryDrawer: typeof toggleDiaryDrawer;
}).openDiaryDrawer = openDiaryDrawer;
(window as unknown as {
  openDiaryDrawer: typeof openDiaryDrawer;
  closeDiaryDrawer: typeof closeDiaryDrawer;
  toggleDiaryDrawer: typeof toggleDiaryDrawer;
}).closeDiaryDrawer = closeDiaryDrawer;
(window as unknown as {
  openDiaryDrawer: typeof openDiaryDrawer;
  closeDiaryDrawer: typeof closeDiaryDrawer;
  toggleDiaryDrawer: typeof toggleDiaryDrawer;
}).toggleDiaryDrawer = toggleDiaryDrawer;

// ── Agenda Interna (Lembranças, Calendário, Tarefas & Listas) Engine ─────
interface AgendaReminder {
  id: string;
  title: string;
  theme: string;
  date: string;
  time: string;
  notes?: string;
  completed?: boolean;
}
interface AgendaTask {
  id: string;
  title: string;
  priority: "alta" | "media" | "baixa";
  due_date?: string;
  completed?: boolean;
}
interface AgendaListItem {
  id: string;
  text: string;
  checked?: boolean;
}
interface AgendaList {
  id: string;
  name: string;
  category?: string;
  items: AgendaListItem[];
}
interface AgendaOverview {
  today?: string;
  pending_today_count?: number;
  upcoming_count?: number;
  reminders?: AgendaReminder[];
  tasks?: AgendaTask[];
  lists?: AgendaList[];
}

let agendaData: { reminders: AgendaReminder[]; tasks: AgendaTask[]; lists: AgendaList[]; today: string } = {
  reminders: [],
  tasks: [],
  lists: [],
  today: new Date().toISOString().slice(0, 10),
};
let activeAgendaTab: "calendar" | "tasks" | "lists" = "calendar";
let agendaSelectedDateFilter = "";
const _nowCal = new Date();
let agendaViewYear = _nowCal.getFullYear();
let agendaViewMonth = _nowCal.getMonth();
let agendaLoadSeq = 0;

function applyAgendaOverview(payload: AgendaOverview): void {
  if (!payload || typeof payload !== "object") return;
  agendaData = {
    reminders: Array.isArray(payload.reminders) ? payload.reminders : [],
    tasks: Array.isArray(payload.tasks) ? payload.tasks : [],
    lists: Array.isArray(payload.lists) ? payload.lists : [],
    today: payload.today || agendaData.today,
  };
  const pendingToday = Number(payload.pending_today_count ?? 0);
  let upcomingCount = Number(payload.upcoming_count ?? 0);
  if (typeof payload.upcoming_count !== "number" && Array.isArray(agendaData.reminders)) {
    upcomingCount = agendaData.reminders.filter(
      (r) => !r.completed && r.date && r.date > agendaData.today
    ).length;
  }
  const totalScheduled = pendingToday + upcomingCount;
  const badgeLabel = totalScheduled > 99 ? "99+" : String(totalScheduled);
  if (agendaBadgeCountEl) {
    if (pendingToday > 0) {
      agendaBadgeCountEl.textContent = badgeLabel;
      agendaBadgeCountEl.className = "agenda-badge-count is-today";
      const detail = upcomingCount > 0
        ? `${pendingToday} hoje · ${upcomingCount} nos próximos dias (${totalScheduled} no total)`
        : `${pendingToday} compromisso(s) para hoje!`;
      agendaBadgeCountEl.title = detail;
      agendaBadgeCountEl.setAttribute("aria-label", detail);
    } else if (upcomingCount > 0) {
      agendaBadgeCountEl.textContent = badgeLabel;
      agendaBadgeCountEl.className = "agenda-badge-count is-upcoming";
      agendaBadgeCountEl.title = `${upcomingCount} compromisso(s) nos próximos dias`;
      agendaBadgeCountEl.setAttribute("aria-label", `${upcomingCount} compromisso(s) nos próximos dias`);
    } else {
      agendaBadgeCountEl.textContent = "0";
      agendaBadgeCountEl.className = "agenda-badge-count is-hidden";
      agendaBadgeCountEl.removeAttribute("title");
      agendaBadgeCountEl.removeAttribute("aria-label");
    }
  }
  renderAgendaAll();
}

async function fetchAgendaOverview(): Promise<void> {
  const reqPersona = activePersona;
  const seq = ++agendaLoadSeq;
  try {
    const res = await fetch(`/api/agenda?persona=${reqPersona}`);
    if (!res.ok) return;
    const data = (await res.json()) as AgendaOverview;
    if (reqPersona !== activePersona || seq !== agendaLoadSeq) return;
    applyAgendaOverview(data);
  } catch {
    // offline
  }
}

async function postAgendaAction(endpoint: string, body: Record<string, unknown>): Promise<void> {
  try {
    const res = await fetch(`${endpoint}?persona=${activePersona}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) return;
    const data = (await res.json()) as { overview?: AgendaOverview };
    if (data.overview) {
      applyAgendaOverview(data.overview);
    } else {
      await fetchAgendaOverview();
    }
  } catch {
    // noop
  }
}

interface DampedSpring {
  set(target: number): void;
  teleport(target: number): void;
}

function createDampedSpring(opts: {
  from: number;
  k?: number;
  d?: number;
  onUpdate: (val: number) => void;
}): DampedSpring {
  const reduceMotion = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const s = {
    x: opts.from,
    v: 0,
    target: opts.from,
    k: opts.k || 190,
    d: opts.d || 19,
    raf: 0,
    onUpdate: opts.onUpdate,
  };
  function tick(): void {
    const a = -s.k * (s.x - s.target) - s.d * s.v;
    s.v += a / 60;
    s.x += s.v / 60;
    s.onUpdate(s.x);
    if (Math.abs(s.v) > 0.02 || Math.abs(s.x - s.target) > 0.02) {
      s.raf = requestAnimationFrame(tick);
    } else {
      s.x = s.target;
      s.v = 0;
      s.onUpdate(s.x);
      s.raf = 0;
    }
  }
  return {
    set(target: number): void {
      s.target = target;
      if (reduceMotion) {
        s.x = target;
        s.v = 0;
        s.onUpdate(target);
        return;
      }
      if (!s.raf) s.raf = requestAnimationFrame(tick);
    },
    teleport(target: number): void {
      s.x = target;
      s.target = target;
      s.v = 0;
      if (s.raf) {
        cancelAnimationFrame(s.raf);
        s.raf = 0;
      }
      s.onUpdate(target);
    },
  };
}

let springTabsCurW = 0;
let springTabsLastX = 0;
const springTabs = createDampedSpring({
  from: 0,
  k: 190,
  d: 19,
  onUpdate: (x: number) => {
    const v = x - springTabsLastX;
    springTabsLastX = x;
    const stretch = Math.min(26, Math.abs(v) * 1.5);
    if (agendaTabPillEl) {
      agendaTabPillEl.style.transform = `translateX(${Math.min(x, x - (v < 0 ? stretch : 0))}px)`;
      agendaTabPillEl.style.width = `${springTabsCurW + stretch}px`;
    }
  },
});

function updateAgendaTabPill(tabBtn?: HTMLButtonElement | null, instant = false): void {
  if (!agendaTabPillEl || !agendaTabsEl) return;
  const btn =
    tabBtn ||
    agendaTabsEl.querySelector<HTMLButtonElement>(`.agenda-tab-btn[data-agenda-tab="${activeAgendaTab}"]`);
  if (!btn) return;
  // Gaveta fechada/escondida mede 0: o auto-ajuste reposiciona quando a faixa ganhar tamanho.
  if (!btn.offsetWidth) return;
  springTabsCurW = btn.offsetWidth;
  agendaTabPillEl.style.width = `${springTabsCurW}px`;
  const targetX = btn.offsetLeft;
  if (instant) {
    springTabs.teleport(targetX);
    springTabsLastX = targetX;
    agendaTabPillEl.style.transform = `translateX(${targetX}px)`;
  } else {
    springTabs.set(targetX);
  }
}

function setAgendaTab(tab: "calendar" | "tasks" | "lists", instant = false): void {
  activeAgendaTab = tab;
  let activeBtn: HTMLButtonElement | null = null;
  agendaTabsEl?.querySelectorAll<HTMLButtonElement>(".agenda-tab-btn").forEach((btn) => {
    const isActive = btn.dataset.agendaTab === tab;
    btn.classList.toggle("is-active", isActive);
    btn.setAttribute("aria-pressed", String(isActive));
    btn.setAttribute("aria-selected", String(isActive));
    if (isActive) activeBtn = btn;
  });
  agendaPaneCalendarEl?.classList.toggle("is-hidden", tab !== "calendar");
  agendaPaneTasksEl?.classList.toggle("is-hidden", tab !== "tasks");
  agendaPaneListsEl?.classList.toggle("is-hidden", tab !== "lists");
  if (activeBtn) updateAgendaTabPill(activeBtn, instant);
}

function renderAgendaCalendar(): void {
  if (!agendaCalGridEl || !agendaCalMonthLabelEl) return;
  const monthNames = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
  ];
  agendaCalMonthLabelEl.textContent = `${monthNames[agendaViewMonth]} ${agendaViewYear}`;
  agendaCalClearFilterEl?.classList.toggle("is-hidden", !agendaSelectedDateFilter);

  const firstWeekday = new Date(agendaViewYear, agendaViewMonth, 1).getDay();
  const daysInMonth = new Date(agendaViewYear, agendaViewMonth + 1, 0).getDate();
  const datesWithReminders = new Set(
    agendaData.reminders.filter((r) => !r.completed).map((r) => r.date)
  );

  agendaCalGridEl.innerHTML = "";
  for (let i = 0; i < firstWeekday; i += 1) {
    const empty = document.createElement("div");
    agendaCalGridEl.appendChild(empty);
  }
  for (let d = 1; d <= daysInMonth; d += 1) {
    const mm = String(agendaViewMonth + 1).padStart(2, "0");
    const dd = String(d).padStart(2, "0");
    const iso = `${agendaViewYear}-${mm}-${dd}`;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "agenda-cal-day";
    if (iso === agendaData.today) btn.classList.add("is-today");
    if (iso === agendaSelectedDateFilter) btn.classList.add("is-selected");
    btn.innerHTML = `<span>${d}</span>${datesWithReminders.has(iso) ? '<span class="agenda-cal-dot"></span>' : ""}`;
    btn.addEventListener("click", () => {
      agendaSelectedDateFilter = agendaSelectedDateFilter === iso ? "" : iso;
      if (agendaRemDateEl && agendaSelectedDateFilter) {
        agendaRemDateEl.value = agendaSelectedDateFilter;
      }
      renderAgendaCalendar();
      renderAgendaReminders();
    });
    agendaCalGridEl.appendChild(btn);
  }
}

function renderAgendaReminders(): void {
  if (!agendaRemindersListEl) return;
  const items = agendaSelectedDateFilter
    ? agendaData.reminders.filter((r) => r.date === agendaSelectedDateFilter)
    : agendaData.reminders;
  if (!items.length) {
    agendaRemindersListEl.innerHTML = `<div class="diary-empty">Nenhum agendamento${agendaSelectedDateFilter ? " para este dia" : ""}. Peça ao ${personaName(activePersona)} ou agende acima!</div>`;
    return;
  }
  agendaRemindersListEl.innerHTML = "";
  items.forEach((rem) => {
    const card = document.createElement("div");
    card.className = `agenda-item-card${rem.completed ? " is-done" : ""}`;
    const rawDate = String(rem.date || "");
    const dateBr = /^\d{4}-\d{2}-\d{2}$/.test(rawDate)
      ? `${rawDate.slice(8, 10)}/${rawDate.slice(5, 7)}/${rawDate.slice(0, 4)}`
      : rawDate;
    card.innerHTML = `
      <div class="agenda-item-top">
        <span class="agenda-theme-pill">${escapeDiaryText(rem.theme || "Geral")}</span>
        <div class="agenda-card-date-badge" title="Data e horário agendados">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10"></circle>
            <polyline points="12 6 12 12 16 14"></polyline>
          </svg>
          <span class="agenda-card-date">${escapeDiaryText(dateBr)}</span>
          <span class="agenda-card-date-time">às ${escapeDiaryText(rem.time)}</span>
        </div>
      </div>
      <label class="agenda-drawn-check" title="${rem.completed ? "Reabrir lembrete" : "Concluir lembrete"}">
        <input type="checkbox" ${rem.completed ? "checked" : ""} data-act="toggle-check" />
        <span class="agenda-check-box" aria-hidden="true">
          <svg viewBox="0 0 16 16"><path d="M2.5 8.5 L6.5 12.5 L13.5 4"/></svg>
        </span>
        <span class="agenda-item-title">${escapeDiaryText(rem.title)}</span>
      </label>
      ${rem.notes ? `<div class="agenda-item-notes">${escapeDiaryText(rem.notes)}</div>` : ""}
      <div class="agenda-item-actions">
        ${
          rem.completed
            ? `<button type="button" class="agenda-mini-btn is-reopen" data-act="toggle">
                 <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
                 Reabrir
               </button>`
            : `<button type="button" class="agenda-mini-btn is-success agenda-btn-complete" data-act="toggle">
                 <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                 Concluir
               </button>`
        }
        <button type="button" class="agenda-mini-btn is-danger agenda-btn-delete" data-act="delete">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          Excluir
        </button>
      </div>
    `;
    card.querySelectorAll('[data-act="toggle"], [data-act="toggle-check"]').forEach((el) => {
      el.addEventListener("click", (e) => {
        if ((e.target as HTMLElement).tagName === "INPUT") {
          // input toggles naturally
        }
        void postAgendaAction("/api/agenda/reminder", { action: "toggle", id: rem.id });
      });
    });
    card.querySelector('[data-act="delete"]')?.addEventListener("click", () => {
      void postAgendaAction("/api/agenda/reminder", { action: "delete", id: rem.id });
    });
    agendaRemindersListEl.appendChild(card);
  });
}

function renderAgendaTasks(): void {
  if (!agendaTasksListEl) return;
  if (!agendaData.tasks.length) {
    agendaTasksListEl.innerHTML = `<div class="diary-empty">Nenhuma tarefa registrada ainda.</div>`;
    return;
  }
  agendaTasksListEl.innerHTML = "";
  agendaData.tasks.forEach((tsk) => {
    const card = document.createElement("div");
    card.className = `agenda-item-card${tsk.completed ? " is-done" : ""}`;
    const prioClass = `agenda-prio-${tsk.priority || "media"}`;
    const rawDue = String(tsk.due_date || "");
    const dueBr = /^\d{4}-\d{2}-\d{2}$/.test(rawDue)
      ? `${rawDue.slice(8, 10)}/${rawDue.slice(5, 7)}/${rawDue.slice(0, 4)}`
      : rawDue;
    card.innerHTML = `
      <div class="agenda-item-top">
        <span class="agenda-theme-pill ${prioClass}">${escapeDiaryText(tsk.priority || "media")}</span>
        <div class="agenda-card-date-badge" title="Prazo da tarefa">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
            <line x1="16" y1="2" x2="16" y2="6"></line>
            <line x1="8" y1="2" x2="8" y2="6"></line>
            <line x1="3" y1="10" x2="21" y2="10"></line>
          </svg>
          <span>${dueBr ? `Prazo: ${escapeDiaryText(dueBr)}` : "Sem prazo"}</span>
        </div>
      </div>
      <label class="agenda-drawn-check" title="${tsk.completed ? "Reabrir tarefa" : "Concluir tarefa"}">
        <input type="checkbox" ${tsk.completed ? "checked" : ""} data-act="toggle-check" />
        <span class="agenda-check-box" aria-hidden="true">
          <svg viewBox="0 0 16 16"><path d="M2.5 8.5 L6.5 12.5 L13.5 4"/></svg>
        </span>
        <span class="agenda-item-title">${escapeDiaryText(tsk.title)}</span>
      </label>
      <div class="agenda-item-actions">
        ${
          tsk.completed
            ? `<button type="button" class="agenda-mini-btn is-reopen" data-act="toggle">
                 <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
                 Reabrir
               </button>`
            : `<button type="button" class="agenda-mini-btn is-success agenda-btn-complete" data-act="toggle">
                 <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                 Concluir
               </button>`
        }
        <button type="button" class="agenda-mini-btn is-danger agenda-btn-delete" data-act="delete">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
          Excluir
        </button>
      </div>
    `;
    card.querySelectorAll('[data-act="toggle"], [data-act="toggle-check"]').forEach((el) => {
      el.addEventListener("click", () => {
        void postAgendaAction("/api/agenda/task", { action: "toggle", id: tsk.id });
      });
    });
    card.querySelector('[data-act="delete"]')?.addEventListener("click", () => {
      void postAgendaAction("/api/agenda/task", { action: "delete", id: tsk.id });
    });
    agendaTasksListEl.appendChild(card);
  });
}

function renderAgendaLists(): void {
  if (!agendaListsContainerEl) return;
  if (!agendaData.lists.length) {
    agendaListsContainerEl.innerHTML = `<div class="diary-empty">Nenhuma lista criada. Peça ao ${personaName(activePersona)} para preparar uma lista com você!</div>`;
    return;
  }
  agendaListsContainerEl.innerHTML = "";
  agendaData.lists.forEach((lst) => {
    const card = document.createElement("div");
    const itemsArr = lst.items || [];
    const totalCount = itemsArr.length;
    const doneCount = itemsArr.filter((i) => i.checked).length;
    const pct = totalCount > 0 ? Math.round((doneCount / totalCount) * 100) : 0;
    const isComplete = totalCount > 0 && doneCount === totalCount;
    card.className = `agenda-list-card${isComplete ? " is-complete" : ""}`;
    card.innerHTML = `
      <div class="agenda-item-top">
        <div class="agenda-list-title-wrap">
          <span class="agenda-list-dot" aria-hidden="true"></span>
          <strong class="agenda-list-title">${escapeDiaryText(lst.name)}</strong>
        </div>
        <div class="agenda-item-actions">
          <span class="agenda-list-counter${isComplete ? " is-complete" : ""}">${doneCount}/${totalCount}</span>
          <div class="agenda-list-toggle-wrap" title="Concluir toda a lista com efeito elástico Liquid Toggle">
            <span class="agenda-list-toggle-label">${isComplete ? "Concluída" : "Concluir"}</span>
            <button class="liquid-toggle" type="button" role="switch" aria-checked="${isComplete ? "true" : "false"}" data-act="toggle-all-list">
              <span class="knob"></span>
            </button>
          </div>
          <button type="button" class="agenda-mini-btn is-danger agenda-btn-delete" data-act="delete-list">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
            Excluir
          </button>
        </div>
      </div>
      <div class="agenda-list-progress" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
        <div class="agenda-list-progress-fill" style="width:${pct}%"></div>
      </div>
      <div class="agenda-list-items"></div>
      <form class="agenda-list-add-inline">
        <input type="text" placeholder="Adicionar item nesta lista..." required />
        <button type="submit" class="agenda-list-add-btn" title="Adicionar item">+</button>
      </form>
    `;

    const toggleAllBtn = card.querySelector('[data-act="toggle-all-list"]') as HTMLButtonElement | null;
    toggleAllBtn?.addEventListener("click", () => {
      const willBeOn = toggleAllBtn.getAttribute("aria-checked") !== "true";
      toggleAllBtn.style.setProperty("--from", willBeOn ? "0px" : "24px");
      toggleAllBtn.style.setProperty("--mid", willBeOn ? "10px" : "14px");
      toggleAllBtn.style.setProperty("--to", willBeOn ? "24px" : "0px");
      toggleAllBtn.setAttribute("aria-checked", String(willBeOn));
      toggleAllBtn.classList.remove("squish");
      void toggleAllBtn.offsetWidth;
      toggleAllBtn.classList.add("squish");
      void postAgendaAction("/api/agenda/list", {
        action: "toggle_all",
        list_id: lst.id,
        checked: willBeOn,
      });
    });

    const itemsHost = card.querySelector(".agenda-list-items") as HTMLDivElement;
    (lst.items || []).forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = `agenda-list-item-row${it.checked ? " is-checked" : ""}`;
      row.innerHTML = `
        <label class="agenda-drawn-check">
          <input type="checkbox" ${it.checked ? "checked" : ""} />
          <span class="agenda-check-box" aria-hidden="true">
            <svg viewBox="0 0 16 16"><path d="M2.5 8.5 L6.5 12.5 L13.5 4"/></svg>
          </span>
          <span class="agenda-list-item-text">${escapeDiaryText(it.text)}</span>
        </label>
        <button type="button" class="agenda-mini-btn is-danger" title="Remover item">&times;</button>
      `;
      row.querySelector("input")?.addEventListener("change", () => {
        void postAgendaAction("/api/agenda/list", {
          action: "toggle_item",
          list_id: lst.id,
          item_index: idx,
        });
      });
      row.querySelector("button")?.addEventListener("click", () => {
        void postAgendaAction("/api/agenda/list", {
          action: "remove_item",
          list_id: lst.id,
          item_index: idx,
        });
      });
      itemsHost.appendChild(row);
    });
    card.querySelector('[data-act="delete-list"]')?.addEventListener("click", () => {
      void postAgendaAction("/api/agenda/list", { action: "delete_list", list_id: lst.id });
    });
    const inlineForm = card.querySelector(".agenda-list-add-inline") as HTMLFormElement;
    const inlineInput = inlineForm.querySelector("input") as HTMLInputElement;
    inlineForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const val = inlineInput.value.trim();
      if (!val) return;
      inlineInput.value = "";
      void postAgendaAction("/api/agenda/list", {
        action: "add_items",
        list_id: lst.id,
        item_text: val,
      });
    });
    agendaListsContainerEl.appendChild(card);
  });
}

function renderAgendaAll(): void {
  renderAgendaCalendar();
  renderAgendaReminders();
  renderAgendaTasks();
  renderAgendaLists();
}

function openAgendaDrawer(tab?: "calendar" | "tasks" | "lists"): void {
  if (!agendaDrawerEl) return;
  playSound("hud", 0.3);
  setAgendaTab(tab || activeAgendaTab, true);
  if (agendaRemDateEl && !agendaRemDateEl.value) {
    agendaRemDateEl.value = agendaData.today || new Date().toISOString().slice(0, 10);
  }
  agendaDrawerEl.classList.remove("is-closed");
  agendaDrawerEl.setAttribute("aria-hidden", "false");
  requestAnimationFrame(() => updateAgendaTabPill(null, true));
  void fetchAgendaOverview();
  void refreshDiaryBadgeSilently();
}

function closeAgendaDrawer(): void {
  if (!agendaDrawerEl) return;
  agendaDrawerEl.classList.add("is-closed");
  agendaDrawerEl.setAttribute("aria-hidden", "true");
}

function toggleAgendaDrawer(): void {
  if (agendaDrawerEl?.classList.contains("is-closed")) {
    openAgendaDrawer();
  } else {
    closeAgendaDrawer();
  }
}

function showAgendaReminderToast(
  rem: AgendaReminder & { minutes_until?: number },
  mode: "due" | "upcoming" = "due"
): void {
  if (!hudAgendaContainerEl || !rem) return;
  playAgendaNotificationChime(mode);
  const isUpcoming = mode === "upcoming";
  const mins = Number(rem.minutes_until || 15);
  const badgeText = isUpcoming ? `EM ~${mins} MIN • ${escapeDiaryText(rem.time || "")}` : escapeDiaryText(rem.time || "Agora");
  const titlePrefix = isUpcoming ? "⏰" : "🔔";
  const subtitle = isUpcoming ? "Compromisso se aproximando" : "Lembrete no horário";
  const toast = document.createElement("div");
  toast.className = `hud-agenda-toast ${isUpcoming ? "hud-agenda-toast--upcoming" : "hud-agenda-toast--due"}`;
  toast.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
      <span class="agenda-theme-pill">${escapeDiaryText(rem.theme || "Lembrete")}</span>
      <span class="agenda-toast-time">${badgeText}</span>
    </div>
    <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.6px;opacity:0.78;margin-bottom:2px;">${subtitle}</div>
    <div style="font-size:14px;font-weight:700;margin-bottom:4px;">${titlePrefix} ${escapeDiaryText(rem.title || "Lembrete da Agenda")}</div>
    ${rem.notes ? `<div style="font-size:12px;color:#cbd5e1;margin-bottom:8px;">${escapeDiaryText(rem.notes)}</div>` : ""}
    <div style="display:flex;gap:8px;margin-top:6px;">
      <button type="button" class="agenda-mini-btn" data-act="open">Ver Agenda</button>
      <button type="button" class="agenda-mini-btn" data-act="done">Concluir</button>
      <button type="button" class="agenda-mini-btn" data-act="dismiss">Fechar</button>
    </div>
  `;
  toast.querySelector('[data-act="open"]')?.addEventListener("click", () => {
    openAgendaDrawer("calendar");
    toast.remove();
  });
  toast.querySelector('[data-act="done"]')?.addEventListener("click", () => {
    void postAgendaAction("/api/agenda/reminder", { action: "toggle", id: rem.id, completed: true });
    toast.remove();
  });
  toast.querySelector('[data-act="dismiss"]')?.addEventListener("click", () => toast.remove());
  hudAgendaContainerEl.appendChild(toast);
  setTimeout(() => {
    if (toast.isConnected) toast.remove();
  }, 24000);
}

function handleAgendaAndMuteWsEvent(data: Record<string, unknown>): boolean {
  const evtType = String(data.type || "");
  if (evtType === "agenda_updated" || evtType === "agenda_hud") {
    void fetchAgendaOverview();
  void refreshDiaryBadgeSilently();
    return true;
  }
  if (evtType === "agenda_drawer_toggle") {
    const shouldOpen = Boolean(data.open);
    const tab = String(data.tab || "calendar") as "calendar" | "tasks" | "lists";
    if (shouldOpen) openAgendaDrawer(tab);
    else closeAgendaDrawer();
    return true;
  }
  if (evtType === "agenda_reminder_upcoming" && data.reminder) {
    showAgendaReminderToast(data.reminder as AgendaReminder & { minutes_until?: number }, "upcoming");
    void fetchAgendaOverview();
  void refreshDiaryBadgeSilently();
    return true;
  }
  if (evtType === "agenda_reminder_due" && data.reminder) {
    showAgendaReminderToast(data.reminder as AgendaReminder, "due");
    void fetchAgendaOverview();
  void refreshDiaryBadgeSilently();
    return true;
  }
  if (evtType === "mute_control") {
    const muted = Boolean(data.muted);
    setMuted(muted);
    const note = muted
      ? "Microfone silenciado — clique em Desmutar quando quiser falar"
      : "Microfone reativado";
    errorEl.classList.add("is-info");
    errorEl.textContent = note;
    errorEl.style.opacity = "1";
    if (errorTimer) clearTimeout(errorTimer);
    errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 4000);
    return true;
  }
  return false;
}

(window as unknown as {
  openAgendaDrawer: typeof openAgendaDrawer;
  closeAgendaDrawer: typeof closeAgendaDrawer;
  toggleAgendaDrawer: typeof toggleAgendaDrawer;
}).openAgendaDrawer = openAgendaDrawer;
(window as unknown as { closeAgendaDrawer: typeof closeAgendaDrawer }).closeAgendaDrawer = closeAgendaDrawer;
(window as unknown as { toggleAgendaDrawer: typeof toggleAgendaDrawer }).toggleAgendaDrawer = toggleAgendaDrawer;

// ── Holographic Cyber Music Player Engine ──────────────────────────────────
interface MusicTrack {
  filename: string;
  title: string;
  artist: string;
  size_mb?: number;
  path?: string;
  source_folder?: string;
}

interface MusicHudData {
  type?: "music_hud";
  action?:
    | "play"
    | "pause"
    | "resume"
    | "stop"
    | "volume"
    | "open_browser"
    | "library_updated"
    | "hide_hud"
    | "show_hud";
  track?: MusicTrack;
  tracks?: MusicTrack[];
  query?: string;
  folder?: string;
  total?: number;
  url?: string;
  volume?: number;
  percent?: number;
  liked?: boolean;
  title?: string;
  artist?: string;
  uri?: string;
}

let currentMusicTrack: MusicTrack | null = null;
let isMusicPlaying = false;
let userMusicVolume = 0.85;
let isAudioDucked = false;
let isEloSpeakingDucked = false;
let isUserSpeakingDucked = false;
let userSpeechDuckingTimer: ReturnType<typeof setTimeout> | null = null;
let duckFadeRaf: number | null = null;

function setMusicUserVolume(vol: number): void {
  userMusicVolume = Math.max(0, Math.min(1, vol));
  const volSlider = document.getElementById("hud-music-vol-slider") as HTMLInputElement | null;
  if (volSlider) {
    volSlider.value = String(userMusicVolume);
  }
  const volValEl = document.getElementById("hud-music-vol-val");
  if (volValEl) {
    volValEl.textContent = `${Math.round(userMusicVolume * 100)}%`;
  }
  const volGroup = document.getElementById("hud-music-vol-group");
  if (volGroup) {
    volGroup.setAttribute("title", `Volume da Música (${Math.round(userMusicVolume * 100)}%)`);
  }
  if (musicAudioEl) {
    musicAudioEl.volume = isAudioDucked ? userMusicVolume * 0.18 : userMusicVolume;
  }
}

function triggerUserSpeechDucking(): void {
  if (!isMusicPlaying || !musicAudioEl) return;
  isUserSpeakingDucked = true;
  updateMusicDucking();

  if (userSpeechDuckingTimer) {
    clearTimeout(userSpeechDuckingTimer);
  }
  userSpeechDuckingTimer = setTimeout(() => {
    isUserSpeakingDucked = false;
    userSpeechDuckingTimer = null;
    updateMusicDucking();
  }, 1800);
}

function updateMusicDucking(): void {
  const shouldDuck = isEloSpeakingDucked || isUserSpeakingDucked;
  duckMusic(shouldDuck);
}

function formatMusicTime(seconds: number): string {
  if (isNaN(seconds) || seconds < 0) return "00:00";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function duckMusic(duck: boolean): void {
  if (!musicAudioEl || !currentMusicTrack || !isMusicPlaying) return;

  const duckBadge = document.getElementById("hud-music-duck-badge");
  if (duckBadge) {
    if (duck) {
      if (isUserSpeakingDucked) {
        duckBadge.textContent = "🎙️ Ouvindo você (Ducking 20%)";
      } else if (isEloSpeakingDucked) {
        duckBadge.textContent = "🔊 ULTRON Falando (Ducking 20%)";
      } else {
        duckBadge.textContent = "🎙️ Voz Prioritária (Ducking 20%)";
      }
      duckBadge.classList.add("is-active");
    } else {
      duckBadge.classList.remove("is-active");
    }
  }

  if (isAudioDucked === duck) return;
  isAudioDucked = duck;

  const targetVol = duck ? userMusicVolume * 0.20 : userMusicVolume;
  const startVol = musicAudioEl.volume;
  const startTime = performance.now();
  const duration = duck ? 120 : 380;

  if (duckFadeRaf) {
    cancelAnimationFrame(duckFadeRaf);
    duckFadeRaf = null;
  }

  const step = (now: number) => {
    const elapsed = now - startTime;
    const progress = Math.min(1, elapsed / duration);
    const ease = progress < 0.5 ? 2 * progress * progress : -1 + (4 - 2 * progress) * progress;
    if (musicAudioEl) {
      musicAudioEl.volume = Math.max(0, Math.min(1, startVol + (targetVol - startVol) * ease));
    }
    if (progress < 1) {
      duckFadeRaf = requestAnimationFrame(step);
    } else {
      if (musicAudioEl) musicAudioEl.volume = targetVol;
      duckFadeRaf = null;
    }
  };
  duckFadeRaf = requestAnimationFrame(step);
}

function renderMusicHud(): void {
  if (!hudMusicContainer || !currentMusicTrack) return;

  const container = hudMusicContainer;
  container.style.display = "";
  const prevExitTimer = Number(container.dataset.exitTimer || "0");
  if (prevExitTimer) {
    clearTimeout(prevExitTimer);
    delete container.dataset.exitTimer;
  }

  const applySavedPosition = () => {
    const savedLeft = container.dataset.dragLeft;
    const savedTop = container.dataset.dragTop;
    if (savedLeft === undefined || savedTop === undefined) return;
    const rawL = parseFloat(savedLeft);
    const rawT = parseFloat(savedTop);
    if (!Number.isFinite(rawL) || !Number.isFinite(rawT)) return;
    const rect = container.getBoundingClientRect();
    const w = rect.width || 408;
    const h = rect.height || 240;
    const maxL = Math.max(8, (window.innerWidth || 1280) - w - 8);
    const maxT = Math.max(8, (window.innerHeight || 720) - h - 8);
    const clampedL = Math.round(Math.min(maxL, Math.max(8, rawL)));
    const clampedT = Math.round(Math.min(maxT, Math.max(8, rawT)));
    container.style.left = `${clampedL}px`;
    container.style.top = `${clampedT}px`;
    container.style.right = "auto";
    container.style.bottom = "auto";
  };

  const resetPosition = () => {
    delete container.dataset.dragLeft;
    delete container.dataset.dragTop;
    container.style.left = "";
    container.style.top = "";
    container.style.right = "";
    container.style.bottom = "";
    container.style.transform = "";
  };

  const attachDragBehavior = () => {
    applySavedPosition();
    const cardEl = container.querySelector<HTMLElement>("#hud-music-card");
    const headerEl = container.querySelector<HTMLElement>(".hud-music-header");
    if (!cardEl) return;

    headerEl?.addEventListener("dblclick", (ev) => {
      const t = ev.target as HTMLElement | null;
      if (t?.closest("button")) return;
      resetPosition();
    });

    cardEl.addEventListener("pointerdown", (ev: PointerEvent) => {
      if (ev.button !== undefined && ev.button !== 0) return;
      const targetEl = ev.target as HTMLElement | null;
      if (targetEl?.closest("button, input, select, textarea, a, label, .hud-music-track-list, .hud-music-track-item")) {
        return;
      }

      const rect = container.getBoundingClientRect();
      const width = rect.width || 408;
      const height = rect.height || 240;
      const maxL = Math.max(8, (window.innerWidth || 1280) - width - 8);
      const maxT = Math.max(8, (window.innerHeight || 720) - height - 8);
      const startX = ev.clientX;
      const startY = ev.clientY;
      const origLeft = rect.left;
      const origTop = rect.top;
      let moved = false;
      let lastLeft = origLeft;
      let lastTop = origTop;

      const onMove = (moveEv: PointerEvent) => {
        const rawDx = moveEv.clientX - startX;
        const rawDy = moveEv.clientY - startY;
        if (!moved && Math.hypot(rawDx, rawDy) < 3) return;
        moved = true;
        container.classList.add("is-dragging");
        lastLeft = Math.min(maxL, Math.max(8, origLeft + rawDx));
        lastTop = Math.min(maxT, Math.max(8, origTop + rawDy));
        const dx = lastLeft - origLeft;
        const dy = lastTop - origTop;
        container.style.transform = `translate3d(${Math.round(dx)}px, ${Math.round(dy)}px, 0)`;
      };

      const finishDrag = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", finishDrag);
        window.removeEventListener("pointercancel", finishDrag);
        container.classList.remove("is-dragging");
        container.style.transform = "";
        if (moved) {
          const finalL = Math.round(lastLeft);
          const finalT = Math.round(lastTop);
          container.dataset.dragLeft = String(finalL);
          container.dataset.dragTop = String(finalT);
          container.style.left = `${finalL}px`;
          container.style.top = `${finalT}px`;
          container.style.right = "auto";
          container.style.bottom = "auto";
        }
      };

      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", finishDrag);
      window.addEventListener("pointercancel", finishDrag);
    });

    if (!(container as unknown as { __musicResizeBound?: boolean }).__musicResizeBound) {
      (container as unknown as { __musicResizeBound?: boolean }).__musicResizeBound = true;
      window.addEventListener("resize", applySavedPosition);
    }
  };

  (container as unknown as { __attachMusicDrag?: () => void }).__attachMusicDrag = attachDragBehavior;

  const coreBadgeHtml = `<span class="hud-music-badge-core">⚡ ULTRON AUDIO CORE</span>`;

  hudMusicContainer.innerHTML = `
    <div class="hud-music-card ${isMusicPlaying ? "is-playing" : ""}" id="hud-music-card">
      <div class="hud-music-header" title="Arraste para mover pela tela • Duplo clique restaura posição">
        <div class="hud-music-tag-group">
          <span class="hud-music-grip" aria-hidden="true">⋮⋮</span>
          ${coreBadgeHtml}
        </div>
        <button type="button" class="hud-music-close-btn" id="hud-music-close-btn" title="Fechar Player">✕</button>
      </div>

      <div class="hud-music-main">
        <div class="hud-music-vinyl-wrapper">
          <div class="hud-music-vinyl ${isMusicPlaying ? "is-playing" : ""}" id="hud-music-vinyl">
            <div class="hud-music-vinyl-grooves"></div>
            <div class="hud-music-vinyl-grooves-inner"></div>
            <div class="hud-music-vinyl-center">
              <div class="hud-music-vinyl-hole"></div>
            </div>
          </div>
        </div>

        <div class="hud-music-info">
          <div class="hud-music-title"></div>
          <div class="hud-music-artist"></div>
          <div class="hud-music-eq">
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
            <span class="hud-music-eq-bar"></span>
          </div>
          <span class="hud-music-duck-badge ${isAudioDucked ? "is-active" : ""}" id="hud-music-duck-badge">🎙️ Voz Prioritária (Ducking 20%)</span>
        </div>
      </div>

      <div class="hud-music-progress-row">
        <span class="hud-music-time" id="hud-music-cur-time">00:00</span>
        <input type="range" class="hud-music-slider" id="hud-music-progress-slider" min="0" max="100" value="0" step="0.1" />
        <span class="hud-music-time" id="hud-music-dur-time">00:00</span>
      </div>

      <div class="hud-music-controls">
        <div class="hud-music-controls-row">
          <div class="hud-music-btn-group">
            <button type="button" class="hud-music-btn hud-music-btn-nav" id="hud-music-prev-btn" title="Música Anterior (Retroceder)">
              ⏮
            </button>
            <button type="button" class="hud-music-btn hud-music-btn-primary" id="hud-music-play-pause-btn">
              ${isMusicPlaying ? "⏸ Pausar" : "▶ Play"}
            </button>
            <button type="button" class="hud-music-btn hud-music-btn-nav" id="hud-music-next-btn" title="Próxima Música (Pular)">
              ⏭
            </button>
            <button type="button" class="hud-music-btn hud-music-btn-nav" id="hud-music-repeat-btn" title="Repetir Esta Música">
              🔁
            </button>
            <button type="button" class="hud-music-btn" id="hud-music-stop-btn" title="Parar Música">
              ⏹
            </button>
            <button type="button" class="hud-music-btn" id="hud-music-folder-btn" title="Abrir Pasta de Músicas no Windows Explorer">
              📁
            </button>
            <button type="button" class="hud-music-btn" id="hud-music-browser-btn" title="Buscador de Músicas e Seletor de Pasta">
              🎵
            </button>
          </div>
        </div>

        <div class="hud-music-vol-quadrant">
          <div class="hud-music-vol-group" id="hud-music-vol-group" title="Volume da Música (${Math.round(userMusicVolume * 100)}%)">
            <span class="hud-music-vol-icon">🔊</span>
            <span class="hud-music-vol-label">Volume</span>
            <input type="range" class="hud-music-vol-slider" id="hud-music-vol-slider" min="0" max="1" step="0.01" value="${userMusicVolume}" />
            <span class="hud-music-vol-val" id="hud-music-vol-val">${Math.round(userMusicVolume * 100)}%</span>
          </div>
          <span class="hud-music-dsp-tag">⚡ DSP STEREO</span>
        </div>
      </div>
    </div>
  `;

  for (const [selector, value] of [
    [".hud-music-title", currentMusicTrack.title],
    [".hud-music-artist", currentMusicTrack.artist],
  ]) {
    const node = hudMusicContainer.querySelector<HTMLElement>(selector);
    if (node) {
      node.textContent = value;
      node.title = value;
    }
  }

  const closeBtn = document.getElementById("hud-music-close-btn");
  closeBtn?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    stopMusic();
  });

  const prevBtn = document.getElementById("hud-music-prev-btn");
  prevBtn?.addEventListener("click", () => {
    void skipToPreviousTrack();
  });

  const nextBtn = document.getElementById("hud-music-next-btn");
  nextBtn?.addEventListener("click", () => {
    void skipToNextTrack();
  });

  const repeatBtn = document.getElementById("hud-music-repeat-btn");
  repeatBtn?.addEventListener("click", () => {
    repeatCurrentTrack();
  });

  const playPauseBtn = document.getElementById("hud-music-play-pause-btn");
  playPauseBtn?.addEventListener("click", () => {
    if (isMusicPlaying) {
      pauseMusic();
    } else {
      resumeMusic();
    }
  });

  const stopBtn = document.getElementById("hud-music-stop-btn");
  stopBtn?.addEventListener("click", () => {
    stopMusic();
  });

  const folderBtn = document.getElementById("hud-music-folder-btn");
  folderBtn?.addEventListener("click", async () => {
    try {
      await fetch("/api/music/open-folder", { method: "POST" });
    } catch {}
  });

  const browserBtn = document.getElementById("hud-music-browser-btn");
  browserBtn?.addEventListener("click", () => {
    (window as unknown as { openMusicBrowserHud?: () => void }).openMusicBrowserHud?.();
  });

  const progressSlider = document.getElementById("hud-music-progress-slider") as HTMLInputElement | null;
  progressSlider?.addEventListener("input", () => {
    if (musicAudioEl && musicAudioEl.duration) {
      const pct = parseFloat(progressSlider.value);
      musicAudioEl.currentTime = (pct / 100) * musicAudioEl.duration;
    }
  });

  const volSlider = document.getElementById("hud-music-vol-slider") as HTMLInputElement | null;
  volSlider?.addEventListener("input", () => {
    if (volSlider) {
      setMusicUserVolume(parseFloat(volSlider.value));
    }
  });

  attachDragBehavior();
}

let _musicClientIdCache: string | null = null;
function getMusicClientId(): string {
  if (_musicClientIdCache) return _musicClientIdCache;
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    _musicClientIdCache = crypto.randomUUID();
  } else {
    _musicClientIdCache = `tab-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
  }
  return _musicClientIdCache;
}

function syncMusicStateToBackend(
  playing: boolean,
  track: MusicTrack | null,
  opts?: { explicit?: boolean; fromUnload?: boolean; keepalive?: boolean }
): void {
  if (typeof fetch !== "function") return;
  try {
    void fetch("/api/music/state", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      keepalive: Boolean(opts?.keepalive),
      body: JSON.stringify({
        playing,
        client_id: typeof getMusicClientId === "function" ? getMusicClientId() : "",
        explicit: Boolean(opts?.explicit),
        from_unload: Boolean(opts?.fromUnload),
        track: track
          ? {
              filename: track.filename,
              title: track.title,
              artist: track.artist,
              path: track.path || "",
              source_folder: track.source_folder || "",
            }
          : null,
      }),
    }).catch(() => {});
  } catch {
    // ignore network errors during teardown
  }
}

function playMusicTrack(track: MusicTrack, streamUrl?: string): void {
  currentMusicTrack = track;
  if (!musicAudioEl) return;

  if (hudMusicContainer) {
    const prevExitTimer = Number(hudMusicContainer.dataset.exitTimer || "0");
    if (prevExitTimer) {
      clearTimeout(prevExitTimer);
      delete hudMusicContainer.dataset.exitTimer;
    }
  }

  const url = streamUrl || `/api/music/stream?file=${encodeURIComponent(track.filename)}&path=${encodeURIComponent(track.path || "")}`;
  musicAudioEl.src = url;
  musicAudioEl.volume = isAudioDucked ? userMusicVolume * 0.18 : userMusicVolume;
  musicAudioEl.currentTime = 0;
  void musicAudioEl.play().catch(() => {});
  isMusicPlaying = true;
  playSound("hud", 0.4);
  renderMusicHud();
  syncMusicStateToBackend(true, track);
}

function pauseMusic(): void {
  if (!musicAudioEl) return;
  musicAudioEl.pause();
  isMusicPlaying = false;
  syncMusicStateToBackend(false, currentMusicTrack);
  const card = document.getElementById("hud-music-card");
  const vinyl = document.getElementById("hud-music-vinyl");
  const btn = document.getElementById("hud-music-play-pause-btn");
  card?.classList.remove("is-playing");
  vinyl?.classList.remove("is-playing");
  if (btn) btn.innerHTML = "▶ Play";
}

function resumeMusic(): void {
  if (!musicAudioEl) return;
  void musicAudioEl.play().catch(() => {});
  isMusicPlaying = true;
  syncMusicStateToBackend(true, currentMusicTrack);
  const card = document.getElementById("hud-music-card");
  const vinyl = document.getElementById("hud-music-vinyl");
  const btn = document.getElementById("hud-music-play-pause-btn");
  card?.classList.add("is-playing");
  vinyl?.classList.add("is-playing");
  if (btn) btn.innerHTML = "⏸ Pausar";
}

async function skipToNextTrack(): Promise<void> {
  const prevTrackKey = currentMusicTrack ? (currentMusicTrack.path || currentMusicTrack.filename) : "";
  try {
    const res = await fetch("/api/music/next", { method: "POST" });
    if (res.ok) {
      const data = await res.json() as { track?: MusicTrack | null; url?: string };
      if (data.track) {
        const nextKey = data.track.path || data.track.filename;
        const wsAlreadySwitched = Boolean(
          currentMusicTrack &&
          (currentMusicTrack.path || currentMusicTrack.filename) === nextKey &&
          nextKey !== prevTrackKey
        );
        if (!wsAlreadySwitched) {
          playMusicTrack(data.track, data.url);
        }
        return;
      }
      if (data.track === null) {
        stopMusic();
      }
    }
  } catch (err) {
    console.warn("Erro ao avançar faixa:", err);
  }
}

async function skipToPreviousTrack(): Promise<void> {
  const prevTrackKey = currentMusicTrack ? (currentMusicTrack.path || currentMusicTrack.filename) : "";
  try {
    const res = await fetch("/api/music/prev", { method: "POST" });
    if (res.ok) {
      const data = await res.json() as { track?: MusicTrack | null; url?: string };
      if (data.track) {
        const nextKey = data.track.path || data.track.filename;
        const wsAlreadySwitched = Boolean(
          currentMusicTrack &&
          (currentMusicTrack.path || currentMusicTrack.filename) === nextKey &&
          nextKey !== prevTrackKey
        );
        if (!wsAlreadySwitched) {
          playMusicTrack(data.track, data.url);
        }
        return;
      }
      if (data.track === null) {
        stopMusic();
      }
    }
  } catch (err) {
    console.warn("Erro ao retroceder faixa:", err);
  }
}

function repeatCurrentTrack(): void {
  if (!musicAudioEl || !currentMusicTrack) return;
  musicAudioEl.currentTime = 0;
  void musicAudioEl.play().catch(() => {});
  isMusicPlaying = true;
  playSound("hud", 0.35);
  renderMusicHud();
  syncMusicStateToBackend(true, currentMusicTrack);
}

(window as unknown as {
  skipToNextTrack: typeof skipToNextTrack;
  skipToPreviousTrack: typeof skipToPreviousTrack;
  repeatCurrentTrack: typeof repeatCurrentTrack;
}).skipToNextTrack = skipToNextTrack;
(window as unknown as {
  skipToNextTrack: typeof skipToNextTrack;
  skipToPreviousTrack: typeof skipToPreviousTrack;
  repeatCurrentTrack: typeof repeatCurrentTrack;
}).skipToPreviousTrack = skipToPreviousTrack;
(window as unknown as {
  skipToNextTrack: typeof skipToNextTrack;
  skipToPreviousTrack: typeof skipToPreviousTrack;
  repeatCurrentTrack: typeof repeatCurrentTrack;
}).repeatCurrentTrack = repeatCurrentTrack;

function stopMusic(fromUnload = false): void {
  const hadTrackOrAudio = Boolean(
    currentMusicTrack ||
    isMusicPlaying ||
    (musicAudioEl && !musicAudioEl.paused && (musicAudioEl.currentSrc || (typeof musicAudioEl.getAttribute === "function" && musicAudioEl.getAttribute("src"))))
  );
  if (fromUnload && !hadTrackOrAudio) {
    return;
  }
  isMusicPlaying = false;
  currentMusicTrack = null;
  isAudioDucked = false;
  isUserSpeakingDucked = false;
  isEloSpeakingDucked = false;
  if (musicAudioEl) {
    try {
      musicAudioEl.pause();
      musicAudioEl.removeAttribute("src");
      musicAudioEl.load();
    } catch {}
  }
  syncMusicStateToBackend(false, null, {
    explicit: !fromUnload,
    fromUnload,
    keepalive: fromUnload,
  });
  if (userSpeechDuckingTimer) {
    clearTimeout(userSpeechDuckingTimer);
    userSpeechDuckingTimer = null;
  }
  if (duckFadeRaf) {
    cancelAnimationFrame(duckFadeRaf);
    duckFadeRaf = null;
  }
  if (hudMusicContainer) {
    const prevExitTimer = Number(hudMusicContainer.dataset.exitTimer || "0");
    if (prevExitTimer) {
      clearTimeout(prevExitTimer);
      delete hudMusicContainer.dataset.exitTimer;
    }
  }
  const card = document.getElementById("hud-music-card");
  if (card && hudMusicContainer) {
    card.classList.add("is-exiting");
    const timerId = setTimeout(() => {
      if (hudMusicContainer && !currentMusicTrack) {
        hudMusicContainer.innerHTML = "";
        delete hudMusicContainer.dataset.exitTimer;
      }
    }, 380);
    hudMusicContainer.dataset.exitTimer = String(timerId);
  } else if (hudMusicContainer) {
    hudMusicContainer.innerHTML = "";
  }
}

async function openMusicBrowserHud(
  initialQuery = "",
  initialTracks?: MusicTrack[],
  initialStatus = ""
): Promise<void> {
  if (!hudMusicContainer) return;
  const prevExitTimer = Number(hudMusicContainer.dataset.exitTimer || "0");
  if (prevExitTimer) {
    clearTimeout(prevExitTimer);
    delete hudMusicContainer.dataset.exitTimer;
  }
  playSound("hud", 0.35);

  let tracks: MusicTrack[] = Array.isArray(initialTracks) ? initialTracks : [];
  if (!tracks.length) {
    try {
      const res = await fetch("/api/music/list");
      if (res.ok) {
        const data = (await res.json()) as { tracks?: MusicTrack[] };
        if (Array.isArray(data.tracks)) tracks = data.tracks;
      }
    } catch {
      // ignore
    }
  }

  hudMusicContainer.innerHTML = `
    <div class="hud-music-card hud-music-browser-card" id="hud-music-card">
      <div class="hud-music-header" title="Arraste para mover pela tela • Duplo clique restaura posição">
        <div class="hud-music-tag-group">
          <span class="hud-music-grip" aria-hidden="true">⋮⋮</span>
          <span class="hud-music-badge-core">🎵 BUSCADOR DE MÚSICAS & SELETOR DE PASTA</span>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          ${currentMusicTrack ? `<button type="button" class="hud-music-btn" id="hud-music-back-player-btn" title="Voltar ao Player" style="padding:4px 10px;font-size:0.74rem;">💿 Player</button>` : ""}
          <button type="button" class="hud-music-close-btn" id="hud-music-close-btn" title="Fechar Player e Parar Música">✕</button>
        </div>
      </div>

      <div class="hud-music-browser-actions">
        <button type="button" class="hud-music-pick-folder-btn" id="hud-music-pick-folder-btn">
          📂 Escolher Pasta de Músicas no Computador
        </button>
        <div class="hud-music-folder-input-row">
          <input
            type="text"
            class="hud-music-folder-input"
            id="hud-music-folder-input"
            placeholder="Ou digite/cole a pasta (ex: Músicas, D:\\Minhas Músicas)..."
          />
          <button type="button" class="hud-music-load-folder-btn" id="hud-music-load-folder-btn">
            Carregar Pasta
          </button>
        </div>
        <div class="hud-music-search-row">
          <input
            type="search"
            class="hud-music-search-input"
            id="hud-music-search-input"
            placeholder="🔍 Buscar música ou artista para tocar..."
          />
        </div>
        <div class="hud-music-browser-status" id="hud-music-browser-status"></div>
      </div>

      <div class="hud-music-track-list" id="hud-music-track-list"></div>
    </div>
  `;

  const closeBtn = document.getElementById("hud-music-close-btn");
  closeBtn?.addEventListener("click", (ev) => {
    ev.stopPropagation();
    stopMusic();
  });

  const backPlayerBtn = document.getElementById("hud-music-back-player-btn");
  backPlayerBtn?.addEventListener("click", () => {
    if (currentMusicTrack) renderMusicHud();
  });

  const attachDrag = (hudMusicContainer as unknown as { __attachMusicDrag?: () => void }).__attachMusicDrag;
  if (typeof attachDrag === "function") attachDrag();

  const statusEl = document.getElementById("hud-music-browser-status");
  const searchInput = document.getElementById("hud-music-search-input") as HTMLInputElement | null;
  const folderInput = document.getElementById("hud-music-folder-input") as HTMLInputElement | null;
  const loadFolderBtn = document.getElementById("hud-music-load-folder-btn") as HTMLButtonElement | null;
  const pickFolderBtn = document.getElementById("hud-music-pick-folder-btn") as HTMLButtonElement | null;
  const listEl = document.getElementById("hud-music-track-list");

  if (statusEl) {
    statusEl.textContent =
      initialStatus ||
      "Selecione abaixo a pasta onde estão suas músicas, diga ao ULTRON onde ela fica, ou clique em uma faixa para tocar:";
  }
  if (searchInput && initialQuery) {
    searchInput.value = initialQuery;
  }

  const renderList = (filterText: string) => {
    if (!listEl) return;
    listEl.replaceChildren();
    const q = filterText.trim().toLowerCase();
    const filtered = q
      ? tracks.filter(
          (t) =>
            (t.title || "").toLowerCase().includes(q) ||
            (t.artist || "").toLowerCase().includes(q) ||
            (t.filename || "").toLowerCase().includes(q)
        )
      : tracks;

    const listToShow = filtered.length > 0 ? filtered : tracks;
    if (q && filtered.length === 0 && statusEl) {
      statusEl.textContent = `Nenhuma faixa com "${filterText}" na biblioteca atual. Clique em "Escolher Pasta de Músicas no Computador" acima para adicionar sua pasta!`;
    }

    if (listToShow.length === 0) {
      const empty = document.createElement("div");
      empty.className = "hud-music-empty";
      empty.textContent =
        "Nenhuma música carregada ainda. Clique em 'Escolher Pasta de Músicas no Computador' acima ou fale para o ULTRON onde estão suas músicas.";
      listEl.appendChild(empty);
      return;
    }

    for (const track of listToShow.slice(0, 60)) {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "hud-music-track-item";

      const infoWrap = document.createElement("div");
      infoWrap.className = "hud-music-track-item-info";

      const titleSpan = document.createElement("span");
      titleSpan.className = "hud-music-track-item-title";
      titleSpan.textContent = `🎵 ${track.title || track.filename}`;

      const artistSpan = document.createElement("span");
      artistSpan.className = "hud-music-track-item-artist";
      artistSpan.textContent = track.artist || "Artista";

      infoWrap.appendChild(titleSpan);
      infoWrap.appendChild(artistSpan);

      const playBadge = document.createElement("span");
      playBadge.className = "hud-music-track-item-play";
      playBadge.textContent = "▶ Tocar";

      item.appendChild(infoWrap);
      item.appendChild(playBadge);

      item.addEventListener("click", () => {
        const streamUrl = `/api/music/stream?file=${encodeURIComponent(track.filename)}&path=${encodeURIComponent(track.path || "")}`;
        playMusicTrack(track, streamUrl);
      });

      listEl.appendChild(item);
    }
  };

  renderList(initialQuery);

  searchInput?.addEventListener("input", () => {
    renderList(searchInput.value);
  });

  const handleLoadFolder = async (folderValue: string) => {
    const clean = folderValue.trim();
    if (!clean) return;
    if (statusEl) statusEl.textContent = `Carregando músicas da pasta "${clean}"...`;
    try {
      const res = await fetch("/api/music/load-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ folder: clean }),
      });
      const data = (await res.json()) as {
        ok?: boolean;
        folder_name?: string;
        total_tracks?: number;
        tracks?: MusicTrack[];
        error?: string;
      };
      if (data.ok && Array.isArray(data.tracks)) {
        tracks = data.tracks;
        if (statusEl) {
          statusEl.textContent = `✅ Pasta "${data.folder_name || clean}" carregada com ${data.total_tracks ?? tracks.length} música(s)! Clique em qualquer faixa para tocar:`;
        }
        if (searchInput) searchInput.value = "";
        renderList("");
      } else if (statusEl) {
        statusEl.textContent = `⚠️ ${data.error || "Não foi possível carregar essa pasta."}`;
      }
    } catch {
      if (statusEl) statusEl.textContent = "⚠️ Falha ao carregar a pasta.";
    }
  };

  loadFolderBtn?.addEventListener("click", () => {
    if (folderInput) void handleLoadFolder(folderInput.value);
  });
  folderInput?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && folderInput.value.trim()) {
      ev.preventDefault();
      void handleLoadFolder(folderInput.value);
    }
  });

  pickFolderBtn?.addEventListener("click", async () => {
    if (pickFolderBtn) pickFolderBtn.disabled = true;
    if (statusEl) statusEl.textContent = "📂 Selecione a pasta de músicas na janela que abriu no seu computador...";
    try {
      const res = await fetch("/api/music/pick-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = (await res.json()) as {
        ok?: boolean;
        cancelled?: boolean;
        folder_name?: string;
        total_tracks?: number;
        tracks?: MusicTrack[];
        error?: string;
      };
      if (data.ok && Array.isArray(data.tracks)) {
        tracks = data.tracks;
        if (statusEl) {
          statusEl.textContent = `✅ Pasta "${data.folder_name}" adicionada (${data.total_tracks ?? tracks.length} músicas)! Clique para tocar:`;
        }
        if (searchInput) searchInput.value = "";
        renderList("");
      } else if (data.cancelled) {
        if (statusEl) statusEl.textContent = "Seleção de pasta cancelada. Você pode tentar novamente ou digitar o caminho acima.";
      } else if (statusEl) {
        statusEl.textContent = `⚠️ ${data.error || "A pasta escolhida não possui arquivos de áudio suportados."}`;
      }
    } catch {
      if (statusEl) statusEl.textContent = "⚠️ Não foi possível abrir o seletor de pastas. Digite o caminho no campo acima.";
    } finally {
      if (pickFolderBtn) pickFolderBtn.disabled = false;
    }
  });
}

(window as unknown as { openMusicBrowserHud: typeof openMusicBrowserHud }).openMusicBrowserHud = openMusicBrowserHud;

function clearMusicContainerExitTimer(): void {
  if (!hudMusicContainer) return;
  const raw = hudMusicContainer.dataset.exitTimer;
  if (raw) {
    clearTimeout(Number(raw));
    delete hudMusicContainer.dataset.exitTimer;
  }
}

let musicHudHiddenByUser = false;
let musicHudHideTimer: ReturnType<typeof setTimeout> | null = null;

function hideMusicMiniHud(animate: boolean = true): void {
  musicHudHiddenByUser = true;
  if (!hudMusicContainer) return;
  if (musicHudHideTimer) {
    clearTimeout(musicHudHideTimer);
    musicHudHideTimer = null;
  }
  clearMusicContainerExitTimer();
  const card = hudMusicContainer.querySelector<HTMLElement>("#hud-music-card");
  if (animate && card && hudMusicContainer.style.display !== "none") {
    card.classList.add("is-exiting");
    musicHudHideTimer = setTimeout(() => {
      musicHudHideTimer = null;
      if (musicHudHiddenByUser && hudMusicContainer) {
        hudMusicContainer.style.display = "none";
        card.classList.remove("is-exiting");
      }
    }, 380);
  } else {
    hudMusicContainer.style.display = "none";
    card?.classList.remove("is-exiting");
  }
}

function showMusicMiniHud(): void {
  musicHudHiddenByUser = false;
  if (musicHudHideTimer) {
    clearTimeout(musicHudHideTimer);
    musicHudHideTimer = null;
  }
  if (!hudMusicContainer) return;
  hudMusicContainer.style.display = "";
  clearMusicContainerExitTimer();
  const card = hudMusicContainer.querySelector<HTMLElement>("#hud-music-card");
  card?.classList.remove("is-exiting");
  if (currentMusicTrack) renderMusicHud();
}

function handleMusicHudEvent(data: MusicHudData): void {
  const act = (data.action || "play").toLowerCase();
  if (act === "play") {
    musicHudHiddenByUser = false;
    if (hudMusicContainer) hudMusicContainer.style.display = "";
    if (data.track) {
      playMusicTrack(data.track, data.url);
    }
  } else if (act === "open_browser" || act === "library_updated") {
    musicHudHiddenByUser = false;
    if (hudMusicContainer) hudMusicContainer.style.display = "";
    const statusMsg =
      act === "library_updated" && data.folder
        ? `✅ Pasta "${data.folder}" carregada com ${data.total ?? 0} músicas! Clique em uma faixa para tocar:`
        : "";
    void openMusicBrowserHud(data.query || "", data.tracks, statusMsg);
  } else if (act === "close_browser" || act === "close_list") {
    if (currentMusicTrack) {
      renderMusicHud();
    } else if (hudMusicContainer) {
      hudMusicContainer.innerHTML = "";
    }
  } else if (act === "hide_hud" || act === "esconder_hud") {
    hideMusicMiniHud(true);
  } else if (act === "show_hud" || act === "mostrar_hud") {
    showMusicMiniHud();
  } else if (act === "pause") {
    pauseMusic();
  } else if (act === "resume") {
    resumeMusic();
  } else if (act === "stop") {
    stopMusic();
  } else if (act === "next" || act === "skip") {
    void skipToNextTrack();
  } else if (act === "previous" || act === "prev") {
    void skipToPreviousTrack();
  } else if (act === "repeat" || act === "replay") {
    repeatCurrentTrack();
  } else if (act === "volume") {
    let target = userMusicVolume;
    if (typeof data.volume === "number") {
      target = data.volume;
    } else if (typeof data.percent === "number") {
      target = data.percent / 100;
    }
    setMusicUserVolume(target);
  }
}

(window as unknown as { handleMusicHudEvent: typeof handleMusicHudEvent }).handleMusicHudEvent = handleMusicHudEvent;

let lastMusicHeartbeatAt = 0;

if (musicAudioEl) {
  musicAudioEl.addEventListener("playing", () => {
    if (!musicAudioEl || !currentMusicTrack) return;
    isMusicPlaying = true;
    lastMusicHeartbeatAt = Date.now();
    syncMusicStateToBackend(true, currentMusicTrack);
  });

  musicAudioEl.addEventListener("pause", () => {
    if (!musicAudioEl || !currentMusicTrack || musicAudioEl.ended) return;
    isMusicPlaying = false;
    syncMusicStateToBackend(false, currentMusicTrack);
  });

  musicAudioEl.addEventListener("timeupdate", () => {
    if (!musicAudioEl) return;
    const curTimeEl = document.getElementById("hud-music-cur-time");
    const durTimeEl = document.getElementById("hud-music-dur-time");
    const slider = document.getElementById("hud-music-progress-slider") as HTMLInputElement | null;

    const cur = musicAudioEl.currentTime;
    const dur = musicAudioEl.duration || 0;

    if (curTimeEl) curTimeEl.textContent = formatMusicTime(cur);
    if (durTimeEl && dur > 0) durTimeEl.textContent = formatMusicTime(dur);
    if (slider && dur > 0) {
      slider.value = String((cur / dur) * 100);
    }
    if (currentMusicTrack && !musicAudioEl.paused) {
      isMusicPlaying = true;
      const nowMs = Date.now();
      if (nowMs - lastMusicHeartbeatAt >= 4000) {
        lastMusicHeartbeatAt = nowMs;
        syncMusicStateToBackend(true, currentMusicTrack);
      }
    }
  });

  musicAudioEl.addEventListener("ended", () => {
    void skipToNextTrack();
  });
}

// ── Orb ────────────────────────────────────────────────────────────────────
const orb = createOrb(canvas);
if (typeof window !== "undefined") {
  (window as unknown as { __eloOrb?: typeof orb; __eloSetPersona?: (p: Persona) => void }).__eloOrb = orb;
}
const holoWorkspace=installHolographicWorkspace(value=>orb.setLandscapeIntensity(value),body=>{
  const planet=body.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/ /g,'_');
  orb.setPlanetMorph(planet,120);showHolographicPlanet({planet,name:body,duration:120});
});
installParticleProjections();
const actionEffects = installActionEffectsLayer();
(window as unknown as { actionEffects: typeof actionEffects }).actionEffects = actionEffects;
let activePersona:Persona=getStartupPersona();
let activeChatProvider = 'gemini';
let personaSwitching=false;
let duoTarget: DuoTarget = "both";
let duoRequest: AbortController | null = null;
let duoHistory: string[] = [];
let personaHandoffAudio: HTMLAudioElement | null = null;
let personaHandoffAudioUrl: string | null = null;
let personaHandoffRequest: AbortController | null = null;
let personaHandoffToken = 0;
let personaHandoffPlaybackResolve: (() => void) | null = null;

function stopPersonaHandoffPlayback(): void {
  personaHandoffToken += 1;
  const finishPlayback = personaHandoffPlaybackResolve;
  personaHandoffPlaybackResolve = null;
  finishPlayback?.();
  personaHandoffRequest?.abort();
  personaHandoffRequest = null;
  if (personaHandoffAudio) {
    personaHandoffAudio.pause();
    personaHandoffAudio.onended = null;
    personaHandoffAudio.onerror = null;
    personaHandoffAudio.removeAttribute("src");
    personaHandoffAudio.load();
    personaHandoffAudio = null;
  }
  if (personaHandoffAudioUrl) {
    URL.revokeObjectURL(personaHandoffAudioUrl);
    personaHandoffAudioUrl = null;
  }
  if (!liveActive) applyState("idle");
}

function personaHandoffGreeting(called: Persona, inviter: Persona): string {
  const inviterName = personaName(inviter);
  const inviterArticle = inviter === "jinx" ? "A" : "O";
  const selfArticle = called === "jinx" ? "a" : "o";
  return `${inviterArticle} ${inviterName} pediu para eu vir falar com você. Eu sou ${selfArticle} ${personaName(called)}. Como posso ajudar?`;
}

async function speakPersonaHandoffGreeting(text: string, persona: Persona): Promise<void> {
  stopPersonaHandoffPlayback();
  const token = personaHandoffToken;
  const controller = new AbortController();
  personaHandoffRequest = controller;
  try {
    const response = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, persona }),
      signal: controller.signal,
    });
    if (!response.ok) return;
    const blob = await response.blob();
    if (token !== personaHandoffToken) return;
    personaHandoffAudioUrl = URL.createObjectURL(blob);
    personaHandoffAudio = new Audio(personaHandoffAudioUrl);
    const playbackFinished = new Promise<void>((resolve) => {
      personaHandoffPlaybackResolve = resolve;
    });
    personaHandoffAudio.onended = () => {
      if (token === personaHandoffToken) stopPersonaHandoffPlayback();
    };
    personaHandoffAudio.onerror = () => {
      if (token === personaHandoffToken) stopPersonaHandoffPlayback();
    };
    await personaHandoffAudio.play();
    if (token === personaHandoffToken) applyState("speaking");
    await playbackFinished;
  } catch {
    // O texto da apresentação continua visível se o serviço de voz estiver indisponível.
    if (token === personaHandoffToken) stopPersonaHandoffPlayback();
  } finally {
    if (token === personaHandoffToken) personaHandoffRequest = null;
  }
}

function showPersona(persona:Persona) {
  const changed = persona !== activePersona;
  activePersona=persona;orb.setPersona(persona);isFaceActive=false;
  if (typeof actionEffects !== 'undefined') actionEffects.setFaceMode(false);
  if (changed) {
    clearAllHuds();
    if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent !== "undefined") {
      window.dispatchEvent(new CustomEvent("elo:close-all-huds", { detail: { target: "all", reason: "persona_switch" } }));
    }
    if (typeof actionEffects !== 'undefined') actionEffects.clear();
    _recentHudEvents.clear();
    if (hudMediaTimer) clearTimeout(hudMediaTimer);
    if (hudMediaExitTimer) clearTimeout(hudMediaExitTimer);
    hudMediaTimer = null; hudMediaExitTimer = null;
    ++diaryListLoadId; ++diaryNoteLoadId;
    diaryNotes = [];
    if (diaryViewBodyEl) diaryViewBodyEl.innerHTML = '';
    if (diaryViewMetaEl) diaryViewMetaEl.innerHTML = '';
    diaryViewPaneEl?.classList.add('is-hidden');
    renderDiaryList();
    updateDiaryNotificationBadge([]);
    if (diaryDrawerEl && !diaryDrawerEl.classList.contains('is-closed')) void fetchDiaryNotes();
    else void refreshDiaryBadgeSilently();
    if (typeof agendaButtonEl !== 'undefined' && agendaButtonEl && typeof fetchAgendaOverview === 'function') {
      agendaSelectedDateFilter = "";
      void fetchAgendaOverview();
    }
  }
  document.documentElement.dataset.persona=persona;
  if (typeof CustomEvent !== "undefined") window.dispatchEvent(new CustomEvent("elo:persona-switch", { detail: { persona } }));
  const label=document.getElementById('assistant-label');
  if(label) label.textContent=`${personaName(persona).toUpperCase()} NEURAL`;
  document.title=`${personaName(persona)} Neural`;
  const heading=document.querySelector('.chat-heading strong');
  if(heading) heading.textContent=personaName(persona);
  chatInputEl.placeholder = (typeof currentAttachment !== "undefined" && currentAttachment)
    ? ((typeof liveActive !== "undefined" && liveActive) ? "Arquivo pronto! Clique em Enviar ➔ ou fale comigo..." : "Comente sobre o arquivo ou aperte Enter para enviar...")
    : duoCallActive ? "Digite ou fale na sala…" : `Digite ou fale com ${personaName(persona)}...`;
  document.getElementById('chat-panel')?.setAttribute('aria-label',`Conversa com ${personaName(persona)}`);
  const settingsTitle = document.getElementById('settings-title');
  if (settingsTitle) settingsTitle.textContent = `Painel de Controle • ${personaName(persona)} Neural`;
}
if (typeof window !== "undefined") {
  (window as unknown as { __eloSetPersona?: (p: Persona) => void }).__eloSetPersona = showPersona;
}
function applyActionEffectsConfig(cfg: unknown): void {
  if (!cfg || typeof cfg !== 'object') return;
  const raw = (cfg as { action_effects?: Partial<ActionEffectsPreferences> }).action_effects;
  if (raw && typeof raw === 'object') {
    actionEffects.setPreferences(raw);
  }
}
function syncGraphicsProfileToUiState(): void {
  const info = orb.getPerformanceInfo?.();
  if (!info) return;
  fetch('/api/ui/state', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graphics_profile: info }),
  }).catch(() => {});
}
function applyPerformanceConfig(cfg: unknown): void {
  if (!cfg || typeof cfg !== 'object') return;
  const perf = (cfg as { performance?: { mode?: 'auto' | 'lite' | 'balanced' | 'high' } }).performance;
  if (perf && typeof perf === 'object' && perf.mode) {
    orb.setPerformanceMode(perf.mode);
  }
  syncGraphicsProfileToUiState();
}
window.addEventListener('elo:config-updated', (event) => {
  const detail = (event as CustomEvent).detail;
  refreshExternalKeySummaries(detail);
  if (typeof detail?.reasoning?.chat_provider === 'string') {
    activeChatProvider = detail.reasoning.chat_provider;
  }
  configurePersonaNames(detail);
  applyActionEffectsConfig(detail);
  applyPerformanceConfig(detail);
  showPersona(activePersona);
});
fetch('/api/config').then(response => response.ok ? response.json() : null).then(cfg => {
  if (cfg) {
    refreshExternalKeySummaries(cfg);
    if (typeof cfg?.reasoning?.chat_provider === 'string') {
      activeChatProvider = cfg.reasoning.chat_provider;
    }
    configurePersonaNames(cfg);
    applyActionEffectsConfig(cfg);
    applyPerformanceConfig(cfg);
    showPersona(activePersona);
  } else {
    syncGraphicsProfileToUiState();
  }
}).catch(() => {
  syncGraphicsProfileToUiState();
});
async function activatePersona(persona:Persona, handoffFrom: Persona | null = null) {
  if (personaSwitching || persona===activePersona) return;
  personaSwitching=true;
  try {
    stopPersonaHandoffPlayback();
    const requestedHandoffFrom = handoffFrom && handoffFrom !== persona ? handoffFrom : null;
    if (requestedHandoffFrom) duoCallActive = true;
    const handoffGreeting = requestedHandoffFrom ? personaHandoffGreeting(persona, requestedHandoffFrom) : null;
    const wasLive=liveActive;
    if(wasLive) stopLiveConversation();
    showPersona(persona);
    updatePersonaToggleUI(persona);
    renderDuoCallPanel();
    connect(); // Replace event subscription; old callbacks must not affect the new persona.
    if (!duoCallActive) {
      conversationLogEl.innerHTML = '';
      await loadRecentMemory();
    }
    if (handoffGreeting) {
      appendMessage('assistant', handoffGreeting);
    } else if (!wasLive) {
      appendMessage('assistant', `${personaName(persona)} está aqui. Pode pedir para mostrar meu rosto.`);
    }
    if (handoffGreeting) await speakPersonaHandoffGreeting(handoffGreeting, persona);
    if(wasLive) {
      await new Promise(resolve=>setTimeout(resolve,300));
      await startLiveConversation();
    }
  } finally {personaSwitching=false;}
}
Object.assign(window, { activatePersona });

function updatePersonaToggleUI(persona: Persona): void {
  const current = personaName(persona);
  const next = personaName(persona === "jinx" ? "elo" : "jinx");
  if (!personaToggleButtonEl) return;
  personaToggleButtonEl.classList.toggle("is-jinx", persona === "jinx");
  personaToggleButtonEl.setAttribute("aria-label", `Persona atual: ${current}. Alternar para ${next}`);
  personaToggleButtonEl.title = `Persona atual: ${current}. Clique para alternar para ${next}.`;
}

function renderDuoCallPanel(): void {
  const isOpen = duoCallActive;
  document.body.classList.toggle("duo-call-active", isOpen);
  if (duoCallPanelEl) {
    duoCallPanelEl.hidden = !isOpen;
    duoCallPanelEl.classList.toggle("is-live", liveActive && liveServerReady);
  }
  if (duoCallButtonEl) {
    duoCallButtonEl.classList.toggle("is-active", isOpen);
    duoCallButtonEl.setAttribute("aria-expanded", String(isOpen));
    duoCallButtonEl.title = isOpen ? "Fechar chamada em dupla" : "Abrir chamada em dupla";
  }
  if (duoCallStatusEl) {
    const status = duoRequest ? "Respondendo..."
      : liveActive && liveServerReady ? "Microfone conectado" : "Modo texto";
    if (duoCallStatusEl.textContent !== status) duoCallStatusEl.textContent = status;
  }
  for (const persona of ["both", "elo", "jinx"] as const) {
    const participant = duoCallPanelEl?.querySelector<HTMLButtonElement>(`[data-duo-persona="${persona}"]`);
    const name = duoCallPanelEl?.querySelector<HTMLElement>(`#duo-call-name-${persona}`);
    const isTurn = duoTarget === persona;
    if (name && persona !== "both") name.textContent = personaName(persona).toUpperCase();
    if (participant) participant.setAttribute("aria-pressed", String(isTurn));
  }
}

function cancelDuoTurn(): void {
  if (!duoRequest) return;
  duoRequest.abort();
  duoRequest = null;
  stopPersonaHandoffPlayback();
  sendButtonEl.disabled = false;
}

function setDuoCall(open: boolean): void {
  const restartMic = liveActive || liveConnecting;
  if (restartMic) stopLiveConversation();
  cancelDuoTurn();
  duoCallActive = open;
  duoTarget = "both";
  duoHistory = [];
  if (!currentAttachment) {
    chatInputEl.placeholder = open ? "Digite ou fale na sala…" : `Digite ou fale com ${personaName(activePersona)}...`;
  }
  renderDuoCallPanel();
  if (open && chatPanelEl.classList.contains("is-collapsed")) setChatPanelCollapsed(false, false);
  if (restartMic) void startLiveConversation(true);
}

const startupPersona: Persona = getStartupPersona();
if (startupPersona === 'jinx') showPersona(startupPersona);
updatePersonaToggleUI(startupPersona);
if(new URLSearchParams(location.search).get('face')==='1') {
  isFaceActive = true;
  orb.setFaceMorph(true);
  if (typeof actionEffects !== "undefined") actionEffects.setFaceMode(true);
}

// ── State labels ───────────────────────────────────────────────────────────
const STATE_LABELS: Record<OrbState, string> = {
  idle: "",
  listening: "ouvindo...",
  thinking: "pensando...",
  executing: "executando...",
  speaking: "",
};

function applyState(state: OrbState): void {
  orb.setState(state);
  statusEl.textContent = STATE_LABELS[state] || "";
  statusEl.className = `state-${state}`;
  if (state === "executing") {
    playSound("execution", 0.35);
  }
  isEloSpeakingDucked = (state === "speaking");
  updateMusicDucking();
}

(window as unknown as { applyState: typeof applyState; orb: typeof orb }).applyState = applyState;
(window as unknown as { applyState: typeof applyState; orb: typeof orb }).orb = orb;

function setMuted(muted: boolean): void {
  isMutedGlobally = muted;
  muteButtonEl.classList.toggle("is-muted", muted);
  muteButtonEl.setAttribute("aria-pressed", String(muted));
  const muteLabelEl = document.getElementById("mute-button-label");
  if (muteLabelEl) muteLabelEl.textContent = muted ? "Mic mutado" : "Mic ativo";
  muteButtonEl.setAttribute("aria-label", muted ? "Ativar microfone" : "Silenciar microfone");
  muteButtonEl.title = muted ? "Microfone mutado. Clique para ativar." : "Microfone ativo. Clique para silenciar.";
}

// â”€â”€ Error toast â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
let errorTimer: ReturnType<typeof setTimeout> | null = null;

function showError(msg: string): void {
  errorEl.classList.remove("is-info");
  errorEl.textContent = msg;
  errorEl.style.opacity = "1";
  if (errorTimer) clearTimeout(errorTimer);
  errorTimer = setTimeout(() => {
    errorEl.style.opacity = "0";
  }, 4_000);
  if (msg.toLowerCase().includes("chave gemini") || msg.toLowerCase().includes("chave api") || msg.toLowerCase().includes("api key")) {
    window.dispatchEvent(new CustomEvent("elo:open-settings"));
  }
}

// â”€â”€ Connection badge â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
function setConnected(ok: boolean): void {
  badgeEl.classList.toggle("connected", ok);
  badgeEl.classList.toggle("disconnected", !ok);
  badgeLabelEl.textContent = ok ? "Online" : "Reconectando";
  badgeEl.title = badgeLabelEl.textContent;
  muteButtonEl.disabled = !ok;
}

async function refreshStatus(): Promise<void> {
  try {
    const res = await fetch("/api/status");
    if (!res.ok) return;
    const data = (await res.json()) as { state?: string; muted?: boolean };
    if (data.state) {
      applyState(data.state as OrbState);
    }
    if (typeof data.muted === "boolean") {
      setMuted(data.muted);
    }
  } catch {
    // backend offline, keep UI defaults
  }
}

async function toggleMuted(): Promise<void> {
  const nextMuted = muteButtonEl.getAttribute("aria-pressed") !== "true";
  try {
    const res = await fetch("/api/mute", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ muted: nextMuted }),
    });
    if (!res.ok) {
      throw new Error("mute request failed");
    }
    const data = (await res.json()) as { muted?: boolean; state?: string };
    if (typeof data.muted === "boolean") {
      setMuted(data.muted);
    }
    if (data.state) {
      applyState(data.state as OrbState);
    }
  } catch {
    showError("mute toggle failed");
  }
}

let isMicProtectedMode = localStorage.getItem("elo_mic_mode") === "protected";

function updateMicModeUI(): void {
  if (!micModeButtonEl || !micModeLabelEl) return;
  if (isMicProtectedMode) {
    micModeButtonEl.classList.remove("is-open-mode");
    micModeButtonEl.classList.add("is-protected");
    micModeButtonEl.title = "Anti-eco ativo: pausa a captura do microfone enquanto o ULTRON fala. Clique para permitir interrupções com o microfone aberto.";
    micModeButtonEl.setAttribute("aria-label", "Modo anti-eco ativo. Alternar para microfone aberto");
    micModeLabelEl.textContent = "Anti-eco";
    micModeButtonEl.setAttribute("aria-pressed", "true");
  } else {
    micModeButtonEl.classList.remove("is-protected");
    micModeButtonEl.classList.add("is-open-mode");
    micModeButtonEl.title = "Microfone aberto: permite interromper a fala. Clique para ativar o anti-eco, que pausa a captura enquanto o ULTRON fala.";
    micModeButtonEl.setAttribute("aria-label", "Modo microfone aberto ativo. Alternar para anti-eco");
    micModeLabelEl.textContent = "Anti-eco desligado";
    micModeButtonEl.setAttribute("aria-pressed", "false");
  }
  if (liveCaptureGuard) {
    liveCaptureGuard.strictSpeechMute = isMicProtectedMode;
  }
}

function applyMicProtectedMode(protectedMode: boolean, notifySound = true): void {
  const next = Boolean(protectedMode);
  if (isMicProtectedMode !== next) {
    isMicProtectedMode = next;
    localStorage.setItem("elo_mic_mode", isMicProtectedMode ? "protected" : "open");
  }
  updateMicModeUI();
  if (liveWs && liveWs.readyState === WebSocket.OPEN) {
    try {
      liveWs.send(JSON.stringify({ type: "mic_mode_state", protected: isMicProtectedMode }));
    } catch {
      // ignore send errors
    }
  }
  if (notifySound) {
    playSound("hud", 0.35);
  }
}

let activeLiveUserEl: HTMLElement | null = null;
let activeLiveAssistantEl: HTMLElement | null = null;
let liveTurnHeadGestureChecked = false;
let lastHeadGestureAtMs = 0;
const HEAD_GESTURE_COOLDOWN_MS = 6_000;

function maybeTriggerAssistantHeadGesture(text: string, isFinal = false): void {
  if (!text || !orb.isFaceMorphActive()) return;
  const trimmed = text.trim();
  if (!trimmed) return;
  if (!isFinal && trimmed.length < 24 && !/[,!?.:;]/.test(trimmed)) return;
  const now = performance.now();
  if (now - lastHeadGestureAtMs < HEAD_GESTURE_COOLDOWN_MS) return;
  const kind = detectSpeechHeadGesture(trimmed);
  if (!kind) return;
  lastHeadGestureAtMs = now;
  orb.triggerHeadGesture(kind);
}

function finalizeLiveStreaming(finalUserText?: string, finalAssistantText?: string): void {
  if (activeLiveUserEl) {
    if (finalUserText && finalUserText.trim()) {
      activeLiveUserEl.textContent = finalUserText.trim();
    }
    activeLiveUserEl.classList.remove("is-streaming");
    activeLiveUserEl = null;
  }
  if (activeLiveAssistantEl) {
    const resolvedAssistant = (finalAssistantText && finalAssistantText.trim())
      ? finalAssistantText.trim()
      : (activeLiveAssistantEl.textContent || "").trim();
    if (finalAssistantText && finalAssistantText.trim()) {
      activeLiveAssistantEl.textContent = finalAssistantText.trim();
    }
    if (!liveTurnHeadGestureChecked && resolvedAssistant) {
      maybeTriggerAssistantHeadGesture(resolvedAssistant, true);
    }
    activeLiveAssistantEl.classList.remove("is-streaming");
    activeLiveAssistantEl = null;
  }
  liveTurnHeadGestureChecked = false;
}

function streamLiveChunk(role: "user" | "assistant", chunk: string, replaceText?: string): void {
  if (!chunk && !replaceText) return;

  if (role === "user") {
    // If assistant was streaming previously, finalize it
    if (activeLiveAssistantEl) {
      activeLiveAssistantEl.classList.remove("is-streaming");
      activeLiveAssistantEl = null;
      liveTurnHeadGestureChecked = false;
    }

    if (!activeLiveUserEl) {
      activeLiveUserEl = document.createElement("p");
      activeLiveUserEl.className = "user-message is-streaming";
      conversationLogEl.appendChild(activeLiveUserEl);
    }
    activeLiveUserEl.textContent =
      typeof replaceText === "string" && replaceText.trim()
        ? replaceText
        : (activeLiveUserEl.textContent || "") + chunk;
    conversationLogEl.scrollTop = conversationLogEl.scrollHeight;
  } else {
    // If user was streaming previously, finalize it
    if (activeLiveUserEl) {
      activeLiveUserEl.classList.remove("is-streaming");
      activeLiveUserEl = null;
    }

    if (!activeLiveAssistantEl) {
      activeLiveAssistantEl = document.createElement("p");
      activeLiveAssistantEl.className = "assistant-message is-streaming";
      activeLiveAssistantEl.dataset.personaName = personaName(activePersona);
      activeLiveAssistantEl.dataset.persona = activePersona;
      conversationLogEl.appendChild(activeLiveAssistantEl);
      liveTurnHeadGestureChecked = false;
    }
    const accumulated = (activeLiveAssistantEl.textContent || "") + chunk;
    activeLiveAssistantEl.textContent = accumulated;
    if (accumulated.trim()) markUnreadReply();
    if (!liveTurnHeadGestureChecked && (accumulated.length >= 24 || /[,!?.:;]/.test(accumulated))) {
      liveTurnHeadGestureChecked = true;
      maybeTriggerAssistantHeadGesture(accumulated, false);
    }
    conversationLogEl.scrollTop = conversationLogEl.scrollHeight;
  }
}

(window as unknown as {
  streamLiveChunk: typeof streamLiveChunk;
  finalizeLiveStreaming: typeof finalizeLiveStreaming;
}).streamLiveChunk = streamLiveChunk;
(window as unknown as {
  streamLiveChunk: typeof streamLiveChunk;
  finalizeLiveStreaming: typeof finalizeLiveStreaming;
}).finalizeLiveStreaming = finalizeLiveStreaming;

function appendMessage(
  role: "user" | "assistant",
  text: string,
  attachment?: ChatAttachment | null,
  fromHistory = false,
  speaker: Persona = activePersona
): void {
  finalizeLiveStreaming();
  if (role === "assistant" && text) {
    maybeTriggerAssistantHeadGesture(text, true);
    if (!fromHistory) markUnreadReply();
  }
  const msgEl = document.createElement("div");
  msgEl.className = role === "user" ? "user-message" : "assistant-message";
  if (role === "assistant") {
    msgEl.dataset.personaName = personaName(speaker);
    msgEl.dataset.persona = speaker;
  }

  if (attachment) {
    const card = document.createElement("div");
    card.className = "chat-attachment-card";
    const isImg = attachment.type.startsWith("image/") || /\.(png|jpg|jpeg|webp|gif)$/i.test(attachment.name);
    if (isImg && attachment.data) {
      const img = document.createElement("img");
      img.className = "chat-attachment-card-thumb";
      img.src = attachment.data;
      img.alt = attachment.name;
      card.appendChild(img);
    } else {
      const icon = document.createElement("span");
      icon.style.cssText = "font-size: 1.4rem; margin-right: 4px;";
      icon.textContent = getAttachmentIcon(attachment.name);
      card.appendChild(icon);
    }
    const info = document.createElement("div");
    info.className = "chat-attachment-card-info";
    const nameEl = document.createElement("span");
    nameEl.className = "chat-attachment-card-name";
    nameEl.textContent = attachment.name;
    const sizeEl = document.createElement("span");
    sizeEl.className = "chat-attachment-card-size";
    const kb = (attachment.size / 1024).toFixed(1);
    sizeEl.textContent = `${kb} KB`;
    info.appendChild(nameEl);
    info.appendChild(sizeEl);
    card.appendChild(info);
    msgEl.appendChild(card);
  }

  if (text) {
    if (role === "assistant") {
      const mdBody = document.createElement("div");
      mdBody.className = "chat-markdown-body";
      mdBody.innerHTML = renderChatMarkdown(text);

      if (shouldCollapseChatReply(text)) {
        mdBody.classList.add("is-collapsible", "is-collapsed");
        msgEl.appendChild(mdBody);

        const toggleBtn = document.createElement("button");
        toggleBtn.type = "button";
        toggleBtn.className = "chat-expand-btn";
        toggleBtn.textContent = "Ver resposta completa";
        toggleBtn.setAttribute("aria-expanded", "false");
        toggleBtn.addEventListener("click", () => {
          const collapsed = mdBody.classList.toggle("is-collapsed");
          toggleBtn.textContent = collapsed ? "Ver resposta completa" : "Recolher";
          toggleBtn.setAttribute("aria-expanded", String(!collapsed));
        });
        msgEl.appendChild(toggleBtn);
      } else {
        msgEl.appendChild(mdBody);
      }
    } else {
      const textNode = document.createElement("div");
      textNode.textContent = text;
      msgEl.appendChild(textNode);
    }
  }
  if (
    role === "assistant" &&
    /chave api|rate limit|sem cota|chave google gemini/i.test(text)
  ) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "⚙ Abrir Painel para Trocar Chave API";
    btn.style.cssText =
      "display:block;margin-top:8px;padding:6px 12px;border-radius:999px;border:1px solid rgba(178, 34, 34,0.55);background:rgba(178, 34, 34,0.16);color:#fca5a5;font-size:0.78rem;font-weight:600;cursor:pointer;";
    btn.addEventListener("click", () => {
      window.dispatchEvent(new CustomEvent("elo:open-settings"));
      setTimeout(() => {
        const keyInput = document.getElementById("setting-api-key") as HTMLInputElement | null;
        keyInput?.focus();
      }, 180);
    });
    msgEl.appendChild(btn);
  }
  conversationLogEl.appendChild(msgEl);
  while (conversationLogEl.children.length > 120) {
    conversationLogEl.firstElementChild?.remove();
  }
  conversationLogEl.scrollTop = conversationLogEl.scrollHeight;
}

async function sendDuoMessage(message: string, attachment: ChatAttachment | null, fromMic: boolean): Promise<void> {
  if (duoRequest) return;
  const speak = fromMic || (liveActive && liveServerReady);
  const request = new AbortController();
  duoRequest = request;
  sendButtonEl.disabled = true;
  renderDuoCallPanel();
  appendMessage("user", message, attachment);
  if (!fromMic) {
    chatInputEl.value = "";
    clearAttachment();
  }
  const label = message || "Arquivo anexado";
  const transcript = [`Usuário: ${label}`];
  let playback = Promise.resolve();
  try {
    const turns = planDuoTurn(message, duoTarget, activePersona);
    for (const { persona, role } of turns) {
      if (request.signal.aborted) return;
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: label, persona, attachment,
          duo: { role, context: [...duoHistory, ...transcript.slice(1)].join("\n").slice(-12000) },
        }),
        signal: request.signal,
      });
      const result = interpretChatApiResponse(response.ok, await response.json());
      if (request.signal.aborted) return;
      if (!result.ok || !result.reply?.trim()) {
        throw new Error(result.ok ? `${personaName(persona)} enviou uma resposta vazia.` : result.error);
      }
      transcript.push(`${personaName(persona)}: ${result.reply}`);
      appendMessage("assistant", result.reply, null, false, persona);
      if (speak) {
        const reply = result.reply;
        playback = playback.then(async () => {
          if (!request.signal.aborted) await speakPersonaHandoffGreeting(reply, persona);
        });
      }
    }
  } catch (error) {
    if (!request.signal.aborted) showError(error instanceof Error ? error.message : "Falha na conversa em dupla.");
  } finally {
    await playback;
    if (duoRequest === request) {
      duoHistory = [...duoHistory, ...transcript].slice(-18);
      duoRequest = null;
      sendButtonEl.disabled = false;
      if (liveActive) applyState("listening");
      renderDuoCallPanel();
    }
  }
}

async function sendChatMessage(text: string): Promise<void> {
  const message = text.trim();
  const attachment = currentAttachment;
  if (!message && !attachment) return;
  if (duoCallActive && duoRequest) return;
  stopPersonaHandoffPlayback();
  if (attachment && activeChatProvider !== 'gemini') {
    appendMessage('assistant', 'Para enviar anexos, selecione Google Gemini na Central de Configurações.');
    return;
  }

  if(holoWorkspace.command(message)){appendMessage('user',message, attachment);chatInputEl.value='';clearAttachment();return;}
  if (duoCallActive) {
    await sendDuoMessage(message, attachment, false);
    return;
  }
  const requestedPersona=personaCommand(message);
  if(requestedPersona) {
    appendMessage('user',message, attachment);chatInputEl.value='';clearAttachment();
    await activatePersona(requestedPersona, activePersona);return;
  }
  if (/^(?:(?:jinx|elo)[, ]+)?(?:me )?(?:mostra|mostre)(?: o| a| seu| sua)? (?:rosto|corpo|forma)[.!?]*$/i.test(message)) {
    appendMessage('user',message, attachment);chatInputEl.value='';clearAttachment();
    isFaceActive=true;orb.setFaceMorph(true);actionEffects.setFaceMode(true);return;
  }

  appendMessage("user", message, attachment);
  chatInputEl.value = "";
  clearAttachment();
  if (!liveActive) {
    applyState("thinking");
  }
  voiceButtonEl.disabled = true;
  sendButtonEl.disabled = true;

  try {
    const requestPayload = buildChatApiPayload({
      message,
      persona: activePersona,
      attachment,
      liveActive,
      liveWsReadyState: liveWs?.readyState,
    }) as unknown as Record<string, unknown>;
    if (typeof currentMusicTrack !== "undefined" && currentMusicTrack) {
      requestPayload.music_state = {
        playing: Boolean(isMusicPlaying || (musicAudioEl && !musicAudioEl.paused)),
        client_id: typeof getMusicClientId === "function" ? getMusicClientId() : "",
        track: currentMusicTrack,
      };
    }
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestPayload),
    });
    let data: { reply?: string; routed?: string; error?: string; code?: string } = {};
    try {
      data = (await res.json()) as { reply?: string; routed?: string; error?: string; code?: string };
    } catch {
      // non-json response
    }
    const outcome = interpretChatApiResponse(res.ok, data);
    if (!outcome.ok) {
      throw new Error(outcome.error);
    }
    if (!outcome.routedToLive && outcome.reply) {
      appendMessage("assistant", outcome.reply);
    }
    applyState(liveActive ? "listening" : "idle");
  } catch (err) {
    applyState(liveActive ? "listening" : "idle");
    const rawMsg = err instanceof Error ? err.message : "";
    const isNetworkError = !rawMsg || rawMsg.includes("Failed to fetch") || rawMsg.includes("NetworkError") || rawMsg.includes("Load failed");
    const clearMsg = isNetworkError
      ? "A conexão com o servidor local do ULTRON foi interrompida. Verifique se o aplicativo está aberto e tente novamente."
      : rawMsg;
    showError(clearMsg.toLowerCase().includes("rate limit") || clearMsg.toLowerCase().includes("cota") ? "Chave API bateu no Rate Limit (sem cota)" : clearMsg);
    appendMessage("assistant", clearMsg);
  } finally {
    voiceButtonEl.disabled = false;
    const liveCanAcceptText = liveActive && liveServerReady && liveWs?.readyState === WebSocket.OPEN;
    chatInputEl.disabled = liveActive && !liveCanAcceptText;
    sendButtonEl.disabled = liveActive && !liveCanAcceptText;
  }
}

let liveWs: WebSocket | null = null;
let liveInputAudioContext: AudioContext | null = null;
let liveOutputAudioContext: AudioContext | null = null;
let liveStream: MediaStream | null = null;
let liveSource: MediaStreamAudioSourceNode | null = null;
let liveProcessor: ScriptProcessorNode | null = null;
let liveInputSilencer: GainNode | null = null;
let liveAnalyser: AnalyserNode | null = null;
let liveAnalyserConnected = false;
let liveCaptureGuard: AudioCaptureGuard | null = null;
let liveAnalyserTimeData: Float32Array<ArrayBuffer> | null = null;
let livePlaybackTime = 0;
let liveActive = false;
let liveServerReady = false;
const connectPreRollPcm: string[] = [];
let livePcmQueue: Int16Array[] = [];
let liveQueuedSamples = 0;
let liveActiveSources: AudioBufferSourceNode[] = [];
let liveEndCallPending = false;
let liveEndCallTimer: number | null = null;
let liveTurnStartedSpeech = false;
let liveFlushTimer: ReturnType<typeof setTimeout> | null = null;
let liveLastUserSpeechAt = 0;

const LIVE_OUTPUT_RATE = 24_000;
const LIVE_MIN_BUFFER_SAMPLES = 1920;
const LIVE_INITIAL_PREROLL_SAMPLES = 3840;

function arrayBufferToBase64(buffer: ArrayBufferLike): string {
  const bytes = new Uint8Array(buffer);
  const chunkSize = 8192;
  const parts: string[] = [];
  for (let i = 0; i < bytes.byteLength; i += chunkSize) {
    const slice = bytes.subarray(i, Math.min(i + chunkSize, bytes.byteLength));
    parts.push(String.fromCharCode.apply(null, Array.from(slice)));
  }
  return btoa(parts.join(""));
}

function base64ToArrayBuffer(base64: string): ArrayBuffer {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

function downsampleBuffer(buffer: Float32Array, inputRate: number, outputRate: number): Float32Array {
  if (outputRate === inputRate || buffer.length === 0) return buffer;
  const ratio = inputRate / outputRate;
  const newLength = Math.round(buffer.length / ratio);
  const result = new Float32Array(newLength);
  if (ratio > 1.05) {
    // Filtro anti-aliasing por média de janela (boxcar low-pass filter) para decimação 48kHz/44.1kHz -> 16kHz:
    // preserva a nitidez das consoantes em português (p, t, c, s, f, ch) sem dobramento de alta frequência.
    for (let i = 0; i < newLength; i += 1) {
      const start = i * ratio;
      const end = Math.min(buffer.length, (i + 1) * ratio);
      const startIdx = Math.floor(start);
      const endIdx = Math.min(buffer.length - 1, Math.ceil(end) - 1);
      if (endIdx <= startIdx) {
        result[i] = buffer[startIdx];
        continue;
      }
      let sum = 0;
      let count = 0;
      for (let j = startIdx; j <= endIdx; j += 1) {
        sum += buffer[j];
        count += 1;
      }
      result[i] = count > 0 ? sum / count : buffer[startIdx];
    }
    return result;
  }
  for (let i = 0; i < newLength; i += 1) {
    const srcIndex = i * ratio;
    const indexFloor = Math.floor(srcIndex);
    const indexCeil = Math.min(buffer.length - 1, indexFloor + 1);
    const frac = srcIndex - indexFloor;
    result[i] = buffer[indexFloor] * (1 - frac) + buffer[indexCeil] * frac;
  }
  return result;
}

function floatTo16BitPCM(input: Float32Array, applyWebcamBoost = false): ArrayBuffer {
  const output = new ArrayBuffer(input.length * 2);
  const view = new DataView(output);
  // Ganho unitário puro (1.0x) para microfones dedicados (ex.: Fifine USB 48kHz, headsets)
  // preserva 100% da dinâmica natural das consoantes sem achatar o ataque ('pula' vs 'coloca').
  // Apenas microfones de webcam distantes recebem reforço leve (1.18x) com soft-knee limiter.
  const speechGain = applyWebcamBoost ? 1.18 : 1.0;
  for (let i = 0; i < input.length; i += 1) {
    let sample = input[i] * speechGain;
    if (sample > 0.90) {
      sample = 0.90 + 0.10 * Math.tanh((sample - 0.90) / 0.10);
    } else if (sample < -0.90) {
      sample = -0.90 + 0.10 * Math.tanh((sample + 0.90) / 0.10);
    }
    sample = Math.max(-1, Math.min(1, sample));
    view.setInt16(i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return output;
}

function measureLiveAssistantOutputRms(): number {
  if (!liveAnalyser || liveActiveSources.length === 0) return 0;
  try {
    if (!liveAnalyserTimeData || liveAnalyserTimeData.length !== liveAnalyser.fftSize) {
      liveAnalyserTimeData = new Float32Array(new ArrayBuffer(liveAnalyser.fftSize * 4));
    }
    liveAnalyser.getFloatTimeDomainData(liveAnalyserTimeData);
    let sumSq = 0;
    for (let i = 0; i < liveAnalyserTimeData.length; i += 1) {
      const s = liveAnalyserTimeData[i];
      sumSq += s * s;
    }
    return Math.sqrt(sumSq / Math.max(1, liveAnalyserTimeData.length));
  } catch {
    return 0;
  }
}

function interruptLivePlayback(): void {
  if (liveFlushTimer !== null) {
    clearTimeout(liveFlushTimer);
    liveFlushTimer = null;
  }
  liveTurnStartedSpeech = false;
  liveCaptureGuard?.notifyAssistantInterrupted();
  for (const s of liveActiveSources) {
    try {
      s.stop();
    } catch {
      // already stopped
    }
  }
  liveActiveSources = [];
  liveSpeechAudioEndTime = 0;
  livePcmQueue = [];
  liveQueuedSamples = 0;
  if (liveOutputAudioContext) {
    livePlaybackTime = liveOutputAudioContext.currentTime;
  }
  if (liveActive) {
    applyState("listening");
  }
}

let liveSpeechAudioEndTime = 0;

function playLivePcmSamples(pcm: Int16Array, audibleSamplesCount = pcm.length): void {
  if (!liveOutputAudioContext) return;
  const audioContext = liveOutputAudioContext;
  if (pcm.length < 64) return;

  const buffer = audioContext.createBuffer(1, pcm.length, LIVE_OUTPUT_RATE);
  const channel = buffer.getChannelData(0);
  for (let i = 0; i < pcm.length; i += 1) {
    channel[i] = pcm[i] / 32768;
  }

  const now = audioContext.currentTime;

  // Lógica de agendamento contínuo:
  // Se o buffer anterior ainda está tocando com margem mínima (>= 4ms),
  // agenda exatamente no fim do buffer anterior (livePlaybackTime).
  // Em caso de gap real por jitter, recupera em 20ms com micro-fade para evitar picotes.
  let startAt: number;
  let isGapOrStart = false;

  if (livePlaybackTime > now + 0.004) {
    startAt = livePlaybackTime;
  } else {
    startAt = now + 0.020;
    isGapOrStart = true;
  }

  // Micro-fade in (curva de Hann de ~1.5ms / 36 amostras) apenas na largada ou se houve gap,
  // para suavizar zero-crossing e eliminar estalos em placas de áudio de baixa latência
  if (isGapOrStart && pcm.length >= 64) {
    const fadeLen = Math.min(36, Math.floor(pcm.length / 4));
    for (let i = 0; i < fadeLen; i += 1) {
      const factor = 0.5 * (1 - Math.cos((Math.PI * i) / fadeLen));
      channel[i] *= factor;
    }
  }

  const source = audioContext.createBufferSource();
  const gain = audioContext.createGain();
  source.buffer = buffer;
  if (liveAnalyser) {
    source.connect(gain);
    gain.connect(liveAnalyser);
    if (!liveAnalyserConnected) {
      liveAnalyser.connect(audioContext.destination);
      liveAnalyserConnected = true;
    }
  } else {
    source.connect(gain);
    gain.connect(audioContext.destination);
  }

  gain.gain.setValueAtTime(1, startAt);
  source.start(startAt);
  livePlaybackTime = startAt + buffer.duration;
  const audibleDuration = Math.max(0, Math.min(pcm.length, audibleSamplesCount)) / LIVE_OUTPUT_RATE;
  liveSpeechAudioEndTime = Math.max(liveSpeechAudioEndTime, startAt + audibleDuration);

  liveActiveSources.push(source);
  applyState("speaking");

  source.onended = () => {
    try {
      source.disconnect();
      gain.disconnect();
    } catch {}
    const idx = liveActiveSources.indexOf(source);
    if (idx !== -1) {
      liveActiveSources.splice(idx, 1);
    }
    if (liveActiveSources.length === 0 && liveActive) {
      if (liveEndCallPending) {
        if (liveEndCallTimer !== null) {
          clearTimeout(liveEndCallTimer);
          liveEndCallTimer = null;
        }
        liveEndCallPending = false;
        stopLiveConversation();
        appendMessage("assistant", "✦ Conversa encerrada. Até logo, usuário!");
      } else {
        applyState("listening");
      }
    }
  };
}

let liveEndCallCheckTimer: ReturnType<typeof setTimeout> | null = null;
let liveHighpass: BiquadFilterNode | null = null;
let liveLowpass: BiquadFilterNode | null = null;
let liveCompressor: DynamicsCompressorNode | null = null;
let liveConnectSeq = 0;

function scheduleGracefulEndCall(): void {
  if (!liveActive || liveEndCallPending) return;
  liveEndCallPending = true;

  const performClose = () => {
    if (liveEndCallTimer !== null) {
      clearTimeout(liveEndCallTimer);
      liveEndCallTimer = null;
    }
    if (liveEndCallCheckTimer !== null) {
      clearTimeout(liveEndCallCheckTimer);
      liveEndCallCheckTimer = null;
    }
    liveEndCallPending = false;
    if (liveActive) {
      stopLiveConversation();
      appendMessage("assistant", "✦ Conversa encerrada. Até logo, usuário!");
    }
  };

  const checkFinish = () => {
    liveEndCallCheckTimer = null;
    if (!liveActive || !liveEndCallPending) return;
    if (liveActiveSources.length === 0 && liveQueuedSamples === 0) {
      performClose();
    } else {
      liveEndCallCheckTimer = setTimeout(checkFinish, 200);
    }
  };

  // Dá 1.2 segundos para os pacotes de áudio de despedida começarem a tocar
  liveEndCallCheckTimer = setTimeout(checkFinish, 1200);

  // Trava de segurança: fecha em no máximo 7 segundos de qualquer forma
  if (liveEndCallTimer !== null) clearTimeout(liveEndCallTimer);
  liveEndCallTimer = window.setTimeout(performClose, 7000);
}

let pendingPersonaSwitch: Persona | null = null;
let personaSwitchTimer: ReturnType<typeof setTimeout> | null = null;
let personaSwitchCheckTimer: ReturnType<typeof setTimeout> | null = null;

function scheduleGracefulPersonaSwitch(next: Persona, handoffFrom: Persona = activePersona): void {
  if (!liveActive) {
    void activatePersona(next, handoffFrom);
    return;
  }
  if (pendingPersonaSwitch === next) return;
  pendingPersonaSwitch = next;

  flushLivePcmQueue(true);

  const performSwitch = () => {
    if (personaSwitchTimer !== null) {
      clearTimeout(personaSwitchTimer);
      personaSwitchTimer = null;
    }
    if (personaSwitchCheckTimer !== null) {
      clearTimeout(personaSwitchCheckTimer);
      personaSwitchCheckTimer = null;
    }
    const target = pendingPersonaSwitch;
    pendingPersonaSwitch = null;
    if (target) {
      void activatePersona(target, handoffFrom);
    }
  };

  const checkFinish = () => {
    personaSwitchCheckTimer = null;
    if (!liveActive || !pendingPersonaSwitch) return;

    if (liveQueuedSamples > 0) {
      flushLivePcmQueue(true);
    }

    const audioCtx = liveOutputAudioContext;
    const audioClockNow = audioCtx ? audioCtx.currentTime : 0;
    const isPlaying =
      liveActiveSources.length > 0 &&
      (liveSpeechAudioEndTime <= 0 || audioClockNow < liveSpeechAudioEndTime + 0.05);

    if (!isPlaying && liveQueuedSamples === 0) {
      setTimeout(performSwitch, 350);
    } else {
      personaSwitchCheckTimer = setTimeout(checkFinish, 100);
    }
  };

  personaSwitchCheckTimer = setTimeout(checkFinish, 250);

  if (personaSwitchTimer !== null) clearTimeout(personaSwitchTimer);
  personaSwitchTimer = window.setTimeout(performSwitch, 8000);
}

function flushLivePcmQueue(force = false, padEnd = force): void {
  if (liveFlushTimer !== null) {
    clearTimeout(liveFlushTimer);
    liveFlushTimer = null;
  }

  // Só exige o pre-roll inicial no começo real do turno; se o áudio oscilar no meio da fala,
  // mantém o limiar contínuo menor para não re-engatilhar pausa artificial.
  const requiredSamples = !liveTurnStartedSpeech
    ? LIVE_INITIAL_PREROLL_SAMPLES
    : LIVE_MIN_BUFFER_SAMPLES;

  if (!force && liveQueuedSamples < requiredSamples) {
    if (liveQueuedSamples > 0) {
      liveFlushTimer = setTimeout(() => {
        liveFlushTimer = null;
        flushLivePcmQueue(true, false);
      }, 90);
    }
    return;
  }
  if (liveQueuedSamples <= 0) return;

  // Quando padEnd = true (turn_complete), adicionamos 1440 amostras (~60ms) de silêncio
  // no final para garantir que o hardware de áudio e a Web Audio não cortem o último fonema
  const paddingSamples = padEnd ? 1440 : 0;
  const merged = new Int16Array(liveQueuedSamples + paddingSamples);
  let offset = 0;
  for (const chunk of livePcmQueue) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }

  // Se é final de fala (padEnd=true), aplica fade out suave nos últimos 64 samples
  if (padEnd && liveQueuedSamples >= 64 && merged.length > 1500) {
    const fadeOutStart = liveQueuedSamples - 64;
    for (let i = 0; i < 64; i += 1) {
      const factor = 0.5 * (1 + Math.cos((Math.PI * i) / 64));
      merged[fadeOutStart + i] = Math.round(merged[fadeOutStart + i] * factor);
    }
  }

  const audibleSamples = liveQueuedSamples;
  livePcmQueue = [];
  liveQueuedSamples = 0;
  liveTurnStartedSpeech = true;
  playLivePcmSamples(merged, audibleSamples);
}

function queueLivePcm(base64Pcm: string): void {
  const raw = base64ToArrayBuffer(base64Pcm);
  const pcm = new Int16Array(raw);
  if (pcm.length < 64) return;

  livePcmQueue.push(pcm);
  liveQueuedSamples += pcm.length;
  flushLivePcmQueue();
}

function stopLiveConversation(): void {
  cancelDuoTurn();
  liveConnectSeq += 1;
  if (liveFlushTimer !== null) {
    clearTimeout(liveFlushTimer);
    liveFlushTimer = null;
  }
  liveTurnStartedSpeech = false;
  if (liveEndCallTimer !== null) {
    clearTimeout(liveEndCallTimer);
    liveEndCallTimer = null;
  }
  if (liveEndCallCheckTimer !== null) {
    clearTimeout(liveEndCallCheckTimer);
    liveEndCallCheckTimer = null;
  }
  liveEndCallPending = false;
  if (personaSwitchTimer !== null) {
    clearTimeout(personaSwitchTimer);
    personaSwitchTimer = null;
  }
  if (personaSwitchCheckTimer !== null) {
    clearTimeout(personaSwitchCheckTimer);
    personaSwitchCheckTimer = null;
  }
  pendingPersonaSwitch = null;
  finalizeLiveStreaming();
  stopVisionMode();
  stopCameraMode();
  liveActive = false;
  liveServerReady = false;
  liveConnecting = false;
  renderDuoCallPanel();
  connectPreRollPcm.length = 0;
  voiceButtonEl.classList.remove("is-listening");
  voiceButtonEl.classList.remove("is-connecting");
  voiceButtonEl.setAttribute("aria-label", "Falar por voz");
  voiceButtonEl.setAttribute("title", "Falar por voz");
  sendButtonEl.disabled = false;
  chatInputEl.disabled = false;
  if (chatInputEl && !currentAttachment) {
    chatInputEl.placeholder = duoCallActive ? "Digite ou fale na sala…" : `Digite ou fale com ${personaName(activePersona)}...`;
  } else if (chatInputEl && currentAttachment) {
    chatInputEl.placeholder = "Comente sobre o arquivo ou aperte Enter para enviar...";
  }

  try {
    liveWs?.send(JSON.stringify({ type: "close" }));
  } catch {
    // connection may already be closed
  }
  liveWs?.close();
  liveWs = null;

  interruptLivePlayback();

  liveProcessor?.disconnect();
  liveCompressor?.disconnect();
  liveLowpass?.disconnect();
  liveHighpass?.disconnect();
  liveSource?.disconnect();
  liveInputSilencer?.disconnect();
  liveAnalyser?.disconnect();
  liveStream?.getTracks().forEach((track) => track.stop());

  try {
    void liveInputAudioContext?.close().catch(() => {});
  } catch {
    // ignore
  }
  try {
    void liveOutputAudioContext?.close().catch(() => {});
  } catch {
    // ignore
  }

  if (liveReconnectTimer) {
    clearTimeout(liveReconnectTimer);
    liveReconnectTimer = null;
  }
  liveAutoReconnectAttempts = 0;

  liveProcessor = null;
  liveCompressor = null;
  liveLowpass = null;
  liveHighpass = null;
  liveSource = null;
  liveInputSilencer = null;
  liveCaptureGuard = null;
  liveAnalyserTimeData = null;
  liveAnalyser = null;
  liveAnalyserConnected = false;
  liveStream = null;
  liveInputAudioContext = null;
  liveOutputAudioContext = null;
  livePlaybackTime = 0;
  liveSpeechAudioEndTime = 0;
  livePcmQueue = [];
  liveQueuedSamples = 0;
  liveActiveSources = [];

  orb.setAnalyser(null);
  applyState("idle");
}

let liveConnecting = false;
let liveReconnectTimer: ReturnType<typeof setTimeout> | null = null;
let liveAutoReconnectAttempts = 0;
let liveFatalErrorReceived = false;
renderDuoCallPanel();

async function startLiveConversation(isAutoReconnect = false): Promise<void> {
  if (liveActive || liveConnecting) return;
  stopPersonaHandoffPlayback();
  if (!navigator.mediaDevices?.getUserMedia) {
    showError("microfone indisponivel neste navegador");
    return;
  }
  if (liveReconnectTimer) {
    clearTimeout(liveReconnectTimer);
    liveReconnectTimer = null;
  }
  liveFatalErrorReceived = false;

  const connectSeq = ++liveConnectSeq;
  liveConnecting = true;
  try {
    orb.setState("thinking");
    statusEl.textContent = "conectando microfone...";
    statusEl.className = "state-connecting";
    voiceButtonEl.disabled = true;
    voiceButtonEl.classList.add("is-connecting");
    voiceButtonEl.setAttribute("aria-label", "Conectando microfone...");
    voiceButtonEl.setAttribute("title", "Conectando microfone...");

    const acquiredStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        channelCount: 1,
      },
    });
    if (connectSeq !== liveConnectSeq) {
      acquiredStream.getTracks().forEach((track) => track.stop());
      return;
    }
    liveStream = acquiredStream;

    const micTrack = liveStream.getAudioTracks()[0];
    const micLabel = String(micTrack?.label || "").trim();
    const micSettings = (typeof micTrack?.getSettings === "function" ? micTrack.getSettings() : {}) as MediaTrackSettings;
    if (micTrack) {
      micTrack.addEventListener("ended", () => {
        if (connectSeq !== liveConnectSeq || !liveActive) return;
        stopLiveConversation();
        showError("Microfone desconectado; reconectando no dispositivo padrão...");
        liveReconnectTimer = setTimeout(() => {
          liveReconnectTimer = null;
          if (!liveActive && !liveConnecting) {
            void startLiveConversation(true);
          }
        }, 1200);
      });
    }
    let micTotalFrames = 0;
    let micClipFrames = 0;
    let micEchoFrames = 0;
    let micAssistantFrames = 0;
    let micLastTelemetryAt = performance.now();

    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    liveOutputAudioContext = new AudioCtx();
    await liveOutputAudioContext.resume();
    if (connectSeq !== liveConnectSeq || !liveOutputAudioContext) return;

    liveAnalyser = liveOutputAudioContext.createAnalyser();
    liveAnalyser.fftSize = 128;
    liveAnalyser.smoothingTimeConstant = 0.78;
    orb.setAnalyser(liveAnalyser);

    try {
      liveInputAudioContext = new AudioCtx({ sampleRate: 16000 });
    } catch {
      liveInputAudioContext = new AudioCtx();
    }
    await liveInputAudioContext.resume();
    if (connectSeq !== liveConnectSeq || !liveInputAudioContext || !liveStream) return;

    liveSource = liveInputAudioContext.createMediaStreamSource(liveStream);

    // Canal de voz 100% direto e fiel (zero filtros Biquad/Compressor):
    // O WebRTC do Chrome aplica apenas o AEC3 (echoCancellation) e AGC2 nativos em C++;
    // manter o sinal livre de filtros preserva todas as consoantes (p, t, c, s, lh, nh) para a API de voz.
    liveHighpass = null;
    liveLowpass = null;
    liveCompressor = null;

    liveCaptureGuard = createAudioCaptureGuard({
      deviceLabel: micLabel,
      sampleRate: liveInputAudioContext.sampleRate,
      strictSpeechMute: isMicProtectedMode,
    });

    // Buffer menor em 16 kHz (1024 = 64 ms) garante resposta rápida de barge-in
    const bufferSize = liveInputAudioContext.sampleRate <= 24000 ? 1024 : 2048;
    liveProcessor = liveInputAudioContext.createScriptProcessor(bufferSize, 1, 1);
    liveInputSilencer = liveInputAudioContext.createGain();
    liveInputSilencer.gain.value = 0;

    const socketQuery = new URLSearchParams({ persona: activePersona });
    const duoCapture = duoCallActive;
    if (duoCapture) socketQuery.set("duo", "1");
    const socket = new WebSocket(`${LIVE_WS_URL}?${socketQuery.toString()}`);
    liveWs=socket;
    liveServerReady = false;
    let announcedLiveReady = false;
    let liveReadyFallback: ReturnType<typeof setTimeout> | null = null;

    liveWs.addEventListener("open", () => {
      if(liveWs!==socket) return;
      liveConnecting = false;
      liveActive = true;
      liveServerReady = false;
      renderDuoCallPanel();
      connectPreRollPcm.length = 0;
      voiceButtonEl.disabled = false;
      voiceButtonEl.classList.add("is-connecting");
      voiceButtonEl.classList.remove("is-listening");
      voiceButtonEl.setAttribute("aria-label", "Conectando ao canal de voz...");
      voiceButtonEl.setAttribute("title", "Conectando ao canal de voz (aguarde a inicialização)...");
      sendButtonEl.disabled = true;
      chatInputEl.disabled = true;
      if (currentAttachment) {
        chatInputEl.placeholder = "Arquivo pronto! Clique em Enviar ➔ ou fale comigo...";
      }
      orb.setState("thinking");
      statusEl.textContent = "conectando ao vivo...";
      statusEl.className = "state-connecting";

      // Fallback de segurança: se o servidor não enviar "ready" dentro de 10s,
      // sai do estado "thinking" para não travar a interface.
      liveReadyFallback = setTimeout(() => {
        if (!liveServerReady) {
          liveServerReady = true;
          renderDuoCallPanel();
          orb.setState("listening");
          statusEl.textContent = "ativo na voz";
          statusEl.className = "state-listening";
        }
      }, 10_000);
      try {
        socket.send(
          JSON.stringify({
            type: "audio_telemetry",
            device_label: micLabel,
            sample_rate: micSettings.sampleRate || liveInputAudioContext?.sampleRate || 16000,
            echo_cancellation: micSettings.echoCancellation ?? null,
            noise_suppression: micSettings.noiseSuppression ?? null,
            mic_protected: isMicProtectedMode,
          })
        );
      } catch {}
      if (typeof currentMusicTrack !== "undefined" && currentMusicTrack) {
        const playingNow = Boolean(isMusicPlaying || (musicAudioEl && !musicAudioEl.paused));
        syncMusicStateToBackend(playingNow, currentMusicTrack);
        try {
          socket.send(
            JSON.stringify({
              type: "music_state",
              playing: playingNow,
              client_id: getMusicClientId(),
              track: currentMusicTrack,
            })
          );
        } catch {}
      }
    });

    liveWs.addEventListener("message", (event) => {
      if(liveWs!==socket) return;
      const data = JSON.parse(event.data as string) as {
        type?: string;
        data?: string;
        text?: string;
        message?: string;
        query?: string;
        results?: WebSearchResultItem[];
        full_user?: string;
        full_assistant?: string;
        time?: string;
        seconds?: string;
        date?: string;
        action?: string;
        league?: string;
        target?: string;
        matches?: SportsMatchItem[];
      };

      holoWorkspace.message(data);
      if (duoCapture && data.type === "duo_transcript" && data.text) {
        void sendDuoMessage(data.text, null, true);
        return;
      }
      if(data.type==='persona_switch') {
        const next=(data as {persona?:string}).persona;
        if(next==='elo'||next==='jinx') void scheduleGracefulPersonaSwitch(next as Persona, activePersona);
        return;
      }
      if (data.type === "interrupted") {
        finalizeLiveStreaming();
        interruptLivePlayback();
        if (pendingPersonaSwitch) {
          const target = pendingPersonaSwitch;
          pendingPersonaSwitch = null;
          if (personaSwitchTimer !== null) {
            clearTimeout(personaSwitchTimer);
            personaSwitchTimer = null;
          }
          if (personaSwitchCheckTimer !== null) {
            clearTimeout(personaSwitchCheckTimer);
            personaSwitchCheckTimer = null;
          }
          void activatePersona(target, activePersona);
          return;
        }
      } else if (data.type === "audio" && data.data) {
        queueLivePcm(data.data);
      } else if (data.type === "text" && data.text) {
        streamLiveChunk("assistant", data.text);
      } else if (data.type === "user_transcription" && data.text) {
        triggerUserSpeechDucking();
        const fullText = typeof (data as { full_text?: unknown }).full_text === "string"
          ? String((data as { full_text?: string }).full_text)
          : undefined;
        streamLiveChunk("user", data.text, fullText);
      } else if (data.type === "chat_injected" && data.text) {
        finalizeLiveStreaming();
        appendMessage("assistant", data.text);
        if (chatPanelEl.classList.contains("is-collapsed")) {
          setChatPanelCollapsed(false, false);
        }
      } else if (data.type && (data.type.endsWith("_hud") || data.type.includes("morph") || data.type.startsWith("diary_") || data.type === "reset_orb") && data.type !== "agents_health_hud" && data.type !== "mcp_hud" && isDuplicateHudEvent(data.type, typeof getHudEventDedupKey === "function" ? getHudEventDedupKey(data as unknown as Record<string, unknown>) : data.type)) {
        return;
      } else if (data.type === "web_search_hud" && data.query && data.results) {
        showHolographicWebSearch(data.query, data.results);
      } else if (data.type === "time_hud" && data.time && data.seconds && data.date) {
        showHolographicClock(data.time, data.seconds, data.date);
      } else if (data.type === "file_action_effect") {
        const fxPayload = data as unknown as FileActionEffectPayload;
        actionEffects.emit(fxPayload);
        const fxAction = String(fxPayload.action || "");
        if (fxAction === "hardware_telemetry" || fxAction === "servers_telemetry") {
          if (fxPayload.event === "action.started") {
            showHardwareTelemetryScanner();
          } else if (fxPayload.event === "action.failed" && telemetryScannerActive) {
            clearAllHuds();
          }
        }
        if (fxPayload.event === "action.succeeded") {
          playSound("hud", 0.30);
        }
      } else if (data.type === "file_action_hud" && data.action && data.data) {
        if (data.action === "open_file" || data.action === "open_app" || data.action === "open_url") {
          showHolographicFileAction(data.action, data.data as unknown as FileActionData);
        }
      } else if (data.type === "sports_hud" && data.matches) {
        showHolographicScoreboard(data as unknown as SportsScoreboardPayload);
      } else if (data.type === "image_hud") {
        showHolographicImage(data as unknown as ImageHudData);
      } else if (data.type === "news_hud") {
        showHolographicNews(data as unknown as NewsHudData);
      } else if (data.type === "local_media_hud") {
        showHolographicLocalMedia(data as unknown as LocalMediaHudData);
      } else if (data.type === "smart_home_hud") {
        showHolographicSmartHome(data as unknown as SmartHomeHudData);
      } else if (data.type === "server_telemetry_hud") {
        showHolographicServerTelemetry(data as unknown as ServerTelemetryHudData);
      } else if (data.type === "top_ram_hud") {
        showHolographicTopRam(data as unknown as TopRamHudData);
      } else if (data.type === "agents_health_hud") {
        showHolographicAgentsHealth(data as unknown as AgentsHealthHudData);
      } else if (data.type === "guardian_security_hud") {
        showHolographicGuardianSecurity(data as unknown as GuardianSecurityHudData);
      } else if (data.type === "blackboard_hud") {
        showHolographicBlackboard(data as unknown as BlackboardHudData);
      } else if (data.type === "close_blackboard_hud") {
        closeHolographicBlackboard();
      } else if (data.type === "planetary_map_hud") {
        showHolographicPlanetaryMap(data as unknown as PlanetaryMapHudData);
      } else if (data.type === "close_planetary_map_hud") {
        closeHolographicPlanetaryMap();
      } else if (data.type === "planetary_map_zoom") {
        const pZoom = data as { action?: string; zoom?: number };
        adjustPlanetaryMapZoom(String(pZoom.action || "in"), typeof pZoom.zoom === "number" ? pZoom.zoom : undefined);
      } else if (data.type === "close_visual_hud") {
        closeHolographicProjections(typeof data.target === "string" ? data.target : "all");
      } else if (data.type === "planet_morph") {
        const pData = data as unknown as PlanetMorphPayload;
        if (!pData.planet || pData.planet === "normal" || pData.planet === "reset" || pData.planet === "orb") {
          resetOrbToNormal();
        } else {
          playSound("morph", 0.44);
          orb.setPlanetMorph(pData.planet || "terra", pData.duration || 30);
          showHolographicPlanet(pData);
        }
      } else if (data.type === "reset_orb") {
        resetOrbToNormal();
      } else if (data.type === "word_morph" && (data as { word?: string }).word) {
        const word = (data as { word: string }).word;
        const dur = ((data as { duration?: number }).duration) || 7;
        showHolographicWord(word, dur);
      } else if (data.type === "conatus_hud") {
        showHolographicConatus(data as unknown as ConatusHudData);
      } else if (data.type === "quota_telemetry_hud") {
        showHolographicQuotaTelemetry(data as unknown as QuotaTelemetryHudData);
      } else if (data.type === "subagent_hud") {
        showHolographicSubagent(data as unknown as SubagentHudData);
      } else if (data.type === "mcp_hud") {
        showHolographicMcpBridge(data as unknown as McpHudData);
      } else if (data.type === "diary_hud") {
        showHolographicDiaryHud(data as unknown as DiaryHudData);
        if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
          void fetchDiaryNotes();
        } else {
          void refreshDiaryBadgeSilently();
        }
      } else if (data.type === "diary_updated") {
        if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
          void fetchDiaryNotes();
        } else {
          void refreshDiaryBadgeSilently();
        }
      } else if (data.type === "diary_drawer_toggle") {
        const shouldOpen = (data as { open?: boolean }).open !== false;
        const cat = String((data as { category?: string; tab?: string }).category || (data as { tab?: string }).tab || "");
        const query = String((data as { query?: string; search_query?: string }).query || (data as { search_query?: string }).search_query || "");
        if (shouldOpen) {
          openDiaryDrawer(cat || undefined, query);
        } else {
          closeDiaryDrawer();
        }
      } else if (handleAgendaAndMuteWsEvent(data as unknown as Record<string, unknown>)) {
        // handled by internal agenda / automute engine
      } else if (data.type === "open_settings_panel") {
        if ((data as { open?: boolean }).open === false) {
          window.dispatchEvent(new CustomEvent("elo:close-settings", {
            detail: {
              save_changes: Boolean((data as { save_changes?: boolean }).save_changes),
              reason: String((data as { reason?: string }).reason || ""),
            },
          }));
        } else {
          const detail = {
            tab: String((data as { tab?: string }).tab || "general"),
            highlight: String((data as { highlight?: string }).highlight || ""),
            reason: String((data as { reason?: string }).reason || ""),
          };
          window.dispatchEvent(new CustomEvent("elo:open-settings", { detail }));
        }
      } else if (data.type === "settings_updated") {
        if (!isDuplicateHudEvent("settings_updated")) {
          window.dispatchEvent(new CustomEvent("elo:settings-synced", { detail: data }));
        }
      } else if (data.type === "doctor_report") {
        if (!isDuplicateHudEvent("doctor_report")) {
          const reportPayload = (data as { report?: unknown }).report;
          const shouldOpenPanel = Boolean((data as { open_panel?: boolean }).open_panel);
          if (reportPayload && typeof reportPayload === "object") {
            (window as unknown as { __eloLatestDoctorReport?: unknown }).__eloLatestDoctorReport = reportPayload;
            window.dispatchEvent(new CustomEvent("elo:doctor-report", { detail: reportPayload }));
            if (!shouldOpenPanel) {
              showHolographicDoctorReport(reportPayload as Record<string, unknown>);
            }
          }
        }
      } else if (data.type === "music_hud") {
        handleMusicHudEvent(data as unknown as MusicHudData);
      } else if (data.type === "song_title_hud") {
        const sData = data as unknown as { title?: string; artist?: string; duration?: number };
        showHolographicSongTitle(sData.title || "", sData.artist || "", sData.duration || 7);
      } else if (data.type === "camera_toggle") {
        const dObj = data as { action?: string; active?: boolean };
        const act = dObj.action || (dObj.active !== undefined ? (dObj.active ? "enable" : "disable") : "toggle");
        if (!isDuplicateHudEvent("camera_toggle", `camera_toggle:${act}`)) {
          if (act === "enable" || act === "open" || act === "start") {
            void startCameraMode();
          } else if (act === "disable" || act === "close" || act === "stop") {
            stopCameraMode();
          } else {
            toggleCameraMode();
          }
        }
      } else if (data.type === "screen_vision_toggle" || data.type === "vision_toggle") {
        const act = (data as { action?: string }).action || ((data as { active?: boolean }).active ? "start" : "stop");
        if (!isDuplicateHudEvent("screen_vision_toggle", `screen_vision_toggle:${act}`)) {
          if (act === "enable" || act === "open" || act === "start") {
            void startVisionMode();
          } else if (act === "disable" || act === "close" || act === "stop") {
            stopVisionMode();
          } else {
            toggleVisionMode();
          }
        }
      } else if (data.type === "mic_mode_toggle") {
        const rawProtected = (data as { protected?: boolean; active?: boolean }).protected ?? (data as { active?: boolean }).active;
        const act = (data as { action?: string }).action || (rawProtected === undefined ? "toggle" : (rawProtected ? "protected" : "open"));
        if (!isDuplicateHudEvent("mic_mode_toggle", `mic_mode_toggle:${act}`)) {
          if (act === "protected" || act === "enable" || act === "on") {
            applyMicProtectedMode(true, true);
          } else if (act === "open" || act === "disable" || act === "off") {
            applyMicProtectedMode(false, true);
          } else {
            applyMicProtectedMode(!isMicProtectedMode, true);
          }
        }
      } else if (data.type === "face_morph") {
        const active = Boolean((data as { active?: boolean; enable?: boolean }).active ?? (data as { enable?: boolean }).enable);
        (window as unknown as { setFaceMorph: (active: boolean) => void }).setFaceMorph(active);
      } else if (data.type === "weather_hud") {
        showHolographicWeather(data as unknown as WeatherHudData);
      } else if (data.type === "api_key_failover" && data.message) {
        errorEl.textContent = String(data.message);
        errorEl.style.opacity = "1";
        if (errorTimer) clearTimeout(errorTimer);
        errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 4_500);
      } else if (data.type === "audio_quality_warning" && data.message) {
        errorEl.textContent = String(data.message);
        errorEl.style.opacity = "1";
        if (errorTimer) clearTimeout(errorTimer);
        errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 6_000);
      } else if (data.type === "end_call") {
        scheduleGracefulEndCall();
      } else if (data.type === "tool_start") {
        finalizeLiveStreaming();
        applyState("executing");
      } else if (data.type === "live_reconnecting") {
        liveServerReady = false;
        renderDuoCallPanel();
        chatInputEl.disabled = true;
        sendButtonEl.disabled = true;
        connectPreRollPcm.length = 0;
        const nextModel = String((data as { model?: string }).model || "");
        const fallbackFrom = String((data as { fallback_from?: string }).fallback_from || "");
        errorEl.textContent = fallbackFrom && nextModel
          ? `Alternando voz Live para ${nextModel}...`
          : "Reconectando canal de voz silenciosamente...";
        errorEl.style.opacity = "1";
        if (errorTimer) clearTimeout(errorTimer);
        errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 3_500);
        orb.setState("thinking");
        statusEl.textContent = "reconectando...";
        statusEl.className = "state-connecting";
        voiceButtonEl.classList.add("is-connecting");
        voiceButtonEl.classList.remove("is-listening");
      } else if (data.type === "ready") {
        liveServerReady = true;
        renderDuoCallPanel();
        chatInputEl.disabled = false;
        sendButtonEl.disabled = false;
        liveAutoReconnectAttempts = 0;
        voiceButtonEl.classList.remove("is-connecting");
        voiceButtonEl.classList.add("is-listening");
        voiceButtonEl.setAttribute("aria-label", "Parar de falar");
        voiceButtonEl.setAttribute("title", "Parar de falar");
        if (connectPreRollPcm.length > 0) {
          for (const b64 of connectPreRollPcm) {
            try {
              socket.send(JSON.stringify({ type: "audio", data: b64 }));
            } catch {}
          }
          connectPreRollPcm.length = 0;
        }
        if (liveInputAudioContext?.state === "suspended") {
          void liveInputAudioContext.resume().catch(() => {});
        }
        if (liveOutputAudioContext?.state === "suspended") {
          void liveOutputAudioContext.resume().catch(() => {});
        }
        if (!duoCapture && !announcedLiveReady && !isAutoReconnect && !(data as { reconnected?: boolean }).reconnected) {
          announcedLiveReady = true;
          appendMessage("assistant", "Modo Live ligado. Pode falar comigo; clique no microfone para encerrar.");
        }
        if (liveReadyFallback) {
          clearTimeout(liveReadyFallback);
          liveReadyFallback = null;
        }
        try {
          socket.send(JSON.stringify({ type: "mic_mode_state", protected: isMicProtectedMode }));
        } catch {}
        finalizeLiveStreaming();
        applyState("listening");
        playSound("hud", 0.35);
      } else if (data.type === "turn_complete") {
        if(data.full_user)holoWorkspace.dismissCommand(String(data.full_user));
        flushLivePcmQueue(true, true);
        liveTurnStartedSpeech = false;
        finalizeLiveStreaming(data.full_user, data.full_assistant);
      } else if (data.type === "error") {
        liveFatalErrorReceived = true;
        finalizeLiveStreaming();
        const liveErrMsg = data.message || "Os servidores externos do Google Gemini atingiram o rate limit (sem cota no momento) ou estão sobrecarregados. O sistema do ULTRON está operando normalmente; aguarde ou troque a chave API no Painel.";
        showError(liveErrMsg);
        appendMessage("assistant", liveErrMsg);
        stopLiveConversation();
      }
    });

    liveWs.addEventListener("close", () => {
      if(liveWs!==socket) return;
      if (pendingPersonaSwitch) {
        // Encerramento esperado da conexão anterior para troca graciosa de persona.
        // Permite que o áudio restante no AudioContext toque até o fim sem corte seco.
        return;
      }
      if (liveActive) {
        const shouldAutoRecover = !liveFatalErrorReceived && liveAutoReconnectAttempts < 2;
        if (shouldAutoRecover) {
          const attempt = liveAutoReconnectAttempts + 1;
          stopLiveConversation();
          liveAutoReconnectAttempts = attempt;
          const delayMs = attempt === 1 ? 1000 : 2200;
          errorEl.textContent = `Conexão de voz oscilou; reconectando (${attempt}/2)...`;
          errorEl.style.opacity = "1";
          if (errorTimer) clearTimeout(errorTimer);
          errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 3_000);
          liveReconnectTimer = setTimeout(() => {
            liveReconnectTimer = null;
            void startLiveConversation(true);
          }, delayMs);
          return;
        }
        stopLiveConversation();
        showError("conversa Live encerrada");
      }
    });

    liveWs.addEventListener("error", () => {
      if(liveWs!==socket) return;
      showError("ponte Live indisponivel");
      stopLiveConversation();
    });

    liveProcessor.onaudioprocess = (event) => {
      if (!liveActive || liveWs?.readyState !== WebSocket.OPEN || !liveInputAudioContext) return;
      if (isMutedGlobally || (duoCapture && duoRequest)) return;

      const input = event.inputBuffer.getChannelData(0);
      const nowPerf = performance.now();
      const audioClockNow = liveOutputAudioContext ? liveOutputAudioContext.currentTime : 0;
      const assistantSpeaking =
        liveActiveSources.length > 0 &&
        (liveSpeechAudioEndTime <= 0 || audioClockNow < liveSpeechAudioEndTime + 0.012);
      const assistantOutputRms = assistantSpeaking ? measureLiveAssistantOutputRms() : 0;

      const guard = liveCaptureGuard;
      const decision = guard
        ? guard.processFrame({
            samples: input,
            assistantSpeaking,
            assistantOutputRms,
            nowMs: nowPerf,
          })
        : null;

      const rms = decision ? decision.rms : 0;
      const peak = decision ? decision.peak : 0;

      // Smart Barge-In: if user intentionally interrupts while assistant is speaking,
      // cut assistant audio playback immediately so speakers go silent!
      if (assistantSpeaking && decision?.bargeInActive) {
        interruptLivePlayback();
      }

      // Alexa-style Smart Ducking: atenua a música instantaneamente quando o usuário fala
      if (isMusicPlaying && musicAudioEl && !musicAudioEl.paused && decision?.isUserSpeech) {
        triggerUserSpeechDucking();
      }

      if (decision?.isUserSpeech) {
        liveLastUserSpeechAt = nowPerf;
      }

      micTotalFrames += 1;
      if (peak >= 0.98) micClipFrames += 1;
      // Apenas computa vazamento de eco se NÃO estiver em Modo Protegido (Anti Retorno Mic),
      // pois no modo protegido o áudio é zerado digitalmente (pcm=0) e não atinge o Gemini.
      const isPhysicallySuppressed = isMicProtectedMode || Boolean(decision?.suppressed);
      if (assistantSpeaking && !decision?.bargeInActive && !isPhysicallySuppressed) {
        micAssistantFrames += 1;
        if (rms > 0.080) micEchoFrames += 1;
      }
      if (nowPerf - micLastTelemetryAt >= 8000 && micTotalFrames >= 12) {
        const clipRate = micClipFrames / micTotalFrames;
        const echoLeak = !isPhysicallySuppressed && micAssistantFrames >= 20 && (micEchoFrames / micAssistantFrames) >= 0.60;
        if (clipRate >= 0.12 || echoLeak) {
          try {
            liveWs.send(
              JSON.stringify({
                type: "audio_telemetry",
                device_label: micLabel,
                clipping_rate: Number(clipRate.toFixed(3)),
                echo_leakage: echoLeak,
                mic_protected: isMicProtectedMode,
                sample_rate: liveInputAudioContext.sampleRate,
              })
            );
          } catch {}
        }
        micTotalFrames = 0;
        micClipFrames = 0;
        micEchoFrames = 0;
        micAssistantFrames = 0;
        micLastTelemetryAt = nowPerf;
      }

      const inputRate = liveInputAudioContext.sampleRate;
      const isWebcamBoost = Boolean(guard?.isWebcamMic);

      if (!liveServerReady) {
        // Armazena no buffer de conexão para não perder palavras caso o usuário fale durante o handshake
        const sourceSamples = decision ? decision.samples : input;
        const downsampled = inputRate === 16000 ? sourceSamples : downsampleBuffer(sourceSamples, inputRate, 16000);
        const pcm = floatTo16BitPCM(downsampled, isWebcamBoost);
        connectPreRollPcm.push(arrayBufferToBase64(pcm));
        if (connectPreRollPcm.length > 40) {
          connectPreRollPcm.shift();
        }
        return;
      }
      if (liveWs.bufferedAmount > 256_000) return;
      if (decision && decision.preRollFrames.length > 0) {
        for (const preFrame of decision.preRollFrames) {
          const preDown = inputRate === 16000 ? preFrame : downsampleBuffer(preFrame, inputRate, 16000);
          const prePcm = floatTo16BitPCM(preDown, isWebcamBoost);
          try {
            liveWs.send(
              JSON.stringify({
                type: "audio",
                data: arrayBufferToBase64(prePcm),
              })
            );
          } catch {
            return;
          }
        }
      }

      const sourceSamples = decision ? decision.samples : input;
      const downsampled = inputRate === 16000 ? sourceSamples : downsampleBuffer(sourceSamples, inputRate, 16000);
      const pcm = floatTo16BitPCM(downsampled, isWebcamBoost);
      try {
        liveWs.send(
          JSON.stringify({
            type: "audio",
            data: arrayBufferToBase64(pcm),
          })
        );
      } catch {
        // ignore transient socket closure
      }
    };

    let micChainHead: AudioNode = liveSource;
    if (liveHighpass) {
      micChainHead.connect(liveHighpass);
      micChainHead = liveHighpass;
    }
    if (liveLowpass) {
      micChainHead.connect(liveLowpass);
      micChainHead = liveLowpass;
    }
    if (liveCompressor) {
      micChainHead.connect(liveCompressor);
      micChainHead = liveCompressor;
    }
    micChainHead.connect(liveProcessor);
    liveProcessor.connect(liveInputSilencer);
    liveInputSilencer.connect(liveInputAudioContext.destination);
  } catch {
    liveConnecting = false;
    showError("nao consegui abrir o microfone");
    stopLiveConversation();
  } finally {
    voiceButtonEl.disabled = false;
    const isStillConnecting = Boolean(liveWs && liveWs.readyState === WebSocket.CONNECTING && connectSeq === liveConnectSeq);
    if (!liveActive && !isStillConnecting) {
      liveConnecting = false;
      voiceButtonEl.setAttribute("aria-label", "Falar por voz");
      voiceButtonEl.setAttribute("title", "Falar por voz");
    }
  }
}

function toggleVoiceInput(): void {
  if (liveActive || liveConnecting) {
    stopLiveConversation();
    return;
  }
  void startLiveConversation();
}

// ── Vision Mode (Screen Share em Tempo Real) ────────────────────────────────
let visionStream: MediaStream | null = null;
let visionCaptureInterval: ReturnType<typeof setInterval> | null = null;
let visionVideoEl: HTMLVideoElement | null = null;
let visionCanvasEl: HTMLCanvasElement | null = null;
let visionActive = false;
let visionStarting = false;

function showScreenPickerPrompt(): void {
  const existing = document.getElementById("screen-picker-prompt");
  if (existing) return;
  const promptEl = document.createElement("div");
  promptEl.id = "screen-picker-prompt";
  promptEl.className = "hud-screen-picker-banner";
  promptEl.innerHTML = `
    <div class="hud-screen-picker-dot"></div>
    <span class="hud-screen-picker-text">⚡ ULTRON VISÃO ÓPTICA: Clique aqui para escolher a tela ou janela que o ULTRON vai enxergar</span>
    <button type="button" class="hud-screen-picker-btn">Compartilhar Tela</button>
  `;
  promptEl.addEventListener("click", () => {
    promptEl.remove();
    void startVisionMode();
  });
  document.body.appendChild(promptEl);
  setTimeout(() => {
    promptEl.classList.add("is-visible");
  }, 20);
  setTimeout(() => {
    promptEl.remove();
  }, 14000);
}

async function startVisionMode(): Promise<void> {
  if (visionActive || visionStarting) return;
  if (cameraActive || cameraStarting) {
    stopCameraMode();
  }
  if (!navigator.mediaDevices?.getDisplayMedia) {
    showError("compartilhamento de tela indisponivel neste navegador");
    return;
  }

  visionStarting = true;
  try {
    // Solicita a tela diretamente para aproveitar o gesto do clique do usuário
    visionStream = await navigator.mediaDevices.getDisplayMedia({
      video: {
        frameRate: { ideal: 1, max: 2 },
        width: { max: 1280 },
        height: { max: 720 },
      },
      audio: false,
    });

    // Se o modo Live de voz não estiver ativo, inicia para abrir o canal Live
    if (!liveActive) {
      void startLiveConversation();
    }

    document.getElementById("screen-picker-prompt")?.remove();

    visionVideoEl = document.createElement("video");
    visionVideoEl.autoplay = true;
    visionVideoEl.playsInline = true;
    visionVideoEl.muted = true;
    visionVideoEl.srcObject = visionStream;
    await visionVideoEl.play();

    visionCanvasEl = document.createElement("canvas");
    const ctx = visionCanvasEl.getContext("2d");

    visionActive = true;
    playSound("execution", 0.35);
    if (visionButtonEl) {
      visionButtonEl.classList.add("is-active");
      visionButtonEl.setAttribute("title", "Desativar Modo Visão");
      visionButtonEl.setAttribute("aria-label", "Desativar Modo Visão");
    }
    if (visionIndicatorEl) {
      visionIndicatorEl.classList.remove("hidden");
    }

    const captureAndSendFrame = () => {
      if (!visionActive || !visionVideoEl || !visionCanvasEl || !ctx) return;
      if (visionVideoEl.videoWidth === 0 || visionVideoEl.videoHeight === 0) return;

      const maxW = 960;
      let w = visionVideoEl.videoWidth;
      let h = visionVideoEl.videoHeight;
      if (w > maxW) {
        h = Math.round((h * maxW) / w);
        w = maxW;
      }
      visionCanvasEl.width = w;
      visionCanvasEl.height = h;
      ctx.drawImage(visionVideoEl, 0, 0, w, h);

      const dataUrl = visionCanvasEl.toDataURL("image/jpeg", 0.65);
      const base64 = dataUrl.split(",")[1];
      if (base64 && liveWs && liveWs.readyState === WebSocket.OPEN) {
        liveWs.send(JSON.stringify({ type: "video_frame", data: base64 }));
      }
    };

    setTimeout(captureAndSendFrame, 500);
    visionCaptureInterval = setInterval(captureAndSendFrame, 1000);

    const videoTrack = visionStream.getVideoTracks()[0];
    if (videoTrack) {
      videoTrack.onended = () => {
        stopVisionMode();
      };
    }
  } catch (err: unknown) {
    console.warn("Compartilhamento de tela cancelado ou requer ativação:", err);
    const errStr = String(err);
    if (
      errStr.includes("activation") ||
      errStr.includes("gesture") ||
      errStr.includes("InvalidStateError") ||
      errStr.includes("NotAllowedError")
    ) {
      showScreenPickerPrompt();
    } else {
      stopVisionMode();
    }
  } finally {
    visionStarting = false;
  }
}

function stopVisionMode(): void {
  document.getElementById("screen-picker-prompt")?.remove();
  visionActive = false;
  visionStarting = false;
  if (visionCaptureInterval) {
    clearInterval(visionCaptureInterval);
    visionCaptureInterval = null;
  }
  if (visionStream) {
    visionStream.getTracks().forEach((t) => t.stop());
    visionStream = null;
  }
  if (visionVideoEl) {
    visionVideoEl.srcObject = null;
    visionVideoEl = null;
  }
  visionCanvasEl = null;

  if (liveWs && liveWs.readyState === WebSocket.OPEN) {
    try {
      liveWs.send(JSON.stringify({ type: "vision_stopped" }));
    } catch {
      // ignore
    }
  }

  if (visionButtonEl) {
    visionButtonEl.classList.remove("is-active");
    visionButtonEl.setAttribute("title", "Ativar Modo Visão (Compartilhar Tela)");
    visionButtonEl.setAttribute("aria-label", "Ativar Modo Visão (Compartilhar Tela)");
  }
  if (visionIndicatorEl) {
    visionIndicatorEl.classList.add("hidden");
  }
}

function toggleVisionMode(): void {
  if (visionActive) {
    stopVisionMode();
  } else {
    void startVisionMode();
  }
}

(window as unknown as {
  startVisionMode: typeof startVisionMode;
  stopVisionMode: typeof stopVisionMode;
  toggleVisionMode: typeof toggleVisionMode;
}).startVisionMode = startVisionMode;
(window as unknown as {
  startVisionMode: typeof startVisionMode;
  stopVisionMode: typeof stopVisionMode;
  toggleVisionMode: typeof toggleVisionMode;
}).stopVisionMode = stopVisionMode;
(window as unknown as {
  startVisionMode: typeof startVisionMode;
  stopVisionMode: typeof stopVisionMode;
  toggleVisionMode: typeof toggleVisionMode;
}).toggleVisionMode = toggleVisionMode;

// ── Camera Vision Mode (Visão Óptica Neural por Câmera / Webcam) ───────────────
let cameraStream: MediaStream | null = null;
let cameraCaptureInterval: ReturnType<typeof setInterval> | null = null;
let cameraCanvasEl: HTMLCanvasElement | null = null;
let cameraActive = false;
let cameraStarting = false;

async function startCameraMode(): Promise<void> {
  if (cameraActive || cameraStarting) return;
  if (visionActive || visionStarting) {
    stopVisionMode();
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    showError("câmera não suportada neste navegador");
    return;
  }

  cameraStarting = true;
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 640 },
        height: { ideal: 480 },
        facingMode: "user",
      },
      audio: false,
    });

    if (!liveActive) {
      void startLiveConversation();
    }

    if (cameraPipVideoEl) {
      cameraPipVideoEl.muted = true;
      cameraPipVideoEl.srcObject = cameraStream;
      await cameraPipVideoEl.play();
    }

    cameraCanvasEl = document.createElement("canvas");
    const ctx = cameraCanvasEl.getContext("2d");

    cameraActive = true;
    playSound("execution", 0.35);

    if (cameraButtonEl) {
      cameraButtonEl.classList.add("is-active");
      cameraButtonEl.setAttribute("title", "Desativar Câmera Óptica");
      cameraButtonEl.setAttribute("aria-label", "Desativar Câmera Óptica");
    }
    if (cameraPipContainerEl) {
      cameraPipContainerEl.classList.remove("hidden");
    }

    const captureAndSendCameraFrame = () => {
      if (!cameraActive || !cameraPipVideoEl || !cameraCanvasEl || !ctx) return;
      if (cameraPipVideoEl.videoWidth === 0 || cameraPipVideoEl.videoHeight === 0) return;

      const maxW = 640;
      let w = cameraPipVideoEl.videoWidth;
      let h = cameraPipVideoEl.videoHeight;
      if (w > maxW) {
        h = Math.round((h * maxW) / w);
        w = maxW;
      }
      cameraCanvasEl.width = w;
      cameraCanvasEl.height = h;
      ctx.drawImage(cameraPipVideoEl, 0, 0, w, h);

      const dataUrl = cameraCanvasEl.toDataURL("image/jpeg", 0.60);
      const base64 = dataUrl.split(",")[1];
      if (base64 && liveWs && liveWs.readyState === WebSocket.OPEN) {
        liveWs.send(JSON.stringify({ type: "camera_frame", data: base64 }));
      }
    };

    setTimeout(captureAndSendCameraFrame, 400);
    cameraCaptureInterval = setInterval(captureAndSendCameraFrame, 1000);

    const videoTrack = cameraStream.getVideoTracks()[0];
    if (videoTrack) {
      videoTrack.onended = () => {
        stopCameraMode();
      };
    }
  } catch (err) {
    console.warn("Acesso à câmera cancelado ou negado:", err);
    showError("câmera indisponível ou permissão negada");
    stopCameraMode();
  } finally {
    cameraStarting = false;
  }
}

function stopCameraMode(): void {
  cameraActive = false;
  cameraStarting = false;
  if (liveWs && liveWs.readyState === WebSocket.OPEN) {
    try {
      liveWs.send(JSON.stringify({ type: "camera_stopped" }));
    } catch {
      // ignore
    }
  }
  if (cameraCaptureInterval) {
    clearInterval(cameraCaptureInterval);
    cameraCaptureInterval = null;
  }
  if (cameraStream) {
    cameraStream.getTracks().forEach((t) => t.stop());
    cameraStream = null;
  }
  if (cameraPipVideoEl) {
    cameraPipVideoEl.srcObject = null;
  }
  cameraCanvasEl = null;

  if (cameraButtonEl) {
    cameraButtonEl.classList.remove("is-active");
    cameraButtonEl.setAttribute("title", "Ativar Câmera Óptica");
    cameraButtonEl.setAttribute("aria-label", "Ativar Câmera Óptica");
  }
  if (cameraPipContainerEl) {
    cameraPipContainerEl.classList.add("hidden");
  }
}

function toggleCameraMode(): void {
  if (cameraActive) {
    stopCameraMode();
  } else {
    void startCameraMode();
  }
}

(window as unknown as {
  startCameraMode: typeof startCameraMode;
  stopCameraMode: typeof stopCameraMode;
  toggleCameraMode: typeof toggleCameraMode;
}).startCameraMode = startCameraMode;
(window as unknown as {
  startCameraMode: typeof startCameraMode;
  stopCameraMode: typeof stopCameraMode;
  toggleCameraMode: typeof toggleCameraMode;
}).stopCameraMode = stopCameraMode;
(window as unknown as {
  startCameraMode: typeof startCameraMode;
  stopCameraMode: typeof stopCameraMode;
  toggleCameraMode: typeof toggleCameraMode;
}).toggleCameraMode = toggleCameraMode;

// ── WebSocket with auto-reconnect ──────────────────────────────────────────
let ws: WebSocket | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

function connect(): void {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  const previousSocket = ws;
  const socket = new WebSocket(`${WS_URL}?persona=${activePersona}`);
  ws = socket;
  previousSocket?.close();

  socket.addEventListener("open", () => {
    if (ws !== socket) return;
    setConnected(true);
    if (typeof currentMusicTrack !== "undefined" && currentMusicTrack && typeof syncMusicStateToBackend === "function") {
      syncMusicStateToBackend(isMusicPlaying, currentMusicTrack);
    }
  });

  socket.addEventListener("message", (event: MessageEvent) => {
    if (ws !== socket) return;
    try {
      const data = JSON.parse(event.data as string) as {
        persona?: Persona;
        state?: string;
        muted?: boolean;
        action?: string;
        type?: string;
        text?: string;
        message?: string;
        query?: string;
        results?: WebSearchResultItem[];
        time?: string;
        seconds?: string;
        date?: string;
        data?: Record<string, unknown>;
        league?: string;
        target?: string;
        matches?: SportsMatchItem[];
      };
      if (data.persona && data.persona !== activePersona) return;
      holoWorkspace.message(data);
      if (data.type === "chat_injected" && data.text) {
        appendMessage("assistant", data.text);
        if (chatPanelEl.classList.contains("is-collapsed")) {
          setChatPanelCollapsed(false, false);
        }
        return;
      }
      if (data.type && (data.type.endsWith("_hud") || data.type.includes("morph") || data.type.startsWith("diary_") || data.type === "reset_orb") && data.type !== "agents_health_hud" && data.type !== "mcp_hud" && isDuplicateHudEvent(data.type, typeof getHudEventDedupKey === "function" ? getHudEventDedupKey(data as unknown as Record<string, unknown>) : data.type)) {
        return;
      }
      if (data.type === "web_search_hud" && data.query && data.results) {
        showHolographicWebSearch(data.query, data.results);
        return;
      }
      if (data.type === "time_hud" && data.time && data.seconds && data.date) {
        showHolographicClock(data.time, data.seconds, data.date);
        return;
      }
      if (data.type === "file_action_effect") {
        const fxPayload = data as unknown as FileActionEffectPayload;
        actionEffects.emit(fxPayload);
        const fxAction = String(fxPayload.action || "");
        if (fxAction === "hardware_telemetry" || fxAction === "servers_telemetry") {
          if (fxPayload.event === "action.started") {
            showHardwareTelemetryScanner();
          } else if (fxPayload.event === "action.failed" && telemetryScannerActive) {
            clearAllHuds();
          }
        }
        if (fxPayload.event === "action.succeeded") {
          playSound("hud", 0.30);
        }
        return;
      }
      if (data.type === "file_action_hud" && data.action && data.data) {
        if (data.action === "open_file" || data.action === "open_app" || data.action === "open_url") {
          showHolographicFileAction(data.action, data.data as unknown as FileActionData);
        }
        return;
      }
      if (data.type === "sports_hud" && data.matches) {
        showHolographicScoreboard(data as unknown as SportsScoreboardPayload);
        return;
      }
      if (data.type === "image_hud") {
        showHolographicImage(data as unknown as ImageHudData);
        return;
      }
      if (data.type === "news_hud") {
        showHolographicNews(data as unknown as NewsHudData);
        return;
      }
      if (data.type === "local_media_hud") {
        showHolographicLocalMedia(data as unknown as LocalMediaHudData);
        return;
      }
      if (data.type === "smart_home_hud") {
        showHolographicSmartHome(data as unknown as SmartHomeHudData);
        return;
      }
      if (data.type === "server_telemetry_hud") {
        showHolographicServerTelemetry(data as unknown as ServerTelemetryHudData);
        return;
      }
      if (data.type === "top_ram_hud") {
        showHolographicTopRam(data as unknown as TopRamHudData);
        return;
      }
      if (data.type === "agents_health_hud") {
        showHolographicAgentsHealth(data as unknown as AgentsHealthHudData);
        return;
      }
      if (data.type === "guardian_security_hud") {
        showHolographicGuardianSecurity(data as unknown as GuardianSecurityHudData);
        return;
      }
      if (data.type === "blackboard_hud") {
        showHolographicBlackboard(data as unknown as BlackboardHudData);
        return;
      }
      if (data.type === "close_blackboard_hud") {
        closeHolographicBlackboard();
        return;
      }
      if (data.type === "planetary_map_hud") {
        showHolographicPlanetaryMap(data as unknown as PlanetaryMapHudData);
        return;
      }
      if (data.type === "close_planetary_map_hud") {
        closeHolographicPlanetaryMap();
        return;
      }
      if (data.type === "planetary_map_zoom") {
        const pZoom = data as { action?: string; zoom?: number };
        adjustPlanetaryMapZoom(String(pZoom.action || "in"), typeof pZoom.zoom === "number" ? pZoom.zoom : undefined);
        return;
      }
      if (data.type === "close_visual_hud") {
        closeHolographicProjections(typeof data.target === "string" ? data.target : "all");
        return;
      }
      if (data.type === "planet_morph") {
        const pData = data as unknown as PlanetMorphPayload;
        if (!pData.planet || pData.planet === "normal" || pData.planet === "reset" || pData.planet === "orb") {
          resetOrbToNormal();
          return;
        }
        playSound("morph", 0.44);
        orb.setPlanetMorph(pData.planet || "terra", pData.duration || 30);
        showHolographicPlanet(pData);
        return;
      }
      if (data.type === "reset_orb") {
        resetOrbToNormal();
        return;
      }
      if (data.type === "word_morph" && (data as { word?: string }).word) {
        const word = (data as { word: string }).word;
        const dur = ((data as { duration?: number }).duration) || 7;
        showHolographicWord(word, dur);
        return;
      }
      if (data.type === "conatus_hud") {
        showHolographicConatus(data as unknown as ConatusHudData);
        return;
      }
      if (data.type === "quota_telemetry_hud") {
        showHolographicQuotaTelemetry(data as unknown as QuotaTelemetryHudData);
        return;
      }
      if (data.type === "subagent_hud") {
        showHolographicSubagent(data as unknown as SubagentHudData);
        return;
      }
      if (data.type === "mcp_hud") {
        showHolographicMcpBridge(data as unknown as McpHudData);
        return;
      }
      if (data.type === "diary_hud") {
        showHolographicDiaryHud(data as unknown as DiaryHudData);
        if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
          void fetchDiaryNotes();
        } else {
          void refreshDiaryBadgeSilently();
        }
        return;
      }
      if (data.type === "diary_updated") {
        if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
          void fetchDiaryNotes();
        } else {
          void refreshDiaryBadgeSilently();
        }
        return;
      }
      if (data.type === "diary_drawer_toggle") {
        const shouldOpen = (data as { open?: boolean }).open !== false;
        const cat = String((data as { category?: string; tab?: string }).category || (data as { tab?: string }).tab || "");
        const query = String((data as { query?: string; search_query?: string }).query || (data as { search_query?: string }).search_query || "");
        if (shouldOpen) {
          openDiaryDrawer(cat || undefined, query);
        } else {
          closeDiaryDrawer();
        }
        return;
      }
      if (data.type === "chat_panel_toggle") {
        const act = String((data as { action?: string }).action || ((data as { collapsed?: boolean }).collapsed ? "collapse" : "expand")).toLowerCase();
        const shouldCollapse = act === "collapse" || act === "close" || act === "minimize" || Boolean((data as { collapsed?: boolean }).collapsed);
        setChatPanelCollapsed(shouldCollapse);
        return;
      }
      if (handleAgendaAndMuteWsEvent(data as unknown as Record<string, unknown>)) {
        return;
      }
      if (data.type === "open_settings_panel") {
        if ((data as { open?: boolean }).open === false) {
          window.dispatchEvent(new CustomEvent("elo:close-settings", {
            detail: {
              save_changes: Boolean((data as { save_changes?: boolean }).save_changes),
              reason: String((data as { reason?: string }).reason || ""),
            },
          }));
          return;
        }
        const detail = {
          tab: String((data as { tab?: string }).tab || "general"),
          highlight: String((data as { highlight?: string }).highlight || ""),
          reason: String((data as { reason?: string }).reason || ""),
        };
        window.dispatchEvent(new CustomEvent("elo:open-settings", { detail }));
        return;
      }
      if (data.type === "settings_updated") {
        if (!isDuplicateHudEvent("settings_updated")) {
          window.dispatchEvent(new CustomEvent("elo:settings-synced", { detail: data }));
        }
        return;
      }
      if (data.type === "doctor_report") {
        if (!isDuplicateHudEvent("doctor_report")) {
          const reportPayload = (data as { report?: unknown }).report;
          const shouldOpenPanel = Boolean((data as { open_panel?: boolean }).open_panel);
          if (reportPayload && typeof reportPayload === "object") {
            (window as unknown as { __eloLatestDoctorReport?: unknown }).__eloLatestDoctorReport = reportPayload;
            window.dispatchEvent(new CustomEvent("elo:doctor-report", { detail: reportPayload }));
            if (!shouldOpenPanel) {
              showHolographicDoctorReport(reportPayload as Record<string, unknown>);
            }
          }
        }
        return;
      }
      if (data.type === "music_hud") {
        handleMusicHudEvent(data as unknown as MusicHudData);
        return;
      }
      if (data.type === "song_title_hud") {
        const sData = data as unknown as { title?: string; artist?: string; duration?: number };
        showHolographicSongTitle(sData.title || "", sData.artist || "", sData.duration || 7);
        return;
      }
      if (data.type === "camera_toggle") {
        const camPayload = data as { action?: string; active?: boolean };
        const act = camPayload.action || (camPayload.active === true ? "enable" : camPayload.active === false ? "disable" : "toggle");
        if (!isDuplicateHudEvent("camera_toggle", `camera_toggle:${act}`)) {
          if (act === "enable" || act === "open" || act === "start") {
            void startCameraMode();
          } else if (act === "disable" || act === "close" || act === "stop") {
            stopCameraMode();
          } else {
            toggleCameraMode();
          }
        }
        return;
      }
      if (data.type === "screen_vision_toggle" || data.type === "vision_toggle") {
        const act = (data as { action?: string }).action || ((data as { active?: boolean }).active ? "start" : "stop");
        if (!isDuplicateHudEvent("screen_vision_toggle", `screen_vision_toggle:${act}`)) {
          if (act === "enable" || act === "open" || act === "start") {
            void startVisionMode();
          } else if (act === "disable" || act === "close" || act === "stop") {
            stopVisionMode();
          } else {
            toggleVisionMode();
          }
        }
        return;
      }
      if (data.type === "mic_mode_toggle") {
        const rawProtected = (data as { protected?: boolean; active?: boolean }).protected ?? (data as { active?: boolean }).active;
        const act = (data as { action?: string }).action || (rawProtected === undefined ? "toggle" : (rawProtected ? "protected" : "open"));
        if (!isDuplicateHudEvent("mic_mode_toggle", `mic_mode_toggle:${act}`)) {
          if (act === "protected" || act === "enable" || act === "on") {
            applyMicProtectedMode(true, true);
          } else if (act === "open" || act === "disable" || act === "off") {
            applyMicProtectedMode(false, true);
          } else {
            applyMicProtectedMode(!isMicProtectedMode, true);
          }
        }
        return;
      }
      if (data.type === "face_morph") {
        const active = Boolean((data as { active?: boolean; enable?: boolean }).active ?? (data as { enable?: boolean }).enable);
        (window as unknown as { setFaceMorph: (active: boolean) => void }).setFaceMorph(active);
        return;
      }
      if (data.type === "weather_hud") {
        showHolographicWeather(data as unknown as WeatherHudData);
        return;
      }
      if (data.type === "api_key_failover" && data.message) {
        errorEl.textContent = String(data.message);
        errorEl.style.opacity = "1";
        if (errorTimer) clearTimeout(errorTimer);
        errorTimer = setTimeout(() => { errorEl.style.opacity = "0"; }, 4_500);
        return;
      }
      if (data.type === "end_call") {
        scheduleGracefulEndCall();
        return;
      }
      if (data.action === "demo") {
        orb.triggerDemo();
        return;
      }
      if (data.state) {
        applyState(data.state as OrbState);
      }
      if (typeof data.muted === "boolean") {
        setMuted(data.muted);
      }
    } catch {
      // ignore malformed messages
    }
  });

  socket.addEventListener("close", () => {
    if (ws !== socket) return;
    setConnected(false);
    if (!liveActive) {
      applyState("idle");
    }
    scheduleReconnect();
  });

  socket.addEventListener("error", () => {
    if (ws !== socket) return;
    // error is always followed by close â€” handled there
    setConnected(false);
  });
}

let isClientUnloading = false;

function scheduleReconnect(): void {
  if (isClientUnloading || reconnectTimer) return;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    if (!isClientUnloading) {
      connect();
    }
  }, RECONNECT_INTERVAL_MS);
}

function teardownEloClient(): void {
  if (isClientUnloading) return;
  isClientUnloading = true;
  stopPersonaHandoffPlayback();
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  try {
    if (navigator.sendBeacon) {
      const payload = new Blob([JSON.stringify({ closed: true })], { type: "application/json" });
      navigator.sendBeacon("/api/app/client-closed", payload);
    }
  } catch {}
  try {
    stopLiveConversation();
  } catch {}
  try {
    stopVisionMode();
  } catch {}
  try {
    stopCameraMode();
  } catch {}
  try {
    stopMusic(true);
  } catch {}
  try {
    ws?.close();
    ws = null;
  } catch {}
  try {
    eloAudioCtx?.close();
    eloAudioCtx = null;
  } catch {}
  try {
    orb.destroy();
  } catch {}
}

window.addEventListener("pagehide", teardownEloClient);
window.addEventListener("beforeunload", teardownEloClient);

let memoryLoadId = 0;
async function loadRecentMemory(): Promise<void> {
  const requestedPersona = activePersona;
  const loadId = ++memoryLoadId;
  try {
    const res = await fetch(`/api/memory/recent?persona=${requestedPersona}`);
    if (!res.ok) return;
    const data = (await res.json()) as { turns?: { role: "user" | "assistant"; text: string }[] };
    if (requestedPersona !== activePersona || loadId !== memoryLoadId) return;
    if (Array.isArray(data.turns)) {
      conversationLogEl.innerHTML = "";
      for (const turn of data.turns) {
        appendMessage(turn.role, turn.text, null, true);
      }
    }
  } catch {
    // ignora silenciosamente se o endpoint não estiver pronto
  }
}

// ── Boot ───────────────────────────────────────────────────────────────────
setConnected(false);
applyState("idle");
setMuted(false);
void refreshStatus();
void loadRecentMemory();
void fetchAgendaOverview();
void refreshDiaryBadgeSilently();
connect();
muteButtonEl.addEventListener("click", () => {
  void toggleMuted();
});
micModeButtonEl?.addEventListener("click", () => {
  applyMicProtectedMode(!isMicProtectedMode, true);
});
updateMicModeUI();

personaToggleButtonEl?.addEventListener("click", () => {
  const next = activePersona === "elo" ? "jinx" : "elo";
  void activatePersona(next);
});
duoCallButtonEl?.addEventListener("click", () => {
  setDuoCall(!duoCallActive);
  if (topbarMoreEl?.open) {
    topbarMoreEl.open = false;
    topbarMoreSummaryEl?.focus();
  }
});
document.addEventListener("click", (event) => {
  if (topbarMoreEl?.open && !event.composedPath().includes(topbarMoreEl)) {
    const focusWasInside = topbarMoreEl.contains(document.activeElement);
    topbarMoreEl.open = false;
    if (focusWasInside) topbarMoreSummaryEl?.focus();
  }
});
duoCallCloseEl?.addEventListener("click", () => {
  setDuoCall(false);
  topbarMoreSummaryEl?.focus();
});
duoCallPanelEl?.querySelectorAll<HTMLButtonElement>("[data-duo-persona]").forEach((participant) => {
  participant.addEventListener("click", () => {
    const persona = participant.dataset.duoPersona;
    if (persona !== "elo" && persona !== "jinx" && persona !== "both") return;
    duoTarget = persona;
    renderDuoCallPanel();
  });
});
chatFormEl.addEventListener("submit", (event) => {
  event.preventDefault();
  void sendChatMessage(chatInputEl.value);
});
voiceButtonEl.addEventListener("click", toggleVoiceInput);
visionButtonEl?.addEventListener("click", toggleVisionMode);
visionStopBtnEl?.addEventListener("click", stopVisionMode);
cameraButtonEl?.addEventListener("click", toggleCameraMode);
cameraPipCloseEl?.addEventListener("click", stopCameraMode);
attachButtonEl?.addEventListener("click", () => {
  attachFileInputEl?.click();
});
attachFileInputEl?.addEventListener("change", () => {
  const file = attachFileInputEl.files?.[0];
  if (file) {
    setAttachment(file);
  }
});

// Drag and drop de arquivos no app
window.addEventListener("dragover", (e: DragEvent) => {
  e.preventDefault();
  if (e.dataTransfer) {
    e.dataTransfer.dropEffect = "copy";
  }
});

window.addEventListener("drop", (e: DragEvent) => {
  e.preventDefault();
  const file = e.dataTransfer?.files?.[0];
  if (file) {
    setAttachment(file);
    if (chatPanelEl.classList.contains("is-collapsed")) {
      setChatPanelCollapsed(false, false);
    }
  }
});

diaryButtonEl?.addEventListener("click", toggleDiaryDrawer);
diaryCloseBtnEl?.addEventListener("click", closeDiaryDrawer);
diaryDrawerOverlayEl?.addEventListener("click", closeDiaryDrawer);
diaryFolderBtnEl?.addEventListener("click", () => void openDiaryFolder());
diaryRefreshBtnEl?.addEventListener("click", () => void fetchDiaryNotes());
diaryBackBtnEl?.addEventListener("click", () => {
  if (diaryViewPaneEl) diaryViewPaneEl.classList.add("is-hidden");
});

agendaButtonEl?.addEventListener("click", toggleAgendaDrawer);
agendaCloseBtnEl?.addEventListener("click", closeAgendaDrawer);
agendaDrawerOverlayEl?.addEventListener("click", closeAgendaDrawer);
agendaRefreshBtnEl?.addEventListener("click", () => void fetchAgendaOverview());
agendaTabsEl?.addEventListener("click", (e) => {
  const btn = (e.target as HTMLElement).closest(".agenda-tab-btn") as HTMLButtonElement | null;
  if (!btn) return;
  const tab = (btn.dataset.agendaTab || "calendar") as "calendar" | "tasks" | "lists";
  setAgendaTab(tab);
});
initTabAutofit({
  ".agenda-tabs": () => {
    if (agendaDrawerEl && !agendaDrawerEl.classList.contains("is-closed")) {
      updateAgendaTabPill(null, true);
    }
  },
});
agendaCalPrevEl?.addEventListener("click", () => {
  agendaViewMonth -= 1;
  if (agendaViewMonth < 0) {
    agendaViewMonth = 11;
    agendaViewYear -= 1;
  }
  renderAgendaCalendar();
});
agendaCalNextEl?.addEventListener("click", () => {
  agendaViewMonth += 1;
  if (agendaViewMonth > 11) {
    agendaViewMonth = 0;
    agendaViewYear += 1;
  }
  renderAgendaCalendar();
});
agendaCalTodayEl?.addEventListener("click", () => {
  const todayIso = agendaData.today || new Date().toISOString().slice(0, 10);
  const [yy, mm] = todayIso.split("-").map((n) => parseInt(n, 10));
  if (yy && mm) {
    agendaViewYear = yy;
    agendaViewMonth = mm - 1;
  }
  agendaSelectedDateFilter = todayIso;
  if (agendaRemDateEl) agendaRemDateEl.value = todayIso;
  renderAgendaCalendar();
  renderAgendaReminders();
});
agendaCalClearFilterEl?.addEventListener("click", () => {
  agendaSelectedDateFilter = "";
  renderAgendaCalendar();
  renderAgendaReminders();
});
agendaReminderFormEl?.addEventListener("submit", (e) => {
  e.preventDefault();
  const title = agendaRemTitleEl?.value.trim() || "";
  const theme = agendaRemThemeEl?.value.trim() || "";
  const date = agendaRemDateEl?.value || "";
  const time = agendaRemTimeEl?.value || "";
  if (!title || !theme || !date || !time) return;
  if (agendaRemTitleEl) agendaRemTitleEl.value = "";
  void postAgendaAction("/api/agenda/reminder", {
    action: "create",
    title,
    theme,
    date,
    time,
  });
});
agendaTaskFormEl?.addEventListener("submit", (e) => {
  e.preventDefault();
  const title = agendaTaskTitleEl?.value.trim() || "";
  if (!title) return;
  const priority = agendaTaskPriorityEl?.value || "media";
  const due_date = agendaTaskDueEl?.value || "";
  if (agendaTaskTitleEl) agendaTaskTitleEl.value = "";
  void postAgendaAction("/api/agenda/task", {
    action: "create",
    title,
    priority,
    due_date,
  });
});
agendaListFormEl?.addEventListener("submit", (e) => {
  e.preventDefault();
  const list_name = agendaListNameEl?.value.trim() || "";
  if (!list_name) return;
  const items = agendaListInitialItemsEl?.value.trim() || "";
  if (agendaListNameEl) agendaListNameEl.value = "";
  if (agendaListInitialItemsEl) agendaListInitialItemsEl.value = "";
  void postAgendaAction("/api/agenda/list", {
    action: "create",
    list_name,
    items,
    allow_empty: true,
  });
});
diarySearchInputEl?.addEventListener("input", () => {
  diarySearchQuery = diarySearchInputEl.value;
  renderDiaryList();
});

diaryFilterChipsEl?.addEventListener("click", (e) => {
  const target = (e.target as HTMLElement).closest(".diary-chip") as HTMLButtonElement | null;
  if (!target) return;
  const cat = target.dataset.category || "all";
  switchDiaryCategory(cat);
});

function triggerEloVisualShockwave(targetEl: HTMLElement): void {
  const wave = document.createElement("div");
  wave.className = "elo-digital-shockwave";
  targetEl.appendChild(wave);
  setTimeout(() => {
    wave.remove();
  }, 550);
}

function setChatPanelCollapsed(collapsed: boolean, playSound = true): void {
  chatPanelEl.classList.toggle("is-collapsed", collapsed);
  if (!collapsed) chatPanelEl.classList.remove("has-unread-reply");
  chatToggleEl.setAttribute("aria-expanded", String(!collapsed));
  chatToggleEl.setAttribute(
    "aria-label",
    collapsed ? "Expandir painel de conversa" : "Minimizar conversa"
  );
  chatToggleEl.setAttribute(
    "title",
    collapsed ? "Expandir painel de conversa" : "Minimizar conversa"
  );
  if (playSound) playEloUiSound(collapsed ? "close" : "open");
}

function markUnreadReply(): void {
  if (chatPanelEl.classList.contains("is-collapsed")) {
    chatPanelEl.classList.add("has-unread-reply");
  }
}

chatToggleEl.addEventListener("click", () => {
  setChatPanelCollapsed(!chatPanelEl.classList.contains("is-collapsed"));
});

canvas.addEventListener("click", (e) => {
  const rect = canvas.getBoundingClientRect();
  const cx = rect.width / 2;
  const cy = rect.height / 2;
  const dx = e.clientX - rect.left - cx;
  const dy = e.clientY - rect.top - cy;
  const dist = Math.sqrt(dx * dx + dy * dy);
  if (dist < 160) {
    playEloUiSound("open");
    const wave = document.createElement("div");
    wave.className = "elo-digital-shockwave";
    wave.style.position = "fixed";
    wave.style.left = `${e.clientX}px`;
    wave.style.top = `${e.clientY}px`;
    document.body.appendChild(wave);
    setTimeout(() => wave.remove(), 550);
  }
});

chatPanelEl.addEventListener("click", (event) => {
  if (chatPanelEl.classList.contains("is-collapsed")) {
    if (event.target !== chatToggleEl && !chatToggleEl.contains(event.target as Node)) {
      chatToggleEl.click();
    }
  }
});

// Silence unused-import warning for showError â€” will be useful for future extensions
void showError;

(window as unknown as { setFaceMorph: (active: boolean) => void }).setFaceMorph = (active: boolean) => {
  isFaceActive = active;
  orb.setFaceMorph(active);
  actionEffects.setFaceMode(active);
  if (active) {
    playFaceMorphSound(0.95);
  } else {
    resetOrbToNormal();
  }
};

try {
  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.has("music_browser")) {
    setTimeout(() => void openMusicBrowserHud(), 350);
  }
  if (urlParams.has("face") || urlParams.has("morph")) {
    const trigger = () => {
      (window as unknown as { setFaceMorph: (active: boolean) => void }).setFaceMorph(true);
    };
    trigger();
    setTimeout(trigger, 150);
    setTimeout(trigger, 500);
    setTimeout(trigger, 1000);
  }
  const planetParam = urlParams.get("planet");
  if (planetParam && typeof orb !== "undefined" && typeof orb.setPlanetMorph === "function") {
    setTimeout(() => orb.setPlanetMorph(planetParam, 600), 350);
  }
} catch {
  // ignore
}


window.addEventListener("keydown", (event: KeyboardEvent) => {
  const targetEl = event.target as HTMLElement | null;
  const isEditableTarget = Boolean(
    targetEl &&
      (targetEl === chatInputEl ||
        targetEl === diarySearchInputEl ||
        targetEl.matches("input, textarea, select") ||
        targetEl.isContentEditable ||
        targetEl.closest("[contenteditable='true'], #agenda-drawer, #diary-drawer, .settings-drawer, .settings-modal"))
  );
  if (event.key === "Escape") {
    if (topbarMoreEl?.open) {
      topbarMoreEl.open = false;
      topbarMoreSummaryEl?.focus();
      return;
    }
    const settingsDrawer = document.getElementById("settings-drawer");
    if (settingsDrawer && !settingsDrawer.classList.contains("is-closed")) {
      window.dispatchEvent(new CustomEvent("elo:close-settings", { detail: { save: false } }));
      return;
    }
    if (agendaDrawerEl && !agendaDrawerEl.classList.contains("is-closed")) {
      closeAgendaDrawer();
      return;
    }
    if (diaryDrawerEl && !diaryDrawerEl.classList.contains("is-closed")) {
      closeDiaryDrawer();
      return;
    }
    if (visionActive) {
      stopVisionMode();
      return;
    }
    if (cameraActive) {
      stopCameraMode();
      return;
    }
    closeHolographicProjections("all");
    if (!isEditableTarget) {
      resetOrbToNormal();
    }
    return;
  }
  if (isEditableTarget || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "f" || event.key === "F") {
    (window as unknown as { setFaceMorph: (active: boolean) => void }).setFaceMorph(!isFaceActive);
    return;
  }
  if (event.key === "r" || event.key === "R") {
    resetOrbToNormal();
  }
});

window.addEventListener("elo:ui-panel-state", (ev: Event) => {
  const detail = (ev as CustomEvent<{ settings_open?: boolean; active_tab?: string; highlight?: string }>).detail;
  if (!detail || !liveWs || liveWs.readyState !== WebSocket.OPEN) return;
  try {
    liveWs.send(
      JSON.stringify({
        type: "ui_panel_state",
        settings_open: Boolean(detail.settings_open),
        active_tab: String(detail.active_tab || ""),
        highlight: String(detail.highlight || ""),
      })
    );
  } catch {
    // Ignore transient socket close
  }
});

initSettings(testAllLocalProviderKeys);
initFileActionApproval();
