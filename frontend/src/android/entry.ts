import "./mobile.css";
import { createNativeBridge } from "./native-bridge.js";

type AndroidMessageChannel = {
  postMessage: (message: string) => void;
  onmessage: ((event: MessageEvent<string>) => void) | null;
};

declare global {
  interface Window {
    ultronBridge?: AndroidMessageChannel;
  }
}

const bridge = createNativeBridge(window.ultronBridge ?? null);
const statusLabel = document.getElementById("connection-label") as HTMLSpanElement;
const statusStrip = document.getElementById("connection-status") as HTMLDivElement;
const notice = document.getElementById("android-notice") as HTMLDivElement;
const chatForm = document.getElementById("android-chat-form") as HTMLFormElement;
const chatInput = document.getElementById("android-chat-input") as HTMLTextAreaElement;
const conversation = document.getElementById("conversation-log") as HTMLDivElement;
const keyButton = document.getElementById("key-button") as HTMLButtonElement;
const voiceButton = document.getElementById("voice-button") as HTMLButtonElement;
const sendButton = document.getElementById("send-button") as HTMLButtonElement;
const chatPanel = document.querySelector('[data-panel="chat"]') as HTMLDivElement;
const composer = document.querySelector(".composer") as HTMLFormElement;
const recordsPanel = document.getElementById("local-records") as HTMLDivElement;
const recordsTitle = document.getElementById("records-title") as HTMLHeadingElement;
const recordForm = document.getElementById("record-form") as HTMLFormElement;
const recordTitle = document.getElementById("record-title") as HTMLInputElement;
const recordContent = document.getElementById("record-content") as HTMLTextAreaElement;
const recordList = document.getElementById("record-list") as HTMLDivElement;
const usagePanel = document.getElementById("usage-panel") as HTMLDivElement;
const usageMonth = document.getElementById("usage-month") as HTMLSpanElement;
const textUsage = document.getElementById("text-usage") as HTMLElement;
const voiceUsage = document.getElementById("voice-usage") as HTMLElement;
const usageForm = document.getElementById("usage-form") as HTMLFormElement;
const textLimitInput = document.getElementById("text-limit") as HTMLInputElement;
const voiceLimitInput = document.getElementById("voice-limit") as HTMLInputElement;
type LocalRecord = { id: string; category: string; title: string; content: string };
let activeCategory: "memory" | "diary" = "memory";
const profileButton = document.createElement("button");
profileButton.type = "button";
profileButton.textContent = "Criar meu perfil";
recordsTitle.after(profileButton);
profileButton.addEventListener("click", () => {
  recordTitle.value = "Meu perfil";
  recordContent.value = "Meu nome: \nComo gosto de ser chamado: \nMinhas preferências: ";
  recordContent.focus();
});
let voiceActive = false;
let sendingMessage = false;

function showNotice(message: string, isError = false): void {
  notice.textContent = message;
  notice.hidden = false;
  notice.classList.toggle("is-error", isError);
}

function appendMessage(author: "ULTRON" | "VOCÊ", text: string): void {
  const article = document.createElement("article");
  article.className = `message ${author === "VOCÊ" ? "user-message" : "assistant-message"}`;
  const label = document.createElement("span");
  label.className = "message-author";
  label.textContent = author;
  const body = document.createElement("p");
  body.textContent = text;
  article.append(label, body);
  conversation.append(article);
  article.scrollIntoView({ behavior: "smooth", block: "end" });
}

function showConversation(records: Array<{ title: string; content: string }>): void {
  conversation.replaceChildren();
  if (!records.length) {
    appendMessage("ULTRON", "Olá! Sou o ULTRON. Na aba Memórias, salve seu perfil com nome e preferências para eu usar nas nossas conversas de texto e voz.");
    return;
  }
  for (const record of records) appendMessage(record.title === "user" ? "VOCÊ" : "ULTRON", record.content);
}

async function loadConversation(): Promise<void> {
  try {
    const result = await bridge.request<{ records: Array<{ title: string; content: string }> }>("chat.history");
    showConversation(result.records);
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível abrir a conversa salva.", true);
  }
}

function showView(view: "chat" | "memory" | "diary" | "usage"): void {
  const isChat = view === "chat";
  const isRecords = view === "memory" || view === "diary";
  if (view === "diary") activeCategory = "diary";
  if (view === "memory") activeCategory = "memory";
  chatPanel.hidden = !isChat;
  composer.hidden = !isChat;
  recordsPanel.hidden = !isRecords;
  usagePanel.hidden = view !== "usage";
  document.querySelectorAll<HTMLButtonElement>(".local-tab").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.view === view);
  });
  if (isRecords) {
    const diary = activeCategory === "diary";
    profileButton.hidden = diary;
    recordsTitle.textContent = diary ? "Diário" : "Memórias";
    recordContent.placeholder = diary ? "Escreva uma nota do seu diário…" : "Escreva uma memória…";
    void loadRecords();
  }
  if (view === "usage") void loadUsage();
}

async function loadRecords(): Promise<void> {
  recordList.replaceChildren();
  try {
    const result = await bridge.request<{ records: LocalRecord[] }>("data.list", { category: activeCategory });
    if (!result.records.length) {
      const empty = document.createElement("p");
      empty.className = "record-empty";
      empty.textContent = activeCategory === "diary" ? "Seu diário ainda não tem notas." : "Suas memórias salvas neste aparelho aparecerão aqui.";
      recordList.append(empty);
      return;
    }
    for (const record of result.records) {
      const card = document.createElement("article");
      card.className = "record-card";
      const heading = document.createElement("h2");
      heading.textContent = record.title;
      const body = document.createElement("p");
      body.textContent = record.content;
      const actions = document.createElement("div");
      actions.className = "record-actions";
      const edit = document.createElement("button");
      edit.type = "button";
      edit.textContent = "Editar";
      edit.addEventListener("click", () => {
        const title = window.prompt("Título", record.title);
        if (title === null) return;
        const content = window.prompt("Conteúdo", record.content);
        if (content === null) return;
        void bridge.request("data.update", { id: record.id, title, content })
          .then(() => loadRecords())
          .catch((error: unknown) => showNotice(error instanceof Error ? error.message : "Não foi possível editar o registro.", true));
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Excluir";
      remove.addEventListener("click", () => {
        if (!window.confirm(`Excluir “${record.title}” deste aparelho?`)) return;
        void bridge.request("data.delete", { id: record.id })
          .then(() => loadRecords())
          .catch((error: unknown) => showNotice(error instanceof Error ? error.message : "Não foi possível excluir o registro.", true));
      });
      actions.append(edit, remove);
      card.append(heading, body, actions);
      recordList.append(card);
    }
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível abrir os registros locais.", true);
  }
}

document.querySelectorAll<HTMLButtonElement>(".local-tab").forEach((button) => {
  button.addEventListener("click", () => showView(button.dataset.view as "chat" | "memory" | "diary" | "usage"));
});

async function loadUsage(): Promise<void> {
  try {
    const result = await bridge.request<{
      month: string; textTokensUsed: number; voiceSecondsUsed: number;
      textTokenLimit: number | null; voiceMinuteLimit: number | null;
    }>("usage.get");
    usageMonth.textContent = `Contagem local · ${result.month}`;
    textUsage.textContent = result.textTokenLimit === null
      ? `${result.textTokensUsed.toLocaleString("pt-BR")} · sem teto`
      : `${result.textTokensUsed.toLocaleString("pt-BR")} / ${result.textTokenLimit.toLocaleString("pt-BR")}`;
    const minutes = Math.floor(result.voiceSecondsUsed / 60);
    const remainingSeconds = result.voiceSecondsUsed % 60;
    const duration = `${minutes} min ${remainingSeconds} s`;
    voiceUsage.textContent = result.voiceMinuteLimit === null
      ? `${duration} · sem teto`
      : `${duration} / ${result.voiceMinuteLimit} min`;
    textLimitInput.value = result.textTokenLimit?.toString() ?? "";
    voiceLimitInput.value = result.voiceMinuteLimit?.toString() ?? "";
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível consultar o uso local.", true);
  }
}

usageForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await bridge.request("usage.configure", {
      textTokenLimit: textLimitInput.value.trim(),
      voiceMinuteLimit: voiceLimitInput.value.trim(),
    });
    await loadUsage();
    showNotice("Limites locais atualizados.");
    await refreshDeviceStatus();
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível salvar os limites.", true);
  }
});

recordForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = recordTitle.value.trim();
  const content = recordContent.value.trim();
  if (!title || !content) return;
  try {
    await bridge.request("data.create", { category: activeCategory, title, content });
    recordForm.reset();
    await loadRecords();
    showNotice("Salvo com segurança neste aparelho.");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível salvar localmente.", true);
  }
});

keyButton.addEventListener("click", () => {
  void bridge.request("key.open")
    .then(() => showNotice("Insira a chave na janela protegida do Android."))
    .catch((error: unknown) => showNotice(error instanceof Error ? error.message : "Não foi possível abrir o cofre de chaves.", true));
});

document.getElementById("remote-connect")?.addEventListener("click", () => {
  void bridge.request("remote.open")
    .catch((error: unknown) => showNotice(error instanceof Error ? error.message : "Não foi possível abrir a conexão com o PC.", true));
});

async function refreshDeviceStatus(): Promise<void> {
  try {
    const { version, keyConfigured, canSendText, canStartVoice } = await bridge.request<{
      version: string; keyConfigured: boolean; canSendText: boolean; canStartVoice: boolean;
    }>("app.ping");
    statusLabel.textContent = keyConfigured
      ? `Chave protegida · v${version}${canSendText ? "" : " · limite de texto atingido"}`
      : "Configure sua chave Gemini neste aparelho";
    statusStrip.classList.add("is-ready");
    chatInput.disabled = !keyConfigured;
    sendButton.disabled = !keyConfigured || !canSendText;
    voiceButton.disabled = !keyConfigured || !canStartVoice;
  } catch (error) {
    statusLabel.textContent = "Canal seguro do Android indisponível";
    statusStrip.classList.add("is-error");
    showNotice(error instanceof Error ? error.message : "Não foi possível conectar à camada Android.", true);
  }
}

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = chatInput.value.trim();
  if (!text || sendingMessage) return;
  sendingMessage = true;
  chatInput.disabled = true;
  sendButton.disabled = true;
  appendMessage("VOCÊ", text);
  chatInput.value = "";
  showNotice("Enviando mensagem…");
  try {
    const result = await bridge.request<{ text: string; usageWarning?: string }>("chat.send", { text });
    notice.hidden = true;
    appendMessage("ULTRON", result.text);
    if (result.usageWarning) showNotice(result.usageWarning);
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "Não foi possível enviar a mensagem.", true);
  } finally {
    sendingMessage = false;
    await refreshDeviceStatus();
  }
});

voiceButton.addEventListener("click", async () => {
  try {
    if (voiceActive) {
      await bridge.request("voice.stop");
      return;
    }
    await bridge.request("voice.start");
    showNotice("Solicitando acesso ao microfone…");
  } catch (error) {
    showNotice(error instanceof Error ? error.message : "A conversa por voz não está disponível.", true);
  }
});

window.addEventListener("ultron-voice-event", ((event: CustomEvent<{ type: string; text: string; role: string }>) => {
  const detail = event.detail;
  if (detail.type === "connecting") {
    voiceActive = true;
    voiceButton.setAttribute("aria-label", "Encerrar conversa por voz");
    voiceButton.title = "Encerrar conversa por voz";
    showNotice(detail.text);
  } else if (detail.type === "listening") {
    voiceActive = true;
    voiceButton.setAttribute("aria-label", "Encerrar conversa por voz");
    voiceButton.title = "Encerrar conversa por voz";
    showNotice(detail.text);
  } else if (detail.type === "transcript") {
    appendMessage(detail.role === "user" ? "VOCÊ" : "ULTRON", detail.text);
  } else if (detail.type === "stopped") {
    voiceActive = false;
    voiceButton.setAttribute("aria-label", "Iniciar conversa por voz");
    voiceButton.title = "Conversa por voz";
    showNotice(detail.text);
  } else if (detail.type === "error") {
    voiceActive = false;
    voiceButton.setAttribute("aria-label", "Iniciar conversa por voz");
    voiceButton.title = "Conversa por voz";
    showNotice(detail.text, true);
  } else if (detail.type === "usage-warning") {
    showNotice(detail.text);
  }
}) as EventListener);

window.addEventListener("ultron-key-updated", () => void refreshDeviceStatus());
void refreshDeviceStatus();
void loadConversation();
