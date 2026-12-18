import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';
import vm from 'node:vm';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const THREE = require('three');
const ts = require('typescript');

function loadModule(name, localModules = {}) {
  const path = new URL(`../../frontend/src/${name}.ts`, import.meta.url);
  const source = readFileSync(path, 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  });
  const context = vm.createContext({
    exports: {}, require: (id) => localModules[id] ?? require(id),
  });
  vm.runInContext(outputText, context);
  return context.exports;
}

test('avatar atmosphere stays hidden in orb mode and fades with the face', () => {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 16 / 9, 1, 1000);
  camera.position.z = 80;
  const landscape = loadModule('energy-landscape', { './blue-filament-net.ts': loadModule('blue-filament-net') });
  const fx = loadModule('avatar-atmosphere', { './energy-landscape.ts': landscape }).createAvatarAtmosphere(scene);
  const group = scene.getObjectByName('avatar-atmosphere');
  assert.equal(group.visible, false);
  fx.update(camera, 0.4, 0, 'elo', 1, false);
  assert.equal(group.visible, false);
  fx.update(camera, 1, 1, 'elo', 1, false);
  assert.equal(group.visible, true);
  assert.ok(group.children[0].position.z < landscape.LANDSCAPE_FAR_Z);
  const stars = group.children[1].geometry.attributes.position;
  for (let i = 0; i < stars.count; i++) assert.ok(stars.getZ(i) < landscape.LANDSCAPE_FAR_Z);
  assert.equal(group.children[1].geometry.drawRange.count, 780);
  const desktopWidth = group.children[0].scale.x;
  camera.aspect = 360 / 640;
  fx.update(camera, 1, 0, 'jinx', 1, true);
  assert.ok(group.children[0].scale.x < desktopWidth);
  assert.equal(group.children[1].geometry.drawRange.count, 360);
  assert.equal(group.children[0].material.uniforms.uTime.value, 0);
  fx.update(camera, 0, 1, 'jinx', 1, true);
  assert.equal(group.visible, false);
  fx.dispose();
  assert.equal(scene.getObjectByName('avatar-atmosphere'), undefined);
});

test('energy peaks render continuously behind the avatar without a silhouette cutout', () => {
  const { createEnergyLandscape } = loadModule('energy-landscape', { './blue-filament-net.ts': loadModule('blue-filament-net') });
  const scene = new THREE.Scene();
  const landscape = createEnergyLandscape(scene);
  landscape.setBackdropMode("mountains");
  landscape.update(0, 1, 0, false, 1);
  assert.equal(scene.getObjectByName("landscape-waves-backdrop").visible, false);
  const layers = scene.children.filter(layer => layer.visible);
  assert.equal(layers.length, 5); // surface, lines, dust, glow and stars
  for (const layer of layers) {
    assert.equal(layer.visible, true);
    assert.doesNotMatch(layer.material.fragmentShader, /uEdge|smoothstep\(body/);
  }
  landscape.dispose();
});

test('pointer makes the face follow right and up while the chest stays fixed', () => {
  const { createPointerGaze, makeHeadTransform, transformHeadPoint } = loadModule('head-motion');
  const gaze = createPointerGaze();
  gaze.point(1, 1);
  for (let i = 0; i < 18; i++) gaze.update(1 / 60, true);
  const pose = gaze.update(1 / 60, true);
  assert.ok(pose.yaw > 0.25 && pose.yaw <= 0.30);
  assert.ok(pose.pitch < -0.145 && pose.pitch >= -0.18);
  assert.ok(pose.tilt < 0);
  const transform = makeHeadTransform(pose.yaw, pose.tilt, pose.pitch);
  const point = new Float32Array(3);
  transformHeadPoint(0, 10, 3, transform, point, 0);
  assert.ok(point[0] > 0 && point[1] > 10);
  transformHeadPoint(0, -22.5, 1, transform, point, 0);
  assert.deepEqual([...point], [0, -22.5, 1]);
  gaze.clear();
  const leaving = gaze.update(1 / 60, true);
  assert.ok(leaving.yaw > 0 && leaving.yaw < 0.30);
  for (let i = 0; i < 120; i++) gaze.update(1 / 60, true);
  assert.ok(Math.abs(gaze.update(1 / 60, true).yaw) < 0.001);
  gaze.point(-1, -1);
  for (let i = 0; i < 24; i++) gaze.update(1 / 60, true);
  const down = gaze.update(1 / 60, true);
  assert.ok(down.yaw < -0.26 && down.tilt > 0);
  assert.ok(down.pitch > 0.21 && down.pitch <= 0.25);
  transformHeadPoint(0, 10, 3, makeHeadTransform(down.yaw, down.tilt, down.pitch), point, 0);
  assert.ok(point[0] < 0 && point[1] < 9);
  assert.equal(gaze.update(1 / 60, false).pitch, 0);
});
