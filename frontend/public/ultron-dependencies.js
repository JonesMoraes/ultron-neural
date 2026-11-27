const panel = document.getElementById("ultron-dependencies");
if (panel) {
  const controls = [...panel.querySelectorAll("button[data-dependency-action]")];
  const status = panel.querySelector("[role=status]");
  const results = panel.querySelector("ul");
  let timer;
  let retries = 0;
  let actionVersion = 0;

  function render(data) {
    const busy = data.state === "running";
    for (const button of controls) button.disabled = busy || (data.bundled && button.dataset.dependencyAction !== "verify");
    panel.setAttribute("aria-busy", String(busy));
    const labels = {
      verify: "Verificando dependências…",
      install: "Baixando e instalando dependências…",
      repair: "Verificando e corrigindo dependências…",
    };
    const completed = {
      verify: "Dependências verificadas.",
      install: "Instalação concluída e dependências verificadas.",
      repair: "Verificação e correção concluídas.",
    };
    status.textContent = busy ? labels[data.action] :
      data.error || (data.state === "done" ? completed[data.action] :
        data.state === "attention" ? "Há pendências nas dependências." : "");
    if (data.bundled) status.textContent += " Esta versão usa dependências incluídas no instalador.";
    if (data.checks || data.errors) {
      results.replaceChildren();
      for (const check of data.checks || []) {
        const line = document.createElement("li");
        line.textContent = String(check.name) + " — " + String(check.detail);
        results.append(line);
      }
      for (const error of data.errors || []) {
        const line = document.createElement("li");
        line.textContent = error;
        results.append(line);
      }
    }
    if (busy) timer = setTimeout(() => request("status"), 1000);
  }

  async function request(action) {
    clearTimeout(timer);
    const version = action === "status" ? actionVersion : ++actionVersion;
    if (action !== "status") {
      results.replaceChildren();
      retries = 0;
      render({ state: "running", action });
      clearTimeout(timer);
    }
    try {
      const response = await fetch("/api/app/dependencies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const data = await response.json();
      if (version !== actionVersion) return;
      if (!response.ok || !data.ok) throw new Error(data.error);
      retries = 0;
      render(data);
    } catch {
      if (version !== actionVersion) return;
      if (panel.getAttribute("aria-busy") === "true" && retries < 5) {
        retries += 1;
        timer = setTimeout(() => request("status"), 1000);
        return;
      }
      render({ error: "Não foi possível consultar a central de dependências." });
    }
  }

  for (const button of controls) {
    button.addEventListener("click", () => request(button.dataset.dependencyAction));
  }
  panel.closest("details")?.addEventListener("toggle", event => {
    if (event.currentTarget.open) request("status");
  });
}

