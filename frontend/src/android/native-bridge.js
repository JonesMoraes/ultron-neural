const DEFAULT_TIMEOUT_MS = 30_000;

export function createNativeBridge(channel, { timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
  let nextRequestId = 0;
  const pending = new Map();

  if (channel) {
    channel.onmessage = (event) => {
      let response;
      try {
        response = JSON.parse(event.data);
      } catch {
        return;
      }
      const request = pending.get(response?.requestId);
      if (!request) return;
      clearTimeout(request.timer);
      pending.delete(response.requestId);
      if (response.ok) request.resolve(response.data ?? null);
      else request.reject(new Error(response.error || 'O Android não conseguiu concluir a solicitação.'));
    };
  }

  return {
    available: Boolean(channel),
    request(action, payload = {}) {
      if (!channel) return Promise.reject(new Error('O canal nativo está indisponível.'));
      const requestId = `android-${++nextRequestId}`;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(requestId);
          reject(new Error('O Android demorou para responder. Tente novamente.'));
        }, timeoutMs);
        pending.set(requestId, { resolve, reject, timer });
        try {
          channel.postMessage(JSON.stringify({ requestId, action, payload }));
        } catch (error) {
          clearTimeout(timer);
          pending.delete(requestId);
          reject(error instanceof Error ? error : new Error('Não foi possível enviar a solicitação ao Android.'));
        }
      });
    },
  };
}
