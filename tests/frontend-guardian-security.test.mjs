import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';

function setup(t, data) {
  const {w, hud} = setupHud(t, 'function showHolographicGuardianSecurity(', '(window as unknown as {', 'hudMediaContainer');
  w.showHolographicGuardianSecurity(data);
  return hud;
}
test('Guardian missing telemetry never fabricates clean metrics or thirteen services',t=>{
  const hud=setup(t,{});
  for(const node of hud.querySelectorAll('.hud-security-tile-value')){
    assert.equal(node.textContent,'Não informado');
  }
  assert.ok(!hud.textContent.includes('13/13'));
  assert.ok(!hud.textContent.includes('100%'));
  assert.ok(hud.querySelector('.hud-security-banner').textContent.includes('SEM DADOS'));
});
test('Guardian findings are inert and an urgent report does not prove an intrusion',t=>{
  const bad='<img src=x onerror="bad()"><script>bad()</script>';
  const hud=setup(t,{severity:'urgent',findings:[bad],services_ok:1,services_total:2});
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length,0);
  assert.ok(hud.querySelector('.hud-security-banner').textContent.includes(bad.toUpperCase()));
  assert.ok(!hud.querySelector('.hud-image-source-tag').textContent.includes('INTRUSÃO DETECTADA'));
});
test('Guardian rejects malformed counters and boolean strings without creating markup',t=>{
  const hud=setup(t,{severity:'normal',external_logins_count:'<img src=x>',
    unexpected_ports_count:-2,failed_password_recent:'false',services_ok:Infinity,services_total:13});
  assert.equal(hud.querySelectorAll('img').length,0);
  for(const node of hud.querySelectorAll('.hud-security-tile-value')) assert.equal(node.textContent,'Não informado');
});
test('Guardian displays reported counts including zero without claiming absolute security',t=>{
  const hud=setup(t,{severity:'normal',external_logins_count:0,unexpected_ports_count:2,
    failed_password_recent:false,services_ok:3,services_total:4});
  const values=[...hud.querySelectorAll('.hud-security-tile-value')].map(n=>n.textContent);
  assert.ok(values[0].includes('0'));assert.ok(values[1].includes('Nenhuma falha'));
  assert.ok(values[2].includes('2'));assert.ok(values[3].includes('3/4'));
  assert.ok(!hud.textContent.includes('100%'));
});
