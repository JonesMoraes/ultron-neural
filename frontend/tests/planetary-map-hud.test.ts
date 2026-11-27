import test from "node:test";
import assert from "node:assert/strict";
import {
  latLonToVector3,
  formatDmsCoordinates,
  calculateLocalTime,
  calculateGreatCircleDistanceKm,
  computeFlightArcMidpoint,
} from "../src/planetary-map-math.ts";

test("latLonToVector3 projects North Pole to positive Y", () => {
  const p = latLonToVector3(90, 0, 10);
  assert.ok(Math.abs(p.y - 10) < 1e-4, `y should be ~10, got ${p.y}`);
  assert.ok(Math.abs(p.x) < 1e-4, `x should be ~0, got ${p.x}`);
  assert.ok(Math.abs(p.z) < 1e-4, `z should be ~0, got ${p.z}`);
});

test("latLonToVector3 projects South Pole to negative Y", () => {
  const p = latLonToVector3(-90, 0, 10);
  assert.ok(Math.abs(p.y - (-10)) < 1e-4, `y should be ~ -10, got ${p.y}`);
  assert.ok(Math.abs(p.x) < 1e-4, `x should be ~0, got ${p.x}`);
  assert.ok(Math.abs(p.z) < 1e-4, `z should be ~0, got ${p.z}`);
});

test("latLonToVector3 projects Equator points with correct radius", () => {
  const radius = 5;
  const p1 = latLonToVector3(0, 0, radius);
  const p2 = latLonToVector3(0, -90, radius);
  const p3 = latLonToVector3(0, 90, radius);

  const len1 = Math.sqrt(p1.x * p1.x + p1.y * p1.y + p1.z * p1.z);
  const len2 = Math.sqrt(p2.x * p2.x + p2.y * p2.y + p2.z * p2.z);
  const len3 = Math.sqrt(p3.x * p3.x + p3.y * p3.y + p3.z * p3.z);

  assert.ok(Math.abs(len1 - radius) < 1e-4);
  assert.ok(Math.abs(len2 - radius) < 1e-4);
  assert.ok(Math.abs(len3 - radius) < 1e-4);
});

test("formatDmsCoordinates formats coordinates with degrees, minutes, seconds and cardinal directions", () => {
  const fln = formatDmsCoordinates(-27.5967, -48.5492);
  assert.match(fln, /27°\d+'\d+"S/);
  assert.match(fln, /48°\d+'\d+"W/);

  const tko = formatDmsCoordinates(35.6895, 139.6917);
  assert.match(tko, /35°\d+'\d+"N/);
  assert.match(tko, /139°\d+'\d+"E/);
});

test("calculateLocalTime returns valid 24h time format", () => {
  const timeSp = calculateLocalTime("America/Sao_Paulo");
  assert.match(timeSp, /^\d{2}:\d{2}$/);

  const timeTokyo = calculateLocalTime("Asia/Tokyo");
  assert.match(timeTokyo, /^\d{2}:\d{2}$/);
});

test("calculateGreatCircleDistanceKm computes realistic distance between Florianopolis and Tokyo", () => {
  // Florianopolis: -27.5967, -48.5492
  // Tokyo: 35.6895, 139.6917
  // Distance is roughly ~18,500 km
  const dist = calculateGreatCircleDistanceKm(-27.5967, -48.5492, 35.6895, 139.6917);
  assert.ok(dist > 18000 && dist < 19500, `Expected ~18,500 km, got ${dist}`);
});

test("computeFlightArcMidpoint elevates midpoint above earth surface", () => {
  const p1 = latLonToVector3(-27.5967, -48.5492, 2.5);
  const p2 = latLonToVector3(35.6895, 139.6917, 2.5);

  const mid = computeFlightArcMidpoint(p1, p2, 1.4);
  const midRadius = Math.sqrt(mid.x * mid.x + mid.y * mid.y + mid.z * mid.z);

  // Base radius is 2.5, elevated midpoint should be 2.5 * 1.4 = 3.5
  assert.ok(Math.abs(midRadius - 3.5) < 1e-3, `Mid radius expected ~3.5, got ${midRadius}`);
});
