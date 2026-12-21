import { performance } from "node:perf_hooks";
import assert from "node:assert/strict";

const CAPACITY = 64 * 1024;
const READS = 600;
const ROUNDS = 5;

function run(reuse, chunkBytes) {
  let readBuffer = new ArrayBuffer(CAPACITY);
  let allocations = 1;
  let sentBytes = 0;
  let checksum = 0;
  const start = performance.now();

  for (let i = 0; i < READS; i++) {
    const value = new Uint8Array(readBuffer, 0, chunkBytes);
    value.fill((i % 251) + 1);
    // Model WebSocket.send's queued message snapshot. Both strategies pay
    // this same payload-copy cost; the experiment isolates BYOB read-buffer churn.
    const queuedMessage = value.slice();
    sentBytes += queuedMessage.byteLength;
    checksum = (checksum + queuedMessage[0] + queuedMessage[queuedMessage.length - 1]) >>> 0;
    if (reuse) {
      readBuffer = value.buffer.byteLength >= CAPACITY ? value.buffer : new ArrayBuffer(CAPACITY);
    } else {
      readBuffer = new ArrayBuffer(CAPACITY);
      allocations++;
    }
  }

  const elapsedMs = performance.now() - start;
  assert.ok(checksum > 0 && sentBytes === READS * chunkBytes);
  return { elapsedMs, allocations, allocatedMiB: allocations * CAPACITY / 1048576,
    readsPerSec: READS / (elapsedMs / 1000), checksum };
}

for (const chunkBytes of [32 * 1024, 48 * 1024, 64 * 1024]) {
  const baseline = [], candidate = [];
  for (let round = 0; round < ROUNDS; round++) {
    baseline.push(run(false, chunkBytes));
    candidate.push(run(true, chunkBytes));
  }
  const median = values => values.sort((a, b) => a - b)[Math.floor(values.length / 2)];
  const baseAlloc = median(baseline.map(x => x.allocatedMiB));
  const nextAlloc = median(candidate.map(x => x.allocatedMiB));
  const baseRate = median(baseline.map(x => x.readsPerSec));
  const nextRate = median(candidate.map(x => x.readsPerSec));
  console.log(JSON.stringify({
    chunkKiB: chunkBytes / 1024,
    baselineBufferAllocations: median(baseline.map(x => x.allocations)),
    candidateBufferAllocations: median(candidate.map(x => x.allocations)),
    allocatedMiBBefore: Number(baseAlloc.toFixed(2)),
    allocatedMiBAfter: Number(nextAlloc.toFixed(2)),
    allocationReductionPct: Number(((1 - nextAlloc / baseAlloc) * 100).toFixed(1)),
    readsPerSecBefore: Math.round(baseRate),
    readsPerSecAfter: Math.round(nextRate),
    throughputDeltaPct: Number(((nextRate / baseRate - 1) * 100).toFixed(1))
  }));
}
