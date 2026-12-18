import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { existsSync, readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');

function loadBustEffects() {
  const url = new URL('../../frontend/src/bust-effects.ts', import.meta.url);
  assert.ok(existsSync(url), 'frontend/src/bust-effects.ts must exist');
  const source = readFileSync(url, 'utf8');
  const transpiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(transpiled, ctx);
  return ctx.exports;
}

test('chestCorePulse intensifies chest heart scale and radiance during task execution', () => {
  const mod = loadBustEffects();
  const base = mod.chestCorePulse(1.2);
  const exec = mod.chestCorePulse(1.2, 1.0);

  assert.ok(base.coreScale >= 2.5 && base.coreScale <= 4.0);
  assert.ok(exec.coreScale > base.coreScale * 1.25, 'executing core should expand visibly');
  assert.ok(exec.auraScale > base.auraScale * 1.30, 'executing aura should expand visibly');
  assert.ok(exec.haloScale > base.haloScale * 1.35, 'executing halo should expand visibly');
  assert.ok(exec.auraOpacity >= base.auraOpacity);
  assert.ok(exec.haloOpacity > base.haloOpacity);
});

test('evaluateChestGatherParticle streams outer particles into chest core with Elo blood red and Jinx pink', () => {
  const mod = loadBustEffects();
  assert.equal(typeof mod.CHEST_GATHER_COUNT, 'number');
  assert.ok(mod.CHEST_GATHER_COUNT >= 48 && mod.CHEST_GATHER_COUNT <= 120);

  const cx = 0.0;
  const cy = -22.5;
  const cz = 0.92;

  for (let i = 0; i < mod.CHEST_GATHER_COUNT; i += 7) {
    const start = mod.evaluateChestGatherParticle(i, 0.02, cx, cy, cz, 1.0, false, false, 2.0);
    const mid = mod.evaluateChestGatherParticle(i, 0.50, cx, cy, cz, 1.0, false, false, 2.0);
    const end = mod.evaluateChestGatherParticle(i, 0.99, cx, cy, cz, 1.0, false, false, 2.0);

    const dStart = Math.hypot(start.x - cx, start.y - cy, start.z - cz);
    const dMid = Math.hypot(mid.x - cx, mid.y - cy, mid.z - cz);
    const dEnd = Math.hypot(end.x - cx, end.y - cy, end.z - cz);

    assert.ok(dStart >= 18, `particle ${i} should start outside bust (dist=${dStart})`);
    assert.ok(dStart > dMid && dMid > dEnd, `particle ${i} must converge monotonically into chest`);
    assert.ok(dEnd <= 2.2, `particle ${i} must enter chest heart (dist=${dEnd})`);
    assert.ok(mid.alpha > start.alpha, 'particle should fade in gently');
  }

  const elo = mod.evaluateChestGatherParticle(3, 0.55, cx, cy, cz, 1.0, false, false, 1.0);
  assert.ok(elo.r > elo.g && elo.g > elo.b, 'Elo chest stream must stay in a blood-red range');

  const jinx = mod.evaluateChestGatherParticle(3, 0.55, cx, cy, cz, 1.0, true, false, 1.0);
  assert.ok(jinx.r > jinx.b && jinx.b > jinx.g, 'Jinx chest stream must be vibrant pink/rose');
});

test('writeChestLightRays radiates blood-red Elo and pink Jinx beams around chest during active tasks', () => {
  const mod = loadBustEffects();
  assert.equal(typeof mod.CHEST_RAY_COUNT, 'number');
  assert.ok(mod.CHEST_RAY_COUNT >= 16 && mod.CHEST_RAY_COUNT <= 48);

  const pos = new Float32Array(mod.CHEST_RAY_COUNT * 6);
  const col = new Float32Array(mod.CHEST_RAY_COUNT * 6);

  mod.writeChestLightRays(pos, col, mod.CHEST_RAY_COUNT, 0, -22.5, 0.92, 1.8, 1.0, false, false);
  let maxLen = 0;
  let sumR = 0, sumG = 0, sumB = 0;
  for (let i = 0; i < mod.CHEST_RAY_COUNT; i++) {
    const j = i * 6;
    const len = Math.hypot(pos[j + 3] - pos[j], pos[j + 4] - pos[j + 1], pos[j + 5] - pos[j + 2]);
    assert.ok(Number.isFinite(len) && len > 0.5, 'ray length must be finite and positive when active');
    if (len > maxLen) maxLen = len;
    sumR += col[j] + col[j + 3];
    sumG += col[j + 1] + col[j + 4];
    sumB += col[j + 2] + col[j + 5];
  }
  assert.ok(maxLen >= 8, 'rays should project clearly around chest/silhouette');
  assert.ok(sumR > sumG && sumG > sumB, 'Elo light rays must be luminous blood red');

  mod.writeChestLightRays(pos, col, mod.CHEST_RAY_COUNT, 0, -22.5, 0.92, 1.8, 1.0, true, false);
  let mR = 0, mG = 0, mB = 0;
  for (let i = 0; i < mod.CHEST_RAY_COUNT * 2; i++) {
    mR += col[i * 3];
    mG += col[i * 3 + 1];
    mB += col[i * 3 + 2];
  }
  assert.ok(mR > mB && mB > mG, 'Jinx light rays must be vibrant rose/pink');
});

test('orb.ts keeps only clean chestCorePulse glow in Face Mode without starburst rays or stray chest dots', () => {
  const orbSource = readFileSync(new URL('../../frontend/src/orb.ts', import.meta.url), 'utf8');
  assert.ok(orbSource.includes('chestCorePulse('), 'orb.ts must animate chest heart via chestCorePulse');
  assert.ok(!orbSource.includes('chestRayLines'), 'orb.ts must not render starburst chestRayLines in Face Mode');
  assert.ok(!orbSource.includes('chestGatherPoints'), 'orb.ts must not render swirling chestGatherPoints in Face Mode');
  assert.ok(!orbSource.includes('writeChestLightRays'), 'orb.ts must not invoke writeChestLightRays');
});

test('voice mouth distortion effect recovers immediately when speaking and is supported in balanced mode', () => {
  const orbSource = readFileSync(new URL('../../frontend/src/orb.ts', import.meta.url), 'utf8');
  const bustRefSource = readFileSync(new URL('../../frontend/src/bust-reference.ts', import.meta.url), 'utf8');
  const refractionSource = readFileSync(new URL('../../frontend/src/voice-refraction.ts', import.meta.url), 'utf8');
  const perfSource = readFileSync(new URL('../../frontend/src/perf-profile.ts', import.meta.url), 'utf8');

  // 1. setState("speaking") quebra imediatamente o bloqueio de execução
  assert.ok(orbSource.includes('s === "speaking"'), 'setState must prioritize speaking');
  assert.ok(orbSource.includes('executingUntil = 0'), 'speaking must clear executingUntil hold immediately');

  // 2. hasActiveVoiceAudio detecta atividade de fala no analyser mesmo durante transição de estado
  assert.ok(orbSource.includes('hasActiveVoiceAudio'), 'orb.ts must detect active audio from analyser');

  // 3. speechAura aceita treble para responder perfeitamente à voz da Jinx e do Elo
  assert.ok(bustRefSource.includes('treble = 0') || bustRefSource.includes('treble'), 'speechAura must factor in treble');

  // 4. voiceLensStrength opera com limiar suave (face <= 0.85) sem cortar a refração
  assert.ok(refractionSource.includes('face<=.85') || refractionSource.includes('face <= .85') || refractionSource.includes('face <= 0.85'), 'voiceLensStrength must use relaxed face threshold');

  // 5. Modo equilibrado possui enableVoiceRefraction ativado
  assert.ok(perfSource.includes('enableVoiceRefraction: true'), 'balanced mode must have voice refraction enabled');
});

test('writeCelestialAssembly smoothly converges onto target celestial positions', () => {
  const mod = loadBustEffects();
  const out = new Float32Array(3);
  const from = new Float32Array([10, 20, 30]);
  const tx = -5, ty = 15, tz = 25;

  // At t=0, starts near from
  mod.writeCelestialAssembly(out, 0, from, 0, 0, tx, ty, tz, false);
  assert.ok(Math.abs(out[0] - from[0]) < 1.0, `At t=0 x should be near from (got ${out[0]})`);

  // At t=4.0, locks exactly onto target
  mod.writeCelestialAssembly(out, 0, from, 4.0, 0, tx, ty, tz, false);
  assert.equal(out[0], tx);
  assert.equal(out[1], ty);
  assert.equal(out[2], tz);
});
