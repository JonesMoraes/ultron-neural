export type Persona = 'elo' | 'maya';

let names: Record<Persona, string> = { elo: 'ULTRON', maya: 'Maya' };
export function configurePersonaNames(cfg: { agent_name?: string; maya_name?: string }) {
  names = { elo: cfg.agent_name?.trim() || 'ULTRON', maya: cfg.maya_name?.trim() || 'Maya' };
}
export function personaName(persona: Persona): string { return names[persona]; }
function normalizedName(name: string): string {
  return name.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[,.!?]/g, ' ').replace(/\s+/g, ' ').trim();
}

export function personaCommand(text: string): Persona | null {
  if (!text) return null;
  const clean = text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[,.!?]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  // Bloqueio de negações ou perguntas informativas
  if (/\b(?:nao|nunca|nem|sem|como|quem|qual|quando|onde|porque|por que|disse)\b/.test(clean)) {
    return null;
  }

  const aliases: Record<string, Persona> = { elo: 'elo', ello: 'elo', helo: 'elo', maya: 'maya', maia: 'maya' };
  if (normalizedName(names.elo) !== normalizedName(names.maya)) {
    for (const persona of ['elo', 'maya'] as Persona[]) {
      const name = normalizedName(names[persona]);
      if (!Object.prototype.hasOwnProperty.call(aliases, name)) aliases[name] = persona;
    }
  }
  for (const name of Object.keys(aliases).sort((a, b) => b.length - a.length)) {
    if ([name, `so ${name}`, `vem ${name}`, `ola ${name}`, `oi ${name}`].includes(clean)) return aliases[name];
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const verb = '(?:chama|chame|chamar|ativa|ative|ativar|troca|troque|trocar|muda|mude|mudar|passa|passe|passar|coloca|coloque|colocar|bota|bote|botar|volta|volte|voltar|transforma|transforme|transformar|vira|vire|virar|quero|queria|falar com)';
    if (new RegExp('\\b' + verb + '(?:\\s+(?:para|pra|pro|com|a|o|na|no|em|de)){0,2}\\s+' + escaped + '(?=$|\\s)').test(clean)) return aliases[name];
  }

  return null;
}

