// Testes do Marketplace MCP do frontend (settings.ts + marketplace.js).
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

const settingsHtml = readFileSync(new URL('../frontend/index.html', import.meta.url), 'utf8');
const settingsSource = readFileSync(new URL('../frontend/src/settings.ts', import.meta.url), 'utf8');
const settingsCode = ts.transpileModule(settingsSource, {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;

const marketplaceHtml = readFileSync(
  new URL('../frontend/recovered/index.html', import.meta.url), 'utf8');
const marketplaceSource = readFileSync(
  new URL('../frontend/recovered/assets/marketplace.js', import.meta.url), 'utf8');

const cfg = {
  has_api_key: false, api_key_masked: '', user_name: 'Comprador', agent_name: 'Orion',
  jinx_name: 'Aurora', voice: 'Enceladus', jinx_voice: 'Aoede',
  soul: '', jinx_soul: '', available_voices: [], permissions: {},
  allowed_paths: [], mcp_servers: [], location: {},
};

const PRESETS = [
  {
    id: 'github-mcp', name: 'GitHub (Oficial)', category: 'Repositórios & Código',
    description: 'Servidor oficial do GitHub', icon: '🐙', version: '2.3.0',
    runtime: 'binary', command: 'C:/Temp/Ultron/github-mcp-server.exe', args: ['stdio'],
    env: {}, secret_env: ['GITHUB_PERSONAL_ACCESS_TOKEN'], tools_count: '46',
    detected: true, detected_version: '2.3.0', installed: false,
  },
  {
    id: 'filesystem-mcp', name: 'Filesystem', category: 'Arquivos & Pastas',
    description: 'Acesso a pastas', icon: '📁', version: '2.4.1',
    runtime: 'npx', command: 'npx', args: ['-y', 'pkg@2.4.1'],
    env: {}, secret_env: [], tools_count: '16',
    detected: true, detected_version: '2.4.1', installed: true,
  },
];

async function setupSettings(t) {
  const dom = new JSDOM(settingsHtml, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const writes = [];
  dom.window.fetch = async (url, options) => {
    if (String(url).includes('/api/mcp/presets')) {
      return { ok: true, json: async () => ({ presets: structuredClone(PRESETS) }) };
    }
    if (options?.method === 'POST') {
      writes.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ ok: true, config: cfg }) };
    }
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + settingsCode + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 30));
  return { window: dom.window, doc: dom.window.document, writes };
}

async function setupMarketplace(t, overrides = {}) {
  const dom = new JSDOM(marketplaceHtml, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const posts = [];
  const getPayload = { presets: structuredClone(PRESETS), ...overrides };
  dom.window.fetch = async (url, options) => {
    if (options?.method === 'POST') {
      posts.push({ url: String(url), body: JSON.parse(options.body) });
      return { ok: true, json: async () => ({ ok: true, requires_env: [] }) };
    }
    return { ok: true, json: async () => structuredClone(getPayload) };
  };
  // O módulo é avaliado dentro da janela do JSDOM para que `document`
  // e `fetch` resolvam para o DOM de teste.
  const source = marketplaceSource.replace(/^export\s+/gm, '');
  dom.window.eval(source);
  dom.window.initMarketplace();
  await new Promise(resolve => setTimeout(resolve, 30));
  return { window: dom.window, doc: dom.window.document, posts };
}


test('marketplace renders curated cards with verified tool counts', async t => {
  const { doc } = await setupMarketplace(t);
  const grid = doc.getElementById('marketplace-grid');
  assert.ok(grid, 'grid do marketplace ausente');
  const cards = grid.querySelectorAll('.mkt-card');
  assert.equal(cards.length, 2);
  const badge = cards[0].querySelector('.mkt-tools-badge').textContent;
  assert.match(badge, /46 tools/);
});

test('marketplace escapes dynamic text instead of injecting raw HTML', async t => {
  const { doc } = await setupMarketplace(t, {
    presets: [{ ...PRESETS[0], name: '<img src=x onerror=alert(1)>' }],
  });
  const grid = doc.getElementById('marketplace-grid');
  assert.equal(grid.querySelectorAll('img').length, 0, 'HTML do preset não pode ser injetado');
  assert.match(grid.textContent, /<img src=x onerror=alert\(1\)>/);
});

test('marketplace filters by category and by free-text search', async t => {
  const { doc } = await setupMarketplace(t);
  const search = doc.getElementById('marketplace-search');
  search.value = 'filesystem';
  search.dispatchEvent(new doc.defaultView.Event('input'));
  await new Promise(resolve => setTimeout(resolve, 20));
  let cards = doc.getElementById('marketplace-grid').querySelectorAll('.mkt-card');
  assert.equal(cards.length, 1);
  assert.match(cards[0].textContent, /Filesystem/);

  search.value = '';
  search.dispatchEvent(new doc.defaultView.Event('input'));
  const chip = doc.querySelector('[data-mkt-category="Repositórios & Código"]');
  chip.dispatchEvent(new doc.defaultView.MouseEvent('click', { bubbles: true }));
  await new Promise(resolve => setTimeout(resolve, 20));
  cards = doc.getElementById('marketplace-grid').querySelectorAll('.mkt-card');
  assert.equal(cards.length, 1);
  assert.match(cards[0].textContent, /GitHub/);
});

test('marketplace asks for credentials before installing a server that needs them', async t => {
  const { doc, posts } = await setupMarketplace(t);
  const card = doc.querySelector('.mkt-card[data-preset-id="github-mcp"]');
  card.querySelector('.mkt-install-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const dialog = doc.getElementById('marketplace-install-dialog');
  assert.equal(dialog.classList.contains('is-closed'), false, 'o modal de credenciais deve abrir');
  const field = doc.querySelector('#marketplace-install-fields input[data-env-name]');
  assert.ok(field, 'o campo da credencial deve ser criado');
  assert.equal(field.type, 'password', 'a credencial não pode ser exibida em texto puro');
  assert.equal(posts.length, 0, 'não deve instalar antes de receber a credencial');
});

test('marketplace installs a server after the credential is confirmed', async t => {
  const { doc, posts } = await setupMarketplace(t);
  const card = doc.querySelector('.mkt-card[data-preset-id="github-mcp"]');
  card.querySelector('.mkt-install-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const field = doc.querySelector('#marketplace-install-fields input[data-env-name]');
  field.value = 'token-de-teste';
  doc.getElementById('marketplace-install-confirm').click();
  await new Promise(resolve => setTimeout(resolve, 60));
  assert.ok(posts.length >= 1, 'a instalação deve chamar a API do backend');
  assert.equal(posts[0].url.endsWith('/api/mcp/presets/install'), true);
  assert.equal(posts[0].body.id, 'github-mcp');
  assert.equal(posts[0].body.env.GITHUB_PERSONAL_ACCESS_TOKEN, 'token-de-teste');
});

test('settings panel exposes the marketplace toolbar and install dialog', async t => {
  const { doc } = await setupSettings(t);
  assert.ok(doc.getElementById('mcp-marketplace-search'), 'campo de busca ausente');
  assert.ok(doc.getElementById('mcp-marketplace-category'), 'filtro de categoria ausente');
  assert.ok(doc.getElementById('mcp-marketplace-refresh'), 'botão atualizar ausente');
  assert.ok(doc.getElementById('mcp-install-dialog'), 'modal de instalação ausente');
  assert.ok(doc.getElementById('mcp-install-fields'), 'container de credenciais ausente');
});
