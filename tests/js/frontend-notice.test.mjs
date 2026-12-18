import test from 'node:test';
import assert from 'node:assert/strict';
import {loadModule} from './frontend-module.mjs';

test('warnings replace prior info, redact credential fields and release the timer', () => {
  const pending = new Set();
  const {createNotice} = loadModule('notice', {
    setTimeout(fn) { const timer = {fn}; pending.add(timer); return timer; },
    clearTimeout(timer) { pending.delete(timer); },
  });
  const element = {style:{}, classList:{toggle(key, flag) { this[key] = flag; }}};
  const show = createNotice(element);
  show('info', 10, true);
  const [old] = pending;
  show('Bearer dummy, api_key=placeholder&n=2 token=example', 30);
  assert.equal(pending.has(old), false);
  assert.equal(element.classList['is-info'], false);
  assert.equal(element.textContent, 'Bearer [redacted], api_key=[redacted]&n=2 token=[redacted]');
  show.cancel();
  assert.equal(pending.size, 0);
  assert.equal(element.style.opacity, '0');
});
