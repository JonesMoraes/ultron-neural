import {plot,renderVisual,svg,type VisualSpec} from './holo-charts.ts';
import './holographic-workspace.css';

const hudIds=['hud-search-container','hud-clock-container','hud-file-action-container','hud-sports-container','hud-media-container','hud-blackboard-container','hud-word-container','hud-celestial-container'];
function element<K extends keyof HTMLElementTagNameMap>(tag:K,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el;}
function button(label:string,action:()=>void,title=label){const b=element('button','',label);b.type='button';b.title=title;b.setAttribute('aria-label',title);b.addEventListener('click',action);return b;}
const normalize=(v:string)=>v.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();

export function installHolographicWorkspace(onWaves:(value:number)=>void,onCelestial:(body:string)=>void){
  const root=element('div','holo-workspace');root.id='holo-workspace';
  const left=element('aside','holo-column holo-left'),right=element('aside','holo-column holo-right');
  left.id='holo-left';right.id='holo-right';left.setAttribute('aria-label','Projeções à esquerda');right.setAttribute('aria-label','Projeções à direita');
  const timeline=element('ol','holo-timeline');timeline.setAttribute('aria-label','Ações recentes');
  const toolbar=element('nav','holo-toolbar');toolbar.hidden=true;toolbar.setAttribute('aria-label','Controles holográficos');
  const toast=element('div','holo-toast');toast.setAttribute('role','status');
  root.append(left,right,timeline,toolbar,toast);document.body.append(root);
  let lastCard:HTMLElement|null=null,monitor=false,pollTimer=0,wakeTimer=0,toastTimer=0,immersive=false;
  let cpuHistory:number[]=[],familyData:any=null,selectedAgent='',lastFamilyAt=0,monitorGeneration=0,familySequence=0;
  type ActionTimelineEntry={row:HTMLLIElement,label:string,detail:string,error:string,stage:string,startedAt:number,hideTimer?:number,removeTimer?:number};
  const actionRows=new Map<string,ActionTimelineEntry>();
  const processed=new Set<string>();
  let tickTimer=0;
  const clearRowTimers=(entry:ActionTimelineEntry)=>{
    if(entry.hideTimer){clearTimeout(entry.hideTimer);entry.hideTimer=0;}
    if(entry.removeTimer){clearTimeout(entry.removeTimer);entry.removeTimer=0;}
  };
  const scheduleRowAutoHide=(id:string,entry:ActionTimelineEntry)=>{
    clearRowTimers(entry);
    if(entry.stage==='started')return;
    const ttlMs=entry.stage==='failed'?9500:4800;
    entry.hideTimer=window.setTimeout(()=>{
      entry.hideTimer=0;
      if(!entry.row.isConnected)return;
      entry.row.classList.add('is-leaving');
      entry.removeTimer=window.setTimeout(()=>{
        entry.removeTimer=0;
        entry.row.remove();
        if(actionRows.get(id)===entry)actionRows.delete(id);
      },350);
    },ttlMs);
  };
  const TOOL_LABELS:Record<string,string>={
    get_hermes_agents_health:'Agentes Servidor',
    get_servers_telemetry:'Servidores',
    get_pc_hardware_telemetry:'Hardware do PC',
    get_system_info:'Info do Sistema',
    project_visualization:'Projeção Visual',
    control_holographic_workspace:'Interface Holográfica',
    run_command:'Terminal',
    run_powershell:'PowerShell',
    run_python_code:'Python',
    create_document:'Documento / PDF',
    create_file:'Criar Arquivo',
    write_file:'Gravar Arquivo',
    read_file:'Ler Arquivo',
    create_folder:'Criar Pasta',
    move_or_rename:'Organizar / Mover',
    copy_file_or_folder:'Copiar Item',
    delete_file_or_folder:'Excluir Item',
    delete_file:'Excluir Arquivo',
    list_desktop:'Listar Desktop',
    list_directory:'Listar Pasta',
    open_system_target:'Abrir Pasta / Item',
    open_application:'Abrir Aplicativo',
    open_browser_url:'Abrir Navegador',
    preview_and_open_local_file:'Prévia Local',
    get_weather_and_project:'Previsão do Tempo',
    search_web:'Pesquisa Web',
    read_and_project_news:'Notícias',
    computer_screenshot:'Captura de Tela',
    toggle_screen_vision:'Visão de Tela',
    toggle_camera_vision:'Webcam',
    generate_image:'Gerar Imagem',
    play_music:'Música',
  };
  const formatDuration=(ms:number)=>ms>=1000?`${(ms/1000).toFixed(ms>=10000?0:1)}s`:`${Math.max(1,Math.round(ms))}ms`;
  const renderProgressRow=(entry:{row:HTMLLIElement,label:string,detail:string,error:string,stage:string,startedAt:number},durationMs=0)=>{
    const {row,label,detail,error,stage,startedAt}=entry;
    row.dataset.stage=stage;
    const head=element('div','holo-timeline-head');
    const icon=element('span','holo-timeline-icon',stage==='started'?'◌':stage==='failed'?'!':'✓');
    const titleEl=element('strong','holo-timeline-title',label);
    const elapsed=stage==='started'?Math.max(0,Date.now()-startedAt):durationMs;
    const statusText=stage==='started'
      ?`em andamento${elapsed>=1000?` · ${Math.floor(elapsed/1000)}s`:''}`
      :stage==='failed'
        ?`erro${elapsed>0?` · ${formatDuration(elapsed)}`:''}`
        :`ok${elapsed>0?` · ${formatDuration(elapsed)}`:''}`;
    const badge=element('span','holo-timeline-badge',statusText);
    head.append(icon,titleEl,badge);
    const parts:HTMLElement[]=[head];
    if(detail)parts.push(element('div','holo-timeline-detail',detail));
    if(stage==='failed'&&error)parts.push(element('div','holo-timeline-error',error));
    row.replaceChildren(...parts);
    const tooltip=[`${new Date().toLocaleTimeString('pt-BR')} · ${label}`,detail,error].filter(Boolean).join('\n');
    row.title=tooltip;
  };
  const ensureTicker=()=>{
    const hasRunning=Array.from(actionRows.values()).some(item=>item.stage==='started');
    if(hasRunning&&!tickTimer){
      tickTimer=window.setInterval(()=>{
        let active=false;
        for(const item of actionRows.values()){
          if(item.stage==='started'){active=true;renderProgressRow(item);}
        }
        if(!active){clearInterval(tickTimer);tickTimer=0;}
      },1000);
    }else if(!hasRunning&&tickTimer){
      clearInterval(tickTimer);tickTimer=0;
    }
  };
  const notify=(text:string)=>{toast.textContent=text;clearTimeout(toastTimer);toastTimer=window.setTimeout(()=>toast.textContent='',3500)};
  const refreshLayout=()=>document.body.classList.toggle('holo-open',!!(left.children.length||right.children.length));
  function progress(id:string,label:string,stage:string,detail='',durationMs=0,error=''){
    let entry=actionRows.get(id);
    if(!entry){
      const row=element('li','holo-timeline-item');
      entry={row,label,detail,error,stage,startedAt:Date.now()};
      row.addEventListener('pointerenter',()=>{if(!row.classList.contains('is-leaving'))clearRowTimers(entry!);});
      row.addEventListener('pointerleave',()=>{if(entry!.stage!=='started'&&!row.classList.contains('is-leaving'))scheduleRowAutoHide(id,entry!);});
      actionRows.set(id,entry);
      timeline.append(row);
      while(timeline.children.length>5){
        const first=timeline.firstElementChild!;
        for(const[k,v]of actionRows){if(v.row===first){clearRowTimers(v);actionRows.delete(k);}}
        first.remove();
      }
    }else{
      clearRowTimers(entry);
      entry.row.classList.remove('is-leaving');
      entry.label=label;
      entry.stage=stage;
      if(stage==='started')entry.startedAt=Date.now();
      if(detail)entry.detail=detail;
      if(error)entry.error=error;
    }
    renderProgressRow(entry,durationMs);
    ensureTicker();
    scheduleRowAutoHide(id,entry);
  }
  const panelExitTimers=new WeakMap<HTMLElement,number>();
  function cancelPanelExit(el:HTMLElement){
    const t=panelExitTimers.get(el);
    if(t){clearTimeout(t);panelExitTimers.delete(el);}
    el.classList.remove('is-exiting');
  }
  function schedulePanelRemove(el:HTMLElement){
    cancelPanelExit(el);
    el.classList.add('is-exiting');
    const t=window.setTimeout(()=>{panelExitTimers.delete(el);el.remove();refreshLayout();},260);
    panelExitTimers.set(el,t);
  }
  function closePanel(panel:HTMLElement){
    if(panel.hasAttribute('data-monitor')){
      monitor=false;monitorGeneration++;clearTimeout(pollTimer);
      for(const el of root.querySelectorAll<HTMLElement>('[data-monitor]')){
        schedulePanelRemove(el);
      }
      return;
    }
    schedulePanelRemove(panel);
  }
  function panel(title:string,side:HTMLElement=right,id=''){
    if(id){const old=root.querySelector<HTMLElement>(`[data-panel="${id}"]`);if(old){cancelPanelExit(old);return old;}}
    const p=element('section','holo-panel');p.dataset.panel=id;
    const head=element('header','holo-panel-head');head.append(element('h2','',title));
    const controls=element('div','holo-panel-controls');
    controls.append(button('↗',()=>{p.classList.toggle('holo-expanded');lastCard=p},'Ampliar ou recolher painel'),button('×',()=>closePanel(p),'Fechar painel'));
    head.append(controls);p.append(head,element('div','holo-panel-body'));p.addEventListener('pointerdown',()=>lastCard=p);
    side.append(p);lastCard=p;refreshLayout();return p;
  }
  const body=(p:HTMLElement)=>p.querySelector<HTMLElement>('.holo-panel-body')!;
  function pin(side:'left'|'right'){
    const original=lastCard?.isConnected?lastCard:findCard();
    if(!original){notify('Abra um relatório ou uma projeção primeiro.');return;}
    if(original.classList.contains('holo-panel')){(side==='left'?left:right).append(original);original.classList.remove('holo-expanded');return;}
    if(root.querySelectorAll('[data-snapshot]').length>=4){notify('Feche uma das quatro projeções fixadas antes de adicionar outra.');return;}
    const copy=original.cloneNode(true) as HTMLElement;
    copy.querySelectorAll('audio,video').forEach(el=>{(el as HTMLMediaElement).autoplay=false;});
    for(const el of [copy,...Array.from(copy.querySelectorAll<HTMLElement>('[id]'))])el.removeAttribute('id');
    copy.querySelectorAll('.holo-pin-controls').forEach(el=>el.remove());copy.classList.remove('is-exiting');
    copy.classList.add('holo-snapshot');copy.style.animation='none';
    const p=panel('Projeção fixada',side==='left'?left:right);p.dataset.snapshot='true';
    body(p).append(element('p','holo-source',`CAPTURA · ${new Date().toLocaleTimeString('pt-BR')} · não atualiza automaticamente`),copy);
    original.remove();notify('Projeção fixada. Você pode abrir outra para comparar.');
  }
  function findCard(){return hudIds.flatMap(id=>Array.from(document.getElementById(id)?.children||[])).filter(el=>el instanceof HTMLElement&&!el.classList.contains('is-exiting')).pop() as HTMLElement|undefined;}
  function immersiveMode(enabled:boolean){
    immersive=enabled;document.body.classList.toggle('holo-immersive',enabled);
    document.body.classList.remove('holo-awake');
    if(enabled){const chat=document.getElementById('chat-panel');chat?.classList.add('is-collapsed');document.getElementById('chat-toggle')?.setAttribute('aria-expanded','false');notify('Modo holograma · mova o mouse ou pressione Esc para recuperar os controles.');}
  }
  function clear(clearExternalHuds = true){
    monitor=false;monitorGeneration++;familySequence++;clearTimeout(pollTimer);
    if(tickTimer){clearInterval(tickTimer);tickTimer=0;}
    for(const item of actionRows.values())clearRowTimers(item);
    actionRows.clear();timeline.replaceChildren();
    if(immersive)immersiveMode(false);
    for(const el of root.querySelectorAll<HTMLElement>('.holo-panel'))cancelPanelExit(el);
    left.replaceChildren();right.replaceChildren();
    if(clearExternalHuds){
      for(const id of hudIds){
        const el=document.getElementById(id);
        if(el){el.classList.remove('is-open');el.replaceChildren();}
      }
    }
    lastCard=null;refreshLayout();
  }
  const metric=(label:string,value:string)=>{const el=element('div','holo-metric');el.append(element('span','',label),element('strong','',value));return el;};
  const gb=(n:number)=>(n/1024**3).toFixed(1)+' GB';
  async function telemetry(){
    if(monitor)return;monitor=true;const generation=++monitorGeneration;
    const cpu=panel('Processador local',left,'cpu'),ram=panel('Memória RAM',left,'ram'),history=panel('Atividade da máquina',right,'history');
    for(const p of [cpu,ram,history])p.dataset.monitor='true';
    body(cpu).textContent='Consultando o Windows…';body(ram).textContent='Aguardando medição real…';
    const tick=async()=>{
      if(!monitor||generation!==monitorGeneration)return;
      if(document.hidden){pollTimer=window.setTimeout(tick,2000);return;}
      const id='telemetry';progress(id,'Leitura da máquina','started');
      try{
        const response=await fetch('/api/holographic/telemetry',{signal:AbortSignal.timeout(8000)});
        const data=await response.json();if(!response.ok)throw Error(data.error||'Leitura indisponível');if(!monitor||generation!==monitorGeneration)return;
        const cores=Array.isArray(data.per_core)?data.per_core:[];
        body(cpu).replaceChildren(element('p','holo-cpu-name',data.cpu_name),metric('Uso total',`${data.cpu_percent}%`),metric('Núcleos físicos / lógicos',`${data.physical_cores??'—'} / ${data.logical_cores}`),plot(cores,cores.map((_:number,i:number)=>`Thread ${i+1}`),'bar','%'),element('p','holo-source','Carga por processador lógico · %'));
        const meter=element('div','holo-meter'),fill=element('i');fill.style.width=Math.max(0,Math.min(100,data.ram_percent))+'%';meter.append(fill);
        body(ram).replaceChildren(metric('Em uso',gb(data.ram_used)),metric('Disponível',gb(data.ram_available)),metric('Total',gb(data.ram_total)),meter,element('p','holo-source',`${data.ram_percent}% · ${data.source}`));
        cpuHistory.push(data.cpu_percent);cpuHistory=cpuHistory.slice(-60);
        body(history).replaceChildren(plot(cpuHistory,cpuHistory.map((_,i)=>i===0?'Início da janela':i===cpuHistory.length-1?'Agora':'')),metric('Tempo ligado',`${Math.floor(data.uptime_seconds/3600)} h ${Math.floor(data.uptime_seconds/60)%60} min`),element('p','holo-source',`CPU % · amostra ${new Date(data.sampled_at).toLocaleTimeString('pt-BR')} · atualização ~2 s`));
        progress(id,'Leitura da máquina','finished');
      }catch(error){if(!monitor||generation!==monitorGeneration)return;body(cpu).replaceChildren(element('p','holo-error','Medição indisponível. Nenhum valor foi estimado.'));body(ram).textContent='Sem medição atual.';body(history).textContent='Histórico interrompido; aguardando conexão.';progress(id,'Leitura da máquina','failed');}
      if(monitor&&generation===monitorGeneration)pollTimer=window.setTimeout(tick,2000);
    };void tick();
  }
  function drawFamily(data:any){
    familyData=data;const p=panel('Família Servidor',right,'family');const content=body(p);content.replaceChildren();
    const map=element('div','holo-family-map');const lines=svg('svg',{viewBox:'0 0 300 260','aria-hidden':'true'});map.append(lines);
    const agents=Array.isArray(data.agents)?data.agents:[];
    agents.forEach((agent:any,i:number)=>{
      const angle=i/Math.max(1,agents.length)*Math.PI*2-Math.PI/2,x=150+Math.cos(angle)*114,y=130+Math.sin(angle)*97;
      lines.append(svg('line',{x1:150,y1:130,x2:x,y2:y,class:'holo-link'}));
      const node=button(String(agent.name),()=>inspectAgent(String(agent.key||agent.name)));node.className='holo-family-node';node.dataset.state=data.query_ok===false?'UNKNOWN':agent.status;
      node.style.left=x/3+'%';node.style.top=y/2.6+'%';node.title=`${agent.name} · ${data.query_ok===false?'não verificado':agent.status}`;map.append(node);
    });
    map.append(element('span','holo-family-center','Servidor'));content.append(map);
    const status=data.query_ok===false?'CONEXÃO INDISPONÍVEL · estados não verificados':`${data.online_count}/${data.total} serviços online`;
    content.append(element('p','holo-source',status),element('p','holo-source',`CONSULTA · ${data.sampled_at?new Date(data.sampled_at).toLocaleTimeString('pt-BR'):'recebida agora'} · conexões representam a família, não tráfego entre agentes`),button('Atualizar consulta',()=>void family(true)));
    if(selectedAgent)inspectAgent(selectedAgent,false);
  }
  async function family(force=false){
    panel('Família Servidor',right,'family');
    if(!force&&familyData&&Date.now()-lastFamilyAt<15000){drawFamily(familyData);return;}
    const sequence=++familySequence;
    progress('family','Consulta ao Servidor','started');
    try{const r=await fetch('/api/holographic/family',{signal:AbortSignal.timeout(12000)}),data=await r.json();lastFamilyAt=Date.now();
      if(sequence!==familySequence||!root.querySelector('[data-panel="family"]'))return;
      if(!r.ok&&!data.agents)throw Error('Consulta indisponível');drawFamily(data);progress('family','Consulta ao Servidor',r.ok?'finished':'failed');
    }catch{if(sequence!==familySequence||!root.querySelector('[data-panel="family"]'))return;const p=panel('Família Servidor',right,'family');body(p).replaceChildren(element('p','holo-error','Servidor indisponível. Não foi possível verificar os agentes.'),button('Tentar novamente',()=>void family(true)));progress('family','Consulta ao Servidor','failed');}
  }
  function inspectAgent(name:string,showMissing=true){
    selectedAgent=name;
    const agent=familyData?.agents?.find((a:any)=>normalize(a.key||'')===normalize(name)||normalize(a.name)===normalize(name));
    if(!agent){if(showMissing)notify('Abra ou atualize o mapa Servidor e selecione um nome disponível.');return;}
    const p=panel(String(agent.name),left,'agent');p.querySelector('h2')!.textContent=String(agent.name);
    body(p).replaceChildren(metric('Estado do serviço',familyData.query_ok===false?'Não verificado':agent.status),element('p','holo-service',agent.service||'Serviço não informado'),element('p','holo-source','Última consulta do mapa. Conversas e atividade interna do agente não estão disponíveis nesta leitura.'));
    if(showMissing)p.scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
  }
  function visual(spec:VisualSpec){
    if(root.querySelectorAll('[data-visual]').length>=4){notify('Feche uma projeção visual antes de abrir outra.');return;}
    try{const content=renderVisual(spec);const p=panel(spec.title||'Projeção visual',left.children.length<=right.children.length?left:right);p.dataset.visual='true';body(p).append(content);notify('Projeção visual pronta.');}
    catch{notify('Não foi possível desenhar: dados visuais inválidos.');}
  }
  async function catalog(){
    const p=panel('Biblioteca de projeções',left,'catalog');body(p).textContent='Carregando catálogo…';
    try{
      const response=await fetch('/api/holographic/catalog',{signal:AbortSignal.timeout(5000)});if(!response.ok)throw Error();
      const data=await response.json();if(!p.isConnected)return;body(p).replaceChildren(element('p','holo-caption','Peça ao ULTRON ou à Maya uma projeção com os dados que você deseja visualizar.'));
      for(const item of data.projections){
        const entry=element('div','holo-catalog-entry');entry.append(element('strong','',item.description),element('p','holo-source',item.limits));
        if(item.tool==='project_celestial_body')entry.append(button('Formar nas partículas',()=>onCelestial(item.example.body)));
        body(p).append(entry);
      }
    }catch{body(p).replaceChildren(element('p','holo-error','Catálogo indisponível. Verifique o servidor local.'),button('Tentar novamente',()=>void catalog()));}
  }
  function action(action:string,target=''){
    if(action==='pin_left'||action==='pin_right')pin(action==='pin_left'?'left':'right');
    else if(action==='expand'||action==='minimize'){const card=lastCard?.isConnected?lastCard:findCard();if(card)card.classList.toggle('holo-expanded',action==='expand');else notify('Abra uma projeção primeiro.');}
    else if(action==='clear'||action==='collapse')clear();
    else if(action==='immersive_on'||action==='immersive_off')immersiveMode(action==='immersive_on');
    else if(action==='telemetry')void telemetry();
    else if(action==='family_map')void family();
    else if(action==='inspect_agent'){if(familyData)inspectAgent(target);else void family().then(()=>inspectAgent(target));}
    else if(action==='waves'){const v=Number(target);if(Number.isFinite(v)){wave.value=String(Math.max(0,Math.min(1,v)));onWaves(Number(wave.value));}}
  }
  toolbar.append(button('MÁQUINA',()=>void telemetry(),'CPU, núcleos e RAM reais'),button('PROJEÇÕES',()=>void catalog(),'Catálogo de projeções'),button('SISTEMA SOLAR',()=>onCelestial('Sistema Solar'),'Formar sistema solar nas partículas'),button('IMERSÃO',()=>immersiveMode(!immersive),'Alternar modo holograma'),button('LIMPAR',clear,'Fechar todas as projeções'));
  const wave=element('input');wave.type='range';wave.min='0';wave.max='1';wave.step='.05';wave.value='.82';wave.setAttribute('aria-label','Intensidade das montanhas');wave.title='Movimento das montanhas';wave.addEventListener('input',()=>onWaves(Number(wave.value)));
  const waveLabel=element('label','holo-wave-label','ONDAS');waveLabel.append(wave);toolbar.append(waveLabel);onWaves(.82);
  document.addEventListener('pointermove',()=>{if(!immersive)return;document.body.classList.add('holo-awake');clearTimeout(wakeTimer);wakeTimer=window.setTimeout(()=>{if(!toolbar.contains(document.activeElement))document.body.classList.remove('holo-awake')},2600)});
  toolbar.addEventListener('focusin',()=>document.body.classList.add('holo-awake'));
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&immersive){e.stopImmediatePropagation();immersiveMode(false)}},true);
  const observe=new MutationObserver(records=>{
    for(const record of records){
      const target=record.target as HTMLElement;
      const nodes=hudIds.includes(target.id)?Array.from(record.addedNodes):hudIds.includes(target.parentElement?.id||'')?[target]:[];
      for(const node of nodes){
        if(!(node instanceof HTMLElement))continue;
        lastCard=node;
      }
    }
  });
  for(const id of hudIds){const container=document.getElementById(id);if(container)observe.observe(container,{childList:true,subtree:true});}
  function message(data:any){
    if(data.type==='workspace_hud')action(data.action,String(data.target||''));
    if(data.type==='visualization_hud')visual(data);
    if(data.type==='agents_health_hud'){familyData=data;lastFamilyAt=Date.now();if(root.querySelector('[data-panel="family"]'))drawFamily(data);}
    if(data.type==='action_progress'&&data.id){
      const key=data.id+data.stage;if(processed.has(key))return;processed.add(key);if(processed.size>100)processed.delete(processed.values().next().value!);
      const rawName=String(data.name||'Ferramenta');
      const label=TOOL_LABELS[rawName]||rawName.replace(/_/g,' ');
      progress(data.id,label,String(data.stage||'started'),String(data.detail||''),Number(data.duration_ms||0),String(data.error||''));
    }
  }
  window.addEventListener('holo-message',(e)=>message((e as CustomEvent).detail));
  window.addEventListener('elo:close-all-huds',()=>{if(left.children.length||right.children.length||immersive)clear(false);});
  function dismissCommand(text:string){
    if(!left.children.length&&!right.children.length)return false;
    const t=normalize(text).replace(/^(elo|maya)[, ]+/, '').replace(/[.!?]+$/,'');
    if(/^(?:pode |poderia )?(?:recolhe|recolha|recolher|fecha|feche|fechar) (?:as projecoes|os paineis holograficos|as metricas)(?: por favor)?$/.test(t)){action('collapse');return true;}
    return false;
  }
  function command(text:string){
    const t=normalize(text).replace(/^(elo|maya)[, ]+/, '').replace(/[.!?]+$/,'');
    if(dismissCommand(text))return true;
    if(/^(?:me )?(?:mostra|mostre|projeta|projete|exibe|exiba)(?: o)? sistema solar$/.test(t)){onCelestial('Sistema Solar');return true;}
    if(/^(?:me )?(?:mostra|mostre|abre|abra)(?: o| a)? (?:catalogo|biblioteca)(?: de projecoes)?$/.test(t)){void catalog();return true;}
    if(/^(?:ativa|ative|ativar|abre|abrir)(?: o)? modo (?:holograma|imersivo)$/.test(t)){action('immersive_on');return true;}
    if(/^(?:sai|sair|desativa|desative)(?: do| o)? modo (?:holograma|imersivo)$/.test(t)){action('immersive_off');return true;}
    if(/^(?:limpa|limpe|limpar)(?: a)? tela$/.test(t)&&(left.children.length||right.children.length)){action('clear');return true;}
    if(/^(?:amplia|amplie|ampliar|recolhe|recolha|recolher)(?: (?:as projecoes|as metricas))$/.test(t)&&(left.children.length||right.children.length)){action(t.startsWith('a')?'expand':'collapse');return true;}
    if(/^(?:fixa|fixe|deixa|deixe).*(?:do lado|direita|esquerda)$/.test(t)){action(t.includes('esquerda')?'pin_left':'pin_right');return true;}
    if(/^(?:mostra|mostre|abre|abra)(?: o)? (?:monitor|painel)(?: da)? (?:maquina|computador|cpu)$/.test(t)){action('telemetry');return true;}
    if(/^(?:mostra|mostre|abre|abra)(?: o)? mapa(?: da familia)?(?: servidor)?$/i.test(t)){action('family_map');return true;}
    return false;
  }
  return {command,message,dismissCommand};
}

