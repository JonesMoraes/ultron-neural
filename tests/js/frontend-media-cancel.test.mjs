import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const ts = require('typescript');
const source = readFileSync(new URL('../../frontend/src/main.ts', import.meta.url), 'utf8');
const capture = source.slice(source.indexOf('let visionStream:'), source.indexOf('(window as unknown as', source.indexOf('function toggleCameraMode(')));
const code = ts.transpile(capture, { target: ts.ScriptTarget.ES2020 });

for (const mode of ['Camera', 'Vision']) {
  test(mode + ' stops a stream granted after cancellation', async () => {
    let grant;
    let stopped = 0;
    const pending = () => new Promise(resolve => { grant = resolve; });
    const sandbox = {
      navigator: { mediaDevices: { getUserMedia: pending, getDisplayMedia: pending } },
      document: { getElementById: () => null },
      window: {}, liveWs: null, visionButtonEl: null, visionIndicatorEl: null,
      cameraButtonEl: null, cameraPipVideoEl: null, cameraPipContainerEl: null,
    };
    runInNewContext(code, sandbox);
    const initial = sandbox['start' + mode + 'Mode']();
    sandbox['toggle' + mode + 'Mode']();
    grant({ getTracks: () => [{ stop: () => stopped++ }] });
    await initial;
    assert.equal(stopped, 1);
  });
}
