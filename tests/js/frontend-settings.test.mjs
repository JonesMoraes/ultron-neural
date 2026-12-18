import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import test from 'node:test';
const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');
const html = readFileSync(new URL('../../frontend/index.html', import.meta.url), 'utf8');
const source = readFileSync(new URL('../../frontend/src/settings.ts', import.meta.url), 'utf8');
const styleCss = readFileSync(new URL('../../frontend/src/style.css', import.meta.url), 'utf8');
const capabilitySource = readFileSync(new URL('../../frontend/src/settings-capabilities.js', import.meta.url), 'utf8');
const compilerOptions = { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 };
const code = ts.transpileModule(source, { compilerOptions }).outputText;
const cfg = {
  has_api_key: false, api_key_masked: '', user_name: 'Comprador', agent_name: 'Orion',
  jinx_name: 'Aurora', voice: 'Enceladus', jinx_voice: 'Aoede',
  soul: 'Diretriz Orion', jinx_soul: 'Diretriz Aurora',
  available_voices: [
    { id: 'Enceladus', name: 'Enceladus', gender: 'masculina', description: '', is_default: true },
    { id: 'Aoede', name: 'Aoede', gender: 'feminina', description: '', is_default: false },
  ],
  permissions: { files: true, internet: false, browser: false, computer: false, terminal: false, media: false },
  allowed_paths: ['C:\\Pasta permitida'], mcp_servers: [], location: { city: 'São Paulo', state: 'SP' },
};
async function setup(t, overrides = {}) {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const writes = [];
  dom.window.fetch = async (url, options) => {
    if (String(url).includes('/api/ui/state')) {
      return { ok: true, json: async () => ({ ok: true }) };
    }
    if (options?.method === 'POST') {
      writes.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ ok: true, config: cfg }) };
    }
    return { ok: true, json: async () => structuredClone({ ...cfg, ...overrides }) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  return { window: dom.window, doc: dom.window.document, writes };
}

test('settings loads independent Jinx identity and permissions into real controls', async t => {
  const { doc } = await setup(t);
  assert.equal(doc.getElementById('setting-jinx-name')?.value, 'Aurora');
  assert.equal(doc.getElementById('setting-jinx-voice')?.value, 'Aoede');
  assert.equal(doc.getElementById('setting-jinx-soul')?.value, 'Diretriz Aurora');
  assert.equal(doc.getElementById('permission-files')?.checked, true);
  assert.equal(doc.getElementById('permission-terminal')?.checked, false);
  assert.equal(doc.getElementById('setting-allowed-paths')?.value, 'C:\\Pasta permitida');
});

test('settings loads and saves the selected chat provider and model without key values', async t => {
  const { doc, writes } = await setup(t, { reasoning: {
    chat_provider: 'openai',
    openai: { model: 'gpt-4.1-mini', key_bank: { total: 0, keys: [] } },
    anthropic: { model: 'claude-sonnet-4-6', key_bank: { total: 0, keys: [] } },
  } });
  assert.equal(doc.getElementById('setting-chat-provider').value, 'openai');
  assert.equal(doc.getElementById('setting-openai-model').value, 'gpt-4.1-mini');
  doc.getElementById('setting-chat-provider').value = 'anthropic';
  doc.getElementById('setting-anthropic-model').value = 'claude-sonnet-4-6';
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(writes[0].reasoning.chat_provider, 'anthropic');
  assert.equal(writes[0].reasoning.anthropic.model, 'claude-sonnet-4-6');
  assert.doesNotMatch(JSON.stringify(writes[0].reasoning), /sk-(?:proj|ant)-/);
});

test('provider JSON import reports counts and renders only masked keys', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  const imported = {
    ...cfg,
    reasoning: {
      chat_provider: 'gemini',
      openai: { model: 'gpt-4.1-mini', key_bank: { total: 2, keys: [
        { id: 'openai-1', label: 'OpenAI principal', masked: 'sk-p••••1111', active: true, status: 'untested' },
        { id: 'openai-2', label: 'Reserva', masked: 'sk-p••••2222', active: false, status: 'untested' },
      ] } },
      anthropic: { model: 'claude-sonnet-4-6', key_bank: { total: 1, keys: [{ id: 'anthropic-1', label: '<img src=x>', masked: 'sk-a••••2222', active: true, status: 'untested' }] } },
    },
  };
  dom.window.fetch = async (url, options) => {
    if (String(url).startsWith('/api/config/provider-keys/') && String(url) !== '/api/config/provider-keys/import') {
      if (String(url) !== '/api/ui/state') calls.push({ url: String(url), body: JSON.parse(options.body) });
    }
    if (String(url) === '/api/config/provider-keys/import') {
      calls.push(JSON.parse(options.body));
      return { ok: true, status: 200, json: async () => ({ ok: true, added: 2, duplicates: 1, config: imported }) };
    }
    if (options?.method === 'POST') return { ok: true, json: async () => ({ ok: true, config: imported }) };
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  const file = { name: 'chaves.json', size: 128, text: async () => JSON.stringify({ providers: {
    gemini: [{ key: 'AIzaSyFakeGeminiKey111111', label: 'Gemini' }],
    openai: [{ api_key: 'sk-proj-FakeOpenAIKey2222', label: 'OpenAI principal' }],
    anthropic: ['sk-ant-FakeAnthropicKey3333'],
  } }) };
  Object.defineProperty(dom.window.document.getElementById('provider-keys-json'), 'files', { configurable: true, value: [file] });
  dom.window.document.getElementById('provider-keys-import-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.equal(calls.length, 1);
  assert.equal(calls[0].providers.openai[0].key, 'sk-proj-FakeOpenAIKey2222');
  assert.match(dom.window.document.getElementById('provider-keys-status').textContent, /2 adicionada\(s\), 1 duplicada\(s\)/);
  const banks = dom.window.document.getElementById('provider-key-banks');
  assert.match(banks.textContent, /sk-p••••1111/);
  assert.equal(banks.querySelectorAll('img,script').length, 0);
  assert.equal(dom.window.document.getElementById('provider-keys-json').value, '');
  const clickProviderAction = async label => {
    [...dom.window.document.querySelectorAll('.provider-key-row button')]
      .find(button => button.textContent === label)?.click();
    await new Promise(resolve => setTimeout(resolve, 20));
  };
  await clickProviderAction('Ativar');
  await clickProviderAction('Testar');
  await clickProviderAction('Remover');
  assert.ok(calls.some(call => call.url?.endsWith('/activate') && call.body.provider === 'openai'));
  assert.ok(calls.some(call => call.url?.endsWith('/test') && call.body.id === 'openai-1'));
  assert.ok(calls.some(call => call.url?.endsWith('/remove') && call.body.provider === 'openai'));
});

test('invalid provider JSON never sends or echoes the credential text', async t => {
  const { doc, window } = await setup(t);
  const secret = 'sk-proj-never-echo-this-key';
  let posts = 0;
  window.fetch = async (_url, options) => {
    if (options?.method === 'POST') posts += 1;
    return { ok: true, status: 200, json: async () => structuredClone(cfg) };
  };
  const file = { name: 'invalido.json', size: 80, text: async () => `{"providers":"${secret}"` };
  Object.defineProperty(doc.getElementById('provider-keys-json'), 'files', { configurable: true, value: [file] });
  doc.getElementById('provider-keys-import-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.match(doc.getElementById('provider-keys-status').textContent, /JSON válido/i);
  assert.doesNotMatch(doc.getElementById('provider-keys-status').textContent, new RegExp(secret));
  assert.equal(doc.getElementById('provider-keys-json').value, '');
  assert.equal(posts, 0);
});

test('provider JSON import accepts root provider lists and Google Gemini alias', async t => {
  const { doc, window } = await setup(t);
  const imported = { ...cfg, provider_api_key_banks: { kimi: { total: 1, keys: [
    { id: 'kimi-1', label: 'Kimi', masked: 'sk-k••••2222', active: true, status: 'untested' },
  ] } } };
  let request;
  window.fetch = async (url, options) => {
    if (String(url) === '/api/config/provider-keys/import') {
      request = JSON.parse(options.body);
      return { ok: true, status: 200, json: async () => ({ ok: true, added: 2, duplicates: 0, config: imported }) };
    }
    if (options?.method === 'POST') return { ok: true, json: async () => ({ ok: true, config: imported }) };
    return { ok: true, status: 200, json: async () => structuredClone(cfg) };
  };
  const file = { name: 'APIs JONES.json', size: 128, text: async () => JSON.stringify({
    google_gemini: ['AIzaSyFakeRootGeminiKey1111'],
    kimi: ['sk-kimi-FakeRootProviderKey2222'],
  }) };
  Object.defineProperty(doc.getElementById('provider-keys-json'), 'files', { configurable: true, value: [file] });
  doc.getElementById('provider-keys-import-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.deepEqual(Object.keys(request.providers).sort(), ['gemini', 'kimi']);
  assert.equal(request.providers.gemini[0], 'AIzaSyFakeRootGeminiKey1111');
  assert.match(doc.getElementById('provider-keys-status').textContent, /2 adicionada\(s\)/);
  assert.match(doc.getElementById('provider-key-banks').textContent, /Kimi/);
  assert.doesNotMatch(doc.getElementById('provider-keys-status').textContent, /FakeRoot/);
});

test('tool capability catalog loads, filters, and renders tool descriptions as text', async t => {
  const dom = new JSDOM(`<!doctype html><details id="tool-capability-catalog"><input id="tool-capability-search"><button id="tool-capability-refresh"></button><p id="tool-capability-status"></p><div id="tool-capability-list"></div></details>`, { runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  dom.window.AbortSignal.timeout ||= () => undefined;
  let loads = 0;
  dom.window.fetch = async () => {
    loads += 1;
    return { ok: true, json: async () => ({ ok: true, total: 2, tools: [
      { name: 'read_file', group: 'files', group_label: 'Arquivos', state: 'denied', description: '<img src=x onerror=alert(1)>' },
      { name: 'get_current_time', group: 'local', group_label: 'Funções locais', state: 'available', description: 'Consulta o relógio.' },
    ] }) };
  };
  dom.window.eval(capabilitySource);
  const details = dom.window.document.getElementById('tool-capability-catalog');
  details.open = true;
  details.dispatchEvent(new dom.window.Event('toggle'));
  await new Promise(resolve => setTimeout(resolve, 25));
  const list = dom.window.document.getElementById('tool-capability-list');
  assert.match(list.textContent, /read_file/);
  assert.equal(list.querySelectorAll('img').length, 0);
  assert.match(list.textContent, /Bloqueada pela permissão/);
  const search = dom.window.document.getElementById('tool-capability-search');
  search.value = 'relógio';
  search.dispatchEvent(new dom.window.Event('input'));
  assert.match(list.textContent, /get_current_time/);
  assert.doesNotMatch(list.textContent, /read_file/);
  dom.window.document.getElementById('tool-capability-refresh').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.equal(loads, 2);
});

test('TypeScript settings catalog reflects the permission diagnostics endpoint', async t => {
  const { doc, window } = await setup(t);
  window.AbortSignal.timeout ||= () => undefined;
  window.fetch = async url => String(url) === '/api/tool-policy/catalog'
    ? { ok: true, status: 200, json: async () => ({ ok: true, total: 1, tools: [
      { name: 'read_file', group: 'files', group_label: 'Arquivos', state: 'denied', description: 'Lê um arquivo.' },
    ] }) }
    : { ok: true, status: 200, json: async () => structuredClone(cfg) };
  assert.equal(doc.getElementById('tool-capability-search').value, '');
  doc.getElementById('tool-capability-refresh').click();
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.match(doc.getElementById('tool-capability-list').textContent, /read_file/, doc.getElementById('tool-capability-status').textContent);
  assert.match(doc.getElementById('tool-capability-status').textContent, /1 de 1 funções/);
});

test('settings save sends both personas and explicit permissions without exposing stored key', async t => {
  const { doc, writes } = await setup(t);
  assert.ok(doc.getElementById('setting-jinx-name'), 'controle Jinx ausente');
  doc.getElementById('setting-jinx-name').value = 'Nova Aurora';
  doc.getElementById('permission-internet').checked = true;
  doc.getElementById('setting-allowed-paths').value = 'C:\\Trabalhos\nD:\\Projetos';
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(writes[0].agent_name, 'Orion');
  assert.equal(writes[0].jinx_name, 'Nova Aurora');
  assert.equal(writes[0].jinx_voice, 'Aoede');
  assert.equal(writes[0].jinx_soul, 'Diretriz Aurora');
  assert.equal(writes[0].permissions.internet, true);
  assert.equal(writes[0].permissions.terminal, false);
  assert.deepEqual(writes[0].allowed_paths, ['C:\\Trabalhos', 'D:\\Projetos']);
  assert.equal(Object.hasOwn(writes[0], 'gemini_api_key'), false);
});

test('adding a new MCP starts disabled instead of granting permission silently', async t => {
  const { doc } = await setup(t);
  doc.getElementById('mcp-btn-add').click();
  assert.equal(doc.getElementById('mcp-form-enabled').checked, false);
});

test('changing settings tab starts at the top instead of hiding its heading', async t => {
  const { doc } = await setup(t);
  const pane = doc.querySelector('.settings-content-pane');
  pane.scrollTop = 200;
  doc.querySelector('[data-tab="soul"]').click();
  assert.equal(pane.scrollTop, 0);
});

test('enabling an MCP does not claim a connection or an invented tool count', async t => {
  const { doc } = await setup(t, { mcp_servers: [{ id: 'test', name: 'Servidor teste',
    command: 'node', args: [], enabled: true }] });
  const status = doc.querySelector('.mcp-status-text').textContent;
  assert.match(status, /não verificada/i);
  assert.doesNotMatch(status, /Conectado|11 ferramentas/i);
});

test('MCP card test saves the current configuration and shows actionable diagnostics', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  dom.window.fetch = async (url, options) => {
    if (options?.method === 'POST') {
      if (String(url) !== '/api/ui/state') calls.push({ url: String(url), body: JSON.parse(options.body) });
      if (String(url) === '/api/mcp/test') {
        return { ok: false, status: 400, json: async () => ({
          ok: false, code: 'credentials_missing', error: 'Credenciais necessárias: NOTION_TOKEN',
        }) };
      }
      return { ok: true, status: 200, json: async () => ({ ok: true }) };
    }
    return { ok: true, status: 200, json: async () => structuredClone({
      ...cfg, mcp_servers: [{ id: 'notion-mcp', name: 'Notion', enabled: true,
        command: 'npx', args: ['-y', 'notion-mcp'], env: {} }],
    }) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));

  const doc = dom.window.document;
  doc.querySelector('.mcp-test-btn').click();
  await new Promise(resolve => setTimeout(resolve, 30));

  assert.deepEqual(calls.map(call => call.url), ['/api/config', '/api/mcp/test']);
  assert.equal(calls[1].body.id, 'notion-mcp');
  assert.match(doc.querySelector('.mcp-status-text').textContent, /NOTION_TOKEN/);
});

test('bulk integration test saves once and checks enabled integrations across tabs', async t => {
  const { window, doc } = await setup(t, {
    mcp_servers: [
      { id: 'reference-mcp', name: 'Referência', enabled: true },
      { id: 'github-mcp', name: 'GitHub', enabled: true },
      { id: 'openai-codex', name: 'Codex', enabled: true },
      { id: 'paused', name: 'Pausada', enabled: false },
    ],
  });
  const button = doc.getElementById('mcp-btn-test-all');
  assert.equal(button.closest('[role="tabpanel"]'), null);
  doc.querySelector('[data-id="github-mcp"]').hidden = true;
  doc.querySelector('[data-id="openai-codex"]').hidden = true;
  const requests = [];
  window.fetch = async (path, options) => {
    const body = JSON.parse(options.body);
    requests.push({ path, body });
    if (path === '/api/mcp/test' && body.id === 'github-mcp') {
      return { ok: false, status: 400, json: async () => ({ ok: false, error: 'Token necessário.' }) };
    }
    return { ok: true, status: 200, json: async () => ({ ok: true, tool_count: 2 }) };
  };
  button.click();
  assert.equal(button.disabled, true);
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual(requests.map(({ path, body }) => [path, body.id]), [
    ['/api/config', undefined], ['/api/mcp/test', 'reference-mcp'],
    ['/api/mcp/test', 'github-mcp'], ['/api/mcp/test', 'openai-codex'],
  ]);
  assert.match(doc.getElementById('mcp-test-all-status').textContent, /2 de 3 integrações responderam/);
  assert.match(doc.querySelector('[data-id="github-mcp"] .mcp-status-text').textContent, /Token necessário/);
  assert.equal(button.disabled, false);
});

test('integration repair retries failed entries and guides credential entry with an immediate retest', async t => {
  const servers = [
    { id: 'everything-mcp', name: 'Everything', command: 'npx', args: ['-y', 'fixture'], enabled: true },
    { id: 'private-mcp', name: 'Conector privado', auth_header_env: 'SERVICE_TOKEN', url: 'https://example.com/mcp', enabled: true },
    { id: 'ready', name: 'Pronto', command: 'node', enabled: true },
  ];
  const { window, doc } = await setup(t, { mcp_servers: servers });
  const postCalls = [];
  let credentialSaved = false;
  const response = (data, status = 200) => ({ ok: status === 200, status, json: async () => data });
  window.fetch = async (path, options) => {
    const body = JSON.parse(options.body);
    postCalls.push([path, body]);
    if (path === '/api/config') {
      credentialSaved ||= body.mcp_servers?.some(server => server.env?.SERVICE_TOKEN === 'fake-token');
      return response({ ok: true, config: { ...cfg, mcp_servers: body.mcp_servers.map(server => ({
        ...server, env: credentialSaved && server.id === 'private-mcp' ? { SERVICE_TOKEN: '••••' } : server.env,
      })) } });
    }
    if (body.id === 'everything-mcp') {
      if (!body.repair) return response({ ok: false, code: 'command_missing', error: 'Executável ausente.' }, 400);
      return response({ ok: true, repaired: true, tool_count: 2, config: {
        mcp_servers: [{ id: 'everything-mcp', command: 'repaired.cmd', args: [] }],
      } });
    }
    if (body.id === 'private-mcp' && !credentialSaved) {
      return response({ ok: false, code: 'credentials_missing', missing_credentials: ['SERVICE_TOKEN'], error: 'Credencial necessária.' }, 400);
    }
    return response({ ok: true, tool_count: 1 });
  };
  const repair = doc.getElementById('mcp-btn-repair');
  assert.equal(repair.disabled, true);
  doc.getElementById('mcp-btn-test-all').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.equal(repair.disabled, false);
  repair.click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.deepEqual(postCalls.filter(([, body]) => body.repair).map(([, body]) => body.id), ['everything-mcp', 'private-mcp']);
  assert.match(doc.getElementById('mcp-test-all-status').textContent, /1 de 2 integrações voltaram/);
  const guide = doc.getElementById('mcp-repair-guide');
  assert.equal(guide.open, true);
  assert.equal(guide.querySelectorAll('li').length, 1);
  guide.querySelector('button').click();
  const credential = doc.querySelector('#mcp-repair-fields input');
  assert.equal(credential.type, 'password');
  credential.value = 'fake-token';
  doc.getElementById('mcp-form-save-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.equal(credentialSaved, true);
  assert.equal(guide.hidden, true);
  assert.equal(repair.disabled, true);
  assert.equal(doc.getElementById('mcp-edit-dialog').classList.contains('is-closed'), true);
  assert.match(doc.getElementById('setting-mcp').value, /repaired\.cmd/);
  assert.doesNotMatch(doc.getElementById('setting-mcp').value, /fake-token/);
});

test('bulk key test checks reserves, imported keys and local results without submitting drafts', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const config = {
    ...cfg,
    has_api_key: true,
    api_key_bank: { keys: [
      { id: 'gemini-main', label: 'Principal', active: true },
      { id: 'gemini-reserve', label: 'Reserva', active: false },
    ] },
    provider_api_key_banks: {
      openai: { keys: [{ id: 'oa-1', label: 'OpenAI importada' }] },
      other: { keys: [{ id: 'other-1', label: 'Provedor sem teste' }] },
    },
  };
  const requests = [];
  const win = dom.window;
  win.fetch = async (path, options) => {
    if (path === '/api/config') return { ok: true, json: async () => structuredClone(config) };
    if (path === '/api/config/keys/test' || path === '/api/config/provider-keys/test') {
      const body = JSON.parse(options.body);
      requests.push({ path, body });
      const limited = body.id === 'gemini-reserve';
      return { ok: true, json: async () => ({ ok: !limited, error_code: limited ? 'rate_limit' : '', config }) };
    }
    return { ok: true, json: async () => ({ ok: true }) };
  };
  win.localTests = async () => [{ provider: 'groq', label: 'Reserva local', state: 'ok' }];
  win.eval('var exports={};\n' + code + '\nexports.initSettings(window.localTests);');
  await new Promise(resolve => setTimeout(resolve, 20));
  const doc = win.document;
  const input = doc.getElementById('setting-api-key');
  input.value = 'rascunho-nao-salvo';
  const button = doc.getElementById('settings-test-all-keys-btn');
  button.click();
  assert.equal(button.disabled, true);
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual(requests, [
    { path: '/api/config/keys/test', body: { id: 'gemini-main', quiet: true } },
    { path: '/api/config/keys/test', body: { id: 'gemini-reserve', quiet: true } },
    { path: '/api/config/provider-keys/test', body: { id: 'oa-1', provider: 'openai' } },
  ]);
  assert.equal(input.value, 'rascunho-nao-salvo');
  assert.match(doc.getElementById('settings-test-all-keys-status').textContent, /Válidas: 3 · Com problemas: 1 · Sem teste disponível: 1/);
  assert.match(doc.getElementById('settings-test-all-keys-results').textContent, /Reserva · Sem cota.*Reserva local · Válida/);
  assert.equal(button.disabled, false);
});

test('key repair revalidates a reserve before switching and opens the remaining provider form', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const win = dom.window;
  const config = {
    ...cfg,
    has_api_key: true,
    api_key_bank: { keys: [
      { id: 'main', label: 'Principal', active: true },
      { id: 'backup', label: 'Reserva', active: false },
    ] },
    provider_api_key_banks: { anthropic: { keys: [{ id: 'claude', label: 'Claude', active: true }] } },
  };
  const attempts = [];
  win.fetch = async (path, options) => {
    const respond = data => ({ ok: true, json: async () => structuredClone(data) });
    if (path === '/api/config') return respond(config);
    if (path.endsWith('/test') || path.endsWith('/activate')) {
      const body = JSON.parse(options.body);
      attempts.push([path, body]);
      if (path.endsWith('/activate')) {
        config.api_key_bank.keys[0].active = false;
        config.api_key_bank.keys[1].active = true;
        return respond({ ok: true, config });
      }
      return respond({ ok: body.id === 'backup', error_code: body.id !== 'backup' ? 'invalid_api_key' : '', config });
    }
    return respond({ ok: true });
  };
  win.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  const doc = win.document;
  const repair = doc.getElementById('settings-repair-keys-btn');
  assert.equal(repair.disabled, true);
  doc.getElementById('settings-test-all-keys-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(repair.disabled, false);
  attempts.length = 0;
  repair.click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.deepEqual(attempts, [
    ['/api/config/keys/test', { id: 'main', quiet: true }],
    ['/api/config/provider-keys/test', { id: 'claude', provider: 'anthropic' }],
    ['/api/config/keys/test', { id: 'backup', quiet: true }],
    ['/api/config/keys/activate', { id: 'backup', repair_from: 'main' }],
  ]);
  assert.match(doc.getElementById('settings-test-all-keys-status').textContent, /Reservas ativadas: 1/);
  assert.match(doc.querySelector('#api-key-bank-list .is-active').textContent, /Reserva/);
  const guide = doc.getElementById('key-repair-guide');
  assert.equal(guide.open, true);
  [...guide.querySelectorAll('li')].find(row => row.textContent.includes('Anthropic')).querySelector('button').click();
  assert.equal(doc.getElementById('provider-key-registration').open, true);
  assert.equal(doc.activeElement, doc.getElementById('provider-anthropic-api-key'));
});

test('local key batch verifies every saved credential and keeps failed tests identifiable', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const win = dom.window;
  Object.defineProperty(win, 'crypto', { value: webcrypto });
  win.TextEncoder = TextEncoder;
  win.TextDecoder = TextDecoder;
  win.navigator.locks = { request: async (_name, run) => run() };
  const key = await webcrypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  const iv = webcrypto.getRandomValues(new Uint8Array(12));
  const bank = { activeId: 'main', entries: [
    { id: 'main', label: 'Principal', secret: 'fake-main' },
    { id: 'backup', label: 'Reserva', secret: 'fake-backup' },
  ] };
  const data = await webcrypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(bank)));
  const stores = new Map([['groq', { key, iv, data }]]);
  function request(result) {
    const req = { result };
    queueMicrotask(() => req.onsuccess());
    return req;
  }
  win.indexedDB = { open: () => request({
    close() {},
    transaction() {
      const transaction = { objectStore: () => ({
        get: provider => request(stores.get(provider)),
        put(record, provider) {
          stores.set(provider, record);
          queueMicrotask(() => transaction.oncomplete());
        },
      }) };
      return transaction;
    },
  }) };
  const attempted = [];
  win.fetch = async (path, options) => {
    if (path === '/api/config') return { ok: true, json: async () => ({ reasoning: { groq: { has_key: true } } }) };
    const body = JSON.parse(options.body);
    attempted.push(body);
    const valid = body.api_key === 'fake-backup';
    return { ok: valid, status: valid ? 200 : 401, json: async () => ({ ok: valid, models: [] }) };
  };
  const source = readFileSync(new URL('../../frontend/src/provider-key-bank.js', import.meta.url), 'utf8');
  const code = ts.transpileModule(source, { compilerOptions }).outputText;
  const exports = {};
  win.Function('exports', 'require', code)(exports, () => ({ renderKeySummary() {} }));
  const results = await exports.testAllLocalProviderKeys();
  assert.deepEqual(attempted, [
    { provider: 'groq', api_key: 'fake-main' },
    { provider: 'groq', api_key: 'fake-backup' },
  ]);
  assert.deepEqual(structuredClone(results), [
    { provider: 'groq', id: 'main', label: 'Principal', state: 'invalid' },
    { provider: 'groq', id: 'backup', label: 'Reserva', state: 'ok' },
  ]);
  attempted.length = 0;
  assert.deepEqual(structuredClone(await exports.testAllLocalProviderKeys(true)), structuredClone(results));
  assert.deepEqual(attempted, [{ provider: 'groq', api_key: 'fake-main' }]);
});

test('MCP Registry search shows unverified trust and disables unsupported formats safely', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  dom.window.fetch = async (url, options) => {
    calls.push({ url: String(url), method: options?.method || 'GET' });
    if (String(url).startsWith('/api/mcp/registry/search')) return { ok: true, json: async () => ({
      servers: [{ id: 'mcp-registry-unsafe', name: '<img src=x onerror=alert(1)>', version: '1.0.0',
        description: 'Servidor externo', source_label: 'Diretório oficial · não verificado pelo ULTRON',
        transport: 'docker', package: '', package_version: '', url: '', args: [], required_env: [], secret_env: [],
        install_supported: false, unsupported_reason: 'Docker ainda não é compatível.' }], next_cursor: '',
    }) };
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  const doc = dom.window.document;
  doc.getElementById('mcp-registry-search').value = 'demo';
  doc.getElementById('mcp-registry-search-button').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const grid = doc.getElementById('mcp-registry-grid');
  assert.equal(grid.querySelectorAll('img,script').length, 0);
  assert.match(grid.textContent, /não verificado pelo ULTRON/i);
  assert.match(grid.textContent, /Docker ainda não é compatível/i);
  assert.equal(grid.querySelector('[data-registry-install]').disabled, true);
  assert.equal(calls.filter(call => call.url.startsWith('/api/mcp/registry/search')).length, 1);
});

test('MCP Registry requires three characters and preserves cursor when loading more', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const searches = [];
  dom.window.fetch = async (url, options) => {
    if (String(url).startsWith('/api/mcp/registry/search')) {
      searches.push(String(url));
      return { ok: true, json: async () => ({
        servers: [{ id: `mcp-registry-${searches.length}`, name: `demo-${searches.length}`, version: '1.0.0',
          description: 'Demo', source_label: 'Diretório oficial · não verificado pelo ULTRON', transport: 'stdio',
          package: 'demo-mcp', package_version: '1.0.0', url: '', args: [], required_env: [], secret_env: [],
          install_supported: true, unsupported_reason: '' }],
        next_cursor: searches.length === 1 ? 'cursor-2' : '',
      }) };
    }
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  const doc = dom.window.document;
  doc.getElementById('mcp-registry-search').value = 'ab';
  doc.getElementById('mcp-registry-search-button').click();
  assert.equal(searches.length, 0);
  assert.match(doc.getElementById('mcp-registry-status').textContent, /3 caracteres/);
  doc.getElementById('mcp-registry-search').value = 'demo';
  doc.getElementById('mcp-registry-search-button').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  doc.getElementById('mcp-registry-next').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(searches.length, 2);
  assert.match(searches[1], /cursor=cursor-2/);
  assert.equal(doc.getElementById('mcp-registry-grid').querySelectorAll('.mcp-registry-card').length, 2);
});

test('MCP Registry install opens a review with masked credential entry', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  dom.window.fetch = async (url, options) => {
    calls.push({ url: String(url), body: options?.body ? JSON.parse(options.body) : null });
    if (String(url).startsWith('/api/mcp/registry/search')) return { ok: true, json: async () => ({
      servers: [{ id: 'mcp-registry-safe', name: 'io.github.demo/mcp', version: '1.0.0', description: 'Demo',
        source_label: 'Diretório oficial · não verificado pelo ULTRON', transport: 'stdio', package: '@demo/mcp',
        package_version: '1.0.0', url: '', args: [], required_env: ['DEMO_TOKEN'], secret_env: ['DEMO_TOKEN'],
        install_supported: true, unsupported_reason: '' }], next_cursor: '',
    }) };
    if (String(url) === '/api/mcp/registry/install') return { ok: true, json: async () => ({ ok: true, config: {
      mcp_servers: [{ id: 'mcp-registry-safe', name: 'io.github.demo/mcp', enabled: true, command: 'demo.cmd', args: [], env: { DEMO_TOKEN: '••••' } }],
    } }) };
    if (options?.method === 'POST') return { ok: true, json: async () => ({ ok: true }) };
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));
  const doc = dom.window.document;
  doc.getElementById('mcp-registry-search').value = 'demo';
  doc.getElementById('mcp-registry-search-button').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  doc.querySelector('[data-registry-install]').click();
  assert.match(doc.getElementById('mcp-install-review').textContent, /não verificado pelo ULTRON/);
  assert.equal(doc.getElementById('mcp-install-fields').children.length, 1,
    JSON.stringify({ card: doc.getElementById('mcp-registry-grid').textContent, review: doc.getElementById('mcp-install-review').textContent }));
  const input = doc.querySelector('#mcp-install-fields input');
  assert.ok(input, doc.getElementById('mcp-install-fields').innerHTML);
  assert.equal(input.type, 'password');
  input.value = 'demo_secret_value';
  doc.getElementById('mcp-install-confirm').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  const install = calls.find(call => call.url === '/api/mcp/registry/install');
  assert.equal(install.body.env.DEMO_TOKEN, 'demo_secret_value');
  assert.match(doc.getElementById('mcp-registry-status').textContent, /instalado e habilitado/i);
});

test('editing a remote MCP preserves its URL and authorization environment field', async t => {
  const { doc } = await setup(t, { mcp_servers: [{ id: 'remote-docs', name: 'Docs remotos',
    enabled: true, command: '', args: [], url: 'https://docs.example/mcp',
    auth_header_env: 'DOCS_TOKEN', env: {} }] });
  doc.querySelector('.mcp-btn-gear').click();
  assert.equal(doc.getElementById('mcp-form-url').value, 'https://docs.example/mcp');
  assert.equal(doc.getElementById('mcp-form-auth-env').value, 'DOCS_TOKEN');
  doc.getElementById('mcp-form-save-btn').click();
  const saved = JSON.parse(doc.getElementById('setting-mcp').value).find(server => server.id === 'remote-docs');
  assert.equal(saved.url, 'https://docs.example/mcp');
  assert.equal(saved.auth_header_env, 'DOCS_TOKEN');
  assert.equal(saved.command, '');
});

test('MCP name is displayed as text rather than injecting markup', async t => {
  const { doc } = await setup(t, { mcp_servers: [{ id: 'test', name: '<img src=x onerror=alert(1)>',
    command: 'node', args: [], enabled: false }] });
  assert.equal(doc.querySelectorAll('.mcp-card img').length, 0);
  assert.equal(doc.querySelector('.mcp-card-name').textContent, '<img src=x onerror=alert(1)>');
});

test('weather controls load country and confirmed coordinates without replacing empty state', async t => {
  const {doc}=await setup(t,{location:{city:'Lisboa',state:'',country:'PT',
    latitude:38.7223,longitude:-9.1393,confirmed:true},weather_user_agent:'Buyer/1 https://example.org/contact'});
  assert.equal(doc.getElementById('setting-country')?.value,'PT');
  assert.equal(doc.getElementById('setting-state')?.value,'');
  assert.equal(doc.getElementById('setting-latitude')?.value,'38.7223');
  assert.equal(doc.getElementById('setting-longitude')?.value,'-9.1393');
  assert.equal(doc.getElementById('setting-location-confirmed')?.checked,true);
  assert.equal(doc.getElementById('setting-weather-identity')?.value,'Buyer/1 https://example.org/contact');
});

test('weather saving sends explicit confirmation and preserves zero coordinates', async t => {
  const {doc,writes}=await setup(t);
  assert.ok(doc.getElementById('setting-country'),'country control missing');
  doc.getElementById('setting-country').value='br';
  doc.getElementById('setting-latitude').value='0';
  doc.getElementById('setting-longitude').value='0';
  doc.getElementById('setting-location-confirmed').checked=true;
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.deepEqual(writes[0].location,{city:'São Paulo',state:'SP',country:'BR',latitude:0,longitude:0,confirmed:true});
  assert.equal(writes[0].weather_user_agent,'');
});

test('changing weather locality clears stale pin and requires fresh confirmation', async t => {
  const {doc,window,writes}=await setup(t,{location:{city:'Lisboa',state:'',country:'PT',
    latitude:38.7223,longitude:-9.1393,confirmed:true}});
  assert.ok(doc.getElementById('setting-latitude'),'pin control missing');
  doc.getElementById('setting-city').value='Porto';
  doc.getElementById('setting-city').dispatchEvent(new window.Event('input'));
  assert.equal(doc.getElementById('setting-location-confirmed').checked,false);
  assert.equal(doc.getElementById('setting-latitude').value,'');
  assert.equal(doc.getElementById('setting-longitude').value,'');
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(writes[0].location.confirmed,false);
  assert.equal(writes[0].location.latitude,null);
});

test('invalid or unfilled confirmed weather coordinates prevent configuration write', async t => {
  const {doc,writes}=await setup(t);
  assert.ok(doc.getElementById('setting-location-confirmed'),'confirmation control missing');
  doc.getElementById('setting-location-confirmed').checked=true;
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(writes.length,0);
  assert.equal(doc.getElementById('settings-save-btn').disabled,false);
  assert.match(doc.getElementById('settings-footer-status').textContent,/coordenadas/i);
});

test('api key bank renders count, masked items, status pills safely and triggers add/activate/test/remove', async t => {
  const bankConfig = {
    ...cfg,
    has_api_key: true,
    api_key_masked: '********',
    api_key_bank: {
      total: 2,
      available: 1,
      active_id: 'key-1',
      keys: [
        { id: 'key-1', label: 'Conta Principal', masked: 'AIza••••1111', active: true, status: 'available', last_checked_at: '2026-11-12T10:00:00Z' },
        { id: 'key-2', label: '<img src=x onerror=alert(1)>', masked: 'AIza••••2222', active: false, status: 'rate_limit', last_checked_at: '2026-11-12T09:50:00Z' },
      ],
    },
  };
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const calls = [];
  let current = structuredClone(bankConfig);
  dom.window.fetch = async (url, options) => {
    calls.push({ url: String(url), method: options?.method || 'GET', body: options?.body ? JSON.parse(options.body) : null });
    if (String(url) === '/api/config/keys/add') {
      current = {
        ...current,
        api_key_bank: {
          ...current.api_key_bank,
          total: 3,
          available: 2,
          keys: [
            ...current.api_key_bank.keys,
            { id: 'key-3', label: 'Nova Reserva', masked: 'AIza••••3333', active: false, status: 'untested', last_checked_at: '' },
          ],
        },
      };
      return { ok: true, json: async () => ({ ok: true, config: current }) };
    }
    if (String(url) === '/api/config/keys/activate' || String(url) === '/api/config/keys/remove' || String(url) === '/api/config/keys/test') {
      return { ok: true, json: async () => ({ ok: true, message: 'OK', config: current }) };
    }
    return { ok: true, json: async () => structuredClone(current) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 25));

  const summary = dom.window.document.getElementById('api-key-bank-summary');
  const list = dom.window.document.getElementById('api-key-bank-list');
  assert.ok(summary, 'api-key-bank-summary element missing');
  assert.ok(list, 'api-key-bank-list element missing');
  assert.match(summary.textContent, /2 chaves/i);
  assert.match(summary.textContent, /1 dispon[íi]ve/i);
  assert.equal(list.querySelectorAll('img,script').length, 0);
  assert.match(list.textContent, /AIza••••1111/);
  assert.match(list.textContent, /AIza••••2222/);

  // Test adding a key via banco button
  dom.window.document.getElementById('setting-api-key').value = 'AIzaSyTest33333333';
  const labelInput = dom.window.document.getElementById('setting-api-key-label');
  if (labelInput) labelInput.value = 'Nova Reserva';
  dom.window.document.getElementById('settings-add-key-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.ok(calls.some(c => c.url === '/api/config/keys/add' && c.body.api_key === 'AIzaSyTest33333333'));

  // Test per-key activate / test / remove buttons
  dom.window.document.querySelector('[data-key-action="activate"]')?.click();
  dom.window.document.querySelector('[data-key-action="test"]')?.click();
  dom.window.document.querySelector('[data-key-action="remove"]')?.click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.ok(calls.some(c => c.url === '/api/config/keys/activate'));
  assert.ok(calls.some(c => c.url === '/api/config/keys/test'));
  assert.ok(calls.some(c => c.url === '/api/config/keys/remove'));
});

test('api key test shows progress, handles non-json 500 errors cleanly, and tolerates listener errors', async t => {
  const bankConfig = {
    ...cfg,
    has_api_key: true,
    api_key_masked: '********',
    api_key_bank: {
      total: 1,
      available: 1,
      active_id: 'key-1',
      keys: [
        { id: 'key-1', label: 'Chave Principal', masked: 'AQ.A••••KGMg', active: true, status: 'untested', last_checked_at: '' },
      ],
    },
  };
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  let mode = 'html_500';
  dom.window.addEventListener('elo:config-updated', () => {
    throw new Error('listener boom');
  });
  dom.window.fetch = async (url, options) => {
    if (String(url) === '/api/config/keys/test') {
      if (mode === 'html_500') {
        return {
          ok: false,
          status: 500,
          text: async () => '<html><body>Erro interno</body></html>',
          json: async () => { throw new SyntaxError('Unexpected token <'); },
        };
      }
      const updated = structuredClone(bankConfig);
      updated.api_key_bank.keys[0].status = 'available';
      return {
        ok: true,
        status: 200,
        text: async () => JSON.stringify({ ok: true, message: 'Chave validada com sucesso.', config: updated }),
        json: async () => ({ ok: true, message: 'Chave validada com sucesso.', config: updated }),
      };
    }
    return {
      ok: true,
      status: 200,
      text: async () => JSON.stringify(bankConfig),
      json: async () => structuredClone(bankConfig),
    };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 25));

  const statusEl = dom.window.document.getElementById('settings-test-key-status');
  dom.window.document.querySelector('[data-key-action="test"]').click();
  assert.match(statusEl.textContent, /Testando/i);
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.match(statusEl.textContent, /HTTP 500/i);

  mode = 'ok_listener_throws';
  dom.window.document.querySelector('[data-key-action="test"]').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.match(statusEl.textContent, /validada com sucesso/i);
  assert.doesNotMatch(statusEl.textContent, /Falha ao comunicar com o servidor/i);
  assert.match(dom.window.document.getElementById('api-key-bank-list').textContent, /Dispon[íi]vel/);
});

test('AI Studio links route through backend external browser opener and fallback to window.open', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const posted = [];
  const fallbacks = [];
  let backendOk = true;
  dom.window.open = (url, target, features) => {
    fallbacks.push({ url, target, features });
    return null;
  };
  dom.window.fetch = async (url, options) => {
    if (String(url) === '/api/open-external-url' && options?.method === 'POST') {
      posted.push(JSON.parse(options.body));
      return { ok: backendOk, status: backendOk ? 200 : 500, json: async () => ({ ok: backendOk }) };
    }
    return { ok: true, status: 200, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));

  {
    const id = 'settings-aistudio-link';
    const link = dom.window.document.getElementById(id);
    const ev = new dom.window.MouseEvent('click', { bubbles: true, cancelable: true });
    link.dispatchEvent(ev);
    assert.equal(ev.defaultPrevented, true, `${id} should prevent default navigation`);
  }
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.deepEqual(posted, [
    { url: 'https://aistudio.google.com/apikey' },
  ]);
  assert.equal(fallbacks.length, 0);

  backendOk = false;
  dom.window.document.getElementById('settings-aistudio-link').dispatchEvent(
    new dom.window.MouseEvent('click', { bubbles: true, cancelable: true }),
  );
  await new Promise(resolve => setTimeout(resolve, 20));
  assert.equal(fallbacks.length, 1);
  assert.equal(fallbacks[0].url, 'https://aistudio.google.com/apikey');
});

test('permissions checkboxes mirror explicit false honestly even without api key', async t => {
  const { doc } = await setup(t, {
    has_api_key: false,
    permissions: { files: false, internet: false, browser: false, computer: false, terminal: false, media: false },
  });
  for (const id of ['permission-files', 'permission-internet', 'permission-browser', 'permission-computer', 'permission-terminal', 'permission-media']) {
    assert.equal(doc.getElementById(id)?.checked, false, `${id} should reflect backend false`);
  }
});

test('guided elo:open-settings opens target tab, shows banner and highlights field', async t => {
  const { window, doc } = await setup(t);
  window.dispatchEvent(new window.CustomEvent('elo:open-settings', {
    detail: { tab: 'mcp', highlight: 'mcp-btn-add', reason: 'Ative seu servidor MCP aqui' },
  }));
  await new Promise(resolve => setTimeout(resolve, 90));

  assert.equal(doc.getElementById('settings-drawer').classList.contains('is-closed'), false);
  assert.equal(doc.getElementById('tab-panel-mcp').classList.contains('is-active'), true);
  assert.equal(doc.getElementById('settings-guide-banner').hidden, false);
  assert.equal(doc.getElementById('settings-guide-banner-text').textContent, 'Ative seu servidor MCP aqui');
  const mcpBtn = doc.getElementById('mcp-btn-add');
  const highlighted = mcpBtn.closest('.elo-field-highlight') || mcpBtn.classList.contains('elo-field-highlight');
  assert.ok(highlighted, 'target field or container should receive highlight class');
});

test('Elo Doctor button executes /api/doctor/run and populates checklist and Markdown report', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  dom.window.fetch = async (url, options) => {
    if (String(url) === '/api/doctor/run' && options?.method === 'POST') {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          ok: true,
          summary: { overall_status: 'warning', critical: 0, warning: 1, ok: 1 },
          checks: [
            { id: 'location_weather', title: 'Localização', status: 'warning', detail: 'Não confirmada', panel_tab: 'location', panel_highlight: 'setting-city' },
            { id: 'config', title: 'Config', status: 'ok', detail: 'OK' },
          ],
          markdown_prompt: '# Prompt Doctor\n- [ATENÇÃO] Localização\n',
        }),
      };
    }
    return { ok: true, status: 200, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 20));

  const doc = dom.window.document;
  doc.getElementById('elo-doctor-run-btn').click();
  await new Promise(resolve => setTimeout(resolve, 30));

  assert.match(doc.getElementById('elo-doctor-badge').textContent, /1 Aviso/i);
  assert.equal(doc.querySelectorAll('.elo-doctor-check-item').length, 2);
  assert.equal(doc.getElementById('elo-doctor-markdown').hidden, false);
  assert.match(doc.getElementById('elo-doctor-markdown').value, /# Prompt Doctor/);
  assert.equal(doc.getElementById('elo-doctor-copy-btn').disabled, false);
  assert.equal(doc.getElementById('elo-doctor-download-btn').disabled, false);

  doc.querySelector('.elo-doctor-check-item').click();
  assert.equal(doc.getElementById('tab-panel-location').classList.contains('is-active'), true);
});

test('news and search cards retain lightweight glass surfaces', () => {
  const styleCss = readFileSync(new URL('../../frontend/src/style.css', import.meta.url), 'utf8');
  for (const card of ['hud-news-card', 'hud-search-card']) {
    const rule = styleCss.match(new RegExp('\\.' + card + '\\s*\\{([^}]*)\\}'));
    assert.match(rule[1], /linear-gradient/);
    assert.match(rule[1], /backdrop-filter:\s*blur\(4px\)/);
  }
  assert.doesNotMatch(styleCss, /\.hud-news-card\s*\{[^}]*blur\((?:[5-9]|[1-9]\d)px\)/);
});

test('activation audio clip and helpers are completely removed without leaving preloads or listeners', async () => {
  const { existsSync } = await import('node:fs');
  const mainTs = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
  assert.equal(
    existsSync(new URL('../../frontend/public/sounds/key_activated_functional.mp3', import.meta.url)),
    false,
    'key_activated_functional.mp3 must be removed from frontend/public/sounds/'
  );
  for (const forbidden of [
    /key_activated_functional/,
    /SOUND_KEY_ACTIVATED/,
    /playKeyActivatedSound/,
    /unlockKeyActivatedAudio/,
    /keyActivatedWatchdogTimer/,
    /unlockAudioGesture/,
    /notifyFunctionalKeyActivated/,
  ]) {
    assert.doesNotMatch(mainTs, forbidden);
    assert.doesNotMatch(source, forbidden);
  }
  assert.match(html, /id="settings-aistudio-link"[\s\S]*Gerar chave grátis/);
  assert.doesNotMatch(source, /window\.location\.reload\s*\(\)/);
});

test('saving first-time name and API key validates via test-key, tolerates auth_ok transient 503, and keeps drawer open on invalid key', async t => {
  const runSaveFlow = async (probeResponse) => {
    const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
    t.after(() => dom.window.close());
    let audioPlayCount = 0;
    dom.window.Audio = class FakeAudio {
      play() {
        audioPlayCount += 1;
        return Promise.resolve();
      }
      pause() {}
    };

    const liveCfg = structuredClone({
      ...cfg,
      has_api_key: false,
      api_key_bank: { total: 0, available: 0, active_id: null, keys: [] },
    });

    dom.window.fetch = async (url, options) => {
      const u = String(url);
      if (u === '/api/config' && options?.method === 'POST') {
        const body = JSON.parse(options.body);
        liveCfg.user_name = body.user_name;
        liveCfg.has_api_key = true;
        liveCfg.api_key_masked = 'AIza••••7890';
        liveCfg.api_key_bank = {
          total: 1,
          available: 1,
          active_id: 'k-first',
          keys: [{ id: 'k-first', label: 'Chave Principal', masked: 'AIza••••7890', active: true, status: 'untested' }],
        };
        return {
          ok: true,
          status: 200,
          json: async () => ({ ok: true, config: liveCfg }),
          text: async () => JSON.stringify({ ok: true, config: liveCfg }),
        };
      }
      if (u === '/api/config/keys/test' || u === '/api/config/test-key') {
        const payload = { ...probeResponse, config: structuredClone(liveCfg) };
        return {
          ok: true,
          status: 200,
          json: async () => payload,
          text: async () => JSON.stringify(payload),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => structuredClone(liveCfg),
        text: async () => JSON.stringify(structuredClone(liveCfg)),
      };
    };

    dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
    await new Promise(resolve => setTimeout(resolve, 25));
    const doc = dom.window.document;
    doc.getElementById('settings-drawer').classList.remove('is-closed');
    doc.getElementById('setting-user-name').value = 'Dani';
    doc.getElementById('setting-api-key').value = 'AIzaSyBuyerFirstKey12345';
    doc.getElementById('settings-save-btn').click();
    await new Promise(resolve => setTimeout(resolve, 860));
    return {
      audioPlayCount,
      isClosed: doc.getElementById('settings-drawer').classList.contains('is-closed'),
      testStatus: doc.getElementById('settings-test-key-status')?.textContent || '',
      footerStatus: doc.getElementById('settings-footer-status')?.textContent || '',
    };
  };

  const transient = await runSaveFlow({
    ok: false,
    auth_ok: true,
    error_code: 'service_unavailable',
    message: 'A chave autenticou com sucesso, mas os servidores externos do Google Gemini estão temporariamente sobrecarregados (503).',
  });
  assert.equal(transient.audioPlayCount, 0);
  assert.match(transient.testStatus, /autenticou com sucesso/i);
  assert.equal(transient.isClosed, true);

  const invalid = await runSaveFlow({
    ok: false,
    auth_ok: false,
    error_code: 'invalid_api_key',
    message: 'A chave API foi recusada pelo servidor do Google Gemini.',
  });
  assert.equal(invalid.audioPlayCount, 0);
  assert.equal(invalid.isClosed, false);
  assert.match(invalid.testStatus, /recusada/i);
  assert.match(invalid.footerStatus, /confira/i);
});

test('settings preserves the selected city and confirmed coordinates when saving', async t => {
  const location = {
    city: 'Campinas', state: 'SP', country: 'BR',
    latitude: -22.9056, longitude: -47.0608, confirmed: true,
  };
  const { doc, writes } = await setup(t, { location });
  assert.equal(doc.getElementById('setting-city').value, 'Campinas');
  assert.equal(doc.getElementById('setting-location-confirmed').checked, true);
  doc.getElementById('settings-save-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.deepEqual(writes[0].location, location);
});

test('HUD projection cards clip rounded corners with overflow hidden and settings panel uses cyan and blood-red dual glow underneath', () => {
  const styleCss = readFileSync(new URL('../../frontend/src/style.css', import.meta.url), 'utf8');
  const settingsCss = readFileSync(new URL('../../frontend/src/settings.css', import.meta.url), 'utf8');

  const dualBorderMatch = styleCss.match(/\.hud-clock-card,\s*\.hud-weather-card,\s*\.hud-sports-card,\s*\.hud-celestial-card,\s*\.hud-conatus-card,\s*\.hud-word-card\s*\{([^}]*)\}/);
  assert.ok(dualBorderMatch, 'HUD dual-border rule missing in style.css');
  assert.doesNotMatch(dualBorderMatch[1], /overflow\s*:\s*visible/i, 'HUD cards must never override overflow:hidden');
  assert.match(dualBorderMatch[1], /overflow\s*:\s*hidden/i, 'HUD cards must enforce overflow:hidden so corners stay cleanly rounded');

  const haloRuleMatch = styleCss.match(/\.hud-clock-card::before,[\s\S]*?\.hud-word-card::before\s*\{([^}]*)\}/);
  assert.ok(haloRuleMatch, 'HUD dual-gradient ::before rule missing in style.css');
  assert.doesNotMatch(haloRuleMatch[1], /inset\s*:\s*-/i, 'HUD card ::before must not bleed outside rounded border with negative inset');
  assert.match(haloRuleMatch[1], /0,\s*240,\s*255/, 'Sentiment & HUD cards ::before must carry cyan gradient');
  assert.match(haloRuleMatch[1], /178,\s*34,\s*34/, 'Sentiment & HUD cards ::before must carry blood-red gradient');

  const wordCardMatches = [...styleCss.matchAll(/\.hud-word-card\s*\{([^}]*)\}/g)];
  assert.ok(wordCardMatches.length >= 2, '.hud-word-card base rule missing');
  assert.ok(
    wordCardMatches.some((m) => /0,\s*240,\s*255/.test(m[1]) && /178,\s*34,\s*34/.test(m[1])),
    '.hud-word-card must carry dual cyan + blood-red glow'
  );

  const conatusMatches = [...styleCss.matchAll(/\.hud-conatus-card\s*\{([^}]*)\}/g)];
  assert.ok(conatusMatches.length >= 3, '.hud-conatus-card base rule missing');
  assert.ok(
    conatusMatches.some((m) => m[1].includes('--conatus-glow') && /178,\s*34,\s*34/.test(m[1])),
    'Conatus must retain its emotion-dependent glow and blood-red highlight'
  );

  const jinxThemeCss = readFileSync(new URL('../../frontend/src/persona-theme.css', import.meta.url), 'utf8');
  assert.match(jinxThemeCss, /html\[data-persona="jinx"\]\s+\.hud-word-card/, 'Jinx theme must style .hud-word-card dual glow');
  assert.match(jinxThemeCss, /html\[data-persona="jinx"\]\s+\.hud-conatus-card/, 'Jinx theme must style .hud-conatus-card dual glow');

  const overlayMatch = settingsCss.match(/\.settings-drawer-overlay\s*\{([^}]*)\}/);
  assert.ok(overlayMatch, '.settings-drawer-overlay rule missing');
  assert.match(overlayMatch[1], /0,\s*240,\s*255/, '.settings-drawer-overlay must carry cyan ambient glow underneath panel');
  assert.match(overlayMatch[1], /178,\s*34,\s*34/, '.settings-drawer-overlay must carry blood-red ambient glow underneath panel');

  const modalMatch = settingsCss.match(/\.settings-modal\s*\{([^}]*)\}/);
  assert.ok(modalMatch, '.settings-modal rule missing');
  assert.match(modalMatch[1], /0,\s*240,\s*255/, '.settings-modal must carry cyan outer/edge dual glow');
});

test('guided highlight on voice-section-jinx activates Jinx voice subtab automatically', async t => {
  const { window, doc } = await setup(t);
  window.dispatchEvent(new window.CustomEvent('elo:open-settings', {
    detail: { tab: 'voice', highlight: 'voice-section-jinx', reason: 'Escolha a voz da Jinx aqui' },
  }));
  await new Promise(resolve => setTimeout(resolve, 90));

  assert.equal(doc.getElementById('tab-panel-voice').classList.contains('is-active'), true);
  assert.equal(doc.getElementById('voice-tab-btn-jinx').classList.contains('is-active'), true);
  assert.equal(doc.getElementById('voice-tab-btn-elo').classList.contains('is-active'), false);
  const jinxSection = doc.getElementById('voice-section-jinx');
  assert.ok(jinxSection.classList.contains('elo-field-highlight'), 'voice-section-jinx should be highlighted');
});

test('settings reports live open, tab change and close state to /api/ui/state', async t => {
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  const uiStates = [];
  dom.window.fetch = async (url, options) => {
    if (String(url).includes('/api/ui/state') && options?.method === 'POST') {
      uiStates.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ ok: true }) };
    }
    if (options?.method === 'POST') {
      return { ok: true, json: async () => ({ ok: true, config: cfg }) };
    }
    return { ok: true, json: async () => structuredClone(cfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 30));

  dom.window.dispatchEvent(new dom.window.CustomEvent('elo:open-settings', {
    detail: { tab: 'voice', highlight: 'voice-section-elo', reason: 'Abrir voz' },
  }));
  await new Promise(resolve => setTimeout(resolve, 80));

  assert.ok(uiStates.some(s => s.settings_open === true && s.active_tab === 'voice'));

  dom.window.document.getElementById('settings-close-btn').click();
  await new Promise(resolve => setTimeout(resolve, 20));
  const last = uiStates[uiStates.length - 1];
  assert.equal(last.settings_open, false);
});

test('guided elo:open-settings does not wipe unsaved edits when panel is already open', async t => {
  const { window, doc } = await setup(t);
  doc.getElementById('settings-button').click();
  await new Promise(resolve => setTimeout(resolve, 60));

  const nameInput = doc.getElementById('setting-user-name');
  nameInput.value = 'Dani Editando Nao Salvo';

  window.dispatchEvent(new window.CustomEvent('elo:open-settings', {
    detail: { tab: 'voice', highlight: 'voice-section-elo', reason: 'Abrir voz sem perder edição' },
  }));
  await new Promise(resolve => setTimeout(resolve, 60));

  assert.equal(doc.getElementById('tab-panel-voice').classList.contains('is-active'), true);
  assert.equal(nameInput.value, 'Dani Editando Nao Salvo');
});

test('first-time API key save and key testing display live holographic connection HUD and animated button state', async t => {
  const settingsCss = readFileSync(new URL('../../frontend/src/settings.css', import.meta.url), 'utf8');
  assert.match(html, /id="api-key-connection-hud"/, 'HTML must include #api-key-connection-hud');
  assert.match(html, /id="api-key-conn-title"/, 'HTML must include #api-key-conn-title');
  assert.match(html, /id="api-key-conn-detail"/, 'HTML must include #api-key-conn-detail');
  assert.match(html, /data-step="vault"/, 'HTML must include vault step pill');
  assert.match(html, /data-step="auth"/, 'HTML must include auth step pill');
  assert.match(html, /data-step="quota"/, 'HTML must include quota step pill');
  assert.match(settingsCss, /\.api-key-connection-hud\s*\{/, 'CSS must style .api-key-connection-hud');
  assert.match(settingsCss, /\.api-key-conn-spinner\s*\{/, 'CSS must style .api-key-conn-spinner');
  assert.match(settingsCss, /\.settings-btn-save\.is-connecting\s*\{/, 'CSS must style .settings-btn-save.is-connecting');

  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());

  const liveCfg = structuredClone({
    ...cfg,
    has_api_key: false,
    api_key_bank: { total: 0, available: 0, active_id: null, keys: [] },
  });

  let releaseProbe = null;
  const probeInFlight = new Promise(resolve => { releaseProbe = resolve; });
  let sawConnectingDuringProbe = false;
  let sawSaveBtnConnecting = false;
  let sawActiveStepDuringProbe = false;

  dom.window.fetch = async (url, options) => {
    const u = String(url);
    if (u === '/api/config' && options?.method === 'POST') {
      const body = JSON.parse(options.body);
      liveCfg.user_name = body.user_name;
      liveCfg.has_api_key = true;
      liveCfg.api_key_masked = 'AIza••••9999';
      liveCfg.api_key_bank = {
        total: 1,
        available: 1,
        active_id: 'k-new',
        keys: [{ id: 'k-new', label: 'Principal', masked: 'AIza••••9999', active: true, status: 'untested' }],
      };
      return {
        ok: true,
        status: 200,
        json: async () => ({ ok: true, config: liveCfg }),
        text: async () => JSON.stringify({ ok: true, config: liveCfg }),
      };
    }
    if (u === '/api/config/keys/test' || u === '/api/config/test-key') {
      const doc = dom.window.document;
      const hud = doc.getElementById('api-key-connection-hud');
      const saveBtn = doc.getElementById('settings-save-btn');
      sawConnectingDuringProbe = Boolean(hud && hud.classList.contains('is-active') && hud.classList.contains('is-connecting'));
      sawSaveBtnConnecting = Boolean(saveBtn && saveBtn.classList.contains('is-connecting'));
      sawActiveStepDuringProbe = Boolean(hud?.querySelector('.api-key-step.is-active, .api-key-step.is-done'));
      await probeInFlight;
      liveCfg.api_key_bank.keys[0].status = 'available';
      const payload = {
        ok: true,
        message: 'Conexão e cota da chave API validadas com sucesso no Google Gemini (via gemini-3.8-live).',
        config: structuredClone(liveCfg),
      };
      return {
        ok: true,
        status: 200,
        json: async () => payload,
        text: async () => JSON.stringify(payload),
      };
    }
    return {
      ok: true,
      status: 200,
      json: async () => structuredClone(liveCfg),
      text: async () => JSON.stringify(structuredClone(liveCfg)),
    };
  };

  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(resolve => setTimeout(resolve, 25));

  const doc = dom.window.document;
  doc.getElementById('settings-drawer').classList.remove('is-closed');
  doc.getElementById('setting-user-name').value = 'Dani';
  doc.getElementById('setting-api-key').value = 'AIzaSyFirstTimeKey9999';
  doc.getElementById('settings-save-btn').click();

  await new Promise(resolve => setTimeout(resolve, 35));
  assert.equal(sawConnectingDuringProbe, true, '#api-key-connection-hud should be active and in connecting state while probing');
  assert.equal(sawSaveBtnConnecting, true, '#settings-save-btn should show .is-connecting while probing key');
  assert.equal(sawActiveStepDuringProbe, true, 'connection steps should show active/done progress while probing');

  releaseProbe();
  await new Promise(resolve => setTimeout(resolve, 50));

  const hud = doc.getElementById('api-key-connection-hud');
  assert.equal(hud.classList.contains('is-success'), true, '#api-key-connection-hud should transition to .is-success after key validation');
  assert.equal(hud.querySelectorAll('.api-key-step.is-done').length, 3, 'all 3 handshake steps should mark as done on success');
});

test('official updater checks for updates and applies a safe fast-forward from settings', async t => {
  const { window, doc } = await setup(t);
  const requests = [];
  window.fetch = async (url, options = {}) => {
    requests.push({ url: String(url), method: options.method || 'GET' });
    const payload = options.method === 'POST'
      ? { ok: true, updated: true, message: 'Atualização aplicada. Feche e reabra o ULTRON.' }
      : { ok: true, can_apply: true, behind: 2, latest_version: '2.8.1.42', message: '2 atualizações oficiais disponíveis.' };
    return { ok: true, json: async () => payload };
  };

  doc.getElementById('update-check-btn').click();
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.match(doc.getElementById('update-status').textContent, /2 atualizações oficiais disponíveis.*2\.8\.1\.42/);
  assert.equal(doc.getElementById('update-apply-btn').hidden, false);

  doc.getElementById('update-apply-btn').click();
  await new Promise(resolve => setTimeout(resolve, 30));
  assert.match(doc.getElementById('update-status').textContent, /Feche e reabra o ULTRON/);
  assert.equal(doc.getElementById('update-apply-btn').hidden, true);
  assert.deepEqual(requests.map(({ url, method }) => [url, method]), [
    ['/api/update/check', 'GET'],
    ['/api/update/apply', 'POST'],
  ]);
});

test('Conatus ignores an older persona response and exposes the selected persona accessibly', async t => {
  const { window, doc } = await setup(t);
  doc.documentElement.dataset.persona = 'elo';
  doc.querySelector('[data-tab="conatus"]').click();
  await new Promise(resolve => setTimeout(resolve, 25));

  const pending = {};
  window.fetch = url => new Promise(resolve => {
    const persona = new URL(String(url), window.location.href).searchParams.get('persona');
    pending[persona] = resolve;
  });
  doc.getElementById('conatus-view-jinx-btn').click();
  doc.getElementById('conatus-view-elo-btn').click();

  const payload = (persona, affect) => ({
    persona, score: 80, delta: 2, emotion: 'alegria', display_emotion: 'alegria', affect,
    word: 'ALEGRIA', category: 'Positiva', reflection: 'Estado atual.', color: '#b22222',
    mood_tier: 'alto', mood_label: 'Alegre', voice_tone: 'Tom natural',
    palette: [{ label: 'alegria', color: '#b22222', category: 'Positiva', is_active: true }],
    history: [], metrics: { errors_total: 2 },
  });
  pending.elo({ ok: true, json: async () => payload('elo', 'Estado atual do ULTRON') });
  await new Promise(resolve => setTimeout(resolve, 0));
  pending.jinx({ ok: true, json: async () => payload('jinx', 'Resposta antiga da Jinx') });
  await new Promise(resolve => setTimeout(resolve, 0));

  assert.equal(doc.querySelector('.conatus-settings-affect').textContent, 'Estado atual do ULTRON');
  assert.equal(doc.getElementById('conatus-view-elo-btn').getAttribute('aria-pressed'), 'true');
  assert.equal(doc.getElementById('conatus-view-jinx-btn').getAttribute('aria-pressed'), 'false');
  assert.equal(doc.getElementById('conatus-settings-stage').hasAttribute('aria-busy'), false);
  assert.match(doc.querySelector('.conatus-history-empty').textContent, /Ainda não há transições/);
  assert.match(doc.querySelector('.conatus-history-section').textContent, /2 erros registrados/);
});

test('Conatus reloads Jinx data and styles the selected persona independently from the app persona', async t => {
  const { window, doc } = await setup(t);
  doc.documentElement.dataset.persona = 'elo';
  doc.getElementById('settings-drawer').classList.remove('is-closed');
  doc.querySelector('[data-tab="conatus"]').click();
  await new Promise(resolve => setTimeout(resolve, 25));
  const requests = [];
  window.fetch = async url => {
    const requestUrl = new URL(String(url), window.location.href);
    const persona = requestUrl.searchParams.get('persona');
    if (requestUrl.pathname === '/api/conatus') requests.push(persona);
    return {
      ok: true,
      json: async () => ({
        persona,
        score: persona === 'jinx' ? 37 : 86,
        delta: 0,
        emotion: persona === 'jinx' ? 'coragem' : 'serenidade',
        display_emotion: persona === 'jinx' ? 'coragem' : 'serenidade',
        affect: persona === 'jinx' ? 'Estado próprio da Jinx' : 'Estado próprio do ULTRON',
        word: persona === 'jinx' ? 'CORAGEM' : 'PAZ',
        category: persona === 'jinx' ? 'Ativa' : 'Serena',
        color: persona === 'jinx' ? '#ff0080' : '#b22222',
        palette: [],
        history: [],
        metrics: {},
      }),
    };
  };

  doc.getElementById('conatus-view-jinx-btn').click();
  await new Promise(resolve => setTimeout(resolve, 25));

  assert.equal(requests.at(-1), 'jinx');
  assert.equal(doc.getElementById('conatus-view-jinx-btn').getAttribute('aria-pressed'), 'true');
  assert.equal(doc.getElementById('conatus-view-elo-btn').getAttribute('aria-pressed'), 'false');
  assert.equal(doc.querySelector('.conatus-settings-card').getAttribute('data-conatus-persona'), 'jinx');
  assert.match(doc.querySelector('.conatus-settings-persona-label').textContent, /Aurora/);
  assert.equal(doc.querySelector('.conatus-settings-score-num').textContent, '37%');
  assert.equal(doc.querySelector('.conatus-settings-affect').textContent, 'Estado próprio da Jinx');
  assert.match(styleCss, /\.conatus-persona-btn\.is-active\[data-conatus-persona="jinx"\]/);
  assert.doesNotMatch(styleCss, /html\[data-persona="jinx"\]\s+\.conatus-persona-btn\.is-active/);
});

test('IA and providers settings save OpenAI and Anthropic keys into the masked provider bank', async t => {
  const { window, doc } = await setup(t);
  const secret = 'sk-proj-OpenAISecretExample123';
  const savedConfig = {
    ...cfg,
    provider_api_key_banks: {
      openai: { total: 1, keys: [{ id: 'openai-1', label: 'Projeto', masked: 'sk-p••••0123', active: true, status: 'untested' }] },
      anthropic: { total: 0, keys: [] },
    },
  };
  let posted;
  window.fetch = async (url, options = {}) => {
    if (String(url) === '/api/config/provider-keys/import') {
      posted = JSON.parse(options.body);
      return { ok: true, status: 200, json: async () => ({ ok: true, added: 1, duplicates: 0, config: savedConfig }) };
    }
    return { ok: true, status: 200, json: async () => structuredClone(cfg) };
  };

  doc.getElementById('provider-openai-api-key').value = secret;
  doc.getElementById('provider-openai-key-label').value = 'Projeto';
  const openAiForm = doc.querySelector('[data-provider-key-form="openai"]');
  assert.ok(openAiForm.closest('#tab-panel-general'), 'OpenAI key form belongs in IA & Provedores');
  assert.ok(openAiForm.closest('#provider-key-registration'), 'OpenAI key form belongs with credential registration');
  openAiForm.dispatchEvent(
    new window.Event('submit', { bubbles: true, cancelable: true }),
  );
  await new Promise(resolve => setTimeout(resolve, 25));

  assert.deepEqual(posted.providers.openai, [{ key: secret, label: 'Projeto' }]);
  assert.equal(doc.getElementById('provider-openai-api-key').value, '');
  assert.match(doc.getElementById('provider-keys-status').textContent, /salva\(s\) no cofre/);
  assert.match(doc.getElementById('provider-key-banks').textContent, /sk-p••••0123/);
  assert.doesNotMatch(doc.getElementById('provider-key-banks').textContent, new RegExp(secret));
  assert.equal(doc.getElementById('provider-anthropic-api-key').type, 'password');
});
