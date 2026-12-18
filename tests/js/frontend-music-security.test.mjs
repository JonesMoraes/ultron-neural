import {loadModule} from './frontend-module.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import test from 'node:test';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));
const {JSDOM}=require('jsdom');
const ts=require('typescript');
const source=readFileSync(new URL('../../frontend/src/main.ts',import.meta.url),'utf8');
const start=source.indexOf('function renderMusicHud()');
const end=source.indexOf('function playMusicTrack(',start);
const code=ts.transpileModule(source.slice(start,end),{compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
function setup(t,track){
  const dom=new JSDOM('<div id="hud"></div>',{runScripts:'outside-only'});
  t.after(()=>dom.window.close());
  const w=dom.window;
  Object.assign(w,{hudMusicContainer:w.document.getElementById('hud'),currentMusicTrack:track,
    isMusicPlaying:false,isAudioDucked:false,userMusicVolume:0.5,musicAudioEl:null});
  w.eval(code);return w;
}
test('music title and artist are inert text in the card and tooltip',t=>{
  const title='<img src=x onerror="bad()">';
  const artist='" onmouseover="bad()"><script>bad()</script>& Áudio';
  const w=setup(t,{title,artist});
  w.renderMusicHud();
  const hud=w.hudMusicContainer;
  assert.equal(hud.querySelectorAll('img,script,[onerror],[onmouseover]').length,0);
  for(const [selector,value] of [['.hud-music-title',title],['.hud-music-artist',artist]]){
    const node=hud.querySelector(selector);
    assert.equal(node.textContent,value);
    assert.equal(node.getAttribute('title'),value);
  }
});
test('legacy favorite metadata is ignored and music controls keep working',t=>{
  const w=setup(t,{title:'Canção & Voz',artist:'Artista de teste',is_favorite:true});
  let resumed=0,paused=0,stopped=0;
  Object.assign(w,{resumeMusic(){resumed++;},pauseMusic(){paused++;},stopMusic(){stopped++;}});
  w.renderMusicHud();
  assert.equal(w.hudMusicContainer.querySelector('.hud-music-title').textContent,'Canção & Voz');
  assert.equal(w.hudMusicContainer.querySelector('.hud-music-badge-fav'),null);
  w.document.getElementById('hud-music-play-pause-btn').click();
  assert.equal(resumed,1);
  w.isMusicPlaying=true;w.renderMusicHud();
  assert.ok(w.document.getElementById('hud-music-card').classList.contains('is-playing'));
  w.document.getElementById('hud-music-play-pause-btn').click();
  assert.equal(paused,1);
  w.document.getElementById('hud-music-stop-btn').click();
  assert.equal(stopped,1);
});

function setupProjection(t){
  const w=setup(t,{title:'teste',artist:'teste'});
  const begin=source.indexOf('function closeHolographicWord(');
  const finish=source.indexOf('// ── Holographic Celestial',begin);
  const projection=ts.transpileModule(source.slice(source.indexOf('function escapeDiaryText('),source.indexOf('interface DiaryHudData'))+source.slice(begin,finish),{compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;
  Object.assign(w,{personaName:()=> "ULTRON",activePersona:"elo",hudWordContainer:w.hudMusicContainer,hudWordTimer:null,hudWordExitTimer:null,
    clearAllHuds(){w.hudWordContainer.textContent='';},playSound(){},applyState(){},
    setTimeout(){return 1;},clearTimeout(){}});
  w.eval(projection);return w;
}
test('song projection keeps title and artist inert while preserving their accents',t=>{
  const w=setupProjection(t);
  const title='<img src=x onerror="bad()"> Canção';
  const artist='" onmouseover="bad()"><script>bad()</script>';
  w.showHolographicSongTitle(title,artist);
  assert.equal(w.hudWordContainer.querySelectorAll('img,script,[onerror],[onmouseover]').length,0);
  assert.equal(w.hudWordContainer.querySelector('.hud-song-icon-wrap'),null);
  assert.equal(w.hudWordContainer.querySelector('.hud-song-icon'),null);
  for(const [selector,value] of [['.hud-song-title',title],['.hud-song-artist',artist]]){
    const node=w.hudWordContainer.querySelector(selector);
    assert.equal(node.textContent,value);assert.equal(node.title,value);
  }
});

test('song projection CSS avoids spinning icon and transparent text-shadow halo artifacts',()=>{
  const css=readFileSync(new URL('../../frontend/src/style.css',import.meta.url),'utf8');
  const titleMatch=css.match(/\.hud-song-title\s*\{([^}]*)\}/);
  assert.ok(titleMatch,'.hud-song-title rule missing');
  const titleBody=titleMatch[1];
  assert.equal(/-webkit-background-clip\s*:\s*text/i.test(titleBody),false);
  assert.equal(/-webkit-text-fill-color\s*:\s*transparent/i.test(titleBody),false);
  assert.equal(/text-shadow\s*:/i.test(titleBody),false);
  assert.equal(/songIconSpin/i.test(css),false);
});
test('word projection treats accessibility label and animated characters as text',t=>{
  const w=setupProjection(t);
  const input='" onmouseover="bad()"><img src=x> Voz & Áudio';
  w.showHolographicWord(input);
  const display=w.hudWordContainer.querySelector('.hud-word-display');
  assert.equal(w.hudWordContainer.querySelectorAll('img,[onmouseover]').length,0);
  assert.equal(display.getAttribute('aria-label'),input.toUpperCase());
  assert.equal(display.textContent.replaceAll('\u00a0',' '),input.toUpperCase());
  assert.equal(display.querySelectorAll('.hud-word-char').length,Array.from(input.toUpperCase()).length);
  assert.equal(display.querySelector('.hud-word-char').style.animationDelay,'0.00s');
});

test('music HUD supports free screen dragging, preserves position across re-renders, ignores buttons, and resets on dblclick', t => {
  const w = setup(t, { title: 'Consciência Digital', artist: 'Artista de teste' });
  Object.defineProperty(w, 'innerWidth', { value: 1280, configurable: true });
  Object.defineProperty(w, 'innerHeight', { value: 720, configurable: true });
  const hud = w.hudMusicContainer;
  hud.getBoundingClientRect = () => ({ left: 820, top: 70, width: 400, height: 240, right: 1220, bottom: 310 });

  w.renderMusicHud();
  const header = hud.querySelector('.hud-music-header');
  assert.ok(header.querySelector('.hud-music-grip'));

  // Interactive button click must NOT start dragging
  const playBtn = hud.querySelector('#hud-music-play-pause-btn');
  playBtn.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 850, clientY: 180 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 600, clientY: 300 }));
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true, clientX: 600, clientY: 300 }));
  assert.equal(hud.style.left, '');

  // Dragging from header moves container freely and clamps within viewport
  header.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, button: 0, clientX: 900, clientY: 85 }));
  w.dispatchEvent(new w.MouseEvent('pointermove', { bubbles: true, clientX: 500, clientY: 285 }));
  assert.ok(hud.classList.contains('is-dragging'));
  w.dispatchEvent(new w.MouseEvent('pointerup', { bubbles: true, clientX: 500, clientY: 285 }));
  assert.equal(hud.classList.contains('is-dragging'), false);
  assert.equal(hud.style.left, '420px');
  assert.equal(hud.style.top, '270px');

  // Re-rendering (next track / pause) keeps dragged coordinates
  w.currentMusicTrack = { title: 'Próxima Canção', artist: 'Artista' };
  w.renderMusicHud();
  assert.equal(hud.style.left, '420px');
  assert.equal(hud.style.top, '270px');

  // Double clicking header restores default corner position
  hud.querySelector('.hud-music-header').dispatchEvent(new w.MouseEvent('dblclick', { bubbles: true }));
  assert.equal(hud.style.left, '');
  assert.equal(hud.style.top, '');
});

function setupPlaybackEngine(t, { track = null, tracksList = [], nextResponse = null } = {}) {
  const begin = source.indexOf('function renderMusicHud()');
  const finish = source.indexOf('\nif (musicAudioEl) {', begin);
  const block = ts.transpileModule(source.slice(begin, finish), {
    compilerOptions: { target: ts.ScriptTarget.ES2020 },
  }).outputText;

  const dom = new JSDOM('<div id="hud"></div><audio id="elo-music-player"></audio>', {
    runScripts: 'outside-only',
  });
  t.after(() => dom.window.close());
  const w = dom.window;

  const fetchCalls = [];
  const audioAttrs = new Map();
  const mockAudio = {
    paused: true,
    currentTime: 0,
    duration: 163,
    volume: 0.85,
    pauseCount: 0,
    playCount: 0,
    loadCount: 0,
    get src() {
      return audioAttrs.get('src') || '';
    },
    set src(val) {
      audioAttrs.set('src', String(val));
    },
    removeAttribute(name) {
      audioAttrs.delete(name);
    },
    pause() {
      this.paused = true;
      this.pauseCount++;
    },
    play() {
      this.paused = false;
      this.playCount++;
      return Promise.resolve();
    },
    load() {
      this.loadCount++;
    },
  };

  Object.assign(w, {
    hudMusicContainer: w.document.getElementById('hud'),
    musicAudioEl: mockAudio,
    currentMusicTrack: track,
    isMusicPlaying: Boolean(track),
    isAudioDucked: false,
    userMusicVolume: 0.85,
    isUserSpeakingDucked: false,
    isEloSpeakingDucked: false,
    userSpeechDuckingTimer: null,
    duckFadeRaf: null,
    playSound() {},
    async fetch(url, opts = {}) {
      fetchCalls.push({ url, opts });
      if (url === '/api/music/list') {
        return { ok: true, async json() { return { tracks: tracksList }; } };
      }
      if (url === '/api/music/next') {
        return { ok: true, async json() { return nextResponse ?? { ok: true, message: 'ok' }; } };
      }
      if (url === '/api/music/prev') {
        return { ok: true, async json() { return nextResponse ?? { ok: true, message: 'ok' }; } };
      }
      if (url === '/api/music/state') {
        return { ok: true, async json() { return { ok: true }; } };
      }
      return { ok: true, async json() { return { ok: true }; } };
    },
  });

  w.navigateTrack = loadModule('music-navigation', {fetch: w.fetch}).navigateTrack;
  w.eval(block);
  return { w, mockAudio, fetchCalls };
}

test('clicking close X stops and unloads audio in both Player and Browser views and syncs backend', async t => {
  const track2 = {
    filename: 'Consciência Digital.mp3',
    title: 'Consciência Digital',
    artist: 'Artista de teste',
    path: 'C:/musicas/Consciência Digital.mp3',
  };
  const { w, mockAudio, fetchCalls } = setupPlaybackEngine(t, { tracksList: [track2] });

  // 1) Start playback, then click X in Player HUD
  w.playMusicTrack(track2, '/api/music/stream?file=Consci%C3%AAncia%20Digital.mp3');
  assert.equal(mockAudio.paused, false);
  assert.ok(mockAudio.src.includes('Consci'));

  w.document.getElementById('hud-music-close-btn').click();
  assert.equal(mockAudio.paused, true);
  assert.equal(mockAudio.src, '');
  assert.ok(mockAudio.loadCount >= 1);
  assert.equal(w.isMusicPlaying, false);
  assert.equal(w.currentMusicTrack, null);
  const stopSync = fetchCalls.filter(c => c.url === '/api/music/state').pop();
  assert.ok(stopSync, 'expected backend sync on stop');
  assert.equal(JSON.parse(stopSync.opts.body).playing, false);
  assert.equal(JSON.parse(stopSync.opts.body).track, null);

  // 2) Start playback, switch to Music Browser view, then click X
  w.playMusicTrack(track2, '/api/music/stream?file=Consci%C3%AAncia%20Digital.mp3');
  assert.equal(mockAudio.paused, false);
  await w.openMusicBrowserHud('', [track2]);
  w.document.getElementById('hud-music-close-btn').click();

  assert.equal(mockAudio.paused, true);
  assert.equal(mockAudio.src, '');
  assert.ok(mockAudio.loadCount >= 2);
  assert.equal(w.isMusicPlaying, false);
  assert.equal(w.currentMusicTrack, null);
});

test('skipToNextTrack preserves playback when backend omits track field and syncs played tracks', async t => {
  const track1 = {
    filename: 'First Track.mp3',
    title: 'First Track',
    artist: 'Test Artist',
    path: 'C:/musicas/First Track.mp3',
  };
  const { w, mockAudio, fetchCalls } = setupPlaybackEngine(t, {
    track: track1,
    nextResponse: { ok: true, message: 'Pulando para a próxima faixa' },
  });
  w.playMusicTrack(track1, '/api/music/stream?file=fav.mp3');
  await w.skipToNextTrack();
  assert.equal(mockAudio.paused, false);
  assert.equal(w.isMusicPlaying, true);
  assert.ok(fetchCalls.some(c => c.url === '/api/music/state'));
});

test('idle tab unload does not wipe backend playback state, whereas active tab and explicit stop include client_id', t => {
  const { w, fetchCalls } = setupPlaybackEngine(t);
  w.stopMusic(true);
  assert.equal(fetchCalls.filter(c => c.url === '/api/music/state').length, 0);

  const track2 = {
    filename: 'Consciência Digital.mp3',
    title: 'Consciência Digital',
    artist: 'Artista de teste',
    path: 'C:/musicas/Consciência Digital.mp3',
  };
  w.playMusicTrack(track2, '/api/music/stream?file=cd.mp3');
  const playSync = fetchCalls.filter(c => c.url === '/api/music/state').pop();
  const playPayload = JSON.parse(playSync.opts.body);
  assert.equal(playPayload.playing, true);
  assert.ok(typeof playPayload.client_id === 'string' && playPayload.client_id.length > 0);

  w.stopMusic(true);
  const unloadSync = fetchCalls.filter(c => c.url === '/api/music/state').pop();
  const unloadPayload = JSON.parse(unloadSync.opts.body);
  assert.equal(unloadPayload.playing, false);
  assert.equal(unloadPayload.from_unload, true);
  assert.equal(unloadPayload.client_id, playPayload.client_id);
});

for (const [command, endpoint] of [['skipToNextTrack', 'next'], ['skipToPreviousTrack', 'prev']]) {
  test(command + ' respects end of queue and never replays a socket update', async t => {
    const first = {filename:'first.mp3', title:'First', artist:'Test'};
    const second = {filename:'second.mp3', title:'Second', artist:'Test'};
    const response = {track:second, url:'/api/music/stream?file=second.mp3'};
    const {w, mockAudio, fetchCalls} = setupPlaybackEngine(t, {track:first, nextResponse:response});
    const pending = w[command]();
    w.currentMusicTrack = second;
    await pending;
    assert.equal(fetchCalls[0].url, '/api/music/' + endpoint);
    assert.equal(mockAudio.playCount, 0);
    response.track = null;
    await w[command]();
    assert.equal(w.currentMusicTrack, null);
    assert.ok(mockAudio.pauseCount > 0);
  });
}

test('navigation plays the selected track directly and tolerates a failed request', async () => {
  const played = [];
  const player = {current: () => null, play: track => played.push(track.filename), stop: () => assert.fail()};
  const {navigateTrack} = loadModule('music-navigation', {
    fetch: async url => ({ok:url.endsWith('/prev'), json:async () => ({track:{filename:'previous.mp3'}})}),
  });
  await navigateTrack('next', player);
  await navigateTrack('prev', player);
  assert.deepEqual(played, ['previous.mp3']);
});
