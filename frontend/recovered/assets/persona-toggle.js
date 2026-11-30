// ── Botão de Troca de Agente (ULTRON / JINX) ──────────────────────────
(function () {
  var btn = document.getElementById("persona-toggle-button");
  var lbl = document.getElementById("persona-toggle-label");
  if (!btn) return;

  function updateUI() {
    var p = document.documentElement.dataset.persona || "elo";
    if (lbl) lbl.textContent = p === "jinx" ? "JINX" : "ULTRON";
    btn.classList.toggle("is-jinx", p === "jinx");
  }

  btn.addEventListener("click", function () {
    var current = document.documentElement.dataset.persona || "elo";
    var next = current === "elo" ? "jinx" : "elo";
    document.documentElement.dataset.persona = next;
    updateUI();

    // Recarrega com a persona correta (o app lê ?persona= na inicialização)
    try {
      var url = new URL(window.location.href);
      url.searchParams.set("persona", next);
      window.location.href = url.toString();
    } catch (e) {
      // Fallback: notifica backend via chat API
      var msg = next === "jinx" ? "ativa a JINX" : "chama o ULTRON";
      fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, persona: current }),
      }).catch(function () {});
    }
  });

  // Inicializa UI do botão com a persona atual
  updateUI();
})();
