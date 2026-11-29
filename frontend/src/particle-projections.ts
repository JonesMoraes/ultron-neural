import {projectionPoint, type ProjectionRect} from './projection-path.ts';

/** One bounded, transient 2D layer; no rendering work when the HUDs are at rest. */
export function installParticleProjections() {
  const roots=Array.from(document.querySelectorAll<HTMLElement>(
    '#hud-search-container,#hud-clock-container,#hud-file-action-container,#hud-sports-container,#hud-media-container,#hud-blackboard-container,#hud-word-container,#hud-celestial-container,#holo-left,#holo-right'));
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const canvas=document.createElement('canvas');
  canvas.id='projection-particles';canvas.setAttribute('aria-hidden','true');
  document.body.appendChild(canvas);
  const ctx=canvas.getContext('2d');
  if(!ctx){canvas.remove();return;}
  type Flow={start:number;rect:ProjectionRect;returning:boolean;color:string;source:{x:number;y:number}};
  let flows:Flow[]=[], frame=0;
  const seen=new WeakSet<HTMLElement>(), exiting=new WeakSet<HTMLElement>();
  const rects=new WeakMap<HTMLElement,ProjectionRect>();
  const active=new Set<HTMLElement>();
  const animations=new Set<Animation>();
  function resize(){
    const dpr=Math.min(devicePixelRatio,1.5);
    canvas.width=Math.round(innerWidth*dpr);canvas.height=Math.round(innerHeight*dpr);
    ctx!.setTransform(dpr,0,0,dpr,0,0);
    for(const card of active)if(card.isConnected)rects.set(card,card.getBoundingClientRect());
    flows=[];
  }
  function draw(now:number){
    ctx!.clearRect(0,0,innerWidth,innerHeight);
    flows=flows.filter(f=>now-f.start<1100);
    ctx!.globalCompositeOperation='lighter';
    for(const f of flows){
      const age=(now-f.start)/1000;
      ctx!.fillStyle=f.color;ctx!.strokeStyle=f.color;
      const count=innerWidth<700?110:190;
      for(let i=0;i<count;i++){
        const seed=(i*.61803398875)%1;
        const t=(age-seed*.24)/.80;
        if(t<0||t>1)continue;
        const point=projectionPoint(f.source,f.rect,seed,t,f.returning);
        const tail=projectionPoint(f.source,f.rect,seed,Math.max(0,t-.045),f.returning);
        ctx!.globalAlpha=Math.sin(Math.PI*t)*.68;
        ctx!.lineWidth=.7;ctx!.beginPath();ctx!.moveTo(tail.x,tail.y);ctx!.lineTo(point.x,point.y);ctx!.stroke();
        const size=i%7===0?2:1;
        ctx!.fillRect(point.x,point.y,size,size);
      }
    }
    ctx!.globalAlpha=1;
    frame=flows.length?requestAnimationFrame(draw):0;
  }
  function emit(card:HTMLElement,returning:boolean){
    if(reduced.matches)return;
    const rect=returning?rects.get(card):card.getBoundingClientRect();
    if(!rect||rect.width<2||rect.height<2)return;
    rects.set(card,rect);
    flows.push({start:performance.now(),rect,returning,
      color:document.documentElement.dataset.persona==='jinx'?'#ff6bb8':'#ffcb52',
      source:{x:innerWidth*.5,y:innerHeight*.44}});
    if(flows.length>6)flows.shift();
    if(!frame)frame=requestAnimationFrame(draw);
  }
  function depart(card:HTMLElement){
    if(exiting.has(card))return;
    exiting.add(card);emit(card,true);active.delete(card);
  }
  const lastEmitTimeByRoot = new WeakMap<HTMLElement, number>();

  const observer=new MutationObserver(records=>{
    for(const record of records){
      if(record.type==='childList'&&roots.includes(record.target as HTMLElement)){
        const root = record.target as HTMLElement;
        for(const node of record.removedNodes)if(node instanceof HTMLElement&&seen.has(node))depart(node);
        for(const node of record.addedNodes){
          if(!(node instanceof HTMLElement)||!node.isConnected||seen.has(node))continue;
          seen.add(node);active.add(node);
          const now = performance.now();
          const lastEmit = lastEmitTimeByRoot.get(root) || 0;
          if (now - lastEmit > 350) {
            lastEmitTimeByRoot.set(root, now);
            emit(node,false);
          }
        }
      }else if(record.type==='attributes'){
        const card=record.target as HTMLElement;
        if(seen.has(card)&&(card.classList.contains('is-exiting')||card.classList.contains('is-disintegrating')))depart(card);
      }
    }
  });
  resize();window.addEventListener('resize',resize);
  for(const root of roots)observer.observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['class']});
  const stop=()=>{
    observer.disconnect();cancelAnimationFrame(frame);window.removeEventListener('resize',resize);
    for(const animation of animations)animation.cancel();canvas.remove();
  };
  window.addEventListener('pagehide',stop,{once:true});
}
