import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';
import vm from 'node:vm';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');

function load(name, globals = {}) {
  const source = readFileSync(new URL('../../frontend/src/' + name + '.ts', import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  });
  const context = { exports: {}, ...globals };
  vm.runInNewContext(outputText, context);
  return context.exports;
}

test('Live audio preserves bytes across chunk boundaries and averages 48 kHz input', () => {
  const codec = load('live-audio-codec', { atob, btoa });
  const bytes = Uint8Array.from({ length: 16389 }, (_, i) => i % 256);
  const encoded = codec.arrayBufferToBase64(bytes.buffer);
  assert.deepEqual(new Uint8Array(codec.base64ToArrayBuffer(encoded)), bytes);
  const samples = Float32Array.of(1, 0, -1, 0.5, 0.5, 0.5);
  assert.deepEqual([...codec.downsampleBuffer(samples, 48000, 16000)], [0, 0.5]);
  assert.equal(codec.downsampleBuffer(samples, 16000, 16000), samples);
});

test('PCM uses little endian, unity gain for dedicated mics and bounded webcam gain', () => {
  const { floatTo16BitPCM } = load('live-audio-codec');
  const input = Float32Array.of(-0.5, 0, 0.5, 2);
  const normal = new DataView(floatTo16BitPCM(input));
  const webcam = new DataView(floatTo16BitPCM(input, true));
  assert.equal(normal.getInt16(0, true), -16384);
  assert.equal(normal.getInt16(2, true), 0);
  assert.equal(normal.getInt16(4, true), 16383);
  assert.ok(webcam.getInt16(4, true) > normal.getInt16(4, true));
  assert.ok(webcam.getInt16(6, true) >= 32000);
});

test('agenda spring cancels pending animation and honors reduced motion', () => {
  let reduced = false;
  let scheduled;
  const { createDampedSpring } = load('damped-spring', {
    window: { matchMedia: () => ({ matches: reduced }) },
    requestAnimationFrame(callback) { scheduled = callback; return 1; },
    cancelAnimationFrame() { scheduled = null; },
  });
  let position = 0;
  const options = { from: 0, onUpdate(value) { position = value; } };
  const spring = createDampedSpring(options);
  spring.set(100);
  scheduled();
  assert.ok(position > 0 && position < 100);
  spring.teleport(40);
  assert.equal(position, 40);
  assert.equal(scheduled, null);
  reduced = true;
  createDampedSpring(options).set(80);
  assert.equal(position, 80);
  assert.equal(scheduled, null);
});

test('superseded morph sounds cannot start a late fallback, and teardown releases audio', async () => {
  const window = {};
  const played = [];
  let rejectFirst;
  let muted = false;
  let closed = 0;
  window.AudioContext = class {
    async close() { closed++; }
    createGain() { return { gain: { setValueAtTime() {} }, connect() {} }; }
  };
  class Audio {
    constructor(src) { this.src = src; }
    pause() { this.paused = true; }
    play() {
      played.push(this);
      if (played.length === 1) return new Promise((_, reject) => { rejectFirst = reject; });
      return Promise.resolve();
    }
  }
  const sounds = load('ui-sounds', { window, Audio }).installUiSounds(() => muted);
  window.playCyberMorphSound();
  window.playCyberDemorphSound();
  rejectFirst(new Error('superseded'));
  await Promise.resolve();
  assert.equal(played.length, 2);
  assert.equal(played[0].paused, true);
  assert.match(played[1].src, /morph_reset_custom\.mp3$/);
  sounds.playEloUiSound();
  muted = true;
  sounds.playFaceMorphSound();
  assert.equal(played.length, 2);
  sounds.close();
  sounds.close();
  assert.equal(played[1].paused, true);
  assert.equal(closed, 1);
});

test('Base64 encoding preserves exact bytes with native and legacy WebView implementations', () => {
  class LegacyBytes extends Uint8Array {}
  Object.defineProperty(LegacyBytes.prototype, 'toBase64', {value: undefined});
  class NativeBytes extends Uint8Array {
    toBase64() { return Buffer.from(this).toString('base64'); }
  }
  const legacy = load('live-audio-codec', {Uint8Array: LegacyBytes, btoa});
  const native = load('live-audio-codec', {Uint8Array: NativeBytes});
  for (const length of [0, 1, 2, 3, 8191, 8192, 8193, 65537]) {
    const bytes = Uint8Array.from({length}, (_, i) => i % 256);
    const expected = Buffer.from(bytes).toString('base64');
    assert.equal(legacy.arrayBufferToBase64(bytes.buffer), expected);
    assert.equal(native.arrayBufferToBase64(bytes.buffer), expected);
  }
});
