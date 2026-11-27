function mountUltronMcpDiagnostic(card, server) {
  const button = card.querySelector('.mcp-btn-test');
  const history = card.querySelector('.mcp-test-history');
  const storageKey = `ultron.mcp.last-test.${server.id}`;
  const failureMessages = {
    command_missing: 'Executável ausente. Confira o campo Comando ou o PATH.',
    timeout: 'Tempo limite excedido.',
    connection_failed: 'Falha na conexão. Confira os argumentos, as dependências e a autenticação.',
    not_enabled: 'Servidor desativado ou ainda não salvo.',
    unavailable: 'Falha ao comunicar com o ULTRON.',
  };
  let testing = false;
  let revision = 0;
  let lastTest = null;
  try {
    lastTest = JSON.parse(localStorage.getItem(storageKey));
  } catch {}

  function render() {
    const timestamp = new Date(lastTest?.at ?? NaN);
    if (!lastTest || !Number.isFinite(timestamp.getTime())) return;
    const when = new Intl.DateTimeFormat('pt-BR', {
      dateStyle: 'short', timeStyle: 'short',
    }).format(timestamp);
    const count = lastTest.count;
    const detail = lastTest.ok && Number.isInteger(count) && count >= 0
      ? count === 1 ? '1 ferramenta encontrada' : `${count} ferramentas encontradas`
      : failureMessages[lastTest.code] || failureMessages.unavailable;
    history.textContent = `Último teste: ${when} · ${detail}`;
    history.dataset.result = lastTest.ok ? 'ok' : 'error';
    history.hidden = false;
  }

  function save(result) {
    lastTest = { ...result, at: new Date().toISOString() };
    try {
      localStorage.setItem(storageKey, JSON.stringify(lastTest));
    } catch {}
    render();
  }

  render();
  button.addEventListener('click', async () => {
    if (!server.enabled || testing) return;
    const current = ++revision;
    testing = true;
    button.disabled = true;
    button.textContent = 'Testando…';
    history.textContent = 'Testando conexão…';
    history.hidden = false;
    delete history.dataset.result;
    try {
      const response = await fetch('/api/mcp/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: server.id }),
        signal: AbortSignal.timeout(35000),
      });
      const result = await response.json();
      if (revision === current && card.isConnected) {
        save(response.ok && result.ok && Number.isInteger(result.tool_count)
          ? { ok: true, count: result.tool_count }
          : { ok: false, code: Object.hasOwn(failureMessages, result.code) ? result.code : 'unavailable' });
      }
    } catch (error) {
      if (revision === current && card.isConnected) {
        save({ ok: false, code: error?.name === 'TimeoutError' ? 'timeout' : 'unavailable' });
      }
    } finally {
      testing = false;
      button.disabled = !server.enabled;
      button.textContent = 'Testar conexão';
    }
  });
  return {
    updateEnabled() {
      revision++;
      button.disabled = testing || !server.enabled;
      if (lastTest) render();
      else history.hidden = true;
    },
  };
}
