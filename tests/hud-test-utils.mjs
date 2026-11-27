import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const {JSDOM} = require('jsdom');
const ts = require('typescript');
const source = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
export function setupHud(t, start, end, containerName, extras = '') {
  const begin = source.indexOf(start);
  const finish = source.indexOf(end, begin);
  if (begin < 0 || finish < 0) throw new Error('Production function boundary missing');
  const escape = source.slice(source.indexOf('function escapeDiaryText('), source.indexOf('interface DiaryHudData'));
  const safeStart = source.indexOf('function safeHudText(');
  const safe = safeStart < 0 ? '' : source.slice(safeStart, source.indexOf('function showHolographicImage(', safeStart));
  const code = ts.transpileModule(extras + safe + source.slice(begin, finish) + escape,
    {compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
  const dom = new JSDOM('<div id="hud"></div>', {url:'http://127.0.0.1:13000/', runScripts:'outside-only'});
  t.after(() => dom.window.close());
  const w = dom.window;
  const hud = w.document.getElementById('hud');
  Object.assign(w, {[containerName]:hud, clearAllHuds(){hud.textContent='';},
    playSound(){}, applyState(){}, setTimeout(){return 1;}, clearTimeout(){},
    hudSearchTimer:null, hudSearchExitTimer:null, hudFileActionTimer:null,
    hudFileActionExitTimer:null, hudMediaTimer:null, hudMediaExitTimer:null});
  w.eval(code);
  return {w, hud};
}
