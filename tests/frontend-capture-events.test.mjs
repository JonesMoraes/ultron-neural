import assert from 'node:assert/strict';
import test from 'node:test';
import {loadModule} from './frontend-module.mjs';

function fixture() {
  let now = 0;
  const calls = [];
  const controls = name => ({
    start: () => calls.push(name + ':start'),
    stop: () => calls.push(name + ':stop'),
    toggle: () => calls.push(name + ':toggle'),
  });
  const filter = loadModule('hud-event-filter').createHudEventFilter(() => now);
  const handle = loadModule('capture-events').createCaptureHandler({
    camera: controls('camera'), screen: controls('screen'),
    microphone: enabled => calls.push(enabled),
    isDuplicate: filter.isDuplicateHudEvent,
  });
  return {handle, calls, advance() { now += 701; }};
}

test('screen aliases share the duplicate window across sockets', () => {
  const {handle, calls, advance} = fixture();
  handle({type:'vision_toggle', active:true});
  handle({type:'screen_vision_toggle', action:'start'});
  handle({type:'camera_toggle', action:'start'});
  advance();
  handle({type:'vision_toggle', action:'start'});
  assert.deepEqual(calls, ['screen:start', 'camera:start', 'screen:start']);
});

test('camera and screen preserve distinct defaults and honor explicit commands', () => {
  const {handle, calls} = fixture();
  handle({type:'camera_toggle'});
  handle({type:'vision_toggle'});
  handle({type:'camera_toggle', active:false});
  handle({type:'screen_vision_toggle', action:'open', active:false});
  assert.deepEqual(calls, ['camera:toggle', 'screen:stop', 'camera:stop', 'screen:start']);
});

test('microphone protection honors explicit mode before active and skips repeats', () => {
  const {handle, calls} = fixture();
  handle({type:'mic_mode_toggle', protected:true, active:false});
  handle({type:'mic_mode_toggle', action:'protected'});
  handle({type:'mic_mode_toggle', active:false});
  handle({type:'mic_mode_toggle'});
  assert.deepEqual(calls, [true, false, undefined]);
});

test('invalid commands cannot toggle capture and unrelated events pass through', () => {
  const {handle, calls} = fixture();
  for (const type of ['camera_toggle', 'vision_toggle', 'mic_mode_toggle']) {
    assert.equal(handle({type, action:'unknown'}), true);
    assert.equal(handle({type, active:'false'}), true);
  }
  assert.equal(handle({type:'state'}), false);
  assert.deepEqual(calls, []);
});
