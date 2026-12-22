const fs = require("node:fs");
const workerPath = "_worker.js";
const testPath = "EDT/scripts/test-upload-pipeline.mjs";
let worker = fs.readFileSync(workerPath, "utf8");
let tests = fs.readFileSync(testPath, "utf8");

const helper = "function 计算上行写入超时(srtt, rttvar, fallback = 15000) {\n\tconst minimum = Math.min(5000, Math.max(1, Number(fallback) || 15000));\n\tif (!(Number(srtt) > 0)) return Math.max(minimum, Number(fallback) || 15000);\n\tconst estimate = Math.ceil(Number(srtt) + Math.max(100, 4 * Math.max(0, Number(rttvar) || 0)));\n\treturn Math.min(30000, Math.max(minimum, estimate));\n}\n\n";
if (!worker.includes("function 计算上行写入超时(")) {
  const marker = "function 创建上行写入队列(";
  if (!worker.includes(marker)) throw new Error("Upload queue function not found");
  worker = worker.replace(marker, helper + marker);
}

const estimatorMarker = "\tconst writeLatency = 启用诊断 ? 创建WS延迟直方图() : null;";
if (!worker.includes(estimatorMarker)) throw new Error("Write latency estimator insertion point not found");
if (!worker.includes("let 写入往返估计 = null, 写入抖动估计 = 0;")) {
  worker = worker.replace(estimatorMarker, estimatorMarker + "\n\tlet 写入往返估计 = null, 写入抖动估计 = 0;");
}

const successMarker = "\t\t\t\t() => {\n\t\t\t\t\tconst elapsed = performance.now() - writeStartedAt;";
const successReplacement = successMarker + "\n\t\t\t\t\tif (写入往返估计 === null) {\n\t\t\t\t\t\t写入往返估计 = elapsed;\n\t\t\t\t\t\t写入抖动估计 = elapsed / 2;\n\t\t\t\t\t} else {\n\t\t\t\t\t\t写入抖动估计 = 0.75 * 写入抖动估计 + 0.25 * Math.abs(写入往返估计 - elapsed);\n\t\t\t\t\t\t写入往返估计 = 0.875 * 写入往返估计 + 0.125 * elapsed;\n\t\t\t\t\t}";
if (!worker.includes(successReplacement)) {
  if (!worker.includes(successMarker)) throw new Error("Successful write estimator insertion point not found");
  worker = worker.replace(successMarker, successReplacement);
}

const entryMarker = "const trackedWrite = writePromise.then(";
if (!worker.includes("const entry = { item, promise: null };")) {
  if (!worker.includes(entryMarker)) throw new Error("Write entry insertion point not found");
  worker = worker.replace(entryMarker, "const entry = { item, promise: null };\n\t\t\t" + entryMarker);
}
const oldEntry = "const entry = {\n\t\t\t\titem,\n\t\t\t\tpromise: Promise.race([trackedWrite, timeout]).finally(() => clearTimeout(writeTimeout))\n\t\t\t};";
const newEntry = "entry.promise = Promise.race([trackedWrite, timeout]).finally(() => clearTimeout(writeTimeout));";
if (worker.includes(oldEntry)) worker = worker.replace(oldEntry, newEntry);

const timeoutMarker = "\t\t\tlet writeTimeout;\n\t\t\tconst timeout = new Promise(resolve => {\n\t\t\t\twriteTimeout = setTimeout(() => resolve({\n\t\t\t\t\tentry,\n\t\t\t\t\tok: false,\n\t\t\t\t\terror: Object.assign(new Error(名称 + ': remote write stalled for ' + 写入超时毫秒 + 'ms'), { isWriteTimeout: true })\n\t\t\t\t}), 写入超时毫秒);\n\t\t\t});";
const timeoutReplacement = "\t\t\tconst 当前写入超时 = 计算上行写入超时(写入往返估计, 写入抖动估计, 写入超时毫秒);\n" + timeoutMarker.replace("\t\t\tlet writeTimeout;\n", "").replace("写入超时毫秒 + 'ms'", "当前写入超时 + 'ms'").replace("}), 写入超时毫秒);", "}), 当前写入超时);");
if (!worker.includes(timeoutReplacement)) {
  if (!worker.includes(timeoutMarker)) throw new Error("Write timeout block not found");
  worker = worker.replace(timeoutMarker, timeoutReplacement);
}

const oldWindow = "while (pending.length < 2 && !grain.为空 && !closed)";
if (worker.includes(oldWindow)) worker = worker.replace(oldWindow, "while (pending.length < 4 && !grain.为空 && !closed)");
else if (!worker.includes("while (pending.length < 4 && !grain.为空 && !closed)")) throw new Error("Upload write window not found");

if (!tests.includes("assert.equal(maxActive, 4);")) {
  tests = tests.replace("limits the upload pipeline to two outstanding writes", "limits the upload pipeline to four outstanding writes");
  tests = tests.replace("for (let id = 1; id <= 5; id++) queue.写入(chunk(id));", "for (let id = 1; id <= 8; id++) queue.写入(chunk(id));");
  tests = tests.replace("assert.deepEqual(started, [1, 2, 3, 4, 5]);", "assert.deepEqual(started, [1, 2, 3, 4, 5, 6, 7, 8]);");
  tests = tests.replace("assert.equal(maxActive, 2);", "assert.equal(maxActive, 4);");
  tests = tests.replace("assert.equal(stats.queuedChunks, 5);", "assert.equal(stats.queuedChunks, 8);");
  tests = tests.replace("assert.equal(stats.queuedBytes, 5 * 64 * 1024);", "assert.equal(stats.queuedBytes, 8 * 64 * 1024);");
  tests = tests.replace("assert.equal(stats.batches, 5);", "assert.equal(stats.batches, 8);");
  tests = tests.replace("assert.equal(stats.writeCount, 5);", "assert.equal(stats.writeCount, 8);");
  tests = tests.replace("assert.equal(stats.maxPendingWrites, 2);", "assert.equal(stats.maxPendingWrites, 4);");
  tests = tests.replace("assert.equal(stats.writeLatency.count, 5);", "assert.equal(stats.writeLatency.count, 8);");
}
if (!tests.includes("adaptive upload timeout follows observed RTT")) {
  tests += "\n\ntest(\"adaptive upload timeout follows observed RTT and stays bounded\", () => {\n  const source = extractFunction(\"function 计算上行写入超时(\", \"\\nfunction 创建上行写入队列(\");\n  const calculate = vm.runInNewContext(source + \"\\n计算上行写入超时\", { Math });\n  assert.equal(calculate(null, 0, 15000), 15000);\n  assert.equal(calculate(120, 60, 15000), 5000);\n  assert.equal(calculate(6000, 3000, 15000), 18000);\n  assert.equal(calculate(20000, 10000, 15000), 30000);\n});\n";
}


if (!tests.includes("const timeoutSource = extractFunction(")) {
  const oldFactory = '  const factory = vm.runInNewContext(\n    grainSource + "\\n" + queueSource + "\\n({ create: 创建上行写入队列 })",\n    context\n  );';
  const newFactory = [
    '  const timeoutSource = extractFunction(',
    '    "function 计算上行写入超时(",',
    '    "\\nfunction 创建上行写入队列("',
    '  );',
    '  const factory = vm.runInNewContext(',
    '    timeoutSource + "\\n" + grainSource + "\\n" + queueSource + "\\n({ create: 创建上行写入队列 })",',
    '    context',
    '  );'
  ].join("\n");
  if (!tests.includes(oldFactory)) throw new Error("Upload test factory not found");
  tests = tests.replace(oldFactory, newFactory);
}

fs.writeFileSync(workerPath, worker);
fs.writeFileSync(testPath, tests);
console.log("Applied adaptive write timeout and four in-flight upload writes.");
