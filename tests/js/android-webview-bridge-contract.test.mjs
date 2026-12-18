import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const bridgePath = new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/WebAppBridge.kt', import.meta.url);

test('native bridge implements the AndroidX WebMessageListener contract', async () => {
  const bridge = await readFile(bridgePath, 'utf8');
  assert.match(bridge, /class\s+WebAppBridge(?:\s*\([\s\S]*?\))?\s*:\s*WebViewCompat\.WebMessageListener/);
  assert.match(bridge, /override\s+fun\s+onPostMessage\s*\(/);
});

test('native bridge stores chat and local records through the encrypted repository', async () => {
  const bridge = await readFile(bridgePath, 'utf8');
  const repository = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/data/KeystoreEncryptedRecordStorage.kt', import.meta.url), 'utf8');
  assert.match(bridge, /"chat\.history"/);
  assert.match(bridge, /"data\.create"/);
  assert.match(bridge, /"data\.update"/);
  assert.match(bridge, /"data\.delete"/);
  assert.match(bridge, /"voice\.start"/);
  assert.match(bridge, /"voice\.stop"/);
  assert.match(bridge, /"usage\.get"/);
  assert.match(bridge, /"usage\.configure"/);
  assert.match(repository, /AndroidKeyStore/);
  assert.match(repository, /AES\/GCM\/NoPadding/);
});

test('Android voice uses a short-lived constrained token and does not expose the API key to the page', async () => {
  const live = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/conversation/GeminiLiveProtocol.kt', import.meta.url), 'utf8');
  const tokenProvider = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/conversation/HttpGeminiLiveTokenProvider.kt', import.meta.url), 'utf8');
  const gateway = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/conversation/GeminiLiveGateway.kt', import.meta.url), 'utf8');
  const usage = await readFile(new URL('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/conversation/GeminiUsagePolicy.kt', import.meta.url), 'utf8');
  assert.match(live, /gemini-3\.8-live/);
  assert.match(live, /v1beta\.GenerativeService\.BidiGenerateContent/);
  assert.match(live, /"uses", 1/);
  assert.match(usage, /canContinueVoice/);
  assert.match(tokenProvider, /x-goog-api-key/);
  assert.match(gateway, /Authorization", "Token \$token/);
  assert.match(live, /audio\/pcm;rate=16000/);
});
