import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync, readdirSync} from 'node:fs';
const ts = createRequire(new URL('../../frontend/package.json', import.meta.url))('typescript');
const root = new URL('../../frontend/src/hud/', import.meta.url);

test('HUD renderers depend on local helpers and cannot import the application', () => {
  const visited = new Set();
  function visit(file, chain) {
    assert.ok(!chain.includes(file), [...chain, file].join(' -> '));
    if (visited.has(file)) return;
    const source = readFileSync(new URL(file, root), 'utf8');
    for (const {fileName} of ts.preProcessFile(source, true, true).importedFiles) {
      assert.match(fileName, /^\.\/[a-z0-9-]+(?:\.ts)?$/i, file);
      visit(fileName.endsWith('.ts') ? fileName : fileName + '.ts', [...chain, file]);
    }
    visited.add(file);
  }
  for (const file of readdirSync(root).filter(f => f.endsWith('.ts'))) visit(file, []);
  assert.ok(visited.has('hud-card.ts'));
});
