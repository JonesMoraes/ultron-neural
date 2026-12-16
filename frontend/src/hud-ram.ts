import { clearCardTimers, type HudCard } from "./hud-card";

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

export interface TopRamHudData {
  type: string;
  server_name: string;
  title: string;
  subtitle: string;
  servers: TopRamServerItem[];
}

export function showHolographicTopRam(hud: HudCard, data: TopRamHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

  const servers = Array.isArray(data.servers) ? data.servers.filter(Boolean) : [];
  const card = document.createElement("div");
  card.className = "hud-top-ram-card";

  const serversHtml = servers.map(srv => {
    const procs = Array.isArray(srv.processes) ? srv.processes.filter(Boolean) : [];
    const procsHtml = procs.map((p, idx) => {
      const rankNum = idx + 1;
      const rankClass = rankNum === 1 ? "rank-1" : (rankNum === 2 ? "rank-2" : (rankNum === 3 ? "rank-3" : "rank-other"));
      return `
        <div class="hud-ram-row ${rankClass}">
          <div class="hud-ram-rank-badge">#${rankNum}</div>
          <div class="hud-ram-proc-col">
            <div class="hud-ram-proc-name" title="${escapeText(p.raw_cmd || p.name)}">${escapeText(p.name)}</div>
            <div class="hud-ram-proc-meta">PID ${escapeText(p.pid)} • ${escapeText(p.user)} • CPU: ${escapeText(p.cpu_percent)}%</div>
          </div>
          <div class="hud-ram-bar-col">
            <div class="hud-ram-val-wrap">
              <span class="hud-ram-mb">${escapeText(p.rss_mb)} MB</span>
              <span class="hud-ram-pct">${escapeText(p.mem_percent)}%</span>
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
          <span>${escapeText(srv.server_name)}</span>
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
        <span>${escapeText(data.title || "TOP 5 CONSUMO DE MEMÓRIA RAM")}</span>
      </div>
      <span class="hud-image-source-tag">${escapeText(data.server_name || "Servidor & Servidor")}</span>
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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 9500);
}
