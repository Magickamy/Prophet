import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Regression guard: active-frame bytes stay charged until serialized handling finishes.
const source = readFileSync(new URL("../../_worker.js", import.meta.url), "utf8");

test("ingress queue retains active frame bytes until handler completion", () => {
  const handler = source.indexOf("await 处理WS入站数据(data);");
  assert.notEqual(handler, -1, "WS ingress handler call must exist");

  const byteRelease = source.indexOf(
    "WS显式队列字节 = Math.max(0, WS显式队列字节 - chunkSize);",
    handler
  );
  const itemRelease = source.indexOf(
    "WS显式队列条目 = Math.max(0, WS显式队列条目 - 1);",
    handler
  );
  assert.ok(byteRelease > handler, "queued bytes must be released after handler completion");
  assert.ok(itemRelease > handler, "queued frame count must be released after handler completion");

  const innerFinally = source.indexOf("} finally {", handler);
  const taskFinally = source.indexOf("} finally {", innerFinally + 1);
  assert.ok(innerFinally > handler, "handler must be protected by its processing finally block");
  assert.ok(taskFinally > innerFinally, "task must have an outer finally block");
  assert.ok(byteRelease > taskFinally && itemRelease > taskFinally,
    "both counters must be decremented in the outer finally block");
});

test("ingress hard caps remain enforced", () => {
  assert.ok(source.includes("if (nextBytes > 上行队列最大字节 || nextItems > 上行队列最大条目)"));
  assert.ok(source.includes("const 上行合包目标字节 = 64 * 1024, 上行队列最大字节 = 16 * 1024 * 1024, 上行队列最大条目 = 4096;"));
});
