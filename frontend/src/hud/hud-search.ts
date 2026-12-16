import { type HudCard, clearCardTimers } from "./hud-card";

export interface WebSearchResultItem {
  title?: string;
  link?: string;
  snippet?: string;
  domain?: string;
}

export function showHolographicWebSearch(hud: HudCard, query: string, results: WebSearchResultItem[]): void {
  const { container: hudSearchContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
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

  clearCardTimers(timers);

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
  timers.display = setTimeout(() => {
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

    timers.exit = setTimeout(() => {
      if (Array.isArray(searchHost.__searchAnimTimers)) {
        searchHost.__searchAnimTimers.forEach((id) => clearTimeout(id));
        searchHost.__searchAnimTimers = [];
      }
      hudSearchContainer.innerHTML = "";
    }, 700);
  }, 16000);
}
