import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { BrowserBridge } from '../../tools/browser-agent/src/bridge.mjs';

const requireFrontend = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = requireFrontend('jsdom');
const marker = 'synthetic-sensitive-value';
const protectedCases = [{ name: 'password sem autocomplete', type: 'password', autocomplete: '' }];
for (const token of ['current-password', 'new-password', 'one-time-code', 'cc-number', 'cc-csc']) {
  for (const [name, separator] of [['espaço', ' '], ['tab', '\t'], ['LF', '\n'], ['CR', '\r'], ['FF', '\f']]) {
    protectedCases.push({
      name: token + ' / ' + name,
      type: 'text',
      autocomplete: separator + 'SECTION-login' + separator + token.toUpperCase() + separator,
    });
  }
}

function fixture(t, { type = 'text', autocomplete = '', protectedValue = false, placeholder = '' } = {}) {
  const dom = new JSDOM('<!doctype html><title>Fixture</title><input id="field">', {
    url: 'https://fixture.invalid/', runScripts: 'outside-only',
  });
  t.after(() => dom.window.close());
  const { window } = dom;
  const input = window.document.getElementById('field');
  input.type = type;
  input.setAttribute('autocomplete', autocomplete);
  input.placeholder = placeholder;
  input.value = marker;
  input.getBoundingClientRect = () => ({ left: 10, top: 10, right: 110, bottom: 30, width: 100, height: 20 });
  input.scrollIntoView = () => {};
  window.requestAnimationFrame = callback => { queueMicrotask(() => callback(0)); return 1; };
  window.setTimeout = callback => { queueMicrotask(callback); return 1; };
  const descriptor = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
  if (protectedValue) {
    Object.defineProperty(input, 'value', {
      get() { throw new Error('Leitura indevida do valor protegido'); },
      set(value) { descriptor.set.call(this, value); },
    });
  }
  // Usar os métodos reais sem construtor, pipe, sessão ou conexão de navegador.
  const bridge = Object.create(BrowserBridge.prototype);
  bridge.evalInTab = async (_tab, expression) => window.eval(expression);
  bridge.send = async () => ({});
  return { bridge, input, value: () => descriptor.get.call(input) };
}

for (const scenario of protectedCases) {
  test('snapshot protege ' + scenario.name, async t => {
    const { bridge } = fixture(t, { ...scenario, protectedValue: true });
    const result = await bridge.snap(1);
    assert.equal(result.elements.length, 1, 'o campo deve ser descoberto, não omitido');
    assert.equal(result.elements[0].text, '[campo protegido]');
    assert.equal(JSON.stringify(result).includes(marker), false);
  });

  test('digitação protege ' + scenario.name, async t => {
    const { bridge, value } = fixture(t, { ...scenario, protectedValue: true });
    const result = await bridge.type(1, '#field', marker, { clear: true });
    assert.equal(result.success, true);
    assert.equal(value(), marker, 'a digitação deve continuar funcionando');
    assert.equal(result.value, '[campo protegido]');
    assert.equal(JSON.stringify(result).includes(marker), false);
  });
}

test('snapshot preserva placeholder de password sem ler value', async t => {
  const { bridge } = fixture(t, { type: 'password', protectedValue: true, placeholder: 'Senha' });
  const result = await bridge.snap(1);
  assert.equal(result.elements[0].text, 'Senha');
  assert.equal(JSON.stringify(result).includes(marker), false);
});

test('snapshot preserva valor de campo público e não confunde prefixo de token', async t => {
  const { bridge } = fixture(t, { autocomplete: 'section-login not-one-time-code' });
  const result = await bridge.snap(1);
  assert.equal(result.elements[0].text, marker);
});

test('digitação preserva retorno de campo público', async t => {
  const { bridge, value } = fixture(t, { autocomplete: 'username' });
  const result = await bridge.type(1, '#field', 'public-value', { clear: true });
  assert.equal(result.success, true);
  assert.equal(value(), 'public-value');
  assert.equal(result.value, 'public-value');
});
