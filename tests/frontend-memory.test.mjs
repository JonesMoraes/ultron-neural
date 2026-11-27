import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const source = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
const start = source.indexOf('async function loadRecentMemory()');
const end = source.indexOf('// ── Boot', start);
const fn = source.slice(start, end)
  .replace(': Promise<void>', '')
  .replace(' as { turns?: { role: "user" | "assistant"; text: string }[] }', '');

function context(fetch) {
  const messages = [];
  const ctx = vm.createContext({ activePersona: 'maya', fetch,
    conversationLogEl: { innerHTML: 'historico-antigo' },
    appendMessage: (role, text) => messages.push({ role, text }),
  });
  vm.runInContext('let memoryLoadId=0;\n' + fn, ctx);
  return { ctx, messages };
}

test('history request selects Maya and clears old messages on empty history', async () => {
  let url;
  const { ctx } = context(async requested => {
    url = requested;
    return { ok: true, json: async () => ({ turns: [] }) };
  });
  await ctx.loadRecentMemory();
  assert.equal(url, '/api/memory/recent?persona=maya');
  assert.equal(ctx.conversationLogEl.innerHTML, '');
});

test('late response cannot overwrite the other persona conversation', async () => {
  let resolve;
  const { ctx, messages } = context(() => new Promise(r => { resolve = r; }));
  const pending = ctx.loadRecentMemory();
  ctx.activePersona = 'elo';
  resolve({ ok: true, json: async () => ({ turns: [{ role: 'user', text: 'privado-maya' }] }) });
  await pending;
  assert.deepEqual(messages, []);
});
