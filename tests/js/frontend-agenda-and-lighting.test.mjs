import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, '..', '..');
const html = readFileSync(resolve(root, 'frontend/index.html'), 'utf8');
const css = readFileSync(resolve(root, 'frontend/src/style.css'), 'utf8');
const mainTs = readFileSync(resolve(root, 'frontend/src/main.ts'), 'utf8');

test('top bar agrupa navegação, áudio e persona com agenda e painel disponíveis', () => {
  const start = html.indexOf('<div id="top-left-controls"');
  const end = html.indexOf('<!-- Painel de Configurações', start);
  assert.ok(start >= 0 && end > start, 'Deve existir #top-left-controls');
  const block = html.slice(start, end);
  assert.ok(block.includes('id="mute-button"'));
  assert.ok(block.includes('id="diary-button"'));
  assert.ok(block.includes('id="agenda-button"'), 'Falta #agenda-button em #top-left-controls');
  assert.ok(block.includes('id="settings-button"'));
  assert.ok(block.includes('role="group" aria-label="Navegação"'));
  assert.ok(block.includes('role="group" aria-label="Sessão e áudio"'));
  assert.ok(block.includes('id="assistant-label"'));
  assert.ok(block.includes('id="persona-toggle-button"'));
  assert.match(block, /<details id="topbar-more">[\s\S]*?id="mic-mode-button"[\s\S]*?id="duo-call-button"[\s\S]*?<\/details>/);
  assert.match(block, /<\/details>[\s\S]*?id="connection-badge"/);

  assert.ok(html.includes('id="agenda-drawer"'), 'Falta gaveta #agenda-drawer em index.html');
  assert.ok(html.includes('Lembranças'), 'Titulo do painel deve mencionar Lembranças e Calendário');
});

test('main.ts trata eventos de agenda, lembretes ativos e automute', () => {
  assert.ok(mainTs.includes('openAgendaDrawer'), 'main.ts deve expor/implementar openAgendaDrawer');
  assert.ok(mainTs.includes('agenda_reminder_due'), 'main.ts deve escutar lembretes vencidos via agenda_reminder_due');
  assert.ok(mainTs.includes('agenda_reminder_upcoming'), 'main.ts deve escutar pré-alertas via agenda_reminder_upcoming');
  assert.ok(mainTs.includes('playAgendaNotificationChime'), 'main.ts deve sintetizar som próprio de notificação da agenda');
  assert.ok(mainTs.includes('agenda_drawer_toggle'), 'main.ts deve suportar abertura da agenda pelo assistente');
  assert.ok(mainTs.includes('mute_control'), 'main.ts deve tratar comando mute_control vindo do backend');
  assert.ok(mainTs.includes('settings_updated'), 'main.ts deve repassar settings_updated para sincronizar o painel ao vivo');
});

test('iluminacao estatica suave ciano e vermelho-sangue para Elo, rosa e roxo para Jinx', () => {
  assert.ok(html.includes('id="corner-ambient-lighting"'), 'index.html deve incluir camada #corner-ambient-lighting');
  assert.match(css, /#corner-ambient-lighting/);
  assert.match(css, /\.corner-glow-bl/);
  assert.match(css, /\.corner-glow-tr/);
  assert.match(css, /html\[data-persona="jinx"\]\s*#corner-ambient-lighting|html\[data-persona="jinx"\]\s*\.corner-glow/);
  const cornerSection = css.slice(css.indexOf('#corner-ambient-lighting'), css.indexOf('#corner-ambient-lighting') + 2600);
  assert.ok(!cornerSection.includes('chatInputGlowTravel'), 'A iluminação dos cantos deve ser estática e não girar');
  assert.ok(cornerSection.includes('#00f0ff') || cornerSection.includes('0, 240, 255'), 'Elo deve ter tom azul ciano nos cantos');
  assert.ok(cornerSection.includes('#b22222') || cornerSection.includes('178, 34, 34'), 'Elo deve ter tom vermelho-sangue nos cantos');
});

test('digitar na agenda e listas nao dispara atalhos F/R do Elo e date/time usam tema escuro visivel', () => {
  assert.match(mainTs, /isEditableTarget/);
  assert.match(mainTs, /targetEl\.matches\("input, textarea, select"\)/);
  assert.match(mainTs, /#agenda-drawer/);
  assert.match(css, /\.agenda-quick-form input\[type="date"\]::-webkit-calendar-picker-indicator/);
  assert.match(css, /\.agenda-quick-form input\[type="time"\]::-webkit-calendar-picker-indicator/);
  assert.match(css, /color-scheme:\s*dark/);
  assert.match(css, /\.agenda-drawer-content::before/);
  assert.match(css, /\.agenda-list-progress-fill/);
});

test('painel de controle suporta fechar e salvar por comando de voz via elo:close-settings', () => {
  const settingsTs = readFileSync(resolve(root, 'frontend/src/settings.ts'), 'utf8');
  assert.ok(mainTs.includes('elo:close-settings'), 'main.ts deve disparar elo:close-settings quando open === false');
  assert.ok(settingsTs.includes('elo:close-settings'), 'settings.ts deve escutar elo:close-settings');
  assert.ok(settingsTs.includes('close_panel'), 'settings.ts deve fechar quando settings_updated vier com close_panel');
});

test('agenda inclui Springy segments nas abas, Drawn checkmark nos itens e Liquid toggle nas listas', () => {
  assert.ok(html.includes('id="agenda-tab-pill"'), 'index.html deve conter #agenda-tab-pill para animacao springy');
  assert.match(css, /\.agenda-tab-pill/);
  assert.match(css, /\.agenda-card-date-badge/);
  assert.match(css, /\.agenda-btn-delete|\.agenda-mini-btn\.is-danger/);
  assert.match(css, /\.agenda-btn-complete|\.agenda-mini-btn\.is-success/);
  assert.match(css, /\.agenda-drawn-check/);
  assert.match(css, /\.agenda-check-box/);
  assert.match(css, /\.liquid-toggle/);
  assert.match(css, /liquid-squish/);
  assert.ok(mainTs.includes('createDampedSpring') || mainTs.includes('springTabs'), 'main.ts deve integrar fisica de mola nas abas');
  assert.ok(mainTs.includes('agenda-card-date-badge'), 'main.ts deve renderizar badge destacada de data');
  assert.ok(mainTs.includes('toggle-all-list'), 'main.ts deve suportar Liquid toggle para alternar lista completa');
});

test('agenda badge exibe cor vermelha/coral para hoje e ciano para dias futuros, e chat minimiza via comando', () => {
  // 1. Estilos CSS do badge de notificações do botão AGENDA
  assert.match(css, /\.agenda-badge-count\.is-today/);
  assert.match(css, /\.agenda-badge-count\.is-upcoming/);
  assert.match(css, /agendaPulseToday/);

  // 2. Lógica no main.ts para diferenciar pendingToday vs upcomingCount
  assert.match(mainTs, /pendingToday > 0/);
  assert.match(mainTs, /agendaBadgeCountEl\.className = "agenda-badge-count is-today"/);
  assert.match(mainTs, /upcomingCount > 0/);
  assert.match(mainTs, /agendaBadgeCountEl\.className = "agenda-badge-count is-upcoming"/);

  // 3. Suporte no main.ts para fechar/minimizar o chat por comando (chat_panel_toggle)
  assert.match(mainTs, /setChatPanelCollapsed/);
  assert.match(mainTs, /chat_panel_toggle/);
});
