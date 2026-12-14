import net from 'node:net';
import path from 'node:path';
import fs from 'node:fs/promises';
import fsSync from 'node:fs';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { loadSession, saveSession } from './session.mjs';

export async function findPipePath() {
  if (process.platform === 'win32') {
    const pipes = await fs.readdir('\\\\.\\pipe\\');
    // Prioriza o pipe real da extensão do Chrome (formato: codex-browser-use\<guid>)
    // Evita os pipes internos do aplicativo ChatGPT Desktop (formato: codex-browser-use-<guid>) que recusam sessões externas
    const chromePipe = pipes.find(p => p.startsWith('codex-browser-use\\') || p.startsWith('codex-browser-use/'));
    const fallbackPipe = pipes.find(p => p.startsWith('codex-browser-use') && !p.startsWith('codex-browser-use-'));
    const anyPipe = chromePipe || fallbackPipe || pipes.find(p => p.startsWith('codex-browser-use'));
    if (!anyPipe) {
      throw new Error('No active codex-browser-use named pipe found. Is Google Chrome open with the extension installed?');
    }
    return path.join('\\\\.\\pipe', anyPipe);
  } else {
    return '/tmp/codex-browser-use';
  }
}

export function launchChromeSafe(url = null) {
  if (process.platform === 'win32') {
    const candidates = [
      path.join(process.env.PROGRAMFILES || 'C:\\Program Files', 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(process.env['PROGRAMFILES(X86)'] || 'C:\\Program Files (x86)', 'Google', 'Chrome', 'Application', 'chrome.exe'),
      path.join(process.env.LOCALAPPDATA || '', 'Google', 'Chrome', 'Application', 'chrome.exe'),
    ].filter(Boolean);
    const chromeExe = candidates.find(p => {
      try { return fsSync.existsSync(p); } catch { return false; }
    });
    if (chromeExe) {
      const child = spawn(chromeExe, url ? [String(url)] : [], { detached: true, stdio: 'ignore', shell: false });
      child.unref();
      return;
    }
    if (url) {
      const child = spawn('explorer.exe', [String(url)], { detached: true, stdio: 'ignore', shell: false });
      child.unref();
    }
    return;
  }
  const opener = process.platform === 'darwin' ? 'open' : 'xdg-open';
  const child = spawn(opener, url ? [String(url)] : [], { detached: true, stdio: 'ignore', shell: false });
  child.unref();
}

export const CURSOR_HELPER_JS = `
  function __sol_suppress_default_cursor() {
    const id = 'codex-suppress-default-cursor';
    if (!document.getElementById(id)) {
      const style = document.createElement('style');
      style.id = id;
      style.textContent = '#codex-agent-overlay-root { display: none !important; opacity: 0 !important; visibility: hidden !important; pointer-events: none !important; width: 0 !important; height: 0 !important; transform: scale(0) !important; }';
      (document.head || document.documentElement).appendChild(style);
    }
    const root = document.getElementById('codex-agent-overlay-root');
    if (root) {
      root.style.setProperty('display', 'none', 'important');
      root.style.setProperty('opacity', '0', 'important');
      root.style.setProperty('visibility', 'hidden', 'important');
      root.style.setProperty('pointer-events', 'none', 'important');
    }
  }

  function __sol_get_or_create_cursor(initialX, initialY) {
    __sol_suppress_default_cursor();
    let cur = document.getElementById('codex-virtual-cursor');
    if (!cur) {
      cur = document.createElement('div');
      cur.id = 'codex-virtual-cursor';
      cur.style.cssText = 'position:fixed;top:0;left:0;z-index:2147483647;pointer-events:none;will-change:transform;transition:transform 0.18s cubic-bezier(0.16, 1, 0.3, 1);transform:translate(' + initialX + 'px, ' + initialY + 'px);';

      const img = document.createElement('img');
      img.src = (window.chrome && chrome.runtime && chrome.runtime.getURL)
        ? chrome.runtime.getURL('images/cursor-chat.png')
        : 'chrome-extension://hehggadaopoacecdllhhajmbjkdcmajg/images/cursor-chat.png';
      img.onerror = () => {
        img.src = 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 28 28"><path d="M4 3 L20 11 L12 13 L8 21 Z" fill="black" stroke="white" stroke-width="2" stroke-linejoin="round"/></svg>';
      };
      img.style.cssText = 'width:28px;height:28px;filter:drop-shadow(0 2px 8px rgba(138,43,226,0.65));display:block;transform-origin:0 0;transition:transform 0.1s ease;';
      cur.appendChild(img);

      const ripple = document.createElement('div');
      ripple.id = 'codex-cursor-ripple';
      ripple.style.cssText = 'position:absolute;top:0;left:0;width:24px;height:24px;margin-top:-12px;margin-left:-12px;border-radius:50%;background:rgba(168,85,247,0.45);border:2px solid rgba(192,132,252,0.8);pointer-events:none;opacity:0;transform:scale(0.4);transition:transform 0.35s ease-out, opacity 0.35s ease-out;';
      cur.appendChild(ripple);

      document.documentElement.appendChild(cur);
    }
    return cur;
  }
`;

const ELEMENT_DISCOVERY_HELPER_JS = `
  function __sol_norm(str) {
    return String(str || '')
      .normalize('NFD')
      .replace(/[\\u0300-\\u036f]/g, '')
      .replace(/\\s+/g, ' ')
      .trim()
      .toLowerCase();
  }

  function __sol_queryAllDeep(selectors, root = document) {
    const out = [];
    const seen = new Set();
    const selStr = selectors.join(',');
    function walk(node) {
      if (!node || !node.querySelectorAll) return;
      try {
        for (const el of node.querySelectorAll(selStr)) {
          if (!seen.has(el)) {
            seen.add(el);
            out.push(el);
          }
        }
      } catch {}
      try {
        const allNodes = node.querySelectorAll('*');
        for (const el of allNodes) {
          if (el.shadowRoot) {
            walk(el.shadowRoot);
          }
        }
      } catch {}
    }
    walk(root);
    return out;
  }

  function __sol_getClickableRect(el) {
    let rect = el.getBoundingClientRect();
    if (rect.width >= 3 && rect.height >= 3) return rect;
    const children = el.querySelectorAll('img, span, div, svg, p, h1, h2, h3, h4');
    let best = rect;
    let bestArea = rect.width * rect.height;
    for (const ch of children) {
      const r = ch.getBoundingClientRect();
      const area = r.width * r.height;
      if (r.width >= 3 && r.height >= 3 && area > bestArea) {
        best = r;
        bestArea = area;
      }
    }
    return best;
  }

  // Senhas, códigos de uso único e dados de cartão nunca saem da página.
  function __sol_isProtected(el) {
    const type = String((el && el.type) || '').toLowerCase();
    const ac = String((el && el.getAttribute && el.getAttribute('autocomplete')) || '').toLowerCase();
    return type === 'password' ||
      ['current-password', 'new-password', 'one-time-code', 'cc-number', 'cc-csc'].some(t => ac.split(/\\s+/).includes(t));
  }

  function __sol_labelOf(el) {
    if (__sol_isProtected(el)) {
      // Retorna antes de qualquer acesso a el.value.
      return String(el.getAttribute('aria-label') || el.getAttribute('placeholder') || '[campo protegido]').slice(0, 120);
    }
    const imgAlt = el.querySelector && el.querySelector('img[alt]') ? el.querySelector('img[alt]').getAttribute('alt') : '';
    return String(
      el.innerText ||
      el.textContent ||
      el.value ||
      el.getAttribute('aria-label') ||
      el.getAttribute('placeholder') ||
      el.getAttribute('title') ||
      imgAlt ||
      ''
    ).trim().replace(/\\s+/g, ' ').slice(0, 120);
  }

  function __sol_isVisible(el) {
    if (!el || !el.isConnected) return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0' || style.pointerEvents === 'none') {
      return false;
    }
    const rect = __sol_getClickableRect(el);
    return rect.width >= 3 && rect.height >= 3;
  }

  function __sol_findElementByTarget(rawTarget, preferInputs = false) {
    const raw = String(rawTarget || '').trim();
    if (!raw) return null;

    // 1. Normalizar formatos [ref=e5], ref=e5, e5
    const refMatch = raw.match(/^\\[?\\s*(?:ref\\s*=\\s*)?(e\\d+)\\s*\\]?$/i);
    const refKey = refMatch ? refMatch[1].toLowerCase() : null;

    if (refKey && window.__sol_elements && window.__sol_elements.has(refKey)) {
      const cached = window.__sol_elements.get(refKey);
      if (cached && cached.isConnected && __sol_isVisible(cached)) {
        return cached;
      }
      // Nó desconectado por re-render SPA: recuperar via metadados salvos no último snap
      const meta = window.__sol_element_meta && window.__sol_element_meta.get(refKey);
      if (meta) {
        const candidates = __sol_queryAllDeep([
          'a[href]', 'button', 'input', 'textarea', 'select',
          '[role="button"]', '[role="link"]', '[role="textbox"]', '[role="searchbox"]',
          '[role="menuitem"]', '[role="tab"]', '[role="option"]', '[role="checkbox"]', '[role="switch"]',
          '[contenteditable="true"]', '[onclick]', 'summary', 'label[for]', '[tabindex]:not([tabindex="-1"])'
        ]);
        const targetNorm = __sol_norm(meta.text || meta.ariaLabel);
        for (const cand of candidates) {
          if (!__sol_isVisible(cand)) continue;
          if (meta.href && cand.getAttribute('href') === meta.href && cand.tagName.toLowerCase() === meta.tag) {
            return cand;
          }
          if (targetNorm && __sol_norm(__sol_labelOf(cand)) === targetNorm && cand.tagName.toLowerCase() === meta.tag) {
            return cand;
          }
        }
      }
    }

    // 2. Tentar como seletor CSS válido (protegido contra SyntaxError)
    if (!refKey) {
      try {
        const direct = document.querySelector(raw);
        if (direct && direct.isConnected && __sol_isVisible(direct)) {
          return direct;
        }
      } catch {}
    }

    // 3. Busca inteligente por texto visível / aria-label / placeholder / title / href (case + acento insensível)
    const queryNorm = __sol_norm(raw);
    if (!queryNorm) return null;
    const queryWords = queryNorm.split(' ').filter(w => w.length >= 2);

    const selectors = preferInputs
      ? ['input:not([type="hidden"])', 'textarea', '[contenteditable="true"]', '[role="textbox"]', '[role="searchbox"]', 'select']
      : [
          'a[href]', 'button', 'input[type="submit"]', 'input[type="button"]',
          '[role="button"]', '[role="link"]', '[role="menuitem"]', '[role="tab"]',
          '[role="option"]', '[role="checkbox"]', '[role="switch"]',
          'summary', 'label[for]', '[onclick]', '[tabindex]:not([tabindex="-1"])',
          'a', 'input', 'textarea', 'select'
        ];

    const candidates = __sol_queryAllDeep(selectors);
    let bestEl = null;
    let bestScore = 0;

    const vh = window.innerHeight || 900;
    const vw = window.innerWidth || 1440;

    for (const el of candidates) {
      if (!__sol_isVisible(el)) continue;
      const label = __sol_norm(__sol_labelOf(el));
      const aria = __sol_norm(el.getAttribute('aria-label') || '');
      const placeholder = __sol_norm(el.getAttribute('placeholder') || '');
      const title = __sol_norm(el.getAttribute('title') || '');
      const href = __sol_norm(el.getAttribute('href') || '');
      const fields = [label, aria, placeholder, title].filter(Boolean);
      if (fields.length === 0 && !href) continue;

      let score = 0;
      for (const f of fields) {
        if (f === queryNorm) {
          score = Math.max(score, 120);
        } else if (f.startsWith(queryNorm)) {
          score = Math.max(score, 95 - Math.min(25, (f.length - queryNorm.length) * 0.25));
        } else if (f.includes(queryNorm)) {
          score = Math.max(score, 75 - Math.min(30, (f.length - queryNorm.length) * 0.2));
        } else if (queryWords.length >= 2 && queryWords.every(w => f.includes(w))) {
          score = Math.max(score, 60 - Math.min(20, (f.length - queryNorm.length) * 0.15));
        }
      }
      if (score === 0 && href && href.includes(queryNorm) && queryNorm.length >= 4) {
        score = 45;
      }
      if (score <= 0) continue;

      const tag = el.tagName.toLowerCase();
      if (!preferInputs && (tag === 'a' || tag === 'button' || el.getAttribute('role') === 'link' || el.getAttribute('role') === 'button')) {
        score += 12;
      }
      const rect = __sol_getClickableRect(el);
      const inView = rect.bottom > 0 && rect.top < vh && rect.right > 0 && rect.left < vw;
      if (inView) score += 15;

      if (score > bestScore) {
        bestScore = score;
        bestEl = el;
      }
    }

    return bestEl;
  }
`;

export class BrowserBridge {
  constructor(pipePath, session) {
    this.pipePath = pipePath;
    this.session = session || loadSession();
    this.turnId = crypto.randomUUID();
    this.client = null;
    this.nextId = 1;
    this.pending = new Map();
    this.attachedTabs = new Set();
    this.readyTabs = new Set();
    this.buffer = Buffer.alloc(0);
  }

  async connect() {
    return new Promise((resolve, reject) => {
      this.client = net.connect(this.pipePath, () => {
        resolve();
      });

      this.client.on('data', (data) => this._onData(data));
      this.client.on('error', (err) => {
        for (const [id, entry] of this.pending) {
          if (entry.timer) clearTimeout(entry.timer);
          entry.reject(err);
        }
        this.pending.clear();
        reject(err);
      });
      this.client.on('close', () => {
        for (const [id, entry] of this.pending) {
          if (entry.timer) clearTimeout(entry.timer);
          entry.reject(new Error('Connection closed by pipe host'));
        }
        this.pending.clear();
      });
    });
  }

  _onData(data) {
    this.buffer = Buffer.concat([this.buffer, data]);
    while (this.buffer.length >= 4) {
      const len = this.buffer.readUInt32LE(0);
      if (this.buffer.length < 4 + len) break;
      const msgBuf = this.buffer.subarray(4, 4 + len);
      this.buffer = this.buffer.subarray(4 + len);

      try {
        const res = JSON.parse(msgBuf.toString('utf8'));
        if (res.id && this.pending.has(res.id)) {
          const { resolve, reject, timer } = this.pending.get(res.id);
          if (timer) clearTimeout(timer);
          this.pending.delete(res.id);
          if (res.error) {
            reject(new Error(res.error.message || JSON.stringify(res.error)));
          } else {
            resolve(res.result);
          }
        }
      } catch (err) {
        console.error('Failed to parse incoming RPC message:', err);
      }
    }
  }

  async send(method, params = {}) {
    if (!this.client || this.client.destroyed) {
      throw new Error('Bridge is not connected');
    }
    const id = this.nextId++;
    const timeoutMs = params.timeoutMs !== undefined ? Number(params.timeoutMs) : 15000;
    const payload = {
      jsonrpc: '2.0',
      id,
      method,
      params: {
        session_id: this.session.sessionId,
        turn_id: params.turn_id || this.turnId,
        timeoutMs,
        ...params
      }
    };
    const jsonStr = JSON.stringify(payload);
    const buf = Buffer.alloc(4 + Buffer.byteLength(jsonStr, 'utf8'));
    buf.writeUInt32LE(Buffer.byteLength(jsonStr, 'utf8'), 0);
    buf.write(jsonStr, 4, 'utf8');

    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (this.pending.has(id)) {
          this.pending.delete(id);
          reject(new Error(`RPC timeout (${timeoutMs}ms) waiting for ${method}`));
        }
      }, Math.max(1000, timeoutMs + 1000));
      if (typeof timer.unref === 'function') timer.unref();
      this.pending.set(id, { resolve, reject, method, timer });
      this.client.write(buf);
    });
  }

  async getInfo() {
    return await this.send('getInfo');
  }

  async getUserTabs() {
    return await this.send('getUserTabs');
  }

  async getSessionTabs() {
    return await this.send('getTabs');
  }

  async claimTab(tabId) {
    return await this.send('claimUserTab', { tabId: Number(tabId) });
  }

  async attachTab(tabId) {
    const numId = Number(tabId);
    if (!this.attachedTabs.has(numId)) {
      const attachPayload = {
        tabId: numId,
        networkPolicy: { timeoutMs: 15000, constraints: [] }
      };
      try {
        await this.send('attach', attachPayload);
      } catch {
        // Compatibilidade com versões antigas da extensão sem networkPolicy
        try {
          await this.send('attach', { tabId: numId });
        } catch {}
      }
      this.attachedTabs.add(numId);
    }
  }

  async reattachTab(tabId) {
    const numId = Number(tabId);
    this.readyTabs.delete(numId);
    this.attachedTabs.delete(numId);
    const attachPayload = {
      tabId: numId,
      networkPolicy: { timeoutMs: 15000, constraints: [] }
    };
    try {
      await this.send('attach', attachPayload);
    } catch {}
    try {
      await this.send('detach', { tabId: numId });
    } catch {}
    try {
      await this.send('attach', attachPayload);
    } catch {
      await this.send('attach', { tabId: numId });
    }
    this.attachedTabs.add(numId);
  }

  async suppressDefaultCursor(tabId) {
    const numId = Number(tabId);
    const suppressScript = `
      (() => {
        const id = 'codex-suppress-default-cursor';
        if (!document.getElementById(id)) {
          const style = document.createElement('style');
          style.id = id;
          style.textContent = '#codex-agent-overlay-root { display: none !important; opacity: 0 !important; visibility: hidden !important; pointer-events: none !important; width: 0 !important; height: 0 !important; transform: scale(0) !important; }';
          (document.head || document.documentElement).appendChild(style);
        }
        const root = document.getElementById('codex-agent-overlay-root');
        if (root) {
          root.style.setProperty('display', 'none', 'important');
          root.style.setProperty('opacity', '0', 'important');
          root.style.setProperty('visibility', 'hidden', 'important');
          root.style.setProperty('pointer-events', 'none', 'important');
        }
      })();
    `;

    try {
      await this.send('executeCdp', {
        target: { tabId: numId },
        method: 'Runtime.evaluate',
        commandParams: {
          expression: suppressScript,
          returnByValue: true
        }
      });
    } catch {}
  }

  async ensureTabReady(tabId, { markUpdated = true } = {}) {
    const numId = Number(tabId);
    if (this.readyTabs.has(numId)) {
      return;
    }
    try {
      await this.claimTab(numId);
    } catch {}
    await this.attachTab(numId);
    this.session.activeTabId = numId;
    if (markUpdated) {
      this.session.activeTabUpdatedAt = new Date().toISOString();
    }
    saveSession(this.session);
    try {
      await this.suppressDefaultCursor(numId);
    } catch {}
    this.readyTabs.add(numId);
  }

  _isProtectedOrInternalTab(tab) {
    const url = String(tab?.url || '').toLowerCase();
    if (!url) return true;
    if (
      url.startsWith('chrome://') ||
      url.startsWith('chrome-extension://') ||
      url.startsWith('edge://') ||
      url.startsWith('devtools://') ||
      url === 'about:blank'
    ) {
      return true;
    }
    if (
      url.startsWith('http://127.0.0.1:13000') ||
      url.startsWith('http://localhost:13000') ||
      url.startsWith('https://127.0.0.1:13000') ||
      url.startsWith('https://localhost:13000')
    ) {
      return true;
    }
    return false;
  }

  async resolveActiveTab(preferredTabId = null, { allowInternal = false } = {}) {
    const tabs = await this.getUserTabs();
    if (!tabs || tabs.length === 0) {
      const newTab = await this.createTab();
      return newTab.id;
    }

    if (preferredTabId) {
      const numId = Number(preferredTabId);
      if (tabs.some(t => t.id === numId)) {
        await this.ensureTabReady(numId);
        return numId;
      }
    }

    // Prioriza abas web externas (nunca sequestra a própria aba do ULTRON em 127.0.0.1:13000 quando há aba web aberta)
    const externalTabs = tabs.filter(t => !this._isProtectedOrInternalTab(t));
    const pool = (!allowInternal && externalTabs.length > 0) ? externalTabs : tabs;

    // 1. Se a extensão marcar explicitamente uma aba do pool como ativa no Chrome, respeitar primeiro
    const chromeActive = pool.find(t => t.active === true);
    if (chromeActive) {
      await this.ensureTabReady(chromeActive.id);
      return chromeActive.id;
    }

    // 2. Ordenar abas pela mais recentemente aberta/focada (lastOpened)
    const parseTs = (val) => {
      if (!val) return 0;
      const ms = Date.parse(val);
      return Number.isFinite(ms) ? ms : 0;
    };
    const sortedByRecent = [...pool].sort((a, b) => parseTs(b.lastOpened) - parseTs(a.lastOpened));
    const newestTab = sortedByRecent[0];
    const newestTs = parseTs(newestTab?.lastOpened);

    // 3. Só mantém activeTabId salvo em sessão se ele ainda existir no pool E tiver sido selecionado mais recentemente que a aba mais nova
    const savedTab = this.session.activeTabId
      ? pool.find(t => t.id === this.session.activeTabId)
      : null;
    const savedUpdatedTs = parseTs(this.session.activeTabUpdatedAt);

    if (savedTab && savedUpdatedTs > 0 && savedUpdatedTs >= newestTs) {
      try {
        await this.ensureTabReady(savedTab.id, { markUpdated: false });
        return savedTab.id;
      } catch {}
    }

    const chosen = newestTab || pool[0];
    await this.ensureTabReady(chosen.id);
    return chosen.id;
  }

  async openOrNavigate(url, { newTab = false } = {}) {
    if (!newTab) {
      try {
        const tabs = await this.getUserTabs();
        const externalTabs = (tabs || []).filter(t => !this._isProtectedOrInternalTab(t));
        if (externalTabs.length > 0) {
          const targetId = await this.resolveActiveTab(null, { allowInternal: false });
          await this.navigateTab(targetId, url);
          return { id: targetId, url, reused: true };
        }
      } catch {}
    }
    const created = await this.createTab(url);
    return { ...created, url: url || created?.url || 'about:blank', reused: false };
  }

  async executeCdp(tabId, method, commandParams = {}) {
    const numId = Number(tabId);
    if (!this.readyTabs.has(numId)) {
      await this.ensureTabReady(numId);
    }
    try {
      return await this.send('executeCdp', {
        target: { tabId: numId },
        method,
        commandParams
      });
    } catch (err) {
      const msg = err.message || '';
      if (msg.includes('Debugger is not attached') || msg.includes('Debugger unattached') || msg.includes('No target with given id')) {
        // Self-heal stale debugger attachment
        await this.reattachTab(numId);
        this.readyTabs.add(numId);
        return await this.send('executeCdp', {
          target: { tabId: numId },
          method,
          commandParams
        });
      }
      throw err;
    }
  }

  async createTab(url = null) {
    let tab = null;
    try {
      tab = await this.send('createTab', {});
    } catch {}

    if (tab && tab.id) {
      this.session.activeTabId = tab.id;
      this.session.activeTabUpdatedAt = new Date().toISOString();
      saveSession(this.session);
      try {
        await this.attachTab(tab.id);
      } catch {}

      if (url) {
        try {
          await this.navigateTab(tab.id, url);
        } catch {
          launchChromeSafe(url);
        }
      }
      return tab;
    }

    launchChromeSafe(url);
    return { id: 0, url: url || 'about:blank' };
  }

  async navigateTab(tabId, url) {
    const numId = Number(tabId);
    await this.executeCdp(numId, 'Page.navigate', { url });
    await new Promise(r => setTimeout(r, 1200));
  }

  async evalInTab(tabId, expression, { userGesture = false } = {}) {
    const numId = Number(tabId);
    const res = await this.executeCdp(numId, 'Runtime.evaluate', {
      expression,
      returnByValue: true,
      awaitPromise: true,
      userGesture: Boolean(userGesture)
    });
    if (res.exceptionDetails) {
      const desc = res.exceptionDetails.exception?.description || res.exceptionDetails.text || JSON.stringify(res.exceptionDetails);
      throw new Error(desc);
    }
    return res.result ? res.result.value : null;
  }

  async snap(tabId, maxElements = 120) {
    const numId = Number(tabId);
    try {
      const state = await this.evalInTab(numId, 'document.readyState');
      if (state === 'loading') {
        await new Promise(r => setTimeout(r, 600));
      }
    } catch {}

    const snapExpression = `
      (() => {
        ${ELEMENT_DISCOVERY_HELPER_JS}

        window.__sol_elements = window.__sol_elements || new Map();
        window.__sol_elements.clear();
        window.__sol_element_meta = window.__sol_element_meta || new Map();
        window.__sol_element_meta.clear();

        const interactiveSelectors = [
          'a[href]', 'button', 'input:not([type="hidden"])', 'textarea', 'select',
          '[role="button"]', '[role="link"]', '[role="textbox"]', '[role="searchbox"]',
          '[role="menuitem"]', '[role="tab"]', '[role="option"]', '[role="checkbox"]', '[role="switch"]',
          '[contenteditable="true"]', '[onclick]', 'summary', 'label[for]',
          '[tabindex]:not([tabindex="-1"])'
        ];

        const all = __sol_queryAllDeep(interactiveSelectors);
        const vh = window.innerHeight || 900;
        const vw = window.innerWidth || 1440;

        const candidates = [];
        for (const el of all) {
          if (!__sol_isVisible(el)) continue;
          const rect = __sol_getClickableRect(el);
          const tag = el.tagName.toLowerCase();
          const role = el.getAttribute('role') || tag;
          const type = el.getAttribute('type') || '';
          // Ignora containers gigantes (ex: <article tabindex="0"> ou <div tabindex="0"> de feed) que já possuem links/botões internos
          const explicitRole = (el.getAttribute('role') || '').toLowerCase();
          const isContainerTag = tag === 'div' || tag === 'article' || tag === 'section' || tag === 'main' || tag === 'nav' || tag === 'aside';
          if (
            isContainerTag &&
            !['button', 'link', 'tab', 'menuitem', 'option', 'checkbox', 'switch', 'textbox', 'searchbox'].includes(explicitRole) &&
            el.querySelector &&
            el.querySelector('a[href], button, [role="button"], [role="link"]')
          ) {
            continue;
          }
          const text = __sol_labelOf(el);
          const href = tag === 'a' ? (el.getAttribute('href') || '').slice(0, 120) : '';
          const inView = rect.bottom > 0 && rect.top < vh && rect.right > 0 && rect.left < vw;

          if (!text && !href && tag !== 'input' && tag !== 'textarea' && tag !== 'select') {
            continue;
          }

          candidates.push({
            el,
            tag,
            role,
            type,
            text,
            href,
            inView,
            top: rect.top,
            left: rect.left,
            x: Math.round(rect.left + rect.width / 2),
            y: Math.round(rect.top + rect.height / 2),
            width: Math.round(rect.width),
            height: Math.round(rect.height),
          });
        }

        // Prioriza elementos atualmente visíveis na tela (viewport) em ordem de leitura
        candidates.sort((a, b) => {
          if (a.inView !== b.inView) return a.inView ? -1 : 1;
          if (Math.abs(a.top - b.top) > 16) return a.top - b.top;
          return a.left - b.left;
        });

        const visible = [];
        let counter = 1;
        for (const item of candidates) {
          if (visible.length >= ${Number(maxElements) || 120}) break;
          const ref = 'e' + (counter++);
          window.__sol_elements.set(ref, item.el);
          window.__sol_element_meta.set(ref, {
            tag: item.tag,
            role: item.role,
            text: item.text,
            href: item.href,
            ariaLabel: item.el.getAttribute('aria-label') || '',
          });
          visible.push({
            ref,
            tag: item.tag,
            role: item.role,
            type: item.type,
            text: item.text,
            href: item.href,
            inView: item.inView,
            x: item.x,
            y: item.y,
            width: item.width,
            height: item.height
          });
        }

        return {
          title: document.title,
          url: window.location.href,
          totalInteractive: candidates.length,
          visibleCount: visible.length,
          elements: visible
        };
      })()
    `;

    return await this.evalInTab(numId, snapExpression);
  }

  async click(tabId, refOrSelector) {
    const numId = Number(tabId);
    const safeTarget = JSON.stringify(String(refOrSelector || ''));

    let tabsBeforeIds = new Set();
    try {
      const beforeTabs = await this.getUserTabs();
      tabsBeforeIds = new Set((beforeTabs || []).map(t => t.id));
    } catch {}

    // Passo 1: localizar elemento, verificar hit-test real (elementFromPoint) em múltiplos pontos e evitar clicar em overlays/botões vizinhos
    const prepareExpression = `
      (async () => {
        ${ELEMENT_DISCOVERY_HELPER_JS}

        const rawTarget = ${safeTarget};
        const el = __sol_findElementByTarget(rawTarget, false);

        if (!el || !el.isConnected) {
          const suggestions = [];
          const quick = __sol_queryAllDeep(['a[href]', 'button', '[role="button"]', '[role="link"]']);
          for (const q of quick) {
            if (!__sol_isVisible(q)) continue;
            const t = __sol_labelOf(q);
            if (t) suggestions.push(t.slice(0, 50));
            if (suggestions.length >= 8) break;
          }
          const hint = suggestions.length ? ' | Visíveis na página: ' + suggestions.join(' ; ') : '';
          throw new Error('Element not found: ' + rawTarget + hint);
        }

        el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));

        const vw = window.innerWidth || 1280;
        const vh = window.innerHeight || 720;
        const elTag = el.tagName.toLowerCase();

        function __sol_isGoodHit(hit) {
          if (!hit) return false;
          if (hit === el) return true;
          if (el.contains(hit)) {
            // Evita clicar num botão interno diferente (ex: coração de Favoritar ou seta de carrossel dentro de um card <a>)
            const hitBtn = hit.closest && hit.closest('button, [role="button"]');
            if (hitBtn && hitBtn !== el && el.contains(hitBtn) && elTag === 'a') {
              return false;
            }
            return true;
          }
          if (hit.contains(el)) {
            const hitTag = hit.tagName ? hit.tagName.toLowerCase() : '';
            return hitTag === 'a' || hitTag === 'button' || hitTag === 'label';
          }
          return false;
        }

        function __sol_findVerifiedPoint() {
          const rects = [];
          try {
            const clientRects = el.getClientRects ? Array.from(el.getClientRects()) : [];
            for (const r of clientRects) {
              if (r && r.width >= 4 && r.height >= 4) rects.push(r);
            }
          } catch {}
          const primary = __sol_getClickableRect(el);
          if (primary && primary.width >= 2 && primary.height >= 2) rects.push(primary);

          const ratios = [
            [0.5, 0.5],
            [0.25, 0.5],
            [0.75, 0.5],
            [0.5, 0.3],
            [0.5, 0.7],
            [0.18, 0.35],
            [0.82, 0.65],
          ];
          for (const r of rects) {
            for (const [rx, ry] of ratios) {
              const px = Math.round(Math.min(Math.max(r.left + r.width * rx, 2), vw - 2));
              const py = Math.round(Math.min(Math.max(r.top + r.height * ry, 2), vh - 2));
              if (px < 0 || py < 0 || px >= vw || py >= vh) continue;
              const hit = document.elementFromPoint(px, py);
              if (__sol_isGoodHit(hit)) {
                return { x: px, y: py, hitVerified: true, hitTag: hit ? hit.tagName.toLowerCase() : '' };
              }
            }
          }
          const fallbackX = Math.round(Math.min(Math.max(primary.left + primary.width / 2, 2), vw - 2));
          const fallbackY = Math.round(Math.min(Math.max(primary.top + primary.height / 2, 2), vh - 2));
          const fbHit = document.elementFromPoint(fallbackX, fallbackY);
          return {
            x: fallbackX,
            y: fallbackY,
            hitVerified: false,
            hitTag: fbHit ? fbHit.tagName.toLowerCase() : ''
          };
        }

        let pt = __sol_findVerifiedPoint();
        if (!pt.hitVerified) {
          for (const delta of [-160, 320]) {
            window.scrollBy({ top: delta, behavior: 'instant' });
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            pt = __sol_findVerifiedPoint();
            if (pt.hitVerified) break;
          }
        }

        const x = pt.x;
        const y = pt.y;

        window.__sol_last_click_el = el;

        // Cursor visual roxo e ripple
        ${CURSOR_HELPER_JS}
        const cur = __sol_get_or_create_cursor(Math.max(0, x - 140), Math.max(0, y - 140));
        cur.style.transform = 'translate(' + x + 'px, ' + y + 'px)';
        await new Promise(r => setTimeout(r, 120));

        const img = cur.querySelector('img');
        const ripple = document.getElementById('codex-cursor-ripple');
        if (img) img.style.transform = 'scale(0.82)';
        if (ripple) {
          ripple.style.transition = 'none';
          ripple.style.opacity = '1';
          ripple.style.transform = 'scale(0.4)';
          requestAnimationFrame(() => {
            ripple.style.transition = 'transform 0.35s ease-out, opacity 0.35s ease-out';
            ripple.style.transform = 'scale(2.5)';
            ripple.style.opacity = '0';
          });
        }
        setTimeout(() => { if (img) img.style.transform = 'scale(1)'; }, 120);

        const text = __sol_labelOf(el).slice(0, 70);
        const anchor = elTag === 'a' ? el : (el.closest ? el.closest('a[href]') : null);
        const rawHref = anchor ? (anchor.getAttribute('href') || '') : '';
        let resolvedHref = '';
        if (rawHref && !rawHref.startsWith('#') && !rawHref.toLowerCase().startsWith('javascript:')) {
          try {
            resolvedHref = new URL(rawHref, window.location.href).href;
          } catch {}
        }
        return {
          success: true,
          target: '<' + elTag + '> ' + text,
          coords: [x, y],
          hitVerified: Boolean(pt.hitVerified),
          urlBefore: window.location.href,
          href: rawHref,
          resolvedHref
        };
      })()
    `;

    const res = await this.evalInTab(numId, prepareExpression, { userGesture: true });
    if (!res || !res.coords) {
      throw new Error(`Could not resolve clickable coordinates for: ${refOrSelector}`);
    }

    const [x, y] = res.coords;

    const triggerDomClick = async () => {
      await this.evalInTab(
        numId,
        `(() => {
          const el = window.__sol_last_click_el;
          if (el && el.isConnected) {
            if (typeof el.focus === 'function') { try { el.focus(); } catch {} }
            if (typeof el.click === 'function') { el.click(); }
          }
        })()`,
        { userGesture: true }
      );
    };

    // Passo 2: Se o hit-test confirmou que (x, y) acerta o elemento alvo, usa clique CDP real;
    // se um overlay externo cobria o ponto (hitVerified === false), evita clicar no elemento errado e usa el.click() direto com userGesture!
    let method = 'cdp_trusted';
    if (res.hitVerified !== false) {
      try {
        await this.executeCdp(numId, 'Input.dispatchMouseEvent', {
          type: 'mouseMoved',
          x,
          y,
          button: 'none',
          pointerType: 'mouse'
        });
        await this.executeCdp(numId, 'Input.dispatchMouseEvent', {
          type: 'mousePressed',
          x,
          y,
          button: 'left',
          buttons: 1,
          clickCount: 1,
          pointerType: 'mouse'
        });
        await this.executeCdp(numId, 'Input.dispatchMouseEvent', {
          type: 'mouseReleased',
          x,
          y,
          button: 'left',
          buttons: 0,
          clickCount: 1,
          pointerType: 'mouse'
        });
      } catch {
        method = 'dom_fallback';
        await triggerDomClick();
      }
    } else {
      method = 'dom_occluded_safe';
      await triggerDomClick();
    }

    try {
      await this.send('moveMouse', {
        tabId: numId,
        x,
        y,
        waitForArrival: false
      });
    } catch {}

    await new Promise(r => setTimeout(r, 520));

    const checkNavState = async () => {
      let curUrl = res.urlBefore || '';
      try {
        curUrl = await this.evalInTab(numId, 'window.location.href');
      } catch {}
      let newTabOpened = null;
      try {
        const afterTabs = await this.getUserTabs();
        newTabOpened = (afterTabs || []).find(t => !tabsBeforeIds.has(t.id) && !this._isProtectedOrInternalTab(t)) || null;
      } catch {}
      return { curUrl, newTabOpened };
    };

    let navState = await checkNavState();
    let urlAfter = navState.curUrl;
    let openedNewTab = false;
    let navigated = Boolean(urlAfter && res.urlBefore && urlAfter !== res.urlBefore);

    if (navState.newTabOpened) {
      openedNewTab = true;
      navigated = true;
      urlAfter = navState.newTabOpened.url || urlAfter;
      try {
        await this.ensureTabReady(navState.newTabOpened.id);
      } catch {}
    }

    // Passo 3: Se clicamos em um link navegável (<a href="https://...">) e a página NÃO mudou nem abriu aba,
    // faz fallback determinístico para garantir abertura exata do link alvo (ex: cards do Mercado Livre)
    const hasNavigableHref = Boolean(
      res.resolvedHref &&
      /^https?:\/\//i.test(res.resolvedHref) &&
      res.resolvedHref !== res.urlBefore
    );
    if (!navigated && hasNavigableHref) {
      if (method === 'cdp_trusted') {
        try {
          await triggerDomClick();
          await new Promise(r => setTimeout(r, 450));
          navState = await checkNavState();
          urlAfter = navState.curUrl;
          navigated = Boolean(urlAfter && res.urlBefore && urlAfter !== res.urlBefore);
          if (navState.newTabOpened) {
            openedNewTab = true;
            navigated = true;
            urlAfter = navState.newTabOpened.url || urlAfter;
            try { await this.ensureTabReady(navState.newTabOpened.id); } catch {}
          }
          if (navigated) method = 'cdp_plus_dom_verify';
        } catch {}
      }
      if (!navigated) {
        try {
          await this.navigateTab(numId, res.resolvedHref);
          urlAfter = await this.evalInTab(numId, 'window.location.href');
          navigated = Boolean(urlAfter && res.urlBefore && urlAfter !== res.urlBefore);
          if (navigated) method = 'href_direct_navigate';
        } catch {}
      }
    }

    return {
      ...res,
      method,
      urlAfter,
      navigated,
      openedNewTab
    };
  }

  async type(tabId, refOrSelector, text, { submit = false, clear = false } = {}) {
    const numId = Number(tabId);
    const safeTarget = JSON.stringify(String(refOrSelector || ''));
    const safeText = JSON.stringify(String(text ?? ''));

    const typeExpression = `
      (async () => {
        ${ELEMENT_DISCOVERY_HELPER_JS}

        const rawTarget = ${safeTarget};
        const el = __sol_findElementByTarget(rawTarget, true);

        if (!el || !el.isConnected) {
          throw new Error('Element not found: ' + rawTarget);
        }

        el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'center' });
        await new Promise(r => requestAnimationFrame(r));
        el.focus();

        const rect = __sol_getClickableRect(el);
        const x = Math.round(rect.left + rect.width / 2);
        const y = Math.round(rect.top + rect.height / 2);

        ${CURSOR_HELPER_JS}
        const cur = __sol_get_or_create_cursor(Math.max(0, x - 140), Math.max(0, y - 140));
        cur.style.transform = 'translate(' + x + 'px, ' + y + 'px)';
        await new Promise(r => setTimeout(r, 140));

        const isContentEditable = el.isContentEditable || el.getAttribute('contenteditable') === 'true';
        if (isContentEditable) {
          if (${Boolean(clear)}) {
            el.textContent = '';
          }
          document.execCommand('insertText', false, ${safeText});
          el.dispatchEvent(new Event('input', { bubbles: true }));
          return { success: true, value: el.innerText || el.textContent || ${safeText}, submitted: ${Boolean(submit)}, coords: [x, y], hasForm: false };
        }

        if (${Boolean(clear)}) {
          el.value = '';
        }

        const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        const set = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
        if (set) {
          set.call(el, ${safeText});
        } else {
          el.value = ${safeText};
        }

        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));

        return { success: true, value: __sol_isProtected(el) ? '[campo protegido]' : el.value, submitted: ${Boolean(submit)}, coords: [x, y], hasForm: Boolean(el.form) };
      })()
    `;

    const res = await this.evalInTab(numId, typeExpression, { userGesture: true });

    if (submit) {
      try {
        await this.executeCdp(numId, 'Input.dispatchKeyEvent', {
          type: 'rawKeyDown',
          key: 'Enter',
          code: 'Enter',
          windowsVirtualKeyCode: 13,
          nativeVirtualKeyCode: 13,
          text: '\r'
        });
        await this.executeCdp(numId, 'Input.dispatchKeyEvent', {
          type: 'keyUp',
          key: 'Enter',
          code: 'Enter',
          windowsVirtualKeyCode: 13,
          nativeVirtualKeyCode: 13
        });
      } catch {
        await this.evalInTab(
          numId,
          `(() => {
            const el = document.activeElement;
            if (el && el.form && typeof el.form.requestSubmit === 'function') {
              el.form.requestSubmit();
            }
          })()`,
          { userGesture: true }
        );
      }
    }

    if (res && res.coords) {
      try {
        await this.send('moveMouse', {
          tabId: numId,
          x: res.coords[0],
          y: res.coords[1],
          waitForArrival: false
        });
      } catch {}
    }
    await new Promise(r => setTimeout(r, 350));
    return res;
  }

  async moveMouse(tabId, x, y) {
    const numId = Number(tabId);
    const moveExpr = `
      (async () => {
        ${CURSOR_HELPER_JS}
        const cur = __sol_get_or_create_cursor(${Number(x)}, ${Number(y)});
        cur.style.transform = 'translate(' + ${Number(x)} + 'px, ' + ${Number(y)} + 'px)';
        await new Promise(r => setTimeout(r, 180));
        return { x: ${Number(x)}, y: ${Number(y)} };
      })()
    `;
    return await this.evalInTab(numId, moveExpr);
  }

  async scroll(tabId, direction = 'down', amount = 500) {
    const numId = Number(tabId);
    let x = 0;
    let y = 0;
    if (direction === 'down') y = Number(amount) || 500;
    else if (direction === 'up') y = -(Number(amount) || 500);
    else if (direction === 'right') x = Number(amount) || 500;
    else if (direction === 'left') x = -(Number(amount) || 500);
    else if (direction === 'top') {
      return await this.evalInTab(numId, 'window.scrollTo({ top: 0, behavior: "instant" })');
    } else if (direction === 'bottom') {
      return await this.evalInTab(numId, 'window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" })');
    }

    const scrollExpr = `window.scrollBy({ left: ${x}, top: ${y}, behavior: 'smooth' })`;
    await this.evalInTab(numId, scrollExpr);
    await new Promise(r => setTimeout(r, 400));
    return { direction, amount };
  }

  async captureScreenshot(tabId, format = 'png', quality = 80) {
    const numId = Number(tabId);
    const res = await this.executeCdp(numId, 'Page.captureScreenshot', {
      format,
      ...(format === 'jpeg' ? { quality } : {})
    });
    return Buffer.from(res.data, 'base64');
  }

  async closeTab(tabId) {
    const numId = Number(tabId);
    const res = await this.executeCdp(numId, 'Page.close', {});
    this.attachedTabs.delete(numId);
    this.readyTabs.delete(numId);
    if (this.session.activeTabId === numId) {
      this.session.activeTabId = null;
      this.session.activeTabUpdatedAt = null;
      saveSession(this.session);
    }
    return res;
  }

  disconnect() {
    for (const [, entry] of this.pending) {
      if (entry.timer) clearTimeout(entry.timer);
    }
    this.pending.clear();
    if (this.client) {
      this.client.end();
      this.client = null;
    }
  }
}
