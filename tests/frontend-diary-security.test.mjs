import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
const require=createRequire(new URL('../frontend/package.json',import.meta.url));
const {JSDOM}=require('jsdom');
const ts=require('typescript');
const source=readFileSync(new URL('../frontend/src/main.ts',import.meta.url),'utf8');
const start=source.indexOf('// ── Holographic Diary HUD Notification');
const end=source.indexOf('function openDiaryDrawer(',start);
const code=ts.transpileModule(source.slice(start,end),{compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
function setup(t){
  const dom=new JSDOM('<div id="list"></div><div id="meta"></div><div id="body"></div><div id="pane"></div><div id="hud"></div>',{runScripts:'outside-only'});
  t.after(()=>dom.window.close());
  const w=dom.window;
  Object.assign(w,{personaName:()=> 'ULTRON',activePersona:'elo',diaryListPaneEl:w.document.getElementById('list'),
    diaryViewMetaEl:w.document.getElementById('meta'),diaryViewBodyEl:w.document.getElementById('body'),
    diaryViewPaneEl:w.document.getElementById('pane'),hudMediaContainer:w.document.getElementById('hud'),
    hudMediaTimer:null,hudMediaExitTimer:null,clearAllHuds:()=>{w.hudMediaContainer.textContent='';},
    playSound(){},applyState(){},setTimeout(){return 1;},clearTimeout(){},
  });
  w.eval(code+'\nwindow.setDiaryNotes=(notes)=>{diaryNotes=notes;};');return w;
}
const injection='<img src=x onerror="window.compromised=true"><script>bad()</script>';
function assertInert(node){assert.equal(node.querySelectorAll('img,script,[onerror]').length,0);}
test('diary list treats every user-authored metadata field as text',t=>{
  const w=setup(t);
  w.setDiaryNotes([{filename:'note.md',title:injection,date:injection,
    category:injection,tags:[injection],conatus_affect:injection,preview:injection}]);w.renderDiaryList();
  assertInert(w.diaryListPaneEl);
  assert.equal(w.diaryListPaneEl.querySelector('.diary-card-title').textContent,injection);
  assert.ok(w.diaryListPaneEl.textContent.includes(injection));
});
test('diary reader retains Markdown formatting but metadata cannot create elements',async t=>{
  const w=setup(t);
  w.fetch=async()=>({ok:true,json:async()=>({filename:'note.md',frontmatter:{date:injection,category:injection,conatus_affect:injection},
    body:'# Título\n\n**Destaque**\n\n'+injection})});
  await w.viewDiaryNote('note.md');
  assertInert(w.diaryViewMetaEl);assertInert(w.diaryViewBodyEl);
  assert.equal(w.diaryViewMetaEl.querySelector('.diary-card-category').textContent,injection);
  assert.equal(w.diaryViewBodyEl.querySelector('strong').textContent,'Destaque');
});
test('diary reader failure stays legible and never interpolates raw error HTML',async t=>{
  const w=setup(t);w.console={error(){}};
  w.fetch=async()=>{throw Error(injection);};
  await w.viewDiaryNote('note.md');
  assertInert(w.diaryViewBodyEl);
  assert.ok(w.diaryViewBodyEl.textContent.length>0);
  assert.ok(!w.diaryViewBodyEl.textContent.includes(injection));
});
test('diary HUD displays the actual nested entry sent by create_diary_entry',t=>{
  const w=setup(t);
  const venvPath = fileURLToPath(new URL(process.platform === 'win32' ? '../.venv/Scripts/python.exe' : '../.venv/bin/python', import.meta.url));
  const pythonCmd = existsSync(venvPath) ? venvPath : (process.platform === 'win32' ? 'python' : 'python3');
  const result=spawnSync(pythonCmd,['-c',`
import json,os,tempfile
with tempfile.TemporaryDirectory() as data:
    os.environ['ELO_DATA_DIR']=data
    import elo_diary
    print(json.dumps(elo_diary.create_diary_entry(title='Decisão de teste',content='Conteúdo registrado',category='aprendizado',tags='teste')))
`],{cwd:fileURLToPath(new URL('../',import.meta.url)),encoding:'utf8'});
  assert.equal(result.status,0,'local diary fixture must complete without a provider call');
  const entry=JSON.parse(result.stdout);
  w.showHolographicDiaryHud({type:'diary_hud',action:'created',entry});
  assert.equal(w.hudMediaContainer.querySelector('.hud-diary-title').textContent,'Decisão de teste');
  assert.ok(w.hudMediaContainer.textContent.includes('Conteúdo registrado'));
  assert.ok(w.hudMediaContainer.textContent.includes(entry.filename));
});
test('diary HUD preserves legacy flat payload without interpreting markup',t=>{
  const w=setup(t);
  w.showHolographicDiaryHud({title:injection,category:injection,filename:injection,tags:[injection],preview:injection});
  assertInert(w.hudMediaContainer);
  assert.equal(w.hudMediaContainer.querySelector('.hud-diary-title').textContent,injection);
});
