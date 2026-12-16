import * as THREE from 'three';
import type { BustSilhouetteMask } from './bust-reference.ts';
import { createBlueFilamentNetwork, type BlueFilamentUniforms } from './blue-filament-net.ts';

export type FaceBackdropMode = 'waves' | 'mountains';

// Three independent ranges. Coordinates are world-space: all geometry is
// behind the bust, and the far range is genuinely farther from the camera.
const START_Z = [18, 62, 118];
const DEPTH = [34, 44, 56];
// Margem para a deriva dos vértices no shader.
export const LANDSCAPE_FAR_Z = -Math.max(...START_Z.map((start, i) => start + DEPTH[i])) - 2;
const WAVE_BG_Z = -135;
const WAVE_IMG_ASPECT = 1672 / 941;
const AMPLITUDE = [36, 51, 75];
const PEAK_X = [43, 66, 99];
const clamp01 = (v:number) => Math.max(0, Math.min(1,v));

function terrainHeight(x:number, t:number, band:number) {
  const side=Math.abs(x), phase=band*1.73+(x<0?1.1:0);
  const center=PEAK_X[band]+Math.sin(t*5+phase)*6;
  const envelope=Math.exp(-(((side-center)/(19+band*8))**2))
    + .62*Math.exp(-(((side-center-38-band*9)/(17+band*7))**2));
  const crestT=.49+Math.sin(x*.049+phase)*.16+Math.sin(x*.11-phase)*.035;
  const ridge=Math.exp(-(((t-crestT)/(.22+band*.025))**2));
  const detail=Math.sin(x*.34+t*16+phase)*1.35
    +Math.sin(x*.77-t*23+phase)*.64+Math.sin(x*1.51+t*47)*.28;
  const cut=1-.20*Math.abs(Math.sin(x*.15-t*8+phase));
  return -29+band*2.7 + AMPLITUDE[band]*envelope*ridge*cut
    +detail*envelope*(.3+ridge)*1.5 +Math.sin(x*.09+t*8)*1.2;
}

// Retained public sampler for motion/regression checks; rendering uses the
// same static terrain with the bounded wave displacement evaluated on the GPU.
export function mountainHeight(x:number, layer:number, time:number, motion=1, speech=0) {
  return terrainHeight(x,.49+layer*.002,0)
    +Math.sin(time*.72+x*.09+layer*.25)*(1.3+speech*.35)*motion;
}

const vertexShader = /* glsl */`
  attribute vec3 terrainInfo;
  uniform float uTime, uMotion, uSpeech, uKind;
  varying vec3 vWorld, vNormal, vInfo;
  void main() {
    vec3 p=position;
    // Slower and smaller in the distance. No CPU vertex uploads per frame.
    float scale=1.0-terrainInfo.y*.35;
    p.y+=sin(uTime*.72+p.x*.09+p.z*.085)*(1.3+uSpeech*.35)*uMotion*scale;
    p.y+=sin(uTime*.31-p.x*.043+p.z*.12)*.38*uMotion;
    if(uKind>1.5) {
      float drift=sin(terrainInfo.z*37.0+uTime*.65);
      p.y+=(.4+drift*.22)*uMotion;
      p.x+=cos(terrainInfo.z*19.0+uTime*.38)*.23*uMotion;
    }
    if(uKind>3.5) {
      p.x+=sin(uTime*.28+terrainInfo.z*41.0)*1.7*uMotion;
      p.y+=sin(uTime*.41+terrainInfo.z*23.0)*1.1*uMotion;
      p.z+=cos(uTime*.23+terrainInfo.z*31.0)*1.4*uMotion;
    }
    // Lift wires/sparks slightly toward the camera to avoid z-fighting.
    p.z+=uKind*.09;
    vWorld=p; vNormal=normal; vInfo=terrainInfo;
    vec4 mv=modelViewMatrix*vec4(p,1.0);
    gl_Position=projectionMatrix*mv;
    gl_PointSize=clamp((1.8+terrainInfo.z*2.3)*120.0/max(40.0,-mv.z),.8,4.8);
    if(uKind>2.5 && uKind<3.5) gl_PointSize*=4.0;
    if(uKind>3.5) gl_PointSize=clamp(gl_PointSize*1.25,1.2,4.0);
  }
`;

const fragmentShader = /* glsl */`
  uniform float uTime, uVisibility, uStarVisibility, uSpeech, uPink, uKind;
  varying vec3 vWorld, vNormal, vInfo;
  void main() {
    float vis = uKind > 3.5 ? uStarVisibility : uVisibility;
    float edge=1.0-smoothstep(118.0,145.0,abs(vWorld.x));
    float floorFade=smoothstep(-30.0,-21.0,vWorld.y);
    float visibility=edge*floorFade*vis;
    if(visibility<.008) discard;
    vec3 blood=vec3(.70,.13,.13), pink=vec3(1.0,.12,.48);
    vec3 base=mix(blood,pink,uPink);
    vec3 hot=mix(vec3(1.0,.48,.48),vec3(1.0,.70,.88),uPink);
    float depth=mix(1.0,.48,vInfo.y);
    float slope=.3+.7*max(0.0,dot(normalize(vNormal),normalize(vec3(-.45,1.0,.6))));
    float crest=clamp(vInfo.x,0.0,1.0);
    float wave=pow(max(0.0,cos(vWorld.x*.071+vWorld.z*.11-uTime*1.18)),18.0);
    float vein=pow(max(0.0,cos(vWorld.x*.09-vWorld.z*.34+sin(vWorld.x*.06)*2.0)),16.0);
    float energy=wave*(.22+crest*.85)+vein*(.10+wave*.8);
    if(uKind<.5) {
      // Dark, depth-writing slopes occlude the range behind them. This is
      // a surface, not an image plane or an additive stack of contour lines.
      vec3 shade=base*(.009+.026*slope)*depth;
      gl_FragColor=vec4(shade,visibility*.94);
    } else if(uKind<1.5) {
      float grain=.65+.35*abs(sin(vWorld.x*3.7+vWorld.z*2.1));
      float light=(.10+crest*1.85)*slope*depth*grain;
      vec3 color=base*light+hot*energy*(.45+crest*1.7)*depth*(1.0+uSpeech*.2);
      gl_FragColor=vec4(color,visibility*.85);
    } else {
      float radius=length(gl_PointCoord-vec2(.5));
      if(radius>.5) discard;
      float circle=1.0-smoothstep(.12,.5,radius);
      float sparkle=.42+.58*pow(max(0.0,sin(vInfo.z*59.0+uTime*.8)),8.0);
      vec3 color=base*(.3+crest*1.4)*depth* sparkle + hot*energy*1.6*depth;
      if(uKind>3.5) {
        float twinkle=.38+.62*pow(.5+.5*sin(uTime*(.65+vInfo.z)+vInfo.z*59.0),3.0);
        gl_FragColor=vec4(mix(base,hot,.36)*1.6,visibility*circle*twinkle);
      } else if(uKind>2.5) {
        float glow=exp(-radius*radius*18.0)*(1.0-smoothstep(.35,.5,radius));
        gl_FragColor=vec4(base*(.4+crest)+hot*energy,visibility*glow*.32*depth);
      } else {
        gl_FragColor=vec4(color*1.35,visibility*circle*.9);
      }
    }
  }
`;

const waveVertexShader = /* glsl */`
  varying vec2 vUv;
  varying vec3 vWorldPos;
  void main() {
    vUv = uv;
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vWorldPos = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

const waveFragmentShader = /* glsl */`
  uniform sampler2D uTex, uSilhouette;
  uniform float uHasTex, uHasSilhouette, uBustWorldW, uTime, uVisibility, uReveal, uSpeech, uSpeechKick, uPink, uMotion, uViewAspect, uImgAspect, uWaveWeight;
  uniform vec4 uHeadPose;
  varying vec2 vUv;
  varying vec3 vWorldPos;

  vec2 coverUv(vec2 uv, float viewAspect, float imgAspect) {
    vec2 outUv = uv;
    if (viewAspect > imgAspect) {
      float scaleY = viewAspect / imgAspect;
      outUv.y = uv.y / scaleY;
    } else {
      float scaleX = imgAspect / viewAspect;
      outUv.x = (uv.x - 0.5) / scaleX + 0.5;
    }
    return outUv;
  }

  float sampleBustOcclusion() {
    if (uHasSilhouette < 0.5) return 0.0;
    float denom = cameraPosition.z - vWorldPos.z;
    if (denom <= 0.001) return 0.0;
    float tBust = cameraPosition.z / denom;
    vec2 p = cameraPosition.xy + tBust * (vWorldPos.xy - cameraPosition.xy);

    // Undo subtle head gaze/tilt above the collarbones so mask tracks the moving head cleanly.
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
    // Clamp down through -27..-35 so desktop meets bottom cleanly while portrait releases smoothly below the torso.
    float v = clamp((p.y + 27.0) / 54.0, 0.0, 1.0);
    float sil = texture2D(uSilhouette, vec2(u, v)).r;
    float bottomRelease = smoothstep(-35.0, -25.5, p.y);
    return smoothstep(0.08, 0.85, sil) * bottomRelease;
  }

  void main() {
    float activeAlpha = uWaveWeight * uHasTex;
    if (activeAlpha < 0.005 || uReveal < 0.004) discard;

    // Gentle vertical settle during entrance while keeping the settled PNG static.
    float settleY = -0.032 * pow(1.0 - uReveal, 2.0) * step(0.001, uMotion);
    vec2 mapped = coverUv(vUv, uViewAspect, uImgAspect);
    mapped.y += settleY;
    if (mapped.x < 0.0 || mapped.x > 1.0 || mapped.y < 0.0 || mapped.y > 1.0) discard;

    vec3 texColor = texture2D(uTex, clamp(mapped, 0.001, 0.999)).rgb;

    // Preserve the cosmic cloud behind the center & upper sky by suppressing pure-black background.
    float luma = max(texColor.r, max(texColor.g, texColor.b));
    float wavePresence = smoothstep(0.014, 0.11, luma);
    if (wavePresence < 0.005) discard;

    // Animated emergence: sweeps smoothly outward from center horizon and upward into crests.
    float centerDist = abs(vUv.x - 0.5) * 2.0;
    float emergenceCoord = centerDist * 0.60 + vUv.y * 0.40;
    float front = uReveal * 1.32;
    float revealMask = smoothstep(front, front - 0.36, emergenceCoord);

    // Radiant wavefront flash kissing the emerging horizon boundary.
    float waveEdge = exp(-pow((emergenceCoord - (front - 0.14)) / 0.12, 2.0));
    float entranceFlash = waveEdge * (1.0 - smoothstep(0.84, 1.0, uReveal)) * step(0.001, uMotion);

    float sideFade = 1.0 - smoothstep(0.88, 1.0, abs(vUv.x - 0.5) * 2.0);
    float topFade = 1.0 - smoothstep(0.78, 0.98, vUv.y);
    float bustOcc = sampleBustOcclusion() * smoothstep(0.24, 0.90, uVisibility);
    float mask = wavePresence * revealMask * sideFade * topFade * activeAlpha * uReveal * (1.0 - bustOcc);
    if (mask < 0.004) discard;

    float pulse = 1.0 + uMotion * (0.045 * sin(uTime * 1.15) + uSpeech * 0.16);
    float intensityScale = mix(0.82, 1.08, uMotion);
    vec3 glowTint = mix(vec3(1.0, 0.85, 0.48), vec3(1.0, 0.52, 0.88), uPink);

    vec3 finalColor = texColor * pulse * intensityScale + glowTint * luma * entranceFlash * 0.65;
    gl_FragColor = vec4(finalColor * mask, mask);
    #include <colorspace_fragment>
  }
`;

/** Fixed terrain buffers, three depth-separated ranges, sparse stars, and switchable cosmic wave PNG backdrop. */
export function createEnergyLandscape(scene:THREE.Scene) {
  const rows=60,columns=280,perBand=rows*columns,count=perBand*3;
  const positions=new Float32Array(count*3),info=new Float32Array(count*3);
  const faces:number[]=[],wires:number[]=[],glowIndices:number[]=[];
  for(let band=0;band<3;band++) for(let row=0;row<rows;row++) for(let col=0;col<columns;col++) {
    const index=band*perBand+row*columns+col,i=index*3;
    const x=(col/(columns-1)-.5)*290,t=row/(rows-1);
    const y=terrainHeight(x,t,band);
    positions[i]=x; positions[i+1]=y; positions[i+2]=-START_Z[band]-t*DEPTH[band];
    const curvature=Math.max(0,2*y-terrainHeight(x-1.2,t,band)-terrainHeight(x+1.2,t,band));
    info[i]=clamp01((y+26-band*2.7)/AMPLITUDE[band]*.9+curvature*.25);
    info[i+1]=band/2;
    info[i+2]=(Math.sin(index*12.9898+78.233)*43758.5453)%1;
    info[i+2]=Math.abs(info[i+2]);
    if(info[i]>.22 && info[i+2]>.70) glowIndices.push(index);
    if(col<columns-1) wires.push(index,index+1);
    // A sparse cross-slope weave gives the eyes perspective cues without
    // turning the landscape into a uniform bright rectangular wireframe.
    if(row<rows-1 && col%5===0) wires.push(index,index+columns);
    if(row<rows-1 && col<columns-1) {
      const next=index+columns;
      faces.push(index,index+1,next,index+1,next+1,next);
    }
  }
  const terrain=new THREE.BufferGeometry();
  terrain.setAttribute('position',new THREE.BufferAttribute(positions,3));
  terrain.setAttribute('terrainInfo',new THREE.BufferAttribute(info,3));
  terrain.setIndex(faces);terrain.computeVertexNormals();
  const lineGeo=new THREE.BufferGeometry(),dustGeo=new THREE.BufferGeometry(),glowGeo=new THREE.BufferGeometry();
  for(const name of ['position','normal','terrainInfo']) {
    lineGeo.setAttribute(name,terrain.getAttribute(name));
    dustGeo.setAttribute(name,terrain.getAttribute(name));
    glowGeo.setAttribute(name,terrain.getAttribute(name));
  }
  lineGeo.setIndex(wires);glowGeo.setIndex(glowIndices);
  // A sparse sky above each actual crest, not another copy of the surface dust.
  const starPositions:number[]=[],starInfo:number[]=[],starNormals:number[]=[],starCrests:number[]=[];
  for(let band=0;band<3;band++) for(let n=0;n<260;n++) {
    const seed=(n*.61803398875+band*.317)%1;
    const x=(n%2===0?-1:1)*(30+((n*.754877666+band*.21)%1)*104);
    let crest=-Infinity,crestT=.5;
    for(let row=0;row<60;row++) {
      const t=row/59,height=terrainHeight(x,t,band);
      if(height>crest){crest=height;crestT=t;}
    }
    starPositions.push(x,crest+5+seed*seed*17,-START_Z[band]-crestT*DEPTH[band]);
    starInfo.push(.7,band/2,seed);starNormals.push(0,1,0);starCrests.push(crest);
  }
  const starGeo=new THREE.BufferGeometry();
  starGeo.setAttribute('position',new THREE.Float32BufferAttribute(starPositions,3));
  starGeo.setAttribute('terrainInfo',new THREE.Float32BufferAttribute(starInfo,3));
  starGeo.setAttribute('normal',new THREE.Float32BufferAttribute(starNormals,3));
  starGeo.setAttribute('crestHeight',new THREE.Float32BufferAttribute(starCrests,1));
  const shared={uTime:{value:0},uVisibility:{value:0},uStarVisibility:{value:0},uMotion:{value:0},uSpeech:{value:0},uPink:{value:0}};
  const material=(kind:number)=>new THREE.ShaderMaterial({vertexShader,fragmentShader,
    uniforms:{...shared,uKind:{value:kind}},transparent:true,depthWrite:kind===0,
    depthTest:true,side:THREE.DoubleSide,blending:kind===0?THREE.NormalBlending:THREE.AdditiveBlending});
  const surface=new THREE.Mesh(terrain,material(0));
  const lines=new THREE.LineSegments(lineGeo,material(1));
  const dust=new THREE.Points(dustGeo,material(2));
  const glow=new THREE.Points(glowGeo,material(3));
  const stars=new THREE.Points(starGeo,material(4));
  stars.name='landscape-stars';stars.renderOrder=4;
  // Surface first, then particles of the character and the glowing terrain.
  surface.renderOrder=-2;lines.renderOrder=1;dust.renderOrder=2;glow.renderOrder=3;
  const mountainObjects=[surface,lines,dust,glow];
  const allTerrainObjects=[surface,lines,dust,glow,stars];
  allTerrainObjects.forEach(o=>{o.frustumCulled=false;o.visible=false;scene.add(o);});

  // ── Cosmic Wave Static PNG Backdrop (ULTRON & Jinx) ──
  let backdropMode: FaceBackdropMode = 'waves';
  let waveWeight = 1.0;
  let lastUpdateTime = -1;
  let eloTexReady = false;
  let jinxTexReady = false;
  const fallbackTex = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1, THREE.RGBAFormat);
  fallbackTex.needsUpdate = true;
  let silhouetteTex: THREE.DataTexture | null = null;
  let eloTexture: THREE.Texture = fallbackTex;
  let jinxTexture: THREE.Texture = fallbackTex;

  if (typeof window !== 'undefined') {
    const loader = new THREE.TextureLoader();
    const configureTex = (tex: THREE.Texture) => {
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      tex.wrapS = THREE.ClampToEdgeWrapping;
      tex.wrapT = THREE.ClampToEdgeWrapping;
      tex.generateMipmaps = false;
      tex.needsUpdate = true;
    };
    loader.load('/elo-waves-bg.png', (tex) => {
      configureTex(tex);
      eloTexture = tex;
      eloTexReady = true;
      blueNet.buildFromImage(tex.image as CanvasImageSource | undefined);
    }, undefined, () => { eloTexReady = false; });
    loader.load('/jinx-waves-bg.png', (tex) => {
      configureTex(tex);
      jinxTexture = tex;
      jinxTexReady = true;
      jinxNet.buildFromImage(tex.image as CanvasImageSource | undefined);
    }, undefined, () => { jinxTexReady = false; });
  }

  const waveGeometry = new THREE.PlaneGeometry(1, 1);
  const waveMaterial = new THREE.ShaderMaterial({
    vertexShader: waveVertexShader,
    fragmentShader: waveFragmentShader,
    uniforms: {
      uTex: { value: fallbackTex },
      uSilhouette: { value: fallbackTex },
      uHasTex: { value: 0 },
      uHasSilhouette: { value: 0 },
      uBustWorldW: { value: 81 },
      uTime: { value: 0 },
      uVisibility: { value: 0 },
      uReveal: { value: 0 },
      uSpeech: { value: 0 },
      uSpeechKick: { value: 0 },
      uPink: { value: 0 },
      uMotion: { value: 0.82 },
      uViewAspect: { value: 16 / 9 },
      uImgAspect: { value: WAVE_IMG_ASPECT },
      uWaveWeight: { value: 1.0 },
      uHeadPose: { value: new THREE.Vector4(0, 0, 0, 0) },
      uPlaneSize: { value: new THREE.Vector2(180, 100) },
      uDpr: { value: 1 },
    },
    transparent: true,
    depthWrite: false,
    depthTest: true,
    blending: THREE.AdditiveBlending,
  });
  const blueNet = createBlueFilamentNetwork(scene, waveMaterial.uniforms as unknown as BlueFilamentUniforms, WAVE_BG_Z, { targetPink: 0, includeMagenta: false });
  const jinxNet = createBlueFilamentNetwork(scene, waveMaterial.uniforms as unknown as BlueFilamentUniforms, WAVE_BG_Z, { targetPink: 1, includeMagenta: true });
  const waveMesh = new THREE.Mesh(waveGeometry, waveMaterial);
  waveMesh.name = 'landscape-waves-backdrop';
  waveMesh.position.z = WAVE_BG_Z;
  waveMesh.renderOrder = -2;
  waveMesh.frustumCulled = false;
  waveMesh.visible = false;
  scene.add(waveMesh);

  return {
    setBustSilhouette(mask: BustSilhouetteMask | null) {
      if (!mask || !mask.data || mask.width < 2 || mask.height < 2) {
        waveMaterial.uniforms.uHasSilhouette.value = 0;
        waveMaterial.uniforms.uSilhouette.value = fallbackTex;
        return;
      }
      if (silhouetteTex) silhouetteTex.dispose();
      silhouetteTex = new THREE.DataTexture(mask.data, mask.width, mask.height, THREE.RGBAFormat);
      silhouetteTex.minFilter = THREE.LinearFilter;
      silhouetteTex.magFilter = THREE.LinearFilter;
      silhouetteTex.wrapS = THREE.ClampToEdgeWrapping;
      silhouetteTex.wrapT = THREE.ClampToEdgeWrapping;
      silhouetteTex.needsUpdate = true;
      waveMaterial.uniforms.uSilhouette.value = silhouetteTex;
      waveMaterial.uniforms.uBustWorldW.value = mask.worldWidth;
      waveMaterial.uniforms.uHasSilhouette.value = 1;
    },
    setBackdropMode(mode: FaceBackdropMode) {
      backdropMode = mode === 'mountains' ? 'mountains' : 'waves';
    },
    getBackdropMode(): FaceBackdropMode {
      return backdropMode;
    },
    update(
      time:number,
      visibility:number,
      speech:number,
      pink=false,
      motion=.82,
      camera?: THREE.PerspectiveCamera,
      headMotionPose?: { yaw: number; tilt: number; pitch: number },
      _speechKick?: number, // Retained for callers of the shared animation interface.
    ) {
      const vis = clamp01(visibility);
      const targetWaveWeight = backdropMode === 'waves' ? 1.0 : 0.0;
      if (motion <= 0 || lastUpdateTime < 0) {
        waveWeight = targetWaveWeight;
      } else {
        const dt = Math.min(0.1, Math.max(0, time - lastUpdateTime));
        const fadeStep = dt > 0 ? 1 - Math.exp(-dt * 7.5) : 0.0;
        waveWeight += (targetWaveWeight - waveWeight) * fadeStep;
        if (Math.abs(targetWaveWeight - waveWeight) < 0.003) waveWeight = targetWaveWeight;
      }
      lastUpdateTime = time;

      const mountainWeight = 1.0 - waveWeight;
      const mountainVis = vis * mountainWeight;
      const waveActive = vis > 0.005 && waveWeight > 0.005;

      stars.visible = vis > 0.005;
      mountainObjects.forEach(o => { o.visible = mountainVis > 0.005; });
      waveMesh.visible = waveActive;
      blueNet.updateVisibility(waveActive && !pink);
      jinxNet.updateVisibility(waveActive && pink);

      if (vis <= 0.005) return;

      shared.uTime.value = motion > 0 ? time : 0;
      shared.uVisibility.value = mountainVis;
      shared.uStarVisibility.value = vis;
      shared.uMotion.value = clamp01(motion);
      shared.uSpeech.value = clamp01(speech);
      shared.uPink.value = pink ? 1 : 0;

      if (waveActive) {
        const aspect = camera ? Math.max(0.4, camera.aspect) : 16 / 9;
        const fovRad = THREE.MathUtils.degToRad(camera ? camera.fov * 0.5 : 22.5);
        const camZ = camera ? camera.position.z : 80;
        const halfH = Math.max(1, camZ - WAVE_BG_Z) * Math.tan(fovRad);
        const halfW = halfH * aspect;
        const activeSpeech = clamp01(speech);
        const planeW = halfW * 2.06;
        const planeH = halfH * 2.06;
        waveMesh.scale.set(planeW, planeH, 1);
        waveMesh.position.y = 0;
        waveMaterial.uniforms.uPlaneSize.value.set(planeW, planeH);
        waveMaterial.uniforms.uDpr.value = typeof window !== 'undefined' ? Math.min(2, window.devicePixelRatio || 1) : 1;

        const texReady = pink ? jinxTexReady : eloTexReady;
        waveMaterial.uniforms.uTex.value = pink ? jinxTexture : eloTexture;
        waveMaterial.uniforms.uHasTex.value = texReady ? 1 : 0;
        waveMaterial.uniforms.uTime.value = motion > 0 ? time : 0;
        waveMaterial.uniforms.uVisibility.value = vis;
        waveMaterial.uniforms.uReveal.value = THREE.MathUtils.smoothstep(vis, 0.12, 0.96);
        waveMaterial.uniforms.uSpeech.value = activeSpeech;
        waveMaterial.uniforms.uSpeechKick.value = 0;
        waveMaterial.uniforms.uPink.value = pink ? 1 : 0;
        waveMaterial.uniforms.uMotion.value = clamp01(motion);
        waveMaterial.uniforms.uViewAspect.value = aspect;
        waveMaterial.uniforms.uWaveWeight.value = waveWeight;
        if (headMotionPose) {
          waveMaterial.uniforms.uHeadPose.value.set(headMotionPose.yaw, headMotionPose.tilt, headMotionPose.pitch, 1);
        } else {
          waveMaterial.uniforms.uHeadPose.value.set(0, 0, 0, 0);
        }
      }
    },
    dispose(){
      allTerrainObjects.forEach(o=>{scene.remove(o);o.geometry.dispose();(o.material as THREE.Material).dispose();});
      scene.remove(waveMesh);
      waveGeometry.dispose();
      waveMaterial.dispose();
      blueNet.dispose();
      jinxNet.dispose();
      if (silhouetteTex) silhouetteTex.dispose();
      if (eloTexture !== fallbackTex) eloTexture.dispose();
      if (jinxTexture !== fallbackTex) jinxTexture.dispose();
      fallbackTex.dispose();
    }
  };
}
