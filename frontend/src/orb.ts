/**
 * Jones Moraes — ULTRON Neural Quantum Engine
 * Propriedade de Jones Moraes — https://github.com/JonesMoraes/ultron-neural
 *
 * Motor neural holográfico e visualizador 3D quântico acelerado por GPU (WebGL).
 *
 * Estados do Orbe:
 *  idle      – fluxo toroidal quântico (roda-moinho) e deriva harmônica
 *  listening – contração focal e ressonância acústica
 *  thinking  – conectividade sináptica de alta densidade e elétrons quânticos
 *  speaking  – vórtice harmônico, ondas de choque e dispersão espectral
 *  executing – sinergia holo-quântica dourada
 *
 * Especial:
 *  triggerDemo() – sequência de iluminação holo-quântica
 */

import * as THREE from "three";
import {createSolarSystem,updateSolarSystem,solarCenter,SOLAR_BODIES} from "./solar-system.ts";
import { sampleBust, speechAura, extractBustSilhouette } from "./bust-reference.ts";
import { assemblyProgress, emberMotion, writeOrbReturn, writeCelestialAssembly, chestCorePulse, mouthDistortion, computeHaloWeight, haloParticleMotion } from "./bust-effects.ts";
import { createVoiceRefraction } from './voice-refraction.ts';
import { createHeadMotion, createHeadGesture, makeHeadTransform, transformHeadPoint, type HeadGestureKind } from "./head-motion.ts";
import { createEnergyLandscape, type FaceBackdropMode } from "./energy-landscape.ts";
import { createAvatarAtmosphere } from "./avatar-atmosphere.ts";
import { createGpuFaceLayer } from "./gpu-face-layer.ts";
import {
  GATHERING_PARTICLE_COUNT,
  isOrbGatheringActive,
  updateGatheringAlpha,
  writeGatheringParticles,
} from "./orb-gathering.ts";
import {
  type PerformanceMode,
  type ResolvedTier,
  type QualityBudgets,
  resolveQualityProfile,
  stepDownTier,
  detectWebGLRendererString,
  normalizePerformanceMode,
} from "./perf-profile.ts";

export type OrbState = "idle" | "listening" | "thinking" | "speaking" | "executing";

export interface Orb {
  setPersona(persona:'elo'|'jinx'):void;
  setLandscapeIntensity(value:number):void;
  setFaceBackdropMode(mode: FaceBackdropMode): void;
  getFaceBackdropMode(): FaceBackdropMode;
  setPerformanceMode(mode: PerformanceMode): void;
  getPerformanceInfo(): { requestedMode: PerformanceMode; resolvedTier: ResolvedTier; gpuLabel: string; cpuShareMode: boolean };
  setState(s: OrbState): void;
  setAnalyser(a: AnalyserNode | null): void;
  triggerDemo(): void;
  setFaceMorph(active: boolean): void;
  isFaceMorphActive(): boolean;
  getFaceMorphProgress(): number;
  triggerHeadGesture(kind: HeadGestureKind): void;
  setWordMorph(word: string, durationSeconds?: number): void;
  setPlanetMorph(planet: string | null, durationSeconds?: number): void;
  resetToNormal(): void;
  destroy(): void;
}

export interface PlanetData {
  planetId: string;
  targetPositions: Float32Array;
  targetColors: Float32Array;
  axialTilt: number;
  rotationSpeed: number;
}

/**
 * Modela os pontos paramétricos tridimensionais e o mapa cromático por vértice de corpos celestes
 * (Terra, Saturno com anéis e Divisão de Cassini, Marte com calotas polares, Lua craterada, Júpiter com Grande Mancha e o Sol).
 */
export function samplePlanetPoints(planet: string, count: number): PlanetData {
  const positions = new Float32Array(count * 3);
  const colors = new Float32Array(count * 3);
  const p = (planet || "terra").toLowerCase().trim();

  let axialTilt = 0.41; // 23.5° padrão (Terra)
  let rotationSpeed = 0.55;

  if (p === "saturno" || p === "saturn") {
    // ── SATURNO: Esferoide Dourado + Disco Plano de Anéis Concêntricos com Divisão de Cassini ──
    axialTilt = 0.466; // 26.7°
    rotationSpeed = 0.75;
    const ringCount = Math.floor(count * 0.45); // 45% dos pontos nos anéis
    const bodyCount = count - ringCount;        // 55% dos pontos no globo de Saturno

    // 1. Corpo de Saturno (Esferoide Oblato - achatado nos polos)
    for (let i = 0; i < bodyCount; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const r = 13.0 + (Math.random() - 0.5) * 0.4;
      const rx = r * Math.sin(phi) * Math.cos(theta);
      const ry = r * Math.cos(phi) * 0.88; // achatamento polar joviano/saturniano
      const rz = r * Math.sin(phi) * Math.sin(theta);
      positions[i * 3]     = rx;
      positions[i * 3 + 1] = ry;
      positions[i * 3 + 2] = rz;

      // Cor dourada e âmbar suave de Saturno com sutis faixas atmosféricas
      const band = Math.sin(ry * 0.75);
      colors[i * 3]     = 0.94 + band * 0.04;
      colors[i * 3 + 1] = 0.73 + band * 0.05;
      colors[i * 3 + 2] = 0.28 + band * 0.04;
    }

    // 2. Anéis de Saturno (Disco Equatorial plano com Divisão de Cassini)
    // Anel B: r de 16.5 a 21.2
    // Divisão de Cassini: r de 21.2 a 22.8 (lacuna sem partículas)
    // Anel A: r de 22.8 a 29.8
    for (let i = 0; i < ringCount; i++) {
      const idx = bodyCount + i;
      const angle = (i / ringCount) * Math.PI * 2 + (Math.random() - 0.5) * 0.04;
      
      let rRing: number;
      const isRingA = Math.random() > 0.58;
      if (isRingA) {
        rRing = 22.8 + Math.random() * 7.0; // Anel A exterior
      } else {
        rRing = 16.5 + Math.random() * 4.7; // Anel B interior (mais brilhante)
      }

      const yFuzz = (Math.random() - 0.5) * 0.22; // anel perfeitamente plano
      positions[idx * 3]     = Math.cos(angle) * rRing;
      positions[idx * 3 + 1] = yFuzz;
      positions[idx * 3 + 2] = Math.sin(angle) * rRing;

      // Partículas de gelo e minerais dos anéis
      if (isRingA) {
        colors[idx * 3]     = 0.84;
        colors[idx * 3 + 1] = 0.78;
        colors[idx * 3 + 2] = 0.68;
      } else {
        colors[idx * 3]     = 0.96;
        colors[idx * 3 + 1] = 0.88;
        colors[idx * 3 + 2] = 0.62;
      }
    }
  } else if (p === "marte" || p === "mars") {
    // ── MARTE: O Planeta Vermelho com Calotas Polares e Relevo Vulcânico ──
    axialTilt = 0.44; // 25.2°
    rotationSpeed = 0.48;
    const rBase = 19.5;

    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const lat = Math.PI / 2 - phi;
      const lon = theta;

      const r = rBase + (Math.random() - 0.5) * 0.4;
      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      // Calotas polares nos topos Norte e Sul
      if (Math.abs(y) > 16.2) {
        colors[i * 3]     = 0.98; // Branco glacial
        colors[i * 3 + 1] = 0.98;
        colors[i * 3 + 2] = 1.00;
      } else {
        // Regiões escuras de rocha basáltica vs desertos de areia rica em ferro
        const terrain = Math.sin(lat * 3.0) * Math.cos(lon * 2.0);
        if (terrain > 0.35) {
          colors[i * 3]     = 0.52; // Basalto escuro
          colors[i * 3 + 1] = 0.20;
          colors[i * 3 + 2] = 0.10;
        } else {
          colors[i * 3]     = 0.92; // Ferrugem alaranjada marciana
          colors[i * 3 + 1] = 0.35;
          colors[i * 3 + 2] = 0.12;
        }
      }
    }
  } else if (p === "lua" || p === "moon") {
    // ── LUA: Esfera Cinza Prateada com Mares Basálticos e Bordas de Crateras ──
    axialTilt = 0.027; // 1.54°
    rotationSpeed = 0.22;
    const rBase = 18.5;

    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const lat = Math.PI / 2 - phi;
      const lon = theta;

      const marePattern = Math.sin(lat * 2.2 + 0.4) * Math.cos(lon * 1.8);
      const isMare = marePattern > 0.22;

      const r = isMare ? (rBase - 0.2) : (rBase + 0.3);
      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      if (isMare) {
        colors[i * 3]     = 0.32; // Mar lunar escuro
        colors[i * 3 + 1] = 0.35;
        colors[i * 3 + 2] = 0.40;
      } else {
        const fuzz = Math.random() * 0.12;
        colors[i * 3]     = 0.84 + fuzz; // Planalto lunar prateado
        colors[i * 3 + 1] = 0.86 + fuzz;
        colors[i * 3 + 2] = 0.90 + fuzz;
      }
    }
  } else if (p === "jupiter" || p === "júpiter") {
    // ── JÚPITER: Gigante Gasoso com Faixas Latitudinais e Grande Mancha Vermelha ──
    axialTilt = 0.054; // 3.1°
    rotationSpeed = 1.05;
    const rBase = 22.5;

    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const lat = (Math.PI / 2 - phi) * (180 / Math.PI);
      const lon = theta * (180 / Math.PI);

      const r = rBase + (Math.random() - 0.5) * 0.35;
      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi) * 0.94; // achatamento joviano
      const z = r * Math.sin(phi) * Math.sin(theta);

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      // Grande Mancha Vermelha
      const distToSpot = Math.hypot(lat - (-22), (lon % 360) - 40);
      if (distToSpot < 13) {
        colors[i * 3]     = 0.92;
        colors[i * 3 + 1] = 0.16;
        colors[i * 3 + 2] = 0.10;
      } else {
        const band = Math.sin(lat * 0.28);
        if (band > 0.3) {
          colors[i * 3]     = 0.95; // Faixas claras de amônia
          colors[i * 3 + 1] = 0.88;
          colors[i * 3 + 2] = 0.72;
        } else if (band < -0.3) {
          colors[i * 3]     = 0.68; // Cinturões marrons
          colors[i * 3 + 1] = 0.32;
          colors[i * 3 + 2] = 0.15;
        } else {
          colors[i * 3]     = 0.88; // Âmbar de transição
          colors[i * 3 + 1] = 0.58;
          colors[i * 3 + 2] = 0.24;
        }
      }
    }
  } else if (p === "sol" || p === "sun") {
    // ── O SOL: Esfera Termonuclear Viva com Corona e Labaredas Radiantes ──
    axialTilt = 0.12;
    rotationSpeed = 0.42;
    const rBase = 18.0;

    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const isFlare = Math.random() < 0.25;
      const r = isFlare ? (rBase + Math.random() * 14.0) : (rBase + (Math.random() - 0.5) * 0.6);

      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      if (isFlare) {
        colors[i * 3]     = 0.98; // Labareda solar
        colors[i * 3 + 1] = 0.38;
        colors[i * 3 + 2] = 0.05;
      } else {
        colors[i * 3]     = 1.00; // Núcleo dourado incandescente
        colors[i * 3 + 1] = 0.88;
        colors[i * 3 + 2] = 0.25;
      }
    }
  } else if (p === "galaxia" || p === "galaxy") {
    // ── GALÁXIA ESPIRAL: bojo dourado, três braços azul-gelo e halo estelar difuso ──
    axialTilt = 0.9; // ~51,6° de inclinação de exibição
    rotationSpeed = 0.35;
    const arms = 3;

    for (let i = 0; i < count; i++) {
      const role = Math.random();
      let gx: number, gy: number, gz: number;

      if (role < 0.08) {
        // Halo estelar difuso envolvendo o disco (estrelas antigas e apagadas)
        const theta = Math.random() * Math.PI * 2;
        const phi = Math.acos(2 * Math.random() - 1);
        const rHalo = 24 + Math.random() * 8;
        gx = rHalo * Math.sin(phi) * Math.cos(theta);
        gy = rHalo * Math.cos(phi) * 0.45;
        gz = rHalo * Math.sin(phi) * Math.sin(theta);
      } else {
        // Disco: braços espirais logarítmicos com densidade decrescente
        const arm = i % arms;
        const t01 = Math.pow(Math.random(), 0.7);
        const angle = t01 * 5.2 + (arm / arms) * Math.PI * 2 + (Math.random() - 0.5) * 0.55;
        const r = t01 * 23;
        const jitter = 1.1 * (1 - t01) + 0.55;
        gx = Math.cos(angle) * r + (Math.random() - 0.5) * jitter;
        gz = Math.sin(angle) * r + (Math.random() - 0.5) * jitter;
        gy = (Math.random() - 0.5) * (2.4 * (1 - t01) + 0.5); // bojo central mais espesso
      }

      positions[i * 3]     = gx;
      positions[i * 3 + 1] = gy;
      positions[i * 3 + 2] = gz;

      const radial = Math.hypot(gx, gz);
      if (role < 0.08) {
        const dim = 0.28 + Math.random() * 0.22;
        colors[i * 3]     = dim;
        colors[i * 3 + 1] = dim;
        colors[i * 3 + 2] = dim * 1.25;
      } else if (radial < 6) {
        colors[i * 3]     = 1.00; // Núcleo dourado incandescente
        colors[i * 3 + 1] = 0.84;
        colors[i * 3 + 2] = 0.45;
      } else if (Math.random() < 0.06) {
        colors[i * 3]     = 0.95; // Aglomerados rosados de formação estelar nos braços
        colors[i * 3 + 1] = 0.45;
        colors[i * 3 + 2] = 0.75;
      } else {
        colors[i * 3]     = 0.48; // Braços azul-gelo
        colors[i * 3 + 1] = 0.66;
        colors[i * 3 + 2] = 1.00;
      }
    }
  } else {
    // ── PLANETA TERRA: Continentes Verdes, Oceanos Azuis, Calotas e Nuvens ──
    axialTilt = 0.41; // 23.5°
    rotationSpeed = 0.50;
    const rBase = 20.2;

    function isEarthLand(latDeg: number, lonDeg: number): boolean {
      if (latDeg < -62) return true; // Antártida
      if (latDeg > 60 && lonDeg > -55 && lonDeg < -15) return true; // Groenlândia
      if (latDeg >= -56 && latDeg <= 12 && lonDeg >= -82 && lonDeg <= -34) return true; // América do Sul
      if (latDeg >= 10 && latDeg <= 72 && lonDeg >= -168 && lonDeg <= -52) return true; // América do Norte
      if (latDeg >= -35 && latDeg <= 37 && lonDeg >= -18 && lonDeg <= 52) return true; // África
      if (latDeg >= 12 && latDeg <= 78 && lonDeg >= -10 && lonDeg <= 175) return true; // Eurásia
      if (latDeg >= -44 && latDeg <= -10 && lonDeg >= 112 && lonDeg <= 154) return true; // Austrália
      if (latDeg >= -10 && latDeg <= 45 && lonDeg >= 95 && lonDeg <= 145) return true; // Sudeste Asiático / Japão
      return false;
    }

    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const latDeg = (Math.PI / 2 - phi) * (180 / Math.PI);
      const lonDeg = theta * (180 / Math.PI) - 180;

      const isLand = isEarthLand(latDeg, lonDeg);
      const isCloud = Math.random() < 0.12;

      let r = rBase;
      if (isCloud) {
        r = rBase + 1.2;
      } else if (isLand) {
        r = rBase + 0.35;
      } else {
        r = rBase - 0.12;
      }

      const x = r * Math.sin(phi) * Math.cos(theta);
      const y = r * Math.cos(phi);
      const z = r * Math.sin(phi) * Math.sin(theta);

      positions[i * 3]     = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;

      if (isCloud) {
        colors[i * 3]     = 0.95; // Nuvens brancas
        colors[i * 3 + 1] = 0.98;
        colors[i * 3 + 2] = 1.00;
      } else if (Math.abs(latDeg) > 65) {
        colors[i * 3]     = 0.94; // Calotas polares
        colors[i * 3 + 1] = 0.97;
        colors[i * 3 + 2] = 1.00;
      } else if (isLand) {
        colors[i * 3]     = 0.08; // Continentes verde esmeralda
        colors[i * 3 + 1] = 0.76;
        colors[i * 3 + 2] = 0.36;
      } else {
        colors[i * 3]     = 0.02; // Oceanos azul safira
        colors[i * 3 + 1] = 0.45;
        colors[i * 3 + 2] = 0.92;
      }
    }
  }

  const simplePalette:Record<string,number[]>={mercurio:[.65,.60,.53],venus:[.92,.68,.28],urano:[.3,.8,.95],netuno:[.12,.4,.95]};
  if(simplePalette[p]){
    for(let i=0;i<count;i++){const shade=.8+.2*Math.sin(positions[i*3+1]*.4);for(let k=0;k<3;k++)colors[i*3+k]=simplePalette[p][k]*shade;}
  }
  return { planetId: p, targetPositions: positions, targetColors: colors, axialTilt, rotationSpeed };
}

/**
 * Orbe interativo e busto frontal de partículas amostrado da referência canônica.
 * Sem feições articuladas; aura de fala, formação gradual e faíscas periféricas.
 */
export function createOrb(canvas: HTMLCanvasElement): Orb {
  let destroyed = false;
  let persona: 'elo'|'jinx' = 'elo';
  let landscapeIntensity=.82;
  const N = 60000;
  const normalCount = 4500;

  // Aceleração por GPU dedicada (WebGL 3D de alto desempenho, poupando processador)
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    powerPreference: "high-performance",
    precision: "highp",
    stencil: false,
    depth: true,
    premultipliedAlpha: true,
    preserveDrawingBuffer: false,
    failIfMajorPerformanceCaveat: false
  });
  renderer.setClearColor(0x050508, 1);

  const reducedMotionPref = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const hwHints = {
    rendererString: detectWebGLRendererString(renderer.getContext()),
    cores: typeof navigator !== "undefined" ? navigator.hardwareConcurrency : 4,
    deviceMemoryGb: typeof navigator !== "undefined" ? (navigator as unknown as { deviceMemory?: number }).deviceMemory : 8,
    reducedMotion: Boolean(reducedMotionPref),
  };
  let requestedPerfMode: PerformanceMode = "auto";
  let tierOverride: ResolvedTier | undefined = undefined;
  let qualityProfile: QualityBudgets = resolveQualityProfile(requestedPerfMode, hwHints);
  let lowFpsWindowFrames = 0;
  let lowFpsWindowStart = -1;
  let lowFpsStrikeCount = 0;

  const scene = new THREE.Scene();
  const avatarAtmosphere = createAvatarAtmosphere(scene);
  const initialW = Math.max(2, (typeof window !== "undefined" ? window.innerWidth : 0) || canvas.clientWidth || 1280);
  const initialH = Math.max(2, (typeof window !== "undefined" ? window.innerHeight : 0) || canvas.clientHeight || 720);
  const camera = new THREE.PerspectiveCamera(
    45,
    initialW / initialH,
    1,
    1000
  );
  camera.position.z = 80;

  function syncViewportSize(): void {
    const rawW = (typeof window !== "undefined" ? window.innerWidth : 0) || canvas.clientWidth || 0;
    const rawH = (typeof window !== "undefined" ? window.innerHeight : 0) || canvas.clientHeight || 0;
    if (rawW < 2 || rawH < 2) return;
    const targetDpr = Math.min((typeof window !== "undefined" ? window.devicePixelRatio : 1) || 1, qualityProfile.pixelRatioCap);
    camera.aspect = rawW / rawH;
    camera.updateProjectionMatrix();
    renderer.setPixelRatio(targetDpr);
    renderer.setSize(rawW, rawH, false);
  }

  function applyPerformanceBudget() {
    qualityProfile = resolveQualityProfile(requestedPerfMode, hwHints, tierOverride);
    syncViewportSize();
    const cl = typeof document !== "undefined" ? document.body?.classList : null;
    cl?.toggle("elo-lite-mode", qualityProfile.blurMode === "off");
    cl?.toggle("elo-soft-graphics", qualityProfile.blurMode === "soft");
  }
  applyPerformanceBudget();
  const voiceRefraction=createVoiceRefraction();
  const voiceWorldCenter=new THREE.Vector3();

  // ── Particles ──────────────────────────────────────────────────────────────
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(N * 3);
  const vel = new Float32Array(N * 3);
  const phase = new Float32Array(N);

  for (let i = 0; i < N; i++) {
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    const r = Math.pow(Math.random(), 0.5) * 25;
    pos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
    pos[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
    pos[i * 3 + 2] = r * Math.cos(phi);
    phase[i] = Math.random() * 1000;
  }

  const posAttr = new THREE.BufferAttribute(pos, 3);
  posAttr.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute("position", posAttr);

  const colors = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {
    colors[i * 3]     = 0.85;
    colors[i * 3 + 1] = 0.47;
    colors[i * 3 + 2] = 0.02;
  }
  const colorAttr = new THREE.BufferAttribute(colors, 3);
  colorAttr.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute("color", colorAttr);

  const mat = new THREE.PointsMaterial({
    vertexColors: true,
    size: 0.38,
    transparent: true,
    opacity: 0.72,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const points = new THREE.Points(geo, mat);
  scene.add(points);

  // ── Connection lines ────────────────────────────────────────────────────────
  const MAX_LINES = 24000;
  const linePos = new Float32Array(MAX_LINES * 6);
  const lineColors = new Float32Array(MAX_LINES * 6);
  const lineGeo = new THREE.BufferGeometry();
  const linePosAttr = new THREE.BufferAttribute(linePos, 3);
  linePosAttr.setUsage(THREE.DynamicDrawUsage);
  lineGeo.setAttribute("position", linePosAttr);
  const lineColAttr = new THREE.BufferAttribute(lineColors, 3);
  lineColAttr.setUsage(THREE.DynamicDrawUsage);
  lineGeo.setAttribute("color", lineColAttr);
  lineGeo.setDrawRange(0, 0);

  const lineMat = new THREE.LineBasicMaterial({
    vertexColors: true,
    transparent: true,
    opacity: 0.0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const lines = new THREE.LineSegments(lineGeo, lineMat);
  scene.add(lines);

  // ── Electrons ──────────────────────────────────────────────────────────────
  const MAX_ELECTRONS = 200;
  const electronGeo = new THREE.BufferGeometry();
  const electronPos = new Float32Array(MAX_ELECTRONS * 3);
  const elecPosAttr = new THREE.BufferAttribute(electronPos, 3);
  elecPosAttr.setUsage(THREE.DynamicDrawUsage);
  electronGeo.setAttribute("position", elecPosAttr);
  electronGeo.setDrawRange(0, 0);

  const electronMat = new THREE.PointsMaterial({
    color: 0xf59e0b,
    size: 0.75,
    transparent: true,
    opacity: 0.95,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const electronPoints = new THREE.Points(electronGeo, electronMat);
  scene.add(electronPoints);

  // ── Subtle peripheral gathering particles (thinking / executing) ────────────
  const gatheringPos = new Float32Array(GATHERING_PARTICLE_COUNT * 3);
  const gatheringColors = new Float32Array(GATHERING_PARTICLE_COUNT * 3);
  const gatheringGeo = new THREE.BufferGeometry();
  const gatheringPosAttr = new THREE.BufferAttribute(gatheringPos, 3);
  gatheringPosAttr.setUsage(THREE.DynamicDrawUsage);
  const gatheringColAttr = new THREE.BufferAttribute(gatheringColors, 3);
  gatheringColAttr.setUsage(THREE.DynamicDrawUsage);
  gatheringGeo.setAttribute("position", gatheringPosAttr);
  gatheringGeo.setAttribute("color", gatheringColAttr);
  const gatheringMat = new THREE.PointsMaterial({
    vertexColors: true,
    size: 0.40,
    transparent: true,
    opacity: 0.90,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const gatheringPoints = new THREE.Points(gatheringGeo, gatheringMat);
  gatheringPoints.visible = false;
  gatheringPoints.frustumCulled = false;
  scene.add(gatheringPoints);
  let gatheringAlpha = 0;

  interface Electron {
    sx: number; sy: number; sz: number;
    ex: number; ey: number; ez: number;
    t: number;
    speed: number;
  }
  const activeElectrons: Electron[] = [];
  let electronSpawnRate = 0;
  let targetElectronRate = 0;
  let lastElectronSpawn = 0;

  interface ConnectionPoint {
    x1: number; y1: number; z1: number;
    x2: number; y2: number; z2: number;
  }
  const connectionPool: ConnectionPoint[] = Array.from({ length: 500 }, () => ({
    x1: 0, y1: 0, z1: 0,
    x2: 0, y2: 0, z2: 0
  }));
  let activeConnectionCount = 0;
  const nodeConn = new Uint8Array(N);

  // ── Base state vars ────────────────────────────────────────────────────────
  let state: OrbState = "idle";
  let targetRadius = 25, currentRadius = 25;
  let targetSpeed = 0.3,  currentSpeed  = 0.3;
  let targetBright = 0.6, currentBright = 0.6;
  let targetSize   = 0.4, currentSize   = 0.4;
  let lineAmount = 0, targetLineAmount = 0;
  const lineDistance = 8;

  let spinX = 0, spinY = 0, spinZ = 0;
  let transitionEnergy = 0;
  let lastState: OrbState = "idle";
  let cloudZ = 0, cloudZVel = 0;

  // ── Speaking-specific vars ─────────────────────────────────────────────────
  let vortexStrength = 0, targetVortex = 0;
  let breathAmp = 0, targetBreathAmp = 0;
  let shockwave = 0;
  let prevBass = 0;
  let burstCooldown = 1.5;

  // Delta time tracking
  let prevT = 0;

  // ── Audio ──────────────────────────────────────────────────────────────────
  let analyser: AnalyserNode | null = null;
  let freqData = new Uint8Array(64);
  let timeData = new Uint8Array(128);
  let bass = 0, mid = 0, treble = 0, voiceRms = 0;

  const clock = new THREE.Clock();

  // ── Colour helpers ─────────────────────────────────────────────────────────
  // Default resting & communicative state: Âmbar Ouro Escuro e Acolhedor (sem ofuscar a visão)
  const COL_BASE        = new THREE.Color(0xd97706); // Âmbar rico escuro
  const COL_THINK       = new THREE.Color(0xb45309); // Âmbar mais escuro e sóbrio para raciocínio
  const COL_SPEAK       = new THREE.Color(0xd97706); // Âmbar ressonante
  const COL_BRIGHT      = new THREE.Color(0xf59e0b); // Dourado quente equilibrado
  const COL_FLASH       = new THREE.Color(0xfffbeb); // Tom claro suave (sem branco estourado)

  // Executing state: Dourado Puro Radiante e Imponente ("para que ninguém entenda o que ele é")
  const COL_EXEC_1      = new THREE.Color(0xffc107); // Dourado vivo radiante puro
  const COL_EXEC_2      = new THREE.Color(0xd97706); // Ouro âmbar profundo
  const COL_EXEC_LINE   = new THREE.Color(0xfbbf24); // Linhas de circuitos douradas radiantes
  const COL_EXEC_ELEC   = new THREE.Color(0xfffbeb); // Elétrons dourados/brancos radiantes
  const _tmpColor   = new THREE.Color();
  const _rainbowCol = new THREE.Color();
  const COL_WHITE   = new THREE.Color(0xffffff);

  let targetState: OrbState = "idle";
  let executingUntil = 0;

  // ── 3D Cybernetic Face Morph state ─────────────────────────────────────────
  let faceMorphActive = false;
  let faceMorphProgress = 0.0; // 0.0 = sphere orb, 1.0 = cybernetic face
  const faceTargetPos = new Float32Array(N * 3);
  const headTargets = new Float32Array(N * 3);
  const faceCenterGains = new Float32Array(N);
  const headMotion = createHeadMotion();
  const headGesture = createHeadGesture();
  let lastHeadPose = makeHeadTransform(0, 0, 0);
  let wasGpuFaceActive = false;
  let prevAliveElectrons = 0;
  const auraAnchor = new Float32Array(3);
  const chestAnchor = new Float32Array(3);
  const reducedMotion = reducedMotionPref;
  const faceColors = new Float32Array(N * 3);
  const haloWeights = new Float32Array(N);
  let faceReady = false;
  let faceRequested = false;
  let assemblyStarted = -1;
  let assemblyWasActive = false;
  const assemblyFrom = new Float32Array(N * 3);
  let disassemblyStarted = -1;
  const disassemblyFrom = new Float32Array(N * 3);
  const edgeLeft = new Float32Array(108).fill(Infinity);
  const edgeRight = new Float32Array(108).fill(-Infinity);
  const landscape = createEnergyLandscape(scene);
  try {
    const savedBackdrop = typeof window !== 'undefined' ? window.localStorage?.getItem('elo_face_backdrop_mode') : null;
    if (savedBackdrop === 'mountains' || savedBackdrop === 'waves') {
      landscape.setBackdropMode(savedBackdrop);
    }
  } catch {}
  const reference = new Image();
  reference.onload = () => {
    if (destroyed) return;
    try {
      const buffer = document.createElement('canvas');
      buffer.width = reference.naturalWidth; buffer.height = reference.naturalHeight;
      const ctx = buffer.getContext('2d', { willReadFrequently: true });
      if (!ctx) throw new Error('Canvas unavailable');
      ctx.drawImage(reference, 0, 0);
      const refPixels = ctx.getImageData(0, 0, buffer.width, buffer.height).data;
      landscape.setBustSilhouette(extractBustSilhouette(refPixels, buffer.width, buffer.height));
      const sampled = sampleBust(refPixels, buffer.width, buffer.height, N, persona);
      faceTargetPos.set(sampled.positions); faceColors.set(sampled.colors);
      // Exclude isolated dust when finding the luminous body boundary.
      edgeLeft.fill(Infinity);edgeRight.fill(-Infinity);
      for (let i = 0; i < N; i++) {
        const x = faceTargetPos[i*3], y = faceTargetPos[i*3+1];
        const row = Math.max(0, Math.min(107, Math.floor((y+27)*2)));
        if (persona==='jinx' ? faceColors[i*3+2]<.55 : faceColors[i*3+1] < .48) continue;
        edgeLeft[row] = Math.min(edgeLeft[row],x);
        edgeRight[row] = Math.max(edgeRight[row],x);
      }
      for (let i = 0; i < N; i++) {
        const x = faceTargetPos[i*3], y = faceTargetPos[i*3+1];
        haloWeights[i] = computeHaloWeight(x, y, faceColors[i*3+1], edgeLeft, edgeRight, persona==='jinx');
        faceCenterGains[i] = Math.exp(-(x * x) / 20 - ((y - 5.2) * (y - 5.2)) / 18);
      }
      gpuFaceLayer.uploadBust(faceTargetPos, faceColors, haloWeights, phase, faceCenterGains, N);
      faceReady = true;
      if (faceRequested) {
        faceMorphActive = true;
        disassemblyStarted = -1;
        shockwave = 0.9;
        transitionEnergy = 1.0;
        for (let i = normalCount; i < N; i++) {
          const source = (i % normalCount) * 3;
          pos.set(pos.subarray(source, source + 3), i * 3);
          vel.fill(0, i * 3, i * 3 + 3);
        }
      }
    } catch (error) { console.error('ULTRON: falha ao preparar o busto', error); }
  };
  reference.onerror = () => console.error('ULTRON: referência do busto indisponível');
  reference.src = '/elo-bust-reference.png';

  const auraCanvas = document.createElement('canvas');
  auraCanvas.width = auraCanvas.height = 128;
  const auraCtx = auraCanvas.getContext('2d')!;
  const gradient = auraCtx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, 'rgba(255,241,170,1)');
  gradient.addColorStop(.16, 'rgba(255,195,30,.85)');
  gradient.addColorStop(.42, 'rgba(255,130,0,.35)');
  gradient.addColorStop(1, 'rgba(255,90,0,0)');
  auraCtx.fillStyle = gradient; auraCtx.fillRect(0,0,128,128);
  const auraTexture = new THREE.CanvasTexture(auraCanvas);
  const gpuFaceLayer = createGpuFaceLayer(scene, auraTexture, N);
  const glowMat = new THREE.PointsMaterial({ map: auraTexture, vertexColors: true,
    size: .46, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
    depthWrite: false, depthTest: false });
  const glowPoints = new THREE.Points(geo, glowMat);
  points.add(glowPoints);
  const auraMat = new THREE.SpriteMaterial({ map: auraTexture, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
  const aura = new THREE.Sprite(auraMat);
  aura.position.set(0, 5.2, 2); aura.scale.set(12, 10, 1);
  points.add(aura);
  const auraHaloMat = new THREE.SpriteMaterial({ map: auraTexture, transparent: true,
    opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
  const auraHalo = new THREE.Sprite(auraHaloMat);
  auraHalo.position.copy(aura.position); auraHalo.position.z -= .1;
  points.add(auraHalo);
  const auraCoreMat = new THREE.SpriteMaterial({ map: auraTexture, transparent: true,
    color: 0xffebbb, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
  const auraCore = new THREE.Sprite(auraCoreMat);
  auraCore.position.copy(aura.position); auraCore.position.z += .1;
  points.add(auraCore);
  let speechEnvelope = 0;
  let voiceLevel = 0;
  let voiceSlowAvg = 0;
  let prevVoiceLevel = 0;
  let speechKick = 0;
  let lastVoiceShockAt = -10;
  const voiceShockwaves: Array<{ r: number; speed: number; amp: number }> = [];
  const shockRadiiTuple: [number, number, number, number] = [0, 0, 0, 0];
  const shockAmpsTuple: [number, number, number, number] = [0, 0, 0, 0];

  const emberCount = 2400;
  const emberPositions = new Float32Array(emberCount*3);
  const emberColors = new Float32Array(emberCount*3);
  const emberGeo = new THREE.BufferGeometry();
  emberGeo.setAttribute('position', new THREE.BufferAttribute(emberPositions,3));
  emberGeo.setAttribute('color', new THREE.BufferAttribute(emberColors,3));
  const emberMat = new THREE.PointsMaterial({ map: auraTexture, vertexColors: true,
    size: .19, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
    depthWrite: false, depthTest: false });
  const embers = new THREE.Points(emberGeo,emberMat);
  embers.frustumCulled = false;
  points.add(embers);

  // ── Luz Interna da Existência no Peito (Coração do ULTRON) ────────────────────
  // Três camadas de luz volumétrica suave usando auraTexture (idêntico à cabeça):
  // 1. chestHalo: Halo difuso amplo de fundo (z = 0.82)
  // 2. chestAura: Luz dourada/plasma intermediária (z = 0.92)
  // 3. chestCore: Ponto nuclear incandescente (z = 1.02)
  // Centro do peito, acima do chat; a respiração do núcleo independe da voz.
  const chestHaloMat = new THREE.SpriteMaterial({
    map: auraTexture,
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: false
  });
  const chestHalo = new THREE.Sprite(chestHaloMat);
  chestHalo.position.set(0, -22.5, 0.82);
  chestHalo.scale.set(13, 13, 1);
  points.add(chestHalo);

  const chestAuraMat = new THREE.SpriteMaterial({
    map: auraTexture,
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: false
  });
  const chestAura = new THREE.Sprite(chestAuraMat);
  chestAura.position.set(0, -22.5, 0.92);
  chestAura.scale.set(7.5, 7.5, 1);
  points.add(chestAura);

  const chestCoreMat = new THREE.SpriteMaterial({
    map: auraTexture,
    transparent: true,
    color: 0xffebbb,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: false
  });
  const chestCore = new THREE.Sprite(chestCoreMat);
  chestCore.position.set(0, -22.5, 1.02);
  chestCore.scale.set(3.0, 3.0, 1);
  points.add(chestCore);
  let faceTaskAlpha = 0.0;


  // ── Celestial Planet Morph state ───────────────────────────────────────────
  let planetMorphActive = false;
  let planetMorphProgress = 0.0;
  let planetMorphUntil = 0;
  let currentPlanetData: PlanetData | null = null;
  let planetSpinAngle = 0.0;
  let celestialAssemblyStarted=-100;
  const celestialFrom=new Float32Array(N*3);
  let solarData:ReturnType<typeof createSolarSystem>|null=null;
  let solarTime=0,solarLabelAt=0;
  const solarLabels=document.createElement('div');solarLabels.className='solar-labels';solarLabels.hidden=true;
  const solarTags=SOLAR_BODIES.map(b=>{const el=document.createElement('span');el.textContent=b.name;solarLabels.append(el);return el});
  const solarNote=document.createElement('p');solarNote.textContent='SISTEMA SOLAR · escala e velocidades didáticas';solarLabels.append(solarNote);document.body.append(solarLabels);
  const solarVector=new THREE.Vector3();

  // ── Demo state ─────────────────────────────────────────────────────────────
  let demoActive = false;
  let demoStartTime = 0;
  let demoBurstNextAt = 0;  // clock time of next forced burst
  const DEMO_DURATION = 10.0; // seconds

  // ── Animate ────────────────────────────────────────────────────────────────
  let rafId = 0;
  let frameTick = 0;
  function animate() {
    if (destroyed) return;
    rafId = requestAnimationFrame(animate);
    if (typeof document !== "undefined" && document.hidden) {
      prevT = clock.getElapsedTime();
      return;
    }

    // Garante que o buffer WebGL nunca permaneça em 300x150 na abertura ou ao restaurar de minimizado
    const vw = (typeof window !== "undefined" ? window.innerWidth : 0) || canvas.clientWidth || 0;
    const vh = (typeof window !== "undefined" ? window.innerHeight : 0) || canvas.clientHeight || 0;
    if (vw >= 2 && vh >= 2) {
      const targetDpr = Math.min((typeof window !== "undefined" ? window.devicePixelRatio : 1) || 1, qualityProfile.pixelRatioCap);
      const expectedW = Math.round(vw * targetDpr);
      const expectedH = Math.round(vh * targetDpr);
      if (Math.abs(canvas.width - expectedW) > 2 || Math.abs(canvas.height - expectedH) > 2) {
        syncViewportSize();
      }
    }

    const t  = clock.getElapsedTime();
    const rawDt = t - prevT;
    const isIdleSimple =
      state === "idle" &&
      !demoActive &&
      !faceMorphActive &&
      !planetMorphActive &&
      faceMorphProgress < 0.01 &&
      planetMorphProgress < 0.01 &&
      gatheringAlpha < 0.005;
    const minInterval = qualityProfile.targetFps < 58
      ? (1 / qualityProfile.targetFps)
      : (isIdleSimple ? 0.0155 : 0);
    if (minInterval > 0 && rawDt < minInterval) {
      return;
    }
    frameTick += 1;
    const dt = Math.min(rawDt, 0.08);
    prevT = t;

    // Auto FPS watchdog: adapta qualquer máquina em modo Automático caso haja queda contínua de FPS após warmup
    if (
      requestedPerfMode === "auto" &&
      qualityProfile.tier !== "lite" &&
      t > 8 &&
      rawDt < 0.35
    ) {
      if (lowFpsWindowStart < 0) lowFpsWindowStart = t;
      lowFpsWindowFrames += 1;
      const elapsedWin = t - lowFpsWindowStart;
      if (elapsedWin >= 3.0) {
        const avgFps = lowFpsWindowFrames / elapsedWin;
        const minHealthyFps = qualityProfile.isIntegratedOrSoftwareGpu ? 18 : 22;
        if (avgFps < minHealthyFps) {
          lowFpsStrikeCount += 1;
          if (lowFpsStrikeCount >= 2) {
            tierOverride = stepDownTier(qualityProfile.tier);
            applyPerformanceBudget();
            lowFpsStrikeCount = 0;
          }
        } else {
          lowFpsStrikeCount = 0;
        }
        lowFpsWindowStart = t;
        lowFpsWindowFrames = 0;
      }
    }

    // ── Demo expiry ──────────────────────────────────────────────────────────
    if (demoActive && t - demoStartTime >= DEMO_DURATION) {
      demoActive = false;
    }

    // ── Planet Morph Expiry ──────────────────────────────────────────────────
    if (planetMorphActive && t >= planetMorphUntil) {
      planetMorphActive = false;
    }
    const targetPlanetMorph = planetMorphActive ? 1.0 : 0.0;
    planetMorphProgress += (targetPlanetMorph - planetMorphProgress) * 0.045;

    if (currentPlanetData && planetMorphProgress > 0.001) {
      planetSpinAngle += dt * currentPlanetData.rotationSpeed * 0.55;
      if(currentPlanetData===solarData && solarData){solarTime+=reducedMotion?0:dt;updateSolarSystem(solarData,solarTime);}
    }

    const demoElapsed = demoActive ? (t - demoStartTime) : -1;
    // Phases: 0-2s=BigBang, 2-5s=Hypervortex, 5-7.5s=PulseRings, 7.5-10s=Collapse
    const demoBigBang   = demoActive && demoElapsed < 2.0;
    const demoVortex    = demoActive && demoElapsed >= 2.0 && demoElapsed < 5.0;
    const demoPulse     = demoActive && demoElapsed >= 5.0 && demoElapsed < 7.5;
    const demoCollapse  = demoActive && demoElapsed >= 7.5;

    // ── Per-state targets ───────────────────────────────────────────────────
    if (demoActive) {
      if (demoBigBang) {
        targetRadius = 40;   targetSpeed = 1.0;   targetBright = 1.0;  targetSize = 0.75;
        targetLineAmount = 1.0; targetElectronRate = 0.04;
        targetVortex = 0.5;  targetBreathAmp = 2.5;
      } else if (demoVortex) {
        targetRadius = 32;   targetSpeed = 0.9;   targetBright = 1.0;  targetSize = 0.65;
        targetLineAmount = 1.0; targetElectronRate = 0.04;
        targetVortex = 4.5;  targetBreathAmp = 2.0;
      } else if (demoPulse) {
        targetRadius = 28;   targetSpeed = 0.7;   targetBright = 0.95; targetSize = 0.55;
        targetLineAmount = 0.9; targetElectronRate = 0.03;
        targetVortex = 2.0;  targetBreathAmp = 3.0;
      } else {
        // Collapse
        targetRadius = 10;   targetSpeed = 0.5;   targetBright = 0.85; targetSize = 0.5;
        targetLineAmount = 0.7; targetElectronRate = 0.015;
        targetVortex = 1.0;  targetBreathAmp = 0.5;
      }
    } else {
      switch (state) {
        case "idle":
          targetRadius = 28;  targetSpeed = 0.2;  targetBright = 0.42; targetSize = 0.32;
          targetLineAmount = 0.12; targetElectronRate = 0;
          targetVortex = 0;   targetBreathAmp = 0;
          break;

        case "listening":
          targetRadius = 22;  targetSpeed = 0.28; targetBright = 0.50; targetSize = 0.35;
          targetLineAmount = 0.32; targetElectronRate = 0;
          targetVortex = 0;   targetBreathAmp = 0;
          break;

        case "thinking":
          targetRadius = 18;  targetSpeed = 0.38; targetBright = 0.48; targetSize = 0.32;
          targetLineAmount = 0.45; targetElectronRate = 0.012;
          targetVortex = 0;   targetBreathAmp = 0;
          break;

        case "executing":
          targetRadius = 20;  targetSpeed = 0.58; targetBright = 0.72; targetSize = 0.42;
          targetLineAmount = 0.80; targetElectronRate = 0.028;
          targetVortex = 0.38; targetBreathAmp = 0.28;
          break;

        case "speaking":
          targetRadius = 20;  targetSpeed = 0.28; targetBright = 0.62; targetSize = 0.32;
          targetLineAmount = 0.65; targetElectronRate = 0.01;
          targetVortex = 0.45; targetBreathAmp = 0.45;
          break;
      }
    }

    // ── Lerp base params ────────────────────────────────────────────────────
    const L = demoActive ? 0.06 : 0.022;
    currentRadius += (targetRadius - currentRadius) * L;
    currentSpeed  += (targetSpeed  - currentSpeed)  * L;
    currentBright += (targetBright - currentBright) * L;
    currentSize   += (targetSize   - currentSize)   * L;
    lineAmount    += (targetLineAmount - lineAmount) * L;
    electronSpawnRate += (targetElectronRate - electronSpawnRate) * L;
    vortexStrength    += (targetVortex   - vortexStrength) * (demoActive ? 0.08 : 0.025);
    breathAmp         += (targetBreathAmp - breathAmp)     * (demoActive ? 0.08 : 0.025);

    // ── 3D Face Morph Progress ──
    const targetMorph = faceMorphActive && faceReady ? 1.0 : 0.0;
    if (targetMorph && !assemblyWasActive) {
      assemblyStarted = t;
      assemblyFrom.set(pos);
      disassemblyStarted = -1;
      shockwave = 0.9;
      transitionEnergy = 1.0;
    }
    if (!targetMorph && assemblyWasActive) {
      disassemblyStarted = t;
      disassemblyFrom.set(pos);
      assemblyStarted = -1;
      shockwave = 1.0;
      transitionEnergy = 1.0;
    }
    assemblyWasActive = targetMorph > 0;
    const assemblyAge = assemblyStarted < 0 ? 4 : t - assemblyStarted;
    const disassemblyAge = disassemblyStarted < 0 ? 4 : t - disassemblyStarted;
    const isDisassembling = !targetMorph && disassemblyStarted >= 0 && disassemblyAge < 3.1;

    if (targetMorph) {
      const u = Math.min(1, assemblyAge / 3.2);
      faceMorphProgress = u * u * (3 - 2 * u);
    } else if (isDisassembling) {
      const u = Math.max(0, 1.0 - disassemblyAge / 3.0);
      faceMorphProgress = u * u * (3 - 2 * u);
    } else {
      faceMorphProgress = 0;
    }
    if (faceMorphProgress > 0.1 || isDisassembling) {
      targetLineAmount = Math.max(targetLineAmount, 0.45 * Math.max(faceMorphProgress, isDisassembling ? 0.35 : 0));
    }

    // ── Transition tumble & Face Orientation ─────────────────────────────────
    if (state !== lastState) { transitionEnergy = 1.0; lastState = state; }
    transitionEnergy *= 0.985;
    if (transitionEnergy > 0.05) {
      spinX += transitionEnergy * 0.010 * Math.sin(t * 1.7);
      spinY += transitionEnergy * (state === "speaking" ? 0.005 : 0.015);
      spinZ += transitionEnergy * 0.006 * Math.cos(t * 1.3);
    }
    if (demoActive) {
      spinY += 0.008 * (demoVortex ? 3.0 : 1.0);
      spinX += Math.sin(t * 0.7) * 0.003;
    }

    // Alinhamento frontal do rosto com suave respiração e olhar tridimensional
    const orientationMorph = faceMorphProgress;
    if (orientationMorph > 0.05) {
      const gazeY = Math.sin(t * 0.45) * 0.10; // suave giro horizontal da cabeça do ULTRON
      const gazeX = Math.sin(t * 0.3) * 0.05;  // sutil inclinação vertical
      spinX += (gazeX - spinX) * 0.05 * orientationMorph;
      spinY += (gazeY - spinY) * 0.05 * orientationMorph;
      spinZ += (0 - spinZ) * 0.06 * orientationMorph;
    }

    // ── Audio ────────────────────────────────────────────────────────────────
    bass = 0; mid = 0; treble = 0; voiceRms = 0;
    if (analyser) {
      analyser.getByteFrequencyData(freqData);
      analyser.getByteTimeDomainData(timeData);
      let bS = 0, mS = 0, tS = 0;
      for (let i = 0; i < 8;  i++) bS += freqData[i];
      for (let i = 8; i < 24; i++) mS += freqData[i];
      for (let i = 24;i < 48; i++) tS += freqData[i];
      bass   = bS / (8  * 255);
      mid    = mS / (16 * 255);
      treble = tS / (24 * 255);

      // RMS instantâneo sem suavização da forma de onda real: zera na hora nas pausas entre palavras
      let sumSq = 0;
      for (let i = 0; i < timeData.length; i++) {
        const s = (timeData[i] - 128) / 128;
        sumSq += s * s;
      }
      voiceRms = Math.sqrt(sumSq / Math.max(1, timeData.length));
    }

    // ── Shockwave — bass spike detection ────────────────────────────────────
    const bassJump = Math.max(0, bass - prevBass - 0.04) * 5.0;
    shockwave = Math.max(shockwave * 0.82, bassJump);
    prevBass = bass;

    // ── Demo forced bursts ────────────────────────────────────────────────────
    if (demoActive) {
      if (t >= demoBurstNextAt) {
        const intensity = demoBigBang ? 0.9 : demoVortex ? 0.6 : demoPulse ? 0.75 : 0.4;
        shockwave = Math.max(shockwave, intensity);
        // During Big Bang: shoot ALL electrons out immediately
        if (demoBigBang && demoElapsed < 0.05) {
          shockwave = 1.0;
        }
        const interval = demoBigBang ? 0.5 : demoVortex ? 0.7 : demoPulse ? 0.9 : 1.5;
        demoBurstNextAt = t + interval + Math.random() * 0.3;
      }
    } else {
      // ── Periodic burst every ~1.6 s during speaking ──────────────────────
      if (state === "speaking") {
        burstCooldown -= dt;
        if (burstCooldown <= 0) {
          shockwave = Math.max(shockwave, 0.12);
          burstCooldown = 1.6 + Math.random() * 0.6;
        }
      } else {
        burstCooldown = 1.5;
      }
    }

    // ── Cloud drift ──────────────────────────────────────────────────────────
    let zTarget = Math.sin(t * 0.12) * 8;
    if (state === "thinking") zTarget = Math.sin(t * 0.3) * 15 + Math.sin(t * 0.9) * 6;
    else if (state === "speaking") zTarget = Math.sin(t * 0.18) * 4 - bass * 4;
    else if (demoActive) zTarget = Math.sin(t * 0.4) * 12;
    cloudZVel += (zTarget - cloudZ) * 0.008;
    cloudZVel *= 0.94;
    cloudZ += cloudZVel;

    points.rotation.x  = spinX; points.rotation.y  = spinY; points.rotation.z  = spinZ;
    points.position.z  = cloudZ;
    lines.rotation.x   = spinX; lines.rotation.y   = spinY; lines.rotation.z   = spinZ;
    lines.position.z   = cloudZ;

    // ── Update particles ─────────────────────────────────────────────────────
    const p  = geo.getAttribute("position") as THREE.BufferAttribute;
    const a  = p.array as Float32Array;
    const hasActiveVoiceAudio = analyser !== null && (bass > 0.03 || mid > 0.03 || treble > 0.03);
    const speaking = (state === "speaking" || hasActiveVoiceAudio) && !demoActive;
    const gesturePose = headGesture.update(t, !!targetMorph && assemblyAge > 3.2 && !reducedMotion);
    const ambientPose = headMotion(t, !!targetMorph && assemblyAge > 4 && !reducedMotion);
    const headYaw = ambientPose.yaw * (1 - gesturePose.weight) + gesturePose.yaw;
    const headTilt = ambientPose.tilt * (1 - gesturePose.weight) + gesturePose.tilt;
    const headPitch = gesturePose.pitch;
    const headPose = makeHeadTransform(headYaw, headTilt, headPitch);
    lastHeadPose = headPose;
    const faceVisible = faceMorphProgress > .002 || isDisassembling;
    const rawSpeech = speechAura(speaking, bass, mid, t, analyser !== null, treble);
    speechEnvelope += (rawSpeech - speechEnvelope) * (1 - Math.exp(-dt * (rawSpeech > speechEnvelope ? 22 : 8)));

    // Envelope vocal real sincronizado à forma de onda (sem teto travado em 1.0 e zerando nas pausas)
    let rawVoice = 0;
    if (analyser !== null) {
      if (!demoActive && voiceRms > 0.016) {
        const gated = (voiceRms - 0.016) / 0.165;
        rawVoice = Math.tanh(gated * 1.15);
      }
    } else if (speaking) {
      // Fallback orgânico com pausas naturais apenas quando não há AnalyserNode conectado
      const cycle = t % 5.6;
      const phraseGate = (cycle > 0.15 && cycle < 2.25) || (cycle > 2.75 && cycle < 4.95) ? 1 : 0;
      const syl = Math.max(0, Math.sin(t * 7.8) * 0.55 + Math.sin(t * 13.1 + 0.6) * 0.45);
      rawVoice = phraseGate * Math.min(1, Math.pow(syl, 1.25) * 0.95);
    }

    const voiceRate = rawVoice > voiceLevel ? 24 : 14;
    voiceLevel += (rawVoice - voiceLevel) * (1 - Math.exp(-dt * voiceRate));
    if (voiceLevel < 0.003) voiceLevel = 0;

    const avgRate = voiceLevel > 0.02 ? 3.2 : 10.0;
    voiceSlowAvg += (voiceLevel - voiceSlowAvg) * (1 - Math.exp(-dt * avgRate));

    const voiceDeltaUp = Math.max(0, voiceLevel - prevVoiceLevel);
    prevVoiceLevel = voiceLevel;

    // Pulso de sílaba real: sobe a cada ataque vocal e retrai entre sílabas e nas pausas
    const syllableAccent = Math.max(0, voiceLevel - voiceSlowAvg * 0.68);
    const kickTarget = voiceLevel > 0.03
      ? Math.min(1, syllableAccent * 1.75 + voiceDeltaUp * 4.8 + voiceLevel * 0.24)
      : 0;
    const kickRate = kickTarget > speechKick ? 26 : 11;
    speechKick += (kickTarget - speechKick) * (1 - Math.exp(-dt * kickRate));
    if (speechKick < 0.003) speechKick = 0;

    const speechPower = voiceLevel;

    // Dispara ondas gravitacionais lentas e suaves APENAS quando há voz ativa de verdade (para nas pausas)
    const elapsedShock = t - lastVoiceShockAt;
    const isRealVoiceActive = voiceLevel > 0.10;
    const shouldSpawnShock =
      !reducedMotion &&
      faceVisible &&
      isRealVoiceActive &&
      ((voiceDeltaUp > 0.020 && elapsedShock > 0.40) || (voiceLevel > 0.24 && elapsedShock > 0.62));

    if (shouldSpawnShock) {
      lastVoiceShockAt = t;
      if (voiceShockwaves.length >= 4) voiceShockwaves.shift();
      voiceShockwaves.push({
        r: 0.75,
        speed: 4.2 + voiceLevel * 2.1,
        amp: Math.min(0.95, 0.42 + voiceLevel * 0.48 + speechKick * 0.18),
      });
    }
    const shockDecay = voiceLevel > 0.06 ? 1.65 : 4.4;
    for (let k = voiceShockwaves.length - 1; k >= 0; k--) {
      const sw = voiceShockwaves[k];
      sw.r += sw.speed * (voiceLevel > 0.06 ? 1.0 : 0.45) * dt;
      sw.amp *= Math.exp(-dt * shockDecay);
      if (sw.r > 6.7 || sw.amp < 0.02) {
        voiceShockwaves.splice(k, 1);
      }
    }
    for (let k = 0; k < 4; k++) {
      const sw = voiceShockwaves[k];
      shockRadiiTuple[k] = sw ? sw.r : 0;
      shockAmpsTuple[k] = sw ? sw.amp : 0;
    }
    transformHeadPoint(0, 5.2, 2, headPose, auraAnchor, 0);

    const baseNormal = Math.min(normalCount, qualityProfile.normalParticles);
    const maxFaceCap = Math.min(N, qualityProfile.maxFaceParticles);
    const faceCount = Math.max(baseNormal, Math.round(maxFaceCap * Math.min(1, window.innerWidth / 1536)));
    const activeMultiplier = isDisassembling ? Math.max(0, 1.0 - Math.max(0, disassemblyAge - 2.55) / .5) : Math.min(1, faceMorphProgress * 3);
    const activeCount = faceVisible ? Math.round(baseNormal + (faceCount - baseNormal) * activeMultiplier) : baseNormal;

    const gpuFaceActive = Boolean(
      targetMorph &&
      assemblyAge >= 3.35 &&
      faceMorphProgress >= 0.999 &&
      !isDisassembling &&
      !planetMorphActive &&
      !demoActive &&
      gpuFaceLayer.isReady()
    );
    wasGpuFaceActive = gpuFaceActive;

    if (gpuFaceActive) {
      geo.setDrawRange(0, 0);
    } else {
      geo.setDrawRange(0, activeCount);

      // Constantes pré-computadas fora do loop para economizar milhões de ciclos de CPU por segundo
      const t005 = t * 0.05;
      const t006 = t * 0.06;
      const t0055 = t * 0.055;
      const t002 = t * 0.02;
      const t0025 = t * 0.025;
      const t0022 = t * 0.022;
      const spdNoise1 = 0.001 * currentSpeed;
      const spdNoise2 = 0.0008 * currentSpeed;
      const morphTotal = Math.max(faceMorphProgress, planetMorphProgress);
      const sphereWeight = Math.max(0, 1.0 - morphTotal);
      const needSphereForces = sphereWeight > 0.001;
      const needAudioDist = bass > 0.05 || mid > 0.1 || speaking || demoActive;

      for (let i = 0; i < activeCount; i++) {
        const i3 = i * 3;
        const x = a[i3], y = a[i3 + 1], z = a[i3 + 2];
        const px = phase[i];

        // A kinematic assembly prevents competing springs, overshoot and distortion.
        if(planetMorphActive && currentPlanetData){
          const j=(i%normalCount)*3,targets=currentPlanetData.targetPositions;
          const cy=Math.cos(planetSpinAngle),sy=Math.sin(planetSpinAngle),ct=Math.cos(currentPlanetData.axialTilt),st=Math.sin(currentPlanetData.axialTilt);
          const rx=targets[j]*cy-targets[j+2]*sy,rz=targets[j]*sy+targets[j+2]*cy;
          writeCelestialAssembly(a,i3,celestialFrom,t-celestialAssemblyStarted,i,rx*ct-targets[j+1]*st,rx*st+targets[j+1]*ct,rz,reducedMotion);
          vel[i3]=vel[i3+1]=vel[i3+2]=0;
          const blend=1-Math.exp(-dt*3);
          for(let k=0;k<3;k++)colors[i3+k]+=(currentPlanetData.targetColors[j+k]-colors[i3+k])*blend;
          continue;
        }

        const dist = (needSphereForces || needAudioDist) ? (Math.sqrt(x * x + y * y + z * z) || 0.01) : 1.0;

        // ── Noise forces (pula trigonometria pesada quando o busto já está montado) ──
        if (needSphereForces) {
          vel[i3]     += Math.sin(t005 + px)             * spdNoise1;
          vel[i3 + 1] += Math.cos(t006 + px * 1.3)       * spdNoise1;
          vel[i3 + 2] += Math.sin(t0055 + px * 0.7)      * spdNoise1;
          vel[i3]     += Math.sin(t002  + px * 2.1 + y * 0.1) * spdNoise2;
          vel[i3 + 1] += Math.cos(t0025 + px * 1.7 + z * 0.1) * spdNoise2;
          vel[i3 + 2] += Math.sin(t0022 + px * 0.9 + x * 0.1) * spdNoise2;
        }

        // ── Radial containment (esfera padrão do orbe) ──
        if (needSphereForces) {
        const radiusTarget = (speaking || demoActive)
          ? currentRadius * (1.0 + Math.sin(t * 3.5 + px * 0.2) * 0.10 * breathAmp)
          : currentRadius;

        const excess = Math.max(0, dist - radiusTarget);
        const pullBase = demoCollapse
          ? excess * 0.015 + 0.002
          : (speaking
              ? excess * 0.006 + (excess * excess) * 0.0008 + 0.0005
              : excess * 0.002 + 0.0003);

        vel[i3]     -= (x / dist) * pullBase * sphereWeight;
        vel[i3 + 1] -= (y / dist) * pullBase * sphereWeight;
        vel[i3 + 2] -= (z / dist) * pullBase * sphereWeight;

        // Limite suave para que partículas nunca escapem da viewport em fala intensa
        if (speaking && dist > 26.0) {
          const over = dist - 26.0;
          const brake = Math.max(0.70, 1.0 - over * 0.04);
          vel[i3]     *= brake;
          vel[i3 + 1] *= brake;
          vel[i3 + 2] *= brake;
        }

        // ── ULTRON Quantum Toroidal Core (Diferenciação proprietária do núcleo em repouso) ──
        if (morphTotal < 0.01 && !speaking && !demoActive) {
          const coreHorizon = 3.8;
          if (dist < coreHorizon) {
            const repel = (1.0 - dist / coreHorizon) * 0.0022;
            vel[i3]     += (x / dist) * repel;
            vel[i3 + 1] += (y / dist) * repel;
            vel[i3 + 2] += (z / dist) * repel;
          }
          if (dist < 11.5) {
            const xzLen = Math.sqrt(x * x + z * z) || 0.01;
            const swirl = (1.0 - dist / 11.5) * 0.00075;
            vel[i3]     += (-z / xzLen) * swirl;
            vel[i3 + 2] += ( x / xzLen) * swirl;
            vel[i3 + 1] += Math.sin(t * 1.5 + px * 2.0) * swirl * 0.35;
          }
        }
      }

      // ── Projeção Tridimensional do Rosto Cibernético (Constelação Âmbar) ──
      if (faceMorphProgress > 0.001) {
        const lx=faceTargetPos[i3],ly=faceTargetPos[i3+1],lz=faceTargetPos[i3+2];
        const ripple=mouthDistortion(lx,ly,lz,t,speaking?speechPower:0,reducedMotion);
        // Distort the local mouth patch first so it follows the head when turning.
        transformHeadPoint(lx+ripple*lx*.045,ly+ripple*.26,lz+ripple,headPose,headTargets,i3);
        let fx = headTargets[i3];
        let fy = headTargets[i3 + 1];
        let fz = headTargets[i3 + 2];

        // Movimento de flutuação e levitação quântica para as partículas da aura / halo ao redor do corpo
        const hw = haloWeights[i];
        if (hw > 0.005) {
          const hm = haloParticleMotion(fx, fy, fz, t, hw, px, speechPower);
          fx += hm.dx;
          fy += hm.dy;
          fz += hm.dz;
        } else if (persona !== 'jinx') {
          // Jinx keeps her structural strands fixed; head gestures and mouth
          // speech deformation were already applied coherently above.
          fx += Math.sin(t * 1.5 + px) * 0.012;
          fy += Math.cos(t * 1.2 + px) * 0.012;
          fz += Math.sin(t * 1.8 + px) * 0.025;
        }

        const facePull = 0.075 * faceMorphProgress;
        vel[i3]     += (fx - x) * facePull;
        vel[i3 + 1] += (fy - y) * facePull;
        vel[i3 + 2] += (fz - z) * facePull;

        const faceDamp = 1.0 - (0.18 * faceMorphProgress);
        vel[i3]     *= faceDamp;
        vel[i3 + 1] *= faceDamp;
        vel[i3 + 2] *= faceDamp;
      }

      // ── Projeção Tridimensional de Corpos Celestes (Planetas 3D com Rotação Tilted) ──
      if (planetMorphProgress > 0.001 && currentPlanetData) {
        const planetIndex = (i % normalCount) * 3;
        const tx = currentPlanetData.targetPositions[planetIndex];
        const ty = currentPlanetData.targetPositions[planetIndex + 1];
        const tz = currentPlanetData.targetPositions[planetIndex + 2];

        // 1. Rotação ao redor do eixo Y do planeta
        const cosY = Math.cos(planetSpinAngle);
        const sinY = Math.sin(planetSpinAngle);
        const rx = tx * cosY - tz * sinY;
        const ry = ty;
        const rz = tx * sinY + tz * cosY;

        // 2. Inclinação axial (axial tilt) no plano Z
        const tilt = currentPlanetData.axialTilt;
        const cosT = Math.cos(tilt);
        const sinT = Math.sin(tilt);
        const px_planet = rx * cosT - ry * sinT;
        const py_planet = rx * sinT + ry * cosT;
        const pz_planet = rz;

        const planetPull = 0.088 * planetMorphProgress;
        vel[i3]     += (px_planet - x) * planetPull;
        vel[i3 + 1] += (py_planet - y) * planetPull;
        vel[i3 + 2] += (pz_planet - z) * planetPull;

        const planetDamp = 1.0 - (0.22 * planetMorphProgress);
        vel[i3]     *= planetDamp;
        vel[i3 + 1] *= planetDamp;
        vel[i3 + 2] *= planetDamp;
      }

      // ── Interpolação cromática das partículas por vértice ──
      if (planetMorphProgress > 0.001 && currentPlanetData) {
        const planetIndex = (i % normalCount) * 3;
        const pr = currentPlanetData.targetColors[planetIndex];
        const pg = currentPlanetData.targetColors[planetIndex + 1];
        const pb = currentPlanetData.targetColors[planetIndex + 2];
        const cLerp = 0.075 * planetMorphProgress;
        colors[i3]     += (pr - colors[i3]) * cLerp;
        colors[i3 + 1] += (pg - colors[i3 + 1]) * cLerp;
        colors[i3 + 2] += (pb - colors[i3 + 2]) * cLerp;
      } else if (faceVisible) {
        const gain = 1 - .65 * faceCenterGains[i] * (1 - auraMat.opacity);
        const hw = haloWeights[i];
        const twinkle = hw > 0.01 ? (1.0 + hw * 0.22 * Math.sin(t * 2.8 + px * 9.42)) : 1.0;
        colors[i3] += (faceColors[i3] * gain * twinkle - colors[i3]) * .12;
        colors[i3+1] += (faceColors[i3+1] * gain * twinkle - colors[i3+1]) * .12;
        colors[i3+2] += (faceColors[i3+2] * gain * twinkle - colors[i3+2]) * .12;
      } else {
        // Cor dourada âmbar puro do ULTRON
        colors[i3]     += (0.85 - colors[i3]) * 0.04;
        colors[i3 + 1] += ((persona==='jinx'?.10:.47) - colors[i3 + 1]) * 0.04;
        colors[i3 + 2] += ((persona==='jinx'?.58:.02) - colors[i3 + 2]) * 0.04;
      }

      const activeMorph = Math.max(faceMorphProgress, planetMorphProgress);

      // ── Bass push (atenuado durante face morph e word morph para não deformar letras ou feições) ──
      if (bass > 0.05) {
        const bf = (speaking || demoActive) ? bass * 0.016 : bass * 0.012;
        const bassAtt = 1.0 - (0.85 * activeMorph);
        vel[i3]     += (x / dist) * bf * bassAtt;
        vel[i3 + 1] += (y / dist) * bf * bassAtt;
        vel[i3 + 2] += (z / dist) * bf * bassAtt;
      }

      // ── Mid pulse ──
      if (mid > 0.1) {
        const pulse = Math.sin(t * 8 + px);
        const mf = (speaking || demoActive) ? mid * 0.015 : mid * 0.010;
        const midAtt = 1.0 - (0.85 * activeMorph);
        vel[i3]     += (x / dist) * mf * pulse * midAtt;
        vel[i3 + 1] += (y / dist) * mf * pulse * midAtt;
      }

      // ══ SPEAKING EXCLUSIVE EFFECTS ══════════════════════════════════════════
      if (speaking) {
        // 1. VORTEX (atenuado nos modos morph para estabilidade do rosto e das palavras)
        const vortexFactor = activeMorph > 0.1 ? 0.04 : 1.0;
        if (vortexStrength > 0.01) {
          const xzLen = Math.sqrt(x * x + z * z) || 0.01;
          vel[i3]     += (-z / xzLen) * vortexStrength * 0.0011 * vortexFactor;
          vel[i3 + 2] += ( x / xzLen) * vortexStrength * 0.0011 * vortexFactor;
          vel[i3 + 1] += Math.sin(px) * vortexStrength * 0.0003 * vortexFactor;
        }

        // 2. SHOCKWAVE
        if (shockwave > 0.005) {
          const shockFactor = activeMorph > 0.1 ? 0.05 : 1.0;
          vel[i3]     += (x / dist) * shockwave * 0.038 * shockFactor;
          vel[i3 + 1] += (y / dist) * shockwave * 0.018 * shockFactor;
          vel[i3 + 2] += (z / dist) * shockwave * 0.038 * shockFactor;
        }

        // 3. BREATHING
        if (breathAmp > 0.005) {
          const bp = Math.sin(t * 7.5 + px * 0.4) * breathAmp * 0.0011;
          vel[i3]     += (x / dist) * bp;
          vel[i3 + 1] += (y / dist) * bp;
          vel[i3 + 2] += (z / dist) * bp;
        }

        // 4. TREBLE flutter
        if (treble > 0.08) {
          const jitter = (Math.random() - 0.5) * treble * 0.03;
          vel[i3]     += jitter;
          vel[i3 + 1] += jitter * 0.5;
          vel[i3 + 2] += jitter;
        }
      }

      // ══ DEMO EXCLUSIVE EFFECTS ═══════════════════════════════════════════════
      if (demoActive) {
        // 1. HYPERVORTEX — massive swirl around Y axis
        if (vortexStrength > 0.01) {
          const xzLen = Math.sqrt(x * x + z * z) || 0.01;
          vel[i3]     += (-z / xzLen) * vortexStrength * 0.004;
          vel[i3 + 2] += ( x / xzLen) * vortexStrength * 0.004;
          // Also spiral around Z axis during vortex phase
          if (demoVortex) {
            const xyLen = Math.sqrt(x * x + y * y) || 0.01;
            vel[i3]     += (-y / xyLen) * vortexStrength * 0.0015;
            vel[i3 + 1] += ( x / xyLen) * vortexStrength * 0.0015;
          }
          vel[i3 + 1] += Math.sin(px * 2.3 + t) * vortexStrength * 0.001;
        }

        // 2. SHOCKWAVE blast (stronger than speaking)
        if (shockwave > 0.005) {
          vel[i3]     += (x / dist) * shockwave * 0.18;
          vel[i3 + 1] += (y / dist) * shockwave * 0.18;
          vel[i3 + 2] += (z / dist) * shockwave * 0.18;
        }

        // 3. BREATHING — big sinusoidal surge
        if (breathAmp > 0.005) {
          const bp = Math.sin(t * 9.0 + px * 0.5) * breathAmp * 0.0035;
          vel[i3]     += (x / dist) * bp;
          vel[i3 + 1] += (y / dist) * bp;
          vel[i3 + 2] += (z / dist) * bp;
        }

        // 4. PULSE RINGS — during pulse phase, extra radial waves
        if (demoPulse) {
          const ringFreq = 5.0;
          const ring = Math.sin(dist * ringFreq - t * 12.0 + px) * 0.003;
          vel[i3]     += (x / dist) * ring;
          vel[i3 + 1] += (y / dist) * ring;
          vel[i3 + 2] += (z / dist) * ring;
        }

        // 5. SCATTER CHAOS — random turbulence during Big Bang
        if (demoBigBang) {
          const chaos = (Math.random() - 0.5) * 0.04;
          vel[i3]     += chaos;
          vel[i3 + 1] += chaos * 0.7;
          vel[i3 + 2] += chaos;
        }
      }

      // ── Damping + integrate ──
      const damp = demoActive ? 0.988 : 0.992;
      vel[i3]     *= damp;
      vel[i3 + 1] *= damp;
      vel[i3 + 2] *= damp;
      a[i3]     += vel[i3];
      a[i3 + 1] += vel[i3 + 1];
      a[i3 + 2] += vel[i3 + 2];
      if (targetMorph && assemblyAge < 3.3) {
        const seed = (i * .618033988749895) % 1;
        const arrive = assemblyProgress(assemblyAge, seed);
        const arc = Math.sin(Math.PI*arrive) * (1-arrive);
        const angle = seed*Math.PI*2 + arrive*3.5;
        a[i3] = assemblyFrom[i3]*(1-arrive) + faceTargetPos[i3]*arrive + Math.cos(angle)*arc*11;
        a[i3+1] = assemblyFrom[i3+1]*(1-arrive) + faceTargetPos[i3+1]*arrive + Math.sin(angle)*arc*6;
        a[i3+2] = assemblyFrom[i3+2]*(1-arrive) + faceTargetPos[i3+2]*arrive + arc*10;
        vel[i3] = vel[i3+1] = vel[i3+2] = 0;
      } else if (isDisassembling && disassemblyAge < 3.1) {
        writeOrbReturn(a, i3, disassemblyFrom, disassemblyAge, i, currentRadius);
        vel[i3] = vel[i3+1] = vel[i3+2] = 0;
      }
    }
      posAttr.clearUpdateRanges();
      posAttr.addUpdateRange(0, activeCount * 3);
      posAttr.needsUpdate = true;
      colorAttr.clearUpdateRanges();
      colorAttr.addUpdateRange(0, activeCount * 3);
      colorAttr.needsUpdate = true;
    }

    // ── Connection lines (puladas quando ocultas no Modo Rosto assentado) ─────
    const linesVisibleInFace = faceMorphProgress < 0.95;
    const shouldRebuildLines = !gpuFaceActive && linesVisibleInFace && (
      !isIdleSimple
        ? (qualityProfile.tier === "lite" ? (frameTick & 1) === 0 : true)
        : ((frameTick & 1) === 0 || faceVisible)
    );
    if (!gpuFaceActive && linesVisibleInFace && lineAmount > 0.01 && shouldRebuildLines) {
      const lp = lineGeo.getAttribute("position") as THREE.BufferAttribute;
      const lc = lineGeo.getAttribute("color") as THREE.BufferAttribute;
      const la = lp.array as Float32Array;
      const lca = lc.array as Float32Array;
      let lineCount = 0;
      
      // Em modo face morph, a distância de conexão gera a malha geométrica de constelação (Plexus)
      const morphFactor = faceMorphProgress;
      const baseDist = faceMorphProgress > 0.05 ? (lineDistance * (1.0 - faceMorphProgress) + 2.45 * faceMorphProgress) : lineDistance;
      const maxDist   = baseDist * (1 + bass * ((speaking || demoActive) ? 0.8 : 0.5));
      const maxDistSq = maxDist * maxDist;
      
      const step      = morphFactor > 0.05 ? Math.max(1, Math.floor(activeCount / 750)) : Math.max(1, Math.floor(activeCount / 600));

      const maxConnPerNode = faceMorphProgress > 0.05 ? 3 : 8;
      const maxLinesAllowed = Math.min(MAX_LINES, qualityProfile.maxLines);
      nodeConn.fill(0, 0, activeCount);

      for (let i = 0; i < activeCount && lineCount < maxLinesAllowed; i += step) {
        if (nodeConn[i] >= maxConnPerNode) continue;
        const i3 = i * 3;
        const x1 = a[i3], y1 = a[i3 + 1], z1 = a[i3 + 2];
        const dist1Sq = x1 * x1 + y1 * y1 + z1 * z1;
        for (let j = i + step; j < activeCount && lineCount < maxLinesAllowed; j += step) {
          if (nodeConn[j] >= maxConnPerNode) continue;
          const j3 = j * 3;
          const x2 = a[j3], y2 = a[j3 + 1], z2 = a[j3 + 2];
          // Evita nó pontual no centro absoluto em repouso (preserva horizonte toroidal de filamentos entrelaçados)
          if (morphFactor < 0.01 && !speaking && dist1Sq < 7.0 && (x2 * x2 + y2 * y2 + z2 * z2) < 7.0) continue;
          const dx = x2 - x1, dy = y2 - y1, dz = z2 - z1;
          if (dx * dx + dy * dy + dz * dz < maxDistSq) {
            const idx = lineCount * 6;
            la[idx]     = x1;       la[idx + 1] = y1;       la[idx + 2] = z1;
            la[idx + 3] = x2;       la[idx + 4] = y2;       la[idx + 5] = z2;
            lca[idx]     = colors[i3];     lca[idx + 1] = colors[i3 + 1]; lca[idx + 2] = colors[i3 + 2];
            lca[idx + 3] = colors[j3];     lca[idx + 4] = colors[j3 + 1]; lca[idx + 5] = colors[j3 + 2];
            lineCount++;
            nodeConn[i]++;
            nodeConn[j]++;
            if (nodeConn[i] >= maxConnPerNode) break;
          }
        }
      }
      lineGeo.setDrawRange(0, lineCount * 2);
      lp.clearUpdateRanges();
      lp.addUpdateRange(0, lineCount * 6);
      lp.needsUpdate = true;
      lc.clearUpdateRanges();
      lc.addUpdateRange(0, lineCount * 6);
      lc.needsUpdate = true;
      lineMat.opacity = (lineAmount * 0.11 * (1.0 - morphFactor * 0.20)) + shockwave * 0.12;
      if (planetMorphProgress > 0.05) {
        lineMat.opacity *= Math.max(0, 1.0 - planetMorphProgress * 0.98);
      }

      activeConnectionCount = Math.min(lineCount, 500);
      for (let c = 0; c < activeConnectionCount; c++) {
        const ci = c * 6;
        const cp = connectionPool[c];
        cp.x1 = la[ci];     cp.y1 = la[ci + 1]; cp.z1 = la[ci + 2];
        cp.x2 = la[ci + 3]; cp.y2 = la[ci + 4]; cp.z2 = la[ci + 5];
      }
    } else if (gpuFaceActive || !linesVisibleInFace || lineAmount <= 0.01) {
      lineGeo.setDrawRange(0, 0);
      activeConnectionCount = 0;
    }

    // ── Electrons ─────────────────────────────────────────────────────────────
    const maxElec   = demoActive ? 25 : speaking ? 10 : 3;
    const spawnGap  = demoActive ? 0.06 : speaking ? 0.18 : 1.0;
    const eSpeed    = demoActive
      ? 0.014 + Math.random() * 0.012
      : speaking
        ? 0.009 + Math.random() * 0.009
        : 0.003 + Math.random() * 0.003;

    if (activeConnectionCount > 0 && electronSpawnRate > 0.005) {
      if (activeElectrons.length < maxElec && (t - lastElectronSpawn) > spawnGap) {
        const conn = connectionPool[Math.floor(Math.random() * activeConnectionCount)];
        activeElectrons.push({
          sx: conn.x1, sy: conn.y1, sz: conn.z1,
          ex: conn.x2, ey: conn.y2, ez: conn.z2,
          t: 0,
          speed: eSpeed,
        });
        lastElectronSpawn = t;
      }
    }

    const ep = electronGeo.getAttribute("position") as THREE.BufferAttribute;
    const ea = ep.array as Float32Array;
    let aliveCount = 0;

    for (let e = activeElectrons.length - 1; e >= 0; e--) {
      const el = activeElectrons[e];
      el.t += el.speed;
      if (el.t >= 1) { activeElectrons.splice(e, 1); continue; }
      const ei = aliveCount * 3;
      ea[ei]     = el.sx + (el.ex - el.sx) * el.t;
      ea[ei + 1] = el.sy + (el.ey - el.sy) * el.t;
      ea[ei + 2] = el.sz + (el.ez - el.sz) * el.t;
      aliveCount++;
    }

    electronGeo.setDrawRange(0, aliveCount);
    if (aliveCount > 0 || prevAliveElectrons > 0) {
      ep.needsUpdate = true;
    }
    prevAliveElectrons = aliveCount;

    electronPoints.rotation.x = spinX; electronPoints.rotation.y = spinY; electronPoints.rotation.z = spinZ;
    electronPoints.position.z = cloudZ;
    electronMat.size    = demoActive ? 1.4 + shockwave * 1.2 : 0.8;
    electronMat.opacity = demoActive ? 1.0 : speaking ? 1.0 + shockwave * 0.5 : 1.0;

    // ── Material update ───────────────────────────────────────────────────────
    if (demoActive) {
      // RAINBOW colour — hue cycles rapidly through the spectrum
      const hue = ((t - demoStartTime) * 0.2) % 1.0;  // full cycle every ~5s
      _rainbowCol.setHSL(hue, 1.0, 0.6);

      // On big shockwaves: flash white
      if (shockwave > 0.4) {
        _rainbowCol.lerp(COL_FLASH, Math.min(1, (shockwave - 0.4) * 2.0));
      }

      mat.opacity = Math.min(1.4, currentBright + shockwave * 0.3);
      mat.size    = currentSize + shockwave * 0.5;
      mat.color.lerp(_rainbowCol, 0.12);
      lineMat.color.lerp(_rainbowCol, 0.12);
      lineMat.opacity = lineAmount * 0.18 + shockwave * 0.25;
      // Electrons also match rainbow
      electronMat.color.lerp(_rainbowCol, 0.15);

    } else if (state === "executing") {
      // ══ EXECUTING EXCLUSIVE: DOURADO PURO RADIANTE E IMPONENTE ══
      const pulse = 0.5 + 0.5 * Math.sin(t * 6.0);
      _tmpColor.lerpColors(COL_EXEC_1, COL_EXEC_2, pulse);

      mat.color.lerp(_tmpColor, 0.25);
      mat.opacity = Math.min(0.72, currentBright + 0.10 * Math.sin(t * 6.0));
      mat.size    = currentSize * (1.08 + 0.10 * Math.abs(Math.sin(t * 5.0)));

      lineMat.color.lerp(COL_EXEC_LINE, 0.30);
      lineMat.opacity = Math.min(0.55, lineAmount * 0.42 + 0.14);

      electronMat.color.lerp(COL_EXEC_ELEC, 0.30);
      electronMat.size = 1.15 + 0.20 * Math.abs(Math.cos(t * 10.0));
      electronMat.opacity = 0.85;

    } else if (faceMorphProgress > 0.08) {
      // ── MODO ROSTO ESTELAR (Âmbar Ouro Radiante da Referência) ──
      const morphFactor = faceMorphProgress;
      _tmpColor.lerpColors(COL_BASE, COL_EXEC_1, morphFactor * 0.85);

      mat.color.lerp(_tmpColor, 0.22);
      mat.opacity = Math.min(0.85, currentBright + 0.15 * morphFactor + (speaking ? bass * 0.15 : 0));
      mat.size    = currentSize * (1.05 + 0.10 * morphFactor);

      lineMat.color.lerp(COL_EXEC_LINE, 0.22);
      lineMat.opacity = Math.min(0.48, lineAmount * 0.35 + 0.12 * morphFactor);

      electronMat.color.lerp(COL_EXEC_ELEC, 0.25);
      electronMat.size = 1.05;
      electronMat.opacity = 0.85;

    } else if (planetMorphProgress > 0.08) {
      // ══ MODO PLANETÁRIO / CELESTIAL (Cores reais por vértice em alta fidelidade) ══
      mat.color.lerp(COL_WHITE, 0.22);
      mat.opacity = Math.min(0.92, currentBright + 0.22 * planetMorphProgress + (speaking ? bass * 0.12 : 0));
      mat.size    = currentSize * (1.10 + 0.12 * planetMorphProgress);

      // Desativa conexões de linha e elétrons para manter a geometria planetária limpa e visível
      lineMat.opacity = Math.max(0, lineMat.opacity * 0.85 - 0.05);
      electronMat.opacity = Math.max(0, electronMat.opacity * 0.85 - 0.05);

    } else if (speaking) {
      mat.opacity = Math.min(1.25, currentBright + bass * 0.18 + shockwave * 0.25);
      mat.size    = currentSize;

      const pulseIntensity = (bass * 0.7 + mid * 0.2 + shockwave * 0.5);
      const wave = 0.5 + 0.5 * Math.sin(t * 12.0 + bass * 8.0);
      _tmpColor.lerpColors(COL_SPEAK, COL_BRIGHT, Math.min(1, pulseIntensity * wave));

      if (shockwave > 0.18) {
        _tmpColor.lerp(COL_FLASH, (shockwave - 0.18) * 3.0);
      }
      mat.color.lerp(_tmpColor, 0.16);
      lineMat.color.lerp(_tmpColor, 0.16);
      electronMat.color.set(0xfff3cc);

    } else {
      mat.opacity = Math.min(0.70, currentBright + bass * 0.08);
      mat.size    = currentSize   + bass * 0.05;

      if (state === "thinking") {
        // ══ RACIOCÍNIO SÓBRIO: Âmbar escuro focado e suave, sem ofuscamento ou luz excessiva ══
        const thinkWave = 0.5 + 0.5 * Math.sin(t * 3.5);
        _tmpColor.lerpColors(COL_THINK, COL_BASE, thinkWave * 0.3);
        mat.color.lerp(_tmpColor, 0.15);
        lineMat.color.lerp(COL_THINK, 0.15);
        lineMat.opacity = 0.22;
        electronMat.color.lerp(COL_THINK, 0.20);
        electronMat.size = 0.95;
        electronMat.opacity = 0.65;
      } else {
        if (planetMorphProgress > 0.01) {
          mat.color.lerp(COL_WHITE, planetMorphProgress);
          lineMat.opacity *= Math.max(0, 1.0 - planetMorphProgress);
          electronMat.opacity *= Math.max(0, 1.0 - planetMorphProgress);
        } else {
          mat.color.lerp(COL_BASE, 0.10);
          lineMat.color.lerp(COL_BASE, 0.10);
          electronMat.color.set(0xd97706);
        }
      }
    }

    if (!faceVisible && planetMorphProgress < 0.01) {
      if (qualityProfile.tier === "lite") {
        mat.size *= 1.24;
        mat.opacity = Math.min(1.0, mat.opacity * 1.32);
      } else if (qualityProfile.tier === "balanced") {
        mat.size *= 1.10;
        mat.opacity = Math.min(1.0, mat.opacity * 1.12);
      }
    }

    // ── Check executing hold expiration ──
    if (state === "executing" && targetState !== "executing" && t >= executingUntil) {
      state = targetState;
    }

    // ── Camera drift ──────────────────────────────────────────────────────────
    if (demoActive) {
      // Camera swoops around during demo
      const demoT = demoElapsed;
      camera.position.x = Math.sin(demoT * 0.5) * 12;
      camera.position.y = Math.cos(demoT * 0.35) * 8;
      camera.position.z = 80 + Math.sin(demoT * 0.6) * 15;
    } else {
      camera.position.x = Math.sin(t * 0.02) * 5;
      camera.position.y = Math.cos(t * 0.03) * 3;
      camera.position.z = 80;
    }
    camera.lookAt(0, 0, cloudZ * 0.2);

    // The reference is reconstructed by the orb vertices; no image plane is rendered.
    if (faceVisible) {
      const f = faceMorphProgress;
      mat.color.lerp(COL_WHITE, f);
      mat.size = THREE.MathUtils.lerp(mat.size, persona==='jinx'?.17:.15, f);
      mat.opacity = THREE.MathUtils.lerp(mat.opacity, 1, f);
      lineMat.opacity *= 1 - f;
      electronMat.opacity *= 1 - f;
      camera.position.x *= 1-f; camera.position.y *= 1-f;
      const fitZ = Math.max(80, 43 / (Math.tan(Math.PI / 8) * camera.aspect));
      camera.position.z = THREE.MathUtils.lerp(camera.position.z, fitZ, f);
      camera.lookAt(0, 0, 0);
      points.rotation.set(spinX * (1-f), spinY * (1-f), spinZ * (1-f));
      points.position.z = cloudZ * (1-f);
    }
    if (planetMorphProgress > 0.01 && currentPlanetData !== solarData) {
      const f = planetMorphProgress;
      mat.color.lerp(COL_WHITE, f);
      mat.size = THREE.MathUtils.lerp(mat.size, 0.40, f);
      mat.opacity = THREE.MathUtils.lerp(mat.opacity, 0.95, f);
      lineMat.opacity *= 1 - f;
      electronMat.opacity *= 1 - f;
      camera.position.x *= 1 - f;
      camera.position.y *= 1 - f;
      camera.lookAt(0, 0, 0);
      points.rotation.set(spinX * (1 - f), spinY * (1 - f), spinZ * (1 - f));
      points.position.z = cloudZ * (1 - f);
    }
    const solarVisible=currentPlanetData===solarData && solarData!==null && planetMorphProgress>.03;
    solarLabels.hidden=!solarVisible;
    if(solarVisible){
      const f=planetMorphProgress;
      points.rotation.set(spinX*(1-f),spinY*(1-f),spinZ*(1-f));points.position.z=cloudZ*(1-f);
      camera.position.x*=1-f;camera.position.y*=1-f;
      camera.position.z=THREE.MathUtils.lerp(camera.position.z,Math.max(80,36/(Math.tan(Math.PI/8)*camera.aspect)),f);camera.lookAt(0,0,0);
      mat.size=THREE.MathUtils.lerp(mat.size,.25,f);mat.color.lerp(COL_WHITE,f);
      if(t-solarLabelAt>.08){
        solarLabelAt=t;camera.updateMatrixWorld();points.updateMatrixWorld();
        const rect=canvas.getBoundingClientRect();
        const occupied:{x:number;y:number}[]=[];
        solarTags.forEach((el,i)=>{
          const c=solarCenter(i,solarTime);solarVector.set(c.x,c.y+SOLAR_BODIES[i].radius+1,c.z).applyMatrix4(points.matrixWorld).project(camera);
          const x=rect.left+(solarVector.x+1)*rect.width/2;let y=rect.top+(1-solarVector.y)*rect.height/2;
          for(let attempt=0;attempt<9&&occupied.some(p=>Math.abs(p.x-x)<54&&Math.abs(p.y-y)<18);attempt++)y-=18;
          occupied.push({x,y});el.style.transform=`translate(${x}px,${y}px) translate(-50%,-100%)`;
        });
      }
      solarLabels.style.opacity=String(Math.max(0,(f-.3)/.7));
    }
    if(planetMorphActive){points.rotation.set(0,0,0);points.position.set(0,0,0);}
    const pulse = .95 + .05 * Math.sin(t * 4.2);
    const baseAura = 0.48 + 0.32 * speechPower + 0.10 * speechKick;
    const auraTarget = baseAura * pulse * faceMorphProgress;
    aura.position.set(auraAnchor[0],auraAnchor[1],auraAnchor[2]);
    auraHalo.position.copy(aura.position);auraHalo.position.z-=.1;
    auraCore.position.copy(aura.position);auraCore.position.z+=.1;
    glowPoints.visible = faceVisible && !gpuFaceActive;
    glowMat.opacity = faceMorphProgress * (persona==='jinx'?.33:.25);
    auraMat.opacity += (auraTarget - auraMat.opacity) * (1-Math.exp(-dt*12));
    gpuFaceLayer.update({
      visible: gpuFaceActive,
      activeCount,
      time: reducedMotion ? 0 : t,
      speechPower,
      speechKick: reducedMotion ? 0 : speechKick,
      shockRadii: shockRadiiTuple,
      shockAmps: shockAmpsTuple,
      reducedMotion,
      isJinx: persona === 'jinx',
      auraOpacity: auraMat.opacity,
      drawingBufferHeight: renderer.domElement.height,
      headPose,
      enableGlowPass: true,
    });
    aura.visible = faceVisible && auraMat.opacity > .002;
    const voiceActive = !reducedMotion && speechPower > 0.015;
    const elasticX = !voiceActive ? 1 : 1 + speechKick * 0.12 + Math.sin(t * 6.0) * speechPower * 0.04;
    const elasticY = !voiceActive ? 1 : 1 + speechPower * 0.06 - Math.sin(t * 6.0) * speechPower * 0.03;
    aura.scale.set((11.5 + auraMat.opacity * 6.5) * elasticX, (9.2 + auraMat.opacity * 5.2) * elasticY, 1);
    auraHalo.visible = auraCore.visible = aura.visible;
    auraHaloMat.opacity = auraMat.opacity * .38;
    auraHalo.scale.set(20 + speechPower * 7 + speechKick * 3.2, 16 + speechPower * 5.5 + speechKick * 2.4, 1);
    auraCoreMat.opacity = Math.min(0.84, auraMat.opacity * 1.32);
    const voiceWarp = !voiceActive ? 0 : Math.sin(t * 6.4) * speechPower * .08 + speechKick * 0.06;
    auraCore.scale.set((3.4 + speechPower * 1.6 + speechKick * 0.8) * (1 + voiceWarp), (2.4 + speechPower * 1.15 + speechKick * 0.55) * (1 - voiceWarp * 0.45), 1);

    // ── Live state for Face Mode task execution (converging particles + radiant rays) ──
    const faceTaskTarget = faceVisible && (state === "executing" || state === "thinking")
      ? (state === "executing" ? 1.0 : 0.60)
      : 0.0;
    const faceTaskRate = faceTaskTarget > faceTaskAlpha ? 5.2 : 2.8;
    faceTaskAlpha = Math.max(0, Math.min(1, faceTaskAlpha + (faceTaskTarget - faceTaskAlpha) * (1 - Math.exp(-Math.max(0, dt) * faceTaskRate))));

    embers.visible = faceVisible;
    emberMat.opacity = faceMorphProgress * (.82 + speechPower*.18);
    const emberDrawCap = Math.round(emberCount * Math.min(1, window.innerWidth / 1000) * qualityProfile.emberRatio);
    emberGeo.setDrawRange(0, emberDrawCap);
    if (faceVisible) {
      for (let i=0;i<emberDrawCap;i++) {
        const j=i*3;
        const seed=(i*.61803398875)%1;
        const seed2=(i*.38196601125)%1;
        const row=4+Math.floor(seed2*98);
        const x=i%2===0 ? edgeLeft[row] : edgeRight[row];
        if (!Number.isFinite(x)) {emberColors[j]=emberColors[j+1]=emberColors[j+2]=0;continue;}
        const age=(t*(.16+seed*.11)+seed)%1;
        const drift=emberMotion(x,row*.5-27,age,seed);
        transformHeadPoint(drift.x,drift.y,drift.z,headPose,emberPositions,j);
        const sparkle = Math.sin(t*3.2 + i*1.37)**2;
        const light = drift.alpha * (0.68 + 0.32 * sparkle) * (0.85 + speechPower * 0.35);
        emberColors[j]   = light;
        emberColors[j+1] = light * (persona==='jinx' ? .12+seed*.2 : .52+seed*.32);
        emberColors[j+2] = light * (persona==='jinx' ? .58+seed*.3 : .08+seed*.14);
      }
      emberGeo.getAttribute('position').needsUpdate = true;
      emberGeo.getAttribute('color').needsUpdate = true;
    }

    // ══ LUZ INTERNA DA EXISTÊNCIA (CORAÇÃO DE LUZ NO PEITO) ══════════════════
    // No modo rosto, apenas o núcleo luminoso no peito pulsa com suavidade durante a execução.
    if (faceVisible || faceMorphProgress > 0.01) {
      transformHeadPoint(0, -22.5, 0.92, headPose, chestAnchor, 0);

      const chestMetrics = chestCorePulse(reducedMotion ? 0 : t, faceTaskAlpha);
      const chestActive = faceVisible && faceMorphProgress > 0.01;

      chestHalo.position.set(chestAnchor[0], chestAnchor[1], chestAnchor[2] - 0.10);
      chestAura.position.set(chestAnchor[0], chestAnchor[1], chestAnchor[2]);
      chestCore.position.set(chestAnchor[0], chestAnchor[1], chestAnchor[2] + 0.10);

      // Escala dinâmica orgânica baseada na respiração contínua e aceleração durante tarefas
      chestHalo.scale.set(chestMetrics.haloScale, chestMetrics.haloScale, 1);
      chestAura.scale.set(chestMetrics.auraScale, chestMetrics.auraScale, 1);
      chestCore.scale.set(chestMetrics.coreScale, chestMetrics.coreScale, 1);

      // Opacidades atreladas ao morph do busto e respiração + atividade
      const chestMorphAlpha = faceMorphProgress * faceMorphProgress;
      chestHaloMat.opacity = chestMorphAlpha * chestMetrics.haloOpacity;
      chestAuraMat.opacity = chestMorphAlpha * chestMetrics.auraOpacity;
      chestCoreMat.opacity = chestMorphAlpha * chestMetrics.coreOpacity;

      chestHalo.visible = chestActive && chestHaloMat.opacity > 0.005;
      chestAura.visible = chestActive && chestAuraMat.opacity > 0.005;
      chestCore.visible = chestActive && chestCoreMat.opacity > 0.005;
    } else {
      chestHalo.visible = false;
      chestAura.visible = false;
      chestCore.visible = false;
    }

    const gatheringActive = isOrbGatheringActive(state, {
      demoActive,
      faceVisible,
      planetMorphProgress,
    });
    gatheringAlpha = updateGatheringAlpha(gatheringAlpha, gatheringActive, dt);
    gatheringPoints.visible = gatheringAlpha > 0.002;
    if (gatheringPoints.visible) {
      const executingBoost = state === "executing" ? 1 : 0;
      writeGatheringParticles(
        gatheringPos,
        gatheringColors,
        GATHERING_PARTICLE_COUNT,
        t,
        camera.aspect,
        gatheringAlpha,
        executingBoost,
        persona === "jinx",
        reducedMotion
      );
      gatheringPosAttr.needsUpdate = true;
      gatheringColAttr.needsUpdate = true;
      gatheringPoints.position.z = cloudZ;
      gatheringMat.size = THREE.MathUtils.lerp(0.42, 0.68, executingBoost);
    }

    if (persona==='jinx' && planetMorphProgress<.01) {
      mat.color.set(0xffffff);lineMat.color.set(0xffa0df);electronMat.color.set(0xff82d1);
    }
    landscape.update(
      reducedMotion ? 0 : t,
      faceMorphProgress,
      speechPower,
      persona === 'jinx',
      reducedMotion ? 0 : landscapeIntensity * qualityProfile.landscapeScale,
      camera,
      { yaw: headYaw, tilt: headTilt, pitch: headPitch },
      reducedMotion ? 0 : speechKick
    );
    avatarAtmosphere.update(
      camera,
      planetMorphActive || planetMorphProgress > 0.02 ? 0 : faceMorphProgress,
      reducedMotion ? 0 : t,
      persona,
      renderer.getPixelRatio(),
      qualityProfile.tier === "lite" || qualityProfile.isIntegratedOrSoftwareGpu
    );
    auraCore.getWorldPosition(voiceWorldCenter);
    // Modelo B (Lente Gravitacional de Voz) roda 100% nativamente no shader GPU das partículas (gpuFaceLayer),
    // mantendo nitidez cristalina sem o borrão nem o custo extra de cópia do framebuffer durante a fala.
    if (qualityProfile.enableVoiceRefraction && !gpuFaceActive) {
      voiceRefraction.render(renderer, scene, camera, voiceWorldCenter, t, speechPower,
        targetMorph && assemblyAge >= 3.3 ? faceMorphProgress : 0, reducedMotion);
    } else {
      renderer.render(scene, camera);
    }
  }

  function onResize() {
    syncViewportSize();
  }

  function onVisibilityOrFocus() {
    if (typeof document !== "undefined" && !document.hidden) {
      syncViewportSize();
    } else {
      headGesture.clear();
    }
  }

  function syncCpuPosFromGpuFace() {
    if (!wasGpuFaceActive) return;
    for (let i = 0; i < N; i++) {
      const i3 = i * 3;
      transformHeadPoint(faceTargetPos[i3], faceTargetPos[i3 + 1], faceTargetPos[i3 + 2], lastHeadPose, pos, i3);
    }
    colors.set(faceColors);
    posAttr.needsUpdate = true;
    colorAttr.needsUpdate = true;
    wasGpuFaceActive = false;
  }

  window.addEventListener("resize", onResize);
  window.addEventListener("focus", onVisibilityOrFocus);
  if (typeof document !== "undefined") {
    document.addEventListener("visibilitychange", onVisibilityOrFocus);
  }
  animate();

  return {
    setPersona(next:'elo'|'jinx') {
      if (persona===next) return;
      headGesture.clear();
      wasGpuFaceActive = false;
      persona=next;faceReady=false;faceRequested=false;faceMorphActive=false;
      faceMorphProgress=0;assemblyWasActive=false;planetMorphActive=false;planetMorphProgress=0;
      disassemblyStarted=-1;
      haloWeights.fill(0);
      auraMat.opacity=0; speechEnvelope=0;
      const gradient=auraCtx.createRadialGradient(64,64,0,64,64,64);
      gradient.addColorStop(0,next==='jinx'?'rgba(255,230,249,1)':'rgba(255,241,170,1)');
      gradient.addColorStop(.16,next==='jinx'?'rgba(255,80,185,.85)':'rgba(255,195,30,.85)');
      gradient.addColorStop(.42,next==='jinx'?'rgba(255,20,130,.35)':'rgba(255,130,0,.35)');
      gradient.addColorStop(1,next==='jinx'?'rgba(255,0,100,0)':'rgba(255,90,0,0)');
      auraCtx.clearRect(0,0,128,128);auraCtx.fillStyle=gradient;auraCtx.fillRect(0,0,128,128);
      auraTexture.needsUpdate=true;
      auraCoreMat.color.set(next==='jinx'?0xffd5ed:0xffebbb);
      chestCoreMat.color.set(next==='jinx'?0xffd5ed:0xffebbb);
      reference.src=next==='jinx'?'/jinx-bust-reference.png':'/elo-bust-reference.png';
    },
    setLandscapeIntensity(value:number) { landscapeIntensity=Math.max(0,Math.min(1,value)); },
    setFaceBackdropMode(mode: FaceBackdropMode) {
      const normalized: FaceBackdropMode = mode === 'mountains' ? 'mountains' : 'waves';
      landscape.setBackdropMode(normalized);
      try {
        if (typeof window !== 'undefined') window.localStorage?.setItem('elo_face_backdrop_mode', normalized);
      } catch {}
    },
    getFaceBackdropMode(): FaceBackdropMode {
      return landscape.getBackdropMode();
    },
    setPerformanceMode(mode: PerformanceMode) {
      requestedPerfMode = normalizePerformanceMode(mode);
      tierOverride = undefined;
      lowFpsStrikeCount = 0;
      lowFpsWindowStart = -1;
      lowFpsWindowFrames = 0;
      applyPerformanceBudget();
    },
    getPerformanceInfo() {
      return {
        requestedMode: requestedPerfMode,
        resolvedTier: qualityProfile.tier,
        gpuLabel: qualityProfile.gpuLabel,
        cpuShareMode: qualityProfile.cpuShareMode,
        isIntegratedOrSoftwareGpu: qualityProfile.isIntegratedOrSoftwareGpu,
        blurMode: qualityProfile.blurMode,
        normalParticles: qualityProfile.normalParticles,
        maxFaceParticles: qualityProfile.maxFaceParticles,
        targetFps: qualityProfile.targetFps,
      };
    },
    setState(s: OrbState) {
      if (s === "speaking") {
        // Voz ativa tem prioridade imediata sobre qualquer bloqueio de execução
        state = "speaking";
        targetState = "speaking";
        executingUntil = 0;
      } else if (s === "executing") {
        state = "executing";
        targetState = "executing";
        executingUntil = clock.getElapsedTime() + 4.0;
      } else {
        targetState = s;
        if (state === "executing" && clock.getElapsedTime() < executingUntil) {
          // Segura estado executing apenas para idle/listening enquanto o timer não expira
        } else {
          state = s;
        }
      }
    },
    setAnalyser(a: AnalyserNode | null) {
      analyser = a;
      if (a) {
        freqData = new Uint8Array(a.frequencyBinCount);
        timeData = new Uint8Array(a.fftSize);
      }
    },
    triggerDemo() {
      demoActive    = true;
      demoStartTime = clock.getElapsedTime();
      demoBurstNextAt = demoStartTime; // fire immediately
      // Kick things off with a huge shockwave
      shockwave = 1.0;
      transitionEnergy = 1.0;
    },
    setFaceMorph(active: boolean) {
      if (active === faceRequested && faceMorphActive === (active && faceReady)) return;
      faceRequested = active;
      faceMorphActive = active && faceReady;
      if (active) {
        planetMorphActive = false;
        planetMorphUntil = 0;
        demoActive = false;
        disassemblyStarted = -1;
        shockwave = 0.9;
        transitionEnergy = 1.0;
        for (let i = normalCount; i < N; i++) {
          const source = (i % normalCount) * 3;
          pos.set(pos.subarray(source, source + 3), i * 3);
          vel.fill(0, i * 3, i * 3 + 3);
        }
      } else {
        this.resetToNormal();
      }
    },
    isFaceMorphActive() {
      return faceMorphActive;
    },
    getFaceMorphProgress() {
      return faceMorphProgress;
    },
    triggerHeadGesture(kind: HeadGestureKind) {
      if (reducedMotion || !faceMorphActive || !faceReady) return;
      headGesture.trigger(kind, clock.getElapsedTime());
    },
    setWordMorph(_word: string, _durationSeconds: number = 7) {
      // As palavras agora são projetadas na tela com tipografia holográfica limpa
    },
    setPlanetMorph(planet: string | null, durationSeconds: number = 30) {
      if (!planet || planet === "normal" || planet === "none" || planet === "reset" || planet === "orb") {
        planetMorphActive = false;
        planetMorphUntil = 0;
        return;
      }
      syncCpuPosFromGpuFace();
      solarLabels.hidden = true;
      solarTime = 0;
      planetSpinAngle = 0;
      const p = geo.getAttribute("position") as THREE.BufferAttribute;
      const a = p.array as Float32Array;
      celestialFrom.set(a.subarray(0, N * 3));
      celestialAssemblyStarted = clock.getElapsedTime();
      disassemblyStarted=-1;
      solarData=planet==='sistema_solar'?createSolarSystem(normalCount,samplePlanetPoints):null;
      currentPlanetData = solarData || samplePlanetPoints(planet, normalCount);
      demoActive=false;
      faceRequested = false;
      faceMorphActive = false;
      headGesture.clear();
      planetMorphActive = true;
      planetMorphUntil = clock.getElapsedTime() + durationSeconds;
    },
    resetToNormal() {
      headGesture.clear();
      syncCpuPosFromGpuFace();
      if (faceMorphActive || faceRequested || faceMorphProgress > 0.02) {
        disassemblyStarted = clock.getElapsedTime();
        disassemblyFrom.set(pos);
        assemblyStarted = -1;
        assemblyWasActive = false;
        shockwave = 1.0;
        transitionEnergy = 1.0;
      }
      faceRequested = false;
      faceMorphActive = false;
      planetMorphActive = false;
      planetMorphUntil = 0;
    },
    destroy() {
      destroyed = true;
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
      window.removeEventListener("resize", onResize);
      window.removeEventListener("focus", onVisibilityOrFocus);
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", onVisibilityOrFocus);
      }
      reference.onload = null; reference.onerror = null;
      geo.dispose(); mat.dispose();
      lineGeo.dispose(); lineMat.dispose();
      electronGeo.dispose(); electronMat.dispose();
      gatheringGeo.dispose(); gatheringMat.dispose();
      auraTexture.dispose(); auraMat.dispose(); glowMat.dispose();
      auraHaloMat.dispose(); auraCoreMat.dispose(); emberGeo.dispose(); emberMat.dispose();
      chestHaloMat.dispose(); chestAuraMat.dispose(); chestCoreMat.dispose();
      landscape.dispose();solarLabels.remove();
      avatarAtmosphere.dispose();
      gpuFaceLayer.dispose();
      voiceRefraction.dispose();
      renderer.dispose();
      try {
        renderer.forceContextLoss();
      } catch {}
    },
  };
}
