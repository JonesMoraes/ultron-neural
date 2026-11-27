(async function startUltronVoiceOnOpen() {
  const button = document.getElementById('voice-button');
  if (!button) return;
  let interacted = false;
  const markInteraction = () => { interacted = true; };
  button.addEventListener('click', markInteraction, { once: true });
  try {
    const response = await fetch('/api/config', { cache: 'no-store', signal: AbortSignal.timeout(5000) });
    if (!response.ok) return;
    const config = await response.json();
    if (config.has_api_key !== true || interacted || button.disabled ||
        button.classList.contains('is-connecting') || button.classList.contains('is-listening')) return;
    button.click();
  } catch {
    // The existing voice button remains available if startup cannot reach the local server.
  } finally {
    button.removeEventListener('click', markInteraction);
  }
})();
