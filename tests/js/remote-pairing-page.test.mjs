import assert from 'node:assert/strict';
import { once } from 'node:events';
import { request } from 'node:http';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
import { createGateway } from '../../tools/remote-access/ultron-remote.mjs';

const require = createRequire(new URL('../../frontend/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const origin = 'https://ultron-example.trycloudflare.com';
const token = 'A'.repeat(43);

test('pairing remains usable after authentication strips the invite fragment', async () => {
  const { server } = createGateway({ origin, capture: async () => { throw Error('unused'); } });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  async function get(path) {
    return new Promise((resolve, reject) => {
      request({ host: '127.0.0.1', port: server.address().port, path, headers: { Host: new URL(origin).host, Connection: 'close' } }, res => {
        let body = '';
        res.on('data', chunk => { body += chunk; });
        res.on('end', () => resolve(body));
      }).on('error', reject).end();
    });
  }
  let dom;
  try {
    dom = new JSDOM(await get('/remote/pair'), { url: origin + '/remote/pair' });
    const form = dom.window.document.getElementById('pair-form');
    assert.ok(form, 'Missing fragment must show a usable pairing form');
    const input = dom.window.document.getElementById('pair-token');
    const button = dom.window.document.getElementById('pair-button');
    assert.equal(button.hidden, false);
    const calls = [];
    const navigation = [];
    let online = false;
    const location = { origin, hash: '', replace: value => navigation.push(value) };
    vm.runInNewContext(await get('/remote/pair.js'), {
      document: dom.window.document, window: dom.window, location, URL,
      history: { replaceState() { location.hash = ''; } },
      fetch: async (url, options) => {
        calls.push({ url, options });
        if (!online) throw Error('offline');
        return { ok: true, json: async () => ({ linked: true }) };
      },
    });
    input.value = origin + '/remote/pair#' + token;
    await form.onsubmit({ preventDefault() {} });
    assert.equal(button.disabled, false, 'Network errors must allow retrying');
    online = true;
    await form.onsubmit({ preventDefault() {} });
    assert.equal(JSON.parse(calls[1].options.body).token, token);
    assert.deepEqual(navigation, ['/']);
    input.value = 'https://other.trycloudflare.com/remote/pair#' + token;
    await form.onsubmit({ preventDefault() {} });
    assert.equal(calls.length, 2, 'Invites for another computer must not be submitted');
  } finally { dom?.window.close(); server.closeAllConnections(); server.close(); }
});
