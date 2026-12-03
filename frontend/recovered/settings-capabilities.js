const catalogRoot = document.getElementById("tool-capability-catalog");
const searchInput = document.getElementById("tool-capability-search");
const refreshButton = document.getElementById("tool-capability-refresh");
const statusNode = document.getElementById("tool-capability-status");
const listRoot = document.getElementById("tool-capability-list");
let catalogData = null;
let pendingLoad = null;

const stateLabels = {
  allowed: "Permitida",
  denied: "Bloqueada pela permissão",
  available: "Disponível nesta sessão",
  external: "Controlada pelo servidor MCP",
  blocked: "Bloqueada: sem categoria de permissão",
};

function renderCatalog() {
  if (!listRoot || !catalogData) return;
  const query = (searchInput?.value || "").trim().toLocaleLowerCase("pt-BR");
  const groups = new Map();
  for (const tool of catalogData.tools || []) {
    const text = `${tool.name} ${tool.description} ${tool.group_label}`.toLocaleLowerCase("pt-BR");
    if (query && !text.includes(query)) continue;
    if (!groups.has(tool.group_label)) groups.set(tool.group_label, []);
    groups.get(tool.group_label).push(tool);
  }

  const fragment = document.createDocumentFragment();
  for (const [label, tools] of groups) {
    const section = document.createElement("section");
    section.className = "tool-capability-group";
    const heading = document.createElement("h4");
    heading.textContent = `${label} · ${tools.length}`;
    section.append(heading);
    const list = document.createElement("ul");
    for (const tool of tools) {
      const item = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = tool.name;
      const state = document.createElement("span");
      state.className = `tool-capability-state is-${tool.state}`;
      state.textContent = stateLabels[tool.state] || "Estado desconhecido";
      item.append(title, state);
      if (tool.description) {
        const description = document.createElement("p");
        description.textContent = tool.description;
        item.append(description);
      }
      list.append(item);
    }
    section.append(list);
    fragment.append(section);
  }
  listRoot.replaceChildren(fragment);
  if (!groups.size) {
    const empty = document.createElement("p");
    empty.className = "settings-desc";
    empty.textContent = "Nenhuma função encontrada para essa busca.";
    listRoot.append(empty);
  }
  const visible = [...groups.values()].reduce((sum, tools) => sum + tools.length, 0);
  statusNode.textContent = `${visible} de ${catalogData.total} funções exibidas. As permissões são verificadas antes da chamada; MCPs também dependem do servidor estar habilitado.`;
}

async function loadCatalog() {
  if (pendingLoad) return pendingLoad;
  if (refreshButton) refreshButton.disabled = true;
  if (statusNode) statusNode.textContent = "Verificando funções e permissões…";
  pendingLoad = (async () => {
    try {
      const response = await fetch("/api/tool-policy/catalog", { cache: "no-store", signal: AbortSignal.timeout(15000) });
      const result = await response.json();
      if (!response.ok || result.ok === false || !Array.isArray(result.tools)) {
        throw new Error(result.error || `Falha HTTP ${response.status}.`);
      }
      catalogData = result;
      renderCatalog();
    } catch (error) {
      if (statusNode) statusNode.textContent = error?.message || "Não foi possível carregar o catálogo de funções.";
    } finally {
      pendingLoad = null;
      if (refreshButton) refreshButton.disabled = false;
    }
  })();
  return pendingLoad;
}

catalogRoot?.addEventListener("toggle", () => {
  if (catalogRoot.open && !catalogData) void loadCatalog();
});
searchInput?.addEventListener("input", renderCatalog);
refreshButton?.addEventListener("click", () => void loadCatalog());
