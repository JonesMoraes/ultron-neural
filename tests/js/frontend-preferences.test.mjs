import assert from 'node:assert/strict';
import test from 'node:test';
import {loadModule} from './frontend-module.mjs';

test('microphone preferences preserve the existing key and reject malformed values', () => {
  const values = new Map();
  const mic = loadModule('mic-preferences', {localStorage: {
    getItem: key => values.get(key), setItem: (key, val) => values.set(key, val),
  }});
  assert.equal(mic.readMicProtection(), false);
  values.set('elo_mic_mode', 'invalid');
  assert.equal(mic.readMicProtection(), false);
  mic.saveMicProtection(true);
  assert.equal(values.get('elo_mic_mode'), 'protected');
  assert.equal(mic.readMicProtection(), true);
  mic.saveMicProtection(false);
  assert.equal(values.get('elo_mic_mode'), 'open');
});

test('blocked storage cannot prevent initialization or mode changes', () => {
  const mic = loadModule('mic-preferences');
  assert.equal(mic.readMicProtection(), false);
  assert.doesNotThrow(() => mic.saveMicProtection(true));
});
