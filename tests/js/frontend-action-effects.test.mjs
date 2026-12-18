import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

function setupEffects(t) {
  const raw = readFileSync(new URL('../../frontend/src/action-effects.ts', import.meta.url), 'utf8');
  const cleaned = raw
    .replace(/^import .*?;\r?\n/gm, '')
    .replace(/export\s+(?=(type|interface|const|function)\b)/g, '');

  const js = ts.transpileModule(cleaned, {
    compilerOptions: { target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const dom = new JSDOM('<!doctype html><html><body><canvas id="orb-canvas"></canvas></body></html>', {
    url: 'http://127.0.0.1:13000/',
    pretendToBeVisual: true,
    runScripts: 'outside-only',
  });
  const w = dom.window;
  w.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
  w.eval(`${js}\nwindow.__fx = { installActionEffectsLayer, extractDisplayName, computeFaceArcPosition, ACTION_EFFECT_MOTION_TOKENS };`);
  const controller = w.__fx.installActionEffectsLayer({ burstWindowMs: 25 });
  t.after(() => {
    controller.destroy();
    dom.window.close();
  });
  return { w, controller, extractDisplayName: w.__fx.extractDisplayName, computeFaceArcPosition: w.__fx.computeFaceArcPosition };
}

test('extractDisplayName strips directory paths and prevents XSS', (t) => {
  const { w, controller, extractDisplayName } = setupEffects(t);
  assert.equal(extractDisplayName('C:\\Users\\Daniel\\Desktop\\Segredo\\balanco.pdf'), 'balanco.pdf');
  assert.equal(extractDisplayName('/home/user/docs/nota.txt'), 'nota.txt');

  const xssName = 'relatorio"<img src=x onerror=alert(1)>.pdf';
  controller.emit({
    event: 'action.succeeded',
    action: 'create_file',
    name: `C:\\Privado\\${xssName}`,
    bypassBurst: true,
  });

  const layer = w.document.getElementById('elo-action-effects-layer');
  assert.ok(layer);
  assert.equal(layer.querySelectorAll('img,script,[onerror]').length, 0);
  const nameEl = layer.querySelector('.elo-fx-name');
  assert.equal(nameEl.textContent, xssName);
  assert.ok(!nameEl.textContent.includes('Privado'));
});

test('long document updates from started to succeeded and respects non-blocking layer', (t) => {
  const { w, controller } = setupEffects(t);
  controller.emit({
    id: 'doc-1',
    event: 'action.started',
    action: 'create_document',
    name: 'proposta.pdf',
  });

  const layer = w.document.getElementById('elo-action-effects-layer');
  const chip = layer.querySelector('.elo-fx-chip');
  assert.ok(chip);
  assert.equal(chip.dataset.streaming, 'true');
  assert.ok(chip.querySelector('.elo-fx-kicker').textContent.includes('Escrevendo'));

  controller.emit({
    id: 'doc-1',
    event: 'action.succeeded',
    action: 'create_document',
    name: 'proposta.pdf',
  });

  assert.equal(chip.dataset.streaming, 'false');
  assert.ok(chip.classList.contains('is-done'));
  assert.ok(chip.querySelector('.elo-fx-kicker').textContent.includes('Documento pronto'));
});

test('burst events aggregate into compact batch chip with max 8 dots and accurate counter', async (t) => {
  const { w, controller } = setupEffects(t);
  for (let i = 0; i < 23; i++) {
    controller.emit({
      event: 'action.succeeded',
      action: 'create_file',
      name: `item_${i}.txt`,
    });
  }

  await new Promise((resolve) => setTimeout(resolve, 60));
  const layer = w.document.getElementById('elo-action-effects-layer');
  const batchChip = layer.querySelector('.elo-fx-chip.is-batch');
  assert.ok(batchChip);
  assert.equal(batchChip.querySelectorAll('.elo-fx-batch-dot').length, 8);
  assert.equal(batchChip.querySelector('.elo-fx-name').textContent, '+23 arquivos');
});

test('preferences toggle enabled, intensity, show_filename and failed state', (t) => {
  const { w, controller } = setupEffects(t);
  controller.setPreferences({ intensity: 'high', show_filename: false });
  assert.equal(w.document.documentElement.style.getPropertyValue('--fx-travel'), '24px');

  const layer = w.document.getElementById('elo-action-effects-layer');
  assert.equal(layer.dataset.hideNames, 'true');

  controller.emit({
    event: 'action.failed',
    action: 'create_folder',
    name: 'Protegida',
  });
  const chip = layer.querySelector('.elo-fx-chip');
  assert.equal(chip.dataset.status, 'failed');

  controller.setPreferences({ enabled: false });
  assert.equal(layer.childElementCount, 0);
});

test('setFaceMode frames action effect slots cleanly around left and right sides of bust silhouette on desktop and mobile', (t) => {
  const { w, controller, computeFaceArcPosition } = setupEffects(t);
  const layer = w.document.getElementById('elo-action-effects-layer');
  assert.equal(layer.dataset.faceMode, 'false');

  // Desktop flanking geometry check: bust centered at x=720 must remain clear
  const right0 = computeFaceArcPosition(0, 1440, 900, true);
  const left1 = computeFaceArcPosition(1, 1440, 900, true);
  assert.ok(right0.x >= 720 + 180, `desktop slot 0 should sit right of bust center (got ${right0.x})`);
  assert.ok(left1.x + 232 <= 720 - 180, `desktop slot 1 should sit left of bust center (got ${left1.x})`);

  // Mobile portrait geometry check: stays inside 390px viewport and avoids central face/chest band
  const mob0 = computeFaceArcPosition(0, 390, 844, true);
  const mob2 = computeFaceArcPosition(2, 390, 844, true);
  assert.ok(mob0.x >= 12 && mob0.x <= 390 - 180, 'mobile right chip stays inside viewport');
  assert.ok(mob0.y <= 180, 'mobile upper chip clears eyes/chest');
  assert.ok(mob2.y >= 460 && mob2.y <= 720, 'mobile lower chip sits below chest and above chat bar');

  controller.setFaceMode(true);
  assert.equal(layer.dataset.faceMode, 'true');

  controller.emit({ id: 'face-folder', event: 'action.started', action: 'create_folder', name: 'Relatorios', bypassBurst: true });
  controller.emit({ id: 'face-move', event: 'action.started', action: 'move', name: 'contrato.pdf', bypassBurst: true });
  const slots = layer.querySelectorAll('.elo-fx-slot');
  assert.equal(slots.length, 2);
  assert.notEqual(slots[0].style.transform, slots[1].style.transform);

  controller.setFaceMode(false);
  assert.equal(layer.dataset.faceMode, 'false');
});

test('extended agent action cards render dedicated animations and streaming labels without duplicates', (t) => {
  const { w, controller } = setupEffects(t);
  const layer = w.document.getElementById('elo-action-effects-layer');
  controller.setPreferences({ intensity: 'high' });

  const cases = [
    ['read_file', 'notas.md', 'Lendo…', 'Arquivo lido'],
    ['edit_file', 'app.py', 'Editando…', 'Arquivo editado'],
    ['search_web', 'previsao SP', 'Pesquisando…', 'Web consultada'],
    ['search_image', 'Planeta Saturno', 'Buscando imagem…', 'Imagem projetada'],
    ['run_command', 'git status', 'Executando…', 'Comando executado'],
    ['open_app', 'Calculadora', 'Abrindo…', 'Programa aberto'],
    ['computer_action', 'Janela', 'Automatizando…', 'Tela acionada'],
    ['play_music', 'Lofi Chill', 'Sincronizando áudio…', 'Mídia acionada'],
  ];

  cases.forEach(([action, name, startLabel, doneLabel], idx) => {
    const id = `ext-${idx}`;
    controller.emit({ id, event: 'action.started', action, name, bypassBurst: true });
    const chip = layer.querySelector(`.elo-fx-chip[data-action="${action}"]`);
    assert.ok(chip, `chip for ${action} must render`);
    assert.ok(chip.querySelector('.elo-fx-icon-stage svg'), `SVG stage missing for ${action}`);
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, startLabel);
    assert.equal(chip.querySelector('.elo-fx-name').textContent, name);

    controller.emit({ id, event: 'action.succeeded', action, name, bypassBurst: true });
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, doneLabel);
    controller.clear();
  });
});

test('open vs close, agenda, lists, settings, mute and vision cards render distinct animations in orb and face modes', (t) => {
  const { w, controller } = setupEffects(t);
  const layer = w.document.getElementById('elo-action-effects-layer');
  controller.setPreferences({ intensity: 'high' });
  controller.setFaceMode(true);

  const pairs = [
    ['agenda_open', 'Lembranças & Calendário', 'Abrindo agenda…', 'Agenda aberta'],
    ['agenda_close', 'Fechar Agenda', 'Fechando agenda…', 'Agenda fechada'],
    ['agenda_schedule', 'Reunião 20h', 'Agendando…', 'Lembrete agendado'],
    ['list_create', 'Checklist Lançamento', 'Criando lista…', 'Lista criada'],
    ['settings_fill', 'Campinas', 'Preenchendo painel…', 'Painel preenchido'],
    ['mic_mute', 'Microfone mudo', 'Mutando microfone…', 'Microfone mutado'],
    ['mic_unmute', 'Microfone ativo', 'Reativando microfone…', 'Microfone ativo'],
    ['vision_close', 'Desligar Câmera', 'Desligando visão…', 'Visão encerrada'],
  ];

  pairs.forEach(([action, name, startLabel, doneLabel], idx) => {
    const id = `pol-${idx}`;
    controller.emit({ id, event: 'action.started', action, name, bypassBurst: true });
    const chip = layer.querySelector(`.elo-fx-chip[data-action="${action}"]`);
    assert.ok(chip, `chip for ${action} must render in face mode`);
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, startLabel);
    controller.emit({ id, event: 'action.succeeded', action, name, bypassBurst: true });
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, doneLabel);
    controller.clear();
  });
});

test('holographic micro-animations render dedicated SVG icons and themes for chat, vision, diary, telemetry and widgets', (t) => {
  const { w, controller } = setupEffects(t);
  const layer = w.document.getElementById('elo-action-effects-layer');
  controller.setPreferences({ intensity: 'high' });

  const holoActions = [
    ['chat_open', 'Chat Aberto', 'Abrindo chat…', 'Chat aberto', undefined],
    ['chat_close', 'Chat Recolhido', 'Recolhendo chat…', 'Chat recolhido', undefined],
    ['face_open', 'Modo Rosto Ativo', 'Ativando rosto…', 'Modo Rosto ativo', undefined],
    ['face_close', 'Rosto Desativado', 'Restaurando orbe…', 'Rosto desativado', undefined],
    ['orb_reset', 'Orbe Normal', 'Normalizando orbe…', 'Orbe restaurado', undefined],
    ['call_end', 'Encerrar Chamada', 'Encerrando sessão…', 'Sessão encerrada', undefined],
    ['camera_vision', 'Webcam Ao Vivo', 'Ativando câmera…', 'Câmera ativa', 'cyan'],
    ['screen_vision', 'Visão de Tela', 'Monitorando tela…', 'Visão de tela', 'cyan'],
    ['screen_capture', 'Captura de Tela', 'Capturando tela…', 'Captura de tela', 'cyan'],
    ['music_next', 'Próxima Faixa', 'Avançando faixa…', 'Próxima faixa', undefined],
    ['music_volume', 'Volume 80%', 'Calibrando volume…', 'Volume ajustado', undefined],
    ['diary_open', 'Diário Neural', 'Abrindo diário…', 'Diário neural', undefined],
    ['diary_close', 'Fechar Diário', 'Fechando diário…', 'Diário fechado', undefined],
    ['weather_info', 'Clima • Campinas', 'Consultando clima…', 'Previsão do tempo', 'cyan'],
    ['sports_score', 'Placar • Palmeiras', 'Consultando placar…', 'Placar esportivo', 'cyan'],
    ['news_feed', 'Notícias de Hoje', 'Carregando notícias…', 'Notícias do dia', 'cyan'],
    ['hardware_telemetry', 'Telemetria PC', 'Lendo telemetria…', 'Telemetria PC', 'cyan'],
    ['servers_telemetry', 'Servidores Hermes', 'Consultando servidores…', 'Servidores Hermes', 'cyan'],
  ];

  holoActions.forEach(([action, name, startLabel, doneLabel, expectedTheme], idx) => {
    const id = `holo-${idx}`;
    controller.emit({ id, event: 'action.started', action, name, bypassBurst: true });
    const chip = layer.querySelector(`.elo-fx-chip[data-action="${action}"]`);
    assert.ok(chip, `chip for ${action} must render`);
    assert.equal(chip.dataset.theme, expectedTheme, `theme for ${action} must be ${expectedTheme}`);
    assert.ok(chip.querySelector('.elo-fx-icon-stage svg'), `SVG stage missing for ${action}`);
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, startLabel);
    assert.equal(chip.querySelector('.elo-fx-name').textContent, name);

    controller.emit({ id, event: 'action.succeeded', action, name, bypassBurst: true });
    assert.equal(chip.querySelector('.elo-fx-kicker').textContent, doneLabel);
    controller.clear();
  });
});



