// Marketplace de Integrações (estilo Hermes/Manus) — 1 clique
// Catálogo curado servido por /api/mcp/presets e instalado via
// /api/mcp/presets/install (as credenciais vão para o cofre do ULTRON).
const mktColors = {
    "IA & Código": "#f59e0b", "Produtividade": "#3b82f6", "Dados": "#10b981",
    "Automação & Web": "#8b5cf6", "Pesquisa & Web": "#06b6d4",
    "Comunicação": "#ec4899", "Conhecimento": "#f97316", "Arquivos & Pastas": "#84cc16",
    "Repositórios & Código": "#f59e0b", "Observabilidade": "#ec4899",
};
let mktFilter = "all";
let mktQuery = "";
let mktPresets = [];
let mktPending = null;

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
        const color = mktColors[p.category] || "#f59e0b";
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
    return mktPresets.filter(preset => preset.installed !== true).map(preset => ({
        id: mktText(preset.id),
        name: mktText(preset.name),
        detail: mktText(preset.description || ""),
    }));
}

export function focusMarketplacePreset(id) {
    const preset = mktPresets.find(item => item.id === id);
    if (!preset) return null;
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

function closeCredentialDialog() {
    mktPending = null;
    const dialog = document.getElementById("marketplace-install-dialog");
    const fields = document.getElementById("marketplace-install-fields");
    if (dialog) dialog.classList.add("is-closed");
    if (fields) fields.innerHTML = "";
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

export function initMarketplace() {
    void refreshMarketplace();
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
                await installPreset(preset, env, null);
                closeCredentialDialog();
            } finally {
                confirm.disabled = false;
            }
        });
    }
}
