import test from 'node:test';
import assert from 'node:assert/strict';
import { createNativeBridge } from '../../frontend/src/android/native-bridge.js';

function fakeChannel() {
  return { onmessage: null, sent: [], postMessage(message) { this.sent.push(message); } };
}

test('native bridge correlates an asynchronous response with its request', async () => {
  const channel = fakeChannel();
  const bridge = createNativeBridge(channel);
  const pending = bridge.request('chat.send', { text: 'Olá' });
  const request = JSON.parse(channel.sent[0]);
  channel.onmessage({ data: JSON.stringify({ requestId: request.requestId, ok: true, data: { text: 'Oi' } }) });
  assert.deepEqual(await pending, { text: 'Oi' });
});

test('native bridge exposes native errors without losing the request identity', async () => {
  const channel = fakeChannel();
  const bridge = createNativeBridge(channel);
  const pending = bridge.request('chat.send', { text: 'Olá' });
  const request = JSON.parse(channel.sent[0]);
  channel.onmessage({ data: JSON.stringify({ requestId: request.requestId, ok: false, error: 'Chave Gemini não configurada.' }) });
  await assert.rejects(pending, /Chave Gemini não configurada/);
});

test('native bridge rejects requests when the WebView channel is unavailable', async () => {
  const bridge = createNativeBridge(null);
  await assert.rejects(bridge.request('chat.send', { text: 'Olá' }), /canal nativo.*indisponível/i);
});
