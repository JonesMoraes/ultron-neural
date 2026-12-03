function initFileActionApproval() {
  if (document.getElementById('file-action-approval')) return;
  const card = document.createElement('aside');
  card.id = 'file-action-approval'; card.className = 'file-action-approval';
  card.setAttribute('aria-live', 'polite'); card.hidden = true; document.body.append(card);
  const button = (label, className, action) => {
    const el = document.createElement('button'); el.type = 'button'; el.className = className;
    el.textContent = label; el.addEventListener('click', action); return el;
  };
  const api = async (url, body) => {
    const response = await fetch(url, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : { cache: 'no-store' });
    return response.json();
  };
  const error = message => { const el = document.createElement('p'); el.className = 'file-action-error'; el.textContent = message; card.append(el); };
  const refresh = async () => {
    try {
      const state = await api('/api/file-actions/status');
      const pending = state.pending;
      const history = Array.isArray(state.history) ? state.history : [];
      card.replaceChildren();
      if (!pending && !history.some(item => !item.undone)) { card.hidden = true; return; }
      card.hidden = false;
      const heading = document.createElement('h2'); heading.textContent = pending ? 'Confirme operações de arquivos' : 'Arquivos recentes'; card.append(heading);
      const note = document.createElement('p'); note.className = 'file-action-note';
      note.textContent = 'Exclusões vão para a área de recuperação privada do ULTRON e podem ser desfeitas.'; card.append(note);
      if (pending) {
        const list = document.createElement('ul');
        for (const op of pending.operations) {
          const li = document.createElement('li'); li.textContent = `${op.action === 'delete' ? 'Excluir' : 'Mover'}: ${op.source}${op.destination ? ` → ${op.destination}` : ''}`; list.append(li);
        }
        card.append(list);
        const controls = document.createElement('div'); controls.className = 'file-action-controls';
        controls.append(button('Cancelar', 'file-action-cancel', async () => { await api('/api/file-actions/cancel', { plan_id: pending.id }); await refresh(); }));
        controls.append(button('Aprovar', 'file-action-approve', async () => { const result = await api('/api/file-actions/approve', { plan_id: pending.id }); if (result.ok) await refresh(); else error(result.error || 'Não foi possível aplicar as operações.'); }));
        card.append(controls);
      }
      const item = history.find(entry => !entry.undone);
      if (item) card.append(button(`Desfazer ${item.label || item.action}`, 'file-action-undo', async () => {
        const result = await api('/api/file-actions/undo', { operation_id: item.id }); if (result.ok) await refresh(); else error(result.error || 'Não foi possível desfazer.');
      }));
    } catch { /* API indisponível: manter a interface sem alertas repetidos. */ }
  };
  void refresh(); window.setInterval(() => { void refresh(); }, 2500);
}
initFileActionApproval();
