import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

function setupWorkspace(t) {
  const raw = readFileSync(new URL('../../frontend/src/holographic-workspace.ts', import.meta.url), 'utf8');
  const withoutImports = raw
    .replace(/^import .*?;\r?\n/gm, '')
    .replace('export function installHolographicWorkspace(', 'function installHolographicWorkspace(');
  const stubs = 'const plot = () => document.createElement("div"); const renderVisual = () => document.createElement("div"); const surface = () => document.createElement("div"); const svg = (tag) => document.createElement(tag);';
  const js = ts.transpileModule(stubs + '\n' + withoutImports, {
    compilerOptions: { target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const dom = new JSDOM('<!doctype html><html><body></body></html>', {
    url: 'http://127.0.0.1:13000/',
    runScripts: 'outside-only',
  });
  t.after(() => dom.window.close());
  const w = dom.window;
  w.MutationObserver = class { observe() {} disconnect() {} };
  w.matchMedia = () => ({ matches: false });
  w.eval(js);
  const ws = w.installHolographicWorkspace(() => {}, () => {});
  return { w, ws };
}

test('lateral action timeline renders friendly label, sanitized detail, duration and error safely', (t) => {
  const { w, ws } = setupWorkspace(t);
  const xssDetail = 'Relatório <img src=x onerror=alert(1)> (PDF)';
  ws.message({
    type: 'action_progress',
    id: 'act-1',
    name: 'create_document',
    stage: 'started',
    detail: xssDetail,
  });

  const item = w.document.querySelector('.holo-timeline-item');
  assert.ok(item);
  assert.equal(item.dataset.stage, 'started');
  assert.equal(item.querySelectorAll('img,script,[onerror]').length, 0);
  assert.equal(item.querySelector('.holo-timeline-title').textContent, 'Documento / PDF');
  assert.equal(item.querySelector('.holo-timeline-detail').textContent, xssDetail);
  assert.ok(item.querySelector('.holo-timeline-badge').textContent.includes('em andamento'));

  ws.message({
    type: 'action_progress',
    id: 'act-1',
    name: 'create_document',
    stage: 'finished',
    detail: xssDetail,
    duration_ms: 1500,
  });
  assert.equal(item.dataset.stage, 'finished');
  assert.equal(item.querySelector('.holo-timeline-badge').textContent, 'ok · 1.5s');

  ws.message({
    type: 'action_progress',
    id: 'act-2',
    name: 'run_powershell',
    stage: 'failed',
    detail: 'Start-Process notepad -Wait',
    duration_ms: 60000,
    error: 'Erro: Tempo limite de 60s atingido <script>bad()</script>',
  });
  const items = w.document.querySelectorAll('.holo-timeline-item');
  assert.equal(items.length, 2);
  const failedItem = items[1];
  assert.equal(failedItem.dataset.stage, 'failed');
  assert.equal(failedItem.querySelector('.holo-timeline-title').textContent, 'PowerShell');
  assert.equal(failedItem.querySelector('.holo-timeline-badge').textContent, 'erro · 60s');
  assert.equal(failedItem.querySelectorAll('script').length, 0);
  assert.ok(failedItem.querySelector('.holo-timeline-error').textContent.includes('Tempo limite'));
});

test('lateral action timeline auto-dismisses finished items temporarily after a few seconds', (t) => {
  const { w, ws } = setupWorkspace(t);
  const scheduled = [];
  w.setTimeout = (fn, ms) => {
    scheduled.push({ fn, ms });
    return scheduled.length;
  };
  w.clearTimeout = () => {};

  ws.message({ type: 'action_progress', id: 'act-temp', name: 'search_web', stage: 'started', detail: 'Teste' });
  assert.equal(scheduled.length, 0, 'running item should not auto-dismiss while started');

  ws.message({ type: 'action_progress', id: 'act-temp', name: 'search_web', stage: 'finished', detail: 'Teste', duration_ms: 420 });
  assert.equal(scheduled.length, 1);
  assert.ok(scheduled[0].ms >= 4000 && scheduled[0].ms <= 7000, 'finished TTL should stay around a few seconds');

  scheduled[0].fn();
  const row = w.document.querySelector('.holo-timeline-item');
  assert.ok(row.classList.contains('is-leaving'));
  assert.equal(scheduled.length, 2);
  scheduled[1].fn();
  assert.equal(w.document.querySelectorAll('.holo-timeline-item').length, 0);
});
