import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import test from 'node:test';
import vm from 'node:vm';

const ts = createRequire(new URL('../../frontend/package.json', import.meta.url))('typescript');
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
function section(start, end) {
  const index = source.indexOf(start);
  assert.ok(index >= 0 && source.indexOf(end, index) > index);
  return source.slice(index, source.indexOf(end, index));
}
const boot = ts.transpileModule([
  section('const startupConfig =', 'async function activatePersona'),
  section('async function refreshStatus()', 'async function toggleMuted'),
  section('let startupVoiceCancelled =', 'void startDesktopVoice();'),
  'startDesktopVoice();',
].join('\n'), {compilerOptions:{target:ts.ScriptTarget.ES2020}}).outputText;

async function launch(opts = {}) {
  const calls = [];
  const window = {};
  window.top = opts.frame ? {} : window;
  window.opener = opts.opener;
  const noop = () => {};
  const ctx = vm.createContext({
    window, location: {hostname:'127.0.0.1', protocol:'http:', hash:'#voice', ...opts.location},
    fetch: async path => {
      calls.push(path);
      if (path === opts.fail) throw Error('offline');
      return {ok:true, json:async () => path === '/api/config'
        ? {has_api_key:opts.key ?? true} : {muted:opts.muted ?? false}};
    },
    refreshExternalKeySummaries:noop, configurePersonaNames:noop, applyActionEffectsConfig:noop,
    applyPerformanceConfig:noop, showPersona:noop, syncGraphicsProfileToUiState:noop,
    activePersona:'jinx', isClientUnloading:false, liveConnectSeq:0, isMutedGlobally:false,
    setMuted(value) { ctx.isMutedGlobally = value; },
    startLiveConversation() { calls.push('live'); },
  });
  const ready = vm.runInContext(boot, ctx);
  if (opts.cancel) vm.runInContext(opts.cancel, ctx);
  await ready;
  return calls;
}

test('desktop starts Live once after config and microphone status are ready', async () => {
  assert.deepEqual(await launch(), ['/api/config','/api/status','live']);
});

test('ordinary tabs, embedded pages and remote sessions do not start voice', async () => {
  for (const opts of [{location:{hash:''}}, {location:{hostname:'remote.example',protocol:'https:'}},
    {frame:true}, {opener:{}}]) assert.ok(!(await launch(opts)).includes('live'));
});

test('no automatic capture without key, while muted, on failure or after user interaction', async () => {
  for (const opts of [{key:false}, {muted:true}, {fail:'/api/status'}, {fail:'/api/config'},
    {cancel:'isClientUnloading = true'}, {cancel:'liveConnectSeq++'}, {cancel:'startupVoiceCancelled = true'}])
    assert.ok(!(await launch(opts)).includes('live'));
});
