import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, '..', '..');
const mainTs = readFileSync(resolve(root, 'frontend/src/main.ts'), 'utf8');
const orbTs = readFileSync(resolve(root, 'frontend/src/orb.ts'), 'utf8');

test('clearAllHuds aceita preserveCelestial e não reseta setPlanetMorph quando ativado', () => {
  assert.ok(mainTs.includes('options?: { preserveCelestial?: boolean }'), 'clearAllHuds deve aceitar options.preserveCelestial');
  assert.ok(mainTs.includes('!options?.preserveCelestial && typeof orb !== "undefined"'), 'clearAllHuds só reseta orb quando preserveCelestial não for verdadeiro');
});

test('showHolographicPlanet preserva e aciona setPlanetMorph', () => {
  assert.ok(mainTs.includes('clearAllHuds({ preserveCelestial: true })'), 'showHolographicPlanet deve chamar clearAllHuds preservando celestial');
  assert.ok(mainTs.includes('orb.setPlanetMorph(data.planet || "terra", data.duration || 30)'), 'showHolographicPlanet deve garantir orb.setPlanetMorph ativo');
});

test('orb.ts captura partículas locais e ajusta cores e câmera durante planetMorph', () => {
  assert.ok(orbTs.includes('celestialFrom.set(a.subarray(0, N * 3))'), 'setPlanetMorph deve capturar coordenadas locais diretamente de a');
  assert.ok(orbTs.includes('mat.color.lerp(COL_WHITE, planetMorphProgress)'), 'mat.color deve clarear para branco durante planet morph para preservar cores reais');
  assert.ok(orbTs.includes('planetMorphProgress > 0.01 && currentPlanetData !== solarData'), 'orb deve estabilizar rotação e câmera durante projeção de planetas individuais');
});
