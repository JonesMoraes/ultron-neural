import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
const panel = readFileSync(new URL('../../frontend/src/ultron-remote-panel.js', import.meta.url), 'utf8');

function socketUrls(location, cookie = '') {
  const helpers = panel.slice(0, panel.indexOf('const computer =')).replaceAll('export ', '');
  const ws = source.match(/^const WS_URL = .*;$/m)?.[0];
  const live = source.match(/^const LIVE_WS_URL = .*;$/m)?.[0];
  const constructors = [...source.matchAll(/new WebSocket\((`[^`]+`)\)/g)].map(match => match[1]);
  assert.equal(constructors.length, 2);
  return vm.runInNewContext(`${helpers}\n${ws}\n${live}\n[${constructors.join(',')}]`, {
    window: { location }, location, document: { cookie }, URLSearchParams,
    activePersona: 'jinx', socketQuery: new URLSearchParams({ persona: 'jinx' }),
  });
}

test('frontend websocket URLs match the commercial backend default ports', () => {
  const urls = socketUrls({ protocol: 'http:', hostname: '127.0.0.1', host: '127.0.0.1:13000', port: '13000', search: '' });
  assert.deepEqual(Array.from(urls).sort(), ['ws://127.0.0.1:18765/?persona=jinx', 'ws://127.0.0.1:18766/?persona=jinx']);
});

test('remote websocket connections use the authenticated HTTPS gateway routes', () => {
  for (const hostname of ['ultron-example.trycloudflare.com', 'ultron.example-tailnet.ts.net']) {
    const urls = socketUrls({ protocol: 'https:', hostname, host: hostname, port: '', search: '?ws_port=1&live_port=2' });
    assert.deepEqual(Array.from(urls).sort(), [
      `wss://${hostname}/remote/ws/events?persona=jinx`,
      `wss://${hostname}/remote/ws/live?persona=jinx`,
    ]);
  }
});

test('local websocket connections preserve custom backend ports', () => {
  const urls = socketUrls({ protocol: 'http:', hostname: 'localhost', host: 'localhost:8765', port: '8765', search: '?ws_port=8767&live_port=8766' });
  assert.deepEqual(Array.from(urls).sort(), ['ws://localhost:8766/?persona=jinx', 'ws://localhost:8767/?persona=jinx']);
});
