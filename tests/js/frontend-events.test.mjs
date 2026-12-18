import {loadModule} from './frontend-module.mjs';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
const filterSource = readFileSync(new URL('../../frontend/src/hud-event-filter.ts', import.meta.url), 'utf8');
const filter = {exports:{}};
vm.runInNewContext(ts.transpileModule(filterSource, {
  compilerOptions:{module:ts.ModuleKind.CommonJS, target:ts.ScriptTarget.ES2020}
}).outputText, filter);
const {createHudEventFilter} = filter.exports;
const duoSource = readFileSync(new URL('../../frontend/src/duo-conversation.ts', import.meta.url), 'utf8');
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
  const pending = new Map();
  const {createEventConnection} = loadModule('event-connection', {
    setTimeout(fn) { pending.set(fn, true); return fn; },
    clearTimeout(fn) { pending.delete(fn); },
  });
  const ctx=vm.createContext({createEventConnection, RECONNECT_INTERVAL_MS:2000,
    liveActive:false, currentMusicTrack:null, WebSocket:Socket,WS_URL:'ws://127.0.0.1:18765/',activePersona:'jinx',
    setConnected:value=>status.push(value),applyState(){},
    clearTimeout(){},holoWorkspace:{message:data=>events.push(data)},
    hudEvents:createHudEventFilter(()=>0),showHolographicDiaryHud:data=>events.push(data),diaryDrawerEl:null});
  vm.runInContext(extract('const eventConnection =', 'function teardownEloClient') +
    'globalThis.connection = eventConnection;', ctx);
  ctx.connect = ctx.connection.connect;
  return {ctx,sockets,events,status,pending};
}

test('closing twice schedules a single retry and shutdown cancels it', () => {
  const {ctx,sockets,pending} = fixture();
  ctx.connect();
  sockets[0].close();
  sockets[0].close();
  assert.equal(pending.size, 1);
  const [retry] = pending.keys();
  retry();
  assert.equal(sockets.length, 2);
  sockets[1].close();
  ctx.connection.dispose();
  assert.equal(pending.size, 0);
  retry();
  assert.equal(sockets.length, 2);
});
test('HUD suppresses repeats across sockets but retains distinct updates and resets on persona change',()=>{
  let now = 0;
  const hud = createHudEventFilter(()=>now);
  const track = {type:'music_hud',action:'play',track:{path:'a.mp3'}};
  assert.equal(hud.shouldSkip(track), false);
  assert.equal(hud.shouldSkip({...track, track:{path:'b.mp3'}}), false);
  now = 379;
  assert.equal(hud.shouldSkip(track), true);
  now = 380;
  assert.equal(hud.shouldSkip(track), false);
  for (const type of ['mcp_hud','agents_health_hud','chat_injected']) {
    assert.equal(hud.shouldSkip({type}), false);
    assert.equal(hud.shouldSkip({type}), false);
  }
  assert.equal(hud.shouldSkip({type:'time_hud'}), false);
  now += 699;
  assert.equal(hud.shouldSkip({type:'time_hud'}), true);
  now++;
  assert.equal(hud.shouldSkip({type:'time_hud'}), false);
  hud.clear();
  assert.equal(hud.shouldSkip({type:'time_hud'}), false);
});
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
    duoCallActive:false,duoTarget:'both',duoRequest:null,duoCallPanelEl:null,duoCallButtonEl:null,duoCallStatusEl:null,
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
  const ctx=vm.createContext({personaSwitching:false,activePersona:'elo',liveActive:false,duoCallActive:false,duoTarget:'both',duoRequest:null,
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

test('Dupla routes general, named and relayed requests without changing the active persona', () => {
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(ts.transpileModule(duoSource, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText, ctx);
  const route = (message, target) => Array.from(ctx.exports.planDuoTurn(message, target, 'elo'),
    turn => `${turn.persona}:${turn.role}`);
  assert.deepEqual(route('O que vocês acham?', 'both'), ['elo:reply', 'jinx:reply']);
  assert.deepEqual(route('Jinx, resume isso.', 'both'), ['jinx:reply']);
  assert.deepEqual(route('Jinx, pergunte ao ULTRON o que ele acha.', 'both'), ['jinx:ask', 'elo:answer']);
  assert.deepEqual(route('Pergunte pra Jinx sobre o plano.', 'both'), ['elo:ask', 'jinx:answer']);
  assert.deepEqual(route('Jinx e ULTRON, qual é a opinião de vocês?', 'jinx'), ['elo:reply', 'jinx:reply']);
});

test('Dupla generates the next turn during the first voice and plays voices in order', async () => {
  const requests = [];
  const playback = [];
  const messages = [];
  let releaseFirstVoice;
  const firstVoice = new Promise(resolve => { releaseFirstVoice = resolve; });
  const ctx = vm.createContext({
    AbortController, activePersona: 'elo', duoTarget: 'both', duoRequest: null, duoConversation: loadModule('duo-conversation').createDuoConversation(),
    sendButtonEl: {}, renderDuoCallPanel() {}, applyState() {}, liveActive: true,
    personaName: persona => persona, showError: error => assert.fail(error),
    appendMessage: (...args) => messages.push(args),
    interpretChatApiResponse: (ok, result) => ({ ok, reply: result.reply }),
    async fetch(url, options) {
      requests.push(JSON.parse(options.body));
      const reply = requests.length === 1 ? 'Você aprova o plano?' : 'Sim, aprovo.';
      return { ok: true, json: async () => ({ reply }) };
    },
    speakPersonaHandoffGreeting(text, persona) {
      playback.push(persona);
      return playback.length === 1 ? firstVoice : Promise.resolve();
    },
  });
  vm.runInContext(extract('async function sendDuoMessage(', 'async function sendChatMessage('), ctx);
  const turn = ctx.sendDuoMessage('Jinx, pergunte ao ULTRON sobre o plano.', null, true);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(requests.length, 2);
  assert.deepEqual(playback, ['jinx']);
  assert.deepEqual(messages.map(message => message[4]), [undefined, 'jinx', 'elo']);
  releaseFirstVoice();
  await turn;
  assert.match(requests[1].duo.context, /jinx: Você aprova o plano\?/);
  assert.deepEqual(playback, ['jinx', 'elo']);
  assert.deepEqual(messages.map(message => message[4]), [undefined, 'jinx', 'elo']);
  assert.equal(ctx.duoRequest, null);
});

test('an aborted duo turn cannot display a late reply or seed the next context', async () => {
  const duo = loadModule('duo-conversation').createDuoConversation();
  const controller = new AbortController();
  const base = {message:'test', target:'both', active:'elo', name: p => p};
  await duo.run({...base, signal:controller.signal, display:() => assert.fail(),
    ask:async () => { controller.abort(); return 'late'; }});
  const contexts = [];
  const next = {...base, target:'elo', signal:new AbortController().signal,
    display() {}, ask:async (p,r,ctx) => { contexts.push(ctx); return 'ok'; }};
  await duo.run(next);
  await duo.run(next);
  duo.reset();
  await duo.run(next);
  assert.equal(contexts[0], '');
  assert.match(contexts[1], /elo: ok/);
  assert.equal(contexts[2], '');
});
