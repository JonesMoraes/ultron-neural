import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t,'function showHolographicScoreboard(',
  '// ── Holographic Multimodal Media HUD', 'hudSportsContainer',
  'let hudSportsTimer=null, hudSportsExitTimer=null;');
test('sports logos have validated sources and no inline handlers', t => {
  const {w,hud}=setup(t);
  for(const logo of ['javascript:alert(1)','data:text/html,x','https://u:p@example.org/a.png']) {
    w.showHolographicScoreboard({matches:[{home_team:{logo},away_team:{logo}}]});
    assert.equal(hud.querySelectorAll('[onerror],script').length,0);
    assert.equal(hud.querySelector('img').getAttribute('src'),null);
  }
  w.showHolographicScoreboard({matches:[{home_team:{logo:'https://example.org/a.png'}}]});
  const img=hud.querySelector('img');
  assert.equal(img.src,'https://example.org/a.png');
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.style.display,'none');
});
test('sports malformed list and status do not crash the card', t => {
  const {w,hud}=setup(t);
  for(const payload of [null,{matches:{}},{matches:[null,7,{status:{},home_team:{name:{}}}]}]) {
    w.showHolographicScoreboard(payload);
    assert.ok(hud.querySelector('.hud-sports-card'));
    assert.ok(!hud.textContent.includes('[object Object]'));
  }
});
test('sports string booleans do not announce scheduled or live games', t => {
  const {w,hud}=setup(t);
  w.showHolographicScoreboard({partial:'false',matches:[{is_live:'false',is_upcoming:'false',status:'Finalizado',
    home_team:{score:'0'},away_team:{score:'1'}}]});
  assert.equal(hud.querySelector('.hud-sports-status-badge').textContent,'Finalizado');
  assert.equal(hud.querySelectorAll('.hud-sports-score-num').length,2);
  assert.ok(!hud.textContent.includes('cobertura parcial'));
});
test('sports metadata stays inert and zero scores remain visible', t => {
  const {w,hud}=setup(t); const bad='<img src=x onload="bad()">';
  w.showHolographicScoreboard({league:bad,queried_at:bad,matches:[{status:bad,
    home_team:{name:bad,score:0},away_team:{name:'Visitante',score:1}}]});
  assert.equal(hud.querySelectorAll('[onload]').length,0);
  assert.equal(hud.querySelector('.hud-sports-team-name').textContent,bad);
  assert.equal(hud.querySelector('.hud-sports-score-num').textContent,'0');
});
test('sports missing scores do not imply a scheduled match', t => {
  const {w,hud}=setup(t);
  w.showHolographicScoreboard({matches:[{status:'Estado não informado'}]});
  assert.equal(hud.querySelectorAll('.is-upcoming').length,0);
  assert.equal(hud.querySelector('.hud-sports-score-num').textContent,'-');
});
test('sports negative free-form status is not inferred as an upcoming game', t => {
  const {w,hud}=setup(t);
  w.showHolographicScoreboard({matches:[{status:'Não agendado: próximo jogo indefinido',is_upcoming:false}]});
  assert.equal(hud.querySelectorAll('.is-upcoming,.upcoming').length,0);
  assert.equal(hud.querySelector('.hud-sports-status-badge').textContent,'Não agendado: próximo jogo indefinido');
});
test('sports confirmed scheduled and live flags preserve their distinct displays', t => {
  const {w,hud}=setup(t);
  w.showHolographicScoreboard({partial:true,matches:[{status:'Agendado',is_upcoming:true,kickoff:'20:00'}]});
  assert.equal(hud.querySelector('.hud-sports-vs-badge').textContent,'VS');
  assert.ok(hud.textContent.includes('20:00'));
  assert.ok(hud.textContent.includes('cobertura parcial'));
  w.showHolographicScoreboard({matches:[{is_live:true,home_team:{score:'0'},away_team:{score:'2'}}]});
  assert.equal(hud.querySelector('.hud-sports-status-badge').textContent,'AO VIVO');
  assert.deepEqual([...hud.querySelectorAll('.hud-sports-score-num')].map(el=>el.textContent),['0','2']);
});
test('sports card supports google fallback summary safely and uses cyan and blood-red theme gradient', t => {
  const {w,hud}=setup(t);
  const evilSummary = '<img src=x onerror="evil()">Palmeiras enfrenta Peñarol dia 19/11 às 21h30 BRT.';
  w.showHolographicScoreboard({
    league:'Libertadores • Busca Google',
    source_label:'GOOGLE',
    google_summary: evilSummary,
    matches:[],
  });
  assert.equal(hud.querySelectorAll('[onerror],script').length,0);
  assert.equal(hud.querySelector('.hud-sports-espn-tag').textContent,'GOOGLE');
  assert.ok(hud.querySelector('.hud-sports-google-summary').textContent.includes('Palmeiras enfrenta Peñarol'));
  const cssSrc = readFileSync(new URL('../frontend/src/style.css', import.meta.url), 'utf8');
  assert.match(cssSrc, /\.hud-sports-header[\s\S]*0,\s*240,\s*255[\s\S]*178,\s*34,\s*34/);
});
