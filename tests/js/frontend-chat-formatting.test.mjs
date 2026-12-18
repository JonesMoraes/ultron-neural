import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

const html = readFileSync(new URL('../../frontend/index.html', import.meta.url), 'utf8');

function loadChatFormatModule() {
  const source = readFileSync(new URL('../../frontend/src/chat-format.ts', import.meta.url), 'utf8');
  const code = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(code, ctx);
  return ctx.exports;
}

test('attach-file-input accepts Word, Excel and RTF formats', () => {
  const dom = new JSDOM(html);
  const accept = dom.window.document.getElementById('attach-file-input')?.getAttribute('accept') || '';
  assert.match(accept, /\.docx/);
  assert.match(accept, /\.xlsx/);
  assert.match(accept, /\.xlsm/);
  assert.match(accept, /\.rtf/);
  dom.window.close();
});

test('getAttachmentIcon maps Word, RTF, Excel, PDF, JSON and default documents distinctly', () => {
  const { getAttachmentIcon } = loadChatFormatModule();
  assert.equal(getAttachmentIcon('relatorio.docx'), '📘');
  assert.equal(getAttachmentIcon('antigo.doc'), '📘');
  assert.equal(getAttachmentIcon('contrato.rtf'), '📘');
  assert.equal(getAttachmentIcon('financeiro.xlsx'), '📊');
  assert.equal(getAttachmentIcon('macro.xlsm'), '📊');
  assert.equal(getAttachmentIcon('dados.csv'), '📊');
  assert.equal(getAttachmentIcon('manual.pdf'), '📕');
  assert.equal(getAttachmentIcon('mcp.json'), '⚙️');
  assert.equal(getAttachmentIcon('notas.txt'), '📄');
});

test('renderChatMarkdown formats headings, bold, lists, code safely without XSS', () => {
  const { renderChatMarkdown } = loadChatFormatModule();
  const input = [
    'Recebi o **`Qwen3.6_derivados_pesquisa.docx`** com foco em pós-treino.',
    '',
    '---',
    '### 💡 1. Conclusão Principal',
    '* **Primeiro item:** destaque no `BigBang-v1` com `<script>alert(1)</script>` protegido.',
    '- **Segundo item:** métrica de 46,2 pontos.',
    '',
    '```python',
    '# comentario dentro do codigo com **asteriscos**',
    'print("ok")',
    '```',
  ].join('\n');

  const out = renderChatMarkdown(input);
  assert.doesNotMatch(out, /<script>/i);
  assert.match(out, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(out, /<h3>.*1\. Conclusão Principal<\/h3>/);
  assert.match(out, /<hr>/);
  assert.match(out, /<strong>.*Qwen3\.6_derivados_pesquisa\.docx.*<\/strong>/);
  assert.match(out, /<ul>[\s\S]*<li><strong>Primeiro item:<\/strong>/);
  assert.match(out, /<pre><code># comentario dentro do codigo com \*\*asteriscos\*\*\nprint\(&quot;ok&quot;\)<\/code><\/pre>/);
});

test('shouldCollapseChatReply returns false for concise mini-summaries and true only for long replies', () => {
  const { shouldCollapseChatReply } = loadChatFormatModule();
  const shortSummary =
    'Recebi e li **Qwen3.6_derivados_pesquisa.docx**! É uma pesquisa comparando 4 derivados do Qwen3.6-35B-A3B.\nO restante do relatório está pronto aqui no meu contexto — o que você quer consultar?';
  assert.equal(shouldCollapseChatReply(shortSummary), false);

  const longWall = 'Linha de análise detalhada sobre o documento enviado.\n'.repeat(18);
  assert.equal(shouldCollapseChatReply(longWall), true);
});

test('appendMessage in main.ts renders formatted assistant markdown and toggles long replies without altering user plain text', () => {
  const { getAttachmentIcon, renderChatMarkdown, shouldCollapseChatReply } = loadChatFormatModule();
  const mainSrc = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
  const start = mainSrc.indexOf('function appendMessage(');
  const end = mainSrc.indexOf('\nasync function sendChatMessage(', start);
  const unreadStart = mainSrc.indexOf('function markUnreadReply(');
  const unreadEnd = mainSrc.indexOf('\nchatToggleEl.addEventListener', unreadStart);
  const fnCode = ts.transpileModule(mainSrc.slice(start, end) + mainSrc.slice(unreadStart, unreadEnd), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const dom = new JSDOM('<section id="chat-panel" class="is-collapsed"><div id="conversation-log"></div></section>');
  const logEl = dom.window.document.getElementById('conversation-log');
  const chatPanelEl = dom.window.document.getElementById('chat-panel');
  const ctx = vm.createContext({
    document: dom.window.document,
    conversationLogEl: logEl,
    chatPanelEl,
    activePersona: 'elo',
    recentHistory: {cancel() {}},
    finalizeLiveStreaming: () => {},
    maybeTriggerAssistantHeadGesture: () => {},
    personaName: () => 'ULTRON',
    getAttachmentIcon,
    renderChatMarkdown,
    shouldCollapseChatReply,
  });
  vm.runInContext(fnCode, ctx);

  ctx.appendMessage('user', '<b>olá</b>', {
    name: 'planilha.xlsx',
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    size: 2048,
    data: 'data:application/octet-stream;base64,QQ==',
  });
  const userMsg = logEl.children[0];
  assert.equal(userMsg.className, 'user-message');
  assert.match(userMsg.querySelector('.chat-attachment-card').textContent, /📊/);
  assert.equal(userMsg.querySelector('b'), null);
  assert.equal(chatPanelEl.classList.contains('has-unread-reply'), false);

  ctx.appendMessage('assistant', 'Recebi **planilha.xlsx**.\n- Aba Resumo\nO que deseja consultar?');
  const shortReply = logEl.children[1];
  assert.equal(shortReply.className, 'assistant-message');
  assert.equal(shortReply.querySelector('.chat-markdown-body strong')?.textContent, 'planilha.xlsx');
  assert.equal(shortReply.querySelector('.chat-expand-btn'), null);
  assert.equal(chatPanelEl.classList.contains('has-unread-reply'), true);

  const huge = '### Seção\n' + 'Detalhe técnico relevante sobre a arquitetura e benchmarks.\n'.repeat(18);
  ctx.appendMessage('assistant', huge);
  const longReply = logEl.children[2];
  const mdBody = longReply.querySelector('.chat-markdown-body');
  const toggleBtn = longReply.querySelector('.chat-expand-btn');
  assert.ok(toggleBtn, 'Expected expand toggle button for long reply');
  assert.equal(mdBody.classList.contains('is-collapsed'), true);
  assert.equal(toggleBtn.textContent, 'Ver resposta completa');
  toggleBtn.click();
  assert.equal(mdBody.classList.contains('is-collapsed'), false);
  assert.equal(toggleBtn.textContent, 'Recolher');
  chatPanelEl.classList.remove('has-unread-reply');
  ctx.appendMessage('assistant', 'Resposta já registrada', null, true);
  assert.equal(chatPanelEl.classList.contains('has-unread-reply'), false);
  dom.window.close();
});

test('buildChatApiPayload and interpretChatApiResponse handle Option 1 Live routing cleanly', () => {
  const { buildChatApiPayload, interpretChatApiResponse } = loadChatFormatModule();

  const livePayload = buildChatApiPayload({
    message: '',
    persona: 'elo',
    attachment: { name: 'doc.docx', type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', size: 100, data: 'AA==' },
    liveActive: true,
    liveWsReadyState: 1,
  });
  assert.equal(livePayload.live_active, true);

  const staleWsPayload = buildChatApiPayload({
    message: 'oi',
    persona: 'jinx',
    attachment: null,
    liveActive: true,
    liveWsReadyState: 3,
  });
  assert.equal(staleWsPayload.live_active, false);

  assert.deepEqual(
    { ...interpretChatApiResponse(true, { reply: '', routed: 'live' }) },
    { ok: true, routedToLive: true, reply: '', error: '' }
  );
  assert.deepEqual(
    { ...interpretChatApiResponse(true, { reply: 'Resumo curto', routed: 'text' }) },
    { ok: true, routedToLive: false, reply: 'Resumo curto', error: '' }
  );
  const emptyErr = interpretChatApiResponse(true, { reply: '' });
  assert.equal(emptyErr.ok, false);
  assert.doesNotMatch(emptyErr.error, /cota|chave|rate limit/i);
  assert.doesNotMatch(interpretChatApiResponse(false, {}).error, /cota|chave|rate limit/i);
});

test('sendChatMessage in main.ts avoids duplicate text reply during active Live mode and keeps UI consistent', async () => {
  const { buildChatApiPayload, interpretChatApiResponse } = loadChatFormatModule();
  const mainSrc = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');

  const clearStart = mainSrc.indexOf('function clearAttachment(');
  const setEnd = mainSrc.indexOf('\nconst diaryButtonEl', clearStart);
  const sendStart = mainSrc.indexOf('async function sendChatMessage(');
  const sendEnd = mainSrc.indexOf('\nlet liveWs:', sendStart);
  const readyStart = mainSrc.indexOf('} else if (data.type === "ready")');
  const readyEnd = mainSrc.indexOf('} else if (data.type === "turn_complete")', readyStart);
  const liveReadyBranch = mainSrc.slice(readyStart, readyEnd);
  assert.match(liveReadyBranch, /chatInputEl\.disabled\s*=\s*false/);
  assert.match(liveReadyBranch, /sendButtonEl\.disabled\s*=\s*false/);
  const reconnectStart = mainSrc.indexOf('} else if (data.type === "live_reconnecting")');
  const reconnectEnd = mainSrc.indexOf('} else if (data.type === "ready")', reconnectStart);
  const reconnectBranch = mainSrc.slice(reconnectStart, reconnectEnd);
  assert.match(reconnectBranch, /chatInputEl\.disabled\s*=\s*true/);
  assert.match(reconnectBranch, /sendButtonEl\.disabled\s*=\s*true/);

  const sliceSrc = mainSrc.slice(clearStart, setEnd) + '\n' + mainSrc.slice(sendStart, sendEnd);
  const fnCode = ts.transpileModule(sliceSrc, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const dom = new JSDOM(
    '<input id="chat-input" /><button id="voice-button"></button><button id="send-button"></button><button id="attach-button"></button><input id="attach-file-input" /><div id="chat-attachment-preview"></div>'
  );
  const doc = dom.window.document;
  const chatInputEl = doc.getElementById('chat-input');
  const voiceButtonEl = doc.getElementById('voice-button');
  const sendButtonEl = doc.getElementById('send-button');
  const attachButtonEl = doc.getElementById('attach-button');
  const attachFileInputEl = doc.getElementById('attach-file-input');
  const chatAttachmentPreviewEl = doc.getElementById('chat-attachment-preview');

  const appended = [];
  const states = [];
  const errors = [];
  const fetchCalls = [];
  let fakeResponse = { ok: true, json: async () => ({ reply: '', routed: 'live' }) };

  const ctx = vm.createContext({
    document: doc,
    WebSocket: { OPEN: 1 },
    FileReader: dom.window.FileReader,
    chatInputEl,
    voiceButtonEl,
    sendButtonEl,
    attachButtonEl,
    attachFileInputEl,
    chatAttachmentPreviewEl,
    activePersona: 'elo',
    activeChatProvider: 'gemini',
    duoCallActive: false,
    personaName: (p) => (p === 'jinx' ? 'Jinx' : 'Elo'),
    stopPersonaHandoffPlayback: () => {},
    liveActive: true,
    liveServerReady: true,
    liveWs: { readyState: 1 },
    holoWorkspace: { command: () => false },
    personaCommand: () => null,
    activatePersona: async () => {},
    orb: { setFaceMorph: () => {} },
    isFaceActive: false,
    getAttachmentIcon: () => '📘',
    buildChatApiPayload,
    interpretChatApiResponse,
    appendMessage: (role, text, att) => appended.push({ role, text, att }),
    applyState: (s) => states.push(s),
    showError: (m) => errors.push(m),
    fetch: async (url, init) => {
      fetchCalls.push({ url, body: JSON.parse(init.body) });
      return fakeResponse;
    },
  });
  vm.runInContext(fnCode, ctx);

  ctx.currentAttachment = {
    name: 'pesquisa.docx',
    type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    size: 512,
    data: 'data:application/octet-stream;base64,AA==',
  };
  await ctx.sendChatMessage('');

  assert.equal(errors.length, 0);
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].body.live_active, true);
  assert.deepEqual(appended.map((m) => m.role), ['user']);
  assert.equal(appended[0].att.name, 'pesquisa.docx');
  assert.equal(states.at(-1), 'listening');
  assert.equal(chatInputEl.disabled, false, 'text input remains available after sending during an active Live session');
  assert.equal(sendButtonEl.disabled, false, 'send button is restored after routing text into the Live session');

  // Now simulate fallback when backend Live session already closed right before POST arrived
  fakeResponse = { ok: true, json: async () => ({ reply: 'Resumo no chat de texto', routed: 'text' }) };
  ctx.liveActive = false;
  ctx.liveWs = null;
  chatInputEl.disabled = false;
  sendButtonEl.disabled = false;
  await ctx.sendChatMessage('Oi');
  assert.deepEqual(appended.map((m) => [m.role, m.text]), [
    ['user', ''],
    ['user', 'Oi'],
    ['assistant', 'Resumo no chat de texto'],
  ]);
  assert.equal(sendButtonEl.disabled, false);
  assert.equal(states.at(-1), 'idle');
  dom.window.close();
});
