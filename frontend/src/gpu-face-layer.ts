import * as THREE from "three";
import type { makeHeadTransform } from "./head-motion.ts";

const faceVertexShader = /* glsl */ `
  attribute vec3 aColor;
  attribute float aHalo;
  attribute float aPhase;
  attribute float aCenterGain;

  uniform float uTime;
  uniform float uSpeech;
  uniform float uSpeechKick;
  uniform vec4 uShockR;
  uniform vec4 uShockA;
  uniform float uReduced;
  uniform float uIsJinx;
  uniform float uAuraOpacity;
  uniform float uBrightness;
  uniform float uPointSize;
  uniform float uScale;

  uniform float uHeadSway;
  uniform float uHeadNod;
  uniform float uHeadYawSin;
  uniform float uHeadYawCos;
  uniform float uHeadPitchSin;
  uniform float uHeadPitchCos;
  uniform float uHeadTiltSin;
  uniform float uHeadTiltCos;

  varying vec3 vColor;

  void main() {
    vec3 p = position;
    float hitGlow = 0.0;
    float sizeBoost = 1.0;

    float shockSum = uShockA.x + uShockA.y + uShockA.z + uShockA.w;
    if (uReduced < 0.5 && (uSpeech > 0.005 || uSpeechKick > 0.005 || shockSum > 0.005)) {
      vec2 dv = vec2(p.x, p.y - 5.2);
      float dist = length(dv);
      if (dist < 6.8) {
        vec2 nDir = dv / max(dist, 0.08);
        vec2 tDir = vec2(-nDir.y, nDir.x);
        // Contido estritamente dentro do centro do rosto (nunca ultrapassa bochechas/queixo)
        float outerFade = 1.0 - smoothstep(3.4, 6.6, dist);
        float dispR = 0.0;
        float dispT = 0.0;
        float dispZ = 0.0;

        // Modelo B calibrado: ondas gravitacionais lentas, compactas e suaves sincronizadas à voz
        if (uShockA.x > 0.005) {
          float d0 = dist - uShockR.x;
          float b0 = exp(-(d0 * d0) / 1.05) * uShockA.x * outerFade;
          float s0 = sin(clamp(d0 / 1.25, -1.0, 1.0) * 3.14159265);
          dispR += s0 * b0 * 0.78;
          dispT += cos(uTime * 3.6 + dist * 1.35) * b0 * 0.22;
          dispZ += b0 * 0.65;
          hitGlow += b0;
        }
        if (uShockA.y > 0.005) {
          float d1 = dist - uShockR.y;
          float b1 = exp(-(d1 * d1) / 1.05) * uShockA.y * outerFade;
          float s1 = sin(clamp(d1 / 1.25, -1.0, 1.0) * 3.14159265);
          dispR += s1 * b1 * 0.78;
          dispT += cos(uTime * 3.6 + dist * 1.35 + 1.2) * b1 * 0.22;
          dispZ += b1 * 0.65;
          hitGlow += b1;
        }
        if (uShockA.z > 0.005) {
          float d2 = dist - uShockR.z;
          float b2 = exp(-(d2 * d2) / 1.05) * uShockA.z * outerFade;
          float s2 = sin(clamp(d2 / 1.25, -1.0, 1.0) * 3.14159265);
          dispR += s2 * b2 * 0.78;
          dispT += cos(uTime * 3.6 + dist * 1.35 + 2.4) * b2 * 0.22;
          dispZ += b2 * 0.65;
          hitGlow += b2;
        }
        if (uShockA.w > 0.005) {
          float d3 = dist - uShockR.w;
          float b3 = exp(-(d3 * d3) / 1.05) * uShockA.w * outerFade;
          float s3 = sin(clamp(d3 / 1.25, -1.0, 1.0) * 3.14159265);
          dispR += s3 * b3 * 0.78;
          dispT += cos(uTime * 3.6 + dist * 1.35 + 3.6) * b3 * 0.22;
          dispZ += b3 * 0.65;
          hitGlow += b3;
        }

        // Respiração elástica suave no miolo central da voz (para junto com a voz)
        if (dist < 3.8 && (uSpeech > 0.005 || uSpeechKick > 0.005)) {
          float innerEnv = exp(-(dist * dist) / 5.5) * outerFade;
          float elastic = innerEnv * (uSpeechKick * 0.28 + uSpeech * 0.16);
          float microRip = sin(dist * 2.1 - uTime * 6.5) * innerEnv * uSpeech * 0.22;
          dispR += elastic + microRip;
          dispZ += elastic * 0.55;
          hitGlow += innerEnv * (uSpeech * 0.34 + uSpeechKick * 0.24);
        }

        p.x += nDir.x * dispR + tDir.x * dispT;
        p.y += nDir.y * dispR + tDir.y * dispT;
        p.z += dispZ;
        sizeBoost = 1.0 + clamp(hitGlow * 0.24, 0.0, 0.36);
      }
    }

    vec3 lp = p;

    if (lp.y > -10.0) {
      float hu = min(1.0, (lp.y + 10.0) / 9.0);
      float w = hu * hu * (3.0 - 2.0 * hu);
      float rx = lp.x * uHeadYawCos + lp.z * uHeadYawSin;
      float rz = lp.z * uHeadYawCos - lp.x * uHeadYawSin;
      float py = (lp.y + 4.0) * uHeadPitchCos - rz * uHeadPitchSin;
      float pz = (lp.y + 4.0) * uHeadPitchSin + rz * uHeadPitchCos;
      float tx = rx * uHeadTiltCos - py * uHeadTiltSin + uHeadSway;
      float ty = rx * uHeadTiltSin + py * uHeadTiltCos - 4.0 + uHeadNod;
      lp = mix(lp, vec3(tx, ty, pz), w);
    }

    if (aHalo > 0.005) {
      float w1 = 0.55 + mod(aPhase, 0.35);
      float w2 = 0.45 + mod(aPhase * 1.618, 0.28);
      float w3 = 0.65 + mod(aPhase * 2.718, 0.38);
      float phX = aPhase * 6.2831853;
      float phY = aPhase * 3.1415926 + 1.25;
      float phZ = aPhase * 4.7123889 + 2.50;
      float breath = 0.85 + 0.15 * sin(uTime * 1.5 + aPhase * 2.0);
      float baseAmp = aHalo * 0.55 * breath * (1.0 + uSpeech * 0.45);
      lp.x += sin(uTime * w1 + phX) * baseAmp * 0.85;
      lp.y += cos(uTime * w2 + phY) * baseAmp * 1.10;
      lp.z += sin(uTime * w3 + phZ) * baseAmp * 0.70;
    } else if (uIsJinx < 0.5) {
      lp.x += sin(uTime * 1.5 + aPhase) * 0.012;
      lp.y += cos(uTime * 1.2 + aPhase) * 0.012;
      lp.z += sin(uTime * 1.8 + aPhase) * 0.025;
    }

    float gain = 1.0 - 0.65 * aCenterGain * (1.0 - uAuraOpacity);
    float twinkle = aHalo > 0.01 ? (1.0 + aHalo * 0.22 * sin(uTime * 2.8 + aPhase * 9.42)) : 1.0;
    vec3 baseCol = aColor * (gain * twinkle * uBrightness * (1.0 + hitGlow * 0.78));
    vec3 prismAccent = mix(vec3(0.14, 0.94, 1.0), vec3(0.72, 0.56, 1.0), uIsJinx);
    float prismMix = clamp(hitGlow * 0.44, 0.0, 0.56);
    vColor = mix(baseCol, prismAccent * (uBrightness * (1.10 + hitGlow * 0.48)), prismMix);

    vec4 mvPosition = modelViewMatrix * vec4(lp, 1.0);
    gl_Position = projectionMatrix * mvPosition;
    gl_PointSize = max(1.0, uPointSize * sizeBoost * (uScale / max(1.0, -mvPosition.z)));
  }
`;

const coreFragmentShader = /* glsl */ `
  uniform float uOpacity;
  varying vec3 vColor;
  void main() {
    gl_FragColor = vec4(vColor, uOpacity);
    #include <colorspace_fragment>
  }
`;

const glowFragmentShader = /* glsl */ `
  uniform sampler2D uMap;
  uniform float uOpacity;
  varying vec3 vColor;
  void main() {
    vec4 tex = texture2D(uMap, gl_PointCoord);
    float alpha = tex.a * uOpacity;
    if (alpha < 0.004) discard;
    gl_FragColor = vec4(tex.rgb * vColor, alpha);
    #include <colorspace_fragment>
  }
`;

export interface GpuFaceUpdateParams {
  visible: boolean;
  activeCount: number;
  time: number;
  speechPower: number;
  speechKick?: number;
  shockRadii?: [number, number, number, number];
  shockAmps?: [number, number, number, number];
  reducedMotion: boolean;
  isJinx: boolean;
  auraOpacity: number;
  drawingBufferHeight: number;
  headPose: ReturnType<typeof makeHeadTransform>;
  enableGlowPass: boolean;
}

/**
 * Camada isolada 100% acelerada em GPU para o busto assentado no Modo Rosto.
 * Elimina o loop de 60.000 partículas na CPU e o envio de 1,44 MB/quadro para a placa de vídeo.
 */
export function createGpuFaceLayer(scene: THREE.Scene, auraTexture: THREE.Texture, maxParticles: number) {
  const geo = new THREE.BufferGeometry();
  const posArr = new Float32Array(maxParticles * 3);
  const colArr = new Float32Array(maxParticles * 3);
  const haloArr = new Float32Array(maxParticles);
  const phaseArr = new Float32Array(maxParticles);
  const centerGainArr = new Float32Array(maxParticles);

  const posAttr = new THREE.BufferAttribute(posArr, 3);
  const colAttr = new THREE.BufferAttribute(colArr, 3);
  const haloAttr = new THREE.BufferAttribute(haloArr, 1);
  const phaseAttr = new THREE.BufferAttribute(phaseArr, 1);
  const centerGainAttr = new THREE.BufferAttribute(centerGainArr, 1);

  geo.setAttribute("position", posAttr);
  geo.setAttribute("aColor", colAttr);
  geo.setAttribute("aHalo", haloAttr);
  geo.setAttribute("aPhase", phaseAttr);
  geo.setAttribute("aCenterGain", centerGainAttr);
  geo.setDrawRange(0, 0);

  const sharedUniforms = {
    uTime: { value: 0 },
    uSpeech: { value: 0 },
    uSpeechKick: { value: 0 },
    uShockR: { value: new THREE.Vector4(0, 0, 0, 0) },
    uShockA: { value: new THREE.Vector4(0, 0, 0, 0) },
    uReduced: { value: 0 },
    uIsJinx: { value: 0 },
    uAuraOpacity: { value: 0.6 },
    uBrightness: { value: 1.0 },
    uScale: { value: 450 },
    uHeadSway: { value: 0 },
    uHeadNod: { value: 0 },
    uHeadYawSin: { value: 0 },
    uHeadYawCos: { value: 1 },
    uHeadPitchSin: { value: 0 },
    uHeadPitchCos: { value: 1 },
    uHeadTiltSin: { value: 0 },
    uHeadTiltCos: { value: 1 },
  };

  const coreMat = new THREE.ShaderMaterial({
    uniforms: {
      ...sharedUniforms,
      uPointSize: { value: 0.15 },
      uOpacity: { value: 1.0 },
    },
    vertexShader: faceVertexShader,
    fragmentShader: coreFragmentShader,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const glowMat = new THREE.ShaderMaterial({
    uniforms: {
      ...sharedUniforms,
      uPointSize: { value: 0.46 },
      uOpacity: { value: 0.25 },
      uMap: { value: auraTexture },
    },
    vertexShader: faceVertexShader,
    fragmentShader: glowFragmentShader,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: false,
  });

  const corePoints = new THREE.Points(geo, coreMat);
  corePoints.name = "gpu-face-core";
  corePoints.frustumCulled = false;
  corePoints.visible = false;

  const glowPoints = new THREE.Points(geo, glowMat);
  glowPoints.name = "gpu-face-glow";
  glowPoints.frustumCulled = false;
  glowPoints.visible = false;

  const group = new THREE.Group();
  group.name = "gpu-face-layer";
  group.visible = false;
  group.add(corePoints, glowPoints);
  scene.add(group);

  let uploaded = false;

  return {
    uploadBust(
      positions: Float32Array,
      colors: Float32Array,
      haloWeights: Float32Array,
      phases: Float32Array,
      centerGains: Float32Array,
      count: number,
    ) {
      const safeCount = Math.min(maxParticles, count);
      posArr.set(positions.subarray(0, safeCount * 3));
      colArr.set(colors.subarray(0, safeCount * 3));
      haloArr.set(haloWeights.subarray(0, safeCount));
      phaseArr.set(phases.subarray(0, safeCount));
      centerGainArr.set(centerGains.subarray(0, safeCount));
      posAttr.needsUpdate = true;
      colAttr.needsUpdate = true;
      haloAttr.needsUpdate = true;
      phaseAttr.needsUpdate = true;
      centerGainAttr.needsUpdate = true;
      uploaded = true;
    },
    isReady() {
      return uploaded;
    },
    update(params: GpuFaceUpdateParams) {
      const show = params.visible && uploaded;
      group.visible = show;
      corePoints.visible = show;
      glowPoints.visible = show && params.enableGlowPass;
      if (!show) return;

      geo.setDrawRange(0, Math.min(maxParticles, params.activeCount));

      sharedUniforms.uTime.value = params.time;
      sharedUniforms.uSpeech.value = params.speechPower;
      sharedUniforms.uSpeechKick.value = params.speechKick ?? 0;
      const sr = params.shockRadii;
      const sa = params.shockAmps;
      if (sr && sa) {
        sharedUniforms.uShockR.value.set(sr[0], sr[1], sr[2], sr[3]);
        sharedUniforms.uShockA.value.set(sa[0], sa[1], sa[2], sa[3]);
      } else {
        sharedUniforms.uShockR.value.set(0, 0, 0, 0);
        sharedUniforms.uShockA.value.set(0, 0, 0, 0);
      }
      sharedUniforms.uReduced.value = params.reducedMotion ? 1 : 0;
      sharedUniforms.uIsJinx.value = params.isJinx ? 1 : 0;
      sharedUniforms.uAuraOpacity.value = params.auraOpacity;
      sharedUniforms.uScale.value = Math.max(1, params.drawingBufferHeight * 0.5);

      sharedUniforms.uHeadSway.value = params.headPose.sway;
      sharedUniforms.uHeadNod.value = params.headPose.nod;
      sharedUniforms.uHeadYawSin.value = params.headPose.yawSin;
      sharedUniforms.uHeadYawCos.value = params.headPose.yawCos;
      sharedUniforms.uHeadPitchSin.value = params.headPose.pitchSin;
      sharedUniforms.uHeadPitchCos.value = params.headPose.pitchCos;
      sharedUniforms.uHeadTiltSin.value = params.headPose.tiltSin;
      sharedUniforms.uHeadTiltCos.value = params.headPose.tiltCos;

      // Compensa a menor densidade de partículas nos perfis Balanceado/PC Fraco para que o ULTRON e a Jinx
      // mantenham sempre o mesmo brilho forte e marcante em todas as configurações do painel.
      const safeActive = Math.min(maxParticles, Math.max(1, params.activeCount));
      const densityRatio = Math.min(1, Math.max(0.28, safeActive / 55000));
      const densityDeficit = 1 - densityRatio;
      sharedUniforms.uBrightness.value = 1.0 + densityDeficit * 0.68;

      const baseSize = params.isJinx ? 0.17 : 0.15;
      coreMat.uniforms.uPointSize.value = baseSize + densityDeficit * 0.055;
      coreMat.uniforms.uOpacity.value = 1.0;

      glowMat.uniforms.uPointSize.value = 0.46 + densityDeficit * 0.16;
      glowMat.uniforms.uOpacity.value = (params.isJinx ? 0.33 : 0.25) + densityDeficit * 0.14;
    },
    dispose() {
      scene.remove(group);
      geo.dispose();
      coreMat.dispose();
      glowMat.dispose();
    },
  };
}
