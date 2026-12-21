import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const workerPath = fileURLToPath(new URL("../../_worker.js", import.meta.url));
const source = readFileSync(workerPath, "utf8");
const startMarker = "async function WebSocket发送并等待(webSocket, payload, diagnostics = null) {";
const endMarker = "\n}\n\nfunction 创建Grain收纳器";
const start = source.indexOf(startMarker);
assert.notEqual(start, -1);
const end = source.indexOf(endMarker, start);
assert.notEqual(end, -1);
const helperSource = source.slice(start, end + 2);

function loadHelper(overrides = {}) {
  const context = {
    WebSocket: { OPEN: 1, CLOSING: 2, CLOSED: 3 },
    WS发送积压高水位字节: 8 * 1024 * 1024,
    WS发送积压低水位字节: 4 * 1024 * 1024,
    performance: { now: () => 0 },
    记录WS延迟(histogram, value) { histogram.count++; histogram.sum += value; histogram.max = Math.max(histogram.max, value); },
    setTimeout,
    ...overrides,
  };
  return vm.runInNewContext(`(${helperSource})`, context);
}

test("backs off to 2ms only while bufferedAmount is not draining", async () => {
  let bufferedAmount = 9 * 1024 * 1024;
  const delays = [];
  let sent = 0;
  const helper = loadHelper({
    setTimeout(callback, delay) {
      delays.push(delay);
      if (delays.length === 2) bufferedAmount = 3 * 1024 * 1024;
      callback();
      return delays.length;
    },
  });
  const socket = {
    readyState: 1,
    get bufferedAmount() { return bufferedAmount; },
    send() { sent++; },
  };
  await helper(socket, new Uint8Array([1]));
  assert.deepEqual(delays, [1, 2]);
  assert.equal(sent, 1);
});

test("keeps 1ms polling while the consumer is actively draining", async () => {
  let bufferedAmount = 9 * 1024 * 1024;
  const delays = [];
  const helper = loadHelper({
    setTimeout(callback, delay) {
      delays.push(delay);
      bufferedAmount -= delays.length === 1 ? 2 * 1024 * 1024 : 5 * 1024 * 1024;
      callback();
      return delays.length;
    },
  });
  const socket = { readyState: 1, get bufferedAmount() { return bufferedAmount; }, send() {} };
  await helper(socket, new Uint8Array([2]));
  assert.deepEqual(delays, [1, 1]);
});

test("does not send after the socket closes during adaptive polling", async () => {
  let sent = 0;
  const helper = loadHelper({
    setTimeout(callback) {
      socket.readyState = 3;
      callback();
      return 1;
    },
  });
  const socket = { readyState: 1, bufferedAmount: 9 * 1024 * 1024, send() { sent++; } };
  await assert.rejects(helper(socket, new Uint8Array([3])), /closed while waiting/i);
  assert.equal(sent, 0);
});

test("preserves diagnostics while adaptive polling is active", async () => {
  let bufferedAmount = 9 * 1024 * 1024;
  let now = 0;
  const diagnostics = { waitCount: 0, waitMs: 0, maxWaitMs: 0, maxBufferedAmount: 0, waitLatency: { count: 0, sum: 0, max: 0 } };
  const helper = loadHelper({
    performance: { now: () => now },
    setTimeout(callback, delay) {
      now += delay;
      bufferedAmount = 3 * 1024 * 1024;
      callback();
      return 1;
    },
  });
  const socket = { readyState: 1, get bufferedAmount() { return bufferedAmount; }, send() {} };
  await helper(socket, new Uint8Array([4]), diagnostics);
  assert.equal(diagnostics.waitCount, 1);
  assert.equal(diagnostics.maxBufferedAmount, 9 * 1024 * 1024);
  assert.equal(diagnostics.waitLatency.count, 1);
  assert.equal(diagnostics.waitMs, 1);
});
