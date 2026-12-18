import assert from 'node:assert/strict';
import test from 'node:test';
import {setupCard} from './hud-test-utils.mjs';
const setup = t => setupCard(t, 'clock');

test('clock date and seconds cannot create HTML elements', t => {
  const {w,hud}=setup(t);
  const bad='<img src=x onerror="bad()"><script>bad()</script>';
  w.showHolographicClock({time:'14:25',seconds:bad,date:bad});
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length,0);
  assert.equal(hud.querySelector('.hud-clock-date').textContent,bad);
  assert.match(hud.querySelector('.hud-clock-seconds').textContent,/^:\d{2}$/);
});
test('clock malformed inputs fall back without crashing or displaying object text', t => {
  const {w,hud}=setup(t);
  for(const payload of [{time:{}},null,{time:'99:80',seconds:[],date:{}}]) {
    w.showHolographicClock(payload);
    assert.match(hud.querySelector('.hud-clock-digits').textContent,/^\d{2}:\d{2}$/);
    assert.ok(!hud.textContent.includes('[object Object]'));
  }
});
test('clock does not promise Brasilia timezone or synchronization for an unspecified time', t => {
  const {w,hud}=setup(t);
  w.showHolographicClock('01:02:03',undefined,'Data informada');
  assert.equal(hud.querySelector('.hud-clock-digits').textContent,'01:02');
  assert.equal(hud.querySelector('.hud-clock-seconds').textContent,':03');
  assert.ok(!/BRT|UTC-3|BRASÍLIA|SINCRONISMO ATIVO/.test(hud.textContent));
});
test('clock preserves valid midnight zero components', t => {
  const {w,hud}=setup(t);
  w.showHolographicClock({time:'00:00',seconds:'00',date:'Dia informado'});
  assert.equal(hud.querySelector('.hud-clock-digits').textContent,'00:00');
  assert.equal(hud.querySelector('.hud-clock-seconds').textContent,':00');
});

test('replacing the clock cancels pending display and exit callbacks', t => {
  const {w, hud} = setup(t);
  const pending = new Map();
  let id = 0;
  w.setTimeout = fn => { pending.set(++id, fn); return id; };
  w.clearTimeout = key => pending.delete(key);
  w.showHolographicClock('01:00');
  w.showHolographicClock('02:00');
  assert.deepEqual([...pending.keys()], [2]);
  const exit = pending.get(2);
  pending.delete(2);
  exit();
  assert.ok(hud.querySelector('.is-exiting'));
  w.showHolographicClock('03:00');
  assert.deepEqual([...pending.keys()], [4]);
  assert.equal(hud.querySelector('.hud-clock-digits').textContent, '03:00');
});
