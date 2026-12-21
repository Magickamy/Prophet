from pathlib import Path

worker = Path("_worker.js")
source = worker.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "const WS发送积压高水位字节 = 8 * 1024 * 1024, WS发送积压低水位字节 = 4 * 1024 * 1024;",
    """const WS发送积压高水位字节 = 8 * 1024 * 1024, WS发送积压低水位字节 = 4 * 1024 * 1024;
function 创建WS延迟直方图() { return { count: 0, sum: 0, max: 0, buckets: [0, 0, 0, 0, 0, 0, 0, 0, 0] }; }
function 记录WS延迟(histogram, value) { if (!histogram) return; const ms = Math.max(0, Number(value) || 0); histogram.count++; histogram.sum += ms; histogram.max = Math.max(histogram.max, ms); const limits = [1, 2, 4, 8, 16, 32, 64, 128]; let i = 0; while (i < limits.length && ms > limits[i]) i++; histogram.buckets[i]++; }
function 汇总WS延迟(histogram) { if (!histogram || !histogram.count) return { count: 0, meanMs: 0, maxMs: 0, p95Ms: 0 }; const target = Math.ceil(histogram.count * 0.95); let cumulative = 0, p95 = 256; const limits = [1, 2, 4, 8, 16, 32, 64, 128, 256]; for (let i = 0; i < histogram.buckets.length; i++) { cumulative += histogram.buckets[i]; if (cumulative >= target) { p95 = limits[i]; break; } } return { count: histogram.count, meanMs: Number((histogram.sum / histogram.count).toFixed(3)), maxMs: Number(histogram.max.toFixed(3)), p95Ms: p95 }; }""",
    "latency histogram helpers"
)
replace_once(
    "let remoteConnWrapper = { socket: null, connectingPromise: null, retryConnect: null, downlinkDrain: Promise.resolve() };",
    "const WS下行统计 = { waitCount: 0, waitMs: 0, maxWaitMs: 0, maxBufferedAmount: 0, waitLatency: 创建WS延迟直方图() };\\n\\tlet remoteConnWrapper = { socket: null, connectingPromise: null, retryConnect: null, downlinkDrain: Promise.resolve(), wsDiagnostics: WS下行统计 };",
    "per-session downlink stats"
)
replace_once(
    "const WS接收统计 = { frames: 0, bytes: 0, maxFrameBytes: 0, peakQueuedBytes: 0, peakQueuedFrames: 0, queueWaitMs: 0, maxQueueWaitMs: 0, processingMs: 0, maxProcessingMs: 0 };",
    "const WS接收统计 = { frames: 0, bytes: 0, maxFrameBytes: 0, peakQueuedBytes: 0, peakQueuedFrames: 0, queueWaitMs: 0, maxQueueWaitMs: 0, processingMs: 0, maxProcessingMs: 0 };\\n\\tconst WS队列等待延迟 = 创建WS延迟直方图(), WS处理延迟 = 创建WS延迟直方图();",
    "per-session queue histograms"
)
replace_once(
    "const diagnosticRecord = {\\n\\t\\t\\tkind,\\n\\t\\t\\t...WS接收统计,\\n\\t\\t\\tupload: 上行写入队列.统计(),",
    "const diagnosticRecord = {\\n\\t\\t\\tkind,\\n\\t\\t\\t...WS接收统计,\\n\\t\\t\\tlatency: { queueWait: 汇总WS延迟(WS队列等待延迟), processing: 汇总WS延迟(WS处理延迟) },\\n\\t\\t\\tdownlink: { ...WS下行统计, waitLatency: 汇总WS延迟(WS下行统计.waitLatency) },\\n\\t\\t\\tupload: 上行写入队列.统计(),",
    "progress snapshot fields"
)
replace_once("const enqueuedAt = Date.now();", "const enqueuedAt = performance.now();", "enqueue high-resolution timestamp")
replace_once(
    "const queueWait = Date.now() - enqueuedAt;\\n\\t\\t\\tWS接收统计.queueWaitMs += queueWait;",
    "const queueWait = performance.now() - enqueuedAt;\\n\\t\\t\\tWS接收统计.queueWaitMs += queueWait;\\n\\t\\t\\t记录WS延迟(WS队列等待延迟, queueWait);",
    "queue wait sampling"
)
replace_once("const processingStartedAt = Date.now();", "const processingStartedAt = performance.now();", "processing high-resolution timestamp")
replace_once(
    "const elapsed = Date.now() - processingStartedAt;\\n\\t\\t\\t\\tWS接收统计.processingMs += elapsed;",
    "const elapsed = performance.now() - processingStartedAt;\\n\\t\\t\\t\\tWS接收统计.processingMs += elapsed;\\n\\t\\t\\t\\t记录WS延迟(WS处理延迟, elapsed);",
    "processing sampling"
)
replace_once(
    "const diagnosticRecord = { ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };",
    "const diagnosticRecord = { ...WS接收统计, latency: { queueWait: 汇总WS延迟(WS队列等待延迟), processing: 汇总WS延迟(WS处理延迟) }, downlink: { ...WS下行统计, waitLatency: 汇总WS延迟(WS下行统计.waitLatency) }, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };",
    "final diagnostic fields"
)
replace_once(
    "async function WebSocket发送并等待(webSocket, payload) {\\n\\tif (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {\\n\\t\\tconst 开始等待时间 = Date.now();",
    "async function WebSocket发送并等待(webSocket, payload, diagnostics = null) {\\n\\tif (typeof webSocket.bufferedAmount === 'number' && diagnostics) diagnostics.maxBufferedAmount = Math.max(diagnostics.maxBufferedAmount, webSocket.bufferedAmount);\\n\\tif (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {\\n\\t\\tconst 开始等待时间 = performance.now();\\n\\t\\tif (diagnostics) diagnostics.waitCount++;",
    "WebSocket send wait instrumentation"
)
replace_once("if (Date.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');",
             "if (performance.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');",
             "WebSocket wait precision")
replace_once(
    "\\t\\tif (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');\\n\\t}\\n\\tconst sendResult = webSocket.send(payload);",
    "\\t\\tif (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');\\n\\t\\tconst waitMs = performance.now() - 开始等待时间;\\n\\t\\tif (diagnostics) { diagnostics.waitMs += waitMs; diagnostics.maxWaitMs = Math.max(diagnostics.maxWaitMs, waitMs); 记录WS延迟(diagnostics.waitLatency, waitMs); }\\n\\t}\\n\\tconst sendResult = webSocket.send(payload);",
    "WebSocket wait summary"
)
replace_once(
    "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };",
    "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, activeWriteBytes: 0, maxActiveWriteBytes: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };\\n\\tconst writeLatency = 创建WS延迟直方图();",
    "upload metrics"
)
replace_once(
    "const writeStartedAt = Date.now();\\n\\t\\t\\tlet writePromise;",
    "const writeStartedAt = performance.now();\\n\\t\\t\\tmetrics.activeWriteBytes += item.chunk.byteLength;\\n\\t\\t\\tmetrics.maxActiveWriteBytes = Math.max(metrics.maxActiveWriteBytes, metrics.activeWriteBytes);\\n\\t\\t\\tlet writePromise;",
    "upload active write accounting"
)
write_timing = "const elapsed = Date.now() - writeStartedAt;\\n\\t\\t\\t\\t\\t\\tmetrics.writeCount++;"
write_replacement = "const elapsed = performance.now() - writeStartedAt;\\n\\t\\t\\t\\t\\t\\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);\\n\\t\\t\\t\\t\\t\\t记录WS延迟(writeLatency, elapsed);\\n\\t\\t\\t\\t\\t\\tmetrics.writeCount++;"
if source.count(write_timing) != 2:
    raise SystemExit(f"upload write timing: expected 2 matches, found {source.count(write_timing)}")
source = source.replace(write_timing, write_replacement)
replace_once("统计() { return { ...metrics }; },", "统计() { return { ...metrics, writeLatency: 汇总WS延迟(writeLatency) }; },", "upload latency summary")
replace_once(
    "const 下行发送器 = 创建下行Grain发送器(webSocket, header, 当前连接仍有效);",
    "const 下行发送器 = 创建下行Grain发送器(webSocket, header, 当前连接仍有效, remoteConnWrapper?.wsDiagnostics || null);",
    "downlink diagnostics wiring"
)
replace_once(
    "function 创建下行Grain发送器(webSocket, headerData = null, isActive = null) {",
    "function 创建下行Grain发送器(webSocket, headerData = null, isActive = null, diagnostics = null) {",
    "downlink sender diagnostics parameter"
)
replace_once("await WebSocket发送并等待(webSocket, chunk);", "await WebSocket发送并等待(webSocket, chunk, diagnostics);", "downlink send instrumentation")

worker.write_text(source, encoding="utf-8")
print("Instrumented Worker source.")
