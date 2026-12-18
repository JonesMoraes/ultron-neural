import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const STYLE_CSS = readFileSync(new URL('../../frontend/src/style.css', import.meta.url), 'utf8');
const PERSONA_CSS = readFileSync(new URL('../../frontend/src/persona-theme.css', import.meta.url), 'utf8');
const SETTINGS_CSS = readFileSync(new URL('../../frontend/src/settings.css', import.meta.url), 'utf8');

function stripComments(css) {
  return css.replace(/\/\*[\s\S]*?\*\//g, '');
}

function parseRuleBlocks(rawCss) {
  const css = stripComments(rawCss);
  const rules = [];

  function walk(text, startIdx = 0) {
    let i = startIdx;
    let buf = '';
    while (i < text.length) {
      const ch = text[i];
      if (ch === '{') {
        const selector = buf.trim().replace(/\s+/g, ' ');
        buf = '';
        if (selector.startsWith('@keyframes') || selector.startsWith('@-webkit-keyframes')) {
          let depth = 1;
          i++;
          while (i < text.length && depth > 0) {
            if (text[i] === '{') depth++;
            else if (text[i] === '}') depth--;
            i++;
          }
          continue;
        }
        if (selector.startsWith('@media') || selector.startsWith('@supports')) {
          i = walk(text, i + 1);
          continue;
        }
        let depth = 1;
        const bodyStart = i + 1;
        i++;
        while (i < text.length && depth > 0) {
          if (text[i] === '{') depth++;
          else if (text[i] === '}') depth--;
          i++;
        }
        const body = text.slice(bodyStart, i - 1);
        rules.push({ selector, body });
        continue;
      }
      if (ch === '}') {
        return i + 1;
      }
      if (ch === ';') {
        // Ignore top-level @import/@charset statements.
        buf = '';
      } else {
        buf += ch;
      }
      i++;
    }
    return i;
  }

  walk(css, 0);
  return rules;
}

function extractBackgroundAlphas(body) {
  const bgMatch = body.match(/(?:^|;)\s*background\s*:([^;]+)/i);
  if (!bgMatch) return [];
  const bgVal = bgMatch[1];
  const alphas = [];
  const rgbaRegex = /rgba\(\s*(?:var\([^()]*\)|[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+)\s*,\s*([0-9]*\.?[0-9]+)\s*\)/gi;
  let m;
  while ((m = rgbaRegex.exec(bgVal)) !== null) {
    alphas.push(Number(m[1]));
  }
  return alphas;
}

function extractBlurValues(body) {
  const values = [];
  const blurRegex = /(?:^|;)\s*(?:-webkit-)?backdrop-filter\s*:[^;]*blur\(\s*([0-9]*\.?[0-9]+)px\s*\)/gi;
  let m;
  while ((m = blurRegex.exec(body)) !== null) {
    values.push(Number(m[1]));
  }
  return values;
}

function selectorMatches(ruleSelector, target) {
  return ruleSelector
    .split(',')
    .map((s) => s.trim())
    .includes(target);
}

test('CSS sources contain no UTF-8 replacement characters', () => {
  for (const [name, content] of [
    ['style.css', STYLE_CSS],
    ['persona-theme.css', PERSONA_CSS],
    ['settings.css', SETTINGS_CSS],
  ]) {
    assert.ok(!content.includes('\uFFFD'), `${name} contains U+FFFD replacement character`);
  }
});

test('chat card, Jinx theme, and message surfaces use light translucent crystal glass', () => {
  const styleRules = parseRuleBlocks(STYLE_CSS);
  const personaRules = parseRuleBlocks(PERSONA_CSS);

  const eloChat = styleRules.filter((r) => selectorMatches(r.selector, '#chat-panel'));
  assert.ok(eloChat.length >= 1, '#chat-panel rule missing');
  for (const rule of eloChat) {
    for (const alpha of extractBackgroundAlphas(rule.body)) {
      assert.ok(alpha <= 0.5, `#chat-panel alpha ${alpha} exceeds 0.50`);
    }
  }

  const jinxChat = personaRules.filter((r) => selectorMatches(r.selector, 'html[data-persona="jinx"] #chat-panel'));
  assert.ok(jinxChat.length >= 1, 'Jinx #chat-panel rule missing');
  for (const rule of jinxChat) {
    for (const alpha of extractBackgroundAlphas(rule.body)) {
      assert.ok(alpha <= 0.5, `Jinx #chat-panel alpha ${alpha} exceeds 0.50`);
    }
  }

  const jinxAssistant = personaRules.filter((r) =>
    selectorMatches(r.selector, 'html[data-persona="jinx"] .assistant-message')
  );
  assert.ok(jinxAssistant.length >= 1, 'Jinx .assistant-message rule missing');
  for (const rule of jinxAssistant) {
    for (const alpha of extractBackgroundAlphas(rule.body)) {
      assert.ok(alpha <= 0.2, `Jinx .assistant-message alpha ${alpha} exceeds 0.20`);
    }
  }

  const jinxInput = personaRules.filter((r) => selectorMatches(r.selector, 'html[data-persona="jinx"] #chat-input'));
  assert.ok(jinxInput.length >= 1, 'Jinx #chat-input rule missing');
  for (const rule of jinxInput) {
    for (const alpha of extractBackgroundAlphas(rule.body)) {
      assert.ok(alpha <= 0.4, `Jinx #chat-input alpha ${alpha} exceeds 0.40`);
    }
  }

  const collapsed = styleRules.filter((r) => selectorMatches(r.selector, '#chat-panel.is-collapsed'));
  assert.ok(collapsed.length >= 1, '#chat-panel.is-collapsed rule missing');
  for (const rule of collapsed) {
    for (const alpha of extractBackgroundAlphas(rule.body)) {
      assert.ok(alpha <= 0.58, `#chat-panel.is-collapsed alpha ${alpha} exceeds 0.58`);
    }
  }

  for (const [sel, maxAlpha] of [
    ['.assistant-message', 0.2],
    ['.user-message', 0.62],
    ['#chat-input', 0.3],
    ['.chat-attachment-preview', 0.55],
    ['.chat-attachment-card', 0.55],
  ]) {
    const matching = styleRules.filter((r) => selectorMatches(r.selector, sel));
    assert.ok(matching.length >= 1, `${sel} rule missing`);
    for (const rule of matching) {
      for (const alpha of extractBackgroundAlphas(rule.body)) {
        assert.ok(alpha <= maxAlpha, `${sel} alpha ${alpha} exceeds ${maxAlpha}`);
      }
    }
  }
});

test('HUD cards and main panels keep light GPU blur limits (<=4px cards, <=5px panels) and lighter glass backgrounds', () => {
  const styleRules = parseRuleBlocks(STYLE_CSS);
  const settingsRules = parseRuleBlocks(SETTINGS_CSS);

  const connectionBadge = styleRules.filter((rule) => selectorMatches(rule.selector, '#connection-badge'));
  assert.ok(connectionBadge.length >= 1, '#connection-badge rule missing');
  assert.deepEqual(connectionBadge.flatMap((rule) => extractBlurValues(rule.body)), []);

  const hudCardSelectors = [
    '#mute-button',
    '#diary-button',
    '#vision-indicator',
    '.hud-search-banner',
    '.hud-search-tab-pill',
    '.hud-search-card',
    '.hud-clock-card',
    '.hud-doc-card',
    '.hud-folder-card',
    '.hud-delete-card',
    '.hud-sports-card',
    '.hud-app-card',
    '.hud-image-card',
    '.hud-news-card',
    '.hud-local-media-card',
    '.hud-smart-home-card',
    '.hud-server-telemetry-card',
    '.hud-top-ram-card',
    '.hud-agents-health-card',
    '.hud-guardian-security-card',
    '.hud-conatus-card',
    '.hud-weather-card',
    '.hud-word-card',
    '.hud-celestial-card',
    '.hud-diary-card',
    '.hud-music-card',
    '.hud-song-card',
    '#camera-pip-container',
    '.hud-screen-picker-banner',
  ];

  for (const sel of hudCardSelectors) {
    const matching = styleRules.filter((r) => selectorMatches(r.selector, sel));
    assert.ok(matching.length >= 1, `${sel} rule missing`);
    const blurs = matching.flatMap((r) => extractBlurValues(r.body));
    assert.ok(blurs.length >= 1, `${sel} should preserve light card blur`);
    for (const px of blurs) {
      assert.ok(px <= 4, `${sel} backdrop-filter blur(${px}px) exceeds 4px`);
    }
    for (const rule of matching) {
      for (const alpha of extractBackgroundAlphas(rule.body)) {
        assert.ok(alpha <= 0.68, `${sel} background alpha ${alpha} exceeds 0.68`);
      }
    }
  }

  const settingsBtnRules = settingsRules.filter((r) => selectorMatches(r.selector, '#settings-button'));
  assert.ok(settingsBtnRules.length >= 1);
  for (const px of settingsBtnRules.flatMap((r) => extractBlurValues(r.body))) {
    assert.ok(px <= 4, `#settings-button blur(${px}px) exceeds 4px`);
  }

  for (const [sel, rules] of [
    ['#chat-panel', styleRules],
    ['#chat-panel.is-collapsed', styleRules],
    ['.hud-blackboard-slate', styleRules],
    ['.diary-drawer-content', styleRules],
    ['.settings-modal', settingsRules],
  ]) {
    const matching = rules.filter((r) => selectorMatches(r.selector, sel));
    const blurs = matching.flatMap((r) => extractBlurValues(r.body));
    assert.ok(blurs.length >= 1, `${sel} should keep light blur`);
    for (const px of blurs) {
      assert.ok(px <= 5, `${sel} backdrop-filter blur(${px}px) exceeds 5px`);
    }
  }
});

test('child surfaces inside blurred panels avoid redundant nested backdrop-filter passes', () => {
  const styleRules = parseRuleBlocks(STYLE_CSS);
  const settingsRules = parseRuleBlocks(SETTINGS_CSS);

  const styleNestedChildren = [
    '#chat-toggle',
    '.assistant-message',
    '.user-message',
    '#chat-input',
    '#vision-button',
    '#camera-button',
    '.hud-card-header',
    '.hud-sports-header',
    '.hud-image-header',
    '.hud-image-source-tag',
    '.hud-news-header',
    '.blackboard-diagram-wrap',
    '.chalk-formula-card',
    '.blackboard-item.is-step',
    '.blackboard-notes-box',
    '.hud-weather-header',
    '.hud-weather-location-tag',
    '.hud-weather-celestial-block',
    '.hud-temp-card',
    '.diary-btn-action',
    '#diary-search-input',
    '.diary-chip',
    '.diary-card',
    '.diary-view-pane',
    '.diary-back-btn',
  ];

  for (const sel of styleNestedChildren) {
    const matching = styleRules.filter((r) => selectorMatches(r.selector, sel));
    assert.ok(matching.length >= 1, `${sel} missing in style.css`);
    for (const rule of matching) {
      assert.ok(
        !/backdrop-filter\s*:/i.test(rule.body),
        `${sel} has nested backdrop-filter inside blurred parent`
      );
    }
  }

  // .diary-view-pane slides over .diary-list-pane; keep an opaque dark surface to prevent note bleed-through.
  const viewPaneRules = styleRules.filter((r) => selectorMatches(r.selector, '.diary-view-pane'));
  const viewAlphas = viewPaneRules.flatMap((r) => extractBackgroundAlphas(r.body));
  assert.ok(viewAlphas.some((a) => a >= 0.9), '.diary-view-pane must stay opaque (>=0.90) to prevent bleed-through');

  const settingsNestedChildren = [
    '.settings-close-btn',
    '.settings-nav-tabs',
    '.settings-tab-btn',
    '.settings-input',
    '.settings-textarea',
    '.settings-btn-inline',
    '.voice-chip',
    '.voice-search-input',
    '.voice-card',
    '.settings-btn-cancel',
    '.mcp-dialog-backdrop',
    '.voice-chip-jinx',
  ];

  for (const sel of settingsNestedChildren) {
    const matching = settingsRules.filter((r) => selectorMatches(r.selector, sel));
    assert.ok(matching.length >= 1, `${sel} missing in settings.css`);
    for (const rule of matching) {
      assert.ok(
        !/backdrop-filter\s*:/i.test(rule.body),
        `${sel} has nested backdrop-filter inside .settings-modal`
      );
    }
  }
});

test('weather attribution link contrast color remains preserved', () => {
  const styleRules = parseRuleBlocks(STYLE_CSS);
  const attrLinks = styleRules.filter((r) => selectorMatches(r.selector, '.hud-weather-time-indicator a'));
  assert.ok(attrLinks.some((r) => /#7dd3fc/i.test(r.body)), '.hud-weather-time-indicator a must preserve #7dd3fc');
});
