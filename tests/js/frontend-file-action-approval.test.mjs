import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
const requireFrontend = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = requireFrontend('jsdom');
const ts = requireFrontend('typescript');

test('approval card renders paths as text and sends explicit approve action', async () => {
  const dom = new JSDOM('<!doctype html><body></body>', { url: 'http://127.0.0.1/' });
  const previous = { document: globalThis.document, window: globalThis.window, fetch: globalThis.fetch };
  globalThis.document = dom.window.document;
  globalThis.window = dom.window;
  const calls = [];
  globalThis.fetch = async (url, options = {}) => {
    calls.push({ url, options });
    const data = url.endsWith('/status')
      ? { pending: { id: 'plan-1', operations: [{ action: 'delete', source: '<img src=x onerror=alert(1)>' }] }, history: [] }
      : { ok: true };
    return { json: async () => data };
  };
  try {
    const source = await readFile(new URL('../../frontend/src/file-action-approval.ts', import.meta.url), 'utf8');
    const code = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
    }).outputText;
    dom.window.eval('var exports = {};\n' + code + '\nexports.initFileActionApproval();');
    await new Promise(resolve => setTimeout(resolve, 0));
    const card = dom.window.document.querySelector('#file-action-approval');
    assert.ok(card);
    assert.match(card.textContent, /<img src=x onerror=alert\(1\)>/);
    assert.equal(card.querySelector('img'), null);
    card.querySelector('.file-action-approve').click();
    await new Promise(resolve => setTimeout(resolve, 0));
    const approve = calls.find(call => call.url.endsWith('/approve'));
    assert.ok(approve);
    assert.equal(JSON.parse(approve.options.body).plan_id, 'plan-1');
  } finally {
    dom.window.close();
    if (previous.document === undefined) delete globalThis.document; else globalThis.document = previous.document;
    if (previous.window === undefined) delete globalThis.window; else globalThis.window = previous.window;
    if (previous.fetch === undefined) delete globalThis.fetch; else globalThis.fetch = previous.fetch;
  }
});
