import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

function matchesSelector(selectorList, own) {
  return selectorList.split(',').map((part) => part.trim()).includes(own);
}

function makeStrip({ own = '.agenda-tabs', clientWidth = 200, clientHeight = 40, rect, active }) {
  const strip = {
    clientWidth,
    clientHeight,
    scrollLeft: 0,
    scrollTop: 0,
    getBoundingClientRect: () => rect,
    querySelector: (selector) => (selector.includes('is-active') ? active : null),
    querySelectorAll: () => [],
    matches: (selector) => matchesSelector(selector, own),
    closest: (selector) => (matchesSelector(selector, own) ? strip : null),
  };
  return strip;
}

const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });

function loadAutofit(strips) {
  const source = read('../../frontend/src/tab-autofit.ts');
  const code = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const frames = [];
  const observers = [];
  const windowListeners = {};
  const documentListeners = {};
  const env = {
    exports: {},
    console,
    window: {
      visualViewport: null,
      addEventListener: (type, fn) => { windowListeners[type] = fn; },
      removeEventListener: (type) => { delete windowListeners[type]; },
    },
    document: {
      fonts: undefined,
      querySelectorAll: () => strips,
      addEventListener: (type, fn) => { documentListeners[type] = fn; },
      removeEventListener: (type) => { delete documentListeners[type]; },
    },
    requestAnimationFrame: (fn) => { frames.push(fn); return frames.length; },
    cancelAnimationFrame: () => {},
    ResizeObserver: class {
      constructor(callback) { this.callback = callback; this.targets = []; observers.push(this); }
      observe(target) { this.targets.push(target); }
      disconnect() { this.targets = []; }
    },
  };
  vm.runInContext(code, vm.createContext(env));
  const flush = () => frames.splice(0).forEach((fn) => fn());
  return { mod: env.exports, flush, observers, windowListeners, documentListeners };
}

test('revealActiveTab rola a faixa ate a aba ativa ficar visivel e ignora faixas escondidas', () => {
  const hidden = box(300, 0, 80, 30);
  const strip = makeStrip({ rect: box(0, 0, 200, 40), active: { getBoundingClientRect: () => hidden } });
  const { mod } = loadAutofit([strip]);

  mod.revealActiveTab(strip);
  assert.equal(strip.scrollLeft, 180, 'deve rolar o suficiente para a borda direita da aba caber');

  const visible = makeStrip({ rect: box(0, 0, 200, 40), active: { getBoundingClientRect: () => box(10, 5, 60, 30) } });
  mod.revealActiveTab(visible);
  assert.equal(visible.scrollLeft, 0, 'aba ja visivel nao deve rolar');

  const collapsed = makeStrip({ clientWidth: 0, rect: box(0, 0, 0, 0), active: { getBoundingClientRect: () => hidden } });
  mod.revealActiveTab(collapsed);
  assert.equal(collapsed.scrollLeft, 0, 'faixa com tamanho zero (gaveta fechada) nao deve ser tocada');
});

test('initTabAutofit ressincroniza o indicador so quando o layout muda e junta varios avisos em um quadro', () => {
  const strip = makeStrip({ rect: box(0, 0, 200, 40), active: { getBoundingClientRect: () => box(10, 5, 60, 30) } });
  const { mod, flush, observers } = loadAutofit([strip]);
  let syncs = 0;
  const autofit = mod.initTabAutofit({ '.agenda-tabs': () => { syncs += 1; } });

  flush();
  assert.equal(syncs, 1, 'ajuste inicial uma vez');
  assert.ok(observers[0].targets.includes(strip), 'a faixa deve ser observada');

  observers[0].callback([{ target: strip }, { target: strip }]);
  observers[0].callback([{ target: strip }]);
  flush();
  assert.equal(syncs, 2, 'varios avisos no mesmo quadro viram uma unica ressincronizacao');

  autofit.dispose();
});

test('clique em aba apenas mantem a aba visivel e nao cancela a animacao do indicador', () => {
  const strip = makeStrip({ rect: box(0, 0, 200, 40), active: { getBoundingClientRect: () => box(300, 0, 80, 30) } });
  const { mod, flush, documentListeners, windowListeners } = loadAutofit([strip]);
  let syncs = 0;
  const autofit = mod.initTabAutofit({ '.agenda-tabs': () => { syncs += 1; } });
  flush();
  assert.equal(syncs, 1);

  strip.scrollLeft = 0;
  documentListeners.click({ target: strip });
  flush();
  assert.equal(syncs, 1, 'clique nao pode forcar o teleporte do indicador');
  assert.equal(strip.scrollLeft, 180, 'clique deve revelar a aba ativa');

  windowListeners.resize();
  flush();
  assert.equal(syncs, 2, 'resize da janela ressincroniza');

  autofit.dispose();
  assert.equal(windowListeners.resize, undefined, 'dispose remove o listener de resize');
  assert.equal(documentListeners.click, undefined, 'dispose remove o listener de clique');
});

test('main.ts e index.html usam o auto-ajuste em todas as faixas de abas', () => {
  const main = read('../../frontend/src/main.ts');
  const html = read('../../frontend/index.html');
  const module = read('../../frontend/src/tab-autofit.ts');

  assert.match(main, /import \{ initTabAutofit \} from ['"]\.\/tab-autofit\.ts['"]/);
  assert.match(main, /initTabAutofit\(\{\s*"\.agenda-tabs":/);
  assert.match(main, /if \(!btn\.offsetWidth\) return;/, 'indicador nao pode ser medido com largura zero');
  assert.doesNotMatch(
    main,
    /window\.addEventListener\("resize", \(\) => \{\s*if \(agendaDrawerEl/,
    'o listener antigo de resize do indicador deve ter sido substituido',
  );

  for (const selector of ['agenda-tabs', 'settings-nav-tabs', 'integration-tabs', 'voice-persona-tabs', 'face-backdrop-tabs']) {
    assert.ok(html.includes(selector), `index.html deve conter a faixa ${selector}`);
    assert.ok(module.includes(`.${selector}`), `tab-autofit.ts deve cobrir .${selector}`);
  }
});
