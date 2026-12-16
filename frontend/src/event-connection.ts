interface EventConnectionOptions {
  open(): WebSocket;
  onOpen(): void;
  onMessage(event: MessageEvent): void;
  onClose(): void;
  onError(): void;
  retryMs: number;
}

export function createEventConnection(options: EventConnectionOptions) {
  let current: WebSocket | null = null;
  let retry: ReturnType<typeof setTimeout> | null = null;
  let disposed = false;

  function cancelRetry() {
    if (retry !== null) clearTimeout(retry);
    retry = null;
  }

  function connect() {
    if (disposed) return;
    cancelRetry();
    const previous = current;
    const socket = options.open();
    current = socket;
    previous?.close();

    socket.addEventListener("open", () => {
      if (current === socket) options.onOpen();
    });
    socket.addEventListener("message", event => {
      if (current === socket) options.onMessage(event);
    });
    socket.addEventListener("error", () => {
      if (current === socket) options.onError();
    });
    socket.addEventListener("close", () => {
      if (current !== socket) return;
      current = null;
      retry = setTimeout(connect, options.retryMs);
      options.onClose();
    });
  }

  function dispose() {
    disposed = true;
    cancelRetry();
    const previous = current;
    current = null;
    previous?.close();
  }

  return { connect, dispose };
}
