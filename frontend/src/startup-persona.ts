const storageKey = "ultron_startup_persona";

function storedPersona() {
  try {
    return localStorage.getItem(storageKey) === "jinx" ? "jinx" : "elo";
  } catch {
    return "elo";
  }
}

export function startupPersona(): "elo" | "jinx" {
  const requested = new URLSearchParams(location.search).get("persona");
  if (requested === "jinx" || requested === "elo") return requested;
  return storedPersona();
}

const selector = document.getElementById("setting-startup-persona") as HTMLSelectElement | null;
const hint = document.getElementById("startup-persona-hint");
if (selector && hint) {
  selector.value = storedPersona();
  selector.addEventListener("change", () => {
    const persona = selector.value === "jinx" ? "jinx" : "elo";
    try {
      localStorage.setItem(storageKey, persona);
      const name = persona === "jinx" ? "JINX" : "ULTRON";
      hint.textContent = `${name} ficará ativo na próxima abertura.`;
    } catch {
      selector.value = storedPersona();
      hint.textContent = "Não foi possível salvar a escolha neste perfil.";
    }
  });
}
