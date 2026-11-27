(() => {
  for (const provider of ['openrouter', 'groq']) {
    const field = name => document.getElementById(`setting-${provider}-${name}`);
    const key = field('key');
    const model = field('model');
    const models = field('models');
    const button = field('test-key');
    const status = field('test-status');
    let revision = 0;

    function reset() {
      revision += 1;
      models.hidden = true;
      models.replaceChildren();
      status.textContent = '';
    }

    function show(message, color) {
      status.textContent = message;
      status.style.color = color;
    }

    key.addEventListener('input', reset);
    document.getElementById('settings-button')?.addEventListener('click', reset);
    models.addEventListener('change', () => {
      if (models.value) model.value = models.value;
    });
    button.addEventListener('click', async () => {
      reset();
      const apiKey = key.value.trim();
      const request = revision;
      button.disabled = true;
      show(apiKey ? 'Testando a chave digitada…' : 'Testando a chave salva no cofre…', '#fbbf24');
      try {
        const body = { provider };
        if (apiKey) body.api_key = apiKey;
        const response = await fetch('/api/config/reasoning/test-key', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
          signal: AbortSignal.timeout(25000),
        });
        const result = await response.json();
        if (!response.ok || !result.ok || !Array.isArray(result.models)) {
          throw new Error(result.error || 'Falha ao testar a chave.');
        }
        if (revision !== request || key.value.trim() !== apiKey) return;
        const entries = result.models;
        models.replaceChildren(new Option('Selecione um modelo', ''), ...entries.map(
          ({ id, name }) => new Option(name === id ? id : `${name} (${id})`, id),
        ));
        const active = model.value.trim();
        models.value = entries.some(({ id }) => id === active) ? active : '';
        models.hidden = !entries.length;
        show(entries.length
          ? `Chave válida. ${entries.length} modelo(s) disponível(is). Escolha um e salve as configurações.`
          : 'Chave válida. O provedor não retornou modelos de texto.', '#4ade80');
      } catch (error) {
        if (revision !== request || key.value.trim() !== apiKey) return;
        const message = error.name === 'TimeoutError'
          ? 'A verificação demorou para responder. Tente novamente.'
          : error instanceof TypeError || error instanceof SyntaxError
            ? 'Não foi possível comunicar com o ULTRON.'
            : error.message;
        show(message, '#f87171');
      } finally {
        button.disabled = false;
      }
    });
  }
})();
