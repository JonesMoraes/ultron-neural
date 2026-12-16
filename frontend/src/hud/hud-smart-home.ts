import { clearCardTimers, type HudCard } from "./hud-card";

interface SmartHomeDeviceItem {
  entity_id: string;
  name: string;
  state: string;
  rgb?: number[];
  brightness?: number;
}

export interface SmartHomeHudData {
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

export function showHolographicSmartHome(hud: HudCard, data: SmartHomeHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

  const isAlexa = data.device_type === "alexa";
  const isLight = data.device_type === "light";
  const badgeText = isAlexa ? "AUTOMAÇÃO INTELIGENTE" : (isLight ? "ILUMINAÇÃO RGB" : "CASA INTELIGENTE");
  const sourceTag = isAlexa ? "DISPOSITIVO LOCAL" : (isLight ? "HOME ASSISTANT" : "SISTEMA");
  const glowColor = typeof data.color === "string" && /^(?:#[a-f0-9]{3,8}|[a-z]+|(?:rgb|hsl)a?\([0-9.,% /]+\))$/i.test(data.color)
    ? data.color : (isAlexa ? "#00c3ff" : "rgb(var(--ui-255-208-0))");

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
  if (Array.isArray(data.devices) && data.devices.length > 0) {
    devicesHtml = `<div class="hud-smart-devices-grid">` + data.devices.filter(Boolean).map(d => {
      const isOn = d.state === "on";
      const devColor = Array.isArray(d.rgb) && d.rgb.length === 3 && d.rgb.every(Number.isFinite) ? `rgb(${d.rgb[0]}, ${d.rgb[1]}, ${d.rgb[2]})` : (isOn ? "rgb(var(--ui-255-208-0))" : "#555");
      return `
        <div class="hud-smart-dev-chip ${isOn ? 'is-on' : 'is-off'}">
          <span class="hud-smart-dev-dot" style="background: ${devColor}; box-shadow: ${isOn ? `0 0 8px ${devColor}` : 'none'};"></span>
          <span class="hud-smart-dev-name">${escapeText(d.name).replace('Aplicativo local Led ', '').replace('Led ', '')}</span>
          <span class="hud-smart-dev-status">${isOn ? `${escapeText(d.brightness)}%` : 'OFF'}</span>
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
        <div class="hud-smart-title" title="${escapeText(data.title)}">${escapeText(data.title)}</div>
        <div class="hud-smart-subtitle">${escapeText(data.subtitle)}</div>
        ${devicesHtml}
      </div>
    </div>
    <div class="hud-smart-home-footer">
      <div class="hud-smart-status-wrap">
        <span class="hud-smart-pulse-dot" style="background: ${glowColor};"></span>
        <span>${escapeText(data.status)}</span>
      </div>
      <span class="hud-smart-host-tag">Servidor • casa.example.invalid</span>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 7500);
}
