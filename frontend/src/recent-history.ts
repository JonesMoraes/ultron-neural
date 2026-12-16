import type { Persona } from "./persona-commands";

interface HistoryTurn {
  role: "user" | "assistant";
  text: string;
}

function validTurn(value: unknown): value is HistoryTurn {
  if (!value || typeof value !== "object") return false;
  const turn = value as Partial<HistoryTurn>;
  return (turn.role === "user" || turn.role === "assistant") && typeof turn.text === "string";
}

export function createRecentHistory(
  currentPersona: () => Persona,
  replace: (turns: HistoryTurn[]) => void,
) {
  let pending: AbortController | null = null;

  function cancel() {
    pending?.abort();
    pending = null;
  }

  async function load() {
    cancel();
    const persona = currentPersona();
    const request = new AbortController();
    pending = request;
    try {
      const response = await fetch(`/api/memory/recent?persona=${persona}`, { signal: request.signal });
      if (!response.ok) return;
      const data = await response.json();
      if (pending !== request || persona !== currentPersona()) return;
      if (!Array.isArray(data?.turns) || !data.turns.every(validTurn)) return;
      replace(data.turns.slice(-120));
    } catch {
      // Keep the current conversation if the endpoint is unavailable or cancelled.
    } finally {
      if (pending === request) pending = null;
    }
  }

  return { load, cancel };
}
