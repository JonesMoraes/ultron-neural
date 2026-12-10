import { renderKeySummary } from "./provider-key-summary.js";

const summaryReaders = new Map();
const testTriggers = new Map();

export function refreshExternalKeySummaries(config) {
  for (const [provider, refresh] of summaryReaders) {
    void refresh(config.reasoning?.[provider]?.has_key === true);
  }
}

/** @returns {Promise<import("./settings").SavedKeyTestResult[]>} */
export async function testAllLocalProviderKeys(repair = false) {
  const results = await Promise.all([...testTriggers].map(async ([provider, trigger]) =>
    await trigger(repair) ?? [{ provider, label: "Banco deste perfil", state: "unavailable" }],
  ));
  return results.flat();
}

const encoder = new TextEncoder();
const decoder = new TextDecoder();

async function bankDatabase() {
  const request = indexedDB.open("ultron-provider-keys", 1);
  request.onupgradeneeded = () => request.result.createObjectStore("banks");
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(new Error("Não foi possível abrir o banco de chaves local."));
  });
}

async function readBank(db, provider) {
  const request = db.transaction("banks").objectStore("banks").get(provider);
  const stored = await new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(new Error("Não foi possível ler as chaves salvas."));
  });
  if (!stored) return { entries: [], activeId: null };
  const data = await crypto.subtle.decrypt({ name: "AES-GCM", iv: stored.iv }, stored.key, stored.data);
  return { ...JSON.parse(decoder.decode(data)), encryptionKey: stored.key };
}

async function writeBank(db, provider, bank) {
  bank.encryptionKey ??= await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const plain = encoder.encode(JSON.stringify({ entries: bank.entries, activeId: bank.activeId, legacyTest: bank.legacyTest }));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, bank.encryptionKey, plain);
  const transaction = db.transaction("banks", "readwrite");
  transaction.objectStore("banks").put({ key: bank.encryptionKey, iv, data }, provider);
  await new Promise((resolve, reject) => {
    transaction.oncomplete = resolve;
    transaction.onabort = () => reject(new Error("Não foi possível gravar as chaves no perfil local."));
  });
}

async function api(path, body) {
  let response;
  let result;
  try {
    response = await fetch(path, {
      cache: "no-store",
      signal: AbortSignal.timeout(25000),
      ...(body && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
    result = await response.json();
  } catch {
    throw new Error("Não foi possível obter resposta do ULTRON.");
  }
  if (!response.ok || result.ok === false) {
    const message = { 401: "Chave recusada pelo provedor.", 403: "Acesso recusado pelo provedor.", 429: "O provedor atingiu o limite de requisições." }[response.status];
    const error = new Error(message || "O ULTRON não conseguiu concluir a operação.");
    error.httpStatus = response.status;
    throw error;
  }
  return result;
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

// Reuse the same bank controls and event handlers for every external provider.
const additionalProviders = [
  ["deepseek", "DeepSeek", "https://platform.deepseek.com/api_keys"],
  ["huggingface", "Hugging Face", "https://huggingface.co/settings/tokens"],
  ["nvidia", "NVIDIA", "https://build.nvidia.com/"],
  ["vercel", "Vercel AI Gateway", "https://vercel.com/dash/ai-gateway"],
];
const template = document.querySelector('[data-provider-keys="groq"]');
const priority = document.getElementById("setting-reasoning-priority");
const chat = document.getElementById("setting-chat-provider");
if (template && priority && chat) {
  let previous = template;
  for (const [id, name, url] of additionalProviders) {
    // The template and replacements are bundled application constants.
    const markup = template.outerHTML
      .replace("https://console.groq.com/keys", url)
      .replaceAll("groq", id)
      .replace("Gerar chave grátis no GroqCloud", "Gerenciar chaves")
      .replaceAll("GroqCloud", name)
      .replaceAll("Groq", name);
    previous.insertAdjacentHTML("afterend", markup);
    previous = previous.nextElementSibling;
    priority.add(new Option(name, id));
  }
  for (const option of priority.options) chat.add(new Option(option.text, option.value));
}

for (const section of document.querySelectorAll("[data-provider-keys]")) {
  const provider = section.dataset.providerKeys;
  if (provider === "openai" || provider === "anthropic") continue;
  const field = name => document.getElementById("setting-" + provider + "-" + name);
  const [key, label, save, test, status, list, summary, model, models] =
    ["key", "label", "save-key", "test-key", "test-status", "bank-list", "bank-summary", "model", "models"].map(field);

  function message(text, tone) {
    status.textContent = text;
    status.style.color = { error: "#f87171", success: "#4ade80", pending: "#b22222" }[tone] || "";
  }

  async function activate(value) {
    const { config } = await api("/api/config", { reasoning: { [provider]: { key: value } } });
    if (config?.reasoning?.[provider]?.has_key !== Boolean(value)) {
      throw new Error("O ULTRON não confirmou a alteração da chave ativa.");
    }
  }

  async function check(apiKey, showModels) {
    if (showModels) {
      models.hidden = true;
      models.replaceChildren();
      message("Testando chave…", "pending");
    }
    const result = await api("/api/config/reasoning/test-key", { provider, ...(apiKey && { api_key: apiKey }) });
    if (!Array.isArray(result.models)) throw new Error("O provedor não confirmou o teste.");
    if (!showModels) return;
    models.replaceChildren(new Option("Selecione um modelo", ""), ...result.models.map(
      ({ id, name }) => new Option(name && name !== id ? name + " (" + id + ")" : id, id),
    ));
    models.value = result.models.some(({ id }) => id === model.value.trim()) ? model.value.trim() : "";
    models.hidden = result.models.length === 0;
    message(result.models.length ? "Chave válida. Se escolher um modelo, clique em Salvar esta aba." : "Chave válida. O provedor não retornou modelos de texto.", "success");
  }

  function renderSummary(bank, hasActive) {
    const index = hasActive ? bank?.entries.findIndex(entry => entry.id === bank.activeId) ?? -1 : -1;
    const entry = index >= 0 ? bank.entries[index] : null;
    const active = !hasActive ? null : {
      label: entry ? entry.label || "Chave " + (index + 1) : "Chave configurada",
      masked: entry?.secret.length > 8 ? "••••" + entry.secret.slice(-4) : "",
    };
    renderKeySummary(provider, active, entry ? entry.lastTest : bank?.legacyTest);
  }

  function failedState(error) {
    return { 401: "invalid", 403: "invalid", 429: "limited" }[error.httpStatus] || "failed";
  }

  async function testKey(db, bank, configured, secret, showModels = true) {
    const entry = secret ? bank.entries.find(item => item.secret === secret) : null;
    const active = !secret && configured ? bank.entries.find(item => item.id === bank.activeId) : null;
    const stored = entry || active;
    function remember(state) {
      const result = { state, at: new Date().toISOString() };
      if (stored) stored.lastTest = result;
      else if (!secret && configured) bank.legacyTest = result;
      return stored || (!secret && configured);
    }
    let state = "ok";
    try {
      await check(secret, showModels);
    } catch (error) {
      state = failedState(error);
      throw error;
    } finally {
      if (remember(state)) {
        renderSummary(bank, configured);
        await writeBank(db, provider, bank);
      }
    }
  }

  function render(bank, hasActive) {
    renderSummary(bank, hasActive);
    const entries = [...bank.entries];
    const legacy = hasActive && !entries.some(entry => entry.id === bank.activeId);
    if (legacy) entries.unshift({ id: null, label: "Chave já configurada" });
    summary.textContent = entries.length === 1 ? "1 chave" : entries.length + " chaves";
    list.replaceChildren();
    if (!entries.length) {
      list.append(element("div", "api-key-bank-empty", "Nenhuma chave salva. Adicione uma chave acima."));
    }
    for (const [index, entry] of entries.entries()) {
      const active = hasActive && (legacy ? entry.id === null : entry.id === bank.activeId);
      const card = element("div", "api-key-card" + (active ? " is-active" : ""));
      const info = element("div", "api-key-info");
      const top = element("div", "api-key-top-row");
      const mask = entry.secret && entry.secret.length > 8 ? "••••" + entry.secret.slice(-4) : "••••••••";
      top.append(element("span", "api-key-label", entry.label || "Chave " + (index + 1)),
        element("span", "api-key-masked", mask));
      if (active) top.append(element("span", "api-key-active-badge", "Ativa"));
      const lastTest = entry.id === null ? bank.legacyTest : entry.lastTest;
      const state = { ok: "Válida", invalid: "Recusada", limited: "Sem cota", failed: "Falha no teste" }[lastTest?.state];
      if (state) {
        const badge = element("span", "integration-summary-chip", state);
        badge.dataset.state = lastTest.state;
        top.append(badge);
      }
      info.append(top);

      const actions = element("div", "api-key-actions");
      function action(title, css, handler) {
        const button = element("button", "api-key-action-btn " + css, title);
        button.type = "button";
        button.addEventListener("click", () => run(handler));
        actions.append(button);
      }
      if (!active) {
        action("Usar agora", "is-activate", async (db, latest, configured) => {
          const saved = latest.entries.find(item => item.id === entry.id);
          if (!saved) throw new Error("A chave já foi removida.");
          if (configured && !latest.activeId && !confirm("A chave já configurada será substituída. Confirma?")) return;
          await activate(saved.secret);
          latest.activeId = saved.id;
          await writeBank(db, provider, latest);
          message("Chave ativa no ULTRON.", "success");
        });
      }
      action("Testar", "", async (db, latest, configured) => {
        const saved = latest.entries.find(item => item.id === entry.id);
        if ((entry.id && !saved) || (!entry.id && (!configured || latest.activeId))) throw new Error("A chave já foi alterada.");
        await testKey(db, latest, configured, saved?.secret);
      });
      action("Remover", "is-danger", async (db, latest, configured) => {
        if ((entry.id && !latest.entries.some(item => item.id === entry.id)) ||
            (!entry.id && (!configured || latest.activeId))) throw new Error("A chave já foi alterada.");
        if (!confirm("Remover esta chave do ULTRON?")) return;
        if (configured && entry.id === latest.activeId) {
          await activate("");
          delete latest.legacyTest;
        }
        latest.entries = latest.entries.filter(item => item.id !== entry.id);
        if (entry.id === latest.activeId) latest.activeId = null;
        await writeBank(db, provider, latest);
        message("Chave removida.", "success");
      });
      card.append(info, actions);
      list.append(card);
    }
  }

  let busy = false;
  let currentOperation = Promise.resolve();
  let summaryRevision = 0;
  summaryReaders.set(provider, async hasActive => {
    if (busy) return;
    const revision = ++summaryRevision;
    if (!hasActive) {
      renderSummary(null, false);
      return;
    }
    let bank;
    let db;
    try {
      db = await bankDatabase();
      bank = await readBank(db, provider);
    } catch {
      // The active-key flag can still be shown if local history is unavailable.
    } finally {
      db?.close();
    }
    if (!busy && revision === summaryRevision) renderSummary(bank, hasActive);
  });

  function disableControls(disabled) {
    for (const control of [key, label, save, test, ...list.querySelectorAll("button")]) control.disabled = disabled;
  }

  async function run(operation, refreshConfig = true) {
    if (busy) return;
    busy = true;
    let finish;
    currentOperation = new Promise(resolve => { finish = resolve; });
    summaryRevision++;
    disableControls(true);
    try {
      return await navigator.locks.request("ultron-keys-" + provider, async () => {
        const db = await bankDatabase();
        try {
          const bank = await readBank(db, provider);
          let config = await api("/api/config");
          const configured = () => Boolean(config.reasoning?.[provider]?.has_key);
          if (!configured()) bank.activeId = null;
          render(bank, configured());
          disableControls(true);
          if (operation) {
            const result = await operation(db, bank, configured());
            if (refreshConfig) config = await api("/api/config");
            render(bank, configured());
            return result;
          }
        } finally {
          db.close();
        }
      });
    } catch (error) {
      message(error.name === "Error" ? error.message : "O banco de chaves está indisponível neste perfil.", "error");
    } finally {
      busy = false;
      disableControls(false);
      finish();
    }
  }

  section.addEventListener("toggle", () => {
    if (section.open) void run();
  });
  save.addEventListener("click", () => {
    const secret = key.value.trim();
    const nickname = label.value.trim();
    if (!secret || /[\s\x00-\x1f\x7f]/.test(secret)) {
      message("Cole uma chave válida do provedor.", "error");
      key.focus();
      return;
    }
    void run(async (db, bank, configured) => {
      let entry = bank.entries.find(item => item.secret === secret);
      if (entry) {
        if (nickname) entry.label = nickname;
      } else {
        entry = { id: crypto.randomUUID(), label: nickname, secret };
        bank.entries.push(entry);
      }
      await writeBank(db, provider, bank);
      key.value = "";
      label.value = "";
      if (!configured) {
        try {
          await activate(secret);
          bank.activeId = entry.id;
          await writeBank(db, provider, bank);
        } catch {
          message("Chave salva. Confira a ativação no banco de chaves.", "error");
          return;
        }
      }
      message("Chave salva.", "success");
    });
  });
  test.addEventListener("click", () => {
    const value = key.value.trim();
    void run((db, bank, configured) => {
      if (!value && !configured) throw new Error("Cole uma chave ou ative uma chave salva para testar.");
      return testKey(db, bank, configured, value);
    });
  });
  testTriggers.set(provider, async repair => {
    while (busy) await currentOperation;
    return run(async (db, bank, configured) => {
      const targets = bank.entries.map((entry, index) => ({
        id: entry.id, secret: entry.secret, label: entry.label || "Chave " + (index + 1),
        state: entry.lastTest?.state,
      }));
      if (configured && !bank.entries.some(entry => entry.id === bank.activeId)) {
        targets.push({ id: null, secret: undefined, label: "Chave configurada", state: bank.legacyTest?.state });
      }
      const results = [];
      for (const { id, secret, label, state: previous } of targets) {
        let state = previous;
        if (!repair || (previous && previous !== "ok")) {
          state = "ok";
          try {
            await testKey(db, bank, configured, secret, false);
          } catch (error) {
            state = failedState(error);
          }
        }
        if (state) results.push({ provider, id, label, state });
      }
      return results;
    }, false);
  });
  key.addEventListener("input", () => {
    models.hidden = true;
    message("");
  });
  models.addEventListener("change", () => {
    if (models.value) model.value = models.value;
  });
  if (section.open) void run();
}
