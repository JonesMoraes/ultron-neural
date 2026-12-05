// Marketplace de Integrações (estilo Hermes/Manus) — 1 clique
// Catálogo curado servido por /api/mcp/presets e instalado via
// /api/mcp/presets/install (as credenciais vão para o cofre do ULTRON).
const mktColors = {
    "IA & Código": "#b22222", "Produtividade": "#3b82f6", "Dados": "#10b981",
    "Automação & Web": "#8b5cf6", "Pesquisa & Web": "#06b6d4",
    "Comunicação": "#ec4899", "Conhecimento": "#b22222", "Arquivos & Pastas": "#84cc16",
    "Repositórios & Código": "#b22222", "Observabilidade": "#ec4899",
};
let mktFilter = "all";
let mktQuery = "";
let mktPresets = [];
let mktPending = null;
let mktPendingKind = "preset";
let registryResults = [];
let registryNextCursor = "";
let registryQuery = "";
let registryRequestId = 0;
let registrySearchTimer = null;
let registryInstalled = [];
let marketplaceEventsBound = false;

function mktText(value) {
    return String(value ?? "");
}

function mktStatus(message, tone) {
    const el = document.getElementById("marketplace-status");
    if (!el) return;
    el.textContent = mktText(message);
    el.dataset.tone = tone || "info";
}

function mktCategories() {
    return Array.from(new Set(mktPresets.map(p => p.category).filter(Boolean)))
        .sort((a, b) => a.localeCompare(b, "pt-BR"));
}

function renderMarketplaceFilters() {
    const filters = document.getElementById("marketplace-filters");
    if (!filters) return;
    filters.innerHTML = "";
    ["all"].concat(mktCategories()).forEach(category => {
        const chip = document.createElement("button");
        chip.className = "marketplace-chip" + (mktFilter === category ? " is-active" : "");
        chip.type = "button";
        chip.dataset.mktCategory = category;
        chip.textContent = category === "all" ? "Todos" : category;
        filters.appendChild(chip);
    });
}

export function renderMarketplace(presets) {
    mktPresets = presets || [];
    const grid = document.getElementById("marketplace-grid");
    const count = document.getElementById("marketplace-count");
    const empty = document.getElementById("marketplace-empty");
    if (!grid) return;
    if (count) count.textContent = String(mktPresets.length);
    renderMarketplaceFilters();

    const query = mktQuery.trim().toLowerCase();
    const filtered = mktPresets.filter(p => {
        if (mktFilter !== "all" && p.category !== mktFilter) return false;
        if (!query) return true;
        const haystack = [p.name, p.description, p.category, p.package, p.id]
            .filter(Boolean).join(" ").toLowerCase();
        return haystack.includes(query);
    });

    if (empty) empty.hidden = filtered.length > 0;
    grid.innerHTML = "";
    for (const p of filtered) {
        const card = document.createElement("div");
        card.className = "mkt-card";
        card.dataset.presetId = mktText(p.id);
        const icon = mktText(p.icon || "🔌");
        const color = mktColors[p.category] || "#b22222";
        const installed = p.installed === true;
        card.innerHTML = '<div class="mkt-card-head"><span class="mkt-icon" style="background:' + color + '22;color:' + color + ';"></span><span class="mkt-card-name"></span></div>'
            + '<p class="mkt-card-desc"></p>'
            + '<div class="mkt-card-meta"></div>'
            + '<div class="mkt-card-foot"><span class="mkt-tools-badge"></span><button class="mkt-install-btn' + (installed ? ' is-installed' : '') + '"' + (installed ? ' disabled' : '') + '></button></div>';
        card.querySelector(".mkt-icon").textContent = icon;
        card.querySelector(".mkt-card-name").textContent = mktText(p.name);
        card.querySelector(".mkt-card-desc").textContent = mktText(p.description || "");

        const meta = card.querySelector(".mkt-card-meta");
        const version = mktText(p.version || "");
        if (version) {
            const badge = document.createElement("span");
            badge.className = "mkt-meta-pill";
            badge.textContent = "v" + version;
            meta.appendChild(badge);
        }
        const secrets = Array.isArray(p.secret_env) ? p.secret_env : [];
        if (secrets.length) {
            const badge = document.createElement("span");
            badge.className = "mkt-meta-pill is-secret";
            badge.textContent = "🔑 " + secrets.length + (secrets.length > 1 ? " credenciais" : " credencial");
            badge.title = "Exige: " + secrets.join(", ");
            meta.appendChild(badge);
        }

        const badge = card.querySelector(".mkt-tools-badge");
        badge.textContent = p.tools_count ? p.tools_count + " tools" : "tools não verificadas";
        const btn = card.querySelector(".mkt-install-btn");
        btn.textContent = installed ? "✓ Instalado" : "+ Instalar";
        if (!installed) {
            btn.addEventListener("click", () => requestInstall(p, btn));
        }
        grid.appendChild(card);
    }
  window.dispatchEvent(new CustomEvent("elo:marketplace-updated"));
}

export function marketplaceSearchEntries() {
    const curated = mktPresets.filter(preset => preset.installed !== true).map(preset => ({
        id: mktText(preset.id),
        name: mktText(preset.name),
        detail: mktText(preset.description || ""),
    }));
    return curated.concat(registryResults.map(preset => ({
        id: mktText(preset.id), name: mktText(preset.name),
        detail: mktText(preset.description || ""),
    })));
}

export function focusMarketplacePreset(id) {
    const preset = mktPresets.find(item => item.id === id);
    if (!preset) {
        const registry = registryResults.find(item => item.id === id);
        if (!registry) return null;
        renderRegistry();
        return [...document.querySelectorAll("#mcp-registry-grid [data-registry-id]")]
            .find(card => card.dataset.registryId === id) || null;
    }
    mktFilter = "all";
    mktQuery = mktText(preset.name);
    const search = document.getElementById("marketplace-search");
    if (search) search.value = mktQuery;
    renderMarketplace(mktPresets);
    return [...document.querySelectorAll("#marketplace-grid [data-preset-id]")]
        .find(card => card.dataset.presetId === id) || null;
}

function openCredentialDialog(preset) {
    const dialog = document.getElementById("marketplace-install-dialog");
    const fields = document.getElementById("marketplace-install-fields");
    const title = document.getElementById("marketplace-install-title");
    if (!dialog || !fields) return;
    mktPending = preset;
    mktPendingKind = "preset";
    const review = document.getElementById("marketplace-install-review");
    const subtitle = document.getElementById("marketplace-install-subtitle");
    if (review) review.hidden = true;
    if (subtitle) subtitle.textContent = "Informe as credenciais exigidas. Elas ficam no cofre criptografado do ULTRON e nunca são exibidas em texto puro.";
    const secrets = Array.isArray(preset.secret_env) ? preset.secret_env : [];
    if (title) title.textContent = "Instalar " + mktText(preset.name);
    fields.innerHTML = "";
    secrets.forEach(name => {
        const group = document.createElement("div");
        group.className = "settings-form-group";
        const label = document.createElement("label");
        label.className = "settings-label";
        label.setAttribute("for", "mkt-env-" + name);
        label.textContent = name;
        const input = document.createElement("input");
        input.className = "settings-input";
        input.id = "mkt-env-" + name;
        input.type = "password";
        input.autocomplete = "off";
        input.placeholder = name;
        input.dataset.envName = name;
        group.appendChild(label);
        group.appendChild(input);
        fields.appendChild(group);
    });
    dialog.classList.remove("is-closed");
    const first = fields.querySelector("input");
    if (first) first.focus();
}

function openRegistryInstallDialog(entry) {
    const dialog = document.getElementById("marketplace-install-dialog");
    const fields = document.getElementById("marketplace-install-fields");
    const title = document.getElementById("marketplace-install-title");
    const review = document.getElementById("marketplace-install-review");
    const subtitle = document.getElementById("marketplace-install-subtitle");
    if (!dialog || !fields) return;
    mktPending = entry;
    mktPendingKind = "registry";
    const secretNames = Array.isArray(entry.secret_env) ? entry.secret_env : [];
    const envNames = [...(entry.required_env || []), ...secretNames]
        .filter((name, index, names) => names.indexOf(name) === index);
    if (title) title.textContent = "Revisar " + mktText(entry.name);
    if (subtitle) subtitle.textContent = "Esta entrada vem da comunidade e não foi verificada pelo ULTRON.";
    if (review) {
        const artifact = entry.transport === "stdio"
            ? mktText(entry.package) + "@" + mktText(entry.package_version || entry.version)
            : mktText(entry.url);
        review.textContent = [mktText(entry.source_label), "Versão: " + mktText(entry.version),
            "Transporte: " + mktText(entry.transport),
            (entry.transport === "stdio" ? "Pacote npm: " : "Endpoint HTTPS: ") + artifact,
            "Servidores de terceiros podem executar código ou receber as credenciais informadas."].join("\n");
        review.hidden = false;
    }
    fields.replaceChildren();
    envNames.forEach(name => {
        const group = document.createElement("div");
        group.className = "settings-form-group";
        const label = document.createElement("label");
        label.className = "settings-label";
        label.textContent = name + ((entry.required_env || []).includes(name) ? " · obrigatória" : " · opcional");
        const input = document.createElement("input");
        input.className = "settings-input";
        input.id = "mkt-env-" + name;
        input.type = secretNames.includes(name) ? "password" : "text";
        input.autocomplete = "off";
        input.placeholder = name;
        input.dataset.envName = name;
        label.htmlFor = input.id;
        group.append(label, input);
        fields.appendChild(group);
    });
    dialog.classList.remove("is-closed");
    fields.querySelector("input")?.focus();
}

function closeCredentialDialog() {
    mktPending = null;
    const dialog = document.getElementById("marketplace-install-dialog");
    const fields = document.getElementById("marketplace-install-fields");
    if (dialog) dialog.classList.add("is-closed");
    if (fields) fields.innerHTML = "";
    const review = document.getElementById("marketplace-install-review");
    if (review) review.hidden = true;
}

function requestInstall(preset, btn) {
    const secrets = Array.isArray(preset.secret_env) ? preset.secret_env : [];
    if (secrets.length) {
        openCredentialDialog(preset);
        return;
    }
    void installPreset(preset, {}, btn);
}

async function installPreset(preset, env, btn) {
    if (btn) {
        btn.textContent = "Instalando…";
        btn.disabled = true;
    }
    mktStatus("Instalando " + mktText(preset.name) + "…");
    try {
        const resp = await fetch("/api/mcp/presets/install", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: preset.id, env: env || {} }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || !data.ok) {
            mktStatus(data.error || "Não foi possível instalar este servidor MCP.", "error");
            if (btn) { btn.textContent = "+ Instalar"; btn.disabled = false; }
            return;
        }
        if (btn) {
            btn.textContent = "✓ Instalado";
            btn.classList.add("is-installed");
            btn.disabled = true;
        }
        const hasSecrets = Array.isArray(data.requires_env) && data.requires_env.length > 0;
        mktStatus(
            hasSecrets
                ? mktText(preset.name) + " instalado. Credenciais guardadas no cofre do ULTRON."
                : mktText(preset.name) + " instalado com sucesso.",
            "success"
        );
        await refreshMarketplace();
    } catch {
        mktStatus("Falha ao comunicar com o ULTRON.", "error");
        if (btn) { btn.textContent = "+ Instalar"; btn.disabled = false; }
    }
}

export async function refreshMarketplace() {
    try {
        const resp = await fetch("/api/mcp/presets", { cache: "no-store" });
        if (!resp.ok) return;
        const data = await resp.json();
        renderMarketplace(Array.isArray(data.presets) ? data.presets : []);
    } catch {
        mktStatus("Não foi possível carregar o catálogo do Marketplace.", "error");
    }
}

function registryStatus(message, tone = "info") {
    const element = document.getElementById("mcp-registry-status");
    if (!element) return;
    element.textContent = mktText(message);
    element.dataset.tone = tone;
}

function updateRegistryCategories() {
    const select = document.getElementById("mcp-registry-category");
    if (!select) return;
    const current = select.value;
    const categories = registryResults.map(entry => entry.category || "Outros")
        .filter((name, index, names) => names.indexOf(name) === index)
        .sort((a, b) => a.localeCompare(b, "pt-BR"));
    const signature = categories.join("|");
    if (select.dataset.signature === signature) return;
    select.dataset.signature = signature;
    select.replaceChildren(new Option("Todas as categorias", ""));
    categories.forEach(name => select.appendChild(new Option(name, name)));
    select.value = categories.includes(current) ? current : "";
}

function renderRegistry() {
    const grid = document.getElementById("mcp-registry-grid");
    const empty = document.getElementById("mcp-registry-empty");
    const nextButton = document.getElementById("mcp-registry-next");
    if (!grid) return;
    updateRegistryCategories();
    const category = document.getElementById("mcp-registry-category")?.value || "";
    const transport = document.getElementById("mcp-registry-transport")?.value || "";
    const visible = registryResults.filter(entry =>
        (!category || (entry.category || "Outros") === category) &&
        (!transport || (transport === "unsupported" ? !entry.install_supported : entry.transport === transport)));
    grid.replaceChildren();
    if (empty) empty.hidden = visible.length > 0 || registryResults.length === 0;
    if (nextButton) nextButton.hidden = !registryNextCursor;
    for (const entry of visible) {
        const installed = registryInstalled.includes(entry.id);
        const card = document.createElement("article");
        card.className = "mkt-card mcp-registry-card";
        card.dataset.registryId = entry.id;
        const head = document.createElement("div");
        head.className = "mkt-card-head";
        const icon = document.createElement("span");
        icon.className = "mkt-icon";
        icon.textContent = "🔎";
        const name = document.createElement("span");
        name.className = "mkt-card-name";
        name.textContent = mktText(entry.name);
        head.append(icon, name);
        const description = document.createElement("p");
        description.className = "mkt-card-desc";
        description.textContent = mktText(entry.description || "Sem descrição publicada.");
        const meta = document.createElement("div");
        meta.className = "mkt-card-meta";
        for (const value of ["v" + mktText(entry.version), mktText(entry.source_label), mktText(entry.transport)]) {
            const pill = document.createElement("span");
            pill.className = "mkt-meta-pill";
            pill.textContent = value;
            meta.appendChild(pill);
        }
        const artifact = document.createElement("p");
        artifact.className = "mkt-card-desc mcp-registry-artifact";
        artifact.textContent = (entry.transport === "stdio" ? "Pacote: " : "Endpoint: ") +
            (entry.transport === "stdio" ? mktText(entry.package) + "@" + mktText(entry.package_version || entry.version) : mktText(entry.url || entry.transport));
        const envNames = [...(entry.required_env || []), ...(entry.secret_env || [])]
            .filter((envName, index, names) => names.indexOf(envName) === index);
        if (envNames.length) {
            const credentials = document.createElement("p");
            credentials.className = "mkt-card-desc mcp-registry-artifact";
            credentials.textContent = "Variáveis declaradas: " + envNames.join(", ");
            card.appendChild(head);
            card.append(description, meta, artifact, credentials);
        } else card.append(head, description, meta, artifact);
        const support = document.createElement("p");
        support.className = "marketplace-status " + (entry.install_supported ? "is-supported" : "is-unsupported");
        support.textContent = entry.install_supported ? "Formato compatível; confirme os detalhes antes de instalar." : mktText(entry.unsupported_reason || "Formato ainda não compatível.");
        const footer = document.createElement("div");
        footer.className = "mkt-card-foot";
        const provenance = document.createElement("span");
        provenance.className = "mkt-tools-badge";
        provenance.textContent = installed ? "Adicionado ao ULTRON" : "Origem: Diretório MCP";
        const button = document.createElement("button");
        button.type = "button";
        button.className = "mkt-install-btn";
        button.textContent = installed ? "✓ Instalado" : entry.install_supported ? "+ Revisar e instalar" : "Indisponível";
        button.disabled = installed || !entry.install_supported;
        if (!button.disabled) button.addEventListener("click", () => openRegistryInstallDialog(entry));
        footer.append(provenance, button);
        card.append(support, footer);
        grid.appendChild(card);
    }
    if (empty && registryResults.length && !visible.length) empty.hidden = false;
}

async function searchRegistry(cursor = "", append = false) {
    const query = (document.getElementById("mcp-registry-search")?.value || "").trim();
    if (query.length < 3) {
        registryResults = [];
        registryNextCursor = "";
        renderRegistry();
        registryStatus("Digite pelo menos 3 caracteres. A busca consulta nomes do diretório oficial.");
        return;
    }
    const requestId = ++registryRequestId;
    registryStatus(append ? "Carregando mais resultados…" : "Pesquisando no Diretório MCP oficial…");
    try {
        const params = new URLSearchParams({ q: query });
        if (cursor) params.set("cursor", cursor);
        const response = await fetch("/api/mcp/registry/search?" + params.toString(), { cache: "no-store" });
        const data = await response.json().catch(() => ({}));
        if (requestId !== registryRequestId) return;
        if (!response.ok) throw new Error(data.error || "Não foi possível consultar o Diretório MCP.");
        const page = Array.isArray(data.servers) ? data.servers : [];
        const combined = append ? registryResults.concat(page) : page;
        registryResults = combined.filter((item, index, items) =>
            items.findIndex(other => other.name === item.name && other.version === item.version) === index);
        registryQuery = query;
        registryNextCursor = typeof data.next_cursor === "string" ? data.next_cursor : "";
        renderRegistry();
        registryStatus(registryResults.length ? `${registryResults.length} resultado(s). Confira a origem e o formato antes de instalar.` : "Nenhum servidor ativo encontrado nesta página.");
        window.dispatchEvent(new CustomEvent("elo:marketplace-updated"));
    } catch (error) {
        if (requestId !== registryRequestId) return;
        if (!append) registryResults = [];
        renderRegistry();
        registryStatus(error.message || "O Diretório MCP está indisponível no momento.", "error");
    }
}

async function installRegistryEntry(entry, env) {
    registryStatus("Instalando " + mktText(entry.name) + "…");
    try {
        const response = await fetch("/api/mcp/registry/install", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: entry.name, version: entry.version, env }),
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok || !data.ok) {
            registryStatus(data.error || "Não foi possível instalar este servidor.", "error");
            return false;
        }
        if (!registryInstalled.includes(entry.id)) registryInstalled.push(entry.id);
        renderRegistry();
        registryStatus(mktText(entry.name) + " instalado e habilitado. Use Testar no cartão para validar a conexão MCP.", "success");
        return true;
    } catch {
        registryStatus("Falha ao comunicar com o ULTRON durante a instalação.", "error");
        return false;
    }
}

async function loadRegistryInstalled() {
    try {
        const response = await fetch("/api/config", { cache: "no-store" });
        const data = await response.json();
        registryInstalled = (data.mcp_servers || []).filter(server =>
            String(server.id || "").startsWith("mcp-registry-")).map(server => server.id);
        renderRegistry();
    } catch {}
}

export function initMarketplace() {
    void refreshMarketplace();
    void loadRegistryInstalled();
    if (marketplaceEventsBound) return;
    marketplaceEventsBound = true;
    const filters = document.getElementById("marketplace-filters");
    if (filters) {
        filters.addEventListener("click", e => {
            const chip = e.target.closest("[data-mkt-category]");
            if (!chip) return;
            mktFilter = chip.dataset.mktCategory;
            renderMarketplace(mktPresets);
        });
    }
    const search = document.getElementById("marketplace-search");
    if (search) {
        search.addEventListener("input", () => {
            mktQuery = search.value || "";
            renderMarketplace(mktPresets);
        });
    }
    const refresh = document.getElementById("marketplace-refresh");
    if (refresh) {
        refresh.addEventListener("click", () => {
            mktStatus("Atualizando o catálogo…");
            void refreshMarketplace().then(() => mktStatus("Catálogo atualizado.", "success"));
        });
    }
    const close = document.getElementById("marketplace-install-close");
    if (close) close.addEventListener("click", closeCredentialDialog);
    const cancel = document.getElementById("marketplace-install-cancel");
    if (cancel) cancel.addEventListener("click", closeCredentialDialog);
    const confirm = document.getElementById("marketplace-install-confirm");
    if (confirm) {
        confirm.addEventListener("click", async () => {
            const preset = mktPending;
            if (!preset) return;
            const env = {};
            const fields = document.getElementById("marketplace-install-fields");
            if (fields) {
                fields.querySelectorAll("input[data-env-name]").forEach(input => {
                    const name = input.dataset.envName;
                    if (name && input.value.trim()) env[name] = input.value.trim();
                });
            }
            confirm.disabled = true;
            try {
                if (mktPendingKind === "registry") {
                    if (await installRegistryEntry(preset, env)) closeCredentialDialog();
                } else {
                    await installPreset(preset, env, null);
                    closeCredentialDialog();
                }
            } finally {
                confirm.disabled = false;
            }
        });
    }
    const registrySearch = document.getElementById("mcp-registry-search");
    const searchButton = document.getElementById("mcp-registry-search-button");
    const categoryFilter = document.getElementById("mcp-registry-category");
    const transportFilter = document.getElementById("mcp-registry-transport");
    const nextButton = document.getElementById("mcp-registry-next");
    if (registrySearch && !registrySearch.dataset.bound) {
        registrySearch.dataset.bound = "true";
        registrySearch.addEventListener("input", () => {
            if (registrySearchTimer) clearTimeout(registrySearchTimer);
            registrySearchTimer = setTimeout(() => void searchRegistry(), 450);
        });
        registrySearch.addEventListener("keydown", event => {
            if (event.key === "Enter") { event.preventDefault(); void searchRegistry(); }
        });
    }
    if (searchButton && !searchButton.dataset.bound) {
        searchButton.dataset.bound = "true";
        searchButton.addEventListener("click", () => void searchRegistry());
    }
    if (categoryFilter && !categoryFilter.dataset.bound) {
        categoryFilter.dataset.bound = "true";
        categoryFilter.addEventListener("change", renderRegistry);
    }
    if (transportFilter && !transportFilter.dataset.bound) {
        transportFilter.dataset.bound = "true";
        transportFilter.addEventListener("change", renderRegistry);
    }
    if (nextButton && !nextButton.dataset.bound) {
        nextButton.dataset.bound = "true";
        nextButton.addEventListener("click", () => {
            if (registryNextCursor && registryQuery === (registrySearch?.value || "").trim())
                void searchRegistry(registryNextCursor, true);
        });
    }
}
