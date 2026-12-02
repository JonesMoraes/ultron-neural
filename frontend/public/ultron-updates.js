(() => {
  const check = document.getElementById("ultron-update-check");
  const apply = document.getElementById("ultron-update-apply");
  const status = document.getElementById("ultron-update-status");
  if (!check || !apply || !status) return;

  let busy = false;
  async function request(path, method = "GET") {
    const response = await fetch(path, {
      method,
      cache: "no-store",
      ...(method === "POST" ? { headers: { "Content-Type": "application/json" }, body: "{}" } : {}),
      signal: AbortSignal.timeout(130000),
    });
    const result = await response.json();
    if (!response.ok || result.ok === false) throw new Error(result.error || "Não foi possível verificar as atualizações.");
    return result;
  }
  function setBusy(value) {
    busy = value;
    check.disabled = value;
    apply.disabled = value || apply.dataset.available !== "yes";
  }
  async function checkUpdates() {
    if (busy) return;
    setBusy(true);
    apply.dataset.available = "no";
    status.textContent = "Consultando o repositório oficial…";
    try {
      const result = await request("/api/update/check");
      status.textContent = `${result.message}${result.latest_commit ? ` (versão ${result.latest_commit})` : ""}`;
      apply.dataset.available = result.can_apply ? "yes" : "no";
    } catch (error) {
      status.textContent = error.message || "Falha ao consultar o repositório oficial.";
    } finally {
      setBusy(false);
    }
  }
  check.addEventListener("click", checkUpdates);
  apply.addEventListener("click", async () => {
    if (busy || apply.dataset.available !== "yes") return;
    setBusy(true);
    status.textContent = "Baixando e aplicando a atualização…";
    try {
      const result = await request("/api/update/apply", "POST");
      status.textContent = result.message;
      apply.dataset.available = result.can_apply ? "yes" : "no";
    } catch (error) {
      status.textContent = error.message || "Falha ao aplicar a atualização.";
      apply.dataset.available = "no";
    } finally {
      setBusy(false);
    }
  });
})();
