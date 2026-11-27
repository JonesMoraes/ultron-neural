import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicLocalMedia(', 'interface SmartHomeDeviceItem', 'hudMediaContainer');
const pixel = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=';
for (const file_type of ['image','pdf']) test(`local ${file_type} preview names paths details and alt text remain inert`, t => {
  const {w,hud} = setup(t);
  const bad = 'Arquivo" onmouseover="bad()"><img src=x onerror="bad()">';
  w.showHolographicLocalMedia({file_type,filename:bad,filepath:bad,details:bad,thumbnail:pixel});
  assert.equal(hud.querySelectorAll('script,[onerror],[onmouseover]').length,0);
  assert.equal(hud.querySelectorAll('img').length,1);
  assert.equal(hud.querySelector('img').alt,bad);
  const title = hud.querySelector(file_type === 'pdf' ? '.hud-local-filename' : '.hud-image-title');
  assert.equal(title.textContent,bad);
  assert.equal(title.title,bad);
});
test('local preview string false never claims the document was opened', t => {
  const {w,hud} = setup(t);
  for (const file_type of ['image','pdf']) {
    w.showHolographicLocalMedia({file_type,filename:'Relatório',thumbnail:pixel,opened:'false'});
    assert.ok(!hud.textContent.includes('Aberto no'));
  }
  w.showHolographicLocalMedia({file_type:'pdf',filename:'Relatório',thumbnail:pixel,opened:true});
  assert.ok(hud.textContent.includes('Aberto no'));
});
test('local preview rejects active sources and does not request the current document for an empty thumbnail', t => {
  const {w,hud} = setup(t);
  for (const thumbnail of ['', 'javascript:alert(1)','data:image/svg+xml,<svg/>','file:///C:/private.png']) {
    w.showHolographicLocalMedia({file_type:'pdf',thumbnail});
    const img = hud.querySelector('img');
    assert.equal(img.getAttribute('src'),null);
    assert.equal(img.hidden,true);
    assert.ok(!hud.textContent.includes('Miniatura gerada com sucesso'));
  }
});
test('local preview error hides the image while keeping the document information readable', t => {
  const {w,hud} = setup(t);
  w.showHolographicLocalMedia({file_type:'pdf',filename:'Relatório final.pdf',filepath:'Pasta autorizada',thumbnail:pixel});
  const img = hud.querySelector('img');
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.hidden,true);
  assert.equal(hud.querySelector('.hud-local-filename').textContent,'Relatório final.pdf');
});
