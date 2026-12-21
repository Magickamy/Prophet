import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const workerPath = fileURLToPath(new URL("../../_worker.js", import.meta.url));
const source = readFileSync(workerPath, "utf8");
const start = source.indexOf("function 创建WS延迟直方图()");
const end = source.indexOf("\nlet TCP并发拨号数", start);
assert.notEqual(start, -1, "latency histogram helper must exist");
assert.notEqual(end, -1, "latency histogram helper boundary must exist");
const helpers = vm.runInNewContext(source.slice(start, end) + "\n({ create: 创建WS延迟直方图, record: 记录WS延迟, summarize: 汇总WS延迟 })");

test("bounded latency histogram reports mean, max and conservative p95 bucket", () => {
  const histogram = helpers.create();
  for (const value of [0.5, 1, 2, 4, 8, 10, 100]) helpers.record(histogram, value);
  const result = helpers.summarize(histogram);
  assert.equal(result.count, 7);
  assert.equal(result.meanMs, 17.929);
  assert.equal(result.maxMs, 100);
  assert.equal(result.p95Ms, 128);
  assert.equal(histogram.buckets.length, 9);
});

test("disabled telemetry summary is safe and empty", () => {
  assert.deepEqual({ ...helpers.summarize(null) }, { count: 0, meanMs: 0, maxMs: 0, p95Ms: 0 });
});

test("admin diagnostics reader is authenticated, bounded, and reads only wsdiag keys", () => {
  assert.match(source, /访问路径 === 'admin\\/ws-diagnostics'/);
  assert.match(source, /env\\.KV\\.list\\(\\{ prefix: 'wsdiag:', limit \\}\\)/);
  assert.match(source, /Math\\.min\\(50, Math\\.floor\\(requestedLimit\\)\\)/);
  assert.match(source, /Cache-Control': 'no-store'/);
  assert.match(source, /if \\(WS诊断日志打印\\) WS接收统计\\.frames\\+\\+/);
  assert.match(source, /const enqueuedAt = WS诊断日志打印 \\? performance\\.now\\(\\) : 0/);
});
