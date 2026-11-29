/** A delayed smooth arrival: independent of display refresh rate. */
export function assemblyProgress(seconds: number, seed: number) {
  const u = Math.max(0, Math.min(1, (seconds - seed * 1.05) / 2.15));
  return u * u * (3 - 2 * u);
}

/** Captured particles split into packets, arc, then lock onto their live target. */
export function writeCelestialAssembly(out:Float32Array,offset:number,from:Float32Array,
  seconds:number,index:number,tx:number,ty:number,tz:number,reduced:boolean) {
  const seed=(index*.61803398875)%1;
  const u=Math.max(0,Math.min(1,(seconds-(reduced?0:seed*.32))/(reduced?.45:2.85)));
  const smooth=(v:number)=>v*v*v*(v*(v*6-15)+10);
  const travel=smooth(Math.max(0,(u-.18)/.82));
  const split=Math.sin(Math.PI*Math.min(1,u/.56))**2*(1-travel);
  const arc=Math.sin(Math.PI*travel)**2;
  const packet=Math.floor(index/23)*2.39996323;
  const angle=packet+travel*2.4;
  const scatter=reduced?0:3.5+seed*2;
  out[offset]=from[offset]*(1-travel)+tx*travel+Math.cos(packet)*split*scatter+Math.cos(angle)*arc*(reduced?0:5);
  out[offset+1]=from[offset+1]*(1-travel)+ty*travel+Math.sin(packet)*split*scatter+Math.sin(angle)*arc*(reduced?0:3);
  out[offset+2]=from[offset+2]*(1-travel)+tz*travel+split*scatter*.4+arc*(reduced?0:5);
}

/** Independent sparks: originate on the edge, drift outward, fade, then respawn. */
export function emberMotion(x: number, y: number, age: number, seed: number) {
  const side = x < 0 ? -1 : 1;
  return {
    x: x + side * (age * (2 + seed * 5) + Math.sin(age * Math.PI * 2) * age * .55),
    y: y + age * (2.5 + seed * 5) + Math.sin(age * Math.PI) * seed,
    z: .5 + Math.sin(age * Math.PI * 2 + seed * 8) * age * 1.5,
    alpha: Math.pow(Math.max(0, Math.sin(Math.PI * age)), 1.4),
  };
}
/** Staggered, eased recollection of the face particles. */
export function disassemblyProgress(seconds: number, seed: number) {
  const u = Math.max(0, Math.min(1, (seconds - seed * 0.45) / 2.55));
  return u * u * u * (u * (u * 6 - 15) + 10);
}

/** Captured silhouette -> curved current -> stable sphere, independent of FPS. */
export function writeOrbReturn(out: Float32Array, offset: number, from: Float32Array,
  seconds: number, index: number, radius: number) {
  const seed = (index * .618033988749895) % 1;
  const progress = disassemblyProgress(seconds, seed);
  const azimuth = index * 2.399963229728653;
  const height = 1 - 2 * ((index * .414213562373095) % 1);
  const ring = Math.sqrt(Math.max(0, 1-height*height));
  const r = radius * (.38 + .57 * Math.sqrt((index * .754877666) % 1));
  const tx = Math.cos(azimuth) * ring * r;
  const ty = height * r;
  const tz = Math.sin(azimuth) * ring * r;
  const envelope = Math.sin(Math.PI * progress) ** 2;
  const angle = progress * Math.PI * 1.35;
  const x = from[offset] * (1-progress) + tx * progress;
  const y = from[offset+1] * (1-progress) + ty * progress;
  const z = from[offset+2] * (1-progress) + tz * progress;
  const twist = envelope * angle;
  out[offset] = x * Math.cos(twist) - z * Math.sin(twist) + Math.cos(azimuth+angle)*envelope*2;
  out[offset+1] = y + envelope * (2 + seed*2);
  out[offset+2] = x * Math.sin(twist) + z * Math.cos(twist) + Math.sin(azimuth+angle)*envelope*2;
}

/**
 * Pulsação suave e contínua da Luz Interna da Existência no peito (Coração do ULTRON).
 * Intensifica escala, frequência e halo luminoso quando está executando tarefas ou pensando.
 */
export function chestCorePulse(time: number, activityBoost = 0) {
  const act = Math.max(0, Math.min(1, activityBoost));
  const breath = 0.5 + 0.5 * Math.sin(time * (1.5 + act * 3.1));
  const pulse = 0.72 + 0.28 * breath;
  const activeFlare = act > 0.05 ? 0.14 * act * Math.sin(time * 7.2) : 0;

  return {
    pulse,
    coreScale: 3.0 * (0.92 + 0.16 * pulse) * (1 + act * 0.65 + activeFlare),
    auraScale: 7.5 * (0.90 + 0.20 * pulse) * (1 + act * 0.78 + activeFlare * 0.6),
    haloScale: 13.0 * (0.88 + 0.24 * pulse) * (1 + act * 0.92),
    coreOpacity: Math.min(1.0, 0.78 + 0.22 * pulse),
    auraOpacity: Math.min(1.0, 0.52 + 0.28 * pulse + act * 0.24),
    haloOpacity: Math.min(0.95, 0.26 + 0.22 * pulse + act * 0.36),
  };
}

export const CHEST_GATHER_COUNT = 84;
export const CHEST_RAY_COUNT = 28;

export interface ChestParticleSample {
  x: number;
  y: number;
  z: number;
  alpha: number;
  r: number;
  g: number;
  b: number;
}

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v));
}

function smoothStep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
}

/**
 * Avalia partícula que nasce ao redor da silhueta e converge direto para o núcleo luminoso no peito.
 */
export function evaluateChestGatherParticle(
  index: number,
  u: number,
  cx: number,
  cy: number,
  cz: number,
  activityBoost: number,
  isJinx: boolean,
  reducedMotion: boolean,
  elapsedSeconds = 0
): ChestParticleSample {
  const clampedU = clamp01(u);
  const boost = clamp01(activityBoost);
  const idx = index + 1;
  const seedA = (idx * 0.618033988749895) % 1;
  const seedB = (idx * 0.381966011250105) % 1;

  const baseAngle = index * 2.399963229728653 + seedB * 0.5;
  const startRadius = 22.5 + seedB * 20.5;
  const targetRadius = 0.25 + seedA * 0.95;

  // Sucção curva para dentro do centro do peito
  const pull = Math.pow(clampedU, 1.5);
  const radius = startRadius * (1 - pull) + targetRadius * pull;
  const swirlSign = seedA > 0.5 ? 1 : -1;
  const swirl = reducedMotion ? 0 : swirlSign * (0.45 + seedB * 0.35) * pull;
  const angle = baseAngle + swirl;

  const verticalBias = Math.sin(angle) >= 0 ? 1.18 : 0.88;
  const dx = Math.cos(angle) * radius;
  const dy = Math.sin(angle) * radius * verticalBias;
  const dz = ((seedA - 0.5) * 14.0) * (1 - pull);

  const fadeIn = smoothStep(0.0, 0.20, clampedU);
  const fadeOut = 1 - smoothStep(0.76, 1.0, clampedU);
  const twinkle = reducedMotion ? 0.85 : 0.72 + 0.28 * Math.sin(elapsedSeconds * (2.6 + seedA * 2.4) + idx);
  const alpha = fadeIn * fadeOut * twinkle * (0.68 + 0.32 * boost);

  const r = isJinx ? 0.96 : 0.98;
  const g = isJinx ? 0.16 + 0.22 * boost : 0.66 + 0.18 * boost;
  const b = isJinx ? 0.62 + 0.20 * boost : 0.08 + 0.10 * boost;

  return {
    x: cx + dx,
    y: cy + dy,
    z: cz + dz,
    alpha,
    r,
    g,
    b,
  };
}

export function writeChestGatheringParticles(
  positions: Float32Array,
  colors: Float32Array,
  count: number,
  cx: number,
  cy: number,
  cz: number,
  elapsedSeconds: number,
  masterAlpha: number,
  activityBoost: number,
  isJinx: boolean,
  reducedMotion: boolean
): void {
  const safeCount = Math.min(count, Math.floor(positions.length / 3), Math.floor(colors.length / 3));
  const boost = clamp01(activityBoost);
  const mAlpha = clamp01(masterAlpha);

  for (let i = 0; i < safeCount; i++) {
    const idx = i + 1;
    const seedA = (idx * 0.618033988749895) % 1;
    const seedC = (idx * 0.754877666246693) % 1;
    const speed = reducedMotion ? 0 : (0.28 + seedA * 0.18) * (0.8 + boost * 0.5);
    const rawU = reducedMotion ? seedC : (elapsedSeconds * speed + seedC) % 1;
    const u = rawU < 0 ? rawU + 1 : rawU;

    const sample = evaluateChestGatherParticle(
      i, u, cx, cy, cz, boost, isJinx, reducedMotion, elapsedSeconds
    );
    const j = i * 3;
    positions[j] = sample.x;
    positions[j + 1] = sample.y;
    positions[j + 2] = sample.z;

    const a = sample.alpha * mAlpha;
    colors[j] = sample.r * a;
    colors[j + 1] = sample.g * a;
    colors[j + 2] = sample.b * a;
  }
}

/**
 * Gera raios de luz radiantes ao redor do peito e silhueta (Dourado brilhante no ULTRON, Rosa luminoso na Jinx).
 */
export function writeChestLightRays(
  positions: Float32Array,
  colors: Float32Array,
  rayCount: number,
  cx: number,
  cy: number,
  cz: number,
  elapsedSeconds: number,
  activityAlpha: number,
  isJinx: boolean,
  reducedMotion: boolean
): void {
  const safeRays = Math.min(rayCount, Math.floor(positions.length / 6), Math.floor(colors.length / 6));
  const alpha = clamp01(activityAlpha);

  for (let i = 0; i < safeRays; i++) {
    const idx = i + 1;
    const seedA = (idx * 0.618033988749895) % 1;
    const seedB = (idx * 0.381966011250105) % 1;
    const isHaloRay = i % 3 === 0;
    const angle = (i / Math.max(1, safeRays)) * Math.PI * 2 + (reducedMotion ? 0 : elapsedSeconds * (isHaloRay ? -0.18 : 0.26));
    const shimmer = reducedMotion ? 0.85 : 0.60 + 0.40 * Math.sin(elapsedSeconds * (3.2 + seedA * 3.0) + idx * 1.7);

    // Origem no centro do peito ou na coroa da silhueta ao redor
    const ox = isHaloRay ? cx + Math.cos(angle) * (5.0 + seedB * 3.5) : cx + Math.cos(angle) * 0.6;
    const oy = isHaloRay ? cy + 8.5 + Math.sin(angle) * (8.0 + seedA * 3.0) : cy + Math.sin(angle) * 0.6;
    const oz = isHaloRay ? cz - 0.8 : cz + 0.15;

    const rayLen = (isHaloRay ? 7.5 + seedB * 7.5 : 10.5 + seedA * 14.0) * (0.45 + 0.55 * alpha) * (0.75 + 0.40 * shimmer);
    const tx = ox + Math.cos(angle) * rayLen;
    const ty = oy + Math.sin(angle) * rayLen * (isHaloRay ? 1.1 : 0.96);
    const tz = oz + (seedB - 0.5) * 3.2;

    const j = i * 6;
    positions[j] = ox;
    positions[j + 1] = oy;
    positions[j + 2] = oz;
    positions[j + 3] = tx;
    positions[j + 4] = ty;
    positions[j + 5] = tz;

    const innerIntensity = alpha * (0.72 + 0.28 * shimmer);
    const outerIntensity = alpha * 0.08 * shimmer;

    // Cor interna quente (dourado solar / rosa luminoso) suavizando nas pontas
    const r0 = isJinx ? 1.0 : 1.0;
    const g0 = isJinx ? 0.36 : 0.84;
    const b0 = isJinx ? 0.78 : 0.28;
    const r1 = isJinx ? 0.96 : 0.98;
    const g1 = isJinx ? 0.14 : 0.60;
    const b1 = isJinx ? 0.58 : 0.05;

    colors[j] = r0 * innerIntensity;
    colors[j + 1] = g0 * innerIntensity;
    colors[j + 2] = b0 * innerIntensity;
    colors[j + 3] = r1 * outerIntensity;
    colors[j + 4] = g1 * outerIntensity;
    colors[j + 5] = b1 * outerIntensity;
  }
}

/**
 * Distorção acústica por ondas de choque e refração ao redor do núcleo da voz/rosto.
 */
export function voiceDistortion(dist: number, time: number, speechPower: number, seed: number) {
  if (speechPower <= 0.005 || dist >= 4.8) return 0;
  const u = Math.max(0, 1 - dist / 4.8);
  const falloff = u * u * (3 - 2 * u);
  const wave = Math.sin(dist * 1.8 - time * 11 + seed * .12);
  return wave * .8 * falloff * Math.min(1, speechPower);
}

/** Compact mouth/nose ellipse in the bust's local coordinates, before head rotation. */
export function mouthDistortion(x:number,y:number,z:number,time:number,speechPower:number,reduced=false) {
  if(reduced || speechPower<=.005) return 0;
  const radius=Math.hypot(x/4.4,(y-5.2)/2.6,(z-2)/4);
  return voiceDistortion(radius*4.8,time,speechPower,0);
}

/**
 * Determina o peso de "halo / poeira estelar" da partícula (0.0 = estrutura firme, 1.0 = aura etérea livre).
 * Partículas fora da silhueta ou com brilho suave recebem peso alto para flutuação harmônica.
 */
export function computeHaloWeight(
  x: number,
  y: number,
  colorG: number,
  edgeLeft: Float32Array,
  edgeRight: Float32Array,
  isJinx = false
): number {
  const row = Math.max(0, Math.min(107, Math.floor((y + 27) * 2)));
  const left = edgeLeft[row];
  const right = edgeRight[row];

  // Pink's green channel is low even on bright structural strands. Preserve
  // everything inside Jinx's silhouette, including her hair above y=17.
  if (isJinx) {
    if (!Number.isFinite(left) || !Number.isFinite(right) || left > right) return 0;
    const outside = Math.max(left - x, x - right, 0);
    return outside > .05 ? Math.min(1, .4 + outside * .3) : 0;
  }

  // Acima da coroa do crânio (y > 17.0) toda a densidade é aura estelar
  if (y > 17.0) {
    const headOver = Math.min(1.0, (y - 17.0) / 3.0);
    return Math.max(0.6, headOver);
  }

  // Se a partícula estiver fora dos limites da silhueta corporal
  let distanceOutside = 0;
  if (Number.isFinite(left) && x < left) {
    distanceOutside = left - x;
  } else if (Number.isFinite(right) && x > right) {
    distanceOutside = x - right;
  }

  if (distanceOutside > 0.05) {
    return Math.min(1.0, 0.4 + distanceOutside * 0.3);
  }

  // Para partículas dentro da silhueta, verificar o canal de brilho (faíscas/pontos esparsos)
  const threshold = 0.46;
  if (colorG < threshold) {
    // Ponto difuso / centelha fraca dentro da área do corpo
    const dimFactor = Math.max(0, (threshold - colorG) / threshold);
    return Math.min(0.85, 0.35 + dimFactor * 0.5);
  }

  // Linhas contínuas e estruturais do rosto/peito permanecem 100% ancoradas (peso 0)
  return 0.0;
}

/**
 * Movimento de flutuação e levitação quântica para as partículas da aura / halo ao redor do corpo.
 * Movimento contínuo, suave e tridimensional, preservando a anatomia do busto.
 */
export function haloParticleMotion(
  _x: number,
  _y: number,
  _z: number,
  time: number,
  haloWeight: number,
  seed: number,
  speechPower = 0
) {
  if (haloWeight <= 0.005) {
    return { dx: 0, dy: 0, dz: 0, alphaMod: 1.0 };
  }

  // Três frequências desfasadas para movimento orgânico de gravidade zero
  const w1 = 0.55 + (seed % 0.35);
  const w2 = 0.45 + ((seed * 1.618) % 0.28);
  const w3 = 0.65 + ((seed * 2.718) % 0.38);

  const phaseX = seed * 6.2831853;
  const phaseY = (seed * 3.1415926) + 1.25;
  const phaseZ = (seed * 4.7123889) + 2.50;

  // Respiração cósmica suave: pulso de expansão radial sutil
  const breath = 0.85 + 0.15 * Math.sin(time * 1.5 + seed * 2.0);
  const speechLift = 1.0 + speechPower * 0.45;

  // Amplitude calibrada: suave, fluida, perceptível e contida
  const baseAmp = haloWeight * 0.55 * breath * speechLift;

  // Deriva nos 3 eixos
  const dx = Math.sin(time * w1 + phaseX) * baseAmp * 0.85;
  const dy = Math.cos(time * w2 + phaseY) * baseAmp * 1.10; // flutuação vertical suave
  const dz = Math.sin(time * w3 + phaseZ) * baseAmp * 0.70; // flutuação de profundidade

  // Micro-cintilação estelar (twinkle orgânico)
  const twinkle = Math.sin(time * 2.8 + seed * 9.42);
  const alphaMod = 1.0 + haloWeight * 0.20 * twinkle;

  return { dx, dy, dz, alphaMod };
}
