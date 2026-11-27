import * as THREE from 'three';

const clamp01=(v:number)=>Math.max(0,Math.min(1,v));
export function voiceLensStrength(speech:number,face:number,reduced:boolean) {
  if(reduced || face<=.85 || speech<=.005) return 0;
  return clamp01(speech)*clamp01((face-.85)/.15);
}

/** Normalized elliptical support; exactly zero beyond the mouth/nose patch. */
export function voiceLensMask(x:number,y:number) {
  const u=clamp01((1-Math.hypot(x,y))/.45);
  return u*u*(3-2*u);
}

// A local refraction lens inspired by ShockWave in react-postprocessing.
// Implemented directly for the existing Three.js renderer: no React dependency,
// no full-face blur, no global RGB split. One extra pass only while speaking.
export function createVoiceRefraction() {
  let capture=new THREE.FramebufferTexture(1,1);
  const uniforms={
    sceneTexture:{value:capture},center:{value:new THREE.Vector2()},
    radius:{value:new THREE.Vector2()},time:{value:0},strength:{value:0},
  };
  const material=new THREE.ShaderMaterial({
    uniforms,depthTest:false,depthWrite:false,toneMapped:false,
    vertexShader:`varying vec2 vUv;
      void main(){vUv=uv;gl_Position=vec4(position.xy,0.0,1.0);}`,
    fragmentShader:`
      uniform sampler2D sceneTexture;
      uniform vec2 center,radius;
      uniform float time,strength;
      varying vec2 vUv;
      void main(){
        vec2 local=(vUv-center)/radius;
        float r=length(local);
        vec2 sampleUv=vUv;
        if(r<1.0){
          float mask=1.0-smoothstep(.55,1.0,r);
          // Expanding compression/refraction bands, with a subtle angular twist.
          float wave=sin(r*22.0-time*12.0);
          float secondary=sin(r*34.0-time*8.0)*.22;
          vec2 radial=local/max(r,.08);
          vec2 tangent=vec2(-radial.y,radial.x);
          vec2 flow=radial*(wave+secondary)+tangent*sin(time*5.0+r*9.0)*.23;
          float core=smoothstep(0.0,.16,r);
          sampleUv+=flow*radius*.065*strength*mask*core;
        }
        gl_FragColor=texture2D(sceneTexture,clamp(sampleUv,vec2(0.0),vec2(1.0)));
        // The captured framebuffer already contains the final display colors.
      }`,
  });
  const geometry=new THREE.PlaneGeometry(2,2);
  const screen=new THREE.Scene();screen.add(new THREE.Mesh(geometry,material));
  const screenCamera=new THREE.Camera();
  const size=new THREE.Vector2(),ndc=new THREE.Vector3(),edge=new THREE.Vector3(),mouthCenter=new THREE.Vector3();
  return {
    render(renderer:THREE.WebGLRenderer,scene:THREE.Scene,camera:THREE.Camera,
      worldCenter:THREE.Vector3,time:number,speech:number,face:number,reduced:boolean) {
      const strength=voiceLensStrength(speech,face,reduced);
      if(strength===0){renderer.render(scene,camera);return;}
      // A nearly circular lens, slightly below the glow, covering the actual mouth.
      mouthCenter.copy(worldCenter);mouthCenter.y-=1.3;
      camera.updateMatrixWorld();ndc.copy(mouthCenter).project(camera);
      if(ndc.z< -1 || ndc.z>1){renderer.render(scene,camera);return;}
      uniforms.center.value.set(ndc.x*.5+.5,ndc.y*.5+.5);
      edge.copy(mouthCenter);edge.x+=4.8;edge.project(camera);
      const rx=Math.abs(edge.x-ndc.x)*.5;
      edge.copy(mouthCenter);edge.y+=5.0;edge.project(camera);
      uniforms.radius.value.set(Math.max(.001,rx),Math.max(.001,Math.abs(edge.y-ndc.y)*.5));
      uniforms.time.value=time;uniforms.strength.value=strength;
      renderer.getDrawingBufferSize(size);
      const targetW=Math.max(1,size.x),targetH=Math.max(1,size.y);
      if(capture.image.width!==targetW || capture.image.height!==targetH) {
        capture.dispose();capture=new THREE.FramebufferTexture(targetW,targetH);
        capture.minFilter=capture.magFilter=THREE.LinearFilter;
        uniforms.sceneTexture.value=capture;
      }
      // Capture the already antialiased final image. Rendering additive particles
      // to a linear offscreen target would change their established appearance.
      renderer.render(scene,camera);
      renderer.copyFramebufferToTexture(capture);
      renderer.render(screen,screenCamera);
    },
    dispose(){capture.dispose();geometry.dispose();material.dispose();},
  };
}
