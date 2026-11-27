import * as THREE from 'three';

export interface BlueFilamentUniforms {
  uSilhouette: THREE.IUniform<THREE.Texture>;
  uHasSilhouette: THREE.IUniform<number>;
  uBustWorldW: THREE.IUniform<number>;
  uTime: THREE.IUniform<number>;
  uVisibility: THREE.IUniform<number>;
  uReveal: THREE.IUniform<number>;
  uSpeech: THREE.IUniform<number>;
  uPink: THREE.IUniform<number>;
  uMotion: THREE.IUniform<number>;
  uViewAspect: THREE.IUniform<number>;
  uImgAspect: THREE.IUniform<number>;
  uWaveWeight: THREE.IUniform<number>;
  uHeadPose: THREE.IUniform<THREE.Vector4>;
  uPlaneSize: THREE.IUniform<THREE.Vector2>;
  uDpr: THREE.IUniform<number>;
}

const ELO_NODE_COUNT = 520;
const MAYA_CYAN_COUNT = 240;
const MAYA_PURPLE_COUNT = 340;

export interface FilamentNetworkOptions {
  targetPink?: 0 | 1;
  includeMagenta?: boolean;
}

const SHARED_MASK_GLSL = /* glsl */`
  vec2 planeUvFromImg(vec2 imgUv, float viewAspect, float imgAspect) {
    vec2 pUv = imgUv;
    if (viewAspect > imgAspect) {
      pUv.y = imgUv.y * (viewAspect / imgAspect);
    } else {
      pUv.x = (imgUv.x - 0.5) * (imgAspect / viewAspect) + 0.5;
    }
    return pUv;
  }

  float sampleBustOcclusion() {
    if (uHasSilhouette < 0.5) return 0.0;
    float denom = cameraPosition.z - vWorldPos.z;
    if (denom <= 0.001) return 0.0;
    float tBust = cameraPosition.z / denom;
    vec2 p = cameraPosition.xy + tBust * (vWorldPos.xy - cameraPosition.xy);

    if (p.y > -10.0) {
      float hw = smoothstep(-10.0, -1.0, p.y);
      vec2 hp = p;
      hp.x -= uHeadPose.x * 7.0 * hw;
      hp.y -= (-uHeadPose.z * 3.2) * hw;
      float invTilt = -uHeadPose.y * hw;
      float cs = cos(invTilt);
      float sn = sin(invTilt);
      vec2 rel = vec2(hp.x, hp.y + 4.0);
      vec2 unrot = vec2(rel.x * cs - rel.y * sn, rel.x * sn + rel.y * cs - 4.0);
      p = mix(p, unrot, hw);
    }

    if (p.y > 27.0 || p.y < -35.5) return 0.0;
    float u = p.x / max(1.0, uBustWorldW) + 0.5;
    if (u <= 0.0 || u >= 1.0) return 0.0;
    float v = clamp((p.y + 27.0) / 54.0, 0.0, 1.0);
    float sil = texture2D(uSilhouette, vec2(u, v)).r;
    float bottomRelease = smoothstep(-35.0, -25.5, p.y);
    return smoothstep(0.08, 0.85, sil) * bottomRelease;
  }

  float computeBackdropMask(vec2 planeUv) {
    float centerDist = abs(planeUv.x - 0.5) * 2.0;
    float emergenceCoord = centerDist * 0.60 + planeUv.y * 0.40;
    float front = uReveal * 1.32;
    float revealMask = smoothstep(front, front - 0.36, emergenceCoord);
    float sideFade = 1.0 - smoothstep(0.88, 1.0, centerDist);
    float topFade = 1.0 - smoothstep(0.78, 0.98, planeUv.y);
    float bustOcc = sampleBustOcclusion() * smoothstep(0.24, 0.90, uVisibility);
    return revealMask * sideFade * topFade * uWaveWeight * uReveal * (1.0 - bustOcc);
  }
`;

const orbVertexShader = /* glsl */`
  attribute vec2 aImgUv;
  attribute vec3 aSeed; // x: size, y: phase, z: orbitAmp
  attribute float aBand; // 0.0 = cyan/blue, 1.0 = magenta/purple
  uniform float uTime, uReveal, uSpeech, uMotion, uViewAspect, uImgAspect, uDpr;
  uniform vec2 uPlaneSize;
  varying vec2 vPlaneUv, vImgUv;
  varying vec3 vWorldPos;
  varying float vPhase, vPulse, vBand;

  vec2 planeUvFromImg(vec2 imgUv, float viewAspect, float imgAspect) {
    vec2 pUv = imgUv;
    if (viewAspect > imgAspect) {
      pUv.y = imgUv.y * (viewAspect / imgAspect);
    } else {
      pUv.x = (imgUv.x - 0.5) * (imgAspect / viewAspect) + 0.5;
    }
    return pUv;
  }

  void main() {
    float settleY = -0.032 * pow(1.0 - uReveal, 2.0) * step(0.001, uMotion);
    vec2 jitter = vec2(
      cos(uTime * (0.75 + aSeed.y * 0.5) + aSeed.y * 6.2831),
      sin(uTime * (0.95 + aSeed.y * 0.4) + aSeed.y * 12.566)
    ) * (aSeed.z * uMotion);

    vec2 imgUv = vec2(aImgUv.x + jitter.x, aImgUv.y + jitter.y - settleY);
    vec2 planeUv = planeUvFromImg(imgUv, uViewAspect, uImgAspect);
    vec3 localPos = vec3((planeUv - 0.5) * uPlaneSize, position.z);
    vec4 wp = modelMatrix * vec4(localPos, 1.0);
    vec4 mv = viewMatrix * wp;

    vPlaneUv = planeUv;
    vImgUv = aImgUv;
    vWorldPos = wp.xyz;
    vPhase = aSeed.y;
    vBand = aBand;
    vPulse = pow(0.5 + 0.5 * sin(aImgUv.x * 16.0 - uTime * 2.2 + aSeed.y * 6.2831), 2.5);

    gl_Position = projectionMatrix * mv;
    float pulseScale = 0.90 + 0.42 * vPulse + uSpeech * 0.28;
    gl_PointSize = clamp(aSeed.x * uDpr * (245.0 / max(80.0, -mv.z)) * pulseScale, 2.2, 15.0);
  }
`;

const orbFragmentShader = /* glsl */`
  uniform sampler2D uSilhouette;
  uniform float uHasSilhouette, uBustWorldW, uTime, uVisibility, uReveal, uSpeech, uPink, uTargetPink, uMotion, uViewAspect, uImgAspect, uWaveWeight;
  uniform vec4 uHeadPose;
  varying vec2 vPlaneUv, vImgUv;
  varying vec3 vWorldPos;
  varying float vPhase, vPulse, vBand;

  ${SHARED_MASK_GLSL}

  void main() {
    if (abs(uPink - uTargetPink) > 0.5 || uReveal < 0.02) discard;
    if (vPlaneUv.x < 0.0 || vPlaneUv.x > 1.0 || vPlaneUv.y < 0.0 || vPlaneUv.y > 1.0) discard;

    float d = length(gl_PointCoord - vec2(0.5));
    if (d > 0.5) discard;

    float mask = computeBackdropMask(vPlaneUv);
    if (mask < 0.008) discard;

    float core = 1.0 - smoothstep(0.08, 0.30, d);
    float ring = exp(-pow((d - 0.32) / 0.07, 2.0)) * 0.28;
    float halo = exp(-d * d * 10.5) * (1.0 - smoothstep(0.30, 0.5, d));
    float energy = (0.72 + 0.58 * vPulse + uSpeech * 0.35) * mix(0.88, 1.12, uMotion);

    vec3 cyanHalo = vec3(0.05, 0.66, 1.0);
    vec3 cyanCore = vec3(0.84, 0.99, 1.0);
    vec3 purpHalo = vec3(0.82, 0.14, 0.88);
    vec3 purpCore = vec3(1.0, 0.84, 0.98);
    vec3 haloColor = mix(cyanHalo, purpHalo, vBand);
    vec3 coreColor = mix(cyanCore, purpCore, vBand);
    vec3 color = (haloColor * (halo * 0.95 + ring) + coreColor * core * 1.35) * energy;
    float alpha = (halo * 0.72 + ring + core) * mask;
    gl_FragColor = vec4(color * alpha, alpha);
    #include <colorspace_fragment>
  }
`;

interface FilamentCandidate {
  u: number;
  v: number;
  w: number;
}

/**
 * Extracts glowing filament coordinates (cyan/blue, and optionally neon purple/magenta)
 * from a cosmic waves image and renders subtle orbiting micro-orb particles around them.
 */
export function createBlueFilamentNetwork(
  scene: THREE.Scene,
  sharedUniforms: BlueFilamentUniforms,
  planeZ: number,
  options: FilamentNetworkOptions = {},
) {
  const targetPink = options.targetPink ?? 0;
  const includeMagenta = options.includeMagenta ?? false;
  const orbGeo = new THREE.BufferGeometry();
  let built = false;

  const netUniforms = {
    ...(sharedUniforms as unknown as Record<string, THREE.IUniform>),
    uTargetPink: { value: targetPink },
  };

  const orbMat = new THREE.ShaderMaterial({
    vertexShader: orbVertexShader,
    fragmentShader: orbFragmentShader,
    uniforms: netUniforms,
    transparent: true,
    depthWrite: false,
    depthTest: true,
    blending: THREE.AdditiveBlending,
  });

  const orbPoints = new THREE.Points(orbGeo, orbMat);
  orbPoints.name = 'blue-filament-orbs';
  orbPoints.position.z = planeZ + 0.12;
  orbPoints.renderOrder = -1;
  orbPoints.frustumCulled = false;
  orbPoints.visible = false;

  scene.add(orbPoints);

  function buildFromImage(image: CanvasImageSource | undefined): void {
    if (!image || typeof document === 'undefined') return;
    const W = 240;
    const H = 135;
    const canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return;

    try {
      ctx.drawImage(image, 0, 0, W, H);
      const px = ctx.getImageData(0, 0, W, H).data;

      const cyanCandidates: FilamentCandidate[] = [];
      let cyanWeight = 0;
      const purpleCandidates: FilamentCandidate[] = [];
      let purpleWeight = 0;

      for (let py = 0; py < H; py++) {
        for (let pxIdx = 0; pxIdx < W; pxIdx++) {
          const i = (py * W + pxIdx) * 4;
          const r = px[i];
          const g = px[i + 1];
          const b = px[i + 2];
          const u = (pxIdx + 0.5) / W;
          const v = 1.0 - (py + 0.5) / H;

          const cyanGMin = includeMagenta ? 48 : 70;
          const cyanScore = b > 95 && g > cyanGMin
            ? b - Math.max(r * (includeMagenta ? 1.06 : 1.15), includeMagenta ? 52 : 65)
            : 0;
          if (cyanScore > 12) {
            cyanWeight += cyanScore;
            cyanCandidates.push({ u, v, w: cyanWeight });
            continue;
          }

          if (includeMagenta && r > 115 && b > 65 && (r - g) > 45) {
            const pScore = (r - g) * ((r + b) / 255);
            if (pScore > 25) {
              purpleWeight += pScore;
              purpleCandidates.push({ u, v, w: purpleWeight });
            }
          }
        }
      }

      const bands: Array<{
        candidates: FilamentCandidate[];
        totalWeight: number;
        nodeCount: number;
        bandVal: number;
        spreadBase: number;
        spreadAmp: number;
      }> = [];

      if (cyanCandidates.length >= 8 && cyanWeight > 0) {
        bands.push({
          candidates: cyanCandidates,
          totalWeight: cyanWeight,
          nodeCount: includeMagenta ? MAYA_CYAN_COUNT : ELO_NODE_COUNT,
          bandVal: 0.0,
          spreadBase: includeMagenta ? 0.002 : 0.003,
          spreadAmp: includeMagenta ? 0.009 : 0.012,
        });
      }
      if (includeMagenta && purpleCandidates.length >= 8 && purpleWeight > 0) {
        bands.push({
          candidates: purpleCandidates,
          totalWeight: purpleWeight,
          nodeCount: MAYA_PURPLE_COUNT,
          bandVal: 1.0,
          spreadBase: 0.002,
          spreadAmp: 0.009,
        });
      }

      const totalNodes = bands.reduce((acc, b) => acc + b.nodeCount, 0);
      if (totalNodes === 0) return;

      const orbPos = new Float32Array(totalNodes * 3);
      const orbImgUv = new Float32Array(totalNodes * 2);
      const orbSeed = new Float32Array(totalNodes * 3);
      const orbBand = new Float32Array(totalNodes);

      let offset = 0;
      for (const band of bands) {
        const start = offset;
        for (let k = 0; k < band.nodeCount; k++) {
          const i = start + k;
          // Low-discrepancy golden ratio sequence picks well-spaced filament points cleanly
          const q = ((k * 0.618033988749895) % 1) * band.totalWeight;
          let lo = 0;
          let hi = band.candidates.length - 1;
          while (lo < hi) {
            const mid = (lo + hi) >>> 1;
            if (band.candidates[mid].w < q) lo = mid + 1;
            else hi = mid;
          }
          const c = band.candidates[lo];
          const phase = ((i * 0.38196601125) % 1);
          const angle = ((i * 2.3999632) % (Math.PI * 2));
          const haloSpread = band.spreadBase + (((i * 0.754877) % 1) * band.spreadAmp);
          const u = Math.max(0.005, Math.min(0.995, c.u + Math.cos(angle) * haloSpread));
          const v = Math.max(0.005, Math.min(0.995, c.v + Math.sin(angle) * haloSpread * 1.4));

          orbImgUv[i * 2] = u;
          orbImgUv[i * 2 + 1] = v;
          orbSeed[i * 3] = 2.6 + Math.pow((i * 0.29289) % 1, 1.35) * 4.2;
          orbSeed[i * 3 + 1] = phase;
          orbSeed[i * 3 + 2] = 0.0018 + ((i * 0.4375) % 1) * 0.0028;
          orbBand[i] = band.bandVal;
        }
        offset = start + band.nodeCount;
      }

      orbGeo.setAttribute('position', new THREE.BufferAttribute(orbPos, 3));
      orbGeo.setAttribute('aImgUv', new THREE.BufferAttribute(orbImgUv, 2));
      orbGeo.setAttribute('aSeed', new THREE.BufferAttribute(orbSeed, 3));
      orbGeo.setAttribute('aBand', new THREE.BufferAttribute(orbBand, 1));
      built = true;
    } catch {
      built = false;
    }
  }

  function updateVisibility(active: boolean): void {
    orbPoints.visible = built && active;
  }

  function dispose(): void {
    scene.remove(orbPoints);
    orbGeo.dispose();
    orbMat.dispose();
  }

  return { buildFromImage, updateVisibility, dispose };
}
