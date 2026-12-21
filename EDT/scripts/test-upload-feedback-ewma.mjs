import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../../_worker.js", import.meta.url), "utf8");

test("upload adaptation uses high-resolution arrival timing", () => {
  assert.ok(source.includes("更新合包目标(chunk.byteLength, performance.now());"));
  assert.ok(!source.includes("更新合包目标(chunk.byteLength, Date.now());"));
  assert.ok(source.includes("最近入队时间 = null"), "first enqueue at time zero must be represented explicitly");
  assert.ok(source.includes("if (最近入队时间 !== null) {"));
  assert.ok(source.includes("Math.max(0.1, now - 最近入队时间)"));
});

test("write latency feedback uses bounded EWMA on success and failure", () => {
  assert.ok(source.includes("let 写入耗时EWMA = 0;"));
  assert.ok(source.includes("const averageWriteMs = 写入耗时EWMA;"));
  const update = "写入耗时EWMA = 写入耗时EWMA ? 写入耗时EWMA * 0.75 + elapsed * 0.25 : elapsed;";
  assert.equal(source.split(update).length - 1, 2,
    "both resolved and rejected writes must update the latency EWMA");
  assert.ok(source.includes("if (averageWriteMs >= 8) 当前合包目标 = 合包目标最小字节;"));
});
