export interface NativeBridge {
  readonly available: boolean;
  request<T = unknown>(action: string, payload?: Record<string, unknown>): Promise<T>;
}

export function createNativeBridge(
  channel: { postMessage(message: string): void; onmessage: ((event: MessageEvent<string>) => void) | null } | null,
  options?: { timeoutMs?: number }
): NativeBridge;
