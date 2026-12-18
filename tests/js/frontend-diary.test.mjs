import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
function functionCode(start, end) {
  const code = source.slice(source.indexOf(start), source.indexOf(end, source.indexOf(start)));
  return ts.transpileModule(code, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText;
}
const code = functionCode('async function fetchDiaryNotes()', 'function renderDiaryList()')
  + functionCode('async function viewDiaryNote(', 'function openDiaryDrawer(')
  + functionCode('async function openDiaryFolder()', '(window as unknown as {')
  + functionCode('function clearAllHuds()', '// ── HUD Event Deduplication Guard')
  + functionCode('function showPersona(', "window.addEventListener('elo:config-updated'");
function context(fetch) {
  const win = {};
  const ctx = vm.createContext({ activePersona:'jinx', fetch, encodeURIComponent, console, window: win,
    diaryListPaneEl:{innerHTML:'old-list'}, diaryViewBodyEl:{innerHTML:'old-note'},
    diaryViewMetaEl:{innerHTML:'old-meta'}, diaryViewPaneEl:{classList:{remove(){},add(){}}},
    renderDiaryList(){}, updateDiaryNotificationBadge(){}, refreshDiaryBadgeSilently(){}, renderMarkdown: text => text, personaName: name => name,
    document:{documentElement:{dataset:{}},getElementById:()=>null,querySelector:()=>null},
    orb:{setPersona(){}},isFaceActive:false,chatInputEl:{placeholder:''},diaryDrawerEl:null,duoCallActive:false,
    recentHistory: {cancel() {}},
    telemetry:{resetScan(){}},clearCardTimers(){},hudSearchCard:{},hudClockCard:{},hudFileActionCard:{},hudSportsCard:{},
    hudSearchContainer:null,hudClockContainer:null,hudFileActionContainer:null,hudSportsContainer:null,
    hudMediaContainer:{innerHTML:'old-persona-private-HUD',classList:{remove(){}}},
    hudBlackboardContainer:null,hudWordContainer:null,
    hudEvents:new Map([['diary_hud',123]]),hudMediaTimer:1,hudMediaExitTimer:2,
    clearTimeout(){},
  });
  vm.runInContext('let diaryNotes=[]; let diaryListLoadId=0; let diaryNoteLoadId=0;\n'+code, ctx);
  return ctx;
}
test('list and folder requests select active persona', async () => {
  const urls=[];
  const ctx=context(async url=>{urls.push(url);return {ok:true,json:async()=>({notes:[]})};});
  await ctx.fetchDiaryNotes(); await ctx.openDiaryFolder();
  assert.deepEqual(urls,['/api/diary?persona=jinx','/api/diary/open-folder?persona=jinx']);
});

test('switching persona removes private HUD and dedup state from the previous conversation',()=>{
  const ctx=context(()=>{throw Error('unexpected network');});
  ctx.showPersona('elo');
  assert.equal(ctx.hudMediaContainer.innerHTML,'');
  assert.equal(ctx.hudEvents.size,0);
  assert.equal(ctx.hudMediaTimer,null);assert.equal(ctx.hudMediaExitTimer,null);
});
test('late list cannot display notes from previous persona', async () => {
  let resolve;
  const ctx=context(()=>new Promise(r=>{resolve=r;}));
  const pending=ctx.fetchDiaryNotes(); ctx.activePersona='elo';
  resolve({ok:true,json:async()=>({notes:[{title:'jinx-private'}]})}); await pending;
  assert.equal(vm.runInContext('diaryNotes.length',ctx),0);
});
test('late note cannot display content from previous persona', async () => {
  let resolve; let url;
  const ctx=context(request=>{url=request;return new Promise(r=>{resolve=r;});});
  const pending=ctx.viewDiaryNote('note.md'); ctx.activePersona='elo';
  resolve({ok:true,json:async()=>({content:'jinx-private'})}); await pending;
  assert.equal(url,'/api/diary/note?persona=jinx&file=note.md');
  assert.ok(!ctx.diaryViewBodyEl.innerHTML.includes('jinx-private'));
});
test('switching persona immediately clears the open diary and cached notes', () => {
  const ctx=context(()=>{throw Error('unexpected network');});
  vm.runInContext('diaryNotes=[{title:"old-persona-private"}];',ctx);
  ctx.showPersona('elo');
  assert.equal(vm.runInContext('diaryNotes.length',ctx),0);
  assert.equal(ctx.diaryViewBodyEl.innerHTML,'');
  assert.equal(ctx.diaryViewMetaEl.innerHTML,'');
});
