import assert from 'node:assert/strict';
import test from 'node:test';
import {setupCard} from './hud-test-utils.mjs';

const markup = '"><img src=x onerror="bad()">';

test('smart home renders device names as text and ignores invalid colors', t => {
  const {w, hud} = setupCard(t, 'smart-home');
  w.showHolographicSmartHome({
    device_type:'light', title:markup, subtitle:markup, status:markup, color:markup,
    devices:[{name:markup, state:'on', rgb:[markup,0,0], brightness:markup},
      {name:'Led Sala', state:'on', rgb:[1,2,3], brightness:75}],
  });
  assert.equal(hud.querySelector('img,[onerror]'), null);
  assert.equal(hud.querySelector('.hud-smart-title').title, markup);
  assert.deepEqual([...hud.querySelectorAll('.hud-smart-dev-name')].map(el => el.textContent), [markup, 'Sala']);
  assert.match(hud.textContent, /75%/);
});

test('RAM panel treats process names, commands and server labels as text', t => {
  const {w, hud} = setupCard(t, 'ram');
  w.showHolographicTopRam({title:markup, servers:[{server_name:markup,
    processes:[{name:markup, raw_cmd:markup, pid:42, user:markup, mem_percent:12, rss_mb:200}]}]});
  assert.equal(hud.querySelector('img,[onerror]'), null);
  assert.equal(hud.querySelector('.hud-ram-proc-name').title, markup);
  assert.equal(hud.querySelector('.hud-ram-meter-fill').style.width, '60%');
});

test('telemetry can display the dashboard directly without starting the scan', t => {
  const {w, hud} = setupCard(t, 'telemetry');
  w.showHolographicServerTelemetry({skip_scan:true, title:markup, servers:[{name:markup, status:'ONLINE'}]});
  assert.equal(w.isScanning(), false);
  assert.equal(hud.querySelector('img,[onerror]'), null);
  assert.equal(hud.querySelector('.hud-server-title').textContent, markup);
});

test('cancelling the hardware scan prevents a delayed dashboard reveal', t => {
  const {w, hud} = setupCard(t, 'telemetry');
  const pending = new Map();
  let id = 0;
  w.setTimeout = (fn, ms) => { pending.set(++id, {fn, ms}); return id; };
  w.clearTimeout = key => pending.delete(key);
  w.showHolographicServerTelemetry({servers:[]});
  assert.ok(w.isScanning());
  const [key, lock] = [...pending].find(([, timer]) => timer.ms <= 1450);
  pending.delete(key);
  lock.fn();
  assert.ok(hud.querySelector('.is-locking'));
  assert.ok([...pending.values()].some(timer => timer.ms === 300));
  w.resetScan();
  assert.equal(w.isScanning(), false);
  assert.ok([...pending.values()].every(timer => timer.ms > 1450));
});
