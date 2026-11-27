import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { existsSync, readFileSync } from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const ts = require('typescript');

function loadPerfProfile() {
  const url = new URL('../frontend/src/perf-profile.ts', import.meta.url);
  assert.ok(existsSync(url), 'frontend/src/perf-profile.ts must exist');
  const source = readFileSync(url, 'utf8');
  const transpiled = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const ctx = vm.createContext({ exports: {} });
  vm.runInContext(transpiled, ctx);
  return ctx.exports;
}

test('classifyHardware identifies software/integrated GPU vs dedicated RTX GPU accurately', () => {
  const mod = loadPerfProfile();
  const sw = mod.classifyHardware({
    rendererString: 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)',
    cores: 4,
    deviceMemoryGb: 4,
  });
  assert.equal(sw.recommendedTier, 'lite');
  assert.equal(sw.isIntegratedOrSoftwareGpu, true);
  assert.equal(sw.cpuShareMode, true);

  const igpu = mod.classifyHardware({
    rendererString: 'ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0)',
    cores: 4,
    deviceMemoryGb: 8,
  });
  assert.equal(igpu.recommendedTier, 'balanced');
  assert.equal(igpu.isIntegratedOrSoftwareGpu, true);

  const dgpu = mod.classifyHardware({
    rendererString: 'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)',
    cores: 6,
    deviceMemoryGb: 8,
  });
  assert.equal(dgpu.recommendedTier, 'high');
  assert.equal(dgpu.isIntegratedOrSoftwareGpu, false);

  const highSpec = mod.resolveQualityProfile('auto', {
    rendererString: 'ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)',
    cores: 8,
    deviceMemoryGb: 8,
  });
  assert.equal(highSpec.tier, 'high');
  assert.equal(highSpec.pixelRatioCap, 2, 'default high quality preserves full 2x pixelRatio crispness');
  assert.equal(highSpec.maxFaceParticles, 60000);
});

test('resolveQualityProfile scales particle/line/refraction/blur budgets proportionally', () => {
  const mod = loadPerfProfile();
  const lite = mod.resolveQualityProfile('lite', { rendererString: 'RTX 4070', cores: 16, deviceMemoryGb: 32 });
  const bal = mod.resolveQualityProfile('balanced', { rendererString: 'RTX 4070', cores: 16, deviceMemoryGb: 32 });
  const high = mod.resolveQualityProfile('high', { rendererString: 'RTX 4070', cores: 16, deviceMemoryGb: 32 });

  assert.ok(lite.normalParticles < bal.normalParticles && bal.normalParticles < high.normalParticles);
  assert.ok(lite.maxFaceParticles < bal.maxFaceParticles && bal.maxFaceParticles < high.maxFaceParticles);
  assert.ok(lite.maxLines < bal.maxLines && bal.maxLines < high.maxLines);
  assert.equal(lite.enableBlurFx, false, 'lite mode must disable heavy backdrop-filter blur');
  assert.equal(lite.enableVoiceRefraction, false, 'lite mode must skip extra refraction FBO pass');
  assert.equal(lite.targetFps, 60, 'all quality modes target 60 FPS for responsive orb movement');
  assert.equal(bal.targetFps, 60);
  assert.equal(high.targetFps, 60);
  assert.equal(high.enableBlurFx, true);
  assert.equal(high.enableVoiceRefraction, true);
  assert.equal(mod.stepDownTier('high'), 'balanced');
  assert.equal(mod.stepDownTier('balanced'), 'lite');
  assert.equal(mod.stepDownTier('lite'), 'lite');
});

test('settings UI exposes performance mode selector and saves performance.mode', async t => {
  const html = readFileSync(new URL('../frontend/index.html', import.meta.url), 'utf8');
  const source = readFileSync(new URL('../frontend/src/settings.ts', import.meta.url), 'utf8');
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());

  const writes = [];
  const baseCfg = {
    has_api_key: true, api_key_masked: '********', user_name: 'Dani', agent_name: 'Elo',
    maya_name: 'Maya', voice: 'Enceladus', maya_voice: 'Kore', soul: '', maya_soul: '',
    available_voices: [], permissions: { files: true, internet: true, browser: true, computer: true, terminal: true, media: true },
    allowed_paths: [], mcp_servers: [], location: { city: 'São Paulo', state: 'SP', country: 'BR', latitude: -23.5, longitude: -46.6, confirmed: true },
    performance: { mode: 'balanced' },
  };
  dom.window.fetch = async (url, options) => {
    if (String(url).includes('/api/ui/state')) return { ok: true, json: async () => ({ ok: true }) };
    if (options?.method === 'POST') {
      writes.push(JSON.parse(options.body));
      return { ok: true, json: async () => ({ ok: true, config: baseCfg }) };
    }
    return { ok: true, json: async () => structuredClone(baseCfg) };
  };
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(r => setTimeout(r, 25));

  const perfSelect = dom.window.document.getElementById('setting-performance-mode');
  assert.ok(perfSelect, '#setting-performance-mode must exist in settings UI');
  assert.equal(perfSelect.value, 'balanced');

  const customWrapper = dom.window.document.getElementById('custom-performance-mode-wrapper');
  const customTrigger = dom.window.document.getElementById('custom-performance-mode-trigger');
  const triggerTitle = dom.window.document.getElementById('custom-performance-mode-trigger-title');
  const customMenu = dom.window.document.getElementById('custom-performance-mode-menu');
  assert.ok(customWrapper, '#custom-performance-mode-wrapper must exist');
  assert.ok(customTrigger, '#custom-performance-mode-trigger must exist');
  assert.ok(customMenu, '#custom-performance-mode-menu must exist');
  assert.equal(triggerTitle?.textContent, 'Equilibrado');

  const liteOption = customMenu.querySelector('.elo-custom-select-option[data-value="lite"]');
  assert.ok(liteOption, 'lite option must exist in custom performance menu');
  liteOption.click();

  assert.equal(perfSelect.value, 'lite');
  assert.equal(triggerTitle?.textContent, 'PC Fraco / Modo Leve');

  dom.window.document.getElementById('settings-save-btn').click();
  await new Promise(r => setTimeout(r, 25));
  assert.equal(writes[0]?.performance?.mode, 'lite');
});

test('createOrb synchronizes renderer backing size at startup and on restore without staying 300x150', () => {
  const orbSrc = readFileSync(new URL('../frontend/src/orb.ts', import.meta.url), 'utf8');
  assert.match(orbSrc, /function syncViewportSize\(/);
  assert.match(orbSrc, /applyPerformanceBudget\(\)[\s\S]{0,300}syncViewportSize\(\)/);
  assert.match(orbSrc, /Math\.abs\(canvas\.width - expectedW\)\s*>\s*2/);
  assert.match(orbSrc, /document\.addEventListener\(["']visibilitychange["']/);
  assert.match(orbSrc, /elo-soft-graphics/);
});

test('classifyHardware adapts integrated laptops/old GPUs with soft blur mode and handles live doctor report event', async t => {
  const mod = loadPerfProfile();
  const laptopUhd = mod.resolveQualityProfile('auto', {
    rendererString: 'ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0)',
    cores: 8,
    deviceMemoryGb: 8,
  });
  assert.equal(laptopUhd.tier, 'balanced', '8-thread Intel UHD laptop must adapt to balanced rather than forcing high');
  assert.equal(laptopUhd.blurMode, 'soft', 'integrated GPU must switch heavy compositor blur to soft mode');
  assert.ok(laptopUhd.maxFaceParticles <= 32000, 'integrated GPU face particles must scale down cleanly');

  const oldHd = mod.classifyHardware({
    rendererString: 'ANGLE (Intel, Intel(R) HD Graphics 4000 Direct3D11)',
    cores: 4,
    deviceMemoryGb: 4,
  });
  assert.equal(oldHd.recommendedTier, 'lite');

  const html = readFileSync(new URL('../frontend/index.html', import.meta.url), 'utf8');
  const source = readFileSync(new URL('../frontend/src/settings.ts', import.meta.url), 'utf8');
  const css = readFileSync(new URL('../frontend/src/style.css', import.meta.url), 'utf8');
  assert.ok(css.includes('body.elo-soft-graphics'), 'style.css must define adaptive body.elo-soft-graphics rules');

  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:13000/', runScripts: 'outside-only' });
  t.after(() => dom.window.close());
  dom.window.fetch = async () => ({
    ok: true,
    json: async () => ({
      has_api_key: true, user_name: 'Dani', agent_name: 'Elo', maya_name: 'Maya',
      voice: 'Enceladus', maya_voice: 'Kore', permissions: {}, allowed_paths: [],
      mcp_servers: [], location: { city: 'São Paulo', state: 'SP', country: 'BR', confirmed: true },
      performance: { mode: 'auto' },
    }),
  });
  dom.window.eval('var exports={};\n' + code + '\nexports.initSettings();');
  await new Promise(r => setTimeout(r, 25));

  dom.window.dispatchEvent(new dom.window.CustomEvent('elo:doctor-report', {
    detail: {
      summary: { overall_status: 'warning', critical: 0, warning: 1, ok: 10 },
      checks: [
        { id: 'gpu_and_quality', title: 'GPU & Qualidade Gráfica', status: 'warning', detail: 'Modo Equilibrado (Gráficos Suaves)', panel_tab: 'general', panel_highlight: 'setting-performance-mode' },
      ],
      markdown_prompt: '# Elo Doctor Live',
    },
  }));
  await new Promise(r => setTimeout(r, 15));
  assert.equal(dom.window.document.getElementById('elo-doctor-badge')?.textContent, '1 Aviso(s)');
  assert.ok(dom.window.document.getElementById('elo-doctor-checks')?.textContent?.includes('GPU & Qualidade Gráfica'));
  assert.equal(dom.window.document.getElementById('elo-doctor-copy-btn')?.disabled, false);
});

test('multi-news, corner glows, and adaptive modes minimize heavy WebGL blur passes', () => {
  const mod = loadPerfProfile();
  const ryzenIgpu = mod.classifyHardware({
    rendererString: 'ANGLE (AMD, AMD Radeon Graphics Direct3D11 vs_5_0 ps_5_0)',
    cores: 8,
    deviceMemoryGb: 8,
  });
  assert.equal(ryzenIgpu.isIntegratedOrSoftwareGpu, true);
  assert.equal(ryzenIgpu.recommendedTier, 'balanced');

  const css = readFileSync(new URL('../frontend/src/style.css', import.meta.url), 'utf8');
  assert.match(css, /\.hud-news-card\.is-multi-item[\s\S]*backdrop-filter:\s*none/, 'multi-news items must avoid stacked per-card backdrop-filter passes over WebGL');
  assert.doesNotMatch(css, /\.corner-glow-(?:bl|tr)::before[\s\S]{0,220}filter:\s*blur\(2\dpx\)/, 'corner ambient glows should not apply 22px full-layer blur every frame');
  assert.match(css, /body\.elo-soft-graphics[\s\S]*\.hud-news-card/, 'elo-soft-graphics must cover individual HUD projection cards');
  assert.match(css, /body\.elo-lite-mode[\s\S]*\.hud-news-card/, 'elo-lite-mode must cover individual HUD projection cards');

  const orbSrc = readFileSync(new URL('../frontend/src/orb.ts', import.meta.url), 'utf8');
  assert.doesNotMatch(orbSrc, /if\s*\([\s\S]{0,140}qualityProfile\.isIntegratedOrSoftwareGpu[\s\S]{0,140}stepDownTier/, 'FPS watchdog should protect all hardware in auto mode, not only integrated GPUs');

  const mainSrc = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
  assert.match(mainSrc, /function closeHolographicProjections\(/);
  assert.match(mainSrc, /close_visual_hud/);
  assert.match(mainSrc, /closeHolographicBlackboard[\s\S]{0,500}hudMediaContainer/);
});

test('high-priority close flows, projected doctor HUD, and media stream guards', () => {
  const mainSrc = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
  const holoSrc = readFileSync(new URL('../frontend/src/holographic-workspace.ts', import.meta.url), 'utf8');
  const settingsSrc = readFileSync(new URL('../frontend/src/settings.ts', import.meta.url), 'utf8');
  const css = readFileSync(new URL('../frontend/src/style.css', import.meta.url), 'utf8');

  // 1. closeHolographicProjections supports weather, conatus, diary, doctor and resets planet morph
  assert.match(mainSrc, /norm === "weather"/);
  assert.match(mainSrc, /norm === "conatus"/);
  assert.match(mainSrc, /norm === "diary"/);
  assert.match(mainSrc, /norm === "doctor"/);
  assert.match(mainSrc, /function closeHolographicProjections(?:(?!\nfunction )[\s\S])*?orb\.setPlanetMorph\(null\)/);

  // 2. Projected Doctor HUD on screen & standardized Doctor checklist
  assert.match(mainSrc, /function showHolographicDoctorReport\(/);
  assert.match(css, /\.hud-doctor-card/);
  assert.match(settingsSrc, /elo-doctor-summary-bar/);

  // 3. Transition locks for live/camera/vision streams
  assert.match(mainSrc, /liveConnecting/);
  assert.match(mainSrc, /cameraStarting/);
  assert.match(mainSrc, /visionStarting/);

  // 4. holoWorkspace.command does not swallow general "fecha o painel" / "pode fechar"
  assert.doesNotMatch(holoSrc, /o painel\|o relatorio/);
});

test('medium-priority optimizations, round glass close button, persona-reactive display engine, and Maya clock contrast', () => {
  const mainSrc = readFileSync(new URL('../frontend/src/main.ts', import.meta.url), 'utf8');
  const holoSrc = readFileSync(new URL('../frontend/src/holographic-workspace.ts', import.meta.url), 'utf8');
  const css = readFileSync(new URL('../frontend/src/style.css', import.meta.url), 'utf8');
  const personaCss = readFileSync(new URL('../frontend/src/persona-theme.css', import.meta.url), 'utf8');

  // 1. Round glassmorphic close button (.hud-card-close-btn / .hud-doctor-close-btn) & persona-reactive Doctor HUD
  assert.match(css, /\.hud-card-close-btn[\s\S]{0,400}border-radius:\s*50%/);
  assert.match(css, /html\[data-persona="maya"\]\s*\.hud-doctor-card/);
  assert.match(mainSrc, /summary\.warning\s*\?\?\s*summary\.counts\?\.warning/);
  assert.match(mainSrc, /item\.detail\s*\|\|\s*item\.summary/);

  // 2. Maya clock time highlight (high-contrast digits while keeping pink container)
  assert.match(personaCss, /html\[data-persona="maya"\]\s*\.hud-clock-digits/);

  // 3. Music browser close_browser & Spotify local pause
  assert.match(mainSrc, /act === "close_browser"/);
  assert.match(mainSrc, /act === "spotify"[\s\S]{0,180}musicAudioEl\.pause\(\)/);

  // 4. Escape key closes visionActive & HUD projections, and showPersona dispatches elo:close-all-huds
  assert.match(mainSrc, /if\s*\(visionActive\)\s*\{\s*stopVisionMode\(\)/);
  assert.match(mainSrc, /function showPersona[\s\S]{0,900}elo:close-all-huds/);

  // 5. Desktop teardown releases the active audio context and camera
  assert.match(mainSrc, /eloAudioCtx\?\.close\(\)/);
  assert.match(mainSrc, /function teardownEloClient[\s\S]*?stopCameraMode\(\)/);

  // 6. Holographic workspace clears tickTimer on clear()
  assert.match(holoSrc, /function clear\([^)]*\)[\s\S]{0,350}clearInterval\(tickTimer\)/);
});
