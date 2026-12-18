import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import test from 'node:test';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');
const source = readFileSync(new URL('../../frontend/src/settings.ts', import.meta.url), 'utf8');
const compilerOptions = { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 };
const code = ts.transpileModule(source, { compilerOptions }).outputText;

test('quota panel labels real samples and ignores missing or invalid values', () => {
  const api = {};
  new Function('exports', code)(api);
  assert.equal(api.formatQuotaLatency(), 'Sem medições');
  assert.equal(api.formatQuotaLatency({voice: 0, text: '<img>', live_text: Infinity}), 'Sem medições');
  assert.equal(api.formatQuotaLatency({text: 400, live_text: 150, voice: 200}),
    'Texto 400 ms · Texto no Live 150 ms · Voz 200 ms');
});
