import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicWebSearch(', '// ── Holographic Clock', 'hudSearchContainer');
test('search query and result metadata remain literal without extra DOM elements', t => {
  const {w,hud} = setup(t);
  const bad = '<img src=x onerror="bad()"><script>bad()</script>';
  w.showHolographicWebSearch(bad, [{title:bad, snippet:bad, domain:bad, link:'https://example.org/'}]);
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length, 0);
  assert.ok(hud.querySelector('.hud-search-banner-query').textContent.includes(bad));
  for (const selector of ['.hud-card-title','.hud-card-snippet','.hud-card-domain'])
    assert.equal(hud.querySelector(selector).textContent, bad);
});
test('search disables executable and credential-bearing URLs instead of exposing a clickable link', t => {
  const {w,hud} = setup(t);
  for (const link of ['javascript:alert(1)', 'data:text/html,hello', 'file:///C:/secret', 'https://user:secret@example.org/']) {
    w.showHolographicWebSearch('query', [{title:'Result', link}]);
    assert.equal(hud.querySelector('.hud-card-title').getAttribute('href'), null);
  }
});
test('search preserves safe links and accents without claiming fabricated latency or TLS measurements', t => {
  const {w,hud} = setup(t);
  const link = 'https://example.org/?q=%22&lang=pt';
  w.showHolographicWebSearch('São João', [{title:'Título & informação', link}]);
  assert.equal(hud.querySelector('.hud-card-title').href, link);
  assert.equal(hud.querySelector('.hud-card-title').target, '_blank');
  assert.equal(hud.querySelector('.hud-card-title').rel, 'noopener noreferrer');
  assert.equal(hud.querySelector('.hud-card-title').textContent, 'Título & informação');
  assert.ok(!/32ms|24ms|TLS v1\.3|100% ANALISADO/.test(hud.textContent));
});
test('search ignores malformed results and keeps the four-card limit', t => {
  const {w,hud} = setup(t);
  w.showHolographicWebSearch('query', [null, 7, ...Array.from({length:6}, (_,i) => ({title:`Result ${i}`,link:'https://example.org/'}))]);
  assert.equal(hud.querySelectorAll('.hud-search-card').length, 4);
  w.showHolographicWebSearch('query', {invalid:true});
  assert.equal(hud.querySelectorAll('.hud-search-card').length, 0);
});
test('search switches cleanly between single-focus mode (1 result) and multi-tab mode (>=2 results)', t => {
  const {w,hud} = setup(t);
  w.showHolographicWebSearch('cotação dólar hoje', [{
    title: 'Dólar Comercial Agora',
    link: 'https://economia.exemplo.br/dolar',
    snippet: 'Cotação atualizada em tempo real.',
  }]);
  assert.ok(hud.querySelector('.hud-single-lock-stage'), 'single-focus stage should render for 1 result');
  assert.ok(hud.querySelector('.hud-search-card.is-single-focus'), 'single-focus card class should be applied');
  assert.equal(hud.querySelector('.hud-flytabs-viewport'), null, 'multi-tab viewport must not render in single-focus mode');
  assert.equal(hud.querySelector('.hud-single-open-link')?.getAttribute('href'), 'https://economia.exemplo.br/dolar');

  w.showHolographicWebSearch('inteligência artificial', [
    {title: 'Artigo 1', link: 'https://a.example.org/', snippet: 'Resumo 1'},
    {title: 'Artigo 2', link: 'https://b.example.org/', snippet: 'Resumo 2'},
    {title: 'Artigo 3', link: 'https://c.example.org/', snippet: 'Resumo 3'},
  ]);
  assert.ok(hud.querySelector('.hud-flytabs-viewport'), 'flying tabs viewport should render for multiple results');
  assert.equal(hud.querySelectorAll('.hud-search-tab-pill').length, 3);
  assert.equal(hud.querySelector('.hud-single-lock-stage'), null, 'single-focus stage must not render for multiple results');
});
