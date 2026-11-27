export type VisualSpec={title:string;kind:'bar'|'line'|'area'|'donut'|'scatter'|'table'|'steps'|'network'|'surface';data:any;source?:string;illustrative?:boolean};
const NS='http://www.w3.org/2000/svg';
export function svg(tag:string,attrs:Record<string,string|number>={},text='') {
  const el=document.createElementNS(NS,tag);
  for(const[k,v]of Object.entries(attrs))el.setAttribute(k,String(v));
  if(text)el.textContent=text;
  return el;
}
export function plot(values:number[],labels:string[]=[],kind='line',unit='') {
  const root=svg('svg',{viewBox:'0 0 320 155',role:'img','aria-label':kind==='bar'?'Gráfico de barras':'Gráfico de linha'});
  const min=Math.min(0,...values),max=Math.max(1,...values),span=max-min;
  const x=(i:number)=>24+i*278/Math.max(1,values.length-1),y=(v:number)=>126-(v-min)/span*110;
  for(let i=0;i<4;i++){const yy=16+i*110/3;root.append(svg('line',{x1:24,x2:307,y1:yy,y2:yy,class:'holo-grid'}));}
  root.append(svg('text',{x:2,y:18,class:'holo-axis'},String(Math.round(max*10)/10)),svg('text',{x:2,y:130,class:'holo-axis'},String(Math.round(min*10)/10)));
  if(kind==='bar'){
    const step=278/Math.max(1,values.length);
    values.forEach((v,i)=>{const bar=svg('rect',{x:25+i*step,y:Math.min(y(v),y(0)),width:Math.max(1,step*.66),height:Math.max(1,Math.abs(y(v)-y(0))),class:'holo-bar'});bar.append(svg('title',{},`${labels[i]??i+1}: ${v} ${unit}`));root.append(bar);});
  }else {
    const path=values.map((v,i)=>`${i?'L':'M'}${x(i)},${y(v)}`).join(' ');
    if(kind==='area')root.append(svg('path',{d:`${path} L${x(values.length-1)},${y(0)} L${x(0)},${y(0)} Z`,class:'holo-area'}));
    root.append(svg('path',{d:path,class:'holo-line'}));
    values.forEach((v,i)=>{const dot=svg('circle',{cx:x(i),cy:y(v),r:2.5,class:'holo-bar'});dot.append(svg('title',{},`${labels[i]??i+1}: ${v} ${unit}`));root.append(dot)});
  }
  if(labels.length){root.append(svg('text',{x:24,y:148,class:'holo-axis'},labels[0].slice(0,22)),svg('text',{x:307,y:148,'text-anchor':'end',class:'holo-axis'},labels[labels.length-1].slice(0,22)));}
  return root;
}
export function surface(formula='wave') {
  const root=svg('svg',{viewBox:'0 0 320 190',role:'img','aria-label':`Superfície matemática ${formula}`});
  for(let row=0;row<17;row++){
    let path='';
    for(let col=0;col<45;col++){
      const x=(col/44-.5)*7,z=(row/16-.5)*6;
      const value=formula==='saddle'?(x*x-z*z)*.12:formula==='ripple'?Math.sin(Math.hypot(x,z)*2)/(1+Math.hypot(x,z)*.4):Math.sin(x)*Math.cos(z)*1.2;
      const px=160+x*28+z*13,py=110+z*9-x*3-value*27;
      path+=`${col?'L':'M'}${px},${py}`;
    }
    root.append(svg('path',{d:path,class:'holo-line',opacity:.25+row/23}));
  }
  return root;
}
export function renderVisual(spec:VisualSpec){
  if(spec.illustrative||spec.kind==='surface'||!spec.source?.trim())throw Error('Projeção exige dados reais e fonte.');
  const box=document.createElement('div');box.className='holo-visual-body';
  const d=spec.data;
  if(!d||typeof d!=='object')throw Error('Dados visuais inválidos.');
  if(['line','bar','area','donut'].includes(spec.kind)){
    if(!Array.isArray(d.values)||!Array.isArray(d.labels)||d.values.length!==d.labels.length||d.values.length<1||d.values.length>80||!d.values.every((v:unknown)=>typeof v==='number'&&Number.isFinite(v)))throw Error('Série inválida.');
    if(spec.kind==='donut'){
      const total=d.values.reduce((a:number,b:number)=>a+b,0);
      if(d.values.length>12||d.values.some((v:number)=>v<0)||total<=0)throw Error('Composição inválida.');
      const chart=svg('svg',{viewBox:'0 0 320 210',role:'img','aria-label':spec.title});let offset=0;
      d.values.forEach((v:number,i:number)=>{const ring=svg('circle',{cx:160,cy:100,r:65,fill:'none',stroke:'var(--holo-color)','stroke-width':24,pathLength:100,'stroke-dasharray':`${v/total*100} ${100-v/total*100}`,'stroke-dashoffset':-offset,transform:'rotate(-90 160 100)',opacity:.3+.7*(i+1)/d.values.length});ring.append(svg('title',{},`${d.labels[i]}: ${v} (${(v/total*100).toFixed(1)}%)`));chart.append(ring);offset+=v/total*100;});
      chart.append(svg('text',{x:160,y:101,'text-anchor':'middle',class:'holo-total'},String(Number(total.toFixed(2)))),svg('text',{x:160,y:119,'text-anchor':'middle',class:'holo-axis'},String(d.unit||'TOTAL')));box.append(chart);
    }else box.append(plot(d.values,d.labels.map(String),spec.kind,String(d.unit||'')));
    const details=document.createElement('details'),summary=document.createElement('summary');summary.textContent='Ver os dados';details.append(summary);
    d.values.forEach((v:number,i:number)=>{const row=document.createElement('div');row.className='holo-data-row';row.textContent=`${String(d.labels[i])}: ${v} ${d.unit||''}`;details.append(row)});box.append(details);
  }else if(spec.kind==='table'){
    if(!Array.isArray(d.columns)||d.columns.length<1||d.columns.length>6||!Array.isArray(d.rows)||d.rows.length<1||d.rows.length>30||d.rows.some((r:any)=>!Array.isArray(r)||r.length!==d.columns.length))throw Error('Tabela inválida.');
    const wrap=document.createElement('div');wrap.className='holo-table-scroll';const table=document.createElement('table');table.className='holo-table';
    const head=table.createTHead().insertRow();d.columns.forEach((c:any)=>{const th=document.createElement('th');th.scope='col';th.textContent=String(c);head.append(th)});
    const tbody=table.createTBody();d.rows.forEach((r:any[])=>{const row=tbody.insertRow();r.forEach(v=>row.insertCell().textContent=String(v))});wrap.append(table);box.append(wrap);
  }else if(spec.kind==='steps'){
    if(!Array.isArray(d.steps)||d.steps.length<1||d.steps.length>12||d.steps.some((s:any)=>!s||!s.title))throw Error('Etapas inválidas.');
    const list=document.createElement('ol');list.className='holo-steps';d.steps.forEach((s:any)=>{const li=document.createElement('li'),title=document.createElement('strong'),description=document.createElement('p');title.textContent=String(s.title);description.textContent=String(s.description||'');li.append(title,description);list.append(li)});box.append(list);
  }else if(spec.kind==='scatter'){
    if(!Array.isArray(d.points)||d.points.length<1||d.points.length>80||d.points.some((p:any)=>!p||!Number.isFinite(p.x)||!Number.isFinite(p.y)))throw Error('Pontos inválidos.');
    const chart=svg('svg',{viewBox:'0 0 320 210',role:'img','aria-label':spec.title});
    const xs=d.points.map((p:any)=>p.x),ys=d.points.map((p:any)=>p.y),xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);
    for(let i=0;i<5;i++){const y=20+i*35;chart.append(svg('line',{x1:40,x2:300,y1:y,y2:y,class:'holo-grid'}),svg('text',{x:35,y:y+3,'text-anchor':'end',class:'holo-axis'},Number((ymax-(ymax-ymin)*i/4).toPrecision(3)).toString()));}
    d.points.forEach((p:any)=>{const dot=svg('circle',{cx:40+(p.x-xmin)/(xmax-xmin||1)*260,cy:160-(p.y-ymin)/(ymax-ymin||1)*140,r:4,class:'holo-bar'});dot.append(svg('title',{},`${p.label||''}: (${p.x}, ${p.y})`));chart.append(dot)});
    chart.append(svg('text',{x:40,y:176,class:'holo-axis'},String(xmin)),svg('text',{x:300,y:176,'text-anchor':'end',class:'holo-axis'},String(xmax)),svg('text',{x:160,y:199,'text-anchor':'middle',class:'holo-axis'},String(d.x_label||'X')),svg('text',{x:40,y:11,class:'holo-axis'},String(d.y_label||'Y')));box.append(chart);
    const detail=document.createElement('details'),summary=document.createElement('summary');summary.textContent='Ver coordenadas';detail.append(summary);d.points.forEach((p:any)=>{const row=document.createElement('div');row.textContent=`${p.label||'Ponto'}: ${p.x}, ${p.y}`;detail.append(row)});box.append(detail);
  }else if(spec.kind==='network'){
    if(!Array.isArray(d.nodes)||d.nodes.length<1||d.nodes.length>16||!Array.isArray(d.edges)||d.edges.length>40)throw Error('Diagrama inválido.');
    const root=svg('svg',{viewBox:'0 0 340 280',role:'img','aria-label':spec.title});
    const positions=new Map<string,{x:number;y:number}>();
    d.nodes.forEach((n:any,i:number)=>{const angle=i/d.nodes.length*Math.PI*2-Math.PI/2;positions.set(n.id,{x:170+Math.cos(angle)*110,y:140+Math.sin(angle)*95})});
    d.edges.forEach((e:any)=>{const a=positions.get(e.from),b=positions.get(e.to);if(a&&b)root.append(svg('line',{x1:a.x,y1:a.y,x2:b.x,y2:b.y,class:'holo-link'}))});
    d.nodes.forEach((n:any)=>{const p=positions.get(n.id)!;root.append(svg('circle',{cx:p.x,cy:p.y,r:7,class:'holo-node'}),svg('text',{x:p.x,y:p.y+20,'text-anchor':'middle',class:'holo-node-label'},String(n.label).slice(0,22)))});box.append(root);
    const list=document.createElement('ul');list.className='holo-connections';
    d.edges.forEach((e:any)=>{const a=d.nodes.find((n:any)=>n.id===e.from),b=d.nodes.find((n:any)=>n.id===e.to);if(a&&b){const li=document.createElement('li');li.textContent=`${a.label} → ${b.label}${e.label?': '+e.label:''}`;list.append(li)}});box.append(list);
  }else throw Error('Tipo visual não reconhecido.');
  const source=document.createElement('p');source.className='holo-source';source.textContent=`FONTE · ${spec.source}`;box.append(source);
  return box;
}
