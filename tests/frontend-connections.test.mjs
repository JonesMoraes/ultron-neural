import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
const source = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
test('frontend websocket URLs match the commercial backend default ports', () => {
  const ws = source.match(/^const WS_URL = .*;$/m)?.[0];
  const live = source.match(/^const LIVE_WS_URL = .*;$/m)?.[0];
  const ctx = { window: { location: { hostname: '127.0.0.1' } } };
  const urls = vm.runInNewContext(`${ws}\n${live}\n[WS_URL,LIVE_WS_URL]`, ctx);
  assert.equal(urls[0], 'ws://127.0.0.1:18765');
  assert.equal(urls[1], 'ws://127.0.0.1:18766');
});
