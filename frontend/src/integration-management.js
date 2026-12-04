import { installedSkills } from "./installed-skills.js";
import { focusMarketplacePreset, marketplaceSearchEntries } from "./marketplace.js";

const descriptions = {
  mcp: ["Servidores MCP", "Ferramentas de pesquisa, documentação e outros serviços configurados por MCP."],
  connectors: ["Conectores", "Serviços, contas e aparelhos vinculados ao ULTRON."],
  plugins: ["Plugins", "Extensões do ULTRON para o Codex e o navegador."],
};
const connectors = new Set([
  "whatsapp-mcp", "whatsapp-lukashaas", "whatsapp-fmflurry", "telegram-mcp",
  "google_workspace_mcp", "github-mcp", "second-brain", "home-assistant", "android-tv", "windows-bluetooth",
]);
const plugins = new Set(["openai-codex", "browser-agent-chrome"]);

export function integrationCategory(id) {
  if (plugins.has(id)) return "plugins";
  return connectors.has(id) ? "connectors" : "mcp";
}

const byId = id => document.getElementById(id);
const tabs = [...document.querySelectorAll("[data-integration-tab]")];
const serviceContent = byId("integration-service-content");
const servicePanels = Object.keys(descriptions).map(name => byId("integration-panel-" + name));
const skillsPanel = byId("integration-panel-skills");
const skillsList = byId("integration-skills-list");
const skillsSummary = byId("integration-skills-summary");
const manualActions = byId("integration-manual-actions");
const personaMenu = byId("integration-skill-persona");
const saveButton = byId("integration-save");
const status = byId("integration-save-status");
const soulFields = { elo: "soul", jinx: "jinx_soul" };
const skillNames = {
  "conexao-direta-aparelhos": "Conexão direta com aparelhos",
  "conversa-natural": "Conversa natural",
  "delegate-skills": "Delegação de tarefas",
  "document-to-action-items": "Tarefas de documentos",
  "grounded-citations": "Citações com fontes",
  humanizer: "Humanização de texto",
  "mantes-revisao-defensiva": "Revisão defensiva de código",
  "meeting-action-items": "Tarefas de reuniões",
  "planning-with-files": "Planejamento com arquivos",
  "rtk-terminal": "Saída compacta no terminal (RTK)",
  "skill-retrieval": "Consulta de habilidades",
  "weekly-review-planning": "Planejamento semanal",
};

let activeTab = "mcp";
let serviceDirty = false;
let saving = false;
let profiles;
const pendingSkills = { elo: new Map(), jinx: new Map() };

function hasSkillChanges() {
  return pendingSkills.elo.size > 0 || pendingSkills.jinx.size > 0;
}

function updateSave() {
  if (!saveButton) return;
  saveButton.disabled = saving || (!serviceDirty && !hasSkillChanges());
  if (!saveButton.disabled && status) status.textContent = "Há alterações para salvar.";
}

export function markIntegrationChange() {
  serviceDirty = true;
  updateSave();
}

export function hasServiceDraft() {
  return serviceDirty;
}

export function clearIntegrationDraft(message = "") {
  serviceDirty = false;
  for (const changes of Object.values(pendingSkills)) changes.clear();
  if (status) status.textContent = message;
  updateSave();
}

export function bindIntegrationSave(save) {
  async function run() {
    if (saving) return false;
    if (!serviceDirty && !hasSkillChanges()) return true;
    saving = true;
    if (serviceContent) serviceContent.inert = true;
    if (skillsPanel) skillsPanel.inert = true;
    updateSave();
    if (status) status.textContent = "Salvando integrações…";
    try {
      await save({ services: serviceDirty, skills: hasSkillChanges() });
      clearIntegrationDraft("Integrações salvas.");
      return true;
    } catch (error) {
      if (status) status.textContent = error.message;
      return false;
    } finally {
      saving = false;
      if (serviceContent) serviceContent.inert = false;
      if (skillsPanel) skillsPanel.inert = false;
      saveButton.disabled = !serviceDirty && !hasSkillChanges();
      renderSkills();
    }
  }
  saveButton?.addEventListener("click", run);
  return run;
}

export function activeIntegrationTab() {
  return activeTab;
}

function selectTab(name) {
  activeTab = name;
  for (const button of tabs) {
    const selected = button.dataset.integrationTab === name;
    button.classList.toggle("is-active", selected);
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
  }
  skillsPanel.hidden = name !== "skills";
  if (manualActions) manualActions.hidden = name !== "mcp";
  for (const panel of servicePanels) panel.hidden = panel.id !== "integration-panel-" + name;
  if (name === "skills") {
    renderSkills();
    return;
  }
  byId("integration-panel-" + name).append(serviceContent);
  const [title, description] = descriptions[name];
  const serviceTitle = byId("integration-service-title");
  const serviceDescription = byId("integration-service-description");
  const pluginCatalog = byId("integration-plugin-catalog");
  if (serviceTitle) serviceTitle.textContent = title;
  if (serviceDescription) serviceDescription.textContent = description;
  if (pluginCatalog) pluginCatalog.hidden = name !== "plugins";
  byId("tab-panel-mcp")?.dispatchEvent(new Event("integration-category-changed"));
}

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectTab(tab.dataset.integrationTab));
  tab.addEventListener("keydown", event => {
    const target = {
      ArrowLeft: (index + tabs.length - 1) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (target === undefined) return;
    event.preventDefault();
    tabs[target].click();
    tabs[target].focus();
  });
});

function skillPatterns(id) {
  const marker = "(^|\\n)<!-- ultron-skill:" + id + " -->\\n([\\s\\S]*?)\\n<!-- /ultron-skill:" + id + " -->(?=\\n|$)";
  const patterns = [new RegExp(marker, "g")];
  if (id === "conversa-natural") {
    patterns.push(/(^|\n)(## Conversa natural\n[\s\S]*?)(?=\n(?:<!--|## )|$)/g);
  } else if (id === "conexao-direta-aparelhos") {
    patterns.push(/(^|\n)<!-- elo-conexao-direta:inicio -->\n([\s\S]*?)\n<!-- elo-conexao-direta:fim -->(?=\n|$)/g);
    patterns.push(/(^|\n)(Para pedidos de pareamento Bluetooth, use windows-bluetooth::buscar_bluetooth[^\n]*)(?=\n|$)/g);
  } else {
    patterns.push(new RegExp("(^|\\n)(- (?:\\*\\*" + id + "\\*\\*\\.|" + id + ":)[^\\n]*)(?=\\n|$)", "g"));
  }
  return patterns;
}

function hasSkill(soul, id) {
  return skillPatterns(id).some(pattern => pattern.test(soul.replaceAll("\r\n", "\n")));
}

function setSkill(soul, persona, skill, enabled) {
  if (hasSkill(soul, skill.id) === enabled) return soul;
  const normalized = soul.replaceAll("\r\n", "\n");
  const key = "ultron.skill.instructions." + persona + "." + skill.id;
  if (enabled) {
    let instructions = skill.instructions;
    try {
      instructions = localStorage.getItem(key) || instructions;
    } catch {}
    return normalized.trimEnd() + "\n\n<!-- ultron-skill:" + skill.id + " -->\n" +
      instructions + "\n<!-- /ultron-skill:" + skill.id + " -->\n";
  }

  const removed = [];
  let next = normalized;
  for (const pattern of skillPatterns(skill.id)) {
    next = next.replace(pattern, (_match, _lead, contents) => {
      removed.push(contents.trim());
      return "";
    });
  }
  if (!next.trim()) throw new Error("Mantenha uma descrição básica do agente no painel SOUL.");
  try {
    const instructions = removed.join("\n\n");
    if (instructions && instructions !== skill.instructions) localStorage.setItem(key, instructions);
    else localStorage.removeItem(key);
  } catch {}
  return next;
}

export function skillConfigUpdates(config) {
  const updates = {};
  for (const [persona, field] of Object.entries(soulFields)) {
    if (!pendingSkills[persona].size) continue;
    let soul = config[field] || "";
    for (const skill of installedSkills) {
      const enabled = pendingSkills[persona].get(skill.id);
      if (enabled !== undefined) soul = setSkill(soul, persona, skill, enabled);
    }
    updates[field] = soul;
  }
  return updates;
}

export function refreshIntegrationSkills(config) {
  profiles = config;
  if (activeTab === "skills") renderSkills();
}

function renderSkills() {
  skillsList.replaceChildren();
  skillsSummary?.replaceChildren();
  if (!profiles) {
    const message = document.createElement("p");
    message.className = "settings-desc";
    message.textContent = "Carregando habilidades…";
    skillsSummary?.append(message);
    return;
  }
  const persona = personaMenu.value;
  const currentSoul = profiles[soulFields[persona]] || "";
  const items = installedSkills.map(skill => {
    const original = hasSkill(currentSoul, skill.id);
    const enabled = pendingSkills[persona].get(skill.id) ?? original;
    return { skill, original, enabled };
  });
  const activeCount = items.filter(item => item.enabled).length;
  for (const [state, label, value] of [
    ["ready", "Ativas", activeCount],
    ["off", "Pausadas", items.length - activeCount],
  ]) {
    const chip = document.createElement("span");
    chip.className = "integration-summary-chip";
    chip.dataset.state = state;
    const text = document.createElement("span");
    text.textContent = label;
    const number = document.createElement("strong");
    number.textContent = String(value);
    chip.append(text, number);
    skillsSummary?.append(chip);
  }
  for (const [isActive, groupName] of [[true, "Ativas"], [false, "Pausadas"]]) {
    const groupItems = items.filter(item => item.enabled === isActive);
    if (!groupItems.length) continue;
    const group = document.createElement("section");
    group.className = "integration-skill-group";
    const heading = document.createElement("h3");
    heading.className = "mcp-section-label";
    heading.textContent = `${groupName} · ${groupItems.length}`;
    group.append(heading);
    for (const { skill, original, enabled } of groupItems) {
    const card = document.createElement("div");
    card.className = "mcp-card integration-skill-card" + (enabled ? "" : " is-paused");
    const info = document.createElement("div");
    info.className = "mcp-card-info";
    const title = document.createElement("span");
    title.className = "mcp-card-name";
    title.textContent = skillNames[skill.id] || skill.id;
    const desc = document.createElement("p");
    desc.className = "settings-desc";
    desc.textContent = skill.description;
    info.append(title, desc);
    const toggle = document.createElement("label");
    toggle.className = "mcp-toggle-switch";
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = enabled;
    input.dataset.skillId = skill.id;
    input.setAttribute("role", "switch");
    input.setAttribute("aria-label", title.textContent);
    input.addEventListener("change", () => {
      if (input.checked === original) pendingSkills[persona].delete(skill.id);
      else pendingSkills[persona].set(skill.id, input.checked);
      card.classList.toggle("is-paused", !input.checked);
      status.textContent = "";
      updateSave();
      renderSkills();
    });
    const slider = document.createElement("span");
    slider.className = "mcp-toggle-slider";
    toggle.append(input, slider);
    card.append(info, toggle);
      group.append(card);
    }
    skillsList.append(group);
  }
}

personaMenu.addEventListener("change", renderSkills);
selectTab("mcp");

const searchForm = byId("integration-search-form");
const searchInput = byId("integration-search");
const searchResults = byId("integration-search-results");
const searchSummary = byId("integration-search-summary");
const searchList = byId("integration-search-list");
const categoryLabels = { mcp: "MCPs", skills: "Habilidades", connectors: "Conectores", plugins: "Plugins" };
const normalizeSearch = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
let resultKey = "";

function searchEntries() {
  const entries = [...byId("mcp-connected-list").querySelectorAll("[data-id]")].map(card => ({
    id: card.dataset.id,
    category: integrationCategory(card.dataset.id || ""),
    name: card.querySelector(".mcp-card-name").textContent,
    detail: card.querySelector(".integration-access-note")?.textContent || "",
  }));
  for (const card of byId("mcp-repo-grid").querySelectorAll("[data-preset-id]")) {
    entries.push({
      id: card.dataset.presetId,
      category: "plugins",
      name: card.querySelector(".mcp-repo-name").textContent,
      detail: card.querySelector(".mcp-repo-desc").textContent,
      preset: true,
    });
  }
  for (const card of byId("mcp-registry-grid")?.querySelectorAll("[data-registry-id]") || []) {
    entries.push({
      id: card.dataset.registryId,
      category: "mcp",
      name: card.querySelector(".mkt-card-name")?.textContent || card.dataset.registryId,
      detail: card.querySelector(".mkt-card-desc")?.textContent || "",
    });
  }
  for (const skill of installedSkills) {
    entries.push({
      id: skill.id,
      category: "skills",
      name: skillNames[skill.id] || skill.id,
      detail: skill.description,
    });
  }
  for (const preset of marketplaceSearchEntries()) {
    entries.push({
      id: preset.id,
      category: integrationCategory(preset.id),
      name: preset.name,
      detail: preset.detail,
      marketplace: true,
    });
  }
  return entries;
}

function showSearchEntry(entry) {
  const jsonView = byId("mcp-cards-view").style.display === "none";
  if (entry.category !== "skills" && jsonView) {
    try {
      if (!Array.isArray(JSON.parse(byId("setting-mcp").value))) throw new Error();
    } catch {
      if (status) status.textContent = "Corrija o JSON avançado antes de abrir um resultado de servidor.";
      byId("setting-mcp").focus();
      return;
    }
  }
  selectTab(entry.category);
  let target;
  if (entry.category === "skills") {
    const toggle = [...skillsList.querySelectorAll("[data-skill-id]")].find(item => item.dataset.skillId === entry.id);
    target = toggle?.closest(".integration-skill-card");
  } else {
    if (jsonView) byId("mcp-btn-toggle-json").click();
    if (entry.marketplace) {
      const catalog = byId("integration-add-section");
      if (catalog) catalog.open = true;
      target = focusMarketplacePreset(entry.id);
    } else {
      const filter = byId("mcp-attention-only");
      if (filter?.checked && !entry.preset) filter.click();
      const list = byId(entry.preset ? "mcp-repo-grid" : "mcp-connected-list");
      const dataKey = entry.preset ? "presetId" : "id";
      target = [...list.querySelectorAll(entry.preset ? "[data-preset-id]" : "[data-id]")].find(card => card.dataset[dataKey] === entry.id);
      const group = target?.closest("details");
      if (group) group.open = true;
    }
  }
  if (!target) return;
  target.tabIndex = -1;
  target.classList.add("integration-search-focus");
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: "nearest" });
}

export function updateIntegrationSearch() {
  const words = normalizeSearch(searchInput.value).split(" ").filter(Boolean);
  searchResults.hidden = !words.length;
  if (!words.length) {
    searchList.replaceChildren();
    resultKey = "";
    return;
  }
  const matches = searchEntries().filter(entry => {
    const content = normalizeSearch([entry.name, entry.id, entry.detail, categoryLabels[entry.category]].join(" "));
    return words.every(word => content.includes(word));
  });
  const key = JSON.stringify(matches.map(({ id, category, name, preset, marketplace }) => [id, category, name, preset, marketplace]));
  if (key === resultKey) return;
  resultKey = key;
  searchSummary.textContent = matches.length === 1 ? "1 resultado"
    : matches.length ? matches.length + " resultados" : "Nenhuma integração encontrada.";
  const items = matches.map(entry => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "settings-btn-inline integration-search-result";
    const name = document.createElement("span");
    name.textContent = entry.name;
    const category = document.createElement("small");
    category.textContent = categoryLabels[entry.category];
    button.append(name, category);
    button.addEventListener("click", () => showSearchEntry(entry));
    item.append(button);
    return item;
  });
  searchList.replaceChildren(...items);
}

searchInput.addEventListener("input", updateIntegrationSearch);
window.addEventListener("elo:marketplace-updated", updateIntegrationSearch);
searchInput.addEventListener("keydown", event => {
  if (event.key === "Escape" && searchInput.value) {
    event.preventDefault();
    event.stopPropagation();
    searchInput.value = "";
    updateIntegrationSearch();
  }
});
searchForm.addEventListener("submit", event => {
  event.preventDefault();
  searchList.querySelector("button")?.click();
});

export function connectorAccess(server, health) {
  if (!server.enabled || integrationCategory(server.id) !== "connectors") return null;
  // Config returns vault values masked. Check presence without displaying those values.
  const has = (...fields) => fields.every(field => Boolean(String(server.env?.[field] ?? "").trim()));
  switch (server.id) {
    case "home-assistant":
      if (!has("HOME_ASSISTANT_URL", "HOME_ASSISTANT_TOKEN")) {
        return ["missing", "Configuração pendente", "Cadastre o endereço e o token da central nas configurações do conector."];
      }
      return health === "ready"
        ? ["verified", "Central respondeu", "O último teste conseguiu listar as ferramentas da central."]
        : ["verify", "Conexão com a central a confirmar", "Teste o conector para verificar o acesso à central."];
    case "google_workspace_mcp":
      if (!has("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET")) {
        return ["missing", "OAuth pendente", "Configure as credenciais do Google antes de autorizar a conta."];
      }
      return ["verify", "Acesso Google a confirmar", "Peça ao ULTRON: Liste minhas agendas do Google."];
    case "second-brain":
      return server.url === "https://mcp.notion.com/mcp"
        ? ["configured", "Notion · OAuth", "Use a aba Segundo cérebro para gerenciar a autorização e sincronizar memórias."]
        : ["missing", "Conexão pendente", "Conecte sua conta Notion pela aba Segundo cérebro."];
    case "github-mcp":
      return has("GITHUB_PERSONAL_ACCESS_TOKEN")
        ? ["configured", "Token configurado", "Consulte um repositório privado para confirmar o acesso."]
        : ["verify", "Login GitHub a confirmar", "A primeira consulta pode abrir a autorização do GitHub no navegador."];
    case "telegram-mcp":
      return has("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION_STRING")
        ? ["configured", "Sessão configurada", "Peça ao ULTRON: Consulte minhas conversas do Telegram."]
        : ["missing", "Sessão Telegram pendente", "Confira a API e a sessão nas configurações do conector."];
    case "android-tv":
      return server.args.length < 2 || !server.args[1].trim()
        ? ["missing", "TV sem endereço configurado", "Localize a TV na rede e vincule o aparelho."]
        : ["verify", "Pareamento da TV a confirmar", "Peça ao ULTRON: Qual é o estado da TV?"];
    case "windows-bluetooth":
      return ["on-demand", "Vínculo por aparelho", "Peça ao ULTRON para buscar um aparelho Bluetooth quando precisar."];
    default:
      return ["verify", "Sessão WhatsApp a confirmar", "Consulte suas conversas. Se o aplicativo pedir, vincule a sessão pelo QR Code."];
  }
}
