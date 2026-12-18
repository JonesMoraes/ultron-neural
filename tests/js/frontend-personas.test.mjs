import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');
const code = ts.transpileModule(readFileSync(new URL('../../frontend/src/persona-commands.ts', import.meta.url), 'utf8'),
  { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
function module() {
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(code, ctx);
  return ctx.exports;
}

test('custom buyer names are recognized only in explicit nonnegative commands', () => {
  const p = module();
  assert.equal(typeof p.configurePersonaNames, 'function', 'configuração de nomes ausente');
  p.configurePersonaNames({ agent_name: 'Orion', jinx_name: 'Aurora' });
  assert.equal(p.personaCommand('Troque para Aurora'), 'jinx');
  assert.equal(p.personaCommand('Volte para Orion'), 'elo');
  assert.equal(p.personaCommand('Não troque para Aurora'), null);
  assert.equal(p.personaCommand('Vi a Aurora ontem'), null);
  assert.equal(p.personaName('jinx'), 'Aurora');
});

test('generic pronouns do not switch identity without an actual agent name', () => {
  const p = module();
  assert.equal(p.personaCommand('quero falar com ela'), null);
  assert.equal(p.personaCommand('quero falar com ele'), null);
});

test('names containing regex symbols are treated literally', () => {
  const p = module();
  assert.equal(typeof p.configurePersonaNames, 'function');
  p.configurePersonaNames({ agent_name: 'Orion', jinx_name: 'Aurora+Lab' });
  assert.equal(p.personaCommand('Ative Aurora+Lab'), 'jinx');
  assert.equal(p.personaCommand('Ative AuroraLab'), null);
});
