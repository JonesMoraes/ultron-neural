import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const ts = require('typescript');
const source = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
function extract(start, end) {
  return ts.transpileModule(source.slice(source.indexOf(start), source.indexOf(end,source.indexOf(start))),
    {compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
}
function fixture() {
  const sockets=[], events=[], status=[];
  class Socket {
    constructor(url) {this.url=url;this.listeners={};sockets.push(this);}
    addEventListener(name, fn){this.listeners[name]=fn;}
    close(){this.listeners.close?.();}
    emit(data){this.listeners.message({data:JSON.stringify(data)});}
  }
  const ctx=vm.createContext({WebSocket:Socket,WS_URL:'ws://127.0.0.1:18765/',activePersona:'jinx',
    setConnected:value=>status.push(value),applyState(){},scheduleReconnect:()=>status.push('reconnect'),
    clearTimeout(){},holoWorkspace:{message:data=>events.push(data)},
    isDuplicateHudEvent:()=>false,showHolographicDiaryHud:data=>events.push(data),diaryDrawerEl:null});
  vm.runInContext('let ws=null;let reconnectTimer=null;\n'+extract('function connect():','function scheduleReconnect()'),ctx);
  return {ctx,sockets,events,status};
}
test('event socket subscribes to the active persona and rejects another persona payload',()=>{
  const {ctx,sockets,events}=fixture();ctx.connect();
  assert.equal(sockets[0].url,'ws://127.0.0.1:18765/?persona=jinx');
  sockets[0].emit({type:'diary_hud',persona:'elo',entry:{title:'elo-private'}});
  assert.equal(events.length,0);
  sockets[0].emit({type:'diary_hud',persona:'jinx',entry:{title:'jinx-note'}});
  assert.equal(events.length,2);
});
test('reconnection closes old socket and ignores its queued messages and close callbacks',()=>{
  const {ctx,sockets,events,status}=fixture();ctx.connect();
  ctx.activePersona='elo';ctx.connect();
  assert.equal(sockets[1].url,'ws://127.0.0.1:18765/?persona=elo');
  sockets[0].emit({type:'diary_hud',persona:'jinx'});
  sockets[0].listeners.close();sockets[0].listeners.open();
  assert.equal(events.length,0);assert.equal(status.length,0);
});
test('persona activation changes the event subscription without restarting an inactive live call',async()=>{
  let connected=0;
  const ctx=vm.createContext({personaSwitching:false,activePersona:'elo',liveActive:false,
    duoCallActive:false,duoCallPanelEl:null,duoCallButtonEl:null,duoCallStatusEl:null,
    document:{body:{classList:{toggle(){}}}},
    stopPersonaHandoffPlayback(){},
    showPersona:p=>{ctx.activePersona=p;},connect:()=>connected++,conversationLogEl:{innerHTML:''},personaToggleLabelEl:{textContent:''},personaToggleButtonEl:{classList:{toggle(){}},setAttribute(){}},
    loadRecentMemory:async()=>{},appendMessage(){},personaName:p=>p});
   ctx.window = ctx;
  vm.runInContext(extract('async function activatePersona(', 'const startupPersona:'), ctx);
  await ctx.activatePersona('jinx');assert.equal(connected,1);
});
test('an explicit persona handoff opens the duo call panel',async()=>{
  let connected=0;
  const panel={hidden:true,classList:{toggle(){}},querySelector:()=>null};
  const button={classList:{toggle(){}},setAttribute(){},title:''};
  const status={textContent:''};
  const ctx=vm.createContext({personaSwitching:false,activePersona:'elo',liveActive:false,duoCallActive:false,
    document:{body:{classList:{toggle(){}}}},
    duoCallPanelEl:panel,duoCallButtonEl:button,duoCallStatusEl:status,
    stopPersonaHandoffPlayback(){},personaHandoffGreeting:()=> 'O ULTRON chamou a JINX.',speakPersonaHandoffGreeting:async()=>{},
    showPersona:p=>{ctx.activePersona=p;},connect:()=>connected++,conversationLogEl:{innerHTML:''},personaToggleLabelEl:{textContent:''},personaToggleButtonEl:{classList:{toggle(){}},setAttribute(){}},
    loadRecentMemory:async()=>{},appendMessage(){},personaName:p=>p});
  ctx.window=ctx;
  vm.runInContext(extract('async function activatePersona(', 'const startupPersona:'),ctx);
  await ctx.activatePersona('jinx','elo');
  assert.equal(connected,1);
  assert.equal(ctx.duoCallActive,true);
  assert.equal(panel.hidden,false);
});
