import test from "node:test";
import assert from "node:assert/strict";
import {
  createHeadGesture,
  detectSpeechHeadGesture,
  makeHeadTransform,
  transformHeadPoint,
} from "../src/head-motion.ts";

test("createHeadGesture: 'yes' produces 3 distinct brisk downward nods and returns cleanly to zero", () => {
  const gesture = createHeadGesture();
  gesture.trigger("yes", 10.0);

  const pitches: number[] = [];
  let maxPositivePitch = 0;
  let maxAbsYaw = 0;

  for (let ms = 0; ms <= 950; ms += 10) {
    const pose = gesture.update(10.0 + ms / 1000, true);
    pitches.push(pose.pitch);
    if (pose.pitch > maxPositivePitch) maxPositivePitch = pose.pitch;
    if (Math.abs(pose.yaw) > maxAbsYaw) maxAbsYaw = Math.abs(pose.yaw);
  }

  let peaks = 0;
  for (let i = 1; i < pitches.length - 1; i++) {
    if (pitches[i] > 0.08 && pitches[i] >= pitches[i - 1] && pitches[i] > pitches[i + 1]) {
      peaks++;
    }
  }

  assert.equal(peaks, 3, `Expected 3 distinct nods, got ${peaks}`);
  assert.ok(maxPositivePitch >= 0.16, `Expected clear downward nod amplitude, got ${maxPositivePitch}`);
  assert.ok(maxAbsYaw < 0.02, `Expected vertical nod without horizontal shake, got yaw=${maxAbsYaw}`);

  const after = gesture.update(11.2, true);
  assert.equal(after.pitch, 0);
  assert.equal(after.yaw, 0);
  assert.equal(after.weight, 0);
});

test("createHeadGesture: 'no' shakes head side-to-side across both left and right and settles to zero", () => {
  const gesture = createHeadGesture();
  gesture.trigger("no", 5.0);

  let minYaw = 0;
  let maxYaw = 0;
  let maxAbsPitch = 0;
  let signChanges = 0;
  let prevSign = 0;

  for (let ms = 0; ms <= 1050; ms += 10) {
    const pose = gesture.update(5.0 + ms / 1000, true);
    if (pose.yaw < minYaw) minYaw = pose.yaw;
    if (pose.yaw > maxYaw) maxYaw = pose.yaw;
    if (Math.abs(pose.pitch) > maxAbsPitch) maxAbsPitch = Math.abs(pose.pitch);
    const sign = pose.yaw > 0.04 ? 1 : pose.yaw < -0.04 ? -1 : 0;
    if (sign !== 0 && prevSign !== 0 && sign !== prevSign) signChanges++;
    if (sign !== 0) prevSign = sign;
  }

  assert.ok(maxYaw >= 0.16, `Expected clear rightward yaw, got ${maxYaw}`);
  assert.ok(minYaw <= -0.16, `Expected clear leftward yaw, got ${minYaw}`);
  assert.ok(signChanges >= 3, `Expected multiple side-to-side shakes, got ${signChanges}`);
  assert.ok(maxAbsPitch < 0.02, `Expected horizontal shake without pitch nod, got pitch=${maxAbsPitch}`);

  const after = gesture.update(6.5, true);
  assert.equal(after.yaw, 0);
  assert.equal(after.weight, 0);
});

test("detectSpeechHeadGesture: selectively matches clear affirmatives and negatives without false positives", () => {
  assert.equal(detectSpeechHeadGesture("Sim, pode deixar comigo!"), "yes");
  assert.equal(detectSpeechHeadGesture("Com certeza, Dani! Já vou fazer isso."), "yes");
  assert.equal(detectSpeechHeadGesture("Claro, vou colocar a playlist agora."), "yes");
  assert.equal(detectSpeechHeadGesture("Positivo! Tudo configurado."), "yes");
  assert.equal(detectSpeechHeadGesture("Pode deixar, já estou cuidando disso."), "yes");

  assert.equal(detectSpeechHeadGesture("Não, esse arquivo não existe na pasta."), "no");
  assert.equal(detectSpeechHeadGesture("Infelizmente não consegui acessar o servidor."), "no");
  assert.equal(detectSpeechHeadGesture("Não encontrei nenhuma playlist com esse nome."), "no");
  assert.equal(detectSpeechHeadGesture("Negativo, a permissão está desativada."), "no");
  assert.equal(detectSpeechHeadGesture("Claro que não, pode ficar tranquilo."), "no");

  assert.equal(detectSpeechHeadGesture("Não se preocupe, eu resolvo isso agora."), null);
  assert.equal(detectSpeechHeadGesture("Não tem problema, vamos tentar de outro jeito."), null);
  assert.equal(detectSpeechHeadGesture("Hoje o tempo em Curitiba está ensolarado com 24 graus."), null);
  assert.equal(detectSpeechHeadGesture("A playlist tem 50 faixas e algumas não têm letra cadastrada."), null);
});

test("transformHeadPoint: positive pitch tilts forehead/face downward while keeping chest anchored", () => {
  const downPose = makeHeadTransform(0, 0, 0.22);
  const faceOut = new Float32Array(3);
  const chestOut = new Float32Array(3);

  transformHeadPoint(0, 8, 2, downPose, faceOut, 0);
  transformHeadPoint(0, -15, 2, downPose, chestOut, 0);

  assert.ok(faceOut[1] < 8, `Expected face y to move downward on positive pitch, got ${faceOut[1]}`);
  assert.equal(chestOut[1], -15, "Chest below y=-10 must remain fixed");
});
