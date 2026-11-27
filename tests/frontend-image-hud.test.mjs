import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicImage(', 'function showHolographicNews(', 'hudMediaContainer');
const pixel = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=';
test('image projection metadata cannot create markup or inline handlers', t => {
  const {w,hud} = setup(t);
  const bad = '"><script>bad()</script><img src=x onerror="bad()">';
  w.showHolographicImage({title:bad,caption:bad,source:bad,image_url:pixel});
  assert.equal(hud.querySelectorAll('script,[onerror]').length,0);
  assert.equal(hud.querySelectorAll('img').length,1);
  assert.equal(hud.querySelector('.hud-image-title').textContent,bad);
  assert.equal(hud.querySelector('.hud-image-title').title,bad);
  assert.equal(hud.querySelector('img').alt,bad);
  assert.equal(hud.querySelector('.hud-image-caption').textContent,bad);
});
test('image error uses a validated fallback once and stops retrying after a second failure', t => {
  const {w,hud} = setup(t);
  w.showHolographicImage({image_url:'https://example.org/main.png',thumbnail:'https://example.org/fallback.png'});
  const img = hud.querySelector('img');
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.src,'https://example.org/fallback.png');
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.hidden,true);
});
test('image fallback URL containing quotes remains an attribute value not code', t => {
  const {w,hud} = setup(t);
  w.showHolographicImage({image_url:'https://example.org/main.png',thumbnail:"https://example.org/fallback.png?x=';bad();//"});
  const img = hud.querySelector('img');
  assert.equal(img.getAttribute('onerror'),null);
  img.dispatchEvent(new w.Event('error'));
  assert.ok(img.src.startsWith('https://example.org/fallback.png?'));
});
test('image projection rejects active or credential-bearing sources and preserves raster data', t => {
  const {w,hud} = setup(t);
  for (const image_url of ['javascript:alert(1)','data:image/svg+xml,<svg onload="bad()"/>','file:///C:/private.png','https://u:p@example.org/a.png']) {
    w.showHolographicImage({image_url});
    assert.equal(hud.querySelector('img').getAttribute('src'),null);
  }
  w.showHolographicImage({image_url:pixel});
  assert.equal(hud.querySelector('img').getAttribute('src'),pixel);
});
test('image malformed metadata stays readable rather than throwing', t => {
  const {w,hud} = setup(t);
  w.showHolographicImage({title:7,source:{invalid:true},caption:false,image_url:[]});
  assert.ok(hud.querySelector('.hud-image-title').textContent.length > 0);
  assert.equal(hud.querySelector('img').hidden,true);
});
test('image error and unavailable states stay hidden even with the real display-block stylesheet', t => {
  const {w,hud} = setup(t);
  const style = w.document.createElement('style');
  style.textContent = readFileSync(new URL('../frontend/src/style.css',import.meta.url),'utf8');
  w.document.head.appendChild(style);
  w.showHolographicImage({image_url:'https://example.org/main.png'});
  let img = hud.querySelector('img');
  img.dispatchEvent(new w.Event('error'));
  assert.equal(w.getComputedStyle(img).display,'none');
  w.showHolographicImage({});
  img = hud.querySelector('img');
  assert.equal(w.getComputedStyle(img).display,'none');
});
