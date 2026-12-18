import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createRequire } from 'node:module';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const html = readFileSync(new URL('../../frontend/index.html', import.meta.url), 'utf8');
const script = readFileSync(new URL('../../frontend/public/ultron-localizacao.js', import.meta.url), 'utf8');

test('location panel selects a city and tests the forecast without saving', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  dom.window.fetch = async (url, options) => {
    const body = JSON.parse(options.body);
    calls.push({ url: String(url), body });
    if (String(url) === '/api/config/geocode') {
      return { ok: true, json: async () => ({ ok: true, choices: [{
        city: 'São Paulo', state: 'SP', country: 'BR', latitude: -23.55, longitude: -46.63,
      }] }) };
    }
    return { ok: true, json: async () => ({
      ok: true, provider: 'MET Norway', temp_c: 21.4, updated_at: '2026-12-04T09:00:00Z',
    }) };
  };
  dom.window.eval(script);
  const doc = dom.window.document;
  const search = doc.getElementById('location-query');
  search.value = 'São Paulo';
  doc.getElementById('location-find').click();
  await new Promise(resolve => setTimeout(resolve, 0));
  doc.querySelector('#location-options button').click();

  assert.equal(doc.getElementById('setting-city').value, 'São Paulo');
  assert.equal(doc.getElementById('setting-location-confirmed').checked, true);
  assert.match(doc.getElementById('location-selection').textContent, /São Paulo · SP · BR/);
  assert.equal(doc.getElementById('location-weather-test').disabled, false);

  doc.getElementById('location-weather-default').click();
  doc.getElementById('location-weather-test').click();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(calls.length, 2);
  assert.equal(calls[1].url, '/api/config/weather/test');
  assert.deepEqual(calls[1].body, {
    latitude: -23.55,
    longitude: -46.63,
    weather_user_agent: 'ULTRON-Neural/2.8.1 (Jones Moraes; https://github.com/JonesMoraes/ultron-neural)',
  });
  assert.match(doc.getElementById('location-weather-status').textContent, /Conexão funcionando com MET Norway/);
});

test('location panel hides duplicate city editors and keeps coordinates advanced', () => {
  const dom = new JSDOM(html);
  const doc = dom.window.document;
  assert.equal(doc.querySelector('#setting-city').parentElement.hidden, true);
  assert.equal(doc.querySelector('#setting-state').parentElement.hidden, true);
  assert.equal(doc.querySelector('#setting-country').parentElement.hidden, true);
  assert.equal(doc.querySelector('#location-manual').open, false);
  assert.ok(doc.getElementById('location-weather-test'));
  dom.window.close();
});
