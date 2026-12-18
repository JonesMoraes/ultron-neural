import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const css = readFileSync(new URL('../../frontend/src/style.css', import.meta.url), 'utf8');
const html = readFileSync(new URL('../../frontend/index.html', import.meta.url), 'utf8');
const main = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');

test('HUDs share the ULTRON interface font and controls inherit it', () => {
  assert.match(css, /--ultron-ui-font:\s*"Segoe UI Variable",\s*Inter,\s*"Segoe UI",\s*system-ui,\s*sans-serif/);
  assert.match(css, /button,\s*input,\s*select,\s*textarea\s*\{[^}]*font-family:\s*inherit/s);
  assert.match(css, /:is\(\[class\*="hud-"\],\s*\[id\^="hud-"\]\)\s*\{\s*font-family:\s*var\(--ultron-ui-font\)/);
  assert.match(css, /#hud-blackboard-container svg text\s*\{\s*font-family:\s*var\(--ultron-ui-font\)/);
});

test('top control labels use sentence case instead of CSS uppercasing', () => {
  for (const selector of ['#mute-button', '#diary-button', '#agenda-button', '#mic-mode-button', '#persona-toggle-button']) {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const rule = css.match(new RegExp(`${escaped}\\s*\\{([^}]*)\\}`));
    assert.ok(rule, `${selector} style missing`);
    assert.doesNotMatch(rule[1], /text-transform:\s*uppercase/i);
  }
  const sharedControlRule = css.slice(css.indexOf('/* Shared font and sentence-case controls'));
  assert.match(sharedControlRule, /#settings-button/);
  assert.match(sharedControlRule, /text-transform:\s*none/);
  assert.match(sharedControlRule, /font-family:\s*var\(--ultron-ui-font\)/);
  assert.match(html, /id="mute-button"[^>]*>[\s\S]*?id="mute-button-label"[^>]*>Mic ativo/);
  assert.match(main, /muteLabelEl\.textContent = muted \? "Mic mutado" : "Mic ativo"/);
  assert.match(html, /id="mic-mode-label">Anti-eco desligado/);
  assert.match(main, /micModeLabelEl\.textContent = "Anti-eco"/);
  assert.match(html, /topbar-navigation[\s\S]*topbar-audio/);
  assert.match(html, /id="persona-toggle-button"[^>]*\baria-label="Persona atual:[^"]+"/);
});
