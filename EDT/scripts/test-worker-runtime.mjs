// Runs the real _worker.js inside workerd (Miniflare). Only the upstream TCP servers are local fakes.
// Requires: npm i --no-save miniflare@4.20260730.0
import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";
import { readFileSync } from "node:fs";
import { Log, LogLevel, Miniflare } from "miniflare";

const uuid = "11111111-2222-4333-8444-555555555555";
const uuidBytes = Buffer.from(uuid.replace(/-/g, ""), "hex");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const until = async (fn, what, ms = 4000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(10)) if (fn()) return;
  assert.fail("timed out waiting for " + what);
};

let mf, kv;
before(async () => {
  mf = new Miniflare({
    log: new Log(LogLevel.NONE), modules: true, compatibilityDate: "2025-11-04",
    script: readFileSync(new URL("../../_worker.js", import.meta.url), "utf8"),
    bindings: { UUID: uuid }, kvNamespaces: ["KV"],
  });
  kv = await mf.getKVNamespace("KV");
});
after(async () => { await mf.dispose(); });

// Upstream fake: replies "<name>:<data>" to every chunk.
async function upstream(name, { delay = 0, gate = null } = {}) {
  const received = [];
  const sockets = new Set();
  const server = net.createServer(socket => {
    sockets.add(socket);
    socket.on("error", () => {}).on("close", () => sockets.delete(socket));
    socket.on("data", async data => {
      if (gate) await gate;
      received.push(data);
      if (delay) await sleep(delay);
      socket.write(`${name}:${data}`);
    });
  });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  return {
    port: server.address().port,
    text: () => Buffer.concat(received).toString(),
    get connections() { return sockets.size; },
    close: () => { for (const s of sockets) s.destroy(); server.close(); },
  };
}

async function openWs() {
  const res = await mf.dispatchFetch("http://worker.test/members/=", { headers: { Upgrade: "websocket" } });
  assert.equal(res.status, 101, "WebSocket upgrade must succeed");
  const ws = res.webSocket; ws.accept();
  const client = { ws, messages: [], closeCode: null, errors: 0 };
  ws.addEventListener("message", e => client.messages.push(Buffer.from(e.data)));
  ws.addEventListener("close", e => { client.closeCode = e.code; });
  ws.addEventListener("error", () => { client.errors++; });
  client.all = () => Buffer.concat(client.messages);
  return client;
}

const vless = (port, cmd = 1) => Buffer.concat([Buffer.from([0]), uuidBytes, Buffer.from([0, cmd, port >> 8, port & 255, 1, 127, 0, 0, 1])]);


async function adminAuthHeaders() {
  const userAgent = "Prophet original-core runtime test";
  const login = await mf.dispatchFetch("https://worker.test/login", {
    method: "POST",
    headers: { "user-agent": userAgent, "content-type": "application/x-www-form-urlencoded" },
    body: "password=" + encodeURIComponent(uuid),
  });
  assert.equal(login.status, 200, "admin login must succeed over HTTPS");
  const cookie = (login.headers.get("set-cookie") || "").split(";")[0];
  assert.match(cookie, /^auth=.+/, "login must issue the auth cookie");
  return { "user-agent": userAgent, cookie };
}

test("authenticated Connection and DNS APIs persist settings and rotate the public DoH path", async () => {
  const headers = await adminAuthHeaders();
  const connectionUrl = "https://worker.test/admin/connection-config";
  let response = await mf.dispatchFetch(connectionUrl, { headers });
  assert.equal(response.status, 200);
  let data = await response.json();
  assert.equal(data.tcpConcurrentDials, 2);
  assert.equal(data.proxyConcurrentDials, 1);
  assert.equal(data.preloadRaceDial, false);
  assert.equal(data.override, false);

  response = await mf.dispatchFetch(connectionUrl, {
    method: "POST",
    headers: { ...headers, "content-type": "application/json" },
    body: JSON.stringify({ tcpConcurrentDials: 3, proxyConcurrentDials: 2, preloadRaceDial: true }),
  });
  assert.equal(response.status, 200);
  data = await response.json();
  assert.equal(data.success, true);
  assert.equal(data.tcpConcurrentDials, 3);
  assert.equal(data.proxyConcurrentDials, 2);
  assert.equal(data.preloadRaceDial, true);

  response = await mf.dispatchFetch(connectionUrl, {
    method: "POST",
    headers: { ...headers, "content-type": "application/json" },
    body: JSON.stringify({ tcpConcurrentDials: 9, proxyConcurrentDials: 1, preloadRaceDial: false }),
  });
  assert.equal(response.status, 400, "out-of-range dial counts must be rejected");

  response = await mf.dispatchFetch(connectionUrl, {
    method: "POST",
    headers: { ...headers, "content-type": "application/json" },
    body: JSON.stringify({ reset: true }),
  });
  assert.equal(response.status, 200);
  data = await response.json();
  assert.equal(data.override, false);
  assert.equal(data.tcpConcurrentDials, 2);

  const dnsUrl = "https://worker.test/admin/dns-config";
  response = await mf.dispatchFetch(dnsUrl, { headers });
  assert.equal(response.status, 200);
  data = await response.json();
  assert.match(data.publicDohPath, /^[a-f0-9]{48}$/);
  const firstPath = data.publicDohPath;

  response = await mf.dispatchFetch(dnsUrl, {
    method: "POST",
    headers: { ...headers, "content-type": "application/json" },
    body: JSON.stringify({
      forwarding: "1.1.1.1:53",
      doh: "https://dns.google/dns-query",
      dohUpstream: "https://cloudflare-dns.com/dns-query",
    }),
  });
  assert.equal(response.status, 200);
  data = await response.json();
  assert.equal(data.forwarding, "1.1.1.1:53");
  assert.equal(data.doh, "https://dns.google/dns-query");

  response = await mf.dispatchFetch("https://worker.test/" + firstPath, { method: "OPTIONS" });
  assert.equal(response.status, 204, "random public DoH path must be active");

  response = await mf.dispatchFetch(dnsUrl, {
    method: "POST",
    headers: { ...headers, "content-type": "application/json" },
    body: JSON.stringify({ rotatePublicPath: true }),
  });
  assert.equal(response.status, 200);
  data = await response.json();
  assert.match(data.publicDohPath, /^[a-f0-9]{48}$/);
  assert.notEqual(data.publicDohPath, firstPath);
});

test("WebSocket upgrade returns 101 with and without runtime connection config in KV", async () => {
  (await openWs()).ws.close();
  await kv.put("runtime:connection-config", JSON.stringify({ tcpConcurrentDials: 3, proxyConcurrentDials: 2, preloadRaceDial: true }));
  (await openWs()).ws.close();
  await kv.delete("runtime:connection-config");
});

test("ordinary VLESS TCP reaches upstream and the reply returns with the VLESS response header", async () => {
  const up = await upstream("A"), c = await openWs();
  c.ws.send(Buffer.concat([vless(up.port), Buffer.from("ping")]));
  await until(() => c.all().length >= 8, "reply");
  assert.equal(up.text(), "ping");
  assert.equal(c.all().toString("latin1", 2), "A:ping");
  assert.deepEqual([...c.all().subarray(0, 2)], [0, 0]);
  c.ws.send(Buffer.from("more"));
  await until(() => c.all().toString().endsWith("A:more"), "second chunk");
  c.ws.close(); up.close();
});

test("ordinary VLESS keeps working with a custom KV connection config", async () => {
  await kv.put("runtime:connection-config", JSON.stringify({ tcpConcurrentDials: 1, proxyConcurrentDials: 1, preloadRaceDial: false }));
  const up = await upstream("K"), c = await openWs();
  c.ws.send(Buffer.concat([vless(up.port), Buffer.from("cfg")]));
  await until(() => up.text() === "cfg", "upstream data");
  c.ws.close(); up.close(); await kv.delete("runtime:connection-config");
});

test("a VLESS header split over two frames is rejected cleanly (documented limit), and the Worker keeps serving", async () => {
  const up = await upstream("S"), c = await openWs(), h = Buffer.concat([vless(up.port), Buffer.from("hi")]);
  c.ws.send(h.subarray(0, 10)); c.ws.send(h.subarray(10));
  await until(() => c.closeCode !== null, "close of the malformed first message");
  assert.equal(up.text(), "");
  const ok = await openWs(); ok.ws.send(Buffer.concat([vless(up.port), Buffer.from("ok")]));
  await until(() => up.text() === "ok", "healthy connection afterwards");
  ok.ws.close(); up.close();
});

test("invalid UUID and refused upstream close only that connection", async () => {
  const bad = await openWs(); bad.ws.send(Buffer.concat([Buffer.from([0]), Buffer.alloc(16, 7), Buffer.from([0, 1, 0, 80, 1, 127, 0, 0, 1])]));
  await until(() => bad.closeCode !== null, "close on bad uuid");
  const refused = await openWs(); refused.ws.send(Buffer.concat([vless(1), Buffer.from("x")]));
  await until(() => refused.closeCode !== null, "close on refused upstream", 15000);
});

// ---- gRPC (same handler family, same upload-queue config plumbing) ----
const grpcMessage = payload => {
  const inner = Buffer.concat([Buffer.from([0x0a, payload.length]), payload]);
  return Buffer.concat([Buffer.from([0, 0, 0, inner.length >> 8, inner.length & 255]), inner]);
};
async function grpc(chunks) {
  let ctl; const body = new ReadableStream({ start(c) { ctl = c; } });
  const pending = mf.dispatchFetch("http://worker.test/members/=", { method: "POST", headers: { "content-type": "application/grpc" }, body, duplex: "half" });
  for (const chunk of chunks) ctl.enqueue(chunk);
  const res = await pending;
  return { res, close: () => { try { ctl.close(); } catch {} } };
}

test("gRPC: ordinary VLESS TCP reaches upstream (regression for the config scope bug)", async () => {
  const up = await upstream("G"), g = await grpc([grpcMessage(Buffer.concat([vless(up.port), Buffer.from("rpc")]))]);
  assert.equal(g.res.status, 200);
  await until(() => up.text() === "rpc", "gRPC upstream data");
  g.close(); up.close();
});

