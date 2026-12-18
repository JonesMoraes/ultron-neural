import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8');

test('Android bundles the production frontend and opens the trusted local origin', async () => {
  const [gradle, activity, manifest, mobileHtml, vite] = await Promise.all([
    read('../../android/app/build.gradle.kts'),
    read('../../android/app/src/main/kotlin/br/com/jonesmoraes/ultron/MainActivity.kt'),
    read('../../android/app/src/main/AndroidManifest.xml'),
    read('../../frontend/android.html'),
    read('../../frontend/vite.config.ts'),
  ]);

  assert.match(gradle, /bundleFrontend/);
  assert.match(gradle, /frontend[\\/]dist/);
  assert.match(activity, /WebViewAssetLoader/);
  assert.match(activity, /const val LOCAL_APP_ORIGIN = "https:\/\/appassets\.androidplatform\.net"/);
  assert.match(activity, /const val LOCAL_APP_URL = "\$LOCAL_APP_ORIGIN\/android\.html"/);
  assert.match(activity, /ultronBridge/);
  assert.match(mobileHtml, /id="android-chat"/);
  assert.match(vite, /android\.html/);
  assert.match(manifest, /android:usesCleartextTraffic="false"/);
  assert.match(manifest, /android:allowBackup="false"/);
});
