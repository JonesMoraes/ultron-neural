import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

test('Gemini key stays in encrypted Android storage and is never returned to JavaScript', async () => {
  const store = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/security/ApiKeyStore.kt', import.meta.url), 'utf8');
  const bridge = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/WebAppBridge.kt', import.meta.url), 'utf8');
  const activity = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/MainActivity.kt', import.meta.url), 'utf8');

  assert.match(store, /EncryptedSharedPreferences/);
  assert.match(store, /MasterKey\.Builder/);
  assert.match(store, /fun\s+save\(/);
  assert.match(store, /fun\s+delete\(/);
  assert.doesNotMatch(bridge, /apiKeyStore\.(?:read|get)\(/);
  assert.match(bridge, /keyConfigured/);
  assert.match(activity, /PasswordTransformationMethod/);
  assert.match(activity, /Não foi possível salvar a chave/);
});
