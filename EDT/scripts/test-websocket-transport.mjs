import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const workerPath = fileURLToPath(new URL("../../_worker.js", import.meta.url));
const workerSource = readFileSync(workerPath, "utf8");
const startMarker = "async function WebSocket发送并等待(webSocket, payload) {";
const endMarker = "\n}\n\nfunction 创建Grain收纳器";
const start = workerSource.indexOf(startMarker);
assert.notEqual(start, -1, "production WebSocket send helper must exist");
const end = workerSource.indexOf(endMarker, start);
assert.notEqual(end, -1, "production WebSocket send helper boundary must exist");
const helperSource = workerSource.slice(start, end + 2);

function loadHelper(overrides = {}) {
  const context = {
    WebSocket: { OPEN: 1, CLOSING: 2, CLOSED: 3 },
    WS发送积压高水位字节: 8 * 1024 * 1024,
    WS发送积压低水位字节: 4 * 1024 * 1024,
    setTimeout,
    ...overrides
  };
  return vm.runInNewContext(`(${helperSource})`, context);
}

test("applies bufferedAmount backpressure and resumes below the low watermark", async () => {
  let bufferedAmount = 9 * 1024 * 1024;
  let waits = 0;
  let sent = 0;
  const helper = loadHelper({
    setTimeout(callback, delay) {
      assert.equal(delay, 1);
      waits++;
      bufferedAmount = 3 * 1024 * 1024;
      callback();
      return 1;
    }
  });
  const socket = {
    readyState: 1,
    get bufferedAmount() { return bufferedAmount; },
    send() { sent++; }
  };

  await helper(socket, new Uint8Array([1, 2, 3]));
  assert.equal(waits, 1);
  assert.equal(sent, 1);
});

test("keeps compatibility when bufferedAmount is unavailable and awaits async send implementations", async () => {
  let settled = false;
  const helper = loadHelper();
  const socket = {
    readyState: 1,
    send() {
      return new Promise(resolve => setTimeout(() => {
        settled = true;
        resolve();
      }, 5));
    }
  };

  await helper(socket, new Uint8Array([7]));
  assert.equal(settled, true);
});

test("does not send after the socket closes while waiting for backpressure", async () => {
  let sent = 0;
  const helper = loadHelper({
    setTimeout(callback) {
      socket.readyState = 3;
      callback();
      return 1;
    }
  });
  const socket = {
    readyState: 1,
    bufferedAmount: 9 * 1024 * 1024,
    send() { sent++; }
  };

  await assert.rejects(helper(socket, new Uint8Array([1])), /closed while waiting/i);
  assert.equal(sent, 0);
});
