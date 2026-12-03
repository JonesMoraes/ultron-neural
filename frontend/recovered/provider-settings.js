const providerNames = { openai: "OpenAI", anthropic: "Anthropic" };
const testableProviders = new Set(["openai", "anthropic", "deepseek", "huggingface", "nvidia", "vercel", "openrouter", "groq"]);
const importFile = document.getElementById("provider-keys-json");
const importButton = document.getElementById("provider-keys-import-btn");
const importStatus = document.getElementById("provider-keys-status");

async function requestProviderApi(path, body) {
  const response = await fetch(path, {
    cache: "no-store",
    signal: AbortSignal.timeout(30000),
    ...(body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  const result = await response.json();
  if (!response.ok || result.ok === false) {
    const error = new Error(result.error || result.message || `Falha HTTP ${response.status}.`);
    error.payload = result;
    throw error;
  }
  return result;
}

function keyStatusLabel(status) {
  return status === "available" ? "Disponível"
    : status === "invalid" ? "Inválida"
      : status === "rate_limit" ? "Sem cota" : "Não testada";
}

function renderProviderBanks(config) {
  const banks = { ...(config?.provider_api_key_banks || {}) };
  for (const provider of Object.keys(providerNames)) {
    banks[provider] ||= config?.reasoning?.[provider]?.key_bank || { total: 0, keys: [] };
  }
  const genericContainer = document.getElementById("provider-key-bank-other");
  genericContainer?.replaceChildren();
  const providerOrder = ["openai", "anthropic", ...Object.keys(banks).filter(provider => !["openai", "anthropic"].includes(provider)).sort()];
  for (const provider of providerOrder) {
    const container = document.getElementById(`provider-key-bank-${provider}`) || genericContainer;
    if (!container) continue;
    const bank = banks[provider] || { total: 0, keys: [] };
    const card = document.createElement("section");
    card.className = "provider-key-bank";
    const heading = document.createElement("h4");
    const providerLabel = providerNames[provider] || provider.replace(/[_-]+/g, " ").replace(/\b\w/g, char => char.toUpperCase());
    heading.textContent = `${providerLabel} • ${Number(bank.total) || 0} chave(s)`;
    card.append(heading);

    const keys = Array.isArray(bank.keys) ? bank.keys : [];
    if (!keys.length) {
      const empty = document.createElement("p");
      empty.className = "settings-desc";
      empty.textContent = "Nenhuma chave importada ainda.";
      card.append(empty);
    }
    for (const entry of keys) {
      const row = document.createElement("div");
      row.className = "provider-key-row";
      const label = document.createElement("span");
      label.textContent = `${entry.label || providerLabel} · ${entry.masked || "••••"}${entry.active ? " · Ativa" : ""} · ${keyStatusLabel(entry.status)}`;
      row.append(label);

      const action = (title, route, successText) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "api-key-action-btn";
        button.textContent = title;
        button.addEventListener("click", async () => {
          if (route === "remove" && !window.confirm(`Remover ${entry.label || "esta chave"} do cofre?`)) return;
          button.disabled = true;
          try {
            const result = await requestProviderApi(`/api/config/provider-keys/${route}`, { provider, id: entry.id });
            if (result.config) renderProviderBanks(result.config);
            if (importStatus) importStatus.textContent = successText;
          } catch (error) {
            if (error.payload?.config) renderProviderBanks(error.payload.config);
            if (importStatus) importStatus.textContent = error.message || "Não foi possível concluir a ação.";
          } finally {
            button.disabled = false;
          }
        });
        row.append(button);
      };
      if (!entry.active) action("Ativar", "activate", "Chave ativada.");
      if (testableProviders.has(provider)) action("Testar", "test", "Chave testada.");
      action("Remover", "remove", "Chave removida.");
      card.append(row);
    }
    container.replaceChildren(card);
  }
}

async function refreshProviderConfig() {
  try {
    renderProviderBanks(await requestProviderApi("/api/config"));
  } catch (error) {
    if (importStatus) importStatus.textContent = error.message || "Não foi possível carregar o banco de chaves.";
  }
}

if (importButton && importFile && importStatus) {
  importButton.addEventListener("click", async () => {
    const file = importFile.files?.[0];
    if (!file) {
      importStatus.textContent = "Escolha um arquivo JSON para importar.";
      return;
    }
    if (!file.name.toLowerCase().endsWith(".json") || file.size > 1024 * 1024) {
      importStatus.textContent = "Selecione um arquivo .json de até 1 MiB.";
      importFile.value = "";
      return;
    }

    importButton.disabled = true;
    let requestBody = "";
    try {
      const parsed = JSON.parse(await file.text());
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("O JSON precisa ser um objeto de provedores.");
      }
      const sourceProviders = parsed.providers ?? parsed;
      if (!sourceProviders || typeof sourceProviders !== "object" || Array.isArray(sourceProviders)) {
        throw new Error('O JSON precisa listar os provedores na raiz ou em "providers".');
      }
      const providers = {};
      for (const [rawProvider, entries] of Object.entries(sourceProviders)) {
        const provider = ["google_gemini", "google-gemini"].includes(rawProvider.toLowerCase()) ? "gemini" : rawProvider.toLowerCase();
        if (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(provider)) throw new Error("Nome de provedor inválido.");
        if (Object.hasOwn(providers, provider)) throw new Error("O JSON repete um provedor por meio de nomes equivalentes.");
        if (!Array.isArray(entries)) throw new Error(`A lista de chaves ${provider} está inválida.`);
        providers[provider] = entries.map(entry => {
          if (typeof entry === "string") return entry;
          if (!entry || typeof entry !== "object" || Array.isArray(entry)) throw new Error("Uma entrada de chave está inválida.");
          const key = typeof entry.key === "string" ? entry.key : entry.api_key;
          if (typeof key !== "string" || (entry.label !== undefined && typeof entry.label !== "string")) {
            throw new Error("Uma chave ou rótulo está inválido.");
          }
          return { key, ...(entry.label ? { label: entry.label } : {}) };
        });
      }
      if (Object.keys(providers).length > 32) throw new Error("O JSON não pode conter mais de 32 provedores.");

      requestBody = JSON.stringify({ providers });
      importStatus.textContent = "Importando no cofre criptografado…";
      const response = await fetch("/api/config/provider-keys/import", {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: requestBody,
        signal: AbortSignal.timeout(30000),
      });
      const result = await response.json();
      if (!response.ok || result.ok === false) throw new Error(result.error || `Falha HTTP ${response.status}.`);
      renderProviderBanks(result.config);
      window.dispatchEvent(new CustomEvent("elo:config-updated", { detail: result.config }));
      importStatus.textContent = `Importação concluída: ${result.added} adicionada(s), ${result.duplicates} duplicada(s).`;
    } catch (error) {
      importStatus.textContent = error instanceof SyntaxError
        ? "O arquivo não contém JSON válido."
        : (error.message || "Não foi possível importar este JSON.");
    } finally {
      requestBody = "";
      importFile.value = "";
      importButton.disabled = false;
    }
  });
}

void refreshProviderConfig();
