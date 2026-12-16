import { clearCardTimers, type HudCard } from "./hud-card";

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

export interface ServerTelemetryHudData {
  type: string;
  target?: string;
  title: string;
  subtitle: string;
  servers: ServerTelemetryItem[];
  skip_scan?: boolean;
}

export function createTelemetryHud(hud: HudCard) {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState } = hud;

  let telemetryScanRevealTimer: ReturnType<typeof setTimeout> | null = null;
  let telemetryScanLockTimer: ReturnType<typeof setTimeout> | null = null;
  let telemetryScanStartedAt = 0;
  let telemetryScannerActive = false;

  function resetScan(): void {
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
  }

  function escapeTelemetryHtml(raw: unknown): string {
    return String(raw ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function dismissTelemetryHudCard(card: HTMLElement): void {
    clearCardTimers(timers);
    resetScan();
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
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

    timers.display = setTimeout(() => {
      dismissTelemetryHudCard(card);
    }, 12000);
  }

  function renderHardwareTelemetryDashboard(data: ServerTelemetryHudData): void {
    if (!hudMediaContainer) return;
    clearCardTimers(timers);
    resetScan();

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
                <span class="hud-hw-gauge-sub">${disk ? `${escapeTelemetryHtml(disk.free_gb)} GB livres de ${escapeTelemetryHtml(disk.total_gb)} GB` : "Armazenamento local"}</span>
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
                Disco ${escapeTelemetryHtml(disk.drive)} ${diskPct.toFixed(0)}% (${escapeTelemetryHtml(disk.free_gb)} GB livres)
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
      if (timers.display) clearTimeout(timers.display);
      timers.display = setTimeout(() => dismissTelemetryHudCard(card), delayMs);
    };
    card.addEventListener("mouseenter", () => {
      if (timers.display) {
        clearTimeout(timers.display);
        timers.display = null;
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

  return { showHardwareTelemetryScanner, showHolographicServerTelemetry, resetScan, isScanning: () => telemetryScannerActive };
}
