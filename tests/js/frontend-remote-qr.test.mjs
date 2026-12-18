import assert from 'node:assert/strict';
import test from 'node:test';
import { inviteQrDataURL } from '../../frontend/src/ultron-remote-qr.js';

const token = 'A'.repeat(43);
const invite = 'https://ultron-example.trycloudflare.com/remote/pair#' + token;

test('generates a local image for a valid private invite', () => {
  const url = inviteQrDataURL(invite);
  assert.match(url, /^data:image\/gif;base64,/);
  assert.equal(Buffer.from(url.split(',')[1], 'base64').subarray(0, 6).toString(), 'GIF87a');
});

test('generates a local image for a Tailscale Funnel invite', () => {
  const url = inviteQrDataURL('https://ultron.example-tailnet.ts.net/remote/pair#' + token);
  assert.match(url, /^data:image\/gif;base64,/);
  assert.equal(Buffer.from(url.split(',')[1], 'base64').subarray(0, 6).toString(), 'GIF87a');
});

test('rejects links outside the existing private pairing flow', () => {
  for (const url of [
    invite.replace('https:', 'http:'),
    invite.replace('ultron-example.trycloudflare.com', 'example.com'),
    invite.replace('ultron-example.trycloudflare.com', 'ultron.ts.net.example.com'),
    invite.replace('ultron-example.trycloudflare.com', 'ts.net'),
    invite.replace('/remote/pair', '/other'),
    invite.replace(token, 'invalid'),
  ]) {
    assert.throws(() => inviteQrDataURL(url));
  }
});
