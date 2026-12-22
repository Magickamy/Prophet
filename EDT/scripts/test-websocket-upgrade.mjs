import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("_worker.js", "utf8");

function extract(start, end) {
  const a = source.indexOf(start), b = source.indexOf(end, a + start.length);
  assert.ok(a >= 0 && b > a, `missing source range: ${start}`);
  return source.slice(a, b);
}

test("Pages WebSocket handler returns 101 before any client frame", async () => {
  const listeners = new Map();
  const server = {
    readyState: 1,
    accept() {},
    addEventListener(type, fn) { listeners.set(type, fn); },
    send() {},
    close() {},
  };
  const client = { readyState: 1 };
  class Pair { constructor() { this[0] = client; this[1] = server; } }
  class MockResponse {
    constructor(body, init = {}) { this.body = body; this.status = init.status; this.webSocket = init.webSocket; this.headers = init.headers; }
  }
  const context = {
    WebSocketPair: Pair,
    WebSocket: { OPEN: 1, CLOSED: 3 },
    Response: MockResponse,
    Uint8Array, ArrayBuffer, Promise, Map, Date, URL, URLSearchParams, Math,
    WS诊断日志打印: false,
    创建上行写入队列: () => ({
      写入: async () => false, 统计: () => ({}), 清空: () => undefined, 等待空: async () => {},
    }),
    closeSocketQuietly() {},
    数据转Uint8Array(v) { return v instanceof Uint8Array ? v : new Uint8Array(v); },
    有效数据长度(v) { return v?.byteLength ?? 0; },
  };
  const fnSource = extract("async function 处理WS请求(", "\nconst 木马文本解码器");
  const handler = vm.runInNewContext(fnSource + "\n处理WS请求", context);
  const request = { headers: { get: () => null } };
  const url = new URL("https://dark.magickamy.ir/members/=");
  const response = await handler(request, "00000000-0000-4000-8000-000000000000", url, {}, {}, {});
  assert.equal(response.status, 101);
  assert.equal(response.webSocket, client);
  assert.ok(listeners.has("message"));
  assert.ok(listeners.has("close"));
  assert.ok(listeners.has("error"));
});

test("VLESS parser preserves ordinary TCP requests and recognizes command 3", () => {
  const helpers = extract("const UUID字节缓存 = new Map();", "\nfunction 解析木马请求(");
  const parserSource = extract("function 解析魏烈思请求(", "\nfunction 读取十六进制半字节(");
  const context = { Uint8Array, Map, TextDecoder, 数据转Uint8Array: v => v instanceof Uint8Array ? v : new Uint8Array(v) };
  vm.runInNewContext(helpers + "\n" + parserSource, context);
  const uuid = "00000000-0000-4000-8000-000000000000";
  const uuidBytes = new Uint8Array(16);
  const makeHeader = (command, suffix = []) => {
    const out = new Uint8Array(19 + suffix.length);
    out[0] = 0; out.set(uuidBytes, 1); out[17] = 0; out[18] = command; out.set(suffix, 19);
    return out;
  };
  const ordinary = makeHeader(1, [1, 187, 2, 11, ...new TextEncoder().encode("a.test")]);
  const parsed = context.解析魏烈思请求(ordinary, uuid);
  assert.equal(parsed.hasError, false);
  assert.equal(parsed.isMux, undefined);
  assert.equal(parsed.hostname, "a.test");
  assert.equal(parsed.port, 443);
  const mux = context.解析魏烈思请求(makeHeader(3), uuid);
  assert.equal(mux.hasError, false);
  assert.equal(mux.isMux, true);
});
