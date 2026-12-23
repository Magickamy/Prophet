// Deterministic (virtual-clock) simulation of the upload queue. Not a network benchmark.
// Usage: node EDT/scripts/bench-upload-queue.mjs [worker.js ...]
import { readFileSync } from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";

const cut = (src, from, to) => src.slice(src.indexOf(from), src.indexOf(to, src.indexOf(from)));

async function run(path, { chunk, everyMs, latencyMs, bytesPerMs, burst = 1, total = 4 << 20, maxPending = 2, batchMin = 16 * 1024, batchMid = 32 * 1024, batchMax = 64 * 1024 }) {
  let src = readFileSync(path, "utf8");
  const replacements = [
    ["const 上行合包目标字节 = 64 * 1024", `const 上行合包目标字节 = ${batchMax}`],
    ["const 合包目标最小字节 = 16 * 1024, 合包目标中间字节 = 32 * 1024;", `const 合包目标最小字节 = ${batchMin}, 合包目标中间字节 = ${batchMid};`],
  ];
  for (const [before, after] of replacements) {
    if (!src.includes(before)) throw new Error("benchmark variant anchor missing: " + before);
    src = src.replace(before, after);
  }
  const concurrencyAnchor = /pending\.length < (?:\d+|连接参数\.maxConcurrentWrites)/;
  if (!concurrencyAnchor.test(src)) throw new Error("benchmark concurrency anchor missing");
  src = src.replace(concurrencyAnchor, `pending.length < ${maxPending}`);
  let now = 0, seq = 0;
  const timers = new Map();
  const setTimeout = (fn, ms) => (timers.set(++seq, { at: now + ms, seq, fn }), seq);
  const context = {
    上行合包目标字节: 65536, 上行队列最大字节: 16 << 20, 上行队列最大条目: 4096,
    Uint8Array, ArrayBuffer, Promise, setTimeout, clearTimeout: id => timers.delete(id),
    Date: { now: () => now }, performance: { now: () => now },
    创建WS延迟直方图: () => ({ count: 0, sum: 0, max: 0, buckets: [0,0,0,0,0,0,0,0,0] }),
    记录WS延迟(h, v) { h.count++; h.sum += v; h.max = Math.max(h.max, v); const limits=[1,2,4,8,16,32,64,128]; let i=0; while(i<limits.length && v>limits[i]) i++; h.buckets[i]++; },
    汇总WS延迟(h) { if (!h.count) return { count: 0, meanMs: 0, maxMs: 0, p95Ms: 0 }; const target=Math.ceil(h.count*.95); let n=0,p95=256; const limits=[1,2,4,8,16,32,64,128,256]; for(let i=0;i<h.buckets.length;i++){n+=h.buckets[i];if(n>=target){p95=limits[i];break;}} return { count:h.count, meanMs:h.sum/h.count, maxMs:h.max, p95Ms:p95 }; },
    数据转Uint8Array: v => v, log() {},
  };
  const connectionConfigSource = src.includes("const 默认连接参数 =")
    ? cut(src, "const 默认连接参数 =", "\nfunction 创建上行写入队列(") + "\n"
    : "";
  const create = vm.runInNewContext(
    connectionConfigSource +
    cut(src, "function 创建Grain收纳器(", "\nfunction 创建上行Grain合包流") + "\n" +
    cut(src, "function 创建上行写入队列(", "\nfunction 创建下行Grain发送器") + "\n创建上行写入队列", context);
  let free = 0, done = 0, bad = 0;
  const delays = [], arrived = [];
  const byteAt = i => (Math.floor(i / chunk) % 251) + 1;
  const writer = { write: data => new Promise(resolve => {
    free = Math.max(free, now) + data.byteLength / bytesPerMs;
    setTimeout(() => {
      for (let i = 0; i < data.byteLength; i++, done++) {
        if (data[i] !== byteAt(done)) bad++;
        if ((done + 1) % chunk === 0) delays.push(now - arrived[(done + 1) / chunk - 1]);
      }
      resolve();
    }, free - now + latencyMs);
  }) };
  const queue = create({ 获取写入器: () => writer, 关闭连接(e) { throw e; }, 连接参数: { maxConcurrentWrites: maxPending } });
  const count = Math.floor(total / chunk);
  for (let n = 0; n < count; n++) setTimeout(() => {
    arrived[n] = now;
    queue.写入(new Uint8Array(chunk).fill(byteAt(n * chunk)));
  }, Math.floor(n / burst) * everyMs * burst);
  while (done < count * chunk) {
    await new Promise(setImmediate);
    const next = [...timers.values()].sort((a, b) => a.at - b.at || a.seq - b.seq)[0];
    if (!next) throw new Error("stalled");
    timers.delete(next.seq);
    now = next.at;
    next.fn();
  }
  delays.sort((a, b) => a - b);
  const s = queue.统计();
  return { "KiB/s": Math.round(done / 1.024 / now), p50ms: Math.round(delays[delays.length >> 1]),
    p95ms: Math.round(delays[Math.floor(delays.length * .95)]), avgBatchKiB: Math.round(s.batchBytes / s.batches / 1024),
    peakQueueKiB: Math.round(s.peakQueueBytes / 1024), corruptedKiB: Math.round(bad / 1024) };
}

const workloads = {
  "low rate (~0.8 Mbps)": { chunk: 8192, everyMs: 80, latencyMs: 5, bytesPerMs: 4000 },
  "10 Mbps, slow writes": { chunk: 8192, everyMs: 6, latencyMs: 40, bytesPerMs: 4000 },
  "bursts": { chunk: 4096, everyMs: 2, burst: 64, latencyMs: 20, bytesPerMs: 4000 },
  "slow consumer": { chunk: 16384, everyMs: 4, latencyMs: 10, bytesPerMs: 1000 },
};
const rawArgs = process.argv.slice(2);
const assertNoRegression = rawArgs.includes("--assert-no-regression");
const matrix = rawArgs.includes("--matrix");
const paths = rawArgs.filter(arg => !["--assert-no-regression", "--matrix"].includes(arg));
const selectedPaths = paths.length ? paths : ["_worker.js"];
const results = {};
if (matrix) {
  const variants = [];
  for (const maxPending of [1, 2, 3, 4]) {
    for (const [batchMin, batchMid, batchMax] of [
      [8 * 1024, 16 * 1024, 32 * 1024],
      [16 * 1024, 32 * 1024, 64 * 1024],
      [32 * 1024, 64 * 1024, 128 * 1024],
    ]) variants.push({ maxPending, batchMin, batchMid, batchMax });
  }
  for (const [name, load] of Object.entries(workloads)) {
    results[name] = [];
    for (const variant of variants) {
      for (const path of selectedPaths) {
        const result = await run(path, { ...load, ...variant });
        assert.equal(result.corruptedKiB, 0, JSON.stringify(variant) + " corrupted payload in " + name);
        results[name].push({ ...variant, ...result });
      }
    }
    console.log("\\n" + name + " — concurrency/batch matrix");
    console.table(results[name]);
  }
  console.log(JSON.stringify({ kind: "synthetic-parameter-matrix", variants: variants.length,
    workloads: Object.keys(workloads).length, result: "PASS", note: "virtual-clock simulation; not network throughput" }, null, 2));
} else {
  for (const [name, load] of Object.entries(workloads)) {
    const rows = {};
    for (const path of selectedPaths) rows[path] = await run(path, load);
    results[name] = rows;
    console.log("\\n" + name);
    console.table(rows);
    for (const [path, result] of Object.entries(rows)) {
      assert.equal(result.corruptedKiB, 0, path + " corrupted payload in " + name);
    }
    if (assertNoRegression && selectedPaths.length >= 2) {
      const baseline = rows[selectedPaths[0]];
      for (const candidatePath of selectedPaths.slice(1)) {
        const candidate = rows[candidatePath];
        assert.ok(candidate["KiB/s"] >= baseline["KiB/s"] * 0.98,
          candidatePath + " throughput regression in " + name);
        assert.ok(candidate.p95ms <= baseline.p95ms * 1.05 + 1,
          candidatePath + " p95 latency regression in " + name);
        assert.ok(candidate.peakQueueKiB <= baseline.peakQueueKiB * 1.05 + 1,
          candidatePath + " queue memory regression in " + name);
      }
    }
  }
  if (assertNoRegression && selectedPaths.length >= 2) {
    console.log("\\nSynthetic comparison passed: no payload corruption or material regression.");
  }
}
