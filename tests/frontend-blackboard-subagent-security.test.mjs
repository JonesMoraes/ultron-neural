import test from 'node:test';
import assert from 'node:assert/strict';
import { setupHud } from './hud-test-utils.mjs';

const bad = '"><img src=x onerror="bad()"><svg onload="bad()"></svg><script>bad()</script>&';
function inert(root) {
  assert.equal(root.querySelectorAll('img,script,[onerror],[onload],[autofocus]').length, 0);
}
function blackboard(t) {
  return setupHud(t, 'function formatChalkInline(', 'function showHolographicConatus(',
    'hudBlackboardContainer');
}
test('lousa mantém HTML literal no título, conteúdo e notas com Markdown permitido', t => {
  const { w, hud } = blackboard(t);
  w.showHolographicBlackboard({
    title: bad, category: 'general',
    content: '### ' + bad + '\n\n**negrito** e *itálico*\n1. ' + bad + '\n- ' + bad +
      '\n> ' + bad + '\nFórmula: ' + bad,
    notes: 'Nota extra ' + bad,
  });
  inert(hud);
  assert.equal(hud.querySelector('.hud-blackboard-title').textContent, bad);
  assert.ok(hud.querySelector('.chalk-section-title').textContent.includes(bad));
  assert.equal(hud.querySelector('strong.chalk-bold').textContent, 'negrito');
  assert.equal(hud.querySelector('em.chalk-italic').textContent, 'itálico');
  assert.ok(hud.querySelector('.chalk-formula-content').textContent.includes(bad));
  assert.ok(hud.textContent.includes('Nota extra ' + bad));
});
test('lousa protege itens e substituição de uma projeção existente', t => {
  const { w, hud } = blackboard(t);
  w.showHolographicBlackboard({ title: 'Primeiro', items: ['normal'] });
  w.showHolographicBlackboard({ title: bad, items: ['**seguro** ' + bad], notes: bad });
  inert(hud);
  assert.equal(hud.querySelectorAll('.hud-blackboard-slate').length, 1);
  assert.equal(hud.querySelector('.chalk-item-text').textContent, 'seguro ' + bad);
});

function subagent(t) {
  const { w, hud } = setupHud(t, 'function _renderSubagentCardContent(',
    'function showHolographicSubagent(', 'hudMediaContainer');
  return { w, hud };
}
function data() {
  return {
    task_id: 'fixture', status: 'running', agent_type: bad, prompt: bad, plan_path: bad,
    tasks: [{ id: bad, phase: bad, desc: bad, completed: false }],
    percent: 25, completed_tasks: 0, total_tasks: 1,
  };
}
test('subagente protege textos e atributos na criação', t => {
  const { w, hud } = subagent(t);
  const value = data();
  value.percent = '0"><img src=x onerror="bad()">';
  value.completed_tasks = bad;
  value.total_tasks = bad;
  w._renderSubagentCardContent(hud, value);
  inert(hud);
  assert.equal(hud.querySelector('.hud-subagent-subtitle').textContent, bad);
  assert.equal(hud.querySelector('.hud-subagent-subtitle').title, bad);
  assert.equal(hud.querySelector('.hud-subagent-spec-path').title, bad);
  assert.equal(hud.querySelector('.hud-subagent-phase-row').getAttribute('data-phase-id'), bad);
  assert.equal(hud.querySelector('.hud-subagent-phase-desc').textContent, bad);
  assert.equal(hud.querySelector('.hud-subagent-fill').style.width, '0%');
});
test('subagente protege fases nas atualizações e conserva progresso', t => {
  const { w, hud } = subagent(t);
  const value = data();
  value.tasks = [{ id: 1, phase: 'Início', desc: 'Normal', completed: false }];
  w._renderSubagentCardContent(hud, value);
  value.tasks = [{ id: bad, phase: bad, desc: bad, completed: true }];
  value.percent = 100;
  value.completed_tasks = 1;
  value.status = 'completed';
  w._updateSubagentCardDOM(hud, value);
  inert(hud);
  assert.equal(hud.querySelector('.hud-subagent-phase-row').getAttribute('data-phase-id'), bad);
  assert.equal(hud.querySelector('.hud-subagent-phase-title').textContent, 'Fase ' + bad + ': ' + bad);
  assert.equal(hud.querySelector('.hud-subagent-phase-desc').textContent, bad);
  assert.equal(hud.querySelector('.hud-subagent-fill').style.width, '100%');
  assert.match(hud.querySelector('.hud-subagent-progress-val').textContent, /100%/);
  assert.ok(hud.querySelector('.hud-subagent-badge.is-completed'));
  value.percent = '50%;background:url(https://fixture.invalid)';
  w._updateSubagentCardDOM(hud, value);
  assert.equal(hud.querySelector('.hud-subagent-fill').style.width, '0%');
});