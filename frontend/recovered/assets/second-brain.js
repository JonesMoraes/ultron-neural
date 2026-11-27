import { hasServiceDraft } from "./integration-management.js";

const form = document.getElementById("second-brain-form");
const field = id => document.getElementById("second-brain-" + id);
const [repo, token, auto, connect, sync, disconnect, status, link] =
  ["repo", "token", "auto", "connect", "sync", "disconnect", "status", "link"].map(field);
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8", { fatal: true });
const formatDate = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const defaultRepo = "JonesMoraes/segundo-cerebro";
const managed = "<!-- ultron:approved-memory -->\n";
const secretPattern = /github_pat_[\w]+|gh[pousr]_[A-Za-z0-9]{12,}|AIza[\w-]{20,}|sk-[\w-]{20,}|-----BEGIN [^-]*PRIVATE KEY-----|(?:senha|password|token|api[_ -]?key)\s*[:=]\s*\S+/i;
let binding;
let nativeLinked = false;
let busy = false;

function repositoryName(input) {
  const value = input.trim().replace(/^https:\/\/github\.com\//i, "").replace(/\/$/, "");
  if (!/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9_.-]{1,100}$/.test(value) || /\/\.{1,2}$/.test(value)) {
    throw new Error("Informe o repositório no formato proprietário/nome.");
  }
  return value;
}

async function vault(mode, action) {
  const opening = indexedDB.open("ultron-second-brain", 1);
  opening.onupgradeneeded = () => opening.result.createObjectStore("link");
  const db = await new Promise((resolve, reject) => {
    opening.onsuccess = () => resolve(opening.result);
    opening.onerror = () => reject(new Error("Não foi possível abrir o armazenamento local do vínculo."));
  });
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction("link", mode);
      const request = action(transaction.objectStore("link"));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onabort = () => reject(new Error("Não foi possível concluir a gravação local do vínculo."));
    });
  } finally {
    db.close();
  }
}

function readLink() {
  return vault("readonly", store => store.get("binding"));
}
function saveLink(record) {
  return vault("readwrite", store => record ? store.put(record, "binding") : store.delete("binding"));
}
async function newLink(name, id, apiToken, automatic) {
  const key = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, encoder.encode(apiToken));
  return { name, id, automatic, key, iv, data };
}
async function linkedToken(record) {
  return decoder.decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv: record.iv }, record.key, record.data));
}

async function localJson(path, body) {
  const response = await fetch(path, {
    cache: "no-store",
    signal: AbortSignal.timeout(14000),
    ...(body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!response.ok) throw new Error("Não foi possível atualizar o segundo cérebro no ULTRON.");
  return response.json();
}
function registeredServer(config) {
  return config.mcp_servers?.find(server => server.id === "second-brain");
}

async function saveMcp(record, apiToken = "") {
  if (hasServiceDraft()) throw new Error("Salve ou descarte as alterações pendentes em Integrações primeiro.");
  const config = await localJson("/api/config");
  const server = registeredServer(config);
  if (record && config.permissions?.internet === false) throw new Error("Habilite Pesquisa e acesso à internet em Sistema para vincular.");
  if (!server?.args?.length) throw new Error("O MCP Segundo cérebro não está registrado nesta instalação.");
  const updated = {
    ...server,
    enabled: !!record,
    args: record ? [server.args[0], record.name, String(record.id)] : [server.args[0]],
    env: record ? { SECOND_BRAIN_GITHUB_TOKEN: apiToken } : {},
  };
  const result = await localJson("/api/config", {
    mcp_servers: config.mcp_servers.map(item => item.id === server.id ? updated : item),
  });
  if (!result.ok || !result.config) throw new Error("O ULTRON não confirmou a mudança no vínculo.");
  window.dispatchEvent(new CustomEvent("elo:settings-synced", { detail: { config: result.config } }));
}

async function github(name, apiToken, suffix = "", body) {
  let response;
  try {
    response = await fetch("https://api.github.com/repos/" + name + suffix, {
      headers: {
        Accept: "application/vnd.github+json",
        Authorization: "Bearer " + apiToken,
        ...(body && { "Content-Type": "application/json" }),
      },
      redirect: "error",
      credentials: "omit",
      signal: AbortSignal.timeout(15000),
      ...(body && { method: "PUT", body: JSON.stringify(body) }),
    });
  } catch {
    throw new Error("Não foi possível contatar o GitHub. O próximo ciclo tentará novamente.");
  }
  if (response.status === 404 && suffix && !body) return null;
  if (!response.ok) {
    const error = {
      401: "O token expirou ou é inválido. Vincule novamente.",
      403: "O GitHub recusou o acesso. Confira a permissão Contents e os limites da conta.",
      404: "O repositório não está acessível com este token.",
      409: "O arquivo mudou no GitHub. Tente sincronizar novamente.",
      422: "O GitHub recusou a gravação. Confira a permissão de escrita e a proteção da branch.",
      429: "O GitHub limitou as requisições. Tente novamente mais tarde.",
    }[response.status];
    throw new Error(error || "O GitHub retornou HTTP " + response.status + ".");
  }
  return response.json();
}

async function verifyPrivate(name, apiToken, id) {
  const resource = await github(name, apiToken);
  if (resource.private !== true || resource.visibility !== "private" || !Number.isSafeInteger(resource.id) ||
      resource.full_name?.toLowerCase() !== name.toLowerCase() || (id && resource.id !== id)) {
    throw new Error("Use um repositório privado do GitHub que corresponda ao vínculo salvo.");
  }
  return resource;
}

function markdownText(value) {
  return value.replace(/\s+/g, " ").replace(/[\\`*_{}\[\]<>()#+.!|]/g, "\\$&");
}
function memoryMarkdown(agent, approved) {
  if (!Array.isArray(approved)) throw new Error("O ULTRON não retornou a lista de memórias aprovadas.");
  const lines = [];
  let skipped = 0;
  for (const item of approved) {
    const label = typeof item?.label === "string" ? item.label.trim() : "";
    const value = typeof item?.value === "string" ? item.value.trim() : "";
    if (!label || !value || secretPattern.test(label + "\n" + value)) {
      skipped++;
      continue;
    }
    lines.push("- **" + markdownText(label) + ":** " + markdownText(value));
  }
  lines.sort((a, b) => a.localeCompare(b, "pt-BR"));
  const text = managed + "# Memórias aprovadas · " + agent.toUpperCase() +
    "\n\nCópia das memórias aprovadas no ULTRON Neural. Use a pasta notas para edições manuais.\n\n" +
    (lines.join("\n") || "Nenhuma memória aprovada neste momento.") + "\n";
  if (encoder.encode(text).length > 90_000) throw new Error("O arquivo de memórias aprovadas passou do limite de 90 KB.");
  return { text, count: lines.length, skipped };
}

function fromBase64(text) {
  return decoder.decode(Uint8Array.from(atob(text), char => char.charCodeAt(0)));
}
function toBase64(text) {
  const bytes = encoder.encode(text);
  let encoded = "";
  for (let i = 0; i < bytes.length; i += 8192) encoded += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(encoded);
}

async function syncApproved(record) {
  const config = await localJson("/api/config");
  if (config.permissions?.internet === false) throw new Error("O acesso à internet do ULTRON está desativado em Sistema.");
  const server = registeredServer(config);
  if (!server?.enabled || server.args?.[1]?.toLowerCase() !== record.name.toLowerCase() ||
      server.args?.[2] !== String(record.id)) {
    throw new Error("O MCP Segundo cérebro está desativado ou o vínculo mudou. Vincule novamente para sincronizar.");
  }
  const apiToken = await linkedToken(record);
  await verifyPrivate(record.name, apiToken, record.id);
  const personas = [["elo", "ultron"], ["maya", "jinx"]];
  const approvedByAgent = await Promise.all(personas.map(([persona]) => localJson("/api/memory/facts?persona=" + persona)));
  let updated = 0;
  let skipped = 0;
  for (const [i, [, agent]] of personas.entries()) {
    const memory = memoryMarkdown(agent, approvedByAgent[i].approved);
    skipped += memory.skipped;
    const filePath = "/contents/memorias/" + agent + ".md";
    const old = await github(record.name, apiToken, filePath);
    if (!old && !memory.count) continue;
    if (old) {
      if (old.type !== "file" || old.encoding !== "base64" || old.size > 95_000) {
        throw new Error("O arquivo de " + agent.toUpperCase() + " não corresponde ao formato da sincronização.");
      }
      const previous = fromBase64(old.content);
      if (!previous.startsWith(managed)) throw new Error("Já existe um arquivo manual de " + agent.toUpperCase() + ". Ele foi preservado.");
      if (previous === memory.text) continue;
    }
    await github(record.name, apiToken, filePath, {
      message: "Sincronizar memórias aprovadas de " + agent.toUpperCase(),
      content: toBase64(memory.text),
      ...(old && { sha: old.sha }),
    });
    updated++;
  }
  record.lastSync = new Date().toISOString();
  await saveLink(record);
  return { updated, skipped };
}

function render() {
  sync.disabled = busy || !binding;
  disconnect.disabled = busy || (!binding && !nativeLinked);
  connect.disabled = busy;
  repo.disabled = busy;
  token.disabled = busy;
  auto.disabled = busy;
  link.href = "https://github.com/" + (binding?.name || defaultRepo);
}
function show(message, isError = false) {
  status.textContent = message;
  status.style.color = isError ? "#fca5a5" : "";
}
async function run(operation, { quietIfBusy = false } = {}) {
  if (busy) return;
  busy = true;
  render();
  try {
    if (!navigator.locks) throw new Error("Abra o aplicativo no perfil local para usar o segundo cérebro.");
    await navigator.locks.request("ultron-second-brain", { ifAvailable: quietIfBusy }, async lock => {
      if (lock) await operation(await readLink());
    });
  } catch (error) {
    show(error.name === "Error" ? error.message : "Não foi possível acessar o vínculo neste perfil.", true);
  } finally {
    busy = false;
    render();
  }
}

async function synchronize(automatic) {
  await run(async record => {
    binding = record;
    if (!record || (automatic && !record.automatic)) return;
    show("Sincronizando memórias aprovadas…");
    const { updated, skipped } = await syncApproved(record);
    const detail = updated ? updated + (updated === 1 ? " arquivo atualizado." : " arquivos atualizados.")
      : "Nenhuma alteração para enviar.";
    show("Última sincronização: " + formatDate.format(new Date(record.lastSync)) + ". " + detail +
      (skipped ? " " + skipped + " item(ns) omitido(s) por formato ou possível credencial." : ""));
  }, { quietIfBusy: automatic });
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const candidate = repo.value;
  const apiToken = token.value.trim();
  const automatic = auto.checked;
  if (!/^github_pat_[A-Za-z0-9_]{20,255}$/.test(apiToken)) {
    show("Cole um token de acesso refinado do GitHub.", true);
    token.focus();
    return;
  }
  void run(async previous => {
    const name = repositoryName(candidate);
    show("Verificando se o repositório é privado…");
    const resource = await verifyPrivate(name, apiToken);
    const record = await newLink(resource.full_name, resource.id, apiToken, automatic);
    await saveLink(record);
    try {
      await saveMcp(record, apiToken);
    } catch (error) {
      await saveLink(previous);
      throw error;
    }
    binding = record;
    nativeLinked = true;
    token.value = "";
    repo.value = record.name;
    show("Repositório vinculado. ULTRON e JINX já podem usar o MCP.");
    if (record.automatic) window.setTimeout(() => void synchronize(true), 0);
  });
});
auto.addEventListener("change", () => {
  const enabled = auto.checked;
  void run(async record => {
    if (!record || token.value || repo.value.trim().toLowerCase() !== record.name.toLowerCase()) return;
    record.automatic = enabled;
    await saveLink(record);
    binding = record;
    show(enabled ? "Sincronização automática ativada." : "Sincronização automática pausada.");
    if (enabled) window.setTimeout(() => void synchronize(true), 0);
  });
});
sync.addEventListener("click", () => void synchronize(false));
disconnect.addEventListener("click", () => void run(async () => {
  await saveMcp(null);
  await saveLink(null);
  binding = null;
  nativeLinked = false;
  auto.checked = false;
  token.value = "";
  show("Vínculo removido deste perfil. As notas do GitHub continuam disponíveis.");
}));

void run(async record => {
  binding = record;
  if (!record) {
    const server = registeredServer(await localJson("/api/config"));
    nativeLinked = server?.enabled === true && server.args?.length === 3;
    if (nativeLinked) repo.value = server.args[1];
    show(nativeLinked ? "MCP vinculado no Windows. Para sincronizar neste perfil, informe o token novamente." : "Vínculo pendente.");
    return;
  }
  nativeLinked = true;
  repo.value = record.name;
  auto.checked = record.automatic;
  show(record.lastSync ? "Última sincronização: " + formatDate.format(new Date(record.lastSync)) + "." : "Repositório vinculado. Primeira sincronização pendente.");
  if (record.automatic) window.setTimeout(() => void synchronize(true), 0);
});
window.setInterval(() => void synchronize(true), 180_000);
