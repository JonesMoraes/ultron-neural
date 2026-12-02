const providerNames = { openai: "OpenAI", anthropic: "Anthropic" };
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
  for (const provider of Object.keys(providerNames)) {
    const container = document.getElementById(`provider-key-bank-${provider}`);
    if (!container) continue;
    const bank = config?.reasoning?.[provider]?.key_bank || { total: 0, keys: [] };
    const card = document.createElement("section");
    card.className = "provider-key-bank";
    const heading = document.createElement("h4");
    heading.textContent = `${providerNames[provider]} • ${Number(bank.total) || 0} chave(s)`;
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
      label.textContent = `${entry.label || providerNames[provider]} · ${entry.masked || "••••"}${entry.active ? " · Ativa" : ""} · ${keyStatusLabel(entry.status)}`;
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
      action("Testar", "test", "Chave testada.");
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
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)
          || !parsed.providers || typeof parsed.providers !== "object" || Array.isArray(parsed.providers)) {
        throw new Error('O JSON precisa conter um objeto "providers".');
      }
      const supported = ["gemini", "openai", "anthropic"];
      if (Object.keys(parsed.providers).some(provider => !supported.includes(provider))) {
        throw new Error("O JSON contém um provedor não suportado.");
      }
      const providers = {};
      for (const provider of supported) {
        if (!(provider in parsed.providers)) continue;
        const entries = parsed.providers[provider];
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
