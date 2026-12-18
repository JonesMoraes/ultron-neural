import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import test from 'node:test';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));
const {JSDOM}=require('jsdom');
const ts=require('typescript');
const source=readFileSync(new URL('../../frontend/src/main.ts',import.meta.url),'utf8');
const palette=source.slice(source.indexOf('const LUNA_EMOTIONS_DEFAULT_PALETTE:'),source.indexOf('let hudBlackboardTimer:'));
const begin=source.indexOf('function showHolographicConatus(');
const finish=source.indexOf('(window as unknown as {',begin);
const escape=source.slice(source.indexOf('function escapeDiaryText('),source.indexOf('interface DiaryHudData'));
const code=ts.transpileModule(palette+source.slice(begin,finish)+escape,{compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
function setup(t){
  const dom=new JSDOM('<div id="hud"></div>',{runScripts:'outside-only'});
  t.after(()=>dom.window.close());
  const w=dom.window;
  Object.assign(w,{personaName:()=> "ULTRON",activePersona:"elo",hudMediaContainer:w.document.getElementById('hud'),hudMediaTimer:null,hudMediaExitTimer:null,
    clearAllHuds(){w.hudMediaContainer.textContent='';},playSound(){},applyState(){},setTimeout(){return 1;},clearTimeout(){}});
  w.eval(code);return w;
}
const bad='<img src=x onerror="bad()"><script>bad()</script>';
test('Conatus renders metadata and palette labels as inert text',t=>{
  const w=setup(t);
  w.showHolographicConatus({score:42,emotion:bad,affect:bad,word:bad,reflection:bad,category:bad,
    color:'#ec4899',palette:[{label:bad,category:bad,color:'#34d399'}]});
  const hud=w.hudMediaContainer;
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length,0);
  assert.equal(hud.querySelector('.hud-conatus-reflection-text').textContent,'“'+bad+'”');
  assert.equal(hud.querySelector('.hud-conatus-pill-name').textContent,bad);
  assert.equal(hud.querySelector('.hud-conatus-pill').title,bad+': '+bad.toUpperCase());
});
test('Conatus rejects color markup and CSS declarations while retaining valid palette colors',t=>{
  const w=setup(t);
  w.showHolographicConatus({score:42,affect:'teste',word:'TESTE',reflection:'texto',
    color:'red; background-image:url(https://example.invalid/leak)',
    palette:[{label:'teste',category:'Teste',color:'"><img src=x onerror="bad()">'},
      {label:'calma',category:'Teste',color:'#a78bfa'}]});
  const hud=w.hudMediaContainer;
  assert.equal(hud.querySelectorAll('img,[onerror]').length,0);
  assert.ok(!hud.innerHTML.includes('example.invalid'));
  assert.equal(hud.querySelectorAll('.hud-conatus-pill')[1].style.getPropertyValue('--pill-color'),'#a78bfa');
});
test('Conatus preserves a real zero score and bounds invalid numeric input',t=>{
  const w=setup(t);
  for(const [score,want] of [[0,'0'],[-7,'0'],[130,'100'],[NaN,'0'],[Infinity,'0']]){
    w.showHolographicConatus({score,affect:'teste',word:'TESTE',reflection:'texto'});
    assert.equal(w.hudMediaContainer.querySelector('.hud-conatus-score-num').textContent,want);
    assert.equal(w.hudMediaContainer.querySelector('.hud-conatus-meter-fill').style.width,want+'%');
  }
});
