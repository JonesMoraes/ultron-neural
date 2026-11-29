import * as THREE from "three";
import { LANDSCAPE_FAR_Z } from "./energy-landscape.ts";

// Adaptado das camadas de névoa cósmica e estrelas do Avatar_Energia_3D.
const cloudVertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const cloudFragment = /* glsl */ `
  uniform float uTime, uOpacity, uAspect, uLight;
  uniform vec3 uDeep, uMid, uBright;
  uniform sampler2D uNoise;
  varying vec2 vUv;

  float noise(vec2 p) {
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return texture2D(uNoise, (floor(p) + f + 0.5) / 128.0).r;
  }

  float fbm2(vec2 p) {
    const mat2 rotate = mat2(0.90, 0.43, -0.43, 0.90);
    float value = 0.62 * noise(p);
    p = rotate * p * 2.02 + vec2(1.2, 0.9);
    value += 0.34 * noise(p);
    return value;
  }

  float fbm3(vec2 p) {
    const mat2 rotate = mat2(0.90, 0.43, -0.43, 0.90);
    float value = 0.55 * noise(p);
    p = rotate * p * 2.02 + vec2(1.2, 0.9);
    value += 0.27 * noise(p);
    p = rotate * p * 2.02 + vec2(1.2, 0.9);
    value += 0.13 * noise(p);
    return value;
  }

  void main() {
    vec2 center = (vUv - 0.5) * 2.0;
    float mask = 1.0 - smoothstep(0.18, 1.10, length(center * vec2(0.88, 1.0)));
    if (mask < 0.015) discard;
    vec2 uv = center * vec2(mix(1.05, 1.60, uAspect), 1.25);
    vec2 drift = vec2(sin(uTime * 0.044), cos(uTime * 0.044)) * 0.44;
    float density;
    if (uLight > 0.5) {
      // Caminho ultra-leve (5 leituras de textura/pixel) para GPUs integradas e notebooks sem placa dedicada.
      float q = fbm2(uv * 1.35 + drift);
      density = fbm3(uv + vec2(q * 1.35, -q * 1.10) - drift * 0.6);
    } else {
      // Caminho suave otimizado (7 leituras em vez de 15): mantém a névoa orgânica pela metade do custo de fragmento.
      vec2 q = vec2(fbm2(uv * 1.35 + drift), fbm2(uv * 1.35 + vec2(5.2, 1.3) - drift));
      density = fbm3(uv + 1.55 * q);
    }
    float softDensity = smoothstep(0.24, 0.86, density);
    vec3 color = mix(uDeep, uMid, smoothstep(0.28, 0.74, density));
    color = mix(color, uBright, smoothstep(0.58, 0.90, density) * 0.45);
    vec2 edgeMask = 1.0 - smoothstep(vec2(0.76), vec2(1.0), abs(center));
    float lowerFade = mix(0.32, 1.0, smoothstep(-0.55, 0.26, center.y));
    float centerFade = mix(0.62, 1.0, smoothstep(0.14, 0.64, abs(center.x)));
    gl_FragColor = vec4(color, softDensity * mask * lowerFade * centerFade * edgeMask.x * edgeMask.y * uOpacity);
    #include <colorspace_fragment>
  }
`;

const starVertex = /* glsl */ `
  attribute float aSize, aPhase, aTint;
  uniform float uTime, uOpacity, uDpr;
  uniform vec2 uExtent;
  varying float vAlpha, vTint;

  void main() {
    vec3 p = position;
    p.xy *= uExtent;
    p.x += sin(uTime * 0.10 + aPhase) * 0.9;
    p.y += cos(uTime * 0.08 + aPhase) * 0.7;
    vec4 view = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * view;
    gl_PointSize = clamp(aSize * uDpr * (250.0 / -view.z), 1.0, 5.0);
    float shimmer = sin(uTime * 1.25 + aPhase) * 0.16 + cos(uTime * 2.1 + aPhase * 2.1) * 0.09;
    vAlpha = (0.72 + shimmer) * (1.0 - smoothstep(0.45, 1.3, length(position.xy))) * uOpacity;
    vTint = aTint;
  }
`;

const starFragment = /* glsl */ `
  uniform vec3 uStarColor;
  varying float vAlpha, vTint;
  void main() {
    float d = length(gl_PointCoord - 0.5);
    if (d > 0.5) discard;
    float core = 1.0 - smoothstep(0.04, 0.5, d);
    gl_FragColor = vec4(mix(vec3(0.92, 0.94, 1.0), uStarColor, vTint), core * core * vAlpha);
    #include <colorspace_fragment>
  }
`;

const CLOUD_Z = LANDSCAPE_FAR_Z - 114;
const STAR_NEAR_Z = LANDSCAPE_FAR_Z - 34;
const STAR_DEPTH = 60;
const STAR_COUNT = 780;
const palettes = {
  elo: ["#21154d", "#55378e", "#8571d8", "#aa9af3"],
  jinx: ["#2e1349", "#703476", "#b959b5", "#f7b1db"],
} as const;

export function createAvatarAtmosphere(scene: THREE.Scene) {
  const noise = new Uint8Array(128 * 128);
  for (let i = 0; i < noise.length; i++) noise[i] = Math.floor(Math.random() * 256);
  const noiseTexture = new THREE.DataTexture(noise, 128, 128, THREE.RedFormat);
  noiseTexture.wrapS = noiseTexture.wrapT = THREE.RepeatWrapping;
  noiseTexture.minFilter = noiseTexture.magFilter = THREE.LinearFilter;
  noiseTexture.needsUpdate = true;

  const cloudGeometry = new THREE.PlaneGeometry(2, 2);
  const cloudMaterial = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 }, uOpacity: { value: 0 }, uAspect: { value: 1 }, uLight: { value: 0 },
      uNoise: { value: noiseTexture },
      uDeep: { value: new THREE.Color() }, uMid: { value: new THREE.Color() },
      uBright: { value: new THREE.Color() },
    },
    vertexShader: cloudVertex,
    fragmentShader: cloudFragment,
  });
  const cloud = new THREE.Mesh(cloudGeometry, cloudMaterial);
  cloud.position.z = CLOUD_Z;
  cloud.renderOrder = -20;

  const positions = new Float32Array(STAR_COUNT * 3);
  const sizes = new Float32Array(STAR_COUNT);
  const phases = new Float32Array(STAR_COUNT);
  const tints = new Float32Array(STAR_COUNT);
  for (let i = 0; i < STAR_COUNT; i++) {
    positions[i * 3] = (Math.random() - 0.5) * 2.3;
    positions[i * 3 + 1] = (Math.random() - 0.5) * 2.2;
    positions[i * 3 + 2] = STAR_NEAR_Z - Math.random() * STAR_DEPTH;
    sizes[i] = 1.2 + Math.pow(Math.random(), 2) * 2.7;
    phases[i] = Math.random() * Math.PI * 2;
    tints[i] = Math.random() * 0.82;
  }
  const starGeometry = new THREE.BufferGeometry();
  starGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  starGeometry.setAttribute("aSize", new THREE.BufferAttribute(sizes, 1));
  starGeometry.setAttribute("aPhase", new THREE.BufferAttribute(phases, 1));
  starGeometry.setAttribute("aTint", new THREE.BufferAttribute(tints, 1));
  const starMaterial = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 }, uOpacity: { value: 0 }, uDpr: { value: 1 },
      uExtent: { value: new THREE.Vector2() }, uStarColor: { value: new THREE.Color() },
    },
    vertexShader: starVertex,
    fragmentShader: starFragment,
  });
  const stars = new THREE.Points(starGeometry, starMaterial);
  // O shader escala a distribuição ao redimensionar a cena.
  stars.frustumCulled = false;
  stars.renderOrder = -19;

  const atmosphere = new THREE.Group();
  atmosphere.name = "avatar-atmosphere";
  atmosphere.visible = false;
  atmosphere.add(cloud, stars);
  scene.add(atmosphere);
  let previousPersona: keyof typeof palettes | undefined;

  return {
    update(
      camera: THREE.PerspectiveCamera, progress: number, time: number,
      persona: keyof typeof palettes, dpr: number, lightMode: boolean,
    ) {
      const amount = THREE.MathUtils.smoothstep(progress, 0.46, 0.91);
      atmosphere.visible = amount > 0.002;
      if (!atmosphere.visible) return;

      if (previousPersona !== persona) {
        const [deep, mid, bright, star] = palettes[persona];
        cloudMaterial.uniforms.uDeep.value.set(deep);
        cloudMaterial.uniforms.uMid.value.set(mid);
        cloudMaterial.uniforms.uBright.value.set(bright);
        starMaterial.uniforms.uStarColor.value.set(star);
        previousPersona = persona;
      }
      const slope = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      const cloudHeight = (camera.position.z - CLOUD_Z) * slope;
      const starHeight = (camera.position.z - STAR_NEAR_Z + STAR_DEPTH / 2) * slope;
      cloud.scale.set(cloudHeight * camera.aspect, cloudHeight, 1);
      cloudMaterial.uniforms.uTime.value = time;
      cloudMaterial.uniforms.uAspect.value = THREE.MathUtils.clamp(camera.aspect / 1.7, 0, 1);
      cloudMaterial.uniforms.uLight.value = lightMode ? 1 : 0;
      cloudMaterial.uniforms.uOpacity.value = amount * (lightMode ? 0.30 : 0.44);
      starMaterial.uniforms.uExtent.value.set(starHeight * camera.aspect, starHeight);
      starMaterial.uniforms.uOpacity.value = amount * 0.64;
      starMaterial.uniforms.uTime.value = time;
      starMaterial.uniforms.uDpr.value = dpr;
      starGeometry.setDrawRange(0, lightMode ? 360 : STAR_COUNT);
    },
    dispose() {
      scene.remove(atmosphere);
      cloudGeometry.dispose();
      cloudMaterial.dispose();
      starGeometry.dispose();
      starMaterial.dispose();
      noiseTexture.dispose();
    },
  };
}
