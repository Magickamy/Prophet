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
    setTimeout,
    clearTimeout,
    数据转Uint8Array(value) {
      if (value instanceof Uint8Array) return value;
      if (value && typeof value.byteLength === "number" && typeof value.subarray === "function") return value;
      return new Uint8Array(value);
    },
    log() {},
  };
  const factory = vm.runInNewContext(
    grainSource + "\n" + queueSource + "\n({ create: 创建上行写入队列 })",
    context
  );
  return factory.create({
    获取写入器: options.getWriter,
    获取连接任务: options.getConnectionTask,
    释放写入器: options.releaseWriter,
    重试连接: options.retryConnection,
    关闭连接: options.closeConnection,
    名称: "upload-pipeline-test",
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

test("limits the upload pipeline to two outstanding writes and preserves FIFO call order", async () => {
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

  const queue = createQueue({ getWriter: () => writer });
  for (let id = 1; id <= 5; id++) queue.写入(chunk(id));
  await queue.等待空();

  assert.deepEqual(started, [1, 2, 3, 4, 5]);
  assert.equal(maxActive, 2);
  assert.equal(active, 0);

  const stats = queue.统计();
  assert.equal(stats.queuedChunks, 5);
  assert.equal(stats.queuedBytes, 5 * 64 * 1024);
  assert.equal(stats.batches, 5);
  assert.equal(stats.writeCount, 5);
  assert.equal(stats.maxPendingWrites, 2);
  assert.equal(stats.maxBatchBytes, 64 * 1024);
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


test("holds small follow-up frames briefly so the in-flight window can coalesce them", async () => {
  const writes = [];
  let releaseFirst;
  const writer = {
    write(data) {
      writes.push(data.byteLength);
      if (writes.length === 1) return new Promise(resolve => { releaseFirst = resolve; });
      return Promise.resolve();
    },
  };
  const queue = createQueue({ getWriter: () => writer });
  const smallChunk = () => new Uint8Array(4 * 1024);

  queue.写入(smallChunk());
  await waitFor(() => writes.length === 1, "first small write did not start");
  queue.写入(smallChunk());
  queue.写入(smallChunk());

  await waitFor(() => writes.length === 2, "coalesced follow-up write did not start");
  assert.equal(writes[1], 8 * 1024, "two 4 KiB frames should be coalesced after the bounded wait");

  releaseFirst();
  await queue.等待空();
  assert.equal(writes.length, 2);
});
