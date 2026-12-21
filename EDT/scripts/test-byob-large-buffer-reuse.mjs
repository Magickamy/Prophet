import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const worker = await readFile(new URL("../../_worker.js", import.meta.url), "utf8");

test("large BYOB reads reuse the returned backing buffer only after direct send completes", () => {
  const branchStart = worker.indexOf("async function connectStreams");
  const byobStart = worker.indexOf("let readBuffer = new ArrayBuffer(BYOB单次读取上限);", branchStart);
  assert.notEqual(byobStart, -1, "BYOB branch must exist");
  const directStart = worker.indexOf("if (value.byteLength >= 下行Grain包字节) {", byobStart);
  const elseStart = worker.indexOf("\n\t\t\t\t} else {", directStart);
  assert.ok(directStart >= byobStart && elseStart > directStart, "large-read BYOB branch must exist");
  const direct = worker.slice(directStart, elseStart);
  const send = "await 下行发送器.直接发送(value);";
  const reuse = "readBuffer = value.buffer.byteLength >= BYOB单次读取上限 ? value.buffer : new ArrayBuffer(BYOB单次读取上限);";
  assert.ok(direct.includes(send), "direct send must be awaited");
  assert.ok(direct.includes(reuse), "returned BYOB buffer must be reused");
  assert.ok(direct.indexOf(send) < direct.indexOf(reuse), "reuse must happen after direct send completes");
});

test("reused BYOB backing buffer preserves already-sent message snapshots", async () => {
  const capacity = 64 * 1024;
  let readBuffer = new ArrayBuffer(capacity);
  const sent = [];
  for (let i = 1; i <= 12; i++) {
    const value = new Uint8Array(readBuffer, 0, 40 * 1024);
    value.fill(i);
    sent.push(value.slice());
    await Promise.resolve();
    readBuffer = value.buffer.byteLength >= capacity ? value.buffer : new ArrayBuffer(capacity);
  }
  for (let i = 0; i < sent.length; i++) {
    assert.equal(sent[i][0], i + 1);
    assert.equal(sent[i][sent[i].length - 1], i + 1);
  }
});
