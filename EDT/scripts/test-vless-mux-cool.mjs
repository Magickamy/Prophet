import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("_worker.js", "utf8");
const start = source.indexOf("function 创建MuxCool管理器(");
const end = source.indexOf("\nfunction 解析魏烈思请求(", start);
assert.ok(start >= 0 && end > start, "Mux manager must be injected into Worker");

const context = {
  Uint8Array, ArrayBuffer, Map, Promise, TextDecoder, setTimeout, clearTimeout,
  数据转Uint8Array(value) {
    if (value instanceof Uint8Array) return value;
    if (value instanceof ArrayBuffer) return new Uint8Array(value);
    return new Uint8Array(value);
  },
  拼接字节数据(...parts) {
    const out = new Uint8Array(parts.reduce((n, p) => n + p.byteLength, 0));
    let offset = 0;
    for (const part of parts) { out.set(part, offset); offset += part.byteLength; }
    return out;
  },
};
const api = vm.runInNewContext(source.slice(start, end) + "\n({ create: 创建MuxCool管理器 })", context);
const rawCreate = api.create;
api.create = (connect, send) => rawCreate(send, connect);

function newFrame(id, host, port = 443, payload = new Uint8Array()) {
  const domain = new TextEncoder().encode(host);
  const metadata = new Uint8Array([id >> 8, id & 255, 1, payload.length ? 1 : 0, 1, port >> 8, port & 255, 2, domain.length, ...domain]);
  const out = new Uint8Array(2 + metadata.length + (payload.length ? 2 + payload.length : 0));
  out[0] = metadata.length >> 8; out[1] = metadata.length; out.set(metadata, 2);
  if (payload.length) {
    out[2 + metadata.length] = payload.length >> 8;
    out[3 + metadata.length] = payload.length;
    out.set(payload, 4 + metadata.length);
  }
  return out;
}
function dataFrame(id, payload) {
  const metadata = new Uint8Array([id >> 8, id & 255, 2, 1]);
  const out = new Uint8Array(8 + payload.length);
  out[1] = 4; out.set(metadata, 2);
  out[6] = payload.length >> 8; out[7] = payload.length; out.set(payload, 8);
  return out;
}
function endFrame(id) { return new Uint8Array([0, 4, id >> 8, id & 255, 3, 0]); }
const tick = () => new Promise(resolve => setTimeout(resolve, 5));

function createSocket(host, writes, options = {}) {
  let controller;
  const readable = new ReadableStream({ start(c) { controller = c; } });
  const writable = new WritableStream({
    write(chunk) {
      if (options.slow) return options.slow.then(() => writes.push(...chunk));
      writes.push(...chunk);
    },
  });
  return { readable, writable, close() { try { controller.close(); } catch (_) {} }, host };
}

test("handles fragmented New frames and preserves TCP target metadata", async () => {
  const targets = [];
  const manager = api.create(async () => {}, async (host, port) => {
    targets.push({ host, port });
    const writes = [];
    return createSocket(host, writes);
  });
  const frame = newFrame(7, "example.org", 443, new Uint8Array([1, 2, 3]));
  manager.feed(frame.subarray(0, 3));
  assert.equal(manager.stats().sessions, 0);
  manager.feed(frame.subarray(3));
  await tick();
  assert.deepEqual(targets, [{ host: "example.org", port: 443 }]);
  assert.equal(manager.stats().sessions, 1);
  await manager.close();
});

test("isolates concurrent sessions, preserves FIFO, and closes only the requested session", async () => {
  const sockets = new Map(), outbound = [];
  const manager = api.create(async frame => outbound.push(Array.from(frame)), async (host) => {
    const writes = [];
    const socket = createSocket(host, writes);
    sockets.set(host, { socket, writes });
    return socket;
  });
  manager.feed(newFrame(1, "one.test"));
  manager.feed(newFrame(2, "two.test"));
  await tick();
  manager.feed(dataFrame(1, new Uint8Array([11])));
  manager.feed(dataFrame(1, new Uint8Array([12])));
  manager.feed(dataFrame(2, new Uint8Array([21])));
  await tick();
  assert.deepEqual(sockets.get("one.test").writes, [11, 12]);
  assert.deepEqual(sockets.get("two.test").writes, [21]);
  manager.feed(endFrame(1));
  await tick();
  assert.equal(manager.stats().sessions, 1);
  manager.feed(dataFrame(2, new Uint8Array([22])));
  await tick();
  assert.deepEqual(sockets.get("two.test").writes, [21, 22]);
  await manager.close();
});

test("a stalled session writer does not block another session", async () => {
  let releaseSlow;
  const slowGate = new Promise(resolve => { releaseSlow = resolve; });
  const writes = new Map();
  const manager = api.create(async () => {}, async host => {
    const output = [];
    writes.set(host, output);
    return createSocket(host, output, { slow: host === "slow.test" ? slowGate : null });
  });
  manager.feed(newFrame(10, "slow.test"));
  manager.feed(newFrame(11, "fast.test"));
  await tick();
  manager.feed(dataFrame(10, new Uint8Array([1])));
  manager.feed(dataFrame(11, new Uint8Array([2])));
  await tick();
  assert.deepEqual(writes.get("fast.test"), [2]);
  assert.deepEqual(writes.get("slow.test"), []);
  releaseSlow();
  await tick();
  assert.deepEqual(writes.get("slow.test"), [1]);
  await manager.close();
});

test("rejects malformed metadata and non-TCP New sessions", () => {
  const manager = api.create(async () => {}, async () => { throw new Error("should not connect"); });
  assert.throws(() => manager.feed(new Uint8Array([0, 3, 0, 1, 1])), /metadata length/);
  const domain = new TextEncoder().encode("dns.test");
  const metadata = new Uint8Array([0, 1, 1, 0, 2, 0, 53, 2, domain.length, ...domain]);
  const frame = new Uint8Array([0, metadata.length, ...metadata]);
  assert.throws(() => manager.feed(frame), /TCP sessions only/);
});

test("enforces the per-carrier session cap", async () => {
  const manager = api.create(async () => {}, async host => createSocket(host, []));
  for (let id = 1; id <= 16; id++) manager.feed(newFrame(id, "host" + id + ".test"));
  assert.throws(() => manager.feed(newFrame(17, "overflow.test")), /session limit/);
  await manager.close();
});
