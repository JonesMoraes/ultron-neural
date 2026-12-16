import test from 'node:test';
import assert from 'node:assert/strict';
import {loadModule} from './frontend-module.mjs';

test('PCM queue buffers the first chunk, pads the last and discards interrupted audio', () => {
  const pending = new Map(), played = [];
  let id = 0;
  const {createPcmQueue} = loadModule('live-pcm-queue', {
    setTimeout(fn) { pending.set(++id, fn); return id; },
    clearTimeout(key) { pending.delete(key); },
  });
  const queue = createPcmQueue((pcm, audible) => played.push([pcm.length, audible]));
  const chunk = new Int16Array(1920);
  queue.enqueue(chunk);
  assert.equal(played.length, 0);
  queue.enqueue(chunk);
  queue.enqueue(chunk);
  queue.enqueue(chunk.subarray(0, 100));
  queue.finishTurn();
  assert.deepEqual(played, [[3840,3840], [1920,1920], [1540,100]]);
  queue.enqueue(chunk);
  assert.equal(pending.size, 1);
  queue.reset();
  assert.equal(pending.size, 0);
  assert.equal(queue.pending, 0);
});

test('mic monitor excludes protected frames and resets each reporting window', () => {
  const monitor = loadModule('microphone-monitor').createMicrophoneMonitor(0);
  function window(start, suppressed, peak) {
    let result;
    for (let i=1; i<=20; i++) {
      result = monitor(start + i*400, {peak, rms:0.1, assistantSpeaking:true, suppressed, bargeIn:false});
      if (i < 20) assert.equal(result, null);
    }
    return result;
  }
  assert.equal(window(0, true, 0.2), null);
  assert.equal(window(8000, false, 0.2).echo_leakage, true);
  assert.equal(window(16000, true, 1).clipping_rate, 1);
  assert.equal(window(24000, true, 0.2), null);
});

test('PCM reuses single blocks, merges in order and never fades the input in place', () => {
  const played = [];
  const {createPcmQueue} = loadModule('live-pcm-queue', {setTimeout, clearTimeout});
  const queue = createPcmQueue(pcm => played.push(pcm));
  const first = new Int16Array(1920).fill(1);
  const second = new Int16Array(1920).fill(2);
  queue.enqueue(first);
  queue.enqueue(second);
  assert.deepEqual([...played[0]], [...first, ...second]);
  queue.enqueue(second);
  assert.equal(played[1], second);
  const tail = first.subarray(10, 110);
  queue.enqueue(tail);
  queue.finishTurn();
  assert.equal(played[2].length, tail.length + 1440);
  assert.equal(played[2][99], 0);
  assert.ok(played[2].subarray(100).every(value => value === 0));
  assert.ok(first.every(value => value === 1));
});
