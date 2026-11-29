import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t, 'function showHolographicAgentsHealth(', 'function showHolographicGuardianSecurity(',
  'hudMediaContainer', 'const agentsHealthMarkup = new WeakMap<Element, string>();\n');
test('agents health names and malformed counters remain inert', t => {
  const {w,hud} = setup(t);
  const bad = '<img src=x onerror="bad()">';
  w.showHolographicAgentsHealth({total:bad,online_count:bad,offline_count:bad,all_ok:false,
    agents:[{name:bad,status:'ONLINE'}]});
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length,0);
  assert.equal(hud.querySelector('.hud-agent-name').textContent,bad);
  assert.ok(hud.querySelector('.hud-image-source-tag').textContent.includes('NÃO INFORMADO'));
});
test('agents health boolean strings cannot announce an operational fleet', t => {
  const {w,hud} = setup(t);
  w.showHolographicAgentsHealth({total:1,online_count:1,offline_count:0,all_ok:'false',agents:[{name:'Elo',status:'ONLINE'}]});
  assert.ok(!hud.querySelector('.hud-agents-banner').classList.contains('is-ok'));
  assert.ok(!hud.textContent.includes('100% OPERACIONAL'));
});
test('agents health missing and unrecognized status means unknown not a confirmed failure', t => {
  const {w,hud} = setup(t);
  w.showHolographicAgentsHealth({agents:[{name:'Jinx',status:'UNKNOWN'}]});
  const chip = hud.querySelector('.hud-agent-chip');
  assert.ok(!chip.classList.contains('is-failed'));
  assert.ok(chip.textContent.includes('NÃO INFORMADO'));
  w.showHolographicAgentsHealth({agents:{invalid:true}});
  assert.equal(hud.querySelectorAll('.hud-agent-chip').length,0);
});
test('agents health inconsistent or empty fleet counters never claim full operation', t => {
  const {w,hud} = setup(t);
  for (const data of [
    {total:0,online_count:0,offline_count:0,all_ok:true,agents:[]},
    {total:1,online_count:4,offline_count:-3,all_ok:true,agents:[{name:'Elo',status:'ONLINE'}]},
    {total:2,online_count:2,offline_count:0,all_ok:true,agents:[{name:'Elo',status:'FAIL'}]},
  ]) {
    w.showHolographicAgentsHealth(data);
    assert.ok(!hud.querySelector('.hud-agents-banner').classList.contains('is-ok'));
  }
});
test('agents health preserves zero and updates the existing card without replacing unchanged chips', t => {
  const {w,hud} = setup(t);
  const data = {total:1,online_count:0,offline_count:1,all_ok:false,agents:[{name:'Jinx',status:'FAIL'}]};
  w.showHolographicAgentsHealth(data);
  const card = hud.firstElementChild;
  const chip = hud.querySelector('.hud-agent-chip');
  assert.ok(hud.querySelector('.hud-image-source-tag').textContent.includes('0/1'));
  w.showHolographicAgentsHealth(data);
  assert.equal(hud.firstElementChild,card);
  assert.equal(hud.querySelector('.hud-agent-chip'),chip);
  w.showHolographicAgentsHealth({...data,online_count:1,offline_count:0,all_ok:true,agents:[{name:'Jinx',status:'ONLINE'}]});
  assert.equal(hud.firstElementChild,card);
  assert.ok(hud.querySelector('.hud-agent-chip').classList.contains('is-online'));
  assert.ok(hud.querySelector('.hud-agents-banner').classList.contains('is-ok'));
  assert.ok(!hud.textContent.includes('100% OPERACIONAL'));
});
