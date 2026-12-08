import { createServer, request as httpRequest } from "node:http";
import { connect } from "node:net";
import { randomBytes, timingSafeEqual } from "node:crypto";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath, pathToFileURL } from "node:url";
import { join, dirname } from "node:path";

const execute = promisify(execFile);
const folder = dirname(fileURLToPath(import.meta.url));
const loopback = "127.0.0.1";
const managementPort = 13027;
const tunnelPort = 13028;
const sessionDays = Math.min(365, Math.max(1, Number(process.env.ULTRON_REMOTE_SESSION_DAYS || 30)));
const ttl = sessionDays * 24 * 60 * 60 * 1000;
const inviteTtl = 10 * 60 * 1000;
const cookieName = "__Host-ultron-remote";
const markerCookie = "ultron_remote";
const nativePorts = { events: 18765, live: 18766 };
const pairWindow = 10 * 60 * 1000;
const pairLimit = 5;
const routes = new Map();
function allow(methods, paths) {
  for (const path of paths.split(" ")) routes.set("/api/" + path, new Set(methods.split(" ")));
}
allow("GET", "status memory/recent mcp/presets mcp/image conatus diary agenda music/list music/state music/stream holographic/catalog telemetry/quota");
allow("GET POST", "config memory/facts holographic/family holographic/telemetry ui/state tasks");
allow("POST", "agenda/list agenda/reminder agenda/task app/desktop-shortcut app/installer chat config/geocode config/keys/activate config/keys/add config/keys/remove config/keys/test config/reasoning/test-key config/test-key diary/delete diary/note diary/open-folder doctor/run mcp/test music/action music/load-folder music/next music/open-folder music/pick-folder music/prev mute open-external-url telemetry/quota/project voice-preview");

const pairingPage = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vincular ULTRON</title><link rel="stylesheet" href="/remote/pair.css"><main><h1>Vincular ULTRON</h1><p id="pair-status" role="status">Cole o link completo gerado no computador. Se você acabou de confirmar o e-mail, o código do convite pode precisar ser informado novamente.</p><form id="pair-form" method="post" action="/remote/pair"><label for="pair-token">Link de convite ou código de acesso</label><input id="pair-token" name="token" type="password" autocomplete="off" maxlength="2048" required><button id="pair-button" type="submit">Vincular este navegador</button></form></main><script type="module" src="/remote/pair.js"></script></html>';
const pairingCss = ":root{font-family:system-ui;color-scheme:dark}body{margin:0;background:#101421;color:#edf1fc}main{max-width:34rem;margin:14vh auto;padding:24px}form{display:grid;gap:14px}input{box-sizing:border-box;width:100%;padding:12px;border:1px solid #52617d;border-radius:8px;background:#171d2d;color:inherit;font:inherit}button{padding:12px 18px;border:0;border-radius:10px;background:#a8b9ff;color:#111b3d;font:inherit;font-weight:650}";
function readPairingToken(value, expectedOrigin) {
  if (typeof value !== "string") return null;
  const candidate = value.trim();
  if (/^[A-Za-z0-9_-]{43}$/.test(candidate)) return candidate;
  try {
    const url = new URL(candidate);
    if (url.origin === expectedOrigin && url.pathname === "/remote/pair" && !url.search &&
        !url.username && !url.password && /^[A-Za-z0-9_-]{43}$/.test(url.hash.slice(1))) return url.hash.slice(1);
  } catch {}
  return null;
}
const pairingJs = [
  readPairingToken.toString(),
  'const status = document.getElementById("pair-status");',
  'const button = document.getElementById("pair-button");',
  'const input = document.getElementById("pair-token");',
  'function readHash() {',
  '  const token = readPairingToken(location.hash.slice(1), location.origin);',
  '  if (token) { input.value = token; status.textContent = "Convite recebido. Toque em Vincular este navegador."; }',
  '  if (location.hash) history.replaceState(null, "", "/remote/pair");',
  '}',
  'readHash();',
  'window.addEventListener("hashchange", readHash);',
  'document.getElementById("pair-form").onsubmit = async event => {',
  '    event.preventDefault();',
  '    const token = readPairingToken(input.value, location.origin);',
  '    if (!token) { status.textContent = "Cole o link completo ou o código do convite deste computador."; input.focus(); return; }',
  '    button.disabled = true;',
  '    try {',
  '      const reply = await fetch("/remote/pair", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({token})});',
  '      const result = await reply.json();',
  '      if (reply.ok && result.linked) { input.value = ""; location.replace("/"); return; }',
  '      status.textContent = "O link perdeu a validade ou já foi usado. Gere outro no computador.";',
  '    } catch { status.textContent = "Falha na conexão. Tente vincular novamente."; }',
  '    finally { button.disabled = false; }',
  '};',
].join("\n");

function headers(origin) {
  return {
    "Cache-Control": "no-store",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
    "Content-Security-Policy": "default-src 'self'; script-src 'self' https://challenges.cloudflare.com; frame-src 'self' https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; media-src 'self' blob: data:; connect-src 'self' https://challenges.cloudflare.com wss://" + new URL(origin).host + " https://api.github.com https://server.arcgisonline.com; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
  };
}

function respond(res, status, value, extras = {}) {
  const data = Buffer.isBuffer(value) || typeof value === "string" ? value : JSON.stringify(value);
  res.writeHead(status, {
    "Content-Type": typeof value === "string" ? "text/plain; charset=utf-8" : "application/json; charset=utf-8",
    ...extras,
  });
  res.end(data);
}

async function requestBody(req, limit) {
  let size = 0;
  const parts = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw Error("body limit");
    parts.push(chunk);
  }
  return Buffer.concat(parts);
}

function safeEqual(a, b) {
  return typeof a === "string" && typeof b === "string" &&
    Buffer.byteLength(a) === Buffer.byteLength(b) && timingSafeEqual(Buffer.from(a), Buffer.from(b));
}

function readRoute(req) {
  const raw = req.url || "";
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return null;
  const pathname = raw.split("?")[0];
  if (pathname.includes("%") || pathname.split("/").some(part => part === ".." || part === ".")) return null;
  return { pathname, query: raw.slice(pathname.length) };
}

function isPublicAsset(path) {
  return path === "/" || path === "/index.html" ||
    /^\/(assets|sounds|ultron-icons|jinx-icons)\/[A-Za-z0-9_.\/-]+$/.test(path) ||
    /^\/[A-Za-z0-9_.-]+\.(?:png|jpe?g|webp|gif|svg|ico|mp3|mp4|webm|woff2?|ttf|otf|css|js|mjs|json|webmanifest|txt|map)$/.test(path);
}

function cacheControl(path) {
  if (path.startsWith("/api/") || path.startsWith("/remote/") || path === "/" || path === "/index.html") return "no-store";
  if (/^\/assets\/.+-[A-Za-z0-9_-]{8,}\.(?:js|css|woff2?)$/.test(path)) return "public, max-age=31536000, immutable";
  if (/\.(?:png|jpe?g|webp|gif|svg|ico|mp3|mp4|webm|woff2?|ttf|otf)$/.test(path)) return "public, max-age=604800";
  return "public, max-age=3600";
}

export function createGateway({ origin, capture, now = Date.now, appPort = 13000, socketPorts = nativePorts }) {
  const appOrigin = "http://" + loopback + ":" + appPort;
  const localOrigins = new Set([appOrigin, "http://localhost:" + appPort]);
  const expectedHost = new URL(origin).host;
  const remoteHeaders = headers(origin);
  let session;
  let invite;
  let screenEnabled = false;
  let captureTask;
  let lastFrame;
  let lastFrameAt = 0;
  const activeSockets = new Set();
  const activeResponses = new Set();
  const pairAttempts = new Map();

  function clientIp(req) {
    const forwarded = req.headers["cf-connecting-ip"] ||
      (typeof req.headers["x-forwarded-for"] === "string" ? req.headers["x-forwarded-for"].split(",")[0] : "");
    return String(forwarded || req.socket.remoteAddress || "").trim();
  }
  function pairAllowed(req) {
    const key = clientIp(req);
    const t = now();
    let entry = pairAttempts.get(key);
    if (!entry || entry.reset <= t) {
      entry = { count: 0, reset: t + pairWindow };
      pairAttempts.set(key, entry);
    }
    entry.count += 1;
    if (pairAttempts.size > 500) {
      for (const [k, v] of pairAttempts) if (v.reset <= t) pairAttempts.delete(k);
    }
    return entry.count <= pairLimit;
  }

  function revoke() {
    invite = undefined;
    session = undefined;
    screenEnabled = false;
    lastFrame = undefined;
    lastFrameAt = 0;
    for (const socket of activeSockets) socket.destroy();
    for (const response of activeResponses) response.destroy();
  }

  function isLoopbackAddress(value) {
    return value === loopback || value === "::1" || value === "::ffff:127.0.0.1";
  }
  function trustedOrigin(req) {
    return isLoopbackAddress(req.socket.remoteAddress) && req.headers.host === expectedHost;
  }

  function authenticated(req) {
    if (!trustedOrigin(req) || !session || session.until <= now()) return false;
    const cookie = req.headers.cookie?.split(";").map(value => value.trim())
      .find(value => value.startsWith(cookieName + "="));
    return safeEqual(cookie?.slice(cookieName.length + 1), session.token);
  }

  function state() {
    return {
      origin,
      screenEnabled,
      sessionActive: !!session && session.until > now(),
      sessionUntil: session?.until,
      sessionDays,
      inviteActive: !!invite && invite.until > now(),
    };
  }

  function closeAtSessionExpiry(stream, expiresAt) {
    let timer;
    function schedule() {
      const remaining = expiresAt - now();
      if (remaining <= 0) { stream.destroy(); return; }
      timer = setTimeout(schedule, Math.min(remaining, 2_147_483_647));
      timer.unref();
    }
    stream.once("close", () => clearTimeout(timer));
    schedule();
  }

  async function localControl(req, res, path) {
    const cors = localOrigins.has(req.headers.origin)
      ? { "Access-Control-Allow-Origin": req.headers.origin, "Vary": "Origin" }
      : {};
    res.setHeader("Cache-Control", "no-store");
    if (req.headers.host !== loopback + ":" + managementPort ||
        (!cors["Access-Control-Allow-Origin"] && (req.headers.origin || req.headers["x-ultron-local"] !== "command"))) {
      respond(res, 403, { error: "Controle disponível no computador." });
      return;
    }
    if (req.method === "OPTIONS") {
      respond(res, 204, "", { ...cors, "Access-Control-Allow-Headers": "content-type", "Access-Control-Allow-Methods": "GET, POST" });
      return;
    }
    if (path === "/control/status" && req.method === "GET") {
      respond(res, 200, state(), cors);
      return;
    }
    if (req.method !== "POST" || !req.headers["content-type"]?.startsWith("application/json")) {
      respond(res, 405, { error: "Método indisponível." }, cors);
      return;
    }
    const data = JSON.parse(await requestBody(req, 2048));
    if (path === "/control/invite") {
      revoke();
      screenEnabled = data.screen === true;
      invite = { token: randomBytes(32).toString("base64url"), until: now() + inviteTtl };
      respond(res, 200, { ...state(), link: origin + "/remote/pair#" + invite.token, expiresIn: inviteTtl / 1000 }, cors);
      return;
    }
    if (path === "/control/screen") {
      screenEnabled = data.enabled === true;
      if (!screenEnabled) lastFrame = undefined;
    } else if (path === "/control/revoke") {
      revoke();
    } else {
      respond(res, 404, { error: "Controle indisponível." }, cors);
      return;
    }
    respond(res, 200, state(), cors);
  }

  async function proxy(req, res, route) {
    const isApi = route.pathname.startsWith("/api/");
    const requestSession = session;
    const limit = route.pathname === "/api/chat" ? 22 * 1024 * 1024 : 1024 * 1024;
    const payload = req.method === "POST" ? await requestBody(req, limit) : undefined;
    if (session !== requestSession || !authenticated(req)) {
      respond(res, 401, { error: "Sessão expirada." }, remoteHeaders);
      return;
    }
    activeResponses.add(res);
    closeAtSessionExpiry(res, requestSession.until);
    res.once("close", () => { activeResponses.delete(res); });
    const outgoing = { host: loopback + ":" + appPort };
    for (const header of ["accept", "content-type", "range"]) {
      if (typeof req.headers[header] === "string") outgoing[header] = req.headers[header];
    }
    if (payload) {
      outgoing.origin = appOrigin;
      outgoing["content-length"] = payload.length;
    }
    const upstream = httpRequest({
      hostname: loopback, port: appPort, method: req.method, path: route.pathname + route.query,
      headers: outgoing, timeout: 90_000,
    }, reply => {
      const forwarded = { ...remoteHeaders };
      for (const name of ["content-type", "content-length", "content-range", "accept-ranges", "content-encoding", "etag", "last-modified", "content-disposition"]) {
        if (reply.headers[name] !== undefined) forwarded[name] = reply.headers[name];
      }
      if (reply.headers.location) forwarded.location = String(reply.headers.location).replace(appOrigin, origin);
      forwarded["Cache-Control"] = cacheControl(route.pathname);
      res.writeHead(reply.statusCode || 502, forwarded);
      reply.on("error", () => res.destroy());
      reply.pipe(res);
    });
    upstream.on("timeout", () => upstream.destroy());
    upstream.on("error", () => {
      if (!res.headersSent) respond(res, 503, isApi ? { error: "O ULTRON precisa estar aberto no computador." } : "Abra o ULTRON no computador e tente novamente.", remoteHeaders);
      else res.destroy();
    });
    res.on("close", () => upstream.destroy());
    upstream.end(payload);
  }

  const server = createServer(async (req, res) => {
    try {
      const route = readRoute(req);
      if (!route) { respond(res, 400, "Endereço inválido."); return; }
      const { pathname } = route;
      if (pathname.startsWith("/control/")) {
        respond(res, 404, "Indisponível.", remoteHeaders);
        return;
      }
      if (!trustedOrigin(req)) { respond(res, 403, "Este aparelho não está autorizado.", remoteHeaders); return; }
      if (req.method === "POST" && req.headers.origin !== origin) {
        respond(res, 403, { error: "Origem inválida." }, remoteHeaders); return;
      }
      if (pathname === "/remote/pair" && req.method === "GET") {
        if (authenticated(req)) { respond(res, 302, "", { ...remoteHeaders, Location: "/" }); return; }
        respond(res, 200, pairingPage, { ...remoteHeaders, "Content-Type": "text/html; charset=utf-8" });
        return;
      }
      if (pathname === "/remote/pair.css" && req.method === "GET") {
        respond(res, 200, pairingCss, { ...remoteHeaders, "Content-Type": "text/css; charset=utf-8" });
        return;
      }
      if (pathname === "/remote/pair.js" && req.method === "GET") {
        respond(res, 200, pairingJs, { ...remoteHeaders, "Content-Type": "text/javascript; charset=utf-8" });
        return;
      }
      if (pathname === "/remote/pair" && req.method === "POST") {
        if (!pairAllowed(req)) {
          respond(res, 429, { error: "Muitas tentativas. Aguarde 10 minutos." }, remoteHeaders); return;
        }
        const form = req.headers["content-type"]?.startsWith("application/x-www-form-urlencoded");
        const body = await requestBody(req, 4096);
        const data = form ? { token: new URLSearchParams(body.toString()).get("token") } : JSON.parse(body);
        if (!invite || invite.until <= now() || !safeEqual(readPairingToken(data.token, origin), invite.token)) {
          respond(res, 403, { error: "Convite inválido." }, remoteHeaders); return;
        }
        invite = undefined;
        session = { token: randomBytes(32).toString("base64url"), until: now() + ttl };
        respond(res, form ? 303 : 200, form ? "" : { linked: true, sessionDays }, { ...remoteHeaders,
          ...(form && { Location: "/" }),
          "Set-Cookie": [
            cookieName + "=" + session.token + "; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=" + Math.floor(ttl / 1000),
            markerCookie + "=1; Path=/; Secure; SameSite=Strict; Max-Age=" + Math.floor(ttl / 1000),
          ],
        });
        return;
      }
      if (!authenticated(req)) {
        if (req.method === "GET" && pathname === "/") {
          respond(res, 302, "", { ...remoteHeaders, Location: "/remote/pair" });
        } else respond(res, 401, { error: "Vincule o navegador no computador." }, remoteHeaders);
        return;
      }
      if (pathname === "/remote/status" && req.method === "GET") {
        respond(res, 200, { screenEnabled, sessionUntil: session?.until, sessionDays }, remoteHeaders);
        return;
      }
      if (pathname === "/remote/logout" && req.method === "POST") {
        revoke();
        respond(res, 204, "", { ...remoteHeaders, "Set-Cookie": [
          cookieName + "=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0",
          markerCookie + "=; Path=/; Secure; SameSite=Strict; Max-Age=0",
        ] });
        return;
      }
      if (pathname === "/remote/screen.jpg" && req.method === "GET") {
        if (!screenEnabled) { respond(res, 403, { error: "Visualização desativada no computador." }, remoteHeaders); return; }
        const authorizedSession = session;
        if (!lastFrame || now() - lastFrameAt >= 900) {
          captureTask ??= capture().finally(() => { captureTask = undefined; });
          const frame = await captureTask;
          if (!screenEnabled || session !== authorizedSession || !authenticated(req)) {
            respond(res, 403, { error: "Visualização revogada." }, remoteHeaders); return;
          }
          lastFrame = frame;
          lastFrameAt = now();
        }
        respond(res, 200, lastFrame, { ...remoteHeaders, "Content-Type": "image/jpeg" });
        return;
      }
      if (pathname === "/api/app/client-closed" && req.method === "POST") {
        respond(res, 204, "", remoteHeaders);
        return;
      }
      if ((isPublicAsset(pathname) && ["GET", "HEAD"].includes(req.method)) || routes.get(pathname)?.has(req.method)) {
        await proxy(req, res, route);
        return;
      }
      respond(res, 404, { error: "Recurso indisponível." }, remoteHeaders);
    } catch {
      if (!res.headersSent) respond(res, 503, { error: "O ULTRON não concluiu a solicitação." }, remoteHeaders);
      else res.destroy();
    }
  });

  server.on("upgrade", (req, client, head) => {
    const route = readRoute(req);
    const kind = route?.pathname === "/remote/ws/events" ? "events"
      : route?.pathname === "/remote/ws/live" ? "live" : null;
    const key = req.headers["sec-websocket-key"];
    if (!kind || req.method !== "GET" || req.headers.origin !== origin || !authenticated(req) ||
        req.headers.upgrade?.toLowerCase() !== "websocket" || req.headers["sec-websocket-version"] !== "13" ||
        !/^[A-Za-z0-9+/]{22}==$/.test(key ?? "") || activeSockets.size >= 12) {
      client.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n"); return;
    }
    const persona = new URLSearchParams(route.query).get("persona") === "jinx" ? "jinx" : "elo";
    const upstream = connect(socketPorts[kind], loopback);
    activeSockets.add(client);
    closeAtSessionExpiry(client, session.until);
    client.once("close", () => { activeSockets.delete(client); upstream.destroy(); });
    client.on("error", () => upstream.destroy());
    upstream.on("error", () => client.destroy());
    upstream.once("close", () => client.destroy());
    upstream.once("connect", () => {
      upstream.write([
        "GET /?persona=" + persona + " HTTP/1.1", "Host: 127.0.0.1:" + socketPorts[kind],
        "Origin: " + appOrigin, "Connection: Upgrade", "Upgrade: websocket",
        "Sec-WebSocket-Key: " + key, "Sec-WebSocket-Version: 13", "", "",
      ].join("\r\n"));
      if (head.length) upstream.write(head);
      client.pipe(upstream).pipe(client);
    });
  });

  const controlServer = createServer(async (req, res) => {
    try {
      const route = readRoute(req);
      if (!route || !route.pathname.startsWith("/control/")) {
        respond(res, 404, "Indisponível.");
        return;
      }
      await localControl(req, res, route.pathname);
    } catch {
      if (!res.headersSent) respond(res, 400, { error: "Controle inválido." });
      else res.destroy();
    }
  });
  server.on("close", revoke);
  controlServer.on("close", revoke);
  return { server, controlServer };
}

function allowedOrigin(value) {
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" || url.port || url.username || url.password ||
        url.pathname !== "/" || url.search || url.hash) return false;
    const host = url.hostname.toLowerCase();
    if (host.endsWith(".ts.net") || host.endsWith(".trycloudflare.com")) return true;
    const extra = String(process.env.ULTRON_REMOTE_ALLOWED_HOSTS || "")
      .split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
    return extra.includes(host);
  } catch {
    return false;
  }
}

async function start() {
  const origin = process.env.ULTRON_REMOTE_ORIGIN;
  if (!allowedOrigin(origin)) {
    throw Error("Endereço do túnel protegido indisponível.");
  }
  const python = process.env.ULTRON_REMOTE_PYTHON || join(process.env.LOCALAPPDATA, "Programs", "Python", "Python312", "python.exe");
  const capture = async () => {
    const { stdout } = await execute(python, [join(folder, "capture-ultron-screen.py")], {
      encoding: "buffer", windowsHide: true, timeout: 3000, maxBuffer: 1024 * 1024,
    });
    if (stdout[0] !== 0xff || stdout[1] !== 0xd8) throw Error("Captura indisponível.");
    return stdout;
  };
  const appPort = Number(process.env.ULTRON_REMOTE_HTTP_PORT || 13000);
  const socketPorts = {
    events: Number(process.env.ULTRON_REMOTE_EVENTS_PORT || nativePorts.events),
    live: Number(process.env.ULTRON_REMOTE_LIVE_PORT || nativePorts.live),
  };
  const { server, controlServer } = createGateway({ origin, capture, appPort, socketPorts });
  server.on("error", () => process.exit(1));
  controlServer.on("error", () => process.exit(1));
  server.listen(tunnelPort, loopback, () => controlServer.listen(managementPort, loopback));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  start().catch(error => { process.stderr.write(error.message + "\n"); process.exitCode = 1; });
}
