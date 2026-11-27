const keyTestLabels = {
  ok: "Teste OK",
  invalid: "Chave recusada",
  limited: "Limite atingido",
  auth: "Autenticada",
  failed: "Falha no teste",
  unknown: "Ainda sem teste",
};
const timeFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function renderKeySummary(provider, active, test) {
  const summary = document.querySelector('[data-key-summary="' + provider + '"]');
  if (!summary) return;
  const identity = summary.querySelector(".provider-key-identity");
  const badge = summary.querySelector(".provider-key-test");
  const maskedSuffix = typeof active?.masked === "string"
    ? active.masked.match(/[*•…][*•…\s-]*([A-Za-z0-9]{4})$/)?.[1]
    : null;
  const label = active?.label || "Chave configurada";
  identity.textContent = active ? "Ativa: " + label + (maskedSuffix ? " · ••••" + maskedSuffix : "") : "Sem chave ativa";
  identity.title = identity.textContent;
  const state = Object.hasOwn(keyTestLabels, test?.state) ? test.state : "unknown";
  const checked = new Date(test?.at || NaN);
  const time = Number.isFinite(checked.getTime()) ? " · " + timeFormat.format(checked) : "";
  badge.hidden = !active;
  badge.dataset.state = state;
  badge.textContent = active ? keyTestLabels[state] + time : "";
}

const geminiTests = new Map();
const geminiStoragePrefix = "ultron.gemini.last-key-test.";

function activeGeminiKey(config) {
  const bank = config?.api_key_bank;
  return bank?.keys?.find(key => key.active || (bank.active_id && bank.active_id === key.id))
    || (config?.has_api_key ? { id: null, masked: config.api_key_masked } : null);
}

export function renderGeminiSummary(config) {
  if (!config) return;
  const active = activeGeminiKey(config);
  const nativeStates = { available: "ok", invalid: "invalid", rate_limit: "limited" };
  const nativeCheck = { state: nativeStates[active?.status], at: active?.last_checked_at };
  let latest = active?.id ? geminiTests.get(active.id) : null;
  if (active?.id && !latest) {
    try { latest = JSON.parse(localStorage.getItem(geminiStoragePrefix + active.id)); } catch {}
  }
  const nativeTime = Date.parse(nativeCheck.at) || 0;
  const localTime = Date.parse(latest?.at) || 0;
  renderKeySummary("gemini", active, localTime >= nativeTime && latest ? latest : nativeCheck);
}

export function recordGeminiTest(config, id, response, ok) {
  const keyId = id ?? activeGeminiKey(config)?.id;
  if (!keyId) return;
  const code = response?.error_code;
  const state = ok ? "ok" : code === "rate_limit" ? "limited"
    : code === "invalid_api_key" ? "invalid" : response?.auth_ok ? "auth" : "failed";
  const result = { state, at: new Date().toISOString() };
  geminiTests.set(keyId, result);
  try { localStorage.setItem(geminiStoragePrefix + keyId, JSON.stringify(result)); } catch {}
  renderGeminiSummary(config);
}
