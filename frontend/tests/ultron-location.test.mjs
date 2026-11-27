import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { JSDOM } from 'jsdom';

function setup(t) {
  const dom = new JSDOM(`
    <button id="btn-location-current" type="button"></button>
    <button id="btn-geocode-city" type="button"></button>
    <p id="location-current-feedback"></p>
    <input id="setting-city" value="São Paulo">
    <input id="setting-state" value="SP">
    <input id="setting-country" value="BR">
    <input id="setting-latitude" value="-23">
    <input id="setting-longitude" value="-46">
    <input id="setting-location-confirmed" type="checkbox" checked>
  `, { runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  let respond;
  let reject;
  Object.defineProperty(dom.window.navigator, 'geolocation', {
    value: { getCurrentPosition(success, failure) { respond = success; reject = failure; } },
  });
  dom.window.eval(readFileSync(new URL('../public/ultron-localizacao.js', import.meta.url), 'utf8'));
  const field = id => dom.window.document.getElementById(id);
  return { field, click: () => field('btn-location-current').click(),
    accept: () => respond({ coords: { latitude: 0, longitude: -43.1729 } }),
    deny: () => reject({ code: 1 }) };
}

test('fills both coordinates and requires confirmation without saving', t => {
  const { field, click, accept } = setup(t);
  click();
  assert.equal(field('btn-location-current').disabled, true);
  accept();
  assert.equal(field('setting-latitude').value, '0');
  assert.equal(field('setting-longitude').value, '-43.1729');
  assert.equal(field('setting-location-confirmed').checked, false);
  assert.equal(field('setting-city').value, 'São Paulo');
  assert.equal(field('btn-location-current').disabled, false);
});

test('preserves settings when the browser denies location', t => {
  const { field, click, deny } = setup(t);
  click();
  deny();
  assert.equal(field('setting-latitude').value, '-23');
  assert.equal(field('setting-location-confirmed').checked, true);
  assert.match(field('location-current-feedback').textContent, /permissão/i);
});

test('leaves newer manual edits in place', t => {
  const { field, click, accept } = setup(t);
  click();
  field('setting-latitude').value = '-20';
  accept();
  assert.equal(field('setting-latitude').value, '-20');
  assert.equal(field('setting-longitude').value, '-46');
});

