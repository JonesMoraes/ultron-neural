import assert from 'node:assert/strict';
import test from 'node:test';
import {loadModule} from './frontend-module.mjs';

function context(fetch) {
  const messages = [];
  const ctx = {activePersona:'jinx', conversationLogEl:{innerHTML:'historico-antigo'}};
  const {createRecentHistory} = loadModule('recent-history', {fetch, AbortController});
  const history = createRecentHistory(() => ctx.activePersona, turns => {
    ctx.conversationLogEl.innerHTML = '';
    messages.splice(0, messages.length, ...turns);
  });
  ctx.loadRecentMemory = history.load;
  return {ctx, messages, history};
}

test('history request selects Jinx and clears old messages on empty history', async () => {
  let url;
  const { ctx } = context(async requested => {
    url = requested;
    return { ok: true, json: async () => ({ turns: [] }) };
  });
  await ctx.loadRecentMemory();
  assert.equal(url, '/api/memory/recent?persona=jinx');
  assert.equal(ctx.conversationLogEl.innerHTML, '');
});

test('late response cannot overwrite the other persona conversation', async () => {
  let resolve;
  const { ctx, messages } = context(() => new Promise(r => { resolve = r; }));
  const pending = ctx.loadRecentMemory();
  ctx.activePersona = 'elo';
  resolve({ ok: true, json: async () => ({ turns: [{ role: 'user', text: 'privado-jinx' }] }) });
  await pending;
  assert.deepEqual(messages, []);
});

function response(text) {
  return {ok:true, json:async () => ({turns:[{role:'user', text}]})};
}

test('a newer load for the same persona wins even if the first ignores abort', async () => {
  const requests = [];
  const {history, messages} = context((url, {signal}) =>
    new Promise(resolve => requests.push({resolve, signal})));
  const first = history.load();
  const latest = history.load();
  assert.ok(requests[0].signal.aborted);
  requests[1].resolve(response('new'));
  await latest;
  requests[0].resolve(response('old'));
  await first;
  assert.equal(messages[0].text, 'new');
});

test('a new live message cancels history without clearing the conversation', async () => {
  let resolve;
  const {history, ctx} = context(() => new Promise(r => { resolve = r; }));
  const pending = history.load();
  history.cancel();
  resolve(response('late'));
  await pending;
  assert.equal(ctx.conversationLogEl.innerHTML, 'historico-antigo');
});

test('malformed history cannot partially replace existing messages', async () => {
  const {ctx, history} = context(async () => ({ok:true, json:async () => ({
    turns:[{role:'user', text:'valid'}, {role:'system', text:'invalid'}],
  })}));
  await history.load();
  assert.equal(ctx.conversationLogEl.innerHTML, 'historico-antigo');
});
