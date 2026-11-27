import assert from 'node:assert/strict';
import test from 'node:test';
import {setupHud} from './hud-test-utils.mjs';

const VALID_DATA_URI =
  'data:image/jpeg;base64,' + Buffer.from('fake-jpeg-bytes').toString('base64');

test('image HUD prefers validated image_data_url over flaky external image_url', t => {
  const {w, hud} = setupHud(
    t,
    'function showHolographicImage(',
    'function showHolographicNews(',
    'hudMediaContainer',
    'interface ImageHudData{query?:string;image_url?:string;image_data_url?:string;thumbnail?:string;title?:string;source?:string;caption?:string;url?:string;}',
  );

  w.showHolographicImage({
    query: 'planeta Terra',
    title: 'Terra vista do espaço',
    source: 'NASA',
    image_data_url: VALID_DATA_URI,
    image_url: 'https://blocked-hotlink.example/earth.jpg',
    thumbnail: 'https://blocked-hotlink.example/thumb.jpg',
    caption: 'Planeta Terra',
  });

  const img = hud.querySelector('.hud-image-element');
  assert.ok(img, 'image element should be rendered inside HUD');
  assert.equal(img.src, VALID_DATA_URI);
  img.dispatchEvent(new w.Event('error'));
  assert.equal(img.src, 'https://blocked-hotlink.example/earth.jpg');
});
