// Exploratory BYOB ownership benchmark. No Worker code is changed by this script.
// Compares the current small-read value.slice() strategy with a fresh 64 KiB
// owned read buffer per read. The consumer retains chunks until a 32 KiB flush.
import { performance } from "node:perf_hooks";
import assert from "node:assert/strict";

const READ_CAP = 64 * 1024;
const PACKET_CAP = 32 * 1024;
const READS = 600;
const ROUNDS = 3;

function run(mode, chunkBytes) {
  const reusable = new ArrayBuffer(READ_CAP);
  let allocatedBytes = 0;
  let copiedBytes = 0;
  let checksum = 0;
  let pending = [];
  let pendingBytes = 0;
  const started = performance.now();

  const consume = () => {
    if (!pending.length) return;
    if (pending.length === 1) {
      const view = pending[0];
      checksum = (checksum + view[0] + view[view.byteLength - 1]) >>> 0;
    } else {
      const packed = new Uint8Array(pendingBytes);
      let offset = 0;
      for (const view of pending) {
        packed.set(view, offset);
        offset += view.byteLength;
      }
      copiedBytes += packed.byteLength;
      checksum = (checksum + packed[0] + packed[packed.byteLength - 1]) >>> 0;
    }
    pending = [];
    pendingBytes = 0;
  };

  for (let i = 0; i < READS; i++) {
    const buffer = mode === "slice" ? reusable : new ArrayBuffer(READ_CAP);
    if (mode === "owned") allocatedBytes += READ_CAP;
    const source = new Uint8Array(buffer, 0, chunkBytes);
    source.fill((i % 251) + 1);
    const retained = mode === "slice" ? source.slice() : source;
    if (mode === "slice") {
      allocatedBytes += chunkBytes;
      copiedBytes += chunkBytes;
    }
    pending.push(retained);
    pendingBytes += retained.byteLength;
    if (pendingBytes >= PACKET_CAP || pending.length >= 128) consume();
  }
  consume();
  const elapsedMs = performance.now() - started;
  assert.ok(checksum > 0, "benchmark data was not consumed");
  return { elapsedMs, readsPerSec: READS / (elapsedMs / 1000), allocatedMiB: allocatedBytes / 1048576,
    copiedMiB: copiedBytes / 1048576, checksum };
}

const sizes = [1024, 4096, 16384, 30000];
for (const size of sizes) {
  const results = { slice: [], owned: [] };
  for (let round = 0; round < ROUNDS; round++) {
    results.slice.push(run("slice", size));
    results.owned.push(run("owned", size));
  }
  const median = values => values.sort((a, b) => a - b)[Math.floor(values.length / 2)];
  const sliceRate = median(results.slice.map(x => x.readsPerSec));
  const ownedRate = median(results.owned.map(x => x.readsPerSec));
  const sliceAlloc = median(results.slice.map(x => x.allocatedMiB));
  const ownedAlloc = median(results.owned.map(x => x.allocatedMiB));
  const sliceCopy = median(results.slice.map(x => x.copiedMiB));
  const ownedCopy = median(results.owned.map(x => x.copiedMiB));
  console.log(JSON.stringify({ chunkKiB: size / 1024, sliceReadsPerSec: Math.round(sliceRate),
    ownedReadsPerSec: Math.round(ownedRate), ownedVsSlicePct: Number(((ownedRate / sliceRate - 1) * 100).toFixed(1)),
    sliceAllocatedMiB: Number(sliceAlloc.toFixed(1)), ownedAllocatedMiB: Number(ownedAlloc.toFixed(1)),
    sliceCopiedMiB: Number(sliceCopy.toFixed(1)), ownedCopiedMiB: Number(ownedCopy.toFixed(1)) }));
}
