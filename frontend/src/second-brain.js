import { hasServiceDraft } from "./integration-management.js";

const form = document.getElementById("second-brain-form");
try { indexedDB.deleteDatabase("ultron-second-brain"); } catch {}
if (form) {
  const field = id => document.getElementById("second-brain-" + id);
  const connect = field("connect");
  const sync = field("sync");
  const pull = field("pull");
  const disconnect = field("disconnect");
  const status = field("status");
  const automatic = field("auto");
  let connected = false;
  let busy = false;

  const localJson = async (path, body) => {
    const response = await fetch(path, {
      cache: "no-store",
      signal: AbortSignal.timeout(30000),
      ...(body !== undefined && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
    const result = await response.json();
    if (!response.ok || result.ok === false) throw new Error(result.error || "A solicitação ao Notion falhou.");
    return result;
  };

  function render() {
    connect.disabled = busy;
    sync.disabled = busy || !connected;
    pull.disabled = busy || !connected;
    disconnect.disabled = busy || !connected;
    automatic.disabled = busy || !connected;
    connect.textContent = connected ? "Reconectar ao Notion" : "Conectar ao Notion";
  }

  function show(message, error = false) {
    status.textContent = message;
    status.style.color = error ? "#fca5a5" : "";
  }

  async function refreshStatus() {
    const result = await localJson("/api/second-brain/status");
    connected = result.connected === true;
    if (result.status === "authorizing" || result.status === "connecting") {
      show("Aguardando autorização do Notion no navegador…");
    } else if (result.status === "error") {
      show(result.error || "Não foi possível conectar ao Notion.", true);
    } else if (connected) {
      show("Notion conectado. As memórias aprovadas estão prontas para sincronizar.");
    } else {
      show("Notion ainda não conectado.");
    }
    render();
  }

  async function run(action, success) {
    if (busy) return;
    busy = true;
    render();
    try {
      const result = await action();
      show(success(result));
    } catch (error) {
      show(error instanceof Error ? error.message : "A operação com o Notion falhou.", true);
    } finally {
      busy = false;
      render();
    }
  }

  connect.addEventListener("click", () => void run(async () => {
    if (hasServiceDraft()) throw new Error("Salve ou descarte as alterações pendentes em Integrações primeiro.");
    const result = await localJson("/api/second-brain/connect", {});
    if (result.status === "connected") return { connected: true };
    const started = Date.now();
    show("Autorizando no navegador… conclua a tela de consentimento do Notion.");
    while (Date.now() - started < 300000) {
      await new Promise(resolve => window.setTimeout(resolve, 1500));
      const state = await localJson("/api/second-brain/status");
      if (state.status === "connected" && state.connected) return { connected: true };
      if (state.status === "error") throw new Error(state.error || "Não foi possível conectar ao Notion.");
    }
    throw new Error("Tempo esgotado. Clique em Conectar ao Notion para tentar novamente.");
  }, () => "Notion conectado. Agora você pode sincronizar ou importar memórias."));

  sync.addEventListener("click", () => void run(
    () => localJson("/api/second-brain/sync", {}),
    result => `Sincronização concluída. ${result.updated || 0} página atualizada; ${result.skipped || 0} item(ns) ignorado(s).`,
  ));

  pull.addEventListener("click", () => void run(
    () => localJson("/api/second-brain/pull", {}),
    result => `Importação concluída: ${result.imported || 0} nova(s), ${result.updated || 0} atualizada(s), ${result.skipped || 0} ignorada(s).`,
  ));

  disconnect.addEventListener("click", () => void run(
    () => localJson("/api/second-brain/disconnect", {}),
    () => {
      connected = false;
      automatic.checked = false;
      return "Notion desvinculado. As memórias locais e as páginas do Notion foram preservadas.";
    },
  ));

  automatic.checked = localStorage.getItem("ultron-second-brain-auto") === "true";
  automatic.addEventListener("change", () => {
    localStorage.setItem("ultron-second-brain-auto", String(automatic.checked));
    show(automatic.checked ? "Sincronização automática ativada." : "Sincronização automática pausada.");
    if (automatic.checked) void sync.click();
  });

  void refreshStatus().catch(error => show(error.message, true));
  window.setInterval(() => {
    if (connected && automatic.checked && !busy) void sync.click();
  }, 180000);
}
