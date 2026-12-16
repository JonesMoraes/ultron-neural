import { clearCardTimers, type HudCard } from "./hud-card";

interface AgentHealthItem {
  key: string;
  name: string;
  service: string;
  status: "ONLINE" | "FAIL";
  is_active: boolean;
}

export interface AgentsHealthHudData {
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

export interface GuardianSecurityHudData {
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

const agentsHealthMarkup = new WeakMap<Element, string>();
export function showHolographicAgentsHealth(hud: HudCard, data: AgentsHealthHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText } = hud;
  if (!hudMediaContainer) return;
  const existing = hudMediaContainer.querySelector<HTMLDivElement>('.hud-agents-health-card:not(.is-exiting)');
  if (!existing) {
    clearAllHuds();
    playSound("hud", 0.32);
  }

  clearCardTimers(timers);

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
          <span class="hud-agent-name">${escapeText(typeof a.name === "string" ? a.name : "Agente")}</span>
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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

export function showHolographicGuardianSecurity(hud: HudCard, data: GuardianSecurityHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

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
      <span>${escapeText(bannerText)}</span>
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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 10500);
}
