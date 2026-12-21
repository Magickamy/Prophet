import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import vm from "node:vm";

const candidateSource = readFileSync("_worker.js", "utf8");
const baselineSource = execFileSync("git", ["show", "origin/main:_worker.js"], { encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });

function extract(source, startMarker, endMarker) {
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker, start);
  if (start < 0 || end < 0) throw new Error("Missing Worker queue source");
  return source.slice(start, end);
}
function makeQueue(source, writeDelayMs) {
  const grain = extract(source, "function 创建Grain收纳器(", "\nfunction 创建上行Grain合包流");
  const queueCode = extract(source, "function 创建上行写入队列(", "\nfunction 创建下行Grain发送器");
  const context = {
    上行合包目标字节: 64 * 1024,
    上行队列最大字节: 16 * 1024 * 1024,
    上行队列最大条目: 4096,
    Uint8Array, ArrayBuffer, Promise, Date, performance, setTimeout, clearTimeout,
    数据转Uint8Array(value) {
      if (value instanceof Uint8Array) return value;
      if (value && typeof value.byteLength === "number" && typeof value.subarray === "function") return value;
      return new Uint8Array(value);
    },
    log() {},
  };
  const factory = vm.runInNewContext(grain + "\n" + queueCode + "\n创建上行写入队列", context);
  return factory({
    获取写入器: () => ({ write: () => new Promise(resolve => setTimeout(resolve, writeDelayMs)) }),
    名称: "synthetic-benchmark",
  });
}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function measure(source, writeDelayMs, arrivalIntervalMs) {
  const queue = makeQueue(source, writeDelayMs);
  const chunk = new Uint8Array(4 * 1024);
  const count = 192;
  const started = performance.now();
  for (let i = 0; i < count; i++) {
    queue.写入(chunk);
    if (arrivalIntervalMs) await sleep(arrivalIntervalMs);
  }
  await queue.等待空();
  const elapsedMs = performance.now() - started;
  const stats = queue.统计();
  return {
    elapsedMs: Number(elapsedMs.toFixed(2)),
    throughputMbps: Number((count * chunk.byteLength * 8 / elapsedMs / 1000).toFixed(2)),
    writes: stats.writeCount,
    averageBatchKiB: Number((stats.batchBytes / Math.max(1, stats.batches) / 1024).toFixed(2)),
    maxPendingWrites: stats.maxPendingWrites,
  };
}

const results = [];
for (const writeDelayMs of [1, 4, 10]) {
  for (const arrivalIntervalMs of [0, 1, 3]) {
    const baseline = await measure(baselineSource, writeDelayMs, arrivalIntervalMs);
    const candidate = await measure(candidateSource, writeDelayMs, arrivalIntervalMs);
    results.push({
      writeDelayMs,
      arrivalIntervalMs,
      baseline,
      candidate,
      throughputChangePct: Number(((candidate.throughputMbps / baseline.throughputMbps - 1) * 100).toFixed(1)),
      writeCountChangePct: Number(((candidate.writes / baseline.writes - 1) * 100).toFixed(1)),
    });
  }
}
console.log(JSON.stringify({
  note: "Synthetic Node.js queue comparison against origin/main; not a Cloudflare/network throughput measurement.",
  results,
}, null, 2));
