type FileOperation = { id: string; action: string; source: string; destination?: string; label?: string };
type FileHistory = FileOperation & { undone?: boolean };
type FileActionState = { pending: { id: string; operations: FileOperation[] } | null; history: FileHistory[] };

export function initFileActionApproval(): void {
  if (document.getElementById('file-action-approval')) return;
  const card = document.createElement('aside');
  card.id = 'file-action-approval';
  card.className = 'file-action-approval';
  card.setAttribute('aria-live', 'polite');
  card.hidden = true;
  document.body.append(card);

  const request = async (url: string, body?: object): Promise<Record<string, unknown>> => {
    const response = await fetch(url, body ? {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    } : { cache: 'no-store' });
    return await response.json() as Record<string, unknown>;
  };
  const button = (label: string, className: string, onClick: () => void): HTMLButtonElement => {
    const element = document.createElement('button');
    element.type = 'button'; element.className = className; element.textContent = label;
    element.addEventListener('click', onClick);
    return element;
  };
  const refresh = async (): Promise<void> => {
    try {
      const state = await request('/api/file-actions/status') as unknown as FileActionState;
      card.replaceChildren();
      const pending = state.pending;
      const history = Array.isArray(state.history) ? state.history : [];
      if (!pending && !history.some(item => !item.undone)) { card.hidden = true; return; }
      card.hidden = false;
      const heading = document.createElement('h2');
      heading.textContent = pending ? 'Confirme operações de arquivos' : 'Arquivos recentes';
      card.append(heading);
      const note = document.createElement('p');
      note.className = 'file-action-note';
      note.textContent = 'Exclusões vão para a área de recuperação privada do ULTRON e podem ser desfeitas.';
      card.append(note);
      if (pending) {
        const list = document.createElement('ul');
        for (const operation of pending.operations) {
          const item = document.createElement('li');
          const action = operation.action === 'delete' ? 'Excluir' : 'Mover';
          item.textContent = `${action}: ${operation.source}${operation.destination ? ` → ${operation.destination}` : ''}`;
          list.append(item);
        }
        card.append(list);
        const controls = document.createElement('div'); controls.className = 'file-action-controls';
        controls.append(button('Cancelar', 'file-action-cancel', async () => {
          await request('/api/file-actions/cancel', { plan_id: pending.id }); await refresh();
        }));
        controls.append(button('Aprovar', 'file-action-approve', async () => {
          const result = await request('/api/file-actions/approve', { plan_id: pending.id });
          if (result.ok) await refresh(); else showError(String(result.error || 'Não foi possível aplicar as operações.'));
        }));
        card.append(controls);
      }
      const reversible = history.filter(item => !item.undone);
      if (reversible.length) {
        const item = reversible[0];
        const undo = button(`Desfazer ${item.label || item.action}`, 'file-action-undo', async () => {
          const result = await request('/api/file-actions/undo', { operation_id: item.id });
          if (result.ok) await refresh(); else showError(String(result.error || 'Não foi possível desfazer.'));
        });
        card.append(undo);
      }
    } catch { /* API indisponível: manter interface principal sem alertas recorrentes. */ }
  };
  const showError = (message: string): void => {
    const error = document.createElement('p'); error.className = 'file-action-error'; error.textContent = message;
    card.append(error);
  };
  void refresh();
  window.setInterval(() => { void refresh(); }, 2500);
}
