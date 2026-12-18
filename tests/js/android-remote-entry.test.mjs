import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createNativeBridge } from '../../frontend/src/android/native-bridge.js';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

test('opening the PC connection invokes Android pairing without replacing local conversation', async () => {
  const html = readFileSync(new URL('../../frontend/android.html', import.meta.url), 'utf8');
  const entry = readFileSync(new URL('../../frontend/src/android/entry.ts', import.meta.url), 'utf8');
  const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'https://appassets.androidplatform.net/android.html' });
  try {
    dom.window.HTMLElement.prototype.scrollIntoView = () => {};
    const actions = [];
    const channel = {
      onmessage: null,
      postMessage(serialized) {
        const request = JSON.parse(serialized);
        actions.push(request.action);
        const data = request.action === 'app.ping'
          ? { version: 'test', keyConfigured: true, canSendText: true, canStartVoice: true }
          : request.action === 'chat.history' ? { records: [{ title: 'user', content: 'Conversa local preservada' }] }
          : { opened: true };
        queueMicrotask(() => channel.onmessage({ data: JSON.stringify({ requestId: request.requestId, ok: true, data }) }));
      },
    };
    dom.window.ultronBridge = channel;
    dom.window.createNativeBridge = createNativeBridge;
    const javascript = ts.transpileModule(entry, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText
      .replace(/^import\b[^;]*;\s*/gm, '').replace(/^export\s*\{\s*\};?\s*$/gm, '');
    dom.window.eval(javascript);
    await new Promise(resolve => setImmediate(resolve));
    const before = dom.window.document.getElementById('conversation-log').textContent;
    dom.window.document.getElementById('remote-connect').click();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(actions.filter(action => action === 'remote.open').length, 1);
    assert.match(before, /Conversa local preservada/);
    assert.equal(dom.window.document.getElementById('conversation-log').textContent, before);
    assert.equal(dom.window.document.querySelector('[data-panel="chat"]').hidden, false);
  } finally { dom.window.close(); }
});
