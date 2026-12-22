const fs = require("node:fs");

const workerPath = "_worker.js";
const testPath = "EDT/scripts/test-upload-pipeline.mjs";
let worker = fs.readFileSync(workerPath, "utf8");
let tests = fs.readFileSync(testPath, "utf8");

const oldSignature = "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false }) {";
const newSignature = "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false, 写入超时毫秒 = 15000 }) {";
if (worker.includes(oldSignature)) worker = worker.replace(oldSignature, newSignature);
else if (!worker.includes(newSignature)) throw new Error("Upload queue signature not found");

const oldBlock = `\t\t\tconst entry = {
\t\t\t\titem,
\t\t\t\tpromise: writePromise.then(
\t\t\t\t\t() => {
\t\t\t\t\t\tconst elapsed = performance.now() - writeStartedAt;
\t\t\t\t\t\tif (启用诊断) {
\t\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);
\t\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);
\t\t\t\t\t\t}
\t\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\t\treturn { entry, ok: true };
\t\t\t\t\t},
\t\t\t\t\terror => {
\t\t\t\t\t\tconst elapsed = performance.now() - writeStartedAt;
\t\t\t\t\t\tif (启用诊断) {
\t\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);
\t\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);
\t\t\t\t\t\t}
\t\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\t\treturn { entry, ok: false, error };
\t\t\t\t\t}
\t\t\t\t)
\t\t\t};`;
const newBlock = `\t\t\tconst trackedWrite = writePromise.then(
\t\t\t\t() => {
\t\t\t\t\tconst elapsed = performance.now() - writeStartedAt;
\t\t\t\t\tif (启用诊断) {
\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);
\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);
\t\t\t\t\t}
\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\treturn { entry, ok: true };
\t\t\t\t},
\t\t\t\terror => {
\t\t\t\t\tconst elapsed = performance.now() - writeStartedAt;
\t\t\t\t\tif (启用诊断) {
\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);
\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);
\t\t\t\t\t}
\t\t\t\t\tmetrics.writeCount++;
\t\t\t\t\tmetrics.writeDurationMs += elapsed;
\t\t\t\t\tmetrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);
\t\t\t\t\treturn { entry, ok: false, error };
\t\t\t\t}
\t\t\t);
\t\t\tlet writeTimeout;
\t\t\tconst timeout = new Promise(resolve => {
\t\t\t\twriteTimeout = setTimeout(() => resolve({
\t\t\t\t\tentry,
\t\t\t\t\tok: false,
\t\t\t\t\terror: Object.assign(new Error(名称 + ': remote write stalled for ' + 写入超时毫秒 + 'ms'), { isWriteTimeout: true })
\t\t\t\t}), 写入超时毫秒);
\t\t\t});
\t\t\tconst entry = {
\t\t\t\titem,
\t\t\t\tpromise: Promise.race([trackedWrite, timeout]).finally(() => clearTimeout(writeTimeout))
\t\t\t};`;
if (worker.includes(oldBlock)) worker = worker.replace(oldBlock, newBlock);
else if (!worker.includes("Promise.race([trackedWrite, timeout])")) throw new Error("Upload write tracking block not found");
const oldGuard = "\t\t\t\tconst writeError = outcomes.find(outcome => !outcome.ok).error;\n\t\t\t\tif (closed) break;";
const newGuard = "\t\t\t\tconst writeError = outcomes.find(outcome => !outcome.ok).error;\n\t\t\t\tif (writeError?.isWriteTimeout) throw writeError;\n\t\t\t\tif (closed) break;";
if (worker.includes(oldGuard)) worker = worker.replace(oldGuard, newGuard);
else if (!worker.includes("if (writeError?.isWriteTimeout) throw writeError;")) throw new Error("Write timeout retry guard not found");

const factoryLine = "    启用诊断: options.diagnostics === true,";
if (tests.includes(factoryLine) && !tests.includes("写入超时毫秒: options.writeTimeoutMs")) {
  tests = tests.replace(factoryLine, factoryLine + "\n    写入超时毫秒: options.writeTimeoutMs ?? 15000,");
}
if (!tests.includes("closes a stalled upload instead of waiting forever")) {
  tests += `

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
`;
}
fs.writeFileSync(workerPath, worker);
fs.writeFileSync(testPath, tests);
console.log("Applied 15-second stalled-write watchdog and regression test.");

// CI trigger: watchdog patch remains idempotent.
