(() => {
  const start = document.getElementById('settings-installer-generate');
  const folder = document.getElementById('settings-installer-folder');
  const status = document.getElementById('settings-installer-status');
  if (!start || !folder || !status) return;

  let timer;
  let requestRevision = 0;
  async function request(action) {
    const response = await fetch('/api/app/installer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
      signal: AbortSignal.timeout(8000),
    });
    return response.json();
  }

  function render(result) {
    const running = result.state === 'running';
    start.disabled = running;
    folder.hidden = result.state !== 'done';
    if (running) {
      status.textContent = 'Gerando instalador… Deixe o ULTRON aberto até terminar.';
      window.clearTimeout(timer);
      timer = window.setTimeout(check, 1600);
    } else if (result.state === 'done') {
      status.textContent = `Instalador gerado: ${result.name}`;
      status.title = result.path || '';
    } else {
      status.title = '';
      status.textContent = result.error || '';
    }
  }

  async function check(action = 'status') {
    const current = ++requestRevision;
    try {
      const result = await request(action);
      if (current === requestRevision) render(result);
    } catch {
      if (current === requestRevision) render({ error: 'Não foi possível consultar o gerador de instaladores.' });
    }
  }

  start.addEventListener('click', () => {
    window.clearTimeout(timer);
    start.disabled = true;
    status.title = '';
    status.textContent = 'Preparando instalador…';
    void check('start');
  });
  folder.addEventListener('click', async () => {
    try {
      const result = await request('open-folder');
      if (!result.ok) status.textContent = result.error || 'Não foi possível abrir a pasta.';
    } catch {
      status.textContent = 'Não foi possível abrir a pasta.';
    }
  });
  void check();
})();
