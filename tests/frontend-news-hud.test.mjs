import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicNews(', 'function showHolographicLocalMedia(', 'hudMediaContainer');
test('news metadata and thumbnail attributes do not create executable markup', t => {
  const {w,hud} = setup(t);
  const bad = '<img src=x onerror="bad()"><script>bad()</script>';
  w.showHolographicNews({title:bad,source:bad,snippet:bad,date:bad,image:'https://example.org/a.png" onload="bad()'});
  assert.equal(hud.querySelectorAll('script,[onerror],[onload]').length,0);
  assert.equal(hud.querySelectorAll('img').length,1);
  assert.equal(hud.querySelector('.hud-news-headline').textContent,bad);
  assert.equal(hud.querySelector('.hud-news-snippet').textContent,bad);
  assert.ok(hud.querySelector('.hud-image-source-tag').textContent.includes(bad));
});
test('news source links reject active schemes and embedded credentials while safe links remain usable', t => {
  const {w,hud} = setup(t);
  for (const url of ['javascript:alert(1)','data:text/html,x','file:///C:/private','https://u:p@example.org/']) {
    w.showHolographicNews({url});
    assert.equal(hud.querySelector('.hud-news-link').getAttribute('href'),null);
  }
  w.showHolographicNews({url:'https://example.org/article?q=%22&lang=pt'});
  assert.equal(hud.querySelector('.hud-news-link').href,'https://example.org/article?q=%22&lang=pt');
  assert.equal(hud.querySelector('.hud-news-link').rel,'noopener noreferrer');
});
test('news without a publication date does not invent today as the publication day', t => {
  const {w,hud} = setup(t);
  w.showHolographicNews({title:'Notícia'});
  assert.ok(hud.querySelector('.hud-image-source-tag').textContent.includes('Data não informada'));
});
test('news image failures are handled without inline code or repeated source assignments', t => {
  const {w,hud} = setup(t);
  w.showHolographicNews({image:'https://example.org/photo.png'});
  const img = hud.querySelector('img');
  assert.equal(img.getAttribute('onerror'),null);
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.hidden,true);
  assert.equal(img.getAttribute('src'),null);
});
test('news malformed fields use legible defaults rather than object representations', t => {
  const {w,hud} = setup(t);
  w.showHolographicNews({title:{bad:true},source:8,snippet:[],date:{bad:true},image:'data:image/svg+xml,<svg/>'});
  assert.equal(hud.querySelector('.hud-news-headline').textContent,'Notícia em Destaque');
  assert.ok(!hud.textContent.includes('[object Object]'));
  assert.equal(hud.querySelectorAll('img').length,0);
});
test('multi-news payload projects all fetched articles on screen safely and resets on single news', t => {
  const {w,hud} = setup(t);
  const bad = '<img src=x onerror="bad()"><script>bad()</script>';
  w.showHolographicNews({
    query: 'principais notícias do dia',
    articles: [
      {title: 'Notícia 1 ' + bad, source: 'Portal A', snippet: 'Resumo 1', date: '12/11/2026', url: 'https://a.example.org/1', image: 'https://a.example.org/1.png'},
      {title: 'Notícia 2', source: 'Portal B', snippet: 'Resumo 2', date: '12/11/2026', url: 'javascript:alert(1)', image: 'data:image/svg+xml,<svg/>'},
      {title: 'Notícia 3', source: 'Portal C', snippet: 'Resumo 3', date: '12/11/2026', url: 'https://c.example.org/3'},
      {title: 'Notícia 4', source: 'Portal D', snippet: 'Resumo 4', date: '', url: 'https://d.example.org/4'},
    ],
  });
  assert.equal(hud.classList.contains('is-large-view'), true);
  assert.equal(hud.classList.contains('is-multi-news'), true);
  const cards = hud.querySelectorAll('.hud-news-card');
  assert.equal(cards.length, 4);
  assert.equal(hud.querySelectorAll('script,[onerror],[onload]').length, 0);
  assert.ok(hud.querySelector('.hud-news-multi-header').textContent.includes('4'));
  assert.equal(cards[0].querySelector('.hud-news-headline').textContent, 'Notícia 1 ' + bad);
  assert.equal(cards[0].querySelector('.hud-news-link').href, 'https://a.example.org/1');
  assert.equal(cards[1].querySelector('.hud-news-link').getAttribute('href'), null);
  assert.equal(cards[1].querySelectorAll('img').length, 0);
  assert.equal(cards[3].querySelector('.hud-image-source-tag').textContent.includes('Data não informada'), true);

  hud.querySelector('.hud-news-close-btn').click();
  assert.equal(hud.innerHTML, '');
  assert.equal(hud.classList.contains('is-large-view'), false);
  assert.equal(hud.classList.contains('is-multi-news'), false);

  w.showHolographicNews({title: 'Notícia Única'});
  assert.equal(hud.querySelectorAll('.hud-news-card').length, 1);
  assert.equal(hud.classList.contains('is-large-view'), false);
});
