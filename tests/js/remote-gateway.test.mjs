import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { createServer, request } from 'node:http';
import { setTimeout as pause } from 'node:timers/promises';
import test from 'node:test';
import { createGateway } from '../../tools/remote-access/ultron-remote.mjs';

test('paired remote sessions keep both WebSockets alive until access is revoked', { timeout: 10000 }, async () => {
  const origin = 'https://ultron.example-tailnet.ts.net';
  const sockets = new Set();
  const paths = [];
  const app = createServer((req, res) => {
    res.setHeader('Content-Type', 'application/json');
    res.end(JSON.stringify({ ok: true }));
  });
  const upstream = createServer();
  upstream.on('upgrade', (req, socket) => {
    sockets.add(socket);
    socket.on('error', () => {});
    socket.on('end', () => socket.destroy());
    paths.push(req.url);
    const accept = createHash('sha1').update(req.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64');
    socket.write('HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: ' + accept + '\r\n\r\n');
    socket.on('data', () => socket.write(Buffer.from([0x81, 0x00])));
  });

  async function listen(server) {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    return server.address().port;
  }
  function call(port, path, headers, body) {
    return new Promise((resolve, reject) => {
      const req = request({ host: '127.0.0.1', port, path, method: body ? 'POST' : 'GET',
        headers: { Connection: 'close', ...headers, ...(body && { 'Content-Type': typeof body === 'string' ? 'application/x-www-form-urlencoded' : 'application/json' }) } }, res => {
        const chunks = [];
        res.on('data', chunk => chunks.push(chunk));
        res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString() }));
      });
      req.on('error', reject);
      req.end(body && (typeof body === 'string' ? body : JSON.stringify(body)));
    });
  }
  let gateway;
  try {
    const appPort = await listen(app);
    const socketPort = await listen(upstream);
    gateway = createGateway({ origin, appPort, socketPorts: { events: socketPort, live: socketPort },
      capture: async () => { throw Error('Screen capture must remain disabled'); } });
    const remotePort = await listen(gateway.server);
    const controlPort = await listen(gateway.controlServer);
    const localHeaders = { Host: '127.0.0.1:13027', Origin: 'http://127.0.0.1:' + appPort };
    const remoteHeaders = { Host: new URL(origin).host, Origin: origin };
    assert.equal((await call(remotePort, '/api/status', remoteHeaders)).status, 401);
    const invite = await call(controlPort, '/control/invite', localHeaders, { screen: false });
    assert.equal(invite.status, 200);
    const token = new URL(JSON.parse(invite.body).link).hash.slice(1);
    const pair = await call(remotePort, '/remote/pair', remoteHeaders, { token });
    assert.equal(pair.status, 200);
    remoteHeaders.Cookie = pair.headers['set-cookie'].map(cookie => cookie.split(';')[0]).join('; ');
    assert.equal((await call(remotePort, '/remote/pair', remoteHeaders, { token })).status, 403);
    assert.equal((await call(remotePort, '/api/status', remoteHeaders)).status, 200);
    assert.equal((await call(remotePort, '/remote/screen.jpg', remoteHeaders)).status, 403);
    for (const kind of ['events', 'live']) {
      const client = await new Promise((resolve, reject) => {
        const req = request({ host: '127.0.0.1', port: remotePort, path: '/remote/ws/' + kind + '?persona=jinx',
          headers: { ...remoteHeaders, Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13', 'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==' } });
        req.on('upgrade', (res, socket) => {
          sockets.add(socket);
          socket.on('end', () => socket.destroy());
          resolve(socket);
        });
        req.on('response', res => { res.resume(); reject(Error('WebSocket status ' + res.statusCode)); });
        req.on('error', reject);
        req.end();
      });
      await pause(25);
      assert.equal(client.destroyed, false, kind + ' disconnected before session expiry');
      const reply = once(client, 'data');
      client.write(Buffer.from([0x81, 0x80, 0, 0, 0, 0]));
      assert.deepEqual((await reply)[0], Buffer.from([0x81, 0x00]));
    }
    assert.deepEqual(paths, ['/?persona=jinx', '/?persona=jinx']);
    assert.equal((await call(controlPort, '/control/revoke', localHeaders, {})).status, 200);
    assert.equal((await call(remotePort, '/api/status', remoteHeaders)).status, 401);
    await pause(25);
    assert.ok([...sockets].every(socket => socket.destroyed));
    const freshInvite = await call(controlPort, '/control/invite', localHeaders, { screen: false });
    const link = JSON.parse(freshInvite.body).link;
    const formPair = await call(remotePort, '/remote/pair', remoteHeaders, new URLSearchParams({ token: link }).toString());
    assert.equal(formPair.status, 303, 'HTML form must work without JavaScript');
    assert.equal(formPair.headers.location, '/');
    remoteHeaders.Cookie = formPair.headers['set-cookie'].map(cookie => cookie.split(';')[0]).join('; ');
    const reconnect = await call(remotePort, '/remote/pair', remoteHeaders);
    assert.equal(reconnect.status, 302);
    assert.equal(reconnect.headers.location, '/');
  } finally {
    for (const socket of sockets) socket.destroy();
    for (const server of [gateway?.server, gateway?.controlServer, upstream, app]) {
      server?.closeAllConnections?.();
      server?.close();
    }
  }
});
