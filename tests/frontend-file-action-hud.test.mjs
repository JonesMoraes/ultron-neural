import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicFileAction(', '// ── Holographic Sports', 'hudFileActionContainer');
const bad = 'Nome" onmouseover="bad()"><img src=x onerror="bad()">';
for (const [action,data] of [
  ['create_document',{filename:bad}], ['delete_item',{item_name:bad,extension:bad}],
  ['open_app',{app_name:bad}], ['open_url',{url:bad}],
  ['create_folder',{folder_name:bad}], ['organize_folder',{dest_folder:bad}],
]) test(`file action ${action} keeps names and tooltip inert`, t => {
  const {w,hud} = setup(t);
  w.showHolographicFileAction(action, data);
  assert.equal(hud.querySelectorAll('img,script,[onerror],[onmouseover]').length,0);
  const title = hud.querySelector('.hud-doc-name');
  assert.equal(title.title, bad);
  if (action !== 'open_url') assert.equal(title.textContent, bad);
});
test('file action malformed names do not crash and string false is not a folder', t => {
  const {w,hud} = setup(t);
  w.showHolographicFileAction('create_document', {filename:{unexpected:true}});
  assert.ok(hud.querySelector('.hud-doc-name').textContent.includes('documento'));
  w.showHolographicFileAction('delete_item', {filename:'Relatório.txt', is_folder:'false'});
  assert.ok(hud.querySelector('.hud-delete-action-kicker').textContent.includes('ARQUIVO'));
});
test('open_file reports the file opened rather than inventing a folder creation', t => {
  const {w,hud} = setup(t);
  w.showHolographicFileAction('open_file',{target:'Relatório final.pdf'});
  assert.equal(hud.querySelector('.hud-doc-name').textContent,'Relatório final.pdf');
  assert.ok(hud.querySelector('.hud-doc-action-kicker').textContent.includes('ARQUIVO'));
  assert.ok(!hud.textContent.includes('PASTA CRIADA'));
});
test('unknown file actions never fabricate a successful folder operation', t => {
  const {w,hud} = setup(t);
  w.showHolographicFileAction('unsupported_action', {target:'Example'});
  assert.equal(hud.childElementCount,0);
});
