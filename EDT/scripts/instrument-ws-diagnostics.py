from pathlib import Path

worker = Path("_worker.js")
source = worker.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global source
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    source = source.replace(old, new, 1)

def replace_all(old, new, expected, label):
    global source
    if new in source and old not in source:
        return
    count = source.count(old)
    if count != expected:
        raise SystemExit(f"{label}: expected {expected} source matches, found {count}")
    source = source.replace(old, new)

# First install the diagnostics instrumentation on an uninstrumented source.
if "function 创建WS延迟直方图()" not in source:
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
        "const WS下行统计 = { waitCount: 0, waitMs: 0, maxWaitMs: 0, maxBufferedAmount: 0, waitLatency: 创建WS延迟直方图() };\n\tlet remoteConnWrapper = { socket: null, connectingPromise: null, retryConnect: null, downlinkDrain: Promise.resolve(), wsDiagnostics: WS下行统计 };",
        "per-session downlink stats"
    )
    replace_once(
        "const WS接收统计 = { frames: 0, bytes: 0, maxFrameBytes: 0, peakQueuedBytes: 0, peakQueuedFrames: 0, queueWaitMs: 0, maxQueueWaitMs: 0, processingMs: 0, maxProcessingMs: 0 };",
        "const WS接收统计 = { frames: 0, bytes: 0, maxFrameBytes: 0, peakQueuedBytes: 0, peakQueuedFrames: 0, queueWaitMs: 0, maxQueueWaitMs: 0, processingMs: 0, maxProcessingMs: 0 };\n\tconst WS队列等待延迟 = 创建WS延迟直方图(), WS处理延迟 = 创建WS延迟直方图();",
        "per-session queue histograms"
    )
    replace_once("const enqueuedAt = Date.now();", "const enqueuedAt = performance.now();", "enqueue timestamp")
    replace_once(
        "const queueWait = Date.now() - enqueuedAt;\n\t\t\tWS接收统计.queueWaitMs += queueWait;",
        "const queueWait = performance.now() - enqueuedAt;\n\t\t\tWS接收统计.queueWaitMs += queueWait;\n\t\t\t记录WS延迟(WS队列等待延迟, queueWait);",
        "queue wait timing"
    )
    replace_once("const processingStartedAt = Date.now();", "const processingStartedAt = performance.now();", "processing timestamp")
    replace_once(
        "const elapsed = Date.now() - processingStartedAt;\n\t\t\t\tWS接收统计.processingMs += elapsed;",
        "const elapsed = performance.now() - processingStartedAt;\n\t\t\t\tWS接收统计.processingMs += elapsed;\n\t\t\t\t记录WS延迟(WS处理延迟, elapsed);",
        "processing timing"
    )
    replace_once(
        "async function WebSocket发送并等待(webSocket, payload) {",
        "async function WebSocket发送并等待(webSocket, payload, diagnostics = null) {",
        "send helper signature"
    )
    replace_once(
        "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };",
        "const metrics = { queuedBytes: 0, queuedChunks: 0, batches: 0, batchBytes: 0, maxBatchBytes: 0, maxPendingWrites: 0, writeCount: 0, writeDurationMs: 0, maxWriteDurationMs: 0, activeWriteBytes: 0, maxActiveWriteBytes: 0, retries: 0, peakQueueBytes: 0, peakQueueItems: 0 };\n\tconst writeLatency = 创建WS延迟直方图();",
        "upload metrics"
    )
    replace_once(
        "const writeStartedAt = Date.now();\n\t\t\tlet writePromise;",
        "const writeStartedAt = performance.now();\n\t\t\tmetrics.activeWriteBytes += item.chunk.byteLength;\n\t\t\tmetrics.maxActiveWriteBytes = Math.max(metrics.maxActiveWriteBytes, metrics.activeWriteBytes);\n\t\t\tlet writePromise;",
        "upload write start"
    )
    old_timing = "const elapsed = Date.now() - writeStartedAt;\n\t\t\t\t\t\tmetrics.writeCount++;"
    new_timing = "const elapsed = performance.now() - writeStartedAt;\n\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);\n\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);\n\t\t\t\t\t\tmetrics.writeCount++;"
    if source.count(old_timing) != 2:
        raise SystemExit(f"upload write timing: expected 2 matches, found {source.count(old_timing)}")
    source = source.replace(old_timing, new_timing)
    replace_once("统计() { return { ...metrics }; },", "统计() { return { ...metrics, writeLatency: 汇总WS延迟(writeLatency) }; },", "upload stats")
    replace_once(
        "const 下行发送器 = 创建下行Grain发送器(webSocket, header, 当前连接仍有效);",
        "const 下行发送器 = 创建下行Grain发送器(webSocket, header, 当前连接仍有效, remoteConnWrapper?.wsDiagnostics || null);",
        "downlink sender wiring"
    )
    replace_once(
        "function 创建下行Grain发送器(webSocket, headerData = null, isActive = null) {",
        "function 创建下行Grain发送器(webSocket, headerData = null, isActive = null, diagnostics = null) {",
        "downlink sender signature"
    )
    replace_once("await WebSocket发送并等待(webSocket, chunk);", "await WebSocket发送并等待(webSocket, chunk, diagnostics);", "downlink send")
    replace_once(
        "if (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {",
        "if (typeof webSocket.bufferedAmount === 'number' && diagnostics) diagnostics.maxBufferedAmount = Math.max(diagnostics.maxBufferedAmount, webSocket.bufferedAmount);\n\tif (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {",
        "downlink buffered amount"
    )
    replace_once("const 开始等待时间 = Date.now();", "const 开始等待时间 = performance.now();", "downlink wait start")
    replace_once("if (Date.now() - 开始等待时间 > 30000)", "if (performance.now() - 开始等待时间 > 30000)", "downlink wait precision")
    replace_once(
        "if (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');\n\t}",
        "if (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');\n\t\tconst waitMs = performance.now() - 开始等待时间;\n\t\tif (diagnostics) { diagnostics.waitCount++; diagnostics.waitMs += waitMs; diagnostics.maxWaitMs = Math.max(diagnostics.maxWaitMs, waitMs); 记录WS延迟(diagnostics.waitLatency, waitMs); }\n\t}",
        "downlink wait summary"
    )
    replace_once(
        "const diagnosticRecord = { ...WS接收统计, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };",
        "const diagnosticRecord = { ...WS接收统计, latency: { queueWait: 汇总WS延迟(WS队列等待延迟), processing: 汇总WS延迟(WS处理延迟) }, downlink: { ...WS下行统计, waitLatency: 汇总WS延迟(WS下行统计.waitLatency) }, upload, close, durationMs: Date.now() - WS诊断开始时间, timestamp: Date.now() };",
        "final diagnostic record"
    )

# Gate all per-frame/per-write telemetry so the normal data path pays no histogram or byte-accounting cost.
replace_once(
    "const WS下行统计 = { waitCount: 0, waitMs: 0, maxWaitMs: 0, maxBufferedAmount: 0, waitLatency: 创建WS延迟直方图() };",
    "const WS下行统计 = WS诊断日志打印 ? { waitCount: 0, waitMs: 0, maxWaitMs: 0, maxBufferedAmount: 0, waitLatency: 创建WS延迟直方图() } : null;",
    "gate downlink stats"
)
replace_once(
    "const WS队列等待延迟 = 创建WS延迟直方图(), WS处理延迟 = 创建WS延迟直方图();",
    "const WS队列等待延迟 = WS诊断日志打印 ? 创建WS延迟直方图() : null, WS处理延迟 = WS诊断日志打印 ? 创建WS延迟直方图() : null;",
    "gate websocket histograms"
)
replace_all(
    "downlink: { ...WS下行统计, waitLatency: 汇总WS延迟(WS下行统计.waitLatency) },",
    "downlink: WS下行统计 ? { ...WS下行统计, waitLatency: 汇总WS延迟(WS下行统计.waitLatency) } : null,",
    2,
    "gate downlink snapshots"
)
replace_once("记录WS延迟(WS队列等待延迟, queueWait);", "if (WS诊断日志打印) 记录WS延迟(WS队列等待延迟, queueWait);", "gate queue wait histogram")
replace_once("记录WS延迟(WS处理延迟, elapsed);", "if (WS诊断日志打印) 记录WS延迟(WS处理延迟, elapsed);", "gate processing histogram")
if "名称: 'WS上行',\n\t\t启用诊断: WS诊断日志打印" not in source:
    replace_once(
        "名称: 'WS上行'\n\t});",
        "名称: 'WS上行',\n\t\t启用诊断: WS诊断日志打印\n\t});",
        "pass diagnostics flag"
    )
if "名称 = '上行队列', 启用诊断 = false" not in source:
    replace_once(
        "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列' }) {",
        "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false }) {",
        "queue diagnostics option"
    )
replace_once("const writeLatency = 创建WS延迟直方图();", "const writeLatency = 启用诊断 ? 创建WS延迟直方图() : null;", "gate upload histogram")
replace_once(
    "metrics.activeWriteBytes += item.chunk.byteLength;\n\t\t\tmetrics.maxActiveWriteBytes = Math.max(metrics.maxActiveWriteBytes, metrics.activeWriteBytes);",
    "if (启用诊断) {\n\t\t\t\tmetrics.activeWriteBytes += item.chunk.byteLength;\n\t\t\t\tmetrics.maxActiveWriteBytes = Math.max(metrics.maxActiveWriteBytes, metrics.activeWriteBytes);\n\t\t\t}",
    "gate active write start"
)
replace_all(
    "metrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);\n\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);",
    "if (启用诊断) {\n\t\t\t\t\t\t\tmetrics.activeWriteBytes = Math.max(0, metrics.activeWriteBytes - item.chunk.byteLength);\n\t\t\t\t\t\t\t记录WS延迟(writeLatency, elapsed);\n\t\t\t\t\t\t}",
    2,
    "gate active write finish"
)
replace_once(
    "统计() { return { ...metrics, writeLatency: 汇总WS延迟(writeLatency) }; },",
    "统计() { return { ...metrics, writeLatency: 启用诊断 ? 汇总WS延迟(writeLatency) : null }; },",
    "gate upload stats"
)


# Expose recent diagnostics through the authenticated admin API.
if "访问路径 === 'admin/ws-diagnostics'" not in source:
    replace_once(
        "} else if (区分大小写访问路径 === 'admin/getCloudflareUsage')",
        """} else if (访问路径 === 'admin/ws-diagnostics') {
						if (!env.KV || typeof env.KV.list !== 'function') return new Response(JSON.stringify({ error: 'KV list binding unavailable' }), { status: 503, headers: { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' } });
						const requestedLimit = Number(url.searchParams.get('limit')) || 20;
						const limit = Math.max(1, Math.min(50, Math.floor(requestedLimit)));
						try {
							const listing = await env.KV.list({ prefix: 'wsdiag:', limit: 1000 });
							const keys = (listing.keys || []).map(item => item.name).sort().reverse().slice(0, limit);
							const records = await Promise.all(keys.map(async key => {
								const raw = await env.KV.get(key);
								if (!raw) return null;
								try { return JSON.parse(raw); } catch (_) { return { key, parseError: true }; }
							}));
							return new Response(JSON.stringify({ records: records.filter(Boolean), list_complete: !!listing.list_complete, cursor: listing.cursor || null }), { status: 200, headers: { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' } });
						} catch (error) {
							return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 500, headers: { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' } });
						}
					} else if (区分大小写访问路径 === 'admin/getCloudflareUsage')""",
        "authenticated diagnostics reader route"
    )
else:
    replace_once(
        "const listing = await env.KV.list({ prefix: 'wsdiag:', limit });",
        "const listing = await env.KV.list({ prefix: 'wsdiag:', limit: 1000 });",
        "bound diagnostics KV scan"
    )

# Keep the normal data path free of diagnostics-only counters and clock reads.
replace_once("WS接收统计.frames++;", "if (WS诊断日志打印) WS接收统计.frames++;", "gate frame counter")
replace_once("WS接收统计.bytes += chunkSize;", "if (WS诊断日志打印) WS接收统计.bytes += chunkSize;", "gate byte counter")
replace_once("WS接收统计.maxFrameBytes = Math.max(WS接收统计.maxFrameBytes, chunkSize);", "if (WS诊断日志打印) WS接收统计.maxFrameBytes = Math.max(WS接收统计.maxFrameBytes, chunkSize);", "gate max frame counter")
replace_once("WS接收统计.peakQueuedBytes = Math.max(WS接收统计.peakQueuedBytes, nextBytes);", "if (WS诊断日志打印) WS接收统计.peakQueuedBytes = Math.max(WS接收统计.peakQueuedBytes, nextBytes);", "gate peak queued bytes")
replace_once("WS接收统计.peakQueuedFrames = Math.max(WS接收统计.peakQueuedFrames, nextItems);", "if (WS诊断日志打印) WS接收统计.peakQueuedFrames = Math.max(WS接收统计.peakQueuedFrames, nextItems);", "gate peak queued frames")
replace_once("const enqueuedAt = performance.now();", "const enqueuedAt = WS诊断日志打印 ? performance.now() : 0;", "gate enqueue clock")
if "if (WS诊断日志打印) {\n\t\t\t\tconst queueWait = performance.now() - enqueuedAt;" not in source:
    replace_once(
        "const queueWait = performance.now() - enqueuedAt;",
        "if (WS诊断日志打印) {\n\t\t\t\tconst queueWait = performance.now() - enqueuedAt;",
        "gate queue wait start"
    )
    replace_once(
        "WS接收统计.maxQueueWaitMs = Math.max(WS接收统计.maxQueueWaitMs, queueWait);",
        "WS接收统计.maxQueueWaitMs = Math.max(WS接收统计.maxQueueWaitMs, queueWait);\n\t\t\t}",
        "gate queue wait end"
    )
replace_once("const processingStartedAt = performance.now();", "const processingStartedAt = WS诊断日志打印 ? performance.now() : 0;", "gate processing clock")
if "if (WS诊断日志打印) {\n\t\t\t\t\tconst elapsed = performance.now() - processingStartedAt;" not in source:
    replace_once(
        "const elapsed = performance.now() - processingStartedAt;",
        "if (WS诊断日志打印) {\n\t\t\t\t\tconst elapsed = performance.now() - processingStartedAt;",
        "gate processing timing start"
    )
    replace_once(
        "WS接收统计.maxProcessingMs = Math.max(WS接收统计.maxProcessingMs, elapsed);",
        "WS接收统计.maxProcessingMs = Math.max(WS接收统计.maxProcessingMs, elapsed);\n\t\t\t\t}",
        "gate processing timing end"
    )


# Avoid copying every merged batch twice while preserving independent ownership.
replace_once(
    "const output = (合包缓冲 ||= new Uint8Array(容量));",
    "const output = 复制合包结果 ? new Uint8Array(totalBytes) : (合包缓冲 ||= new Uint8Array(容量));",
    "single-copy owned grain allocation"
)
replace_once(
    "return { chunk: 复制合包结果 ? bundled.slice() : bundled, items };",
    "return { chunk: bundled, items };",
    "single-copy owned grain return"
)

worker.write_text(source, encoding="utf-8")
print("WebSocket diagnostics instrumentation is installed and idempotent; telemetry is gated by WS_DIAGNOSTICS.")
