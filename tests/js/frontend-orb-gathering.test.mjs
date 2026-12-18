import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { existsSync, readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');

function loadGatheringModule() {
  const url = new URL('../../frontend/src/orb-gathering.ts', import.meta.url);
  assert.ok(existsSync(url), 'frontend/src/orb-gathering.ts must exist');
  const source = readFileSync(url, 'utf8');
  const transpiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(transpiled, ctx);
  return ctx.exports;
}

test('gathering effect activates only during thinking or executing without demo or morph', () => {
  const mod = loadGatheringModule();
  assert.equal(mod.isOrbGatheringActive('idle'), false);
  assert.equal(mod.isOrbGatheringActive('listening'), false);
  assert.equal(mod.isOrbGatheringActive('speaking'), false);
  assert.equal(mod.isOrbGatheringActive('thinking'), true);
  assert.equal(mod.isOrbGatheringActive('executing'), true);
  assert.equal(mod.isOrbGatheringActive('thinking', { demoActive: true }), false);
  assert.equal(mod.isOrbGatheringActive('executing', { faceVisible: true }), false);
  assert.equal(mod.isOrbGatheringActive('thinking', { planetMorphProgress: 0.25 }), false);
});

test('gathering particle count stays subtle and particles travel monotonically inward from dark surround into orb', () => {
  const mod = loadGatheringModule();
  assert.ok(mod.GATHERING_PARTICLE_COUNT >= 40 && mod.GATHERING_PARTICLE_COUNT <= 120);

  for (let i = 0; i < mod.GATHERING_PARTICLE_COUNT; i += 9) {
    const start = mod.evaluateGatheringParticle(i, 0.01, 1.77, 0, false, false);
    const mid = mod.evaluateGatheringParticle(i, 0.5, 1.77, 0, false, false);
    const end = mod.evaluateGatheringParticle(i, 0.99, 1.77, 0, false, false);

    const rStart = Math.hypot(start.x, start.y, start.z);
    const rMid = Math.hypot(mid.x, mid.y, mid.z);
    const rEnd = Math.hypot(end.x, end.y, end.z);

    assert.ok(rStart >= 30, `particle ${i} should start in outer black area (got r=${rStart})`);
    assert.ok(rStart > rMid && rMid > rEnd, `particle ${i} must move inward (start=${rStart}, mid=${rMid}, end=${rEnd})`);
    assert.ok(rEnd <= 14, `particle ${i} should converge inside the orb (got r=${rEnd})`);
    assert.ok(mid.alpha > start.alpha, 'particle should fade in gently from outer edge');
    assert.ok(mid.alpha > end.alpha, 'particle should fade smoothly as it enters the orb');
  }
});

test('writeGatheringParticles fills buffers safely and matches Elo blood-red and Jinx rose palettes', () => {
  const mod = loadGatheringModule();
  const count = mod.GATHERING_PARTICLE_COUNT;
  const pos = new Float32Array(count * 3);
  const col = new Float32Array(count * 3);

  mod.writeGatheringParticles(pos, col, count, 1.5, 1.77, 1.0, 0.0, false, false);
  let totalR = 0, totalG = 0, totalB = 0;
  for (let i = 0; i < count; i++) {
    totalR += col[i * 3];
    totalG += col[i * 3 + 1];
    totalB += col[i * 3 + 2];
  }
  assert.ok(totalR > totalG && totalG > totalB, 'Elo gathering particles should preserve a blood-red balance');

  mod.writeGatheringParticles(pos, col, count, 1.5, 1.77, 1.0, 0.0, true, false);
  let mR = 0, mG = 0, mB = 0;
  for (let i = 0; i < count; i++) {
    mR += col[i * 3];
    mG += col[i * 3 + 1];
    mB += col[i * 3 + 2];
  }
  assert.ok(mR > mB && mB > mG, 'Jinx gathering particles should use rose/magenta balance');
});
