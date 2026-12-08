const iconOptions = {
  "setting-app-icons": { group: "ultron-icons", fallback: "04", names: ["Engrenagem", "HUD vermelho", "Anel escuro", "Energia neon", "Escotilha com rebites", "Circuito PCB", "Runas e raios", "Busto em sombra", "Engrenagem interna", "Lente íris", "Garras mecânicas"] },
  "setting-jinx-icons": { group: "jinx-icons", fallback: "default", names: ["Perfil com circuitos", "Headset e sorriso", "Óculos VR", "Mira holográfica", "Glitch cibernético", "Perfil com código azul", "Olho biônico", "Headset e raios", "Capuz e engrenagens", "Código binário"] },
};
const radios = {};
for (const [rootId, config] of Object.entries(iconOptions)) {
  const root = document.getElementById(rootId);
  if (!root) continue;
  const group = rootId === "setting-jinx-icons" ? "jinx" : "elo";
  const entries = config.names.map((name, index) => ({ name, id: String(index + 1).padStart(2, "0") }));
  if (config.fallback === "default") entries.unshift({ name: "Padrão", id: "default" });
  radios[group] = new Map();
  for (const entry of entries) {
    const label = document.createElement("label");
    label.className = "app-icon-choice";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = `${group}-icon-choice`;
    radio.value = entry.id;
    const preview = document.createElement("img");
    preview.src = entry.id === "default" ? "/jinx-icons/01.ico" : `/${config.group}/${entry.id}.ico`;
    preview.alt = "";
    preview.width = 40;
    preview.height = 40;
    preview.loading = "lazy";
    const caption = document.createElement("span");
    caption.textContent = entry.name;
    label.append(radio, preview, caption);
    root.append(label);
    radios[group].set(entry.id, radio);
  }
}

function applyConfig(config) {
  if (!config || typeof config !== "object") return;
  for (const [group, field, fallback] of [["elo", "app_icon", "04"], ["jinx", "jinx_app_icon", "default"]]) {
    const choices = radios[group];
    if (!choices) continue;
    const value = String(config[field] || fallback);
    const selected = choices.get(value) || choices.get(fallback);
    if (selected) selected.checked = true;
  }
  updateFavicon(config);
}

function updateFavicon(config) {
  const link = document.querySelector('link[rel="icon"]');
  if (!link) return;
  const persona = document.documentElement.dataset.persona === "jinx" ? "jinx" : "elo";
  const icon = String(config?.[persona === "jinx" ? "jinx_app_icon" : "app_icon"] || (persona === "jinx" ? "default" : "04"));
  link.href = icon === "default" ? "/jinx-icons/01.ico" : `/${persona === "jinx" ? "jinx-icons" : "ultron-icons"}/${icon}.ico`;
}

window.addEventListener("elo:config-updated", event => applyConfig(event.detail));
let latestConfig = null;
fetch("/api/config", { cache: "no-store" }).then(response => response.ok ? response.json() : null)
  .then(config => { if (config) { latestConfig = config; applyConfig(config); } }).catch(() => {});
new MutationObserver(() => updateFavicon(latestConfig)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-persona"] });

const phrase = document.getElementById("wake-phrase");
const toggle = document.getElementById("wake-toggle");
const status = document.getElementById("wake-status");
const indicator = document.getElementById("wake-listening-indicator");
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;
if (phrase) {
  try { phrase.value = localStorage.getItem("ultron-wake-phrase") || phrase.value; } catch {}
}
function normalized(text) { return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase("pt-BR").trim(); }
function setListening(value, message) {
  listening = value;
  if (toggle) { toggle.textContent = value ? "Desligar escuta local" : "Ativar escuta local"; toggle.setAttribute("aria-pressed", String(value)); }
  if (indicator) indicator.hidden = !value;
  if (status && message) status.textContent = message;
}
if (toggle && !Recognition) {
  toggle.disabled = true;
  if (status) status.textContent = "O reconhecimento de fala local não está disponível neste navegador.";
} else if (toggle && Recognition) {
  recognition = new Recognition();
  recognition.lang = "pt-BR";
  recognition.continuous = true;
  recognition.interimResults = false;
  recognition.onresult = event => {
    const expected = normalized(phrase?.value || "ULTRON");
    for (let index = event.resultIndex; index < event.results.length; index++) {
      const transcript = normalized(event.results[index][0]?.transcript);
      if (expected && transcript.includes(expected)) {
        setListening(false, "Frase reconhecida. Abrindo a conversa por voz…");
        try { recognition.stop(); } catch {}
        window.setTimeout(() => document.getElementById("voice-button")?.click(), 120);
        return;
      }
    }
  };
  recognition.onerror = event => {
    if (event.error === "not-allowed" || event.error === "service-not-allowed") setListening(false, "Permita o microfone no navegador para usar a ativação local.");
    else if (event.error !== "no-speech" && status) status.textContent = `Escuta local: ${event.error}.`;
  };
  recognition.onend = () => {
    if (listening) {
      try { recognition.start(); }
      catch { setListening(false, "A escuta local foi interrompida. Ative novamente quando quiser."); }
    }
  };
  toggle.addEventListener("click", () => {
    if (listening) { setListening(false, "Escuta local pausada."); recognition.stop(); return; }
    if (document.getElementById("voice-button")?.classList.contains("is-listening")) {
      if (status) status.textContent = "Encerre a conversa por voz antes de ativar a escuta local.";
      return;
    }
    const savedPhrase = phrase?.value.trim() || "ULTRON";
    try { localStorage.setItem("ultron-wake-phrase", savedPhrase); } catch {}
    recognition.lang = "pt-BR";
    setListening(true, `Aguardando a frase “${savedPhrase}”…`);
    try { recognition.start(); }
    catch { setListening(false, "Não foi possível iniciar o reconhecimento. Confira a permissão de microfone."); }
  });
}
