import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const workerPath = fileURLToPath(new URL("../../_worker.js", import.meta.url));
const workerSource = readFileSync(workerPath, "utf8");

function extractFunction(startMarker, endMarker) {
  const start = workerSource.indexOf(startMarker);
  assert.notEqual(start, -1, "missing function: " + startMarker);
  const end = workerSource.indexOf(endMarker, start);
  assert.notEqual(end, -1, "missing function boundary: " + startMarker);
  return workerSource.slice(start, end);
}

const grainSource = extractFunction(
  "function 创建Grain收纳器(",
  "\nfunction 创建上行Grain合包流"
);
const queueSource = extractFunction(
  "function 创建上行写入队列(",
  "\nfunction 创建下行Grain发送器"
);

function createQueue(options) {
  const context = {
    上行合包目标字节: 64 * 1024,
    上行队列最大字节: 16 * 1024 * 1024,
    上行队列最大条目: 4096,
    Uint8Array,
    ArrayBuffer,
    Promise,
    performance,
    创建WS延迟直方图() { return { count: 0, sum: 0, max: 0, buckets: [0,0,0,0,0,0,0,0,0] }; },
    记录WS延迟(histogram, value) { const ms = Math.max(0, Number(value) || 0); histogram.count++; histogram.sum += ms; histogram.max = Math.max(histogram.max, ms); const limits = [1,2,4,8,16,32,64,128]; let i=0; while(i<limits.length && ms>limits[i]) i++; histogram.buckets[i]++; },
    汇总WS延迟(histogram) { if (!histogram.count) return { count: 0, meanMs: 0, maxMs: 0, p95Ms: 0 }; const target=Math.ceil(histogram.count*.95); let n=0,p95=256; const limits=[1,2,4,8,16,32,64,128,256]; for(let i=0;i<histogram.buckets.length;i++){n+=histogram.buckets[i];if(n>=target){p95=limits[i];break;}} return { count: histogram.count, meanMs: histogram.sum/histogram.count, maxMs: histogram.max, p95Ms:p95 }; },
    setTimeout,
    clearTimeout,
    数据转Uint8Array(value) {
      if (value instanceof Uint8Array) return value;
      if (value && typeof value.byteLength === "number" && typeof value.subarray === "function") return value;
      return new Uint8Array(value);
    },
    log() {},
  };
  const timeoutSource = extractFunction(
    "const 默认连接参数 =",
    "\nfunction 创建上行写入队列("
  );
  const factory = vm.runInNewContext(
    timeoutSource + "\n" + grainSource + "\n" + queueSource + "\n({ create: 创建上行写入队列 })",
    context
  );
  return factory.create({
    获取写入器: options.getWriter,
    获取连接任务: options.getConnectionTask,
    释放写入器: options.releaseWriter,
    重试连接: options.retryConnection,
    关闭连接: options.closeConnection,
    名称: "upload-pipeline-test",
    启用诊断: options.diagnostics === true,
    连接参数: options.connectionParameters || (options.writeTimeoutMs ? { initialTimeoutMs: options.writeTimeoutMs, minTimeoutMs: options.writeTimeoutMs, maxTimeoutMs: options.writeTimeoutMs } : undefined),
  });
}

function chunk(id) {
  const value = new Uint8Array(64 * 1024);
  value[0] = id;
  return value;
}

async function waitFor(predicate, message) {
  const deadline = Date.now() + 2000;
  while (!predicate()) {
    if (Date.now() > deadline) throw new Error(message);
    await new Promise(resolve => setTimeout(resolve, 1));
  }
}

test("limits the upload pipeline to four outstanding writes and preserves FIFO call order", async () => {
  let active = 0;
  let maxActive = 0;
  const started = [];
  const writer = {
    write(data) {
      started.push(data[0]);
      active++;
      maxActive = Math.max(maxActive, active);
      return new Promise(resolve => setTimeout(() => {
        active--;
        resolve();
      }, 12));
    },
  };

  const queue = createQueue({ getWriter: () => writer, diagnostics: true });
  for (let id = 1; id <= 8; id++) queue.写入(chunk(id));
  await queue.等待空();

  assert.deepEqual(started, [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.equal(maxActive, 4);
  assert.equal(active, 0);

  const stats = queue.统计();
  assert.equal(stats.queuedChunks, 8);
  assert.equal(stats.queuedBytes, 8 * 64 * 1024);
  assert.equal(stats.batches, 8);
  assert.equal(stats.writeCount, 8);
  assert.equal(stats.maxPendingWrites, 4);
  assert.equal(stats.maxBatchBytes, 64 * 1024);
  assert.equal(stats.activeWriteBytes, 0);
  assert.ok(stats.maxActiveWriteBytes > 0);
  assert.equal(stats.writeLatency.count, 8);
  assert.ok(stats.writeLatency.p95Ms >= 1);
});


test("keeps telemetry allocations and active-byte accounting disabled by default", async () => {
  const writer = { write: () => Promise.resolve() };
  const queue = createQueue({ getWriter: () => writer });
  await queue.写入(chunk(31));
  await queue.等待空();
  const stats = queue.统计();
  assert.equal(stats.writeLatency, null);
  assert.equal(stats.activeWriteBytes, 0);
  assert.equal(stats.maxActiveWriteBytes, 0);
});

test("starts a second write when new data arrives while the first write is pending", async () => {
  let active = 0;
  let maxActive = 0;
  const started = [];
  const resolvers = [];
  const writer = {
    write(data) {
      started.push(data[0]);
      active++;
      maxActive = Math.max(maxActive, active);
      return new Promise(resolve => resolvers.push(() => {
        active--;
        resolve();
      }));
    },
  };

  const queue = createQueue({ getWriter: () => writer });
  queue.写入(chunk(10));
  await waitFor(() => started.length === 1, "first write did not start");

  queue.写入(chunk(11));
  await waitFor(() => started.length === 2, "second write was not pipelined");
  assert.equal(maxActive, 2);
  assert.deepEqual(started, [10, 11]);

  const idle = queue.等待空();
  resolvers[0]();
  await waitFor(() => resolvers.length === 2, "second write disappeared");
  resolvers[1]();
  await idle;
  assert.equal(active, 0);
});

test("retries rejected in-flight chunks once, in FIFO order, after reconnecting", async () => {
  const initialAttempts = [];
  const retried = [];
  let currentWriter = {
    write(data) {
      initialAttempts.push(data[0]);
      return Promise.reject(new Error("simulated stream failure"));
    },
    releaseLock() {},
  };
  let retryCount = 0;
  let closeCount = 0;
  const retryWriter = {
    write(data) {
      retried.push(data[0]);
      return Promise.resolve();
    },
  };

  const queue = createQueue({
    getWriter: () => currentWriter,
    releaseWriter() { currentWriter = null; },
    async retryConnection() {
      retryCount++;
      currentWriter = retryWriter;
    },
    closeConnection() { closeCount++; },
  });

  await Promise.all([
    queue.写入并等待(chunk(21)),
    queue.写入并等待(chunk(22)),
  ]);
  await queue.等待空();

  assert.deepEqual(initialAttempts, [21, 22]);
  assert.deepEqual(retried, [21, 22]);
  assert.equal(retryCount, 1);
  assert.equal(closeCount, 0);
});

test("does not retry a failed chunk marked non-retryable", async () => {
  let retryCount = 0;
  let closeCount = 0;
  const writer = {
    write() {
      return Promise.reject(new Error("non-retryable failure"));
    },
    releaseLock() {},
  };

  const queue = createQueue({
    getWriter: () => writer,
    async retryConnection() { retryCount++; },
    closeConnection() { closeCount++; },
  });

  queue.写入(chunk(31), false);
  await queue.等待空();

  assert.equal(retryCount, 0);
  assert.equal(closeCount, 1);
});

test("in-flight batches are not overwritten by later batches", async () => {
  const sent = [];
  let chain = Promise.resolve();
  // Like a real stream sink: serial, and reads the chunk only after some delay.
  const writer = {
    write(data) {
      chain = chain.then(() => new Promise(resolve => setTimeout(() => {
        sent.push(...data);
        resolve();
      }, 5)));
      return chain;
    },
  };
  const queue = createQueue({ getWriter: () => writer });
  const expected = [];
  for (let id = 1; id <= 40; id++) {
    const part = new Uint8Array(20 * 1024).fill(id);
    expected.push(...part);
    queue.写入(part);
  }
  await queue.等待空();

  assert.equal(sent.length, expected.length);
  const firstBad = sent.findIndex((byte, i) => byte !== expected[i]);
  assert.equal(firstBad, -1, "corrupted from byte " + firstBad);
});


test("merged grain batches retain independent buffers across subsequent batches", () => {
  const factory = vm.runInNewContext("(" + grainSource + ")", { Uint8Array, ArrayBuffer });
  const grain = factory(32, true);
  grain.收纳({ chunk: new Uint8Array(8).fill(1) });
  grain.收纳({ chunk: new Uint8Array(8).fill(2) });
  const first = grain.合包(32).chunk;
  assert.deepEqual(Array.from(first), [...Array(8).fill(1), ...Array(8).fill(2)]);

  grain.收纳({ chunk: new Uint8Array(8).fill(3) });
  grain.收纳({ chunk: new Uint8Array(8).fill(4) });
  const second = grain.合包(32).chunk;
  assert.deepEqual(Array.from(first), [...Array(8).fill(1), ...Array(8).fill(2)]);
  assert.deepEqual(Array.from(second), [...Array(8).fill(3), ...Array(8).fill(4)]);
  assert.notEqual(first.buffer, second.buffer);
});


test("closes a stalled upload instead of waiting forever or replaying uncertain bytes", async () => {
  let retryCount = 0;
  let closeCount = 0;
  const writer = {
    write() { return new Promise(() => {}); },
    releaseLock() {},
  };
  const queue = createQueue({
    getWriter: () => writer,
    writeTimeoutMs: 35,
    async retryConnection() { retryCount++; },
    closeConnection() { closeCount++; },
  });

  queue.写入(chunk(41));
  await queue.等待空();

  assert.equal(retryCount, 0, "a timed-out write must not be replayed because delivery is uncertain");
  assert.equal(closeCount, 1, "stalled remote writer must close the tunnel");
  assert.equal(queue.统计().writeCount, 0, "unresolved write must not be counted as completed");
});


test("adaptive upload timeout follows observed RTT and stays bounded", () => {
  const source = extractFunction("const 默认连接参数 =", "\nfunction 创建上行写入队列(");
  const calculate = vm.runInNewContext(source + "\n({ calculate: 计算上行写入超时, normalize: 规范化连接参数 })", { Math });
  assert.equal(calculate.calculate(null, 0), 15000);
  assert.equal(calculate.calculate(120, 60), 5000);
  assert.equal(calculate.calculate(6000, 3000), 18000);
  assert.equal(calculate.calculate(20000, 10000), 30000);
  const custom = calculate.normalize({ minTimeoutMs: 2000, initialTimeoutMs: 7000, maxTimeoutMs: 12000, rttMultiplier: 2, jitterFloorMs: 50 });
  assert.equal(calculate.calculate(null, 0, custom), 7000);
  assert.equal(calculate.calculate(1000, 1000, custom), 3000);
  assert.equal(calculate.calculate(10000, 5000, custom), 12000);
});

// ---- merge size follows write-pipeline capacity (real timers, generous thresholds) ----
async function feedAndMeasure({ writeMs, concurrency }) {
  const received = [];
  const writer = {
    write(data) {
      return new Promise(resolve => setTimeout(() => { received.push(Buffer.from(data)); resolve(); }, writeMs));
    },
  };
  const queue = createQueue({ getWriter: () => writer, connectionParameters: { maxConcurrentWrites: concurrency } });
  const chunks = 120;                       // 8 KiB every ~2 ms = ~4 MB/s
  for (let i = 0; i < chunks; i++) {
    queue.写入(new Uint8Array(8192).fill(i % 251 + 1));
    await new Promise(resolve => setTimeout(resolve, 2));
  }
  await queue.等待空();
  const stats = queue.统计();
  const all = Buffer.concat(received);
  let intact = all.length === chunks * 8192;
  for (let i = 0; intact && i < chunks; i++) intact = all[i * 8192] === i % 251 + 1 && all[i * 8192 + 8191] === i % 251 + 1;
  return { stats, intact };
}

test("slow writes that cannot carry the ingress rate merge up to 64 KiB, in order and intact", async () => {
  const { stats, intact } = await feedAndMeasure({ writeMs: 40, concurrency: 2 });
  assert.ok(intact, "payload must arrive complete and in FIFO order");
  assert.ok(stats.maxBatchBytes > 32 * 1024, "expected merged writes above 32 KiB, got " + stats.maxBatchBytes);
  assert.ok(stats.maxBatchBytes <= 64 * 1024);
});

test("fast writes keep the existing batch size cap", async () => {
  const { stats, intact } = await feedAndMeasure({ writeMs: 1, concurrency: 4 });
  assert.ok(intact, "payload must arrive complete and in FIFO order");
  assert.ok(stats.maxBatchBytes <= 32 * 1024, "fast writes must not merge beyond the rate-based target, got " + stats.maxBatchBytes);
});
