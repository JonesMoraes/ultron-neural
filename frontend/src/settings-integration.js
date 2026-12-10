import {
  activeIntegrationTab,
  bindIntegrationSave,
  integrationCategory,
  markIntegrationChange,
  refreshIntegrationSkills,
  skillConfigUpdates,
} from "./integration-management.js";

let currentConfig = null;
const mcpInput = document.getElementById("setting-mcp");
const soulInput = document.getElementById("setting-soul");
const jinxSoulInput = document.getElementById("setting-jinx-soul");

function setIntegrationCategory() {
  const category = activeIntegrationTab();
  for (const card of document.querySelectorAll("#mcp-connected-list [data-id]")) {
    card.hidden = integrationCategory(card.dataset.id || "") !== category;
  }
  for (const card of document.querySelectorAll("#mcp-repo-grid [data-preset-id]")) {
    card.hidden = integrationCategory(card.dataset.presetId || "") !== category;
  }
  const curated = document.querySelector(".mcp-repo-wrapper");
  const registry = document.querySelector(".mcp-registry-wrapper");
  if (curated) curated.hidden = false;
  if (registry) registry.hidden = category !== "mcp";
  const list = document.getElementById("mcp-connected-list");
  const empty = list?.querySelector("[data-integration-empty]");
  if (empty) empty.hidden = [...list.querySelectorAll("[data-id]")].some(card => !card.hidden);
}

document.getElementById("tab-panel-mcp")?.addEventListener("integration-category-changed", setIntegrationCategory);
document.getElementById("mcp-connected-list")?.addEventListener("change", event => {
  if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement) markIntegrationChange();
});
document.getElementById("mcp-repo-grid")?.addEventListener("change", () => markIntegrationChange());
document.getElementById("setting-mcp")?.addEventListener("input", () => markIntegrationChange());
document.getElementById("mcp-form-save-btn")?.addEventListener("click", event => {
  if (event.currentTarget.dataset.guided !== "true") window.setTimeout(markIntegrationChange, 0);
});
document.getElementById("mcp-form-delete-btn")?.addEventListener("click", () => window.setTimeout(markIntegrationChange, 0));

async function fetchConfig() {
  const response = await fetch("/api/config", { cache: "no-store", signal: AbortSignal.timeout(15000) });
  const config = await response.json();
  if (!response.ok || config.ok === false) throw new Error(config.error || "Não foi possível carregar as configurações.");
  currentConfig = config;
  refreshIntegrationSkills(config);
  return config;
}

bindIntegrationSave(async ({ services, skills }) => {
  const live = currentConfig || await fetchConfig();
  const payload = {};
  const editorUpdates = {};
  if (services) {
    try {
      const servers = JSON.parse(mcpInput?.value || "[]");
      if (!Array.isArray(servers)) throw new Error();
      payload.mcp_servers = servers;
    } catch {
      throw new Error("A configuração MCP precisa ser uma lista JSON válida.");
    }
  }
  if (skills) {
    Object.assign(editorUpdates, skillConfigUpdates({
      soul: soulInput?.value || live.soul,
      jinx_soul: jinxSoulInput?.value || live.jinx_soul,
    }));
    Object.assign(payload, skillConfigUpdates(live));
  }
  const response = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(15000),
  });
  const result = await response.json();
  if (!response.ok || result.ok !== true || !result.config) {
    throw new Error(result.error || "Não foi possível salvar as integrações.");
  }
  if (editorUpdates.soul !== undefined && soulInput) soulInput.value = editorUpdates.soul;
  if (editorUpdates.jinx_soul !== undefined && jinxSoulInput) jinxSoulInput.value = editorUpdates.jinx_soul;
  currentConfig = result.config;
  refreshIntegrationSkills(result.config);
  window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: result.config }));
});

window.addEventListener("elo:config-updated", event => {
  currentConfig = event.detail;
  if (currentConfig) refreshIntegrationSkills(currentConfig);
  setIntegrationCategory();
});
void fetchConfig().catch(error => {
  const status = document.getElementById("integration-save-status");
  if (status) status.textContent = error.message || "Não foi possível carregar as habilidades.";
});
setIntegrationCategory();
