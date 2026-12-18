import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const {JSDOM} = require('jsdom');
const ts = require('typescript');
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
const escape = source.slice(source.indexOf('function escapeDiaryText('), source.indexOf('interface DiaryHudData'));
const target = ts.ScriptTarget.ES2020;

function createDom(t) {
  const dom = new JSDOM('<div id="hud"></div>', {url:'http://127.0.0.1:13000/', runScripts:'outside-only'});
  t.after(() => dom.window.close());
  const w = dom.window;
  const hud = w.document.getElementById('hud');
  Object.assign(w, {clearAllHuds(){hud.textContent='';},
    playSound(){}, applyState(){}, setTimeout(){return 1;}, clearTimeout(){},
    hudSearchTimer:null, hudSearchExitTimer:null, hudFileActionTimer:null,
    hudFileActionExitTimer:null, hudMediaTimer:null, hudMediaExitTimer:null});
  return {w, hud};
}

export function setupHud(t, start, end, containerName, extras = '') {
  const begin = source.indexOf(start);
  const finish = source.indexOf(end, begin);
  if (begin < 0 || finish < 0) throw new Error('Production function boundary missing');
  const {w, hud} = createDom(t);
  w[containerName] = hud;
  w.eval(ts.transpileModule(extras + source.slice(begin, finish) + escape, {compilerOptions:{target}}).outputText);
  return {w, hud};
}

export function setupCard(t, name) {
  const {w, hud} = createDom(t);
  function loadModule(file, shared) {
    const src = readFileSync(new URL('../../frontend/src/hud/hud-' + file + '.ts', import.meta.url), 'utf8');
    const {outputText} = ts.transpileModule(src, {compilerOptions:{target, module:ts.ModuleKind.CommonJS}});
    const exports = {};
    w.eval('(function(exports, require){' + outputText + '\n})')(exports, id => {
      if (id === './hud-card' && shared) return shared;
      throw new Error('Unexpected HUD dependency ' + id);
    });
    return exports;
  }
  const card = {
    container:hud, timers:{display:null, exit:null},
    clearAllHuds:w.clearAllHuds, playSound:w.playSound, applyState:w.applyState,
    escapeText:w.eval(ts.transpileModule(escape, {compilerOptions:{target}}).outputText + '\nescapeDiaryText'),
  };
  const renderers = loadModule(name, loadModule('card'));
  if (renderers.createTelemetryHud) {
    const telemetry = renderers.createTelemetryHud(card);
    Object.assign(w, telemetry, {requestAnimationFrame: fn => fn()});
    return {w, hud};
  }
  for (const [key, render] of Object.entries(renderers)) w[key] = render.bind(null, card);
  return {w, hud};
}
