import { type Persona } from "./persona-commands";

export type DuoTarget = Persona | "both";
export type DuoRole = "reply" | "ask" | "answer";

const personaByName: Record<string, Persona> = { jinx: "jinx", ultron: "elo", elo: "elo" };
const namedAddress = /^(?:(?:ei|olá|oi)[,\s]+)?(jinx|ultron|elo)(?=$|[\s,:])[,\s:]+/i;
const sharedAddress = /^(?:(?:ei|olá|oi)[,\s]+)?(?:ambos|os dois|vocês dois|jinx\s+e\s+(?:ultron|elo)|(?:ultron|elo)\s+e\s+jinx)[,:]\s*/i;
const relay = /^(?:por favor[,\s]+)?(?:pergunt[ea](?:\s+(?:algo|uma coisa))?|faça\s+uma\s+pergunta)\s+(?:(?:para|pra)\s+(?:[oa]\s+)?|p(?:ro|ra)\s+|a[oa]?\s+)(jinx|ultron|elo)\b/i;

export function planDuoTurn(message: string, target: DuoTarget, active: Persona): { persona: Persona; role: DuoRole }[] {
  const shared = message.match(sharedAddress);
  const address = shared ? null : message.match(namedAddress);
  const recipients: DuoTarget = shared ? "both" : address ? personaByName[address[1].toLowerCase()] : target;
  const request = message.slice((shared || address)?.[0].length ?? 0);
  const recipient = request.match(relay);
  if (recipient) {
    const other = personaByName[recipient[1].toLowerCase()];
    const speaker = recipients === "both" ? (other === "elo" ? "jinx" : "elo") : recipients;
    if (speaker !== other) return [{ persona: speaker, role: "ask" }, { persona: other, role: "answer" }];
  }
  const first = recipients === "both" ? active : recipients;
  const turns: { persona: Persona; role: DuoRole }[] = [{ persona: first, role: "reply" }];
  if (recipients === "both") turns.push({ persona: first === "elo" ? "jinx" : "elo", role: "reply" });
  return turns;
}

interface DuoTurn {
  message: string;
  target: DuoTarget;
  active: Persona;
  signal: AbortSignal;
  name: (persona: Persona) => string;
  ask: (persona: Persona, role: DuoRole, context: string) => Promise<string>;
  display: (persona: Persona, reply: string) => void;
  speak?: (reply: string, persona: Persona) => Promise<void>;
}

export function createDuoConversation() {
  let history: string[] = [];

  async function run(turn: DuoTurn) {
    const { signal, message, target, active, speak } = turn;
    const transcript = [`Usuário: ${message}`];
    let playback = Promise.resolve();
    try {
      for (const { persona, role } of planDuoTurn(message, target, active)) {
        if (signal.aborted) return;
        const context = [...history, ...transcript.slice(1)].join("\n").slice(-12000);
        const reply = await turn.ask(persona, role, context);
        if (signal.aborted) return;
        transcript.push(`${turn.name(persona)}: ${reply}`);
        turn.display(persona, reply);
        if (speak) {
          playback = playback.then(async () => {
            if (!signal.aborted) await speak(reply, persona);
          });
        }
      }
    } finally {
      await playback;
      if (!signal.aborted) history = [...history, ...transcript].slice(-18);
    }
  }

  return { run, reset() { history = []; } };
}
