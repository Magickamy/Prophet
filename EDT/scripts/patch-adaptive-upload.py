from pathlib import Path

worker_path = Path("_worker.js")
source = worker_path.read_text(encoding="utf-8")

def replace_once(old, new, expected=1):
    global source
    count = source.count(old)
    if count != expected:
        raise SystemExit(f"Expected {expected} occurrence(s), found {count}: {old[:90]!r}")
    source = source.replace(old, new)

replace_once(
    "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列' }) {",
    "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 获取当前时间 = () => typeof performance !== 'undefined' && typeof performance.now === 'function' ? performance.now() : Date.now() }) {"
)
replace_once(
"""	let 最近入队时间 = 0, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;
	const 更新合包目标 = (chunkBytes, now) => {
		if (最近入队时间) {
			const elapsed = Math.max(1, now - 最近入队时间);
			const sampleRate = elapsed > 8 ? 0 : chunkBytes / elapsed;
			入站速率EWMA = 入站速率EWMA ? 入站速率EWMA * 0.65 + sampleRate * 0.35 : sampleRate;
		}
		最近入队时间 = now;
		const averageWriteMs = metrics.writeCount ? metrics.writeDurationMs / metrics.writeCount : 0;
		if (averageWriteMs >= 8) 当前合包目标 = 合包目标最小字节;
		else if (averageWriteMs >= 3 || 入站速率EWMA < 2048) 当前合包目标 = 合包目标最小字节;
		else if (入站速率EWMA < 8192) 当前合包目标 = 合包目标中间字节;
		else 当前合包目标 = 上行合包目标字节;
	};""",
"""	let 最近入队时间 = null, 入站速率EWMA = 0, 当前合包目标 = 合包目标最小字节;
	const 更新合包目标 = (chunkBytes, now) => {
		if (最近入队时间 !== null) {
			const elapsed = Math.max(0.25, now - 最近入队时间);
			const sampleRate = chunkBytes / elapsed;
			入站速率EWMA = 入站速率EWMA ? 入站速率EWMA * 0.75 + sampleRate * 0.25 : sampleRate;
		}
		最近入队时间 = now;
		const writeLatencyMs = metrics.writeLatencyEwmaMs;
		if (writeLatencyMs >= 8) 当前合包目标 = 合包目标最小字节;
		else if (writeLatencyMs >= 3 || 入站速率EWMA < 2048) 当前合包目标 = 合包目标最小字节;
		else if (入站速率EWMA < 8192) 当前合包目标 = 合包目标中间字节;
		else 当前合包目标 = 上行合包目标字节;
	};"""
);
replace_once(
    "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };",
    "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, writeLatencyEwmaMs: 0, maxWriteDurationMs: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };"
);
replace_once("\t\t\tconst writeStartedAt = Date.now();", "\t\t\tconst writeStartedAt = 获取当前时间();");
replace_once(
"""						const elapsed = Date.now() - writeStartedAt;
						metrics.writeCount++;
						metrics.writeDurationMs += elapsed;
						metrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);""",
"""						const elapsed = Math.max(0, 获取当前时间() - writeStartedAt);
						metrics.writeCount++;
						metrics.writeDurationMs += elapsed;
						metrics.writeLatencyEwmaMs = metrics.writeCount === 1 ? elapsed : metrics.writeLatencyEwmaMs * 0.75 + elapsed * 0.25;
						metrics.maxWriteDurationMs = Math.max(metrics.maxWriteDurationMs, elapsed);""",
expected=2
);
replace_once("更新合包目标(chunk.byteLength, Date.now());", "更新合包目标(chunk.byteLength, 获取当前时间());");
replace_once("统计() { return { ...metrics }; },", "统计() { return { ...metrics, adaptiveBatchBytes: 当前合包目标, ingressBytesPerMs: 入站速率EWMA }; },");
worker_path.write_text(source, encoding="utf-8")

test_path = Path("EDT/scripts/test-upload-pipeline.mjs")
test_source = test_path.read_text(encoding="utf-8")
needle = '    名称: "upload-pipeline-test",'
if test_source.count(needle) != 1:
    raise SystemExit("test factory anchor mismatch")
test_source = test_source.replace(needle, needle + '\n    获取当前时间: options.now,')
test_source += """

test("adaptive batching recovers from idle gaps and follows a later sustained burst", async () => {
  let now = 0;
  const writer = { write() { return Promise.resolve(); } };
  const queue = createQueue({ getWriter: () => writer, now: () => now });

  for (let i = 0; i < 6; i++) {
    now += 20;
    queue.写入(new Uint8Array(1024));
  }
  assert.equal(queue.统计().adaptiveBatchBytes, 16 * 1024);

  for (let i = 0; i < 6; i++) {
    now += 0.05;
    queue.写入(new Uint8Array(1024));
  }
  assert.equal(queue.统计().adaptiveBatchBytes, 64 * 1024);
  assert.ok(queue.统计().ingressBytesPerMs > 8192);
  await queue.等待空();
});
"""
test_path.write_text(test_source, encoding="utf-8")
