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
const muxHeader = Buffer.concat([Buffer.from([0]), uuidBytes, Buffer.from([0, 3])]);
const muxNew = (id, port, payload = "", network = 1) => {
  const meta = Buffer.from([id >> 8, id & 255, 1, payload ? 1 : 0, network, port >> 8, port & 255, 1, 127, 0, 0, 1]);
  const body = payload ? Buffer.concat([Buffer.from([payload.length >> 8, payload.length & 255]), Buffer.from(payload)]) : Buffer.alloc(0);
  return Buffer.concat([Buffer.from([0, meta.length]), meta, body]);
};
const muxData = (id, payload) => Buffer.concat([Buffer.from([0, 4, id >> 8, id & 255, 2, 1, payload.length >> 8, payload.length]), Buffer.from(payload)]);
const muxEnd = id => Buffer.from([0, 4, id >> 8, id & 255, 3, 0]);
// Parse server->client Mux frames (after the 2-byte VLESS response header).
function muxFrames(buf) {
  const frames = []; let o = 2;
  while (o + 2 <= buf.length) {
    const ml = buf.readUInt16BE(o), m = buf.subarray(o + 2, o + 2 + ml); o += 2 + ml;
    let data = Buffer.alloc(0);
    if (m[3] & 1) { const l = buf.readUInt16BE(o); data = buf.subarray(o + 2, o + 2 + l); o += 2 + l; }
    frames.push({ id: m.readUInt16BE(0), status: m[2], data: data.toString() });
  }
  return frames;
}
const dataFor = (client, id) => muxFrames(client.all()).filter(f => f.id === id && f.status === 2).map(f => f.data).join("");
const ended = (client, id) => muxFrames(client.all()).some(f => f.id === id && f.status === 3);

test("WebSocket upgrade returns 101 with and without runtime connection config in KV", async () => {
  (await openWs()).ws.close();
  await kv.put("runtime:connection-config", JSON.stringify({ maxConcurrentWrites: 3, minTimeoutMs: 500 }));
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
  await kv.put("runtime:connection-config", JSON.stringify({ maxConcurrentWrites: 1 }));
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

test("Mux.Cool: one session, payload in the New frame and in Keep frames", async () => {
  const up = await upstream("M"), c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, up.port, "a")]));
  await until(() => dataFor(c, 1) === "M:a", "reply to New frame payload");
  c.ws.send(muxData(1, "b"));
  await until(() => dataFor(c, 1) === "M:aM:b", "reply to Keep frame");
  c.ws.close(); up.close();
});

test("Mux.Cool: frames fragmented across WebSocket messages are reassembled", async () => {
  const up = await upstream("F"), c = await openWs();
  const frame = Buffer.concat([muxNew(5, up.port, "frag"), muxData(5, "ment")]);
  c.ws.send(Buffer.concat([muxHeader, frame.subarray(0, 3)])); // the VLESS header itself must arrive whole
  for (let i = 3; i < frame.length; i += 5) c.ws.send(frame.subarray(i, i + 5));
  await until(() => up.text() === "fragment", "reassembled frames");
  c.ws.close(); up.close();
});

test("Mux.Cool: concurrent sessions are isolated, FIFO holds per session, End closes only one", async () => {
  const [a, b, d] = [await upstream("A"), await upstream("B"), await upstream("D")], c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, a.port), muxNew(2, b.port), muxNew(3, d.port)]));
  for (let i = 0; i < 20; i++) for (const [id, n] of [[1, "a"], [2, "b"], [3, "d"]]) c.ws.send(muxData(id, n + String(i).padStart(2, "0")));
  const expected = n => Array.from({ length: 20 }, (_, i) => n + String(i).padStart(2, "0")).join("");
  await until(() => a.text() === expected("a") && b.text() === expected("b") && d.text() === expected("d"), "all sessions delivered in order");
  c.ws.send(muxEnd(2));
  await sleep(150);
  c.ws.send(muxData(1, "z1")); c.ws.send(muxData(3, "z3"));
  await until(() => a.text().endsWith("z1") && d.text().endsWith("z3"), "siblings alive after End");
  assert.equal(c.closeCode, null);
  c.ws.close(); a.close(); b.close(); d.close();
});

test("Mux.Cool: a failing upstream ends only its own session", async () => {
  const good = await upstream("G"), c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, 1, "x"), muxNew(2, good.port, "ok")]));
  await until(() => ended(c, 1), "End for refused session", 15000);
  await until(() => dataFor(c, 2) === "G:ok", "healthy sibling reply");
  c.ws.send(muxData(2, "still"));
  await until(() => good.text() === "okstill", "sibling keeps working");
  assert.equal(c.closeCode, null);
  c.ws.close(); good.close();
});

test("Mux.Cool: a slow upstream does not block a fast one", async () => {
  let release; const gate = new Promise(r => { release = r; });
  const slow = await upstream("S", { gate }), fast = await upstream("F"), c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, slow.port, "s"), muxNew(2, fast.port, "f")]));
  await until(() => dataFor(c, 2) === "F:f", "fast session reply while slow one is stalled");
  assert.equal(dataFor(c, 1), "");
  release();
  await until(() => dataFor(c, 1) === "S:s", "slow session completes");
  c.ws.close(); slow.close(); fast.close();
});

test("Mux.Cool: UDP sub-connections are refused per session, TCP siblings continue", async () => {
  const up = await upstream("T"), c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, 53, "udp", 2), muxNew(2, up.port, "tcp")]));
  await until(() => ended(c, 1), "End for UDP session");
  await until(() => dataFor(c, 2) === "T:tcp", "TCP sibling reply");
  c.ws.close(); up.close();
});

test("Mux.Cool: invalid metadata closes the carrier without taking the Worker down", async () => {
  const c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, Buffer.from([0, 3, 0, 1, 1])]));
  await until(() => c.closeCode !== null, "carrier close on invalid metadata");
  const up = await upstream("V"), ok = await openWs();
  ok.ws.send(Buffer.concat([vless(up.port), Buffer.from("alive")]));
  await until(() => up.text() === "alive", "ordinary VLESS after invalid Mux");
  ok.ws.close(); up.close();
});

test("Mux.Cool: closing the carrier with writes pending, then repeated close, releases upstream sockets", async () => {
  let release; const gate = new Promise(r => { release = r; });
  const up = await upstream("P", { gate }), c = await openWs();
  c.ws.send(Buffer.concat([muxHeader, muxNew(1, up.port, "p1")]));
  for (let i = 0; i < 20; i++) c.ws.send(muxData(1, "x" + i));
  await until(() => up.connections === 1, "upstream connected");
  c.ws.close(); try { c.ws.close(); } catch { /* client side already closed */ }
  await until(() => up.connections === 0, "upstream socket released after carrier close");
  release();
  const ok = await openWs(); ok.ws.send(Buffer.concat([vless(up.port), Buffer.from("next")]));
  await until(() => up.text().endsWith("next"), "Worker still healthy");
  ok.ws.close(); up.close();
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

test("gRPC: Mux.Cool TCP session reaches upstream", async () => {
  const up = await upstream("H"), g = await grpc([grpcMessage(Buffer.concat([muxHeader, muxNew(1, up.port, "mux")]))]);
  assert.equal(g.res.status, 200);
  await until(() => up.text() === "mux", "gRPC Mux upstream data");
  g.close(); up.close();
});
