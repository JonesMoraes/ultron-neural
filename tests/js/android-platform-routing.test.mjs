import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

test('independent Android entry uses only the packaged page and native bridge for local features', async () => {
  const entry = await readFile(new URL('../../frontend/src/android/entry.ts', import.meta.url), 'utf8');
  const page = await readFile(new URL('../../frontend/android.html', import.meta.url), 'utf8');
  assert.match(entry, /createNativeBridge/);
  assert.doesNotMatch(entry, /fetch\s*\(|new\s+WebSocket\s*\(|\/api\//);
  assert.doesNotMatch(page, /8765|8766|8767|localhost|127\.0\.0\.1/);
  assert.match(page, /\/src\/android\/entry\.ts/);
});
