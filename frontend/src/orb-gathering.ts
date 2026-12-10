export const GATHERING_PARTICLE_COUNT = 96;

export interface GatheringActivationContext {
  demoActive?: boolean;
  faceVisible?: boolean;
  planetMorphProgress?: number;
}

export interface GatheringParticleSample {
  x: number;
  y: number;
  z: number;
  alpha: number;
  r: number;
  g: number;
  b: number;
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

/**
 * Ativa o efeito sutil de partículas externas sendo atraídas apenas quando o orbe
 * principal está em estado de processamento (`thinking` ou `executing`),
 * sem interferir na demo nem nos modos morph (rosto/planetas).
 */
export function isOrbGatheringActive(
  state: string,
  context: GatheringActivationContext = {}
): boolean {
  if (state !== "thinking" && state !== "executing") return false;
  if (context.demoActive || context.faceVisible) return false;
  if ((context.planetMorphProgress ?? 0) >= 0.05) return false;
  return true;
}

export function updateGatheringAlpha(
  current: number,
  active: boolean,
  dt: number
): number {
  const target = active ? 1 : 0;
  const rate = active ? 4.2 : 3.2;
  const next = current + (target - current) * (1 - Math.exp(-Math.max(0, dt) * rate));
  return Math.max(0, Math.min(1, next));
}

/**
 * Avalia posição e cor de uma partícula periférica no instante normalizado `u` ∈ [0, 1).
 * Começa na área preta externa ao redor do orbe e desliza em curva suave até o núcleo.
 */
export function evaluateGatheringParticle(
  index: number,
  u: number,
  aspect: number,
  executingBoost: number,
  isJinx: boolean,
  reducedMotion: boolean,
  elapsedSeconds: number = 0
): GatheringParticleSample {
  const clampedU = Math.max(0, Math.min(1, u));
  const idx = index + 1;
  const seedA = (idx * 0.618033988749895) % 1;
  const seedB = (idx * 0.381966011250105) % 1;
  const angle = index * 2.399963229728653 + seedB * 0.45;

  const clampedAspect = Math.max(0.55, Math.min(1.85, aspect || 1.33));
  const outerBase = 34 + seedB * 22;
  const xScale = clampedAspect >= 1 ? 1 + (clampedAspect - 1) * 0.72 : 0.76 + clampedAspect * 0.20;
  const yScale = clampedAspect < 1 ? 1.12 : 0.96;

  const rx = Math.cos(angle) * outerBase * xScale;
  const ry = Math.sin(angle) * outerBase * yScale;
  const startZ = (seedA - 0.5) * 26;

  // Sucção acelerada: começa leve nas bordas escuras e ganha atração perto do orbe
  const pull = Math.pow(clampedU, 1.55);
  const swirlSign = seedA > 0.5 ? 1 : -1;
  const twist = reducedMotion ? 0 : swirlSign * (0.28 + seedB * 0.20) * pull;
  const cosT = Math.cos(twist);
  const sinT = Math.sin(twist);

  const tx = rx * cosT - ry * sinT;
  const ty = rx * sinT + ry * cosT;

  const startRadius = Math.hypot(rx, ry, startZ) || 1;
  const targetRadius = 4.2 + seedB * 5.8;
  const innerScale = Math.min(0.32, targetRadius / startRadius);
  const radialDecay = 1 - pull * (1 - innerScale);

  const x = tx * radialDecay;
  const y = ty * radialDecay;
  const z = startZ * radialDecay;

  const fadeIn = smoothstep(0.0, 0.22, clampedU);
  const fadeOut = 1 - smoothstep(0.75, 1.0, clampedU);
  const shimmer = reducedMotion
    ? 0.75
    : 0.74 + 0.26 * Math.sin(elapsedSeconds * (1.8 + seedA * 2.2) + index * 1.13);
  const peak = 0.72 + Math.max(0, Math.min(1, executingBoost)) * 0.25;
  const alpha = fadeIn * fadeOut * shimmer * peak;

  // Mesma assinatura cromática das partículas do núcleo (vermelho-sangue ULTRON / rosa Jinx)
  const boost = Math.max(0, Math.min(1, executingBoost));
  const r = isJinx ? 0.90 + 0.08 * boost : 0.92 + 0.07 * boost;
  const g = isJinx ? 0.14 + 0.24 * boost : 0.12 + 0.05 * boost;
  const b = isJinx ? 0.56 + 0.20 * boost : 0.04 + 0.02 * boost;

  return { x, y, z, alpha, r, g, b };
}

export function writeGatheringParticles(
  positions: Float32Array,
  colors: Float32Array,
  count: number,
  elapsedSeconds: number,
  aspect: number,
  gatheringAlpha: number,
  executingBoost: number,
  isJinx: boolean,
  reducedMotion: boolean
): void {
  const safeCount = Math.min(count, Math.floor(positions.length / 3), Math.floor(colors.length / 3));
  const boost = Math.max(0, Math.min(1, executingBoost));
  const masterAlpha = Math.max(0, Math.min(1, gatheringAlpha));

  for (let i = 0; i < safeCount; i++) {
    const idx = i + 1;
    const seedA = (idx * 0.618033988749895) % 1;
    const seedC = (idx * 0.754877666246693) % 1;
    const speed = reducedMotion ? 0 : (0.14 + seedA * 0.10) * (1 + boost * 0.35);
    const rawU = reducedMotion ? seedC : (elapsedSeconds * speed + seedC) % 1;
    const u = rawU < 0 ? rawU + 1 : rawU;

    const sample = evaluateGatheringParticle(
      i,
      u,
      aspect,
      boost,
      isJinx,
      reducedMotion,
      elapsedSeconds
    );
    const j = i * 3;
    positions[j] = sample.x;
    positions[j + 1] = sample.y;
    positions[j + 2] = sample.z;

    const a = sample.alpha * masterAlpha;
    colors[j] = sample.r * a;
    colors[j + 1] = sample.g * a;
    colors[j + 2] = sample.b * a;
  }
}
