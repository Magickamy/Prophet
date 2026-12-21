// Wall-clock microbenchmark for merged Grain buffer ownership/copy cost.
// Usage: node EDT/scripts/bench-grain-copy.mjs baseline.js candidate.js [--assert-improvement]
import { readFileSync } from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";

const START = "function 创建Grain收纳器(";
const END = "\\nfunction 创建上行Grain合包流";
function loadFactory(path) {
  const source = readFileSync(path, "utf8");
  const start = source.indexOf(START);
  const end = source.indexOf(END, start);
  assert.ok(start >= 0 && end > start, "missing Grain collector in " + path);
  return vm.runInNewContext(source.slice(start, end) + "\\n创建Grain收纳器", { Uint8Array, ArrayBuffer });
}

const ITERATIONS = Number(process.env.GRAIN_BENCH_ITERATIONS) || 5000;
const ROUNDS = 5;
const input = [
  new Uint8Array(8192).fill(11),
  new Uint8Array(8192).fill(23),
  new Uint8Array(8192).fill(37),
  new Uint8Array(8192).fill(49),
];

function run(factory) {
  const grain = factory(64 * 1024, true);
  let checksum = 0;
  const started = performance.now();
  for (let i = 0; i < ITERATIONS; i++) {
    for (const chunk of input) grain.收纳({ chunk });
    const batch = grain.合包(32 * 1024);
    assert.equal(batch.chunk.byteLength, 32 * 1024);
    checksum += batch.chunk[0] + batch.chunk[batch.chunk.byteLength - 1];
  }
  const elapsedMs = performance.now() - started;
  return { batchesPerSec: ITERATIONS * 1000 / elapsedMs, elapsedMs, checksum };
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

const [baselinePath, candidatePath, ...flags] = process.argv.slice(2);
assert.ok(baselinePath && candidatePath, "provide baseline and candidate Worker paths");
const baselineFactory = loadFactory(baselinePath);
const candidateFactory = loadFactory(candidatePath);

// Warm both implementations before measuring.
run(baselineFactory);
run(candidateFactory);
const baseline = [], candidate = [];
for (let i = 0; i < ROUNDS; i++) {
  if (i % 2 === 0) {
    baseline.push(run(baselineFactory));
    candidate.push(run(candidateFactory));
  } else {
    candidate.push(run(candidateFactory));
    baseline.push(run(baselineFactory));
  }
}
const baselineRate = median(baseline.map(x => x.batchesPerSec));
const candidateRate = median(candidate.map(x => x.batchesPerSec));
const improvementPct = (candidateRate / baselineRate - 1) * 100;
console.log(JSON.stringify({
  iterationsPerRound: ITERATIONS,
  rounds: ROUNDS,
  baselineBatchesPerSec: Math.round(baselineRate),
  candidateBatchesPerSec: Math.round(candidateRate),
  improvementPct: Number(improvementPct.toFixed(2)),
}, null, 2));
for (const row of [...baseline, ...candidate]) assert.ok(row.checksum > 0);
if (flags.includes("--assert-improvement")) {
  assert.ok(improvementPct >= 2, "single-copy optimization did not improve median packing throughput by at least 2%");
}
