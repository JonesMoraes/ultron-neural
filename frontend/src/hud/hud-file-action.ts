import { type HudCard, clearCardTimers } from "./hud-card";

export interface FileActionData {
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

export function showHolographicFileAction(
  hud: HudCard,
  actionOrData: string | (FileActionData & { action?: string }),
  maybeData?: FileActionData
): void {
  const { container: hudFileActionContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudFileActionContainer) return;
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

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

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudFileActionContainer.innerHTML = "";
    }, 650);
  }, 6000);
}
