import { type HudCard, clearCardTimers, safeHudText, safeHudImageSource, safeHudWebUrl, setHudImageSource } from "./hud-card";

export interface ImageHudData {
  query?: string;
  image_url?: string;
  image_data_url?: string;
  thumbnail?: string;
  title?: string;
  source?: string;
  caption?: string;
  url?: string;
}

export interface NewsHudArticle {
  index?: number;
  title?: string;
  snippet?: string;
  source?: string;
  date?: string;
  url?: string;
  image?: string;
}

export interface NewsHudData {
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

export interface LocalMediaHudData {
  filename?: string;
  filepath?: string;
  file_type?: "image" | "pdf";
  thumbnail?: string;
  details?: string;
  opened?: boolean;
}

export function showHolographicImage(hud: HudCard, data: ImageHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.35);

  clearCardTimers(timers);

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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
      hudMediaContainer.classList.remove("is-large-view");
    }, 650);
  }, 9500);
}

export function showHolographicNews(hud: HudCard, data: NewsHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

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
      clearCardTimers(timers);
      if (hudMediaContainer) {
        hudMediaContainer.innerHTML = "";
        hudMediaContainer.classList.remove("is-large-view", "is-multi-news");
      }
    };

    const scheduleExit = (delayMs: number) => {
      if (timers.display) {
        clearTimeout(timers.display);
        timers.display = null;
      }
      timers.display = setTimeout(() => {
        shell.classList.add("is-exiting");
        timers.exit = setTimeout(() => {
          closeImmediate();
        }, 650);
      }, delayMs);
    };

    const closeBtn = shell.querySelector<HTMLButtonElement>(".hud-news-close-btn");
    closeBtn?.addEventListener("click", closeImmediate);
    shell.addEventListener("mouseenter", () => {
      if (timers.display) {
        clearTimeout(timers.display);
        timers.display = null;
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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}

export function showHolographicLocalMedia(hud: HudCard, data: LocalMediaHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudMediaContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
      hudMediaContainer.classList.remove("is-large-view");
    }, 650);
  }, isPdf ? 8000 : 9500);
}
